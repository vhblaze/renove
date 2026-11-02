from django.urls import path

from . import paginas

urlpatterns = [
    path("entrar/", paginas.entrar),
    path("trocar-senha/", paginas.trocar_senha),
    path("recuperar/", paginas.recuperar),
]
