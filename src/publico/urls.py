from django.urls import path

from . import views

urlpatterns = [
    path("publico/catalogo", views.CatalogoView.as_view()),
    path("publico/solicitacoes", views.SolicitacoesView.as_view()),
    path("publico/area/<str:token>", views.AreaView.as_view()),
    path("publico/area/<str:token>/agendamentos/<str:codigo>/cancelamento", views.CancelamentoView.as_view()),
]
