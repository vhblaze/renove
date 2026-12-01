from django.urls import path

from . import views

urlpatterns = [
    path("vendas", views.VendasView.as_view()),
    path("vendas/<uuid:pk>/estorno", views.EstornoVendaView.as_view()),
    path("combos/<uuid:pk>", views.ComboView.as_view()),
    path("combos/<uuid:pk>/estornos", views.EstornoDebitoView.as_view()),
]
