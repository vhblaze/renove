from rest_framework import serializers

from catalogo.models import Servico
from core.erros import ErroDominio
from core.formatos import normalizar_celular_br


class PedidoSerializer(serializers.Serializer):
    """Campos do pedido (T03, RN-09). Mensagens em pt-BR: a tela mostra cada uma ao lado do campo (UC02 A1)."""

    servico = serializers.UUIDField()
    inicio = serializers.DateTimeField()
    nome = serializers.CharField(min_length=2, max_length=100, trim_whitespace=True)
    celular = serializers.CharField(max_length=30)
    email = serializers.EmailField(max_length=120, required=False, allow_blank=True, default="")
    preferencia = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    observacao = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    aceite_privacidade = serializers.BooleanField()

    def validate_celular(self, valor):
        try:
            return normalizar_celular_br(valor)
        except ValueError as erro:
            raise serializers.ValidationError(str(erro)) from erro

    def validate_aceite_privacidade(self, valor):
        if not valor:
            raise serializers.ValidationError("Confirme que leu o aviso de privacidade.")
        return valor

    def validate_servico(self, valor):
        servico = Servico.objects.filter(pk=valor).first()
        if servico is None or not servico.ativo:
            raise ErroDominio("SERVICO_INDISPONIVEL", "Este serviço não está disponível.", status=422)
        return servico
