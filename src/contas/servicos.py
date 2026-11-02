"""Regras de autenticação da Ana (UC06, RNF-08, D-11)."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import ValidationError

from core import relogio
from core.erros import ErroDominio

from .models import TentativaAutenticacao, Usuario

MSG_CREDENCIAIS = "E-mail ou senha incorretos."
MSG_BLOQUEIO = "Muitas tentativas. Aguarde alguns minutos e tente novamente."
MSG_CODIGO = "Não foi possível recuperar a senha com os dados informados."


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
