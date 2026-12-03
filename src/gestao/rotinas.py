from core.agendador import a_cada, diaria, rotina

from .anonimizacao import aplicar_retencao
from .avisos import enviar_lembretes


@rotina("retencao_lgpd", diaria(hora=5))
def retencao_lgpd():
    """RN-28 / P-11. A especificação pede rotina mensal; rodar todo dia é equivalente e idempotente
    (só pega quem passou do prazo e ainda não foi anonimizada)."""
    return f"{aplicar_retencao()} cliente(s) anonimizada(s) por retenção"


@rotina("lembretes_email", a_cada(minutos=15))
def lembretes_email():
    """RF-20 (Could): lembrete por e-mail 24 h antes. Só roda se a Ana ligou a opção na configuração."""
    return f"{enviar_lembretes()} lembrete(s) por e-mail"
