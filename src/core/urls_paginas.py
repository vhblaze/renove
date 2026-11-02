from django.urls import path

from . import paginas

urlpatterns = [
    path("", paginas.inicio),
    path("painel/", paginas.painel),
]
