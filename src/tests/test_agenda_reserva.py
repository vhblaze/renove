"""Pedido e agendamento direto sob trava (RN-01, 02, 04 a 08, 10, 22; CT-01 a CT-04, CT-10, CT-12)."""

from datetime import timedelta

import pytest

from agenda.models import (
    Agendamento,
    Autor,
    Bloqueio,
    EventoAgendamento,
    Origem,
    StatusAgendamento,
)
from agenda.servicos import expirar_vencidos, localizar_conflitos, reservar
from agenda.transicoes import transicionar
from catalogo.models import Servico
from configuracao.models import Configuracao
from core import ganchos, relogio
from core.erros import ErroDominio
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

SITE, PAINEL = Origem.SITE, Origem.PAINEL


def pedir(cliente, servico, inicio, origem=SITE, **extra):
    return reservar(cliente=cliente, servico=servico, inicio=inicio, origem=origem, **extra)


def codigo_do_erro(chamada):
    with pytest.raises(ErroDominio) as erro:
        chamada()
    return erro.value.codigo, erro.value.status


# ---- Criação: situação, expiração, cópia do serviço, evento ----------------------------------------


def test_pedido_do_site_nasce_solicitado_e_expira(cliente, servicos):  # RN-04, RN-07
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    assert ag.status == StatusAgendamento.SOLICITADO and ag.origem == SITE
    assert ag.fim == quando(3, "15:00") and ag.ocupa_ate == quando(3, "15:10")
    assert ag.expira_em == AGORA + timedelta(hours=24)  # 24 h depois de criado (mais cedo que início − 2 h)
    assert len(ag.codigo) == 8 and ag.versao == 1


def test_ct12_expira_duas_horas_antes_do_inicio_se_vier_antes_das_24h(cliente, servicos):
    """Pedido criado às 10:00 de segunda para terça às 09:00: expira terça 07:00 (início − 2 h)."""
    ag = pedir(cliente, servicos["drenagem"], quando(1, "09:00"))
    assert ag.expira_em == quando(1, "07:00")


def test_o_relogio_do_cliente_nao_interfere_expira_pelo_relogio_do_servidor(cliente, servicos):
    ag = pedir(cliente, servicos["drenagem"], quando(2, "09:00"))
    assert ag.expira_em == AGORA + timedelta(hours=24)


def test_agendamento_direto_da_ana_nasce_confirmado_sem_expiracao(cliente, servicos):  # RN-10
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"), PAINEL)
    assert ag.status == StatusAgendamento.CONFIRMADO and ag.expira_em is None


def test_ana_agenda_sem_antecedencia_nem_horizonte_nem_grade(cliente, servicos):  # RN-10
    assert pedir(cliente, servicos["drenagem"], AGORA + timedelta(hours=1), PAINEL)
    assert pedir(cliente, servicos["drenagem"], quando(91, "09:10"), PAINEL)  # 91 dias à frente (segunda), 09:10


def test_nome_duracao_e_preco_sao_copiados_ct31(cliente, servicos):  # RN-03, RN-21
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    servico = servicos["drenagem"]
    servico.preco_avulso_centavos, servico.duracao_min, servico.nome = 10000, 45, "Drenagem Nova"
    servico.save()
    ag.refresh_from_db()
    assert (ag.servico_nome, ag.duracao_min, ag.preco_centavos) == ("Drenagem Linfática", 60, 9000)


def test_criacao_gera_evento_com_autor(cliente, servicos):  # RN-26
    do_site = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    da_ana = pedir(cliente, servicos["drenagem"], quando(3, "16:00"), PAINEL)
    e1, e2 = do_site.eventos.get(), da_ana.eventos.get()
    assert (e1.tipo, e1.autor, e1.status_anterior, e1.status_novo) == ("CRIADO", Autor.CLIENTE, None, "SOLICITADO")
    assert (e2.autor, e2.status_novo) == (Autor.ANA, "CONFIRMADO")


def test_preferencia_e_observacao_ficam_no_pedido(cliente, servicos):  # D-09, UC02 A5
    ag = pedir(cliente, servicos["relaxante"], quando(3, "14:00"), preferencia="pedras quentes", observacao="Nome informado: Mari")
    ag.refresh_from_db()
    assert (ag.preferencia, ag.observacao) == ("pedras quentes", "Nome informado: Mari")


# ---- Janela do site (RN-05), grade e funcionamento (RN-02) -----------------------------------------


@pytest.mark.parametrize(
    "inicio",
    [AGORA + timedelta(hours=2, minutes=30), quando(0, "12:30"), quando(31, "09:00")],
    ids=["menos de 3 h", "hoje 12:30", "alem de 30 dias"],
)
def test_pedido_fora_da_janela_e_recusado_422(cliente, servicos, inicio):  # RN-05
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], inicio)) == ("FORA_DA_JANELA", 422)


def test_pedido_no_limite_de_3_horas_e_aceito(cliente, servicos):
    assert pedir(cliente, servicos["drenagem"], quando(0, "13:00"))


def test_pedido_fora_da_grade_de_30_minutos_e_recusado(cliente, servicos):
    codigo, status = codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "09:15")))
    assert (codigo, status) == ("VALIDACAO", 422)


def test_horario_sem_fuso_ou_com_segundos_e_recusado(cliente, servicos):
    sem_fuso = quando(3, "09:00").replace(tzinfo=None)
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], sem_fuso))[0] == "VALIDACAO"
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "09:00").replace(second=5)))[0] == "VALIDACAO"


def test_ct01_drenagem_as_19h_termina_as_20h_e_vale(cliente, servicos):
    assert pedir(cliente, servicos["drenagem"], quando(3, "19:00")).fim == quando(3, "20:00")


def test_ct02_renascer_as_19h_e_recusado_422_mesmo_forcando_pela_api(cliente, servicos):
    for origem in (SITE, PAINEL):
        assert codigo_do_erro(lambda o=origem: pedir(cliente, servicos["renascer"], quando(3, "19:00"), o)) == (
            "FORA_DO_FUNCIONAMENTO",
            422,
        )


def test_domingo_fechado_e_recusado(cliente, servicos):
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(6, "10:00"), PAINEL))[0] == "FORA_DO_FUNCIONAMENTO"


def test_mudar_o_funcionamento_vale_para_as_novas_reservas(cliente, servicos):
    from configuracao.models import FuncionamentoPeriodo

    FuncionamentoPeriodo.objects.filter(dia_semana=3).update(fim="18:00")  # quinta fecha às 18:00
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "17:30")))[0] == "FORA_DO_FUNCIONAMENTO"


def test_servico_inativo_nao_pode_ser_reservado(cliente, servicos):
    Servico.objects.filter(pk=servicos["drenagem"].pk).update(ativo=False)
    servicos["drenagem"].refresh_from_db()
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "14:00"))) == ("SERVICO_INDISPONIVEL", 422)


# ---- RN-01: sem sobreposição, com intervalo nos dois lados -------------------------------------------


def test_mesmo_horario_duas_vezes_da_conflito_409(cliente, novo_cliente, servicos):
    pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    assert codigo_do_erro(lambda: pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00"))) == ("HORARIO_OCUPADO", 409)


def test_ct03_encostado_depois_do_atendimento_falta_intervalo(cliente, novo_cliente, servicos):
    pedir(cliente, servicos["drenagem"], quando(3, "14:00"))  # 14:00–15:00
    outra = novo_cliente("Outra")
    assert codigo_do_erro(lambda: pedir(outra, servicos["drenagem"], quando(3, "15:00"), PAINEL))[0] == "HORARIO_OCUPADO"
    assert codigo_do_erro(lambda: pedir(outra, servicos["drenagem"], quando(3, "15:09"), PAINEL))[0] == "HORARIO_OCUPADO"
    assert pedir(outra, servicos["drenagem"], quando(3, "15:10"), PAINEL)  # exatamente 10 min depois vale
    assert pedir(outra, servicos["drenagem"], quando(3, "17:30"))  # e um horário da grade do site, bem depois


def test_ct04_encostado_antes_do_proximo_atendimento_falta_intervalo(cliente, novo_cliente, servicos):
    pedir(cliente, servicos["drenagem"], quando(3, "16:00"))
    outra = novo_cliente("Outra")
    assert codigo_do_erro(lambda: pedir(outra, servicos["drenagem"], quando(3, "15:00")))[0] == "HORARIO_OCUPADO"
    assert codigo_do_erro(lambda: pedir(outra, servicos["drenagem"], quando(3, "14:51"), PAINEL))[0] == "HORARIO_OCUPADO"
    assert pedir(outra, servicos["drenagem"], quando(3, "14:50"), PAINEL)  # termina 15:50 + 10 = 16:00, encosta e vale


def test_sobreposicao_parcial_e_total_dao_conflito(cliente, novo_cliente, servicos):
    pedir(cliente, servicos["renascer"], quando(3, "10:00"))  # 10:00–11:30
    outra = novo_cliente("Outra")
    for hhmm in ("09:30", "10:30", "11:00", "10:00"):
        assert codigo_do_erro(lambda h=hhmm: pedir(outra, servicos["drenagem"], quando(3, h)))[0] == "HORARIO_OCUPADO"


def test_o_intervalo_configurado_vale_para_novos_agendamentos(cliente, novo_cliente, servicos):  # seção 5.1
    pedir(cliente, servicos["drenagem"], quando(3, "14:00"))  # ocupa_ate 15:10 (intervalo da época: 10 min)
    Configuracao.objects.filter(pk=1).update(intervalo_min=30)
    ag = Agendamento.objects.get()
    assert ag.ocupa_ate == quando(3, "15:10")  # o existente não é reescrito em silêncio
    outra = novo_cliente("Outra")
    # candidato 12:40–13:40 + 30 min = 14:10 invade o atendimento das 14:00 (com os 10 min antigos caberia)
    assert codigo_do_erro(lambda: pedir(outra, servicos["drenagem"], quando(3, "12:40"), PAINEL))[0] == "HORARIO_OCUPADO"
    assert pedir(outra, servicos["drenagem"], quando(3, "12:30"), PAINEL)  # 12:30–13:30 + 30 = 14:00: encosta e vale
    assert pedir(outra, servicos["drenagem"], quando(3, "15:30"))  # depois do existente (ocupa até 15:10)


# ---- RN-22: quais situações ocupam e quais liberam ------------------------------------------------


@pytest.mark.parametrize("status", ["SOLICITADO", "CONFIRMADO", "REALIZADO", "NAO_COMPARECEU"])
def test_ocupam_a_agenda(cliente, novo_cliente, servicos, status):
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"), PAINEL)
    Agendamento.objects.filter(pk=ag.pk).update(status=status)
    assert codigo_do_erro(lambda: pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00")))[0] == "HORARIO_OCUPADO"


@pytest.mark.parametrize("status", ["RECUSADO", "EXPIRADO", "CANCELADO"])
def test_liberam_o_horario(cliente, novo_cliente, servicos, status):
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"), PAINEL)
    Agendamento.objects.filter(pk=ag.pk).update(status=status)
    assert pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00"))


def test_cancelar_libera_o_horario_de_verdade(cliente, novo_cliente, servicos):
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    transicionar(ag.pk, StatusAgendamento.CANCELADO, autor=Autor.CLIENTE)
    assert pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00"))


# ---- RN-06 / RN-07: pedido reserva o horário até expirar; expiração "preguiçosa" -----------------------


def test_pedido_pendente_reserva_o_horario(cliente, novo_cliente, servicos):  # RN-06, D-04
    pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    assert codigo_do_erro(lambda: pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00")))[0] == "HORARIO_OCUPADO"


def test_pedido_vencido_libera_o_horario_sem_esperar_a_rotina(cliente, novo_cliente, servicos):
    antigo = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    with relogio.congelado(antigo.expira_em + timedelta(minutes=1)):  # a rotina NÃO rodou
        novo = pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00"))
    antigo.refresh_from_db()
    assert novo.status == StatusAgendamento.SOLICITADO
    assert antigo.status == StatusAgendamento.EXPIRADO  # a própria reserva expirou o vencido sob a trava
    evento = antigo.eventos.latest("versao")
    assert (evento.tipo, evento.autor) == ("EXPIRADO", Autor.SISTEMA)


def test_ct13_expirar_duas_vezes_gera_um_unico_expirado(cliente, servicos):
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    with relogio.congelado(ag.expira_em):  # agora >= expiraEm
        assert expirar_vencidos() == 1
        assert expirar_vencidos() == 0  # idempotente
    ag.refresh_from_db()
    assert ag.status == StatusAgendamento.EXPIRADO and ag.versao == 2
    assert ag.eventos.filter(tipo="EXPIRADO").count() == 1


def test_expirar_nao_toca_em_pedido_ainda_valido_nem_em_confirmado(cliente, novo_cliente, servicos):
    valido = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    direto = pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "16:00"), PAINEL)
    with relogio.congelado(valido.expira_em - timedelta(seconds=1)):
        assert expirar_vencidos() == 0
    assert Agendamento.objects.filter(status=StatusAgendamento.EXPIRADO).count() == 0
    with relogio.congelado(AGORA + timedelta(days=10)):
        expirar_vencidos()
    direto.refresh_from_db()
    assert direto.status == StatusAgendamento.CONFIRMADO


# ---- RN-24: pedido × bloqueio -----------------------------------------------------------------


def test_reservar_sobre_bloqueio_e_recusado_sem_vazar_o_motivo(cliente, servicos):
    Bloqueio.objects.create(inicio=quando(3, "12:00"), fim=quando(3, "14:00"), motivo="Consulta médica")
    with pytest.raises(ErroDominio) as erro:
        pedir(cliente, servicos["drenagem"], quando(3, "13:00"))
    assert erro.value.codigo == "HORARIO_OCUPADO"
    assert "médica" not in erro.value.mensagem and not erro.value.detalhes  # RN-25


def test_encostar_no_bloqueio_vale_sem_intervalo(cliente, novo_cliente, servicos):  # D-07
    Bloqueio.objects.create(inicio=quando(3, "12:00"), fim=quando(3, "14:00"))
    assert pedir(cliente, servicos["drenagem"], quando(3, "11:00"))  # termina 12:00
    assert pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00"))


# ---- RN-08: limite por celular -------------------------------------------------------------------


def test_ct10_terceiro_pedido_futuro_do_site_e_recusado_429(cliente, servicos):
    pedir(cliente, servicos["drenagem"], quando(3, "09:00"))
    pedir(cliente, servicos["drenagem"], quando(3, "11:00"))
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "14:00"))) == ("LIMITE_CELULAR", 429)


def test_ct10_ana_pode_agendar_alem_do_limite(cliente, servicos):
    for h in ("09:00", "11:00"):
        pedir(cliente, servicos["drenagem"], quando(3, h))
    assert pedir(cliente, servicos["drenagem"], quando(3, "14:00"), PAINEL)
    assert pedir(cliente, servicos["drenagem"], quando(3, "16:00"), PAINEL)  # os da Ana não entram na conta
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(4, "09:00")))[0] == "LIMITE_CELULAR"


def test_agendamentos_da_ana_nao_contam_para_o_limite_do_site(cliente, servicos):
    for h in ("09:00", "11:00", "14:00"):
        pedir(cliente, servicos["drenagem"], quando(3, h), PAINEL)
    assert pedir(cliente, servicos["drenagem"], quando(4, "09:00"))


def test_cancelado_e_passado_nao_contam_para_o_limite(cliente, servicos):
    a = pedir(cliente, servicos["drenagem"], quando(3, "09:00"))
    pedir(cliente, servicos["drenagem"], quando(3, "11:00"))
    transicionar(a.pk, StatusAgendamento.CANCELADO, autor=Autor.CLIENTE)
    assert pedir(cliente, servicos["drenagem"], quando(3, "14:00"))  # liberou uma vaga do limite
    passado = pedir(cliente, servicos["drenagem"], quando(-3, "09:00"), PAINEL)  # sexta, 30/10
    Agendamento.objects.filter(pk=passado.pk).update(origem=SITE, status=StatusAgendamento.REALIZADO)
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(4, "09:00")))[0] == "LIMITE_CELULAR"  # tem 2 futuros; o passado não conta


def test_o_limite_e_configuravel(cliente, servicos):
    Configuracao.objects.filter(pk=1).update(limite_pedidos_celular=1)
    pedir(cliente, servicos["drenagem"], quando(3, "09:00"))
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "11:00")))[0] == "LIMITE_CELULAR"


def test_pedido_de_outro_celular_nao_conta(cliente, novo_cliente, servicos):
    for h in ("09:00", "11:00"):
        pedir(cliente, servicos["drenagem"], quando(3, h))
    assert pedir(novo_cliente("Outra"), servicos["drenagem"], quando(3, "14:00"))


# ---- Ganchos e conflitos para o painel ----------------------------------------------------------------


def test_gancho_apos_criacao_recebe_o_evento_criado_e_pode_vetar(cliente, servicos):
    vistos = []
    ganchos.apos_transicao_agendamento(lambda ag, evento, opcoes: vistos.append((ag.codigo, evento.tipo, opcoes)))
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    assert vistos == [(ag.codigo, "CRIADO", {})]

    def vetar(ag, evento, opcoes):
        raise ErroDominio("COMBO_INDISPONIVEL", "Sem saldo.")

    ganchos.apos_transicao_agendamento(vetar)
    assert codigo_do_erro(lambda: pedir(cliente, servicos["drenagem"], quando(3, "16:00"), PAINEL))[0] == "COMBO_INDISPONIVEL"
    assert Agendamento.objects.count() == 1 and EventoAgendamento.objects.count() == 1  # tudo desfeito


def test_localizar_conflitos_mostra_o_item_para_a_ana(cliente, servicos):
    ag = pedir(cliente, servicos["drenagem"], quando(3, "14:00"))
    bloqueio = Bloqueio.objects.create(inicio=quando(3, "10:00"), fim=quando(3, "11:00"), motivo="Curso")
    achados = localizar_conflitos(quando(3, "14:30"), quando(3, "15:30"))
    assert achados["agendamentos"] == [ag] and achados["bloqueios"] == []
    assert localizar_conflitos(quando(3, "10:30"), quando(3, "11:30"))["bloqueios"] == [bloqueio]
    assert localizar_conflitos(quando(3, "14:30"), quando(3, "15:30"), ignorar_id=ag.pk)["agendamentos"] == []
