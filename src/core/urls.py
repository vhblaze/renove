from django.urls import path

from . import views

urlpatterns = [
    path("saude", views.SaudeView.as_view()),
    path("interno/rotinas", views.DispararRotinasView.as_view()),
    path("interno/ip", views.DiagnosticoIPView.as_view()),
]
