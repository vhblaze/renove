"""Pontos de extensão entre frentes (evita import circular entre apps).

Exemplo — a Frente 2 (agenda) registra um validador para impedir que uma mudança de
funcionamento deixe agendamentos futuros fora do horário (RF-28 / CT-32):

    # agenda/rotinas.py ou agenda/apps.py (ready)
    from core import ganchos

    @ganchos.validador_funcionamento
    def agendamentos_fora_do_novo_horario(periodos):
        # periodos: lista de (dia_semana, time_inicio, time_fim); dia 0 = segunda ... 6 = domingo
        return [{"codigo": "ABC12345", "inicio": "2026-11-07T19:00:00-03:00", "servico": "Drenagem"}]
"""

from collections.abc import Callable

_validadores_funcionamento: list[Callable] = []


def validador_funcionamento(funcao: Callable) -> Callable:
    """Decorator: registra `funcao(periodos) -> list[dict]` com os agendamentos afetados."""
    if funcao not in _validadores_funcionamento:
        _validadores_funcionamento.append(funcao)
    return funcao


def agendamentos_afetados_por_funcionamento(periodos: list[tuple]) -> list[dict]:
    afetados: list[dict] = []
    for validador in _validadores_funcionamento:
        afetados.extend(validador(periodos))
    return afetados


def limpar_validadores_para_teste() -> None:
    _validadores_funcionamento.clear()
