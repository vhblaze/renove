from functools import wraps

from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

from . import servicos


def exige_ana(view):
    """Decorator para PÁGINAS do painel: manda para o login (ou para a troca de senha)."""

    @wraps(view)
    def interna(request, *args, **kwargs):
        usuario = request.user
        if not (usuario.is_authenticated and usuario.is_active and usuario.is_staff):
            return redirect("/entrar/")
        if usuario.deve_trocar_senha:
            return redirect("/trocar-senha/")
        return view(request, *args, **kwargs)

    return interna


@ensure_csrf_cookie
def entrar(request):  # T06
    usuario = request.user
    if usuario.is_authenticated and usuario.is_staff and not usuario.deve_trocar_senha:
        return redirect("/painel/")
    return render(request, "contas/entrar.html")


@ensure_csrf_cookie
def trocar_senha(request):
    if not request.user.is_authenticated:
        return redirect("/entrar/")
    return render(request, "contas/trocar_senha.html")


@ensure_csrf_cookie
def recuperar(request):
    return render(request, "contas/recuperar.html", {"email_ativo": servicos.email_de_recuperacao_ativo()})
