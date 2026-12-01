from rest_framework import serializers

from core.formatos import normalizar_celular_br


class ClienteEntradaSerializer(serializers.Serializer):
    """Incluir/editar cliente pelo painel (RF-22, RN-09)."""

    nome = serializers.CharField(min_length=2, max_length=100)
    celular = serializers.CharField(max_length=30)
    email = serializers.EmailField(max_length=120, required=False, allow_blank=True, default="")
    observacoes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    ativo = serializers.BooleanField(required=False, default=True)

    def validate_nome(self, valor):
        return " ".join(valor.split())

    def validate_celular(self, valor):
        try:
            return normalizar_celular_br(valor)
        except ValueError as erro:
            raise serializers.ValidationError(str(erro)) from erro
