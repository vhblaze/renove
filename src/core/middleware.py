from django.conf import settings
from django.http import JsonResponse

from . import limite
from .erros import corpo_erro


class LimiteRequisicoesMiddleware:
    """Aplica as regras de settings.LIMITES_REQUISICAO (ex.: 20 pedidos/hora por IP)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        for regra in settings.LIMITES_REQUISICAO:
            if request.method == regra["metodo"] and request.path.startswith(regra["prefixo"]):
                permitida, espera = limite.consumir(
                    regra["nome"], limite.ip_do_cliente(request), regra["maximo"], regra["janela_s"]
                )
                if not permitida:
                    resposta = JsonResponse(
                        corpo_erro(
                            "LIMITE_REQUISICOES",
                            "Muitas requisições. Tente novamente mais tarde.",
                            {"tente_em_segundos": espera},
                        ),
                        status=429,
                    )
                    resposta["Retry-After"] = str(espera)
                    return resposta
        return self.get_response(request)
