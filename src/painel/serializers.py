"""Validação da entrada das ações do painel. A regra de negócio fica no motor da agenda (Frente 2)."""

from rest_framework import serializers

from core.formatos import normalizar_celular_br


class AcaoComVersaoSerializer(serializers.Serializer):
    """Toda ação sobre um agendamento envia a `versao` que a tela mostrou.

    Se outra aba (ou a rotina de expiração) mudou o agendamento nesse meio-tempo, o motor responde
    409 VERSAO_DESATUALIZADA em vez de agir sobre uma situação que a Ana não viu (CT-20).
    """

    versao = serializers.IntegerField(min_value=1)


class RecusaSerializer(AcaoComVersaoSerializer):
    # O motivo é obrigatório (RN-04, CT-15), mas quem exige é `transicionar`: assim a regra fica num só lugar.
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")


class CancelamentoSerializer(RecusaSerializer):
    """Cancelamento pela Ana (RN-13): motivo obrigatório (exigido por `transicionar`).

    `debitar_tardio`: se faltam menos de 24 h e o agendamento usa combo, o padrão é debitar a sessão (P-07);
    a Ana pode desmarcar. Quem decide se é tardio é o servidor; quem debita é a Frente 5, pelo gancho.
    """

    debitar_tardio = serializers.BooleanField(required=False, default=True)


class AprovacaoSerializer(AcaoComVersaoSerializer):
    """Aprovar pode vincular um combo da cliente (D-06, RN-16); a validação é da Frente 5 (gancho)."""

    combo_id = serializers.UUIDField(required=False, allow_null=True)


class CorrecaoSerializer(AcaoComVersaoSerializer):
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")


class RemarcacaoSerializer(CorrecaoSerializer):
    inicio = serializers.DateTimeField()


class AgendarSerializer(serializers.Serializer):
    """Agendar direto (UC08, US-06): cliente existente (`cliente_id`) OU nova (nome + celular)."""

    cliente_id = serializers.UUIDField(required=False, allow_null=True)
    nome = serializers.CharField(required=False, allow_blank=True, max_length=100, default="")
    celular = serializers.CharField(required=False, allow_blank=True, max_length=30, default="")
    email = serializers.EmailField(required=False, allow_blank=True, max_length=120, default="")
    servico_id = serializers.UUIDField()
    inicio = serializers.DateTimeField()
    combo_id = serializers.UUIDField(required=False, allow_null=True)
    preferencia = serializers.CharField(required=False, allow_blank=True, max_length=120, default="")
    observacao = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")

    def validate(self, dados):
        if dados.get("cliente_id"):
            return dados
        if len(dados.get("nome", "").strip()) < 2:
            raise serializers.ValidationError({"nome": ["Informe o nome da cliente (ou escolha uma cadastrada)."]})
        try:
            dados["celular"] = normalizar_celular_br(dados.get("celular", ""))
        except ValueError as erro:
            raise serializers.ValidationError({"celular": [str(erro)]}) from erro
        return dados
