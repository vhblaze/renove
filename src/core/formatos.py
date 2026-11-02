"""Formatos pt-BR compartilhados (RNF-18) e normalização de celular (RN-09).

Dinheiro é SEMPRE inteiro em centavos; só aqui (e na tela) vira "R$ 1.234,56".
"""

import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

# ---- Datas e horas ---------------------------------------------------------


def formatar_data(d: date | datetime) -> str:
    return d.strftime("%d/%m/%Y")


def formatar_hora(t: time | datetime) -> str:
    return t.strftime("%H:%M")


def formatar_data_hora(dt: datetime) -> str:
    return f"{formatar_data(dt)} {formatar_hora(dt)}"


# ---- Dinheiro --------------------------------------------------------------


def formatar_moeda(centavos: int) -> str:
    """9000 -> 'R$ 90,00'; 123456 -> 'R$ 1.234,56'; -150 -> '-R$ 1,50'."""
    if isinstance(centavos, bool) or not isinstance(centavos, int):
        raise TypeError("Valores monetários são inteiros em centavos.")
    sinal = "-" if centavos < 0 else ""
    reais, resto = divmod(abs(centavos), 100)
    inteiro = f"{reais:,}".replace(",", ".")
    return f"{sinal}R$ {inteiro},{resto:02d}"


def reais_para_centavos(texto: str) -> int:
    """'90,00' / '90.5' / 'R$ 1.234,56' -> centavos (inteiro). Sem ponto flutuante."""
    limpo = texto.strip().replace("R$", "").replace(" ", "")
    # Ponto seguido de exatamente 3 dígitos é separador de milhar ("1.234" = 1234 reais).
    # Mesma regra do front (static/js/api.js, reaisParaCentavos).
    limpo = re.sub(r"\.(?=\d{3}(?!\d))", "", limpo).replace(",", ".")
    try:
        valor = Decimal(limpo)
    except InvalidOperation as erro:
        raise ValueError(f"Valor monetário inválido: {texto!r}") from erro
    if valor < 0:
        raise ValueError("O valor não pode ser negativo.")
    centavos = valor * 100
    if centavos != centavos.to_integral_value():
        raise ValueError("Use no máximo 2 casas decimais.")
    return int(centavos)


# ---- Celular brasileiro ----------------------------------------------------

_DDD_VALIDO = re.compile(r"^[1-9][1-9]$")


def normalizar_celular_br(texto: str) -> str:
    """Devolve o celular em E.164 (+55DDD9XXXXXXXX) ou levanta ValueError.

    Aceita '(34) 99999-0000', '34999990000', '+55 34 99999-0000', '5534999990000'.
    Exige DDD e celular (9 dígitos começando em 9) — RN-09.
    """
    digitos = re.sub(r"\D", "", texto or "")
    if len(digitos) == 13 and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) != 11:
        raise ValueError("Informe o celular com DDD (ex.: (34) 99999-0000).")
    ddd, numero = digitos[:2], digitos[2:]
    if not _DDD_VALIDO.match(ddd):
        raise ValueError("DDD inválido.")
    if numero[0] != "9":
        raise ValueError("Informe um número de celular (9 dígitos).")
    return f"+55{digitos}"


def formatar_celular_br(e164: str) -> str:
    """'+5534999990000' -> '(34) 99999-0000'."""
    digitos = re.sub(r"\D", "", e164)
    if len(digitos) == 13 and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) != 11:
        return e164
    return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"


def link_whatsapp(e164: str, mensagem: str = "") -> str:
    """Link wa.me com mensagem pronta (sem integração por API)."""
    from urllib.parse import quote

    numero = re.sub(r"\D", "", e164)
    url = f"https://wa.me/{numero}"
    return f"{url}?text={quote(mensagem)}" if mensagem else url
