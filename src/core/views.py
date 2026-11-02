import hmac

from django.conf import settings
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import agendador, limite, relogio
from .erros import ErroDominio


class SaudeView(APIView):
    """Para o monitor externo gratuito (RNF-07). Não expõe nenhum dado de negócio.

    Por padrão NÃO toca o banco ("está vivo?"): o monitor bate a cada 5 min para a hospedagem não
    hibernar, e consultar o banco a cada 5 min manteria um banco serverless gratuito (Neon) sempre
    ativo, consumindo as horas de computação do plano. Use `?banco=1` para checar o banco também.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        corpo = {"status": "ok", "hora": relogio.agora().isoformat()}
        if request.query_params.get("banco") == "1":
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            corpo["banco"] = "ok"
        return Response(corpo)


def _exigir_token_cron(request) -> None:
    esperado = settings.CRON_TOKEN
    if not esperado:
        raise ErroDominio("NAO_ENCONTRADO", "Recurso não encontrado.", status=404)
    if not hmac.compare_digest(esperado.encode(), request.headers.get("X-Cron-Token", "").encode()):
        raise ErroDominio("ACESSO_NEGADO", "Token inválido.", status=403)


class DispararRotinasView(APIView):
    """POST /api/interno/rotinas — para um cron externo (cabeçalho X-Cron-Token)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        _exigir_token_cron(request)
        resultados = agendador.executar_devidas()
        return Response(
            {
                "rotinas": [
                    {"nome": r.nome, "executada": r.executada, "resultado": r.resultado, "erro": r.erro}
                    for r in resultados
                ]
            }
        )


class DiagnosticoIPView(APIView):
    """GET /api/interno/ip (cabeçalho X-Cron-Token) — mostra o que o servidor enxerga da requisição.

    Serve para configurar o limite por IP atrás de proxy (CONFIAR_X_FORWARDED_FOR e
    PROXIES_CONFIAVEIS) e conferir o HTTPS (X-Forwarded-Proto) sem adivinhar. Chame da SUA máquina,
    sabendo qual é o seu IP público, e veja em que posição de X-Forwarded-For ele aparece.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        _exigir_token_cron(request)
        meta = request.META
        return Response(
            {
                "remote_addr": meta.get("REMOTE_ADDR", ""),
                "x_forwarded_for": meta.get("HTTP_X_FORWARDED_FOR", ""),
                "x_forwarded_proto": meta.get("HTTP_X_FORWARDED_PROTO", ""),
                "cf_connecting_ip": meta.get("HTTP_CF_CONNECTING_IP", ""),
                "true_client_ip": meta.get("HTTP_TRUE_CLIENT_IP", ""),
                "requisicao_segura": request.is_secure(),
                "confiar_x_forwarded_for": settings.CONFIAR_X_FORWARDED_FOR,
                "proxies_confiaveis": settings.PROXIES_CONFIAVEIS,
                "ip_considerado": limite.ip_do_cliente(request),
            }
        )
