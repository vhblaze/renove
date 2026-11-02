from rest_framework.response import Response
from rest_framework.views import APIView

from . import servicos
from .models import Configuracao
from .serializers import ConfiguracaoSerializer


class ConfiguracaoView(APIView):
    """GET/PUT /api/configuracao — RF-28. Só a Ana.

    PUT aceita só os campos que quiser mudar (os omitidos permanecem). Se enviar
    `funcionamento`, ele SUBSTITUI todos os períodos. 200, 409 AGENDAMENTOS_AFETADOS, 422.
    """

    def get(self, request):
        return Response(ConfiguracaoSerializer(Configuracao.obter()).data)

    def put(self, request):
        cfg = Configuracao.obter()
        serializer = ConfiguracaoSerializer(cfg, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        dados = dict(serializer.validated_data)
        periodos = dados.pop("funcionamento", None)
        if periodos is not None:
            periodos = [(p["dia_semana"], p["inicio"], p["fim"]) for p in periodos]
        cfg = servicos.atualizar(dados, periodos)
        return Response(ConfiguracaoSerializer(cfg).data)

    patch = put
