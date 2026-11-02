import hmac

from django.conf import settings
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import agendador, relogio
from .erros import ErroDominio


class SaudeView(APIView):
    """Para o monitor externo gratuito (RNF-07). Não expõe nenhum dado de negócio."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return Response({"status": "ok", "hora": relogio.agora().isoformat()})


class DispararRotinasView(APIView):
    """POST /api/interno/rotinas — para um cron externo (cabeçalho X-Cron-Token)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        esperado = settings.CRON_TOKEN
        recebido = request.headers.get("X-Cron-Token", "")
        if not esperado:
            raise ErroDominio("NAO_ENCONTRADO", "Recurso não encontrado.", status=404)
        if not hmac.compare_digest(esperado.encode(), recebido.encode()):
            raise ErroDominio("ACESSO_NEGADO", "Token inválido.", status=403)
        resultados = agendador.executar_devidas()
        return Response(
            {
                "rotinas": [
                    {"nome": r.nome, "executada": r.executada, "resultado": r.resultado, "erro": r.erro}
                    for r in resultados
                ]
            }
        )
