from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from catalogo.models import PlanoCombo, Servico
from configuracao.models import Configuracao, FuncionamentoPeriodo

pytestmark = pytest.mark.django_db


def test_carga_cria_o_catalogo_da_especificacao(carga):
    servicos = {s.nome: s for s in Servico.objects.all()}
    assert set(servicos) == {"Massagem Relaxante", "Drenagem Linfática", "Renascer"}
    assert servicos["Massagem Relaxante"].duracao_min == 60
    assert servicos["Drenagem Linfática"].preco_avulso_centavos == 9000
    assert servicos["Renascer"].duracao_min == 90
    assert servicos["Renascer"].preco_avulso_centavos == 12000
    assert servicos["Renascer"].aceita_combo is False  # D-01 / P-06
    assert servicos["Massagem Relaxante"].aceita_combo and servicos["Drenagem Linfática"].aceita_combo

    planos = {p.nome: p for p in PlanoCombo.objects.all()}
    assert (planos["Combo Quinzenal"].quantidade_sessoes, planos["Combo Quinzenal"].validade_dias,
            planos["Combo Quinzenal"].preco_centavos) == (2, 30, 15000)
    assert (planos["Combo Mensal"].quantidade_sessoes, planos["Combo Mensal"].validade_dias,
            planos["Combo Mensal"].preco_centavos) == (5, 60, 35000)


def test_carga_e_idempotente_e_nao_sobrescreve_alteracoes(carga):
    drenagem = Servico.objects.get(nome="Drenagem Linfática")
    drenagem.preco_avulso_centavos = 10000
    drenagem.save()
    FuncionamentoPeriodo.objects.filter(dia_semana=5).delete()

    call_command("carga_inicial", verbosity=0)

    assert Servico.objects.count() == 3 and PlanoCombo.objects.count() == 3 - 1
    drenagem.refresh_from_db()
    assert drenagem.preco_avulso_centavos == 10000  # a Ana mudou; a carga respeita
    assert not FuncionamentoPeriodo.objects.filter(dia_semana=5).exists()  # já havia períodos: não recria


def test_carga_grava_contato_da_ana():
    call_command("carga_inicial", "--whatsapp", "(34) 99999-0000", "--email-avisos", "ana@exemplo.com", stdout=StringIO())
    cfg = Configuracao.obter()
    assert cfg.whatsapp_ana == "+5534999990000"
    assert cfg.email_avisos == "ana@exemplo.com"


def test_carga_recusa_whatsapp_invalido():
    with pytest.raises(CommandError):
        call_command("carga_inicial", "--whatsapp", "123", stdout=StringIO())
