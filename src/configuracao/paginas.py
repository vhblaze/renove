from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from contas.paginas import exige_ana


@exige_ana
@ensure_csrf_cookie
def configuracao(request):  # T14
    return render(request, "configuracao/configuracao.html")
