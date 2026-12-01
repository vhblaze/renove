from django.apps import AppConfig


class CombosConfig(AppConfig):
    """Frente 5: combos da cliente, movimentos (débito/estorno) e vendas."""

    name = "combos"

    def ready(self):
        from core import ganchos

        from .ganchos import combo_na_agenda

        # D-08: o débito acontece DENTRO da transação que muda a situação do agendamento.
        ganchos.apos_transicao_agendamento(combo_na_agenda)
