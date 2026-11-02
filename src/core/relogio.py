"""Relógio oficial do servidor (RN-27) — injetável para testes.

Toda decisão temporal do sistema (expiração, janela de pedido, cancelamento tardio,
vencimento de combo...) deve usar `agora()` / `hoje()` daqui, NUNCA `datetime.now()`
ou `timezone.now()` direto, e nunca o relógio do navegador.

Em testes:

    from core import relogio
    with relogio.congelado(datetime(2026, 10, 22, 10, 0, tzinfo=relogio.fuso())):
        ...
"""

from contextlib import contextmanager
from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.conf import settings

_fixo: datetime | None = None


def fuso() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def agora() -> datetime:
    """Momento atual (com fuso) no fuso do negócio."""
    if _fixo is not None:
        return _fixo
    return datetime.now(tz=fuso())


def hoje() -> date:
    return agora().date()


def fixar(momento: datetime) -> None:
    """Congela o relógio. Prefira `congelado()`, que sempre desfaz."""
    global _fixo
    if momento.tzinfo is None:
        raise ValueError("O relógio exige datetime com fuso (aware).")
    _fixo = momento.astimezone(fuso())


def liberar() -> None:
    global _fixo
    _fixo = None


@contextmanager
def congelado(momento: datetime):
    anterior = _fixo
    fixar(momento)
    try:
        yield
    finally:
        if anterior is None:
            liberar()
        else:
            fixar(anterior)
