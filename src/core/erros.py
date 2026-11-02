"""Formato de erro uniforme da API (seção 13.2):

    { "codigo": "HORARIO_OCUPADO", "mensagem": "...", "detalhes": {...} }

O front-end escolhe o texto a exibir a partir do `codigo`. Use `ErroDominio` nas
regras de negócio; o handler converte no status HTTP certo.
"""

from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response


class ErroDominio(Exception):
    """Violação de regra de negócio. Padrão: 409 (conflito)."""

    def __init__(self, codigo: str, mensagem: str, detalhes: dict | None = None, status: int = 409):
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
        self.detalhes = detalhes or {}
        self.status = status


def corpo_erro(codigo: str, mensagem: str, detalhes: dict | None = None) -> dict:
    return {"codigo": codigo, "mensagem": mensagem, "detalhes": detalhes or {}}


def tratar_excecao(exc, contexto):
    if isinstance(exc, ErroDominio):
        return Response(corpo_erro(exc.codigo, exc.mensagem, exc.detalhes), status=exc.status)

    if isinstance(exc, exceptions.ValidationError):
        return Response(
            corpo_erro("VALIDACAO", "Confira os campos informados.", {"campos": exc.detail}),
            status=422,
        )
    # Ordem importa: NotAuthenticated/AuthenticationFailed antes de PermissionDenied.
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        return Response(corpo_erro("NAO_AUTENTICADO", "Faça login para continuar."), status=401)
    if isinstance(exc, exceptions.PermissionDenied):
        return Response(corpo_erro("ACESSO_NEGADO", "Você não tem acesso a este recurso."), status=403)
    if isinstance(exc, (Http404, exceptions.NotFound)):
        return Response(corpo_erro("NAO_ENCONTRADO", "Recurso não encontrado."), status=404)
    if isinstance(exc, exceptions.MethodNotAllowed):
        return Response(corpo_erro("METODO_NAO_PERMITIDO", "Método não permitido."), status=405)
    if isinstance(exc, exceptions.ParseError):
        return Response(corpo_erro("REQUISICAO_INVALIDA", "Corpo da requisição inválido."), status=400)

    # Qualquer outra exceção da DRF: mantém o status, no formato uniforme.
    # (import tardio: rest_framework.views importa as permissões, que importam este módulo)
    from rest_framework.views import exception_handler

    resposta = exception_handler(exc, contexto)
    if resposta is not None:
        resposta.data = corpo_erro("ERRO", str(getattr(exc, "detail", "Erro na requisição.")))
    return resposta
