from django.shortcuts import render

from contas.paginas import exige_ana


def inicio(request):
    """Placeholder: a página pública (T01) é da Frente 3 e substitui esta."""
    return render(request, "inicio.html")


@exige_ana
def painel(request):
    """Placeholder: a agenda (T07) é da Frente 4 e substitui esta."""
    return render(request, "painel.html")
