from rest_framework import serializers


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    senha = serializers.CharField(max_length=256, trim_whitespace=False)


class TrocarSenhaSerializer(serializers.Serializer):
    senha_atual = serializers.CharField(max_length=256, trim_whitespace=False)
    nova_senha = serializers.CharField(max_length=256, trim_whitespace=False)


class RecuperacaoSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    codigo = serializers.CharField(max_length=64)
    nova_senha = serializers.CharField(max_length=256, trim_whitespace=False)


class PedirLinkSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)


class RedefinirPorLinkSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    nova_senha = serializers.CharField(max_length=256, trim_whitespace=False)
