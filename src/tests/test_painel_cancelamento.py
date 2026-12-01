"""Cancelar pelo painel (Frente 4: RF-14, US-08, UC11, RN-13, CT-26).

Quem debita o combo no cancelamento tardio é a Frente 5, pelo gancho `apos_transicao_agendamento`.
Aqui registramos um gancho de teste que só ANOTA o que receberia: assim provamos que a escolha da Ana
(debitar ou não) chega inteira à Frente 5, sem depender dela existir.
"Agora" fixo: segunda-feira, 02/11/2026, 10:00 (tests/utilagenda.py).
"""

import pytest

from agenda.models import Origem, StatusAgendamento
from agenda.servicos import reservar
from core import ganchos
from tests.utilagenda import quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

S = StatusAgendamento


@pytest.fixture
def recebido_pela_frente5():
    anotado = []

    @ganchos.apos_transicao_agendamento
    def anotar(agendamento, evento, opcoes):
        if evento.tipo == "CANCELADO":
            anotado.append(dict(opcoes))

    return anotado  # o conftest desfaz o registro ao fim de cada teste


def _combo_de(cliente):
    from catalogo.models import PlanoCombo
    from combos.servicos import registrar_venda

    plano = PlanoCombo.objects.get(nome="Combo Mensal")
    return registrar_venda(cliente=cliente, tipo="COMBO", forma_pagamento="PIX", plano=plano).combo


def direto(cliente, servicos, dias, hhmm, combo=False):
    return reservar(
        cliente=cliente,
        servico=servicos["drenagem"],
        inicio=quando(dias, hhmm),
        origem=Origem.PAINEL,
        combo_id=_combo_de(cliente).id if combo else None,  # combo real (Frente 5)
    )


def cancelar(api, ag, **corpo):
    corpo.setdefault("versao", ag.versao)
    return api.post(f"/api/agendamentos/{ag.pk}/cancelamento", corpo, format="json")


# ---- Caminho feliz ----------------------------------------------------------------------------------------


def test_cancelar_com_3_dias_de_antecedencia_nao_e_tardio(api_ana, cliente, servicos, recebido_pela_frente5):
    ag = direto(cliente, servicos, 3, "14:00", combo=True)

    resposta = cancelar(api_ana, ag, motivo="Cliente viajou")

    assert resposta.status_code == 200
    assert resposta.json()["status"] == S.CANCELADO
    assert resposta.json()["motivo"] == "Cliente viajou"
    assert recebido_pela_frente5 == [{"tardio": False, "debitar_tardio": True}]
    evento = ag.eventos.order_by("-versao").first()
    assert (evento.tipo, evento.autor, evento.motivo) == ("CANCELADO", "ANA", "Cliente viajou")


def test_cancelar_libera_o_horario_no_site(api, api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    data = quando(3).date().isoformat()

    def no_site():
        r = api.get("/api/publico/disponibilidade", {"servico": str(servicos["drenagem"].pk), "data": data})
        return {j["inicio"][11:16] for j in r.json()}

    assert "14:00" not in no_site()
    cancelar(api_ana, ag, motivo="Cliente pediu")
    assert "14:00" in no_site()


# ---- CT-26: cancelamento tardio (menos de 24 h) -----------------------------------------------------------


def test_ct26_tardio_com_combo_por_padrao_pede_o_debito(api_ana, cliente, servicos, recebido_pela_frente5):
    ag = direto(cliente, servicos, 0, "19:00", combo=True)  # hoje 19:00: faltam 9 h

    resposta = cancelar(api_ana, ag, motivo="Avisou em cima da hora")

    assert resposta.status_code == 200
    assert recebido_pela_frente5 == [{"tardio": True, "debitar_tardio": True}]


def test_ct26_tardio_com_combo_desmarcado_nao_pede_o_debito(
    api_ana, cliente, servicos, recebido_pela_frente5
):
    ag = direto(cliente, servicos, 0, "19:00", combo=True)

    resposta = cancelar(api_ana, ag, motivo="Emergência na família", debitar_tardio=False)

    assert resposta.status_code == 200
    assert recebido_pela_frente5 == [{"tardio": True, "debitar_tardio": False}]


# ---- Erros ------------------------------------------------------------------------------------------------


def test_cancelar_sem_motivo_responde_422(api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    for corpo in ({}, {"motivo": "   "}):
        resposta = cancelar(api_ana, ag, **corpo)
        assert resposta.status_code == 422
        assert "motivo" in resposta.json()["detalhes"]["campos"]
    ag.refresh_from_db()
    assert ag.status == S.CONFIRMADO


def test_cancelar_com_versao_desatualizada_responde_409(api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    resposta = cancelar(api_ana, ag, motivo="x", versao=ag.versao + 1)
    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "VERSAO_DESATUALIZADA"


def test_pedido_pendente_nao_se_cancela_pelo_painel_se_recusa(api_ana, cliente, servicos):
    ag = reservar(
        cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.SITE
    )
    resposta = cancelar(api_ana, ag, motivo="x")
    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "TRANSICAO_INVALIDA"


def test_cancelar_duas_vezes_a_segunda_e_recusada(api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    cancelar(api_ana, ag, motivo="x")
    ag.refresh_from_db()
    resposta = cancelar(api_ana, ag, motivo="x")
    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "TRANSICAO_INVALIDA"


def test_debitar_tardio_precisa_ser_booleano(api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    resposta = cancelar(api_ana, ag, motivo="x", debitar_tardio="talvez")
    assert resposta.status_code == 422


def test_cancelar_exige_a_ana(api, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    resposta = api.post(
        f"/api/agendamentos/{ag.pk}/cancelamento", {"versao": 1, "motivo": "x"}, format="json"
    )
    assert resposta.status_code in (401, 403)
    ag.refresh_from_db()
    assert ag.status == S.CONFIRMADO
