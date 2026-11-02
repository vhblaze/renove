from datetime import datetime

import pytest

from core import relogio
from core.formatos import (
    formatar_celular_br,
    formatar_data,
    formatar_data_hora,
    formatar_moeda,
    link_whatsapp,
    normalizar_celular_br,
    reais_para_centavos,
)

# ---- Relógio (RN-27) --------------------------------------------------------


def test_relogio_usa_o_fuso_do_negocio():
    assert str(relogio.fuso()) == "America/Sao_Paulo"
    assert relogio.agora().tzinfo is not None


def test_relogio_congelado_e_restaurado():
    momento = datetime(2026, 10, 22, 10, 0, tzinfo=relogio.fuso())
    with relogio.congelado(momento):
        assert relogio.agora() == momento
        assert relogio.hoje().isoformat() == "2026-10-22"
    assert relogio.agora() != momento  # voltou ao relógio real


def test_relogio_converte_para_o_fuso_do_negocio():
    from zoneinfo import ZoneInfo

    utc = datetime(2026, 10, 22, 13, 0, tzinfo=ZoneInfo("UTC"))
    with relogio.congelado(utc):
        assert relogio.agora().hour == 10  # 13:00 UTC = 10:00 em São Paulo


def test_relogio_exige_datetime_com_fuso():
    with pytest.raises(ValueError):
        relogio.fixar(datetime(2026, 10, 22, 10, 0))


# ---- Formatos pt-BR (RNF-18) -----------------------------------------------


@pytest.mark.parametrize(
    ("centavos", "esperado"),
    [(9000, "R$ 90,00"), (123456, "R$ 1.234,56"), (5, "R$ 0,05"), (0, "R$ 0,00"), (-150, "-R$ 1,50"),
     (100000000, "R$ 1.000.000,00")],
)
def test_formatar_moeda(centavos, esperado):
    assert formatar_moeda(centavos) == esperado


def test_moeda_nao_aceita_ponto_flutuante():
    with pytest.raises(TypeError):
        formatar_moeda(90.0)


@pytest.mark.parametrize(
    ("texto", "centavos"),
    [("90,00", 9000), ("90", 9000), ("90.5", 9050), ("R$ 1.234,56", 123456), ("0,05", 5), ("1.234", 123400)],
)
def test_reais_para_centavos(texto, centavos):
    assert reais_para_centavos(texto) == centavos


def test_soma_com_centavos_nao_perde_precisao():
    assert reais_para_centavos("0,10") + reais_para_centavos("0,20") == reais_para_centavos("0,30")


def test_reais_para_centavos_milhar_com_varios_pontos():
    assert reais_para_centavos("1.234.567,89") == 123456789
    assert reais_para_centavos("1.234.567") == 123456700


@pytest.mark.parametrize("texto", ["abc", "1,234", "", "10,5,5", "-5"])
def test_reais_para_centavos_invalido(texto):
    with pytest.raises(ValueError):
        reais_para_centavos(texto)


def test_formatar_data_e_hora():
    momento = datetime(2026, 12, 3, 9, 5)
    assert formatar_data(momento) == "03/12/2026"
    assert formatar_data_hora(momento) == "03/12/2026 09:05"


# ---- Celular (RN-09) --------------------------------------------------------


@pytest.mark.parametrize(
    "entrada",
    ["(34) 99999-0000", "34999990000", "+55 34 99999-0000", "5534999990000", " 34 9 9999 0000 "],
)
def test_normalizar_celular_aceita_formatos_comuns(entrada):
    assert normalizar_celular_br(entrada) == "+5534999990000"


@pytest.mark.parametrize(
    "entrada",
    ["", "99999-0000", "(34) 3333-0000", "(34) 89999-0000", "(04) 99999-0000", "(34) 99999-00001", "abc"],
)
def test_normalizar_celular_recusa_invalidos(entrada):
    with pytest.raises(ValueError):
        normalizar_celular_br(entrada)


def test_formatar_celular_e_link_whatsapp():
    assert formatar_celular_br("+5534999990000") == "(34) 99999-0000"
    assert link_whatsapp("+5534999990000") == "https://wa.me/5534999990000"
    url = link_whatsapp("+5534999990000", "Olá, Mariana! Tudo certo.")
    assert url == "https://wa.me/5534999990000?text=Ol%C3%A1%2C%20Mariana%21%20Tudo%20certo."
