import uuid

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Servico(models.Model):
    """Tipo de atendimento do catálogo (RF-23).

    Quando um agendamento é criado, nome, duração e preço são COPIADOS para ele (RN-03):
    mudar o catálogo nunca altera o que já foi agendado (RN-21).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=60)
    duracao_min = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(30), MaxValueValidator(180)]
    )
    preco_avulso_centavos = models.PositiveIntegerField()  # dinheiro SEMPRE em centavos
    aceita_combo = models.BooleanField(default=True)
    ativo = models.BooleanField(default=True)  # desativar tira do site e preserva o histórico

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class PlanoCombo(models.Model):
    """Modelo de pacote vendido (ex.: Combo Mensal). O combo da cliente (Frente 5) copia
    nome e quantidade de sessões na venda (RN-19)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=60)
    quantidade_sessoes = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(2), MaxValueValidator(20)]
    )
    validade_dias = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(730)]
    )
    preco_centavos = models.PositiveIntegerField()
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["quantidade_sessoes", "nome"]

    def __str__(self):
        return self.nome
