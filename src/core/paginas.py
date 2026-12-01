from django.shortcuts import render

from contas.paginas import exige_ana


@exige_ana
def painel(request):
    """Placeholder: a agenda (T07) é da Frente 4 e substitui esta."""
    return render(request, "painel.html")
