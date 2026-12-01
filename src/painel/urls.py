from django.urls import path

from . import atendimentos, views

urlpatterns = [
    path("painel/hoje", views.HojeView.as_view()),
    path("solicitacoes", views.SolicitacoesView.as_view()),
    path("solicitacoes/contador", views.ContadorPendentesView.as_view()),
    path("solicitacoes/<uuid:pk>/aprovacao", views.AprovacaoView.as_view()),
    path("solicitacoes/<uuid:pk>/recusa", views.RecusaView.as_view()),
    path("agendamentos/<uuid:pk>/cancelamento", views.CancelamentoView.as_view()),
    path("agendamentos", atendimentos.AgendarView.as_view()),
    path("agendamentos/<uuid:pk>/realizado", atendimentos.RealizadoView.as_view()),
    path("agendamentos/<uuid:pk>/falta", atendimentos.FaltaView.as_view()),
    path("agendamentos/<uuid:pk>/correcao", atendimentos.CorrecaoView.as_view()),
    path("agendamentos/<uuid:pk>/remarcacao", atendimentos.RemarcacaoView.as_view()),
]
