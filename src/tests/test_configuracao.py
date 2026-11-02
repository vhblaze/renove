"""Configuração e funcionamento (RF-28, UC17, US-11, CT-32)."""

from datetime import time

import pytest
from django.db import transaction

from configuracao.models import Configuracao, periodos_atuais, periodos_do_dia
from core import ganchos

pytestmark = pytest.mark.django_db

URL = "/api/configuracao"
SEG_A_SEX = [{"dia_semana": d, "inicio": "08:00", "fim": "20:00"} for d in range(5)]


def test_exige_a_ana(api):
    assert api.get(URL).status_code == 401
    assert api.put(URL, {}, format="json").status_code == 401


def test_valores_iniciais_da_especificacao(api_ana, carga):
    dados = api_ana.get(URL).json()
    assert dados["intervalo_min"] == 10
    assert dados["grade_min"] == 30
    assert dados["antecedencia_pedido_horas"] == 3
    assert dados["horizonte_dias"] == 30
    assert dados["expiracao_pedido_horas"] == 24
    assert dados["expiracao_antes_inicio_horas"] == 2
    assert dados["cancelamento_sem_prejuizo_horas"] == 24
    assert dados["limite_pedidos_celular"] == 2
    assert dados["retencao_meses"] == 24
    assert dados["fuso_horario"] == "America/Sao_Paulo"
    # Seg–Sáb 08:00–20:00; domingo fechado
    assert dados["funcionamento"] == [
        {"dia_semana": d, "inicio": "08:00", "fim": "20:00"} for d in range(6)
    ]
    assert periodos_do_dia(6) == []


def test_configuracao_e_uma_unica_linha():
    primeira = Configuracao.obter()
    segunda = Configuracao.obter()
    assert primeira.pk == segunda.pk == 1
    with pytest.raises(RuntimeError):
        primeira.delete()


def test_trava_da_agenda_funciona_dentro_de_transacao():
    with transaction.atomic():
        assert Configuracao.obter_travada().pk == 1  # a Frente 2 usa isto antes de gravar agenda


def test_alterar_parametros_parcialmente(api_ana, carga):
    resposta = api_ana.put(URL, {"intervalo_min": 15, "horizonte_dias": 45}, format="json")
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["intervalo_min"] == 15 and dados["horizonte_dias"] == 45
    assert dados["grade_min"] == 30  # omitido permanece
    assert len(dados["funcionamento"]) == 6


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("intervalo_min", 90), ("grade_min", 1), ("horizonte_dias", 0), ("limite_pedidos_celular", 0),
     ("email_avisos", "nao-e-email")],
)
def test_parametro_fora_do_limite_retorna_422(api_ana, carga, campo, valor):
    resposta = api_ana.put(URL, {campo: valor}, format="json")
    assert resposta.status_code == 422
    assert campo in resposta.json()["detalhes"]["campos"]


def test_pedido_nao_pode_nascer_expirado(api_ana, carga):
    """Expirar 5 h antes do início com antecedência mínima de 3 h faria todo pedido nascer expirado."""
    assert api_ana.put(URL, {"expiracao_antes_inicio_horas": 5}, format="json").status_code == 422
    ok = api_ana.put(URL, {"antecedencia_pedido_horas": 6, "expiracao_antes_inicio_horas": 5}, format="json")
    assert ok.status_code == 200


def test_whatsapp_da_ana_e_normalizado(api_ana, carga):
    resposta = api_ana.put(URL, {"whatsapp_ana": "(34) 99999-0000"}, format="json")
    assert resposta.json()["whatsapp_ana"] == "+5534999990000"
    assert api_ana.put(URL, {"whatsapp_ana": "123"}, format="json").status_code == 422
    assert api_ana.put(URL, {"whatsapp_ana": ""}, format="json").json()["whatsapp_ana"] == ""


def test_substituir_funcionamento(api_ana, carga):
    novo = SEG_A_SEX + [{"dia_semana": 5, "inicio": "08:00", "fim": "14:00"}]
    resposta = api_ana.put(URL, {"funcionamento": novo}, format="json")
    assert resposta.status_code == 200
    assert periodos_do_dia(5) == [(time(8, 0), time(14, 0))]
    assert len(resposta.json()["funcionamento"]) == 6


def test_dia_com_dois_periodos_e_permitido(api_ana, carga):
    novo = [{"dia_semana": 0, "inicio": "08:00", "fim": "12:00"}, {"dia_semana": 0, "inicio": "14:00", "fim": "20:00"}]
    assert api_ana.put(URL, {"funcionamento": novo}, format="json").status_code == 200
    assert periodos_do_dia(0) == [(time(8, 0), time(12, 0)), (time(14, 0), time(20, 0))]
    assert periodos_do_dia(1) == []  # quem não foi enviado fica fechado


@pytest.mark.parametrize(
    "periodos",
    [
        [{"dia_semana": 0, "inicio": "08:00", "fim": "12:00"}, {"dia_semana": 0, "inicio": "11:00", "fim": "14:00"}],
        [{"dia_semana": 0, "inicio": "12:00", "fim": "08:00"}],
        [{"dia_semana": 0, "inicio": "08:00", "fim": "08:00"}],
        [{"dia_semana": 7, "inicio": "08:00", "fim": "12:00"}],
        [{"dia_semana": 0, "inicio": "8h", "fim": "12:00"}],
    ],
)
def test_funcionamento_invalido_retorna_422(api_ana, carga, periodos):
    antes = periodos_atuais()
    assert api_ana.put(URL, {"funcionamento": periodos}, format="json").status_code == 422
    assert periodos_atuais() == antes


def test_ct32_recusa_mudanca_que_deixa_agendamentos_fora_do_horario(api_ana, carga):
    chamadas = []

    @ganchos.validador_funcionamento
    def agenda_da_frente_2(periodos):
        chamadas.append(periodos)
        fecha_sabado = max((f for d, _, f in periodos if d == 5), default=None)
        if fecha_sabado is None or fecha_sabado < time(19, 30):
            return [{"codigo": "ABC12345", "inicio": "2026-11-07T19:00:00-03:00", "servico": "Drenagem Linfática"}]
        return []

    antes = periodos_atuais()
    novo = SEG_A_SEX + [{"dia_semana": 5, "inicio": "08:00", "fim": "18:00"}]
    resposta = api_ana.put(URL, {"funcionamento": novo}, format="json")
    assert resposta.status_code == 409
    corpo = resposta.json()
    assert corpo["codigo"] == "AGENDAMENTOS_AFETADOS"
    assert corpo["detalhes"]["agendamentos"][0]["codigo"] == "ABC12345"
    assert periodos_atuais() == antes  # nada mudou
    assert len(chamadas) == 1


def test_funcionamento_igual_ao_atual_nao_consulta_a_agenda(api_ana, carga):
    chamadas = []
    ganchos.validador_funcionamento(lambda periodos: chamadas.append(1) or [])
    igual = [{"dia_semana": d, "inicio": "08:00", "fim": "20:00"} for d in range(6)]
    assert api_ana.put(URL, {"funcionamento": igual}, format="json").status_code == 200
    assert chamadas == []


def test_conflito_nos_periodos_nao_aplica_nem_os_parametros(api_ana, carga):
    @ganchos.validador_funcionamento
    def sempre_conflita(periodos):
        return [{"codigo": "X"}]

    resposta = api_ana.put(
        URL, {"intervalo_min": 20, "funcionamento": [{"dia_semana": 0, "inicio": "09:00", "fim": "10:00"}]}, format="json"
    )
    assert resposta.status_code == 409
    assert Configuracao.obter().intervalo_min == 10  # tudo ou nada (mesma transação)
