from django.urls import path

from . import paginas, views

urlpatterns = [
    path("painel/gestao/", paginas.gestao),
    path("agenda/<str:token>.ics", views.feed_ics),
]
