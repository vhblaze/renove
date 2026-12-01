"""Bloqueios (RF-12, RN-24, UC09) e o gancho de funcionamento (RF-28, CT-32), ponta a ponta."""

from datetime import timedelta

import pytest

from agenda import bloqueios
from agenda.disponibilidade import horarios_livres
from agenda.models import Agendamento, Autor, Bloqueio, Origem, StatusAgendamento
from agenda.servicos import reservar
from agenda.transicoes import transicionar
from core import relogio
from core.erros import ErroDominio
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]


def reservar_direto(cliente, servico, dias, hhmm):
    return reservar(cliente=cliente, servico=servico, inicio=quando(dias, hhmm), origem=Origem.PAINEL)


def erro(chamada):
    with pytest.raises(ErroDominio) as e:
        chamada()
    return e.value


# ---- Atalhos (UC09) ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("atalho", "de", "ate"),
    [("manha", "08:00", "12:00"), ("tarde", "12:00", "20:00")],
)
def test_atalhos_manha_e_tarde(atalho, de, ate):
    dia = (AGORA + timedelta(days=3)).date()
    assert bloqueios.periodo_do_atalho(dia, atalho) == (quando(3, de), quando(3, ate))


def test_atalho_dia_inteiro_cobre_o_dia_todo():
    dia = (AGORA + timedelta(days=3)).date()
    inicio, fim = bloqueios.periodo_do_atalho(dia, "dia_inteiro")
    assert inicio == quando(3, "00:00") and fim == quando(4, "00:00")


def test_atalho_desconhecido_e_422():
    e = erro(lambda: bloqueios.periodo_do_atalho(AGORA.date(), "noite"))
    assert (e.codigo, e.status) == ("VALIDACAO", 422)


# ---- Efeito na disponibilidade (US-05) -----------------------------------------------------------------


def test_bloquear_a_tarde_tira_os_horarios_de_12_as_20(servicos):
    quinta = (AGORA + timedelta(days=3)).date()
    bloqueios.criar_bloqueio(*bloqueios.periodo_do_atalho(quinta, "tarde"), motivo="Curso")
    horas = {j.inicio.strftime("%H:%M") for j in horarios_livres(servicos["drenagem"], quinta)}
    assert horas and max(horas) == "11:00"  # nenhum início depois das 11:00 (terminaria às 12:00)
    assert not any("12:00" <= h < "20:00" for h in horas)


def test_remover_o_bloqueio_devolve_os_horarios(servicos):
    quinta = (AGORA + timedelta(days=3)).date()
    antes = horarios_livres(servicos["drenagem"], quinta)
    b = bloqueios.criar_bloqueio(*bloqueios.periodo_do_atalho(quinta, "dia_inteiro"))
    assert horarios_livres(servicos["drenagem"], quinta) == []
    bloqueios.remover_bloqueio(b.pk)
    assert horarios_livres(servicos["drenagem"], quinta) == antes


# ---- RN-24: bloqueio não derruba agendamento ----------------------------------------------------------------


def test_bloqueio_sobre_confirmado_e_recusado_e_lista_o_conflito(cliente, servicos):
    ag = reservar_direto(cliente, servicos["drenagem"], 3, "15:00")
    e = erro(lambda: bloqueios.criar_bloqueio(*bloqueios.periodo_do_atalho(AGORA.date() + timedelta(days=3), "tarde")))
    assert (e.codigo, e.status) == ("BLOQUEIO_CONFLITA", 409)
    assert e.detalhes["agendamentos"] == [
        {"codigo": ag.codigo, "inicio": quando(3, "15:00").isoformat(), "servico": "Drenagem Linfática", "status": "CONFIRMADO"}
    ]
    assert Bloqueio.objects.count() == 0  # nada foi criado


def test_bloqueio_sobre_pedido_pendente_tambem_e_recusado(cliente, servicos):
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.SITE)
    assert erro(lambda: bloqueios.criar_bloqueio(quando(3, "13:00"), quando(3, "15:00"))).codigo == "BLOQUEIO_CONFLITA"


def test_bloqueio_nao_e_barrado_por_pedido_vencido_nem_por_historico(cliente, novo_cliente, servicos):
    vencido = reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.SITE)
    realizado = reservar_direto(novo_cliente("Outra"), servicos["drenagem"], 4, "14:00")
    Agendamento.objects.filter(pk=realizado.pk).update(status=StatusAgendamento.REALIZADO)
    with relogio.congelado(vencido.expira_em + timedelta(minutes=1)):
        assert bloqueios.criar_bloqueio(quando(3, "13:00"), quando(3, "15:00"))  # o pedido já venceu
    assert bloqueios.criar_bloqueio(quando(4, "13:00"), quando(4, "15:00"))  # REALIZADO não impede


def test_cancelar_antes_permite_bloquear(cliente, servicos):
    ag = reservar_direto(cliente, servicos["drenagem"], 3, "14:00")
    transicionar(ag.pk, StatusAgendamento.CANCELADO, autor=Autor.ANA, motivo="Remarcado")
    assert bloqueios.criar_bloqueio(quando(3, "13:00"), quando(3, "15:00"))


def test_bloqueio_encostado_no_atendimento_nao_exige_intervalo(cliente, servicos):  # D-07
    reservar_direto(cliente, servicos["drenagem"], 3, "14:00")  # 14:00–15:00
    assert bloqueios.criar_bloqueio(quando(3, "15:00"), quando(3, "16:00"))
    assert bloqueios.criar_bloqueio(quando(3, "13:00"), quando(3, "14:00"))


def test_validacoes_do_bloqueio(cliente):
    assert erro(lambda: bloqueios.criar_bloqueio(quando(3, "14:00"), quando(3, "14:00"))).status == 422
    assert erro(lambda: bloqueios.criar_bloqueio(quando(3, "15:00"), quando(3, "14:00"))).status == 422
    assert erro(lambda: bloqueios.criar_bloqueio(quando(3, "14:00").replace(tzinfo=None), quando(3, "15:00"))).status == 422


def test_remover_bloqueio_inexistente_da_404():
    import uuid

    e = erro(lambda: bloqueios.remover_bloqueio(uuid.uuid4()))
    assert (e.codigo, e.status) == ("NAO_ENCONTRADO", 404)


# ---- CT-32 / US-11: mudar o funcionamento com agendamentos afetados --------------------------------------------


def put_funcionamento(api_ana, sabado_fecha):
    periodos = [{"dia_semana": d, "inicio": "08:00", "fim": "20:00"} for d in range(5)]
    periodos.append({"dia_semana": 5, "inicio": "08:00", "fim": sabado_fecha})
    return api_ana.put("/api/configuracao", {"funcionamento": periodos}, format="json")


def test_ct32_fechar_sabado_as_18h_com_agendamento_as_19h_e_recusado_listando_o_afetado(api_ana, cliente, servicos):
    ag = reservar_direto(cliente, servicos["drenagem"], 5, "19:00")  # sábado 07/11, 19:00–20:00
    resposta = put_funcionamento(api_ana, "18:00")
    assert resposta.status_code == 409
    corpo = resposta.json()
    assert corpo["codigo"] == "AGENDAMENTOS_AFETADOS"
    assert [a["codigo"] for a in corpo["detalhes"]["agendamentos"]] == [ag.codigo]
    assert api_ana.get("/api/configuracao").json()["funcionamento"][5]["fim"] == "20:00"  # nada mudou


def test_fechar_depois_do_ultimo_agendamento_e_aceito(api_ana, cliente, servicos):
    reservar_direto(cliente, servicos["drenagem"], 5, "19:00")
    assert put_funcionamento(api_ana, "20:00").status_code == 200  # igual ao atual: nem consulta
    reservar_direto(cliente, servicos["drenagem"], 5, "10:00")
    assert api_ana.put("/api/configuracao", {"funcionamento": [{"dia_semana": d, "inicio": "08:00", "fim": "20:00"} for d in range(6)]},
                       format="json").status_code == 200


def test_pedido_vencido_passado_e_cancelado_nao_impedem_a_mudanca(api_ana, cliente, novo_cliente, servicos):
    vencido = reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(5, "19:00"), origem=Origem.SITE)
    cancelado = reservar_direto(novo_cliente("Outra"), servicos["drenagem"], 5, "17:00")
    Agendamento.objects.filter(pk=cancelado.pk).update(status=StatusAgendamento.CANCELADO)
    with relogio.congelado(vencido.expira_em + timedelta(minutes=1)):
        assert put_funcionamento(api_ana, "16:00").status_code == 200


def test_mudanca_de_funcionamento_considera_o_dia_da_semana_certo(api_ana, cliente, servicos):
    reservar_direto(cliente, servicos["drenagem"], 4, "19:00")  # SEXTA 19:00
    corpo = put_funcionamento(api_ana, "18:00")  # só o sábado fecha cedo: sexta não é afetada
    assert corpo.status_code == 200


def test_domingo_aberto_nao_afeta_ninguem_e_fechar_dia_com_agendamento_e_recusado(api_ana, cliente, servicos):
    reservar_direto(cliente, servicos["drenagem"], 0, "17:00")  # hoje, segunda
    sem_segunda = [{"dia_semana": d, "inicio": "08:00", "fim": "20:00"} for d in range(1, 6)]
    resposta = api_ana.put("/api/configuracao", {"funcionamento": sem_segunda}, format="json")
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "AGENDAMENTOS_AFETADOS"
