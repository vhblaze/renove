"""Itens que existem por causa da hospedagem gratuita (veja docs/guia_deploy_homologacao.md)."""

import os
import subprocess
import sys

import pytest

from core import limite

# ---- /api/saude não pode acordar o banco -----------------------------------------------------


def test_saude_nao_toca_o_banco(client):
    """Sem a marca django_db, QUALQUER consulta ao banco levanta erro: o monitor de 5 em 5 min
    não pode manter um banco serverless gratuito (Neon) sempre ativo."""
    resposta = client.get("/api/saude")
    assert resposta.status_code == 200
    assert set(resposta.json()) == {"status", "hora"}


@pytest.mark.django_db
def test_saude_com_banco_confirma_a_conexao(client):
    assert client.get("/api/saude?banco=1").json()["banco"] == "ok"


# ---- IP do cliente atrás de N proxies --------------------------------------------------------


def requisicao(rf, encaminhado, remoto="10.0.0.1"):
    return rf.get("/", HTTP_X_FORWARDED_FOR=encaminhado, REMOTE_ADDR=remoto)


def test_sem_confiar_no_proxy_usa_o_remote_addr(rf, settings):
    settings.CONFIAR_X_FORWARDED_FOR = False
    assert limite.ip_do_cliente(requisicao(rf, "1.1.1.1, 2.2.2.2")) == "10.0.0.1"


@pytest.mark.parametrize(
    ("proxies", "cabecalho", "esperado"),
    [
        (1, "9.9.9.9, 203.0.113.7", "203.0.113.7"),  # 1 proxy anexou o IP do cliente
        (2, "9.9.9.9, 203.0.113.7, 172.16.0.5", "203.0.113.7"),  # CDN + hospedagem: o cliente é o penúltimo
        (3, "9.9.9.9, 203.0.113.7, 172.16.0.5, 172.16.0.6", "203.0.113.7"),
    ],
)
def test_ip_e_a_enesima_entrada_contada_do_fim(rf, settings, proxies, cabecalho, esperado):
    settings.CONFIAR_X_FORWARDED_FOR = True
    settings.PROXIES_CONFIAVEIS = proxies
    assert limite.ip_do_cliente(requisicao(rf, cabecalho)) == esperado


def test_entradas_forjadas_a_esquerda_nunca_sao_usadas(rf, settings):
    settings.CONFIAR_X_FORWARDED_FOR = True
    settings.PROXIES_CONFIAVEIS = 2
    assert limite.ip_do_cliente(requisicao(rf, "1.2.3.4, 203.0.113.7, 172.16.0.5")) == "203.0.113.7"
    assert limite.ip_do_cliente(requisicao(rf, "6.6.6.6, 1.2.3.4, 203.0.113.7, 172.16.0.5")) == "203.0.113.7"


def test_cabecalho_curto_demais_cai_no_remote_addr(rf, settings):
    """Menos entradas que proxies confiáveis = cabeçalho que não veio do proxy esperado."""
    settings.CONFIAR_X_FORWARDED_FOR = True
    settings.PROXIES_CONFIAVEIS = 3
    assert limite.ip_do_cliente(requisicao(rf, "203.0.113.7")) == "10.0.0.1"
    assert limite.ip_do_cliente(rf.get("/", REMOTE_ADDR="10.0.0.1")) == "10.0.0.1"


# ---- Diagnóstico: descobrir o N e conferir o HTTPS sem adivinhar ---------------------------------


@pytest.mark.django_db
def test_diagnostico_exige_o_token(api):
    assert api.get("/api/interno/ip").status_code == 403
    assert api.get("/api/interno/ip", HTTP_X_CRON_TOKEN="errado").status_code == 403


@pytest.mark.django_db
def test_diagnostico_desligado_sem_token_configurado(api, settings):
    settings.CRON_TOKEN = ""
    assert api.get("/api/interno/ip", HTTP_X_CRON_TOKEN="").status_code == 404


@pytest.mark.django_db
def test_diagnostico_mostra_o_que_o_servidor_enxerga(api, settings):
    settings.CONFIAR_X_FORWARDED_FOR = True
    settings.PROXIES_CONFIAVEIS = 2
    resposta = api.get(
        "/api/interno/ip",
        HTTP_X_CRON_TOKEN="token-de-teste",
        HTTP_X_FORWARDED_FOR="203.0.113.7, 172.16.0.5",
        HTTP_X_FORWARDED_PROTO="https",
        HTTP_CF_CONNECTING_IP="203.0.113.7",
        REMOTE_ADDR="10.0.0.9",
    )
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["ip_considerado"] == "203.0.113.7"
    assert dados["remote_addr"] == "10.0.0.9"
    assert dados["x_forwarded_for"] == "203.0.113.7, 172.16.0.5"
    assert dados["x_forwarded_proto"] == "https"
    assert dados["cf_connecting_ip"] == "203.0.113.7"
    assert dados["proxies_confiaveis"] == 2 and dados["confiar_x_forwarded_for"] is True


# ---- Render: host permitido automaticamente -------------------------------------------------


def _settings_de_producao(**ambiente):
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    env.update({"DEBUG": "0", "SECRET_KEY": "x" * 60, "DATABASE_URL": "postgres://u:p@localhost/db",
                "ALLOWED_HOSTS": "", "RENDER_EXTERNAL_HOSTNAME": "", **ambiente})  # fmt: skip
    codigo = "from renove import settings as s; print(s.ALLOWED_HOSTS); print(s.CSRF_TRUSTED_ORIGINS)"
    return subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=env,
                          cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # fmt: skip


def test_host_do_render_entra_em_allowed_hosts_e_csrf():
    saida = _settings_de_producao(RENDER_EXTERNAL_HOSTNAME="renove-ana.onrender.com")
    assert saida.returncode == 0, saida.stderr
    hosts, origens = saida.stdout.splitlines()
    assert "renove-ana.onrender.com" in hosts
    assert "https://renove-ana.onrender.com" in origens


def test_sem_render_nenhum_host_e_liberado_em_producao():
    saida = _settings_de_producao()
    assert saida.stdout.splitlines()[0] == "[]"
