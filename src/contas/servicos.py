"""Regras de autenticação da Ana (UC06, RNF-08, D-11)."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import ValidationError

from core import email as correio
from core import relogio
from core.erros import ErroDominio

from .models import TentativaAutenticacao, Usuario

MSG_CREDENCIAIS = "E-mail ou senha incorretos."
MSG_BLOQUEIO = "Muitas tentativas. Aguarde alguns minutos e tente novamente."
MSG_CODIGO = "Não foi possível recuperar a senha com os dados informados."
MSG_LINK = "Este link não vale mais. Peça um novo ou use o código de recuperação."


def normalizar_email(email: str) -> str:
    return (email or "").strip().lower()


def chave_tentativa(tipo: str, email: str) -> str:
    """Chave do bloqueio: "<tipo>:<HMAC do e-mail>".

    Não usa o e-mail "cru": (1) um e-mail de 254 caracteres estouraria o campo `chave` (200) no
    PostgreSQL, gerando erro 500 e deixando a falha SEM contar para o bloqueio; (2) assim não
    guardamos e-mails digitados por quem erra o login (LGPD, princípio da necessidade).
    """
    assinatura = hmac.new(settings.SECRET_KEY.encode(), email.encode(), hashlib.sha256).hexdigest()
    return f"{tipo}:{assinatura}"


# ---- Bloqueio por tentativas ------------------------------------------------


def _janela():
    return timedelta(minutes=settings.LOGIN_JANELA_MINUTOS)


def _falhas_recentes(chave: str):
    return TentativaAutenticacao.objects.filter(
        chave=chave, criado_em__gt=relogio.agora() - _janela()
    )


def esta_bloqueado(chave: str) -> bool:
    """Bloqueado enquanto houver MAX falhas na janela. Falhas durante o bloqueio não são
    gravadas, então a espera termina 15 min depois da última falha que o causou."""
    return _falhas_recentes(chave).count() >= settings.LOGIN_MAX_FALHAS


def registrar_falha(chave: str) -> None:
    TentativaAutenticacao.objects.create(chave=chave, criado_em=relogio.agora())


def limpar_falhas(chave: str) -> None:
    TentativaAutenticacao.objects.filter(chave=chave).delete()


def _exigir_nao_bloqueado(chave: str) -> None:
    if esta_bloqueado(chave):
        raise ErroDominio("LOGIN_BLOQUEADO", MSG_BLOQUEIO, status=429)


# ---- Login -----------------------------------------------------------------


def autenticar_ana(request, email: str, senha: str) -> Usuario:
    email = normalizar_email(email)
    chave = chave_tentativa("login", email)
    _exigir_nao_bloqueado(chave)  # vale para e-mails inexistentes também (não revela nada)
    usuario = authenticate(request, username=email, password=senha)
    if usuario is None or not usuario.is_staff:
        registrar_falha(chave)
        raise ErroDominio("CREDENCIAIS_INVALIDAS", MSG_CREDENCIAIS, status=401)
    limpar_falhas(chave)
    return usuario


# ---- Senha e código de recuperação -----------------------------------------


def validar_nova_senha(senha: str, usuario: Usuario | None = None) -> None:
    try:
        validate_password(senha, user=usuario)
    except DjangoValidationError as erro:
        raise ValidationError({"nova_senha": list(erro.messages)}) from erro


def gerar_codigo_recuperacao() -> str:
    """16 caracteres base32 (80 bits) em grupos: XXXX-XXXX-XXXX-XXXX."""
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem I, O, 0, 1 (evita confusão ao copiar)
    bruto = "".join(secrets.choice(alfabeto) for _ in range(16))
    return "-".join(bruto[i : i + 4] for i in range(0, 16, 4))


def _normalizar_codigo(codigo: str) -> str:
    return "".join(c for c in (codigo or "").upper() if c.isalnum())


def definir_codigo_recuperacao(usuario: Usuario) -> str:
    """Gera um novo código, grava só o hash e devolve o código em claro (mostrar UMA vez)."""
    codigo = gerar_codigo_recuperacao()
    usuario.codigo_recuperacao_hash = make_password(_normalizar_codigo(codigo))
    usuario.save(update_fields=["codigo_recuperacao_hash"])
    return codigo


def trocar_senha(usuario: Usuario, senha_atual: str, nova_senha: str) -> None:
    if not usuario.check_password(senha_atual):
        raise ValidationError({"senha_atual": ["Senha atual incorreta."]})
    validar_nova_senha(nova_senha, usuario)
    usuario.set_password(nova_senha)
    usuario.deve_trocar_senha = False
    usuario.save(update_fields=["password", "deve_trocar_senha"])


def recuperar_senha(email: str, codigo: str, nova_senha: str) -> str:
    """Redefine a senha com o código de recuperação. Devolve um NOVO código (o antigo é consumido)."""
    email = normalizar_email(email)
    chave = chave_tentativa("recuperacao", email)
    _exigir_nao_bloqueado(chave)

    usuario = Usuario.objects.filter(email=email, is_staff=True, is_active=True).first()
    esperado = usuario.codigo_recuperacao_hash if usuario else make_password("x")  # tempo parecido
    confere = check_password(_normalizar_codigo(codigo), esperado)  # sempre calcula
    valido = bool(usuario and usuario.codigo_recuperacao_hash) and confere
    if not valido:
        registrar_falha(chave)
        raise ErroDominio("CODIGO_INVALIDO", MSG_CODIGO, status=401)

    validar_nova_senha(nova_senha, usuario)
    with transaction.atomic():
        usuario.set_password(nova_senha)
        usuario.deve_trocar_senha = False
        usuario.save(update_fields=["password", "deve_trocar_senha"])
        novo_codigo = definir_codigo_recuperacao(usuario)
        limpar_falhas(chave)
        limpar_falhas(chave_tentativa("login", email))  # quem recupera a senha sai do bloqueio de login
    return novo_codigo


# ---- Recuperação por link enviado ao e-mail (D-11, Should) ------------------


def email_de_recuperacao_ativo() -> bool:
    """Só há link por e-mail com um provedor real; em "console" nada chegaria à Ana."""
    return getattr(settings, "EMAIL_PROVEDOR", "console") != "console"


def pedir_link_recuperacao(email: str, montar_url) -> None:
    """Envia o link de redefinição ao e-mail de login. NUNCA diz se o e-mail existe: quem chama
    responde sempre o mesmo. `montar_url(caminho)` devolve a URL absoluta do site.

    O token é o do Django (HMAC de senha + último login + instante): não fica no banco, vale
    PASSWORD_RESET_TIMEOUT segundos e morre sozinho quando a senha muda ou a Ana entra.
    Vai no FRAGMENTO da URL (#), que o navegador não manda ao servidor: não aparece em log.
    No máximo LOGIN_MAX_FALHAS envios por e-mail a cada janela (não vira canhão de spam).
    """
    email = normalizar_email(email)
    chave = chave_tentativa("link", email)
    if esta_bloqueado(chave):
        return
    registrar_falha(chave)  # aqui a "falha" é só a contagem de pedidos de link
    usuario = Usuario.objects.filter(email=email, is_staff=True, is_active=True).first()
    if usuario is None or not email_de_recuperacao_ativo():
        return
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)
    minutos = settings.PASSWORD_RESET_TIMEOUT // 60
    correio.enviar(
        usuario.email,
        "Renove: redefinir sua senha",
        "Olá!\n\nAlguém pediu para redefinir a senha do painel da Renove. Se foi você, abra o link abaixo "
        f"(vale por {minutos} minutos e só funciona uma vez):\n\n{montar_url('/recuperar/')}#link={uid}.{token}\n\n"
        "Se não foi você, ignore este e-mail: sua senha continua a mesma.\n",
    )


def _usuario_do_link(uid: str, token: str) -> Usuario | None:
    try:
        pk = int(force_str(urlsafe_base64_decode(uid)))
    except (ValueError, TypeError, OverflowError, UnicodeDecodeError):
        return None
    usuario = Usuario.objects.filter(pk=pk, is_staff=True, is_active=True).first()
    if usuario is None or not default_token_generator.check_token(usuario, token):
        return None
    return usuario


def redefinir_senha_por_link(uid: str, token: str, nova_senha: str) -> None:
    """Troca a senha com o link do e-mail. A troca muda o hash da senha, o que invalida o link
    (uso único). O código de recuperação NÃO muda: ele continua sendo o plano B sem e-mail."""
    usuario = _usuario_do_link(uid, token)
    if usuario is None:
        raise ErroDominio("LINK_INVALIDO", MSG_LINK, status=401)
    validar_nova_senha(nova_senha, usuario)
    with transaction.atomic():
        usuario.set_password(nova_senha)
        usuario.deve_trocar_senha = False
        usuario.save(update_fields=["password", "deve_trocar_senha"])
        limpar_falhas(chave_tentativa("login", usuario.email))
        limpar_falhas(chave_tentativa("recuperacao", usuario.email))


# ---- Criação da conta (comando de implantação) -----------------------------


def criar_conta_ana(email: str, nome: str = "") -> tuple[Usuario, str, str]:
    """Cria a conta da Ana com senha TEMPORÁRIA aleatória (troca obrigatória no 1º acesso)
    e código de recuperação. Devolve (usuario, senha_temporaria, codigo_recuperacao)."""
    email = normalizar_email(email)
    if Usuario.objects.filter(email=email).exists():
        raise ErroDominio("USUARIO_EXISTENTE", f"Já existe um usuário com o e-mail {email}.")
    senha_temporaria = secrets.token_urlsafe(12)
    with transaction.atomic():
        usuario = Usuario.objects.create_user(
            email=email,
            password=senha_temporaria,
            nome=nome,
            is_staff=True,
            deve_trocar_senha=True,
        )
        codigo = definir_codigo_recuperacao(usuario)
    return usuario, senha_temporaria, codigo
