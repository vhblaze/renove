from django.urls import path

from . import views

urlpatterns = [
    path("publico/disponibilidade", views.DisponibilidadePublicaView.as_view()),
    path("publico/disponibilidade/dias", views.DiasComVagaPublicaView.as_view()),
    path("agenda", views.AgendaView.as_view()),
    path("agenda/horarios-livres", views.HorariosLivresPainelView.as_view()),
    path("bloqueios", views.BloqueiosView.as_view()),
    path("bloqueios/<uuid:pk>", views.BloqueioDetalheView.as_view()),
    path("agendamentos/<uuid:pk>/historico", views.HistoricoView.as_view()),
]
