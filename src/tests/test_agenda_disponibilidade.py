"""Cálculo de horários livres (seção 10.1): CT-01 a CT-06. Função pura, sem banco."""

from datetime import time, timedelta

import pytest

from agenda.disponibilidade import cabe_no_funcionamento, calcular_opcoes
from tests.utilagenda import AGORA, FUSO, quando

DIA = (8, 0), (20, 0)
SEG_A_SAB = [(time(8, 0), time(20, 0))]
QUINTA = AGORA.date() + timedelta(days=3)  # 05/11/2026


def opcoes(**extra):
    """Horários (HH:MM) oferecidos. Padrão: Drenagem (60 min), quinta, regras do site."""
    base = dict(
        duracao_min=60, data=QUINTA, agora=AGORA, fuso=FUSO, periodos=SEG_A_SAB, ocupados=[], bloqueios=[],
        grade_min=30, intervalo_min=10, a_partir_de=AGORA + timedelta(hours=3), horizonte_dias=30,
    )  # fmt: skip
    base.update(extra)
    return [j.inicio.strftime("%H:%M") for j in calcular_opcoes(**base)]


def ocupado(inicio_hhmm, fim_hhmm, dias=3, intervalo=10):
    """Agendamento existente: (inicio, ocupa_ate = fim + intervalo)."""
    return quando(dias, inicio_hhmm), quando(dias, fim_hhmm) + timedelta(minutes=intervalo)


def test_ct01_drenagem_as_19h_termina_as_20h_e_e_oferecida():
    livres = opcoes()
    assert "19:00" in livres and "19:30" not in livres
    assert livres[0] == "08:00" and livres[-1] == "19:00"


def test_inicios_de_30_em_30_minutos():
    livres = opcoes()
    assert len(livres) == 23  # 08:00 ... 19:00
    assert all(h.endswith(("00", "30")) for h in livres)


def test_ct02_renascer_de_90_min_nao_e_oferecido_as_19h():
    livres = opcoes(duracao_min=90)
    assert "19:00" not in livres and livres[-1] == "18:30"


def test_ct03_intervalo_depois_do_atendimento_15h_nao_aparece_e_15h30_sim():
    livres = opcoes(ocupados=[ocupado("14:00", "15:00")])
    assert "15:00" not in livres  # sem os 10 min de intervalo
    assert "15:30" in livres
    # o intervalo vale nos dois lados: 13:00–14:00 encostaria no atendimento das 14:00
    assert "13:00" not in livres and "12:30" in livres


def test_ct04_intervalo_antes_do_proximo_atendimento():
    livres = opcoes(ocupados=[ocupado("16:00", "17:00")])
    assert "15:00" not in livres  # terminaria 16:00, sem os 10 min antes do próximo
    assert "14:30" in livres and "17:30" in livres and "17:00" not in livres


def test_ct05_bloqueio_nao_tem_intervalo():
    bloqueio = (quando(3, "12:00"), quando(3, "14:00"))
    livres = opcoes(bloqueios=[bloqueio])
    assert "14:00" in livres  # logo depois do bloqueio, sem 10 min (D-07)
    assert "11:00" in livres  # termina 12:00, encosta no bloqueio e vale
    assert "11:30" not in livres and "13:30" not in livres


def test_ct06_hoje_so_a_partir_de_agora_mais_3_horas():
    livres = opcoes(data=AGORA.date())
    assert "12:30" not in livres and "13:00" in livres  # agora 10:00 + 3 h
    assert livres[0] == "13:00"


def test_data_passada_e_alem_do_horizonte_ficam_vazias():
    assert opcoes(data=AGORA.date() - timedelta(days=1)) == []
    assert opcoes(data=AGORA.date() + timedelta(days=31)) == []
    assert opcoes(data=AGORA.date() + timedelta(days=30)) != []  # o último dia do horizonte vale


def test_dia_fechado_fica_vazio():
    assert opcoes(periodos=[]) == []


def test_dois_periodos_no_mesmo_dia():
    livres = opcoes(periodos=[(time(8, 0), time(12, 0)), (time(14, 0), time(20, 0))])
    assert "11:00" in livres and "11:30" not in livres  # 11:30 + 60 passaria do meio-dia
    assert "12:00" not in livres and "13:30" not in livres and "14:00" in livres


def test_grade_comeca_no_primeiro_multiplo_depois_da_abertura():
    assert opcoes(periodos=[(time(8, 15), time(10, 0))])[0] == "08:30"


def test_painel_sem_antecedencia_nem_horizonte():
    """RN-10: a Ana agenda sem limite de antecedência ou horizonte; só não se oferece o que já passou."""
    livres = opcoes(data=AGORA.date(), a_partir_de=AGORA, horizonte_dias=None)
    assert livres[0] == "10:00"
    assert opcoes(data=AGORA.date() + timedelta(days=90), horizonte_dias=None) != []


def test_ocupado_de_outro_dia_nao_interfere():
    assert opcoes(ocupados=[ocupado("14:00", "15:00", dias=4)]) == opcoes()


def test_intervalo_usado_e_o_do_agendamento_existente():
    """`ocupa_ate` já carrega o intervalo vigente na criação do agendamento (seção 5.1)."""
    livres = opcoes(ocupados=[ocupado("14:00", "15:00", intervalo=40)])
    assert "15:30" not in livres and "16:00" in livres  # esse agendamento ocupa até 15:40


# ---- RN-02: o atendimento inteiro cabe no funcionamento --------------------------------------


@pytest.mark.parametrize(
    ("inicio", "fim", "esperado"),
    [("19:00", "20:00", True), ("19:30", "20:30", False), ("07:30", "08:30", False), ("08:00", "09:00", True)],
)
def test_cabe_no_funcionamento(inicio, fim, esperado):
    assert cabe_no_funcionamento(quando(3, inicio), quando(3, fim), SEG_A_SAB, FUSO) is esperado


def test_atendimento_que_vira_o_dia_nao_cabe():
    assert cabe_no_funcionamento(quando(3, "19:00"), quando(4, "00:30"), SEG_A_SAB, FUSO) is False
