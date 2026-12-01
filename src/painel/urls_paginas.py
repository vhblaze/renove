from django.urls import path

from . import paginas

urlpatterns = [
    path("painel/pedidos/", paginas.pedidos),
    path("painel/clientes/", paginas.clientes),
    path("painel/clientes/<uuid:pk>/", paginas.ficha),
]
