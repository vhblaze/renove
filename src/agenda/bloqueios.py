"""Bloqueios (RF-12, UC09, RN-24): períodos em que a Ana não atende.

Um bloqueio NUNCA derruba um agendamento: sobre SOLICITADO ou CONFIRMADO ele é recusado e os
conflitos são listados. Entre atendimento e bloqueio não vale o intervalo de 10 min (D-07).
"""

from datetime import date, datetime, time, timedelta

from django.db import transaction

from configuracao.models import Configuracao
from core import relogio
from core.erros import ErroDominio

from .disponibilidade import combinar
from .models import STATUS_ATIVOS, Agendamento, Bloqueio
from .servicos import erro_validacao, expirar_vencidos

# Atalhos da UC09: manhã (08–12), tarde (12–20) e dia inteiro.
ATALHOS = {"manha": (time(8, 0), time(12, 0)), "tarde": (time(12, 0), time(20, 0)), "dia_inteiro": None}


def periodo_do_atalho(dia: date, atalho: str) -> tuple[datetime, datetime]:
    if atalho not in ATALHOS:
        raise erro_validacao("atalho", "Use manha, tarde ou dia_inteiro.")
    fuso = relogio.fuso()
    inicio_dia = combinar(dia, time.min, fuso)
    horas = ATALHOS[atalho]
    if horas is None:
        return inicio_dia, inicio_dia + timedelta(days=1)
    return combinar(dia, horas[0], fuso), combinar(dia, horas[1], fuso)


def _detalhe(ag: Agendamento) -> dict:
    return {
        "codigo": ag.codigo,
        "inicio": ag.inicio.astimezone(relogio.fuso()).isoformat(),
        "servico": ag.servico_nome,
        "status": ag.status,
    }


@transaction.atomic
def criar_bloqueio(inicio: datetime, fim: datetime, motivo: str = "") -> Bloqueio:
    Configuracao.obter_travada()  # mesma trava dos pedidos: pedido × bloqueio simultâneos (CT-08)
    expirar_vencidos()
    if inicio.tzinfo is None or fim.tzinfo is None:
        raise erro_validacao("inicio", "Informe data e hora com fuso horário.")
    if fim <= inicio:
        raise erro_validacao("fim", "O fim deve ser depois do início.")

    conflitos = list(
        Agendamento.objects.filter(status__in=STATUS_ATIVOS, inicio__lt=fim, fim__gt=inicio).order_by("inicio")
    )
    if conflitos:
        raise ErroDominio(
            "BLOQUEIO_CONFLITA",
            "Há agendamentos nesse período. Remarque ou cancele antes de bloquear.",
            {"agendamentos": [_detalhe(c) for c in conflitos]},
        )
    return Bloqueio.objects.create(inicio=inicio, fim=fim, motivo=motivo.strip()[:120])


def remover_bloqueio(bloqueio_id) -> None:
    apagados, _ = Bloqueio.objects.filter(pk=bloqueio_id).delete()
    if not apagados:
        raise ErroDominio("NAO_ENCONTRADO", "Bloqueio não encontrado.", status=404)
