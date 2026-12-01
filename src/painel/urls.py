from django.urls import path

from . import views

urlpatterns = [
    path("painel/hoje", views.HojeView.as_view()),
    path("solicitacoes", views.SolicitacoesView.as_view()),
    path("solicitacoes/contador", views.ContadorPendentesView.as_view()),
    path("solicitacoes/<uuid:pk>/aprovacao", views.AprovacaoView.as_view()),
    path("solicitacoes/<uuid:pk>/recusa", views.RecusaView.as_view()),
    path("agendamentos/<uuid:pk>/cancelamento", views.CancelamentoView.as_view()),
]
