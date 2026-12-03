from django.contrib.auth import login, logout, update_session_auth_hash
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import servicos
from .permissoes import EhAnaTrocaPendente
from .serializers import (
    LoginSerializer,
    PedirLinkSerializer,
    RecuperacaoSerializer,
    RedefinirPorLinkSerializer,
    TrocarSenhaSerializer,
)


def _dados_usuario(usuario):
    return {
        "email": usuario.email,
        "nome": usuario.nome,
        "deve_trocar_senha": usuario.deve_trocar_senha,
    }


class CsrfView(APIView):
    """GET /api/auth/csrf — entrega o token CSRF (e o cookie) para clientes JS."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrf_token": get_token(request)})


# Login e recuperação não têm sessão ainda; o csrf_protect abaixo mantém a proteção CSRF
# mesmo sem SessionAuthentication.


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """POST /api/auth/login — 200, 401 (credenciais), 429 (bloqueio temporário)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        dados = LoginSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        usuario = servicos.autenticar_ana(
            request, dados.validated_data["email"], dados.validated_data["senha"]
        )
        login(request, usuario)  # gira a sessão (evita fixação de sessão)
        return Response(_dados_usuario(usuario))


class LogoutView(APIView):
    permission_classes = [EhAnaTrocaPendente]

    def post(self, request):
        logout(request)
        return Response({"ok": True})


class EuView(APIView):
    """GET /api/auth/eu — quem está logada (o front usa para decidir a tela)."""

    permission_classes = [EhAnaTrocaPendente]

    def get(self, request):
        return Response(_dados_usuario(request.user))


class TrocarSenhaView(APIView):
    """POST /api/auth/trocar-senha — obrigatória no primeiro acesso."""

    permission_classes = [EhAnaTrocaPendente]

    def post(self, request):
        dados = TrocarSenhaSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        servicos.trocar_senha(
            request.user, dados.validated_data["senha_atual"], dados.validated_data["nova_senha"]
        )
        update_session_auth_hash(request, request.user)  # mantém esta sessão válida
        return Response(_dados_usuario(request.user))


@method_decorator(csrf_protect, name="dispatch")
class RecuperacaoView(APIView):
    """POST /api/auth/recuperacao — redefine a senha com o código de recuperação (D-11).

    Devolve um NOVO código, mostrado uma única vez. 200, 401, 422, 429."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        dados = RecuperacaoSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        novo = servicos.recuperar_senha(
            dados.validated_data["email"],
            dados.validated_data["codigo"],
            dados.validated_data["nova_senha"],
        )
        return Response({"ok": True, "novo_codigo_recuperacao": novo})


@method_decorator(csrf_protect, name="dispatch")
class PedirLinkView(APIView):
    """POST /api/auth/recuperacao/link — manda o link de redefinição por e-mail (D-11, Should).

    Responde SEMPRE 200 com o mesmo corpo: não revela se o e-mail existe nem se há e-mail configurado."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        dados = PedirLinkSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        servicos.pedir_link_recuperacao(dados.validated_data["email"], request.build_absolute_uri)
        return Response({"ok": True})


@method_decorator(csrf_protect, name="dispatch")
class RedefinirPorLinkView(APIView):
    """POST /api/auth/recuperacao/link/confirmacao — troca a senha com o link do e-mail. 200, 401, 422."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        dados = RedefinirPorLinkSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        servicos.redefinir_senha_por_link(
            dados.validated_data["uid"], dados.validated_data["token"], dados.validated_data["nova_senha"]
        )
        return Response({"ok": True})
