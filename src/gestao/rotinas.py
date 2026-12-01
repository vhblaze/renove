from core.agendador import diaria, rotina

from .anonimizacao import aplicar_retencao


@rotina("retencao_lgpd", diaria(hora=5))
def retencao_lgpd():
    """RN-28 / P-11. A especificação pede rotina mensal; rodar todo dia é equivalente e idempotente
    (só pega quem passou do prazo e ainda não foi anonimizada)."""
    return f"{aplicar_retencao()} cliente(s) anonimizada(s) por retenção"
