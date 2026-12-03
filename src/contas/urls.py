from django.urls import path

from . import views

urlpatterns = [
    path("csrf", views.CsrfView.as_view()),
    path("login", views.LoginView.as_view()),
    path("logout", views.LogoutView.as_view()),
    path("eu", views.EuView.as_view()),
    path("trocar-senha", views.TrocarSenhaView.as_view()),
    path("recuperacao", views.RecuperacaoView.as_view()),
    path("recuperacao/link", views.PedirLinkView.as_view()),
    path("recuperacao/link/confirmacao", views.RedefinirPorLinkView.as_view()),
]
