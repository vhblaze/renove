from django.db import transaction

from core import ganchos
from core.erros import ErroDominio

from .models import Configuracao, periodos_atuais, substituir_periodos


def atualizar(parametros: dict, periodos: list[tuple] | None) -> Configuracao:
    """Aplica parâmetros e (opcionalmente) os períodos de funcionamento — RF-28 / UC17.

    Roda sob a mesma trava da agenda. Se a mudança de funcionamento deixar agendamentos
    futuros fora do horário, recusa com 409 AGENDAMENTOS_AFETADOS e a lista deles (CT-32).
    Mudanças valem para NOVAS operações; nada existente é alterado em silêncio (seção 5.1).
    """
    with transaction.atomic():
        cfg = Configuracao.obter_travada()

        if periodos is not None:
            novos = sorted(periodos)
            if novos != sorted(periodos_atuais()):
                afetados = ganchos.agendamentos_afetados_por_funcionamento(novos)
                if afetados:
                    raise ErroDominio(
                        "AGENDAMENTOS_AFETADOS",
                        "Há agendamentos futuros fora do novo horário de funcionamento.",
                        {"agendamentos": afetados},
                    )
                substituir_periodos(novos)

        for campo, valor in parametros.items():
            setattr(cfg, campo, valor)
        cfg.save()
        return cfg
