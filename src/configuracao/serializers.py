from django.conf import settings
from rest_framework import serializers

from core.formatos import normalizar_celular_br

from .models import Configuracao, periodos_atuais

FORMATO_HORA = {"format": "%H:%M", "input_formats": ["%H:%M", "%H:%M:%S"]}


class PeriodoSerializer(serializers.Serializer):
    dia_semana = serializers.IntegerField(min_value=0, max_value=6)  # 0 = segunda ... 6 = domingo
    inicio = serializers.TimeField(**FORMATO_HORA)
    fim = serializers.TimeField(**FORMATO_HORA)

    def validate(self, dados):
        if dados["inicio"] >= dados["fim"]:
            raise serializers.ValidationError("O início deve ser antes do fim.")
        return dados


class ConfiguracaoSerializer(serializers.ModelSerializer):
    funcionamento = PeriodoSerializer(many=True, required=False)
    # Aceita o número como a Ana digita ("(34) 99999-0000"); validate_whatsapp_ana guarda em E.164.
    whatsapp_ana = serializers.CharField(max_length=30, allow_blank=True, required=False)

    class Meta:
        model = Configuracao
        fields = [
            "intervalo_min",
            "grade_min",
            "antecedencia_pedido_horas",
            "horizonte_dias",
            "expiracao_pedido_horas",
            "expiracao_antes_inicio_horas",
            "cancelamento_sem_prejuizo_horas",
            "limite_pedidos_celular",
            "retencao_meses",
            "whatsapp_ana",
            "email_avisos",
            "lembrete_email_ativo",
            "funcionamento",
        ]

    def validate_whatsapp_ana(self, valor):
        if not valor:
            return ""
        try:
            return normalizar_celular_br(valor)
        except ValueError as erro:
            raise serializers.ValidationError(str(erro)) from erro

    def validate_funcionamento(self, periodos):
        por_dia: dict[int, list] = {}
        for p in periodos:
            por_dia.setdefault(p["dia_semana"], []).append((p["inicio"], p["fim"]))
        for lista in por_dia.values():
            lista.sort()
            for (_, fim_anterior), (inicio, _) in zip(lista, lista[1:], strict=False):
                if inicio < fim_anterior:
                    raise serializers.ValidationError("Há períodos sobrepostos no mesmo dia.")
        return periodos

    def validate(self, dados):
        atual = self.instance
        antes = dados.get(
            "expiracao_antes_inicio_horas", getattr(atual, "expiracao_antes_inicio_horas", 2)
        )
        antecedencia = dados.get(
            "antecedencia_pedido_horas", getattr(atual, "antecedencia_pedido_horas", 3)
        )
        if antes > antecedencia:
            # Senão um pedido permitido pela antecedência mínima já nasceria expirado (RN-05 × RN-07).
            raise serializers.ValidationError(
                {
                    "expiracao_antes_inicio_horas": (
                        "Não pode ser maior que a antecedência mínima para pedir pelo site."
                    )
                }
            )
        return dados

    def to_representation(self, instance):
        dados = super().to_representation(instance)
        dados["funcionamento"] = [
            {"dia_semana": d, "inicio": i.strftime("%H:%M"), "fim": f.strftime("%H:%M")}
            for d, i, f in periodos_atuais()
        ]
        dados["fuso_horario"] = settings.TIME_ZONE  # somente leitura (configuração de implantação)
        return dados
