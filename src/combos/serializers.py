from rest_framework import serializers

from .models import FormaPagamento, TipoVenda


class VendaEntradaSerializer(serializers.Serializer):
    cliente_id = serializers.UUIDField()
    tipo = serializers.ChoiceField(choices=TipoVenda.choices)
    forma_pagamento = serializers.ChoiceField(choices=FormaPagamento.choices)
    plano_id = serializers.UUIDField(required=False, allow_null=True)
    agendamento_id = serializers.UUIDField(required=False, allow_null=True)
    servico_id = serializers.UUIDField(required=False, allow_null=True)
    valor_cobrado_centavos = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    motivo_desconto = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    vendida_em = serializers.DateField(required=False, allow_null=True)
    sessoes_ja_usadas = serializers.IntegerField(required=False, min_value=0, default=0)


class MotivoSerializer(serializers.Serializer):
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")
    agendamento_id = serializers.UUIDField(required=False, allow_null=True)
