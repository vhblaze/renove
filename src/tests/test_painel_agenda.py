"""Tela T07 (Agenda do dia/semana) e a data oficial do painel (Frente 4: RF-09, RF-12, US-05, RN-27).

A agenda e os bloqueios em si são do motor (Frente 2) e já têm testes lá; aqui garantimos o que é da tela:
a página, a data do servidor e os critérios de aceite da US-05 pelo caminho que a tela usa.
"Agora" fixo: segunda-feira, 02/11/2026, 10:00 (tests/utilagenda.py).
"""

from datetime import timedelta

import pytest

from agenda.models import Origem
from agenda.servicos import reservar
from core import relogio
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

QUINTA = quando(3).date().isoformat()  # 2026-11-05


# ---- Data oficial (RN-27) ---------------------------------------------------------------------------------


def test_hoje_vem_do_relogio_do_servidor(api_ana):
    assert api_ana.get("/api/painel/hoje").json() == {
        "hoje": "2026-11-02",
        "agora": "2026-11-02T10:00:00-03:00",
        "fuso_offset": "-03:00",
    }


def test_hoje_acompanha_o_relogio_congelado(api_ana):
    with relogio.congelado(AGORA + timedelta(hours=15)):  # 01:00 de terça
        assert api_ana.get("/api/painel/hoje").json()["hoje"] == "2026-11-03"


def test_hoje_exige_a_ana(api):
    assert api.get("/api/painel/hoje").status_code in (401, 403)


# ---- Página ---------------------------------------------------------------------------------------------


def test_agenda_exige_login(client):
    resposta = client.get("/painel/")
    assert resposta.status_code == 302 and resposta["Location"] == "/entrar/"


def test_agenda_substitui_o_placeholder(client, ana):
    client.force_login(ana)
    html = client.get("/painel/").content.decode()
    assert 'id="agenda-lista"' in html and "js/painel_agenda.js" in html
    assert "Em construção" not in html
    assert 'id="contador-pendentes"' in html  # o contador continua no menu


# ---- US-05 pelo caminho da tela ---------------------------------------------------------------------------


def test_us05_agenda_do_dia_traz_atendimentos_e_bloqueios_em_ordem(api_ana, novo_cliente, servicos):
    reservar(
        cliente=novo_cliente("Carla"),
        servico=servicos["relaxante"],
        inicio=quando(3, "14:00"),
        origem=Origem.PAINEL,
    )
    reservar(
        cliente=novo_cliente("Lúcia"),
        servico=servicos["drenagem"],
        inicio=quando(3, "08:00"),
        origem=Origem.PAINEL,
    )
    api_ana.post(
        "/api/bloqueios", {"data": QUINTA, "atalho": "manha", "motivo": "x"}, format="json"
    )  # recusado: Lúcia
    api_ana.post(
        "/api/bloqueios",
        {"inicio": f"{QUINTA}T11:00:00-03:00", "fim": f"{QUINTA}T12:00:00-03:00", "motivo": "Consulta"},
        format="json",
    )

    dados = api_ana.get("/api/agenda", {"de": QUINTA, "ate": QUINTA}).json()

    assert [(a["inicio"][11:16], a["cliente"]["nome"]) for a in dados["agendamentos"]] in (
        [("08:00", "Lúcia"), ("14:00", "Carla")],
        [("14:00", "Carla"), ("08:00", "Lúcia")],  # a tela ordena; a API não promete ordem
    )
    assert [(b["inicio"][11:16], b["motivo"]) for b in dados["bloqueios"]] == [("11:00", "Consulta")]


def test_us05_bloquear_a_tarde_tira_os_horarios_do_site(api, api_ana, servicos):
    resposta = api_ana.post("/api/bloqueios", {"data": QUINTA, "atalho": "tarde"}, format="json")
    assert resposta.status_code == 201

    livres = api.get(
        "/api/publico/disponibilidade", {"servico": str(servicos["drenagem"].pk), "data": QUINTA}
    ).json()
    assert livres and all(j["inicio"][11:16] < "12:00" for j in livres)


def test_us05_bloquear_sobre_agendamento_confirmado_recusa_e_lista_o_conflito(api_ana, cliente, servicos):
    ag = reservar(
        cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "15:00"), origem=Origem.PAINEL
    )

    resposta = api_ana.post("/api/bloqueios", {"data": QUINTA, "atalho": "tarde"}, format="json")

    assert resposta.status_code == 409
    corpo = resposta.json()
    assert corpo["codigo"] == "BLOQUEIO_CONFLITA"
    # A tela monta "05/11 15:00 · Drenagem Linfática (Confirmado)" a partir destes campos:
    assert corpo["detalhes"]["agendamentos"] == [
        {
            "codigo": ag.codigo,
            "inicio": "2026-11-05T15:00:00-03:00",
            "servico": "Drenagem Linfática",
            "status": "CONFIRMADO",
        }
    ]
