"""Permissões padrão da API. Toda permissão é verificada no servidor (seção 4.3).

- `EhAna`: padrão de TODA a API (settings). Exige a Ana autenticada, ativa e com a
  senha já trocada. Endpoints públicos precisam declarar `permission_classes = [AllowAny]`.
- `EhAnaTrocaPendente`: igual, mas aceita quem ainda deve trocar a senha (só para
  logout, "quem sou eu" e a própria troca de senha).
"""

from rest_framework.permissions import BasePermission

from core.erros import ErroDominio


class EhAnaTrocaPendente(BasePermission):
    def has_permission(self, request, view):
        usuario = request.user
        return bool(usuario and usuario.is_authenticated and usuario.is_active and usuario.is_staff)


class EhAna(EhAnaTrocaPendente):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.user.deve_trocar_senha:
            raise ErroDominio(
                "TROCA_SENHA_OBRIGATORIA",
                "Troque a senha temporária para continuar.",
                status=403,
            )
        return True
