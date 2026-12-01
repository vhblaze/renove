from django.urls import path

from . import paginas

urlpatterns = [
    path("", paginas.inicio),
    path("agendar/", paginas.agendar),
    # "/area/<token>/": o filtro de log (core.logs) mascara qualquer caminho com "/area/".
    path("area/<str:token>/", paginas.area),
]
