"""Comando dados_demo: homologação com dados fictícios (Definition of Done), sem nunca misturar com dados reais."""

from datetime import timedelta

import pytest
from django.core.management import CommandError, call_command

from agenda.models import Agendamento, EventoAgendamento, StatusAgendamento
from clientes.models import Cliente
from combos.models import ComboCliente, MovimentoCombo, StatusCombo, Venda
from gestao.indicadores import calcular
from gestao.models import Despesa
from tests.utilagenda import AGORA

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]
S = StatusAgendamento


def test_exige_confirmacao_explicita(carga):
    with pytest.raises(CommandError, match="sim-sao-dados-ficticios"):
        call_command("dados_demo")


def test_exige_a_carga_inicial(db):
    with pytest.raises(CommandError, match="carga_inicial"):
        call_command("dados_demo", "--sim-sao-dados-ficticios")


def test_recusa_banco_com_clientes_reais(carga):
    Cliente.objects.create(nome="Cliente Real", celular="+5534999998888")
    with pytest.raises(CommandError, match="clientes reais"):
        call_command("dados_demo", "--sim-sao-dados-ficticios")
    assert Cliente.objects.count() == 1


def test_carrega_um_cenario_completo_e_coerente_sem_duplicar(carga):
    call_command("dados_demo", "--sim-sao-dados-ficticios", verbosity=0)
    call_command("dados_demo", "--sim-sao-dados-ficticios", verbosity=0)  # segunda vez: nada muda
    assert Cliente.objects.count() == 8
    assert Agendamento.objects.filter(status=S.REALIZADO).count() == 7
    assert Agendamento.objects.filter(status=S.NAO_COMPARECEU).count() == 1
    assert Agendamento.objects.filter(status=S.CONFIRMADO).count() == 3
    assert Agendamento.objects.filter(status=S.SOLICITADO).count() == 2
    # Toda mudança tem evento (RNF-17) e o saldo bate com os movimentos (RN-17)
    assert EventoAgendamento.objects.count() == Agendamento.objects.count() + 8
    carla = ComboCliente.objects.get(cliente__nome="Carla Souza")
    assert carla.sessoes_usadas == 2 == MovimentoCombo.objects.filter(combo=carla).count()
    assert ComboCliente.objects.get(cliente__nome="Beatriz Lima").status == StatusCombo.VENCIDO
    assert Venda.objects.count() == 6 and Despesa.objects.count() == 3
    resultado = calcular(AGORA.date() - timedelta(days=120), AGORA.date())
    assert {c["nome"] for c in resultado["sem_retorno"]} == {"Renata Dias", "Luciana Prado"}
