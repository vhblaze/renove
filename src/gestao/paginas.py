from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from contas.paginas import exige_ana


@exige_ana
@ensure_csrf_cookie
def gestao(request):  # T12 (despesas), T13 (indicadores) e lembretes
    return render(request, "painel/gestao.html")
