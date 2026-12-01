"""Validação da entrada das ações do painel. A regra de negócio fica no motor da agenda (Frente 2)."""

from rest_framework import serializers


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
