from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        # Cada app pode declarar rotinas agendadas em <app>/rotinas.py (veja core/agendador.py).
        autodiscover_modules("rotinas")
