from django.urls import path

from . import views

urlpatterns = [
    path("despesas", views.DespesasView.as_view()),
    path("despesas/categorias", views.CategoriasView.as_view()),
    path("despesas/<uuid:pk>", views.DespesaDetalheView.as_view()),
    path("indicadores", views.IndicadoresView.as_view()),
    path("lembretes", views.LembretesView.as_view()),
    path("clientes/<uuid:pk>/anonimizacao", views.AnonimizacaoView.as_view()),
    path("exportacoes/<str:tipo>.csv", views.ExportacaoView.as_view()),
    path("exportacoes/<str:tipo>.pdf", views.ExportacaoPdfView.as_view()),
    path("configuracao/feed-ics", views.FeedIcsView.as_view()),
]
