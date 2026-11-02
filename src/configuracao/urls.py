from django.urls import path

from . import views

urlpatterns = [
    path("configuracao", views.ConfiguracaoView.as_view()),
]
