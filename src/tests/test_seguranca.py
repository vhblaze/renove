"""Regressões da revisão de segurança da Frente 1 (RNF-08, RNF-09, RNF-10).

Cada teste aqui nasceu de um achado: se algum quebrar, uma proteção foi perdida.
"""

import importlib
import logging
import os
import subprocess
import sys
from datetime import timedelta

import pytest
from django.urls import clear_url_caches, get_resolver
from rest_framework.test import APIClient

from contas import servicos
from contas.models import TentativaAutenticacao
from contas.rotinas import limpar_tentativas_login
from core import relogio
from core.logs import MascararTokens, mascarar

from .conftest import SENHA

pytestmark = pytest.mark.django_db


# ---- H1: o admin é um segundo login, sem o bloqueio -----------------------------------------


def _recarregar_urls():
    import renove.urls

    importlib.reload(renove.urls)
    clear_url_caches()


def test_admin_fica_desligado_quando_nao_habilitado(settings, client):
    settings.ADMIN_HABILITADO = False
    _recarregar_urls()
    try:
        assert client.get("/admin/login/").status_code == 404
        assert client.post("/admin/login/", {"username": "ana@renove.test", "password": "x"}).status_code == 404
    finally:
        settings.ADMIN_HABILITADO = True
        _recarregar_urls()
    assert client.get("/admin/login/").status_code == 200  # em desenvolvimento continua disponível


def _importar_settings(**ambiente):
    """Importa renove.settings num processo limpo, simulando um ambiente de produção."""
    env = {k: v for k, v in os.environ.items() if k not in ("DJANGO_SETTINGS_MODULE",)}
    env.update({"DEBUG": "0", "SECRET_KEY": "x" * 60, "ALLOWED_HOSTS": "renove.exemplo.com",
                "DATABASE_URL": "postgres://u:p@localhost/db", "ADMIN_HABILITADO": "", **ambiente})
    codigo = (
        "from renove import settings as s;"
        "print(s.ADMIN_HABILITADO, s.SESSION_COOKIE_SECURE, s.SESSION_COOKIE_HTTPONLY, s.SESSION_COOKIE_SAMESITE,"
        "s.CSRF_COOKIE_SECURE, s.CSRF_COOKIE_HTTPONLY, s.CSRF_COOKIE_SAMESITE, s.SECURE_SSL_REDIRECT,"
        "s.DATA_UPLOAD_MAX_MEMORY_SIZE)"
    )
    return subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=env,
                          cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_producao_tem_admin_desligado_e_cookies_seguros():
    saida = _importar_settings()
    assert saida.returncode == 0, saida.stderr
    assert saida.stdout.split() == ["False", "True", "True", "Lax", "True", "True", "Lax", "True", "65536"]


def test_admin_so_liga_se_pedido_explicitamente():
    assert _importar_settings(ADMIN_HABILITADO="1").stdout.split()[0] == "True"


# ---- L3: sem DATABASE_URL em produção, falha alto ----------------------------------------


def test_producao_exige_database_url():
    saida = _importar_settings(DATABASE_URL="")
    assert saida.returncode != 0 and "DATABASE_URL" in saida.stderr


def test_producao_exige_secret_key():
    saida = _importar_settings(SECRET_KEY="")
    assert saida.returncode != 0 and "SECRET_KEY" in saida.stderr


# ---- H2: limite de corpo (DRF >= 3.18.3) ---------------------------------------------------


def test_corpo_gigante_e_recusado_antes_de_ser_processado(api):
    corpo = '{"email": "' + "a" * 200_000 + '", "senha": "x"}'
    resposta = api.generic("POST", "/api/auth/login", corpo, content_type="application/json")
    assert resposta.status_code in (400, 413)
    assert TentativaAutenticacao.objects.count() == 0


# ---- M1: e-mail longo não pode virar erro 500 nem escapar do bloqueio ---------------------


def test_email_de_254_caracteres_conta_falhas_e_bloqueia(api):
    email = "a" * 242 + "@exemplo.com"  # 254 caracteres: o máximo que o formulário aceita
    assert len(email) == 254
    for _ in range(5):
        assert api.post("/api/auth/login", {"email": email, "senha": "x"}, format="json").status_code == 401
    assert api.post("/api/auth/login", {"email": email, "senha": "x"}, format="json").status_code == 429


def test_chave_do_bloqueio_nao_guarda_o_email():
    servicos.registrar_falha(servicos.chave_tentativa("login", "ana@renove.test"))
    chave = TentativaAutenticacao.objects.get().chave
    assert "ana@renove.test" not in chave and "ana" not in chave.split(":")[1]
    assert len(chave) <= 200


def test_chave_do_pior_caso_cabe_no_campo():
    """No PostgreSQL, valor maior que o campo = DataError (HTTP 500). O SQLite não reclama,
    então a conta é feita aqui, valendo em qualquer banco."""
    limite_do_campo = TentativaAutenticacao._meta.get_field("chave").max_length
    for tipo in ("login", "recuperacao"):
        assert len(servicos.chave_tentativa(tipo, "a" * 254)) <= limite_do_campo


def test_chave_depende_do_tipo_e_do_email():
    assert servicos.chave_tentativa("login", "a@x.com") == servicos.chave_tentativa("login", "a@x.com")
    assert servicos.chave_tentativa("login", "a@x.com") != servicos.chave_tentativa("recuperacao", "a@x.com")
    assert servicos.chave_tentativa("login", "a@x.com") != servicos.chave_tentativa("login", "b@x.com")


# ---- L2: tabela de tentativas não cresce para sempre --------------------------------------


def test_rotina_remove_so_tentativas_com_mais_de_um_dia():
    agora = relogio.agora()
    TentativaAutenticacao.objects.create(chave="login:antiga", criado_em=agora - timedelta(days=2))
    TentativaAutenticacao.objects.create(chave="login:recente", criado_em=agora - timedelta(minutes=5))
    assert "1 tentativa" in limpar_tentativas_login()
    assert list(TentativaAutenticacao.objects.values_list("chave", flat=True)) == ["login:recente"]


# ---- M3: limite por IP no login, na recuperação e no cron ----------------------------------


def test_login_tem_limite_por_ip(api):
    for i in range(30):  # e-mails diferentes: não aciona o bloqueio por e-mail
        assert api.post("/api/auth/login", {"email": f"x{i}@a.com", "senha": "x"}, format="json").status_code == 401
    resposta = api.post("/api/auth/login", {"email": "outro@a.com", "senha": "x"}, format="json")
    assert resposta.status_code == 429
    assert resposta.json()["codigo"] == "LIMITE_REQUISICOES"


def test_recuperacao_tem_limite_por_ip(api):
    corpo = {"codigo": "AAAA-BBBB-CCCC-DDDD", "nova_senha": "NovaSenha#2026"}
    for i in range(10):
        assert api.post("/api/auth/recuperacao", {**corpo, "email": f"x{i}@a.com"}, format="json").status_code == 401
    assert api.post("/api/auth/recuperacao", {**corpo, "email": "z@a.com"}, format="json").status_code == 429


def test_cron_tem_limite_por_ip(api):
    for _ in range(60):
        assert api.post("/api/interno/rotinas", HTTP_X_CRON_TOKEN="errado").status_code == 403
    assert api.post("/api/interno/rotinas", HTTP_X_CRON_TOKEN="errado").status_code == 429


# ---- L1: nada de cache em respostas sensíveis ----------------------------------------------


@pytest.mark.parametrize("url", ["/api/auth/eu", "/api/saude", "/entrar/", "/recuperar/", "/painel/"])
def test_respostas_sensiveis_nao_sao_cacheaveis(client, url):
    assert "no-store" in client.get(url)["Cache-Control"]


def test_resposta_que_define_o_proprio_cache_control_nao_e_sobrescrita(rf):
    from django.http import HttpResponse

    from core.middleware import SemCacheMiddleware

    def view(request):
        resposta = HttpResponse("ok")
        resposta["Cache-Control"] = "public, max-age=60"
        return resposta

    assert SemCacheMiddleware(view)(rf.get("/api/publico/catalogo"))["Cache-Control"] == "public, max-age=60"


def test_pagina_do_painel_depois_do_logout_nao_vem_do_cache(client, ana):
    client.force_login(ana)
    assert "no-store" in client.get("/painel/")["Cache-Control"]


# ---- L4: token da Minha área nunca vai para o log ------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Not Found: /api/publico/area/AbC123_-xyz", "Not Found: /api/publico/area/***"),
        ("POST /api/publico/area/AbC123/agendamentos/ABCD1234/cancelamento 409",
         "POST /api/publico/area/***/agendamentos/ABCD1234/cancelamento 409"),
        ("GET /api/publico/area/tok?x=1 HTTP/1.1", "GET /api/publico/area/***?x=1 HTTP/1.1"),
        ("GET /api/servicos 200", "GET /api/servicos 200"),
    ],
)
def test_mascarar_token_na_url(entrada, esperado):
    assert mascarar(entrada) == esperado


def test_filtro_mascara_tambem_os_argumentos_do_log():
    registro = logging.LogRecord("django.request", logging.WARNING, "x", 1,
                                 "Not Found: %s", ("/api/publico/area/SEGREDO123",), None)
    assert MascararTokens().filter(registro) is True
    assert registro.getMessage() == "Not Found: /api/publico/area/***"
    assert "SEGREDO123" not in registro.getMessage()


def test_handler_de_log_do_projeto_usa_o_filtro():
    from django.conf import settings

    assert "mascarar_tokens" in settings.LOGGING["handlers"]["console"]["filters"]


# ---- Nega por padrão (default-deny) --------------------------------------------------------

ABERTAS = {
    "/api/saude",
    "/api/auth/csrf",
    "/api/auth/login",
    "/api/auth/recuperacao",
    "/api/auth/recuperacao/link",
    "/api/auth/recuperacao/link/confirmacao",
    "/api/interno/rotinas",
    "/api/interno/ip",
    "/api/publico/disponibilidade",  # Frente 2: só janelas livres, sem dados de clientes (RN-25, CT-33)
    "/api/publico/disponibilidade/dias",  # só a contagem de janelas livres por dia (faixa de dias do site)
    "/api/publico/catalogo",  # Frente 3: só serviços e planos ativos (RF-01)
    "/api/publico/solicitacoes",  # Frente 3: pedido do site (RF-03), com CSRF, idempotência e limite por IP
    # Frente 3: Minha área. Sem token válido ⇒ 404 genérico (CT-18); com token, só os dados daquela cliente.
    "/api/publico/area/<str:token>",
    "/api/publico/area/<str:token>/agendamentos/<str:codigo>/cancelamento",
}


def _rotas_da_api():
    rotas = []

    def varrer(padroes, prefixo=""):
        for p in padroes:
            texto = prefixo + str(p.pattern)
            if hasattr(p, "url_patterns"):
                varrer(p.url_patterns, texto)
            else:
                rotas.append(texto)

    varrer(get_resolver().url_patterns)
    urls = set()
    for rota in rotas:
        if not rota.startswith("api/"):
            continue
        url = rota.replace("(?P<pk>[^/.]+)", "00000000-0000-0000-0000-000000000000")
        url = url.replace("<uuid:pk>", "00000000-0000-0000-0000-000000000000")
        urls.add("/" + url.replace("^", "").replace("$", "").rstrip("/"))
    return sorted(urls)


def test_toda_rota_da_api_exige_a_ana_exceto_a_lista_branca():
    """Rota nova com `permission_classes = [AllowAny]` esquecida → este teste aponta. Rota pública
    legítima: acrescente em ABERTAS no mesmo PR, justificando no code review."""
    rotas = _rotas_da_api()
    assert len(rotas) >= 10  # a varredura funcionou
    anonimo = APIClient()
    for url in rotas:
        for metodo in ("get", "post", "put", "patch", "delete"):
            resposta = getattr(anonimo, metodo)(url)
            if url in ABERTAS:
                continue
            assert resposta.status_code in (401, 403, 404, 405), f"{metodo.upper()} {url} -> {resposta.status_code}"


def test_rotas_abertas_continuam_sendo_so_as_esperadas():
    anonimo = APIClient()
    abertas = {url for url in _rotas_da_api() if anonimo.get(url).status_code == 200}
    assert abertas <= ABERTAS


# ---- Já estava certo: não deixar regredir ------------------------------------------------


def test_recuperar_senha_derruba_as_outras_sessoes(ana):
    antiga = APIClient()
    assert antiga.post("/api/auth/login", {"email": ana.email, "senha": SENHA}, format="json").status_code == 200
    codigo = servicos.definir_codigo_recuperacao(ana)
    outra = APIClient()
    assert outra.post("/api/auth/recuperacao", {"email": ana.email, "codigo": codigo, "nova_senha": "NovaSenha#2026"},
                      format="json").status_code == 200
    assert antiga.get("/api/auth/eu").status_code == 401
