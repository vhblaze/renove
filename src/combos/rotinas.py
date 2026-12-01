from core.agendador import diaria, rotina

from .servicos import vencer_combos


@rotina("vencer_combos", diaria(hora=0, minuto=10))
def vencer_combos_diario():
    """RN-18 / UC18: todo dia às 00:10. Idempotente."""
    return f"{vencer_combos()} combo(s) vencido(s)"
