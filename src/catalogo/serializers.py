from rest_framework import serializers

from .models import PlanoCombo, Servico


class ServicoSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(min_length=2, max_length=60)

    class Meta:
        model = Servico
        fields = ["id", "nome", "duracao_min", "preco_avulso_centavos", "aceita_combo", "ativo"]
        read_only_fields = ["id"]


class PlanoComboSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(min_length=2, max_length=60)

    class Meta:
        model = PlanoCombo
        fields = ["id", "nome", "quantidade_sessoes", "validade_dias", "preco_centavos", "ativo"]
        read_only_fields = ["id"]
