from django.apps import AppConfig


class AgendaConfig(AppConfig):
    name = "agenda"

    def ready(self):
        from core import ganchos

        from .funcionamento import agendamentos_fora_do_novo_horario

        # RF-28 / CT-32: a tela de configuração pergunta à agenda antes de mudar o funcionamento.
        ganchos.validador_funcionamento(agendamentos_fora_do_novo_horario)
