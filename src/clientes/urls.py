from django.urls import path

from . import views

urlpatterns = [
    path("clientes", views.ClientesView.as_view()),
    path("clientes/<uuid:pk>", views.ClienteDetalheView.as_view()),
    path("clientes/<uuid:pk>/novo-link", views.NovoLinkView.as_view()),
    path("clientes/<uuid:pk>/combos", views.CombosDaClienteView.as_view()),
]
