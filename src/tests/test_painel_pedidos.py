"""Pedidos pendentes do painel da Ana (Frente 4): RF-10, US-04, UC07, CT-14 e CT-15.

"Agora" fixo: segunda-feira, 02/11/2026, 10:00 (tests/utilagenda.py). Pedidos do site precisam de 3 h de
antecedência; expiram em min(criado + 24 h, início − 2 h) (RN-07).
"""

from datetime import timedelta

import pytest

from agenda.models import Agendamento, Origem, StatusAgendamento
from agenda.servicos import reservar
from core import relogio
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

S = StatusAgendamento


def pedido(cliente, servicos, dias, hhmm, chave="drenagem"):
    """Pedido feito pela cliente no site: nasce SOLICITADO, com prazo de expiração."""
    return reservar(cliente=cliente, servico=servicos[chave], inicio=quando(dias, hhmm), origem=Origem.SITE)


def direto(cliente, servicos, dias, hhmm, chave="drenagem"):
    """Agendamento lançado pela Ana: nasce CONFIRMADO e não é pedido pendente."""
    return reservar(cliente=cliente, servico=servicos[chave], inicio=quando(dias, hhmm), origem=Origem.PAINEL)


def aprovar(api, ag, **corpo):
    corpo.setdefault("versao", ag.versao)
    return api.post(f"/api/solicitacoes/{ag.pk}/aprovacao", corpo, format="json")


def recusar(api, ag, **corpo):
    corpo.setdefault("versao", ag.versao)
    return api.post(f"/api/solicitacoes/{ag.pk}/recusa", corpo, format="json")


# ---- Lista e contador (RF-10) ---------------------------------------------------------------------------------


def test_lista_so_pedidos_pendentes_ordenados_pelo_prazo_de_expiracao(api_ana, novo_cliente, servicos):
    # A ordem é pelo PRAZO, não pelo horário do atendimento: a sexta foi pedida antes e vence antes,
    # mesmo sendo depois da quinta na agenda.
    sexta = pedido(novo_cliente("Paula"), servicos, 4, "09:00")  # pedido às 10:00, expira terça 10:00
    with relogio.congelado(AGORA + timedelta(hours=3)):
        quinta = pedido(novo_cliente("Mariana"), servicos, 3, "14:00")  # pedido às 13:00, expira terça 13:00
    direto(novo_cliente("Carla"), servicos, 1, "09:00")  # lançado pela Ana: não é pedido

    resposta = api_ana.get("/api/solicitacoes")

    assert resposta.status_code == 200
    assert [p["codigo"] for p in resposta.json()] == [sexta.codigo, quinta.codigo]
    primeiro = resposta.json()[0]
    assert primeiro["cliente"]["nome"] == "Paula"  # a Ana vê quem pediu (só no painel, RN-25)
    assert primeiro["expira_em"] == "2026-11-03T10:00:00-03:00"
    assert primeiro["versao"] == 1  # a tela precisa dela para agir


def test_pedido_vencido_some_da_lista_e_do_contador_antes_mesmo_da_rotina(api_ana, cliente, servicos):
    pedido(cliente, servicos, 0, "13:00")  # expira hoje 11:00
    assert api_ana.get("/api/solicitacoes/contador").json() == {"pendentes": 1}

    with relogio.congelado(AGORA + timedelta(hours=1, minutes=30)):  # 11:30: venceu, a rotina ainda não rodou
        assert api_ana.get("/api/solicitacoes").json() == []
        assert api_ana.get("/api/solicitacoes/contador").json() == {"pendentes": 0}
    assert Agendamento.objects.get().status == S.SOLICITADO  # a lista não altera nada: só lê


def test_contador_conta_so_os_pendentes(api_ana, novo_cliente, servicos):
    pedido(novo_cliente(), servicos, 3, "14:00")
    pedido(novo_cliente(), servicos, 3, "16:00")
    recusado = pedido(novo_cliente(), servicos, 4, "09:00")
    recusar(api_ana, recusado, motivo="Agenda cheia")
    direto(novo_cliente(), servicos, 4, "14:00")

    assert api_ana.get("/api/solicitacoes/contador").json() == {"pendentes": 2}


def test_lista_recusa_outro_status(api_ana):
    resposta = api_ana.get("/api/solicitacoes", {"status": "CONFIRMADO"})
    assert resposta.status_code == 422
    assert resposta.json()["codigo"] == "VALIDACAO"
    assert "status" in resposta.json()["detalhes"]["campos"]


# ---- Aprovar (UC07) -------------------------------------------------------------------------------------------


def test_aprovar_confirma_e_registra_evento_da_ana(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")

    resposta = aprovar(api_ana, ag)

    assert resposta.status_code == 200
    assert resposta.json()["status"] == S.CONFIRMADO
    assert resposta.json()["versao"] == 2
    ag.refresh_from_db()
    assert ag.status == S.CONFIRMADO
    evento = ag.eventos.order_by("-versao").first()
    assert (evento.tipo, evento.autor, evento.status_anterior) == ("APROVADO", "ANA", S.SOLICITADO)
    assert api_ana.get("/api/solicitacoes/contador").json() == {"pendentes": 0}


def test_ct14_aprovar_pedido_expirado_responde_409_expirado(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 0, "13:00")  # expira hoje 11:00

    with relogio.congelado(AGORA + timedelta(hours=1, minutes=1)):  # expirou enquanto a Ana olhava a tela
        resposta = aprovar(api_ana, ag)

    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "EXPIRADO"
    ag.refresh_from_db()
    assert ag.status == S.SOLICITADO  # nada mudou; a rotina é quem marca EXPIRADO


def test_aprovar_com_versao_desatualizada_responde_409(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")

    resposta = aprovar(api_ana, ag, versao=ag.versao + 1)

    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "VERSAO_DESATUALIZADA"


def test_aprovar_exige_versao(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")

    resposta = api_ana.post(f"/api/solicitacoes/{ag.pk}/aprovacao", {}, format="json")

    assert resposta.status_code == 422
    assert "versao" in resposta.json()["detalhes"]["campos"]


def test_aprovar_duas_vezes_a_segunda_e_recusada(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")
    aprovar(api_ana, ag)
    ag.refresh_from_db()

    resposta = aprovar(api_ana, ag)  # versão atual, mas já está CONFIRMADO

    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "TRANSICAO_INVALIDA"


def test_aprovar_com_combo_e_recusado_ate_a_frente_5_existir(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")

    resposta = aprovar(api_ana, ag, combo_id="11111111-1111-1111-1111-111111111111")

    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "COMBO_INDISPONIVEL"
    ag.refresh_from_db()
    assert ag.status == S.SOLICITADO and ag.combo_id is None


def test_aprovar_agendamento_inexistente_responde_404(api_ana):
    resposta = api_ana.post(
        "/api/solicitacoes/00000000-0000-0000-0000-000000000000/aprovacao", {"versao": 1}, format="json"
    )
    assert resposta.status_code == 404
    assert resposta.json()["codigo"] == "NAO_ENCONTRADO"


# ---- Recusar (UC07 A1) ----------------------------------------------------------------------------------------


def test_ct15_recusar_sem_motivo_responde_422(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")

    for corpo in ({}, {"motivo": ""}, {"motivo": "   "}):
        resposta = recusar(api_ana, ag, **corpo)
        assert resposta.status_code == 422
        assert resposta.json()["codigo"] == "VALIDACAO"
        assert "motivo" in resposta.json()["detalhes"]["campos"]
    ag.refresh_from_db()
    assert ag.status == S.SOLICITADO


def test_ct15_recusar_com_motivo_libera_o_horario(api, api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 3, "14:00")
    quinta = quando(3).date().isoformat()

    def horarios_no_site():
        resposta = api.get(
            "/api/publico/disponibilidade", {"servico": str(servicos["drenagem"].pk), "data": quinta}
        )
        return {j["inicio"][11:16] for j in resposta.json()}

    assert "14:00" not in horarios_no_site()

    resposta = recusar(api_ana, ag, motivo="Curso nesse dia")

    assert resposta.status_code == 200
    assert resposta.json()["status"] == S.RECUSADO
    assert resposta.json()["motivo"] == "Curso nesse dia"
    assert "14:00" in horarios_no_site()  # o horário voltou para o site
    evento = Agendamento.objects.get().eventos.order_by("-versao").first()
    assert (evento.tipo, evento.autor, evento.motivo) == ("RECUSADO", "ANA", "Curso nesse dia")


def test_recusar_pedido_expirado_responde_409(api_ana, cliente, servicos):
    ag = pedido(cliente, servicos, 0, "13:00")

    with relogio.congelado(AGORA + timedelta(hours=2)):
        resposta = recusar(api_ana, ag, motivo="Sem horário")

    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "EXPIRADO"


# ---- Permissões (regra de ouro: sempre no servidor) -----------------------------------------------------------


@pytest.mark.parametrize(
    ("metodo", "rota"),
    [
        ("get", "/api/solicitacoes"),
        ("get", "/api/solicitacoes/contador"),
        ("post", "/api/solicitacoes/{id}/aprovacao"),
        ("post", "/api/solicitacoes/{id}/recusa"),
    ],
)
def test_rotas_do_painel_exigem_a_ana(api, cliente, servicos, metodo, rota):
    ag = pedido(cliente, servicos, 3, "14:00")

    resposta = getattr(api, metodo)(rota.format(id=ag.pk), {"versao": 1, "motivo": "x"}, format="json")

    assert resposta.status_code in (401, 403)
    ag.refresh_from_db()
    assert ag.status == S.SOLICITADO
