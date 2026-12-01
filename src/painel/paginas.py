"""Páginas do painel da Ana (Frente 4). Os dados chegam pela API; aqui só servimos o HTML."""

from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from contas.paginas import exige_ana


@exige_ana
@ensure_csrf_cookie
def pedidos(request):  # T08 — Pedidos pendentes (RF-10, US-04)
    return render(request, "painel/pedidos.html")
