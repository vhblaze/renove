"""Ciclo de vida (RN-23, seção 6.3), remarcação e trilha de auditoria (RN-26): CT-14 a CT-17, CT-20, CT-26."""

from datetime import timedelta
from itertools import product

import pytest

from agenda.models import Agendamento, Autor, EventoAgendamento, Origem, StatusAgendamento
from agenda.servicos import remarcar, reservar
from agenda.transicoes import REGRAS, transicionar
from core import ganchos, relogio
from core.erros import ErroDominio
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

S, A = StatusAgendamento, Autor


def pedido(cliente, servicos, dias=3, hhmm="14:00", origem=Origem.SITE):
    return reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(dias, hhmm), origem=origem)


def confirmado(cliente, servicos, dias=3, hhmm="14:00"):
    return pedido(cliente, servicos, dias, hhmm, Origem.PAINEL)


def erro(chamada):
    with pytest.raises(ErroDominio) as e:
        chamada()
    return e.value.codigo


def forcar(ag, **campos):
    Agendamento.objects.filter(pk=ag.pk).update(**campos)
    ag.refresh_from_db()
    return ag


# ---- A tabela da seção 6.3, inteira ---------------------------------------------------------------


def test_matriz_so_as_transicoes_da_tabela_sao_aceitas(cliente, servicos):
    """Para TODA combinação (de, para, autor) fora da tabela, o servidor recusa (RN-23)."""
    permitidas = {(de, para, autor) for (de, para), (_, autores) in REGRAS.items() for autor in autores}
    for de, para, autor in product(S, S, A):
        if (de, para, autor) in permitidas:
            continue
        ag = confirmado(cliente, servicos, hhmm="14:00")
        forcar(ag, status=de, expira_em=AGORA + timedelta(days=1))  # SOLICITADO ainda válido
        # quem tenta agir sobre um pedido expirado recebe EXPIRADO; o resto, TRANSICAO_INVALIDA
        esperado = {"EXPIRADO"} if (de == S.EXPIRADO and para != S.EXPIRADO) else {"TRANSICAO_INVALIDA", "EXPIRADO"}
        assert erro(lambda ag=ag, para=para, autor=autor: transicionar(ag.pk, para, autor=autor, motivo="x")) in esperado, (de, para, autor)
        ag.refresh_from_db()
        assert ag.status == de and ag.versao == 1  # nada mudou
        Agendamento.objects.filter(pk=ag.pk).update(status=S.CANCELADO)  # libera o horário para a próxima rodada


def test_terminais_nao_saem_do_lugar(cliente, servicos):
    for terminal in (S.REALIZADO, S.RECUSADO, S.CANCELADO):
        ag = forcar(confirmado(cliente, servicos, hhmm="09:00"), status=terminal)
        for para in S:
            assert erro(lambda ag=ag, p=para: transicionar(ag.pk, p, autor=A.ANA, motivo="x")) == "TRANSICAO_INVALIDA"
        Agendamento.objects.filter(pk=ag.pk).update(status=S.CANCELADO)


# ---- Aprovar, recusar, expirar -----------------------------------------------------------------


def test_ana_aprova_o_pedido(cliente, servicos):
    ag = pedido(cliente, servicos)
    ag = transicionar(ag.pk, S.CONFIRMADO, autor=A.ANA, versao=1)
    assert ag.status == S.CONFIRMADO and ag.versao == 2
    evento = ag.eventos.latest("versao")
    assert (evento.tipo, evento.status_anterior, evento.status_novo, evento.autor) == ("APROVADO", "SOLICITADO", "CONFIRMADO", "ANA")


def test_a_cliente_nao_aprova_o_proprio_pedido(cliente, servicos):
    assert erro(lambda: transicionar(pedido(cliente, servicos).pk, S.CONFIRMADO, autor=A.CLIENTE)) == "TRANSICAO_INVALIDA"


def test_ct14_aprovar_pedido_vencido_da_409_expirado(cliente, servicos):
    ag = pedido(cliente, servicos)
    with relogio.congelado(ag.expira_em):
        assert erro(lambda: transicionar(ag.pk, S.CONFIRMADO, autor=A.ANA)) == "EXPIRADO"
    ag.refresh_from_db()
    assert ag.status == S.SOLICITADO  # quem muda para EXPIRADO é a rotina, não a tentativa


def test_ct14_aprovar_pedido_ja_expirado_pela_rotina_tambem_da_409_expirado(cliente, servicos):
    ag = forcar(pedido(cliente, servicos), status=S.EXPIRADO)
    assert erro(lambda: transicionar(ag.pk, S.CONFIRMADO, autor=A.ANA)) == "EXPIRADO"
    assert erro(lambda: transicionar(ag.pk, S.CANCELADO, autor=A.CLIENTE)) == "EXPIRADO"


def test_ct15_recusar_exige_motivo_422_e_libera_o_horario(cliente, novo_cliente, servicos):
    ag = pedido(cliente, servicos)
    with pytest.raises(ErroDominio) as e:
        transicionar(ag.pk, S.RECUSADO, autor=A.ANA, motivo="   ")
    assert (e.value.codigo, e.value.status) == ("VALIDACAO", 422)
    ag = transicionar(ag.pk, S.RECUSADO, autor=A.ANA, motivo="Estarei de folga")
    assert ag.status == S.RECUSADO and ag.motivo == "Estarei de folga"
    assert pedido(novo_cliente("Outra"), servicos)  # horário livre de novo


def test_pedido_ainda_valido_nao_pode_ser_marcado_expirado(cliente, servicos):
    ag = pedido(cliente, servicos)
    assert erro(lambda: transicionar(ag.pk, S.EXPIRADO, autor=A.SISTEMA)) == "TRANSICAO_INVALIDA"
    assert erro(lambda: transicionar(ag.pk, S.EXPIRADO, autor=A.ANA)) == "TRANSICAO_INVALIDA"


# ---- Cancelamento pela cliente (RN-12) ----------------------------------------------------------


def test_ct16_cliente_cancela_confirmado_com_25h_aceito_e_com_23h_recusado(cliente, novo_cliente, servicos):
    com_25h = confirmado(cliente, servicos, dias=1, hhmm="09:00")  # 23 h depois das 10:00 de hoje... ajustado abaixo
    forcar(com_25h, inicio=AGORA + timedelta(hours=25), fim=AGORA + timedelta(hours=26), ocupa_ate=AGORA + timedelta(hours=26, minutes=10))
    assert transicionar(com_25h.pk, S.CANCELADO, autor=A.CLIENTE).status == S.CANCELADO

    com_23h = confirmado(novo_cliente("Outra"), servicos, dias=2, hhmm="09:00")
    forcar(com_23h, inicio=AGORA + timedelta(hours=23), fim=AGORA + timedelta(hours=24), ocupa_ate=AGORA + timedelta(hours=24, minutes=10))
    assert erro(lambda: transicionar(com_23h.pk, S.CANCELADO, autor=A.CLIENTE)) == "FORA_DO_PRAZO"
    com_23h.refresh_from_db()
    assert com_23h.status == S.CONFIRMADO


def test_cancelar_com_exatamente_24h_ainda_vale(cliente, servicos):
    ag = forcar(confirmado(cliente, servicos), inicio=AGORA + timedelta(hours=24), fim=AGORA + timedelta(hours=25), ocupa_ate=AGORA + timedelta(hours=25, minutes=10))
    assert transicionar(ag.pk, S.CANCELADO, autor=A.CLIENTE).status == S.CANCELADO


def test_ct17_pedido_solicitado_cancela_ate_uma_hora_antes_do_inicio(cliente, servicos):
    ag = pedido(cliente, servicos)
    forcar(ag, inicio=AGORA + timedelta(hours=1), fim=AGORA + timedelta(hours=2), ocupa_ate=AGORA + timedelta(hours=2, minutes=10),
           expira_em=AGORA + timedelta(minutes=30))
    assert transicionar(ag.pk, S.CANCELADO, autor=A.CLIENTE).status == S.CANCELADO


def test_cliente_nao_cancela_depois_do_inicio(cliente, servicos):
    ag = pedido(cliente, servicos)
    with relogio.congelado(ag.inicio):
        forcar(ag, expira_em=ag.inicio + timedelta(days=1))
        assert erro(lambda: transicionar(ag.pk, S.CANCELADO, autor=A.CLIENTE)) == "FORA_DO_PRAZO"


# ---- Cancelamento pela Ana e "tardio" (RN-13, CT-26) -------------------------------------------------


def capturar_opcoes():
    vistos = []
    ganchos.apos_transicao_agendamento(lambda ag, evento, opcoes: vistos.append((evento.tipo, dict(opcoes))))
    return vistos


def test_ana_cancela_exigindo_motivo(cliente, servicos):
    ag = confirmado(cliente, servicos)
    assert erro(lambda: transicionar(ag.pk, S.CANCELADO, autor=A.ANA)) == "VALIDACAO"
    assert transicionar(ag.pk, S.CANCELADO, autor=A.ANA, motivo="Cliente avisou").motivo == "Cliente avisou"


def test_ct26_cancelamento_com_menos_de_24h_e_tardio_e_a_ana_pode_desmarcar(cliente, novo_cliente, servicos):
    vistos = capturar_opcoes()
    a = forcar(confirmado(cliente, servicos), inicio=AGORA + timedelta(hours=10), fim=AGORA + timedelta(hours=11), ocupa_ate=AGORA + timedelta(hours=11, minutes=10))
    transicionar(a.pk, S.CANCELADO, autor=A.ANA, motivo="Imprevisto")
    b = forcar(confirmado(novo_cliente("Outra"), servicos, dias=2, hhmm="09:00"), inicio=AGORA + timedelta(hours=10), fim=AGORA + timedelta(hours=11), ocupa_ate=AGORA + timedelta(hours=11, minutes=10))
    transicionar(b.pk, S.CANCELADO, autor=A.ANA, motivo="Imprevisto", debitar_tardio=False)
    cancelamentos = [v for v in vistos if v[0] == "CANCELADO"]
    assert cancelamentos == [
        ("CANCELADO", {"tardio": True, "debitar_tardio": True}),  # padrão P-07: debita
        ("CANCELADO", {"tardio": True, "debitar_tardio": False}),  # a Ana desmarcou
    ]


def test_cancelamento_com_3_dias_nao_e_tardio(cliente, servicos):
    vistos = capturar_opcoes()
    ag = confirmado(cliente, servicos)
    transicionar(ag.pk, S.CANCELADO, autor=A.ANA, motivo="Imprevisto")
    assert vistos[-1] == ("CANCELADO", {"tardio": False, "debitar_tardio": True})


# ---- Realizado, falta e correção (RN-14, RN-15) -----------------------------------------------------


def test_realizado_e_falta_so_a_partir_do_inicio(cliente, servicos):
    ag = confirmado(cliente, servicos)
    assert erro(lambda: transicionar(ag.pk, S.REALIZADO, autor=A.ANA)) == "AINDA_NAO_COMECOU"
    assert erro(lambda: transicionar(ag.pk, S.NAO_COMPARECEU, autor=A.ANA)) == "AINDA_NAO_COMECOU"
    with relogio.congelado(ag.inicio):
        assert transicionar(ag.pk, S.REALIZADO, autor=A.ANA).status == S.REALIZADO


def test_falta_e_correcao_para_realizado_com_motivo(cliente, servicos):
    ag = confirmado(cliente, servicos)
    with relogio.congelado(ag.inicio + timedelta(minutes=5)):
        ag = transicionar(ag.pk, S.NAO_COMPARECEU, autor=A.ANA)
        assert [e.tipo for e in ag.eventos.all()] == ["CRIADO", "FALTA"]
        assert erro(lambda: transicionar(ag.pk, S.REALIZADO, autor=A.ANA)) == "VALIDACAO"  # correção exige motivo
        ag = transicionar(ag.pk, S.REALIZADO, autor=A.ANA, motivo="Marquei falta por engano")
    assert ag.status == S.REALIZADO and ag.eventos.latest("versao").tipo == "CORRECAO"


def test_so_a_ana_marca_realizado_ou_falta(cliente, servicos):
    ag = confirmado(cliente, servicos)
    with relogio.congelado(ag.inicio):
        for autor in (A.CLIENTE, A.SISTEMA):
            assert erro(lambda a=autor: transicionar(ag.pk, S.REALIZADO, autor=a)) == "TRANSICAO_INVALIDA"


# ---- Controle de versão (CT-20) -----------------------------------------------------------------------


def test_ct20_segunda_tela_com_versao_antiga_recebe_versao_desatualizada(cliente, servicos):
    ag = confirmado(cliente, servicos)
    with relogio.congelado(ag.inicio):
        transicionar(ag.pk, S.REALIZADO, autor=A.ANA, versao=1)  # 1ª aba
        assert erro(lambda: transicionar(ag.pk, S.REALIZADO, autor=A.ANA, versao=1)) == "VERSAO_DESATUALIZADA"  # 2ª aba
    assert Agendamento.objects.get(pk=ag.pk).versao == 2  # um único incremento


def test_versao_sobe_a_cada_mudanca(cliente, servicos):
    ag = pedido(cliente, servicos)
    assert ag.versao == 1
    ag = transicionar(ag.pk, S.CONFIRMADO, autor=A.ANA)
    assert ag.versao == 2
    ag = remarcar(ag.pk, quando(3, "16:00"))
    assert ag.versao == 3


def test_agendamento_inexistente_da_404(cliente):
    import uuid

    with pytest.raises(ErroDominio) as e:
        transicionar(uuid.uuid4(), S.CONFIRMADO, autor=A.ANA)
    assert (e.value.codigo, e.value.status) == ("NAO_ENCONTRADO", 404)


# ---- Ganchos transacionais (D-08) ---------------------------------------------------------------------


def test_gancho_que_veta_desfaz_a_transicao_e_o_evento(cliente, servicos):
    ag = confirmado(cliente, servicos)
    eventos_antes = EventoAgendamento.objects.count()

    def debito_falhou(agendamento, evento, opcoes):
        raise ErroDominio("COMBO_INDISPONIVEL", "Sem saldo.")

    ganchos.apos_transicao_agendamento(debito_falhou)
    with relogio.congelado(ag.inicio):
        assert erro(lambda: transicionar(ag.pk, S.REALIZADO, autor=A.ANA)) == "COMBO_INDISPONIVEL"
    ag.refresh_from_db()
    assert ag.status == S.CONFIRMADO and ag.versao == 1  # nunca "realizado" sem o débito (D-08)
    assert EventoAgendamento.objects.count() == eventos_antes


def test_gancho_recebe_agendamento_ja_atualizado(cliente, servicos):
    vistos = []
    ganchos.apos_transicao_agendamento(lambda ag, evento, opcoes: vistos.append((ag.status, ag.versao, evento.status_novo)))
    ag = pedido(cliente, servicos)
    transicionar(ag.pk, S.CONFIRMADO, autor=A.ANA)
    assert vistos == [("SOLICITADO", 1, "SOLICITADO"), ("CONFIRMADO", 2, "CONFIRMADO")]


# ---- Remarcação (D-05, US-08) ----------------------------------------------------------------------------


def test_ana_remarca_um_confirmado(cliente, servicos):
    ag = confirmado(cliente, servicos, hhmm="14:00")
    ag = remarcar(ag.pk, quando(4, "10:00"), motivo="Pedido da cliente")
    assert (ag.inicio, ag.fim, ag.ocupa_ate, ag.status) == (quando(4, "10:00"), quando(4, "11:00"), quando(4, "11:10"), S.CONFIRMADO)
    evento = ag.eventos.latest("versao")
    assert evento.tipo == "REMARCADO" and evento.autor == A.ANA
    assert "05/11 14:00 → 06/11 10:00" in evento.motivo and "Pedido da cliente" in evento.motivo


def test_remarcar_libera_o_horario_antigo(cliente, novo_cliente, servicos):
    ag = confirmado(cliente, servicos, hhmm="14:00")
    remarcar(ag.pk, quando(4, "10:00"))
    assert confirmado(novo_cliente("Outra"), servicos, hhmm="14:00")


def test_remarcar_para_horario_ocupado_da_conflito_e_nada_muda(cliente, novo_cliente, servicos):
    ag = confirmado(cliente, servicos, hhmm="14:00")
    confirmado(novo_cliente("Outra"), servicos, hhmm="16:00")
    assert erro(lambda: remarcar(ag.pk, quando(3, "15:30"))) == "HORARIO_OCUPADO"  # colaria no das 16:00
    ag.refresh_from_db()
    assert ag.inicio == quando(3, "14:00") and ag.versao == 1


def test_remarcar_pode_se_sobrepor_ao_proprio_horario(cliente, servicos):
    ag = confirmado(cliente, servicos, hhmm="14:00")
    assert remarcar(ag.pk, quando(3, "14:30")).inicio == quando(3, "14:30")


def test_remarcar_exige_funcionamento_e_confirmado(cliente, servicos):
    ag = confirmado(cliente, servicos)
    assert erro(lambda: remarcar(ag.pk, quando(3, "19:30"))) == "FORA_DO_FUNCIONAMENTO"
    assert erro(lambda: remarcar(ag.pk, quando(6, "10:00"))) == "FORA_DO_FUNCIONAMENTO"  # domingo
    p = pedido(cliente, servicos, hhmm="09:00")
    assert erro(lambda: remarcar(p.pk, quando(3, "11:00"))) == "TRANSICAO_INVALIDA"  # só confirmado
    assert erro(lambda: remarcar(ag.pk, quando(3, "11:00"), versao=99)) == "VERSAO_DESATUALIZADA"


def test_gancho_pode_vetar_remarcacao_us08(cliente, servicos):
    vistos = []

    def combo_nao_cobre(agendamento, evento, opcoes):
        if evento.tipo == "REMARCADO":
            vistos.append(opcoes["inicio_anterior"])
            raise ErroDominio("COMBO_NAO_COBRE_DATA", "O combo não cobre a nova data.")

    ag = confirmado(cliente, servicos, hhmm="14:00")
    ganchos.apos_transicao_agendamento(combo_nao_cobre)
    assert erro(lambda: remarcar(ag.pk, quando(4, "10:00"))) == "COMBO_NAO_COBRE_DATA"
    assert vistos == [quando(3, "14:00")]
    ag.refresh_from_db()
    assert ag.inicio == quando(3, "14:00")  # voltou tudo


# ---- Trilha de auditoria imutável (RN-26, RNF-17) -------------------------------------------------------


def test_evento_e_imutavel(cliente, servicos):
    evento = pedido(cliente, servicos).eventos.get()
    evento.motivo = "adulterado"
    with pytest.raises(RuntimeError):
        evento.save()
    with pytest.raises(RuntimeError):
        evento.delete()
    assert EventoAgendamento.objects.get(pk=evento.pk).motivo == ""


def test_toda_mudanca_gera_exatamente_um_evento(cliente, servicos):
    ag = pedido(cliente, servicos)
    ag = transicionar(ag.pk, S.CONFIRMADO, autor=A.ANA)
    ag = remarcar(ag.pk, quando(4, "10:00"))
    with relogio.congelado(ag.inicio):
        transicionar(ag.pk, S.NAO_COMPARECEU, autor=A.ANA)
        transicionar(ag.pk, S.REALIZADO, autor=A.ANA, motivo="engano")
    tipos = [e.tipo for e in ag.eventos.all()]
    assert tipos == ["CRIADO", "APROVADO", "REMARCADO", "FALTA", "CORRECAO"]
    assert ag.eventos.count() == Agendamento.objects.get(pk=ag.pk).versao  # 1 evento por versão
