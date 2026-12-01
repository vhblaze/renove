from django.urls import path

from . import paginas

urlpatterns = [path("painel/gestao/", paginas.gestao)]
