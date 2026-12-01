from rest_framework import serializers


class DespesaSerializer(serializers.Serializer):
    descricao = serializers.CharField(min_length=2, max_length=120)
    categoria = serializers.CharField(min_length=2, max_length=40)
    valor_centavos = serializers.IntegerField(min_value=1)
    data = serializers.DateField()

    def validate_categoria(self, valor):
        return " ".join(valor.split()).capitalize()
