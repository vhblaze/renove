"""Login, bloqueio, recuperação e troca de senha da Ana (RF-08, UC06, RNF-08, CT-35)."""

import re
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from contas import servicos
from contas.models import Usuario
from core import relogio

from .conftest import SENHA

LOGIN = "/api/auth/login"
pytestmark = pytest.mark.django_db


def entrar(api, email, senha):
    return api.post(LOGIN, {"email": email, "senha": senha}, format="json")


def test_login_correto_abre_sessao(api, ana):
    resposta = entrar(api, ana.email, SENHA)
    assert resposta.status_code == 200
    assert resposta.json() == {"email": ana.email, "nome": "Ana Victoria", "deve_trocar_senha": False}
    assert api.get("/api/auth/eu").status_code == 200


def test_login_ignora_maiusculas_e_espacos_no_email(api, ana):
    assert entrar(api, "  ANA@Renove.test ", SENHA).status_code == 200


def test_mensagem_de_erro_e_generica(api, ana):
    senha_errada = entrar(api, ana.email, "errada")
    email_inexistente = entrar(api, "ninguem@renove.test", "errada")
    assert senha_errada.status_code == email_inexistente.status_code == 401
    assert senha_errada.json() == email_inexistente.json()
    assert senha_errada.json()["codigo"] == "CREDENCIAIS_INVALIDAS"


def test_usuario_sem_permissao_de_ana_nao_entra(api):
    Usuario.objects.create_user(email="comum@renove.test", password=SENHA, is_staff=False)
    assert entrar(api, "comum@renove.test", SENHA).status_code == 401


def test_ct35_bloqueio_depois_de_5_falhas_e_libera_apos_15_min(api, ana):
    for _ in range(5):
        assert entrar(api, ana.email, "errada").status_code == 401
    # 6ª tentativa: bloqueada, mesmo com a senha CERTA
    bloqueada = entrar(api, ana.email, "errada")
    assert bloqueada.status_code == 429
    assert bloqueada.json()["codigo"] == "LOGIN_BLOQUEADO"
    assert entrar(api, ana.email, SENHA).status_code == 429

    agora = relogio.agora()
    with relogio.congelado(agora + timedelta(minutes=14)):
        assert entrar(api, ana.email, SENHA).status_code == 429
    with relogio.congelado(agora + timedelta(minutes=16)):
        assert entrar(api, ana.email, SENHA).status_code == 200


def test_tentativas_durante_o_bloqueio_nao_prolongam_a_espera(api, ana):
    for _ in range(5):
        entrar(api, ana.email, "errada")
    agora = relogio.agora()
    with relogio.congelado(agora + timedelta(minutes=10)):
        assert entrar(api, ana.email, "errada").status_code == 429  # não grava nova falha
    with relogio.congelado(agora + timedelta(minutes=16)):
        assert entrar(api, ana.email, SENHA).status_code == 200


def test_bloqueio_vale_tambem_para_email_inexistente(api):
    for _ in range(5):
        entrar(api, "fantasma@renove.test", "x")
    assert entrar(api, "fantasma@renove.test", "x").status_code == 429


def test_login_com_sucesso_zera_as_falhas(api, ana):
    for _ in range(4):
        entrar(api, ana.email, "errada")
    assert entrar(api, ana.email, SENHA).status_code == 200
    api.post("/api/auth/logout")
    for _ in range(4):  # recomeça do zero: 4 falhas ainda não bloqueiam
        assert entrar(api, ana.email, "errada").status_code == 401


def test_logout_encerra_a_sessao(api_ana):
    assert api_ana.post("/api/auth/logout").status_code == 200
    assert api_ana.get("/api/auth/eu").status_code == 401


def test_login_exige_csrf(ana):
    cliente = APIClient(enforce_csrf_checks=True)
    assert cliente.post(LOGIN, {"email": ana.email, "senha": SENHA}, format="json").status_code == 403
    token = cliente.get("/api/auth/csrf").json()["csrf_token"]
    resposta = cliente.post(
        LOGIN, {"email": ana.email, "senha": SENHA}, format="json", HTTP_X_CSRFTOKEN=token
    )
    assert resposta.status_code == 200


def test_senha_da_ana_usa_argon2_em_producao():
    from renove import settings as s

    assert s.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")


# ---- Conta criada por comando + troca obrigatória -------------------------


def test_criar_ana_gera_senha_temporaria_e_codigo():
    saida = StringIO()
    call_command("criar_ana", "--email", "Ana@Renove.test", stdout=saida)
    usuario = Usuario.objects.get(email="ana@renove.test")
    assert usuario.is_staff and usuario.deve_trocar_senha
    assert usuario.codigo_recuperacao_hash and "XXXX" not in usuario.codigo_recuperacao_hash
    texto = saida.getvalue()
    assert "Senha temporária" in texto and "Código de recuperação" in texto
    # nada é gravado em claro
    linha_codigo = next(x for x in texto.splitlines() if "Código de recuperação" in x)
    codigo = linha_codigo.split(":")[1].strip()
    assert codigo not in usuario.codigo_recuperacao_hash


def test_criar_ana_duas_vezes_falha():
    call_command("criar_ana", "--email", "ana@renove.test", stdout=StringIO())
    with pytest.raises(CommandError):
        call_command("criar_ana", "--email", "ana@renove.test", stdout=StringIO())


def test_primeiro_acesso_obriga_trocar_a_senha(api):
    usuario, temporaria, _ = servicos.criar_conta_ana("nova@renove.test")
    assert entrar(api, usuario.email, temporaria).json()["deve_trocar_senha"] is True

    bloqueado = api.get("/api/servicos")
    assert bloqueado.status_code == 403
    assert bloqueado.json()["codigo"] == "TROCA_SENHA_OBRIGATORIA"

    errada = api.post("/api/auth/trocar-senha", {"senha_atual": "x", "nova_senha": "OutraSenha#2026"}, format="json")
    assert errada.status_code == 422
    fraca = api.post("/api/auth/trocar-senha", {"senha_atual": temporaria, "nova_senha": "curta"}, format="json")
    assert fraca.status_code == 422
    assert "nova_senha" in fraca.json()["detalhes"]["campos"]

    ok = api.post("/api/auth/trocar-senha", {"senha_atual": temporaria, "nova_senha": "OutraSenha#2026"}, format="json")
    assert ok.status_code == 200 and ok.json()["deve_trocar_senha"] is False
    assert api.get("/api/servicos").status_code == 200  # a mesma sessão continua válida


# ---- Recuperação por código (D-11) ---------------------------------------


def recuperar(api, email, codigo, nova="NovaSenha#2026"):
    return api.post("/api/auth/recuperacao", {"email": email, "codigo": codigo, "nova_senha": nova}, format="json")


def test_recuperacao_troca_senha_e_consome_o_codigo(api, ana):
    codigo = servicos.definir_codigo_recuperacao(ana)
    resposta = recuperar(api, ana.email, codigo)
    assert resposta.status_code == 200
    novo = resposta.json()["novo_codigo_recuperacao"]
    assert novo != codigo and len(novo) == 19  # XXXX-XXXX-XXXX-XXXX

    assert entrar(api, ana.email, "NovaSenha#2026").status_code == 200
    assert recuperar(api, ana.email, codigo).status_code == 401  # código antigo morreu
    api.post("/api/auth/logout")
    assert recuperar(api, ana.email, novo.lower().replace("-", ""), "TerceiraSenha#2026").status_code == 200


def test_recuperacao_com_codigo_errado_e_generica_e_bloqueia(api, ana):
    servicos.definir_codigo_recuperacao(ana)
    for _ in range(5):
        r = recuperar(api, ana.email, "AAAA-BBBB-CCCC-DDDD")
        assert r.status_code == 401 and r.json()["codigo"] == "CODIGO_INVALIDO"
    assert recuperar(api, ana.email, "AAAA-BBBB-CCCC-DDDD").status_code == 429


def test_recuperacao_para_email_inexistente_nao_revela_nada(api, ana):
    servicos.definir_codigo_recuperacao(ana)
    existente = recuperar(api, ana.email, "AAAA-BBBB-CCCC-DDDD")
    inexistente = recuperar(api, "ninguem@renove.test", "AAAA-BBBB-CCCC-DDDD")
    assert existente.json() == inexistente.json()


def test_recuperacao_valida_a_senha_nova_sem_consumir_o_codigo(api, ana):
    codigo = servicos.definir_codigo_recuperacao(ana)
    assert recuperar(api, ana.email, codigo, "curta").status_code == 422
    assert recuperar(api, ana.email, codigo).status_code == 200  # o código ainda valia


def test_recuperacao_tira_do_bloqueio_de_login(api, ana):
    codigo = servicos.definir_codigo_recuperacao(ana)
    for _ in range(5):
        entrar(api, ana.email, "errada")
    assert entrar(api, ana.email, SENHA).status_code == 429
    assert recuperar(api, ana.email, codigo).status_code == 200
    assert entrar(api, ana.email, "NovaSenha#2026").status_code == 200


def test_ana_sem_codigo_gerado_nao_recupera(api, ana):
    assert recuperar(api, ana.email, "").status_code in (401, 422)


# ---- definir_senha_ana (hospedagem sem terminal) ---------------------------------------------------------------


@pytest.mark.django_db
def test_definir_senha_ana_cria_a_conta_e_permite_login_sem_mostrar_a_senha(monkeypatch, capsys):
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from rest_framework.test import APIClient

    monkeypatch.setenv("ANA_EMAIL", "Ana@Exemplo.com")
    monkeypatch.setenv("ANA_SENHA", "pedra-quente-2026")
    call_command("definir_senha_ana")
    saida = capsys.readouterr().out
    assert "pedra-quente-2026" not in saida and "Código de recuperação" in saida

    usuario = get_user_model().objects.get(email="ana@exemplo.com")
    assert usuario.check_password("pedra-quente-2026") and not usuario.deve_trocar_senha
    r = APIClient().post("/api/auth/login", {"email": "ana@exemplo.com", "senha": "pedra-quente-2026"}, format="json")
    assert r.status_code == 200

    call_command("definir_senha_ana")  # repetir no próximo deploy não muda nada
    assert "Nada a fazer" in capsys.readouterr().out


@pytest.mark.django_db
def test_definir_senha_ana_redefine_conta_existente_e_recusa_senha_fraca(monkeypatch, ana):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    monkeypatch.setenv("ANA_EMAIL", ana.email)
    monkeypatch.setenv("ANA_SENHA", "xq7")
    with pytest.raises(CommandError) as erro:
        call_command("definir_senha_ana")
    assert "xq7" not in str(erro.value)

    monkeypatch.setenv("ANA_SENHA", "outra-senha-bem-longa-77")
    call_command("definir_senha_ana")
    ana.refresh_from_db()
    assert ana.check_password("outra-senha-bem-longa-77")


# ---- Recuperação por link de e-mail (D-11, Should) ------------------------


@pytest.fixture
def email_real(settings):
    settings.EMAIL_PROVEDOR = "smtp"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.EMAIL_REMETENTE = "avisos@renove.test"


def pedir_link(api, email):
    return api.post("/api/auth/recuperacao/link", {"email": email}, format="json")


def redefinir(api, uid, token, nova="NovaSenha#2026"):
    return api.post("/api/auth/recuperacao/link/confirmacao", {"uid": uid, "token": token, "nova_senha": nova}, format="json")


def link_do_email():
    from django.core import mail

    uid, token = re.search(r"#link=([^.\s]+)\.(\S+)", mail.outbox[-1].body).groups()
    return uid, token


def test_link_de_recuperacao_troca_a_senha_e_vale_uma_vez(api, ana, email_real):
    from django.core import mail

    assert pedir_link(api, ana.email.upper()).status_code == 200
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [ana.email]
    assert "/recuperar/#link=" in mail.outbox[0].body  # no fragmento: o token não chega ao servidor
    uid, token = link_do_email()

    assert redefinir(api, uid, token, "curta").status_code == 422  # senha fraca não queima o link
    assert redefinir(api, uid, token).status_code == 200
    assert entrar(api, ana.email, "NovaSenha#2026").status_code == 200
    resposta = redefinir(api, uid, token, "OutraSenha#2026")  # uso único
    assert resposta.status_code == 401 and resposta.json()["codigo"] == "LINK_INVALIDO"


def test_link_de_recuperacao_nao_revela_se_o_email_existe(api, ana, email_real):
    from django.core import mail

    existente = pedir_link(api, ana.email)
    inexistente = pedir_link(api, "ninguem@renove.test")
    assert existente.status_code == inexistente.status_code == 200 and existente.json() == inexistente.json()
    assert len(mail.outbox) == 1


def test_link_de_recuperacao_expira_e_recusa_adulterado(api, ana, email_real):
    from django.utils import timezone

    pedir_link(api, ana.email)
    uid, token = link_do_email()
    assert redefinir(api, uid, token[:-1] + ("a" if token[-1] != "a" else "b")).status_code == 401
    assert redefinir(api, "naoebase64!", token).status_code == 401
    with patch("django.contrib.auth.tokens.PasswordResetTokenGenerator._now", return_value=timezone.now().replace(tzinfo=None) + timedelta(hours=2)):
        assert redefinir(api, uid, token).status_code == 401
    assert entrar(api, ana.email, SENHA).status_code == 200  # a senha antiga continua valendo


def test_link_de_recuperacao_limita_envios_e_respeita_email_desligado(api, ana, email_real, settings):
    from django.core import mail

    for _ in range(7):
        assert pedir_link(api, ana.email).status_code == 200
    assert len(mail.outbox) == 5  # LOGIN_MAX_FALHAS por janela

    mail.outbox.clear()
    settings.EMAIL_PROVEDOR = "console"
    assert pedir_link(api, "outra@renove.test").status_code == 200 and mail.outbox == []
    assert 'id="form-link"' not in api.get("/recuperar/").content.decode()
    settings.EMAIL_PROVEDOR = "smtp"
    assert 'id="form-link"' in api.get("/recuperar/").content.decode()
