"""Limite por IP (RNF-09), saúde (RNF-07), disparo de rotinas por HTTP e páginas."""

from datetime import timedelta

import pytest

from core import relogio
from core.models import LimiteRequisicao

pytestmark = pytest.mark.django_db

PEDIDOS = "/api/publico/solicitacoes"  # rota da Frente 3: corpo vazio ⇒ 422, ou seja, passou pelo limite


@pytest.fixture
def limite_3(settings):
    settings.LIMITES_REQUISICAO = [
        {"nome": "pedidos_publicos", "metodo": "POST", "prefixo": PEDIDOS, "maximo": 3, "janela_s": 3600}
    ]


def test_limite_por_ip_bloqueia_a_requisicao_seguinte(api, limite_3):
    for _ in range(3):
        assert api.post(PEDIDOS, {}, format="json").status_code == 422  # passou pelo limite
    bloqueada = api.post(PEDIDOS, {}, format="json")
    assert bloqueada.status_code == 429
    assert bloqueada.json()["codigo"] == "LIMITE_REQUISICOES"
    assert int(bloqueada["Retry-After"]) > 0


def test_limite_e_por_ip(api, limite_3):
    for _ in range(4):
        api.post(PEDIDOS, {}, format="json", REMOTE_ADDR="10.0.0.1")
    assert api.post(PEDIDOS, {}, format="json", REMOTE_ADDR="10.0.0.1").status_code == 429
    assert api.post(PEDIDOS, {}, format="json", REMOTE_ADDR="10.0.0.2").status_code == 422


def test_limite_so_vale_para_o_metodo_e_prefixo_da_regra(api, limite_3):
    for _ in range(10):
        assert api.get(PEDIDOS).status_code == 405
        assert api.get("/api/saude").status_code == 200


def test_limite_reinicia_na_proxima_janela(api, limite_3):
    for _ in range(4):
        api.post(PEDIDOS, {}, format="json")
    assert api.post(PEDIDOS, {}, format="json").status_code == 429
    with relogio.congelado(relogio.agora() + timedelta(hours=1, seconds=5)):
        assert api.post(PEDIDOS, {}, format="json").status_code == 422


def test_cabecalho_x_forwarded_for_e_ignorado_por_padrao(api, limite_3):
    for i in range(4):
        api.post(PEDIDOS, {}, format="json", HTTP_X_FORWARDED_FOR=f"9.9.9.{i}")  # tentativa de burlar
    assert api.post(PEDIDOS, {}, format="json", HTTP_X_FORWARDED_FOR="8.8.8.8").status_code == 429


def test_atras_de_proxy_confiavel_usa_o_ultimo_ip(api, limite_3, settings):
    settings.CONFIAR_X_FORWARDED_FOR = True
    for _ in range(4):  # o cliente forja o 1º IP; o proxy anexa o real (203.0.113.7) no fim
        api.post(PEDIDOS, {}, format="json", HTTP_X_FORWARDED_FOR="1.1.1.1, 203.0.113.7")
    assert api.post(PEDIDOS, {}, format="json", HTTP_X_FORWARDED_FOR="2.2.2.2, 203.0.113.7").status_code == 429
    assert api.post(PEDIDOS, {}, format="json", HTTP_X_FORWARDED_FOR="2.2.2.2, 203.0.113.8").status_code == 422


def test_ip_nao_e_guardado_em_claro(api, limite_3):
    api.post(PEDIDOS, {}, format="json", REMOTE_ADDR="198.51.100.23")
    chaves = list(LimiteRequisicao.objects.values_list("chave", flat=True))
    assert chaves and all("198.51.100.23" not in chave for chave in chaves)


# ---- Saúde e disparo de rotinas ------------------------------------------------


def test_saude_publica_e_sem_dados_de_negocio(api):
    resposta = api.get("/api/saude")
    assert resposta.status_code == 200
    assert set(resposta.json()) == {"status", "hora"}


def test_disparar_rotinas_exige_token(api):
    assert api.post("/api/interno/rotinas").status_code == 403
    assert api.post("/api/interno/rotinas", HTTP_X_CRON_TOKEN="errado").status_code == 403
    resposta = api.post("/api/interno/rotinas", HTTP_X_CRON_TOKEN="token-de-teste")
    assert resposta.status_code == 200
    assert "backup_banco" in {r["nome"] for r in resposta.json()["rotinas"]}


def test_disparar_rotinas_desligado_sem_token_configurado(api, settings):
    settings.CRON_TOKEN = ""
    assert api.post("/api/interno/rotinas", HTTP_X_CRON_TOKEN="").status_code == 404


# ---- Páginas -----------------------------------------------------------------


def test_paginas_publicas_abrem(client):
    for url in ("/", "/entrar/", "/recuperar/"):
        resposta = client.get(url)
        assert resposta.status_code == 200, url
        assert 'name="csrf-token"' in resposta.content.decode()


def test_painel_redireciona_anonimo_para_o_login(client):
    for url in ("/painel/", "/painel/configuracao/"):
        resposta = client.get(url)
        assert resposta.status_code == 302 and resposta.url == "/entrar/"


def test_painel_abre_para_a_ana(client, ana):
    client.force_login(ana)
    assert client.get("/painel/").status_code == 200
    configuracao = client.get("/painel/configuracao/")
    assert configuracao.status_code == 200
    assert b"configuracao.js" in configuracao.content
    assert client.get("/entrar/").url == "/painel/"  # já logada não precisa do formulário


def test_quem_deve_trocar_a_senha_e_levada_para_la(client, ana):
    ana.deve_trocar_senha = True
    ana.save()
    client.force_login(ana)
    assert client.get("/painel/").url == "/trocar-senha/"
    assert client.get("/trocar-senha/").status_code == 200


def test_trocar_senha_exige_login(client):
    assert client.get("/trocar-senha/").url == "/entrar/"


def test_cabecalhos_e_cookies_de_seguranca(client, ana):
    resposta = client.get("/entrar/")
    assert resposta["X-Frame-Options"] == "DENY"
    assert resposta["X-Content-Type-Options"] == "nosniff"
    cookie = resposta.cookies["csrftoken"]
    assert cookie["httponly"] and cookie["samesite"] == "Lax"
