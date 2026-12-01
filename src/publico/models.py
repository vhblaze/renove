import uuid

from django.db import models


class PedidoIdempotente(models.Model):
    """Memória da chave `Idempotency-Key` de cada pedido do site (RF-03, UC02 A3, CT-09).

    O mesmo envio repetido (toque duplo, rede instável, "reenviar" do navegador) devolve a MESMA confirmação,
    sem criar outro pedido. Guardamos só hashes: a chave e o token da Minha área nunca ficam em claro.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chave_hash = models.CharField(max_length=64, unique=True)  # SHA-256 da Idempotency-Key
    impressao = models.CharField(max_length=64)  # SHA-256 do corpo: mesma chave com outro corpo é recusada
    agendamento = models.ForeignKey("agenda.Agendamento", on_delete=models.CASCADE, related_name="+")
    gerou_link = models.BooleanField(default=False)  # a cliente foi criada neste pedido e recebeu o link
    criado_em = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["criado_em"])]
