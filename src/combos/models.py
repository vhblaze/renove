"""Combos, movimentos e vendas (seção 6.2, Frente 5).

Regra de ouro (RN-17): o saldo NÃO é um número que se edita. `ComboCliente.sessoes_usadas` só muda junto com um
`MovimentoCombo` (débito +1, estorno −1), na mesma transação, com o combo travado (`combos.servicos`).
Assim sempre dá para responder "por que a Carla tem 3 sessões?": é a soma dos movimentos.
"""

import uuid

from django.db import models
from django.db.models import F, Q


class StatusCombo(models.TextChoices):
    ATIVO = "ATIVO"
    ESGOTADO = "ESGOTADO"
    VENCIDO = "VENCIDO"
    ESTORNADO = "ESTORNADO"


class TipoMovimento(models.TextChoices):
    DEBITO = "DEBITO"
    ESTORNO = "ESTORNO"


class MotivoMovimento(models.TextChoices):
    REALIZADO = "REALIZADO"
    FALTA = "FALTA"
    CANCELAMENTO_TARDIO = "CANCELAMENTO_TARDIO"
    CORRECAO = "CORRECAO"
    MIGRACAO = "MIGRACAO"  # sessões já usadas antes do sistema (seção 16, passo 3)


class FormaPagamento(models.TextChoices):
    DINHEIRO = "DINHEIRO"
    PIX = "PIX"
    DEBITO = "DEBITO"
    CREDITO = "CREDITO"


class TipoVenda(models.TextChoices):
    SESSAO_AVULSA = "SESSAO_AVULSA"
    COMBO = "COMBO"


class ComboCliente(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, related_name="combos")
    plano = models.ForeignKey("catalogo.PlanoCombo", on_delete=models.PROTECT, related_name="+")
    # RN-19: cópias do plano na venda; mudar o plano depois não altera combos vendidos.
    nome = models.CharField(max_length=60)
    total_sessoes = models.PositiveSmallIntegerField()
    sessoes_usadas = models.PositiveSmallIntegerField(default=0)  # = débitos − estornos (RN-17)
    comprado_em = models.DateField()
    valido_ate = models.DateField()  # comprado_em + validade do plano (RN-19)
    status = models.CharField(max_length=10, choices=StatusCombo.choices, default=StatusCombo.ATIVO)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["valido_ate", "criado_em"]
        indexes = [models.Index(fields=["cliente", "status"]), models.Index(fields=["status", "valido_ate"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(sessoes_usadas__lte=F("total_sessoes")), name="combo_usadas_ate_o_total"
            ),
        ]

    def __str__(self):
        return f"{self.nome} ({self.sessoes_usadas}/{self.total_sessoes}) [{self.status}]"


class MovimentoCombo(models.Model):
    """Débito ou estorno de uma sessão. IMUTÁVEL (RN-17, RNF-17)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    combo = models.ForeignKey(ComboCliente, on_delete=models.PROTECT, related_name="movimentos")
    # 1, 2, 3... dentro do combo (gravado com o combo travado): ordena sem depender do relógio e impede duplicata.
    numero = models.PositiveIntegerField()
    tipo = models.CharField(max_length=8, choices=TipoMovimento.choices)
    motivo = models.CharField(max_length=20, choices=MotivoMovimento.choices)
    agendamento = models.ForeignKey(
        "agenda.Agendamento", on_delete=models.PROTECT, null=True, blank=True, related_name="movimentos_combo"
    )
    observacao = models.CharField(max_length=200, blank=True)
    ocorrido_em = models.DateTimeField()

    class Meta:
        ordering = ["combo", "numero"]
        constraints = [models.UniqueConstraint(fields=["combo", "numero"], name="movimento_um_por_numero")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Movimento de combo é imutável.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Movimento de combo é imutável.")


class Venda(models.Model):
    """Venda de sessão avulsa ou de combo (RF-24). Dinheiro SEMPRE em centavos inteiros."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, related_name="vendas")
    tipo = models.CharField(max_length=14, choices=TipoVenda.choices)
    descricao = models.CharField(max_length=80)  # "Combo Mensal" / "Drenagem Linfática (avulsa)"
    plano = models.ForeignKey("catalogo.PlanoCombo", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    combo = models.OneToOneField(ComboCliente, on_delete=models.PROTECT, null=True, blank=True, related_name="venda")
    agendamento = models.ForeignKey(
        "agenda.Agendamento", on_delete=models.PROTECT, null=True, blank=True, related_name="vendas"
    )
    valor_tabela_centavos = models.PositiveIntegerField()
    valor_cobrado_centavos = models.PositiveIntegerField()
    motivo_desconto = models.CharField(max_length=120, blank=True)  # obrigatório se cobrado < tabela (RN-20)
    forma_pagamento = models.CharField(max_length=8, choices=FormaPagamento.choices)
    vendida_em = models.DateField()
    registrada_em = models.DateTimeField()
    estornada_em = models.DateTimeField(null=True, blank=True)
    motivo_estorno = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-vendida_em", "-registrada_em"]
        indexes = [models.Index(fields=["vendida_em"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(valor_cobrado_centavos__lte=F("valor_tabela_centavos")), name="venda_cobrado_ate_a_tabela"
            ),
            # Uma sessão avulsa só é vendida uma vez (estornada não conta).
            models.UniqueConstraint(
                fields=["agendamento"],
                condition=Q(agendamento__isnull=False, estornada_em__isnull=True),
                name="venda_uma_por_agendamento",
            ),
        ]
