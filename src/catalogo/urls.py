from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("servicos", views.ServicoViewSet, basename="servico")
router.register("planos", views.PlanoComboViewSet, basename="plano")

urlpatterns = router.urls
