from rest_framework import viewsets

from .models import PlanoCombo, Servico
from .serializers import PlanoComboSerializer, ServicoSerializer


class _CatalogoViewSet(viewsets.ModelViewSet):
    """Só a Ana (permissão padrão). Sem DELETE: desative com `ativo=false` para preservar
    o histórico (UC13). Filtro opcional: ?ativo=true|false."""

    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        consulta = super().get_queryset()
        ativo = self.request.query_params.get("ativo")
        if ativo in ("true", "false"):
            consulta = consulta.filter(ativo=(ativo == "true"))
        return consulta


class ServicoViewSet(_CatalogoViewSet):
    queryset = Servico.objects.all()
    serializer_class = ServicoSerializer


class PlanoComboViewSet(_CatalogoViewSet):
    queryset = PlanoCombo.objects.all()
    serializer_class = PlanoComboSerializer
