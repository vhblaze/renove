from django.db import models


class LimiteRequisicao(models.Model):
    """Contador por janela, usado pelo limite de requisições por IP (RNF-09).

    A chave guarda o IP já "hasheado": não persistimos o IP em claro (LGPD).
    """

    chave = models.CharField(max_length=128, unique=True)
    janela_inicio = models.DateTimeField()
    contagem = models.PositiveIntegerField(default=0)


class ExecucaoRotina(models.Model):
    """Controle das rotinas agendadas (expirar pedidos, vencer combos, ...)."""

    nome = models.CharField(max_length=60, unique=True)
    ultima_execucao = models.DateTimeField(null=True, blank=True)
    ultimo_resultado = models.TextField(blank=True)
    ultimo_erro = models.TextField(blank=True)
    ultimo_erro_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.nome
