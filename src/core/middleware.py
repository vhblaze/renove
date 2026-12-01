from django.conf import settings
from django.http import JsonResponse
from django.utils.cache import add_never_cache_headers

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


class SemCacheMiddleware:
    """`Cache-Control: no-store` na API, nas páginas da Ana e na Minha área.

    A recuperação de senha devolve um código secreto, e o botão "voltar" depois do logout não pode
    reexibir telas do painel. Uma view que já define o próprio Cache-Control (ex.: catálogo público
    da Frente 3) não é sobrescrita.
    """

    # "/area/": a Minha área da cliente (dados pessoais, link secreto) também não pode ficar em cache.
    PREFIXOS = ("/api/", "/painel", "/entrar", "/trocar-senha", "/recuperar", "/admin", "/area/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resposta = self.get_response(request)
        if request.path.startswith(self.PREFIXOS) and not resposta.has_header("Cache-Control"):
            add_never_cache_headers(resposta)
        return resposta
