"""Ligação entre a agenda e os combos (contrato da agenda, seção 3). Roda DENTRO da transação da mudança de
situação: um ErroDominio aqui desfaz a mudança inteira, e "realizado sem débito" nunca existe (D-08)."""

from .models import MotivoMovimento
from .servicos import debitar, exigir_vinculo_valido

MOTIVO_DO_EVENTO = {"REALIZADO": MotivoMovimento.REALIZADO, "FALTA": MotivoMovimento.FALTA}


def combo_na_agenda(agendamento, evento, opcoes):
    if not agendamento.combo_id:
        return
    if evento.tipo in ("CRIADO", "APROVADO", "REMARCADO"):
        # RN-16 na criação (agendar direto), na aprovação com vínculo e na nova data (US-08)
        exigir_vinculo_valido(agendamento.combo_id, agendamento)
    elif evento.tipo in MOTIVO_DO_EVENTO:  # CT-19, CT-21
        debitar(agendamento.combo_id, agendamento, MOTIVO_DO_EVENTO[evento.tipo])
    elif evento.tipo == "CANCELADO" and opcoes.get("tardio") and opcoes.get("debitar_tardio"):  # RN-13, CT-26
        debitar(agendamento.combo_id, agendamento, MotivoMovimento.CANCELAMENTO_TARDIO)
    # CORRECAO (falta → realizado): o débito da falta é mantido; nada a fazer.
