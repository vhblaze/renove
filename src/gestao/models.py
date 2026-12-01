import uuid

from django.db import models


class Despesa(models.Model):
    """Despesa da Ana (RF-29, UC15). Dinheiro em centavos. Pode ser excluída (não é registro de auditoria)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    descricao = models.CharField(max_length=120)
    categoria = models.CharField(max_length=40)
    valor_centavos = models.PositiveIntegerField()
    data = models.DateField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data", "-criado_em"]
        indexes = [models.Index(fields=["data"])]

    def __str__(self):
        return f"{self.data:%d/%m/%Y} {self.descricao}"
