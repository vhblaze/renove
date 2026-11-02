import uuid

from django.db import models


class Cliente(models.Model):
    """Cliente da Ana (dicionário de dados, seção 6.2).

    ESTE ARQUIVO É SÓ O ESQUELETO DA ENTIDADE, criado pela Frente 2 porque `Agendamento` precisa
    apontar para ela. A **Frente 5** é a dona: CRUD, ficha, novo link da Minha área, anonimização
    (RN-28) e `localizar_ou_criar_por_celular` (RN-09). Pode acrescentar campos e métodos à vontade;
    o que a Frente 2 usa é `id`, `nome` e `celular`.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=100)
    celular = models.CharField(max_length=14, unique=True)  # E.164 (+55DDD9XXXXXXXX), RN-09
    email = models.EmailField(max_length=120, blank=True)
    observacoes = models.CharField(max_length=300, blank=True)
    ativo = models.BooleanField(default=True)
    # SHA-256 do token da Minha área (RN-25); o token em claro nunca é guardado
    token_area_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    anonimizado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome
