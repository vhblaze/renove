"""Rotinas de infraestrutura. As rotinas de negócio ficam nos apps de cada frente:
expirar pedidos (Frente 2), vencer combos (Frente 5), retenção/anonimização (Frente 6)."""

from . import backup, limite
from .agendador import diaria, rotina


@rotina("backup_banco", diaria(hora=3))
def backup_banco():
    return backup.executar_backup()


@rotina("limpar_limites_requisicao", diaria(hora=4))
def limpar_limites_requisicao():
    return f"{limite.limpar_expirados()} contador(es) antigo(s) removido(s)"
