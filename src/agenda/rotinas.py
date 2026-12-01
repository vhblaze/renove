from core.agendador import a_cada, rotina

from .servicos import expirar_vencidos


@rotina("expirar_pedidos", a_cada(minutos=5))
def expirar_pedidos():
    """RF-15 / RN-07. O cron externo chama de tempos em tempos; a rotina recupera qualquer atraso.
    Mesmo sem ela, horários livres e aprovação já tratam pedido vencido como livre/expirado."""
    return f"{expirar_vencidos()} pedido(s) expirado(s)"
