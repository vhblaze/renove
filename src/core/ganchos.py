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


# ---- Transições do agendamento (D-08) -----------------------------------------------------
# A Frente 5 (combos) precisa debitar a sessão NA MESMA TRANSAÇÃO que muda a situação do
# agendamento. A agenda (Frente 2) não conhece combos: ela chama estes ganchos DENTRO da transação,
# logo depois de gravar a mudança e o evento. Um gancho pode levantar `ErroDominio` para VETAR a
# operação (tudo é desfeito), ex.: combo que não cobre a nova data numa remarcação (US-08).
#
#     @ganchos.apos_transicao_agendamento
#     def debitar_combo(agendamento, evento, opcoes):
#         # evento.tipo: CRIADO, APROVADO, RECUSADO, EXPIRADO, CANCELADO, REMARCADO, REALIZADO, FALTA, CORRECAO
#         # opcoes: {"tardio": bool, "debitar_tardio": bool} em CANCELADO; {"inicio_anterior": datetime} em REMARCADO
#         ...
_apos_transicao_agendamento: list[Callable] = []


def apos_transicao_agendamento(funcao: Callable) -> Callable:
    """Decorator: registra `funcao(agendamento, evento, opcoes)`, executada dentro da transação."""
    if funcao not in _apos_transicao_agendamento:
        _apos_transicao_agendamento.append(funcao)
    return funcao


def executar_apos_transicao_agendamento(agendamento, evento, opcoes: dict) -> None:
    for gancho in _apos_transicao_agendamento:
        gancho(agendamento, evento, opcoes)


def limpar_apos_transicao_para_teste() -> None:
    _apos_transicao_agendamento.clear()


def copiar_registro() -> tuple[list, list]:
    """Foto dos ganchos registrados (para os testes restaurarem o estado de partida)."""
    return list(_validadores_funcionamento), list(_apos_transicao_agendamento)


def restaurar_registro(foto: tuple[list, list]) -> None:
    _validadores_funcionamento[:] = foto[0]
    _apos_transicao_agendamento[:] = foto[1]
