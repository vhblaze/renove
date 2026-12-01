"""Anonimização (RF-31, RN-28, LGPD, CT-34): a pedido da cliente ou pela rotina de retenção (P-11).

Nome, celular, e-mail, observações e o link da Minha área são substituídos/apagados. Agendamentos, vendas e combos
PERMANECEM para a estatística, sem identificação. A observação dos agendamentos também é limpa, porque pode
conter o nome digitado no pedido (UC02 A5).
"""

import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, OuterRef

from agenda.models import Agendamento, StatusAgendamento
from clientes.models import Cliente
from combos.models import ComboCliente, StatusCombo, Venda
from configuracao.models import Configuracao
from core import relogio
from core.erros import ErroDominio

NOME_ANONIMO = "Cliente anonimizada"


def _celular_anonimo() -> str:
    # Mantém a unicidade da coluna (14 caracteres) sem parecer um número de verdade.
    while True:
        valor = "anon-" + secrets.token_hex(4) + "x"
        if not Cliente.objects.filter(celular=valor).exists():
            return valor


@transaction.atomic
def anonimizar(cliente_id) -> Cliente:
    cliente = Cliente.objects.select_for_update().filter(pk=cliente_id).first()
    if cliente is None:
        raise ErroDominio("NAO_ENCONTRADO", "Cliente não encontrada.", status=404)
    if cliente.anonimizado_em:
        raise ErroDominio("JA_ANONIMIZADA", "Esta cliente já foi anonimizada.")
    agora = relogio.agora()
    if cliente.agendamentos.filter(
        status__in=(StatusAgendamento.SOLICITADO, StatusAgendamento.CONFIRMADO), inicio__gt=agora
    ).exists():
        raise ErroDominio(
            "TEM_HORARIO_FUTURO", "A cliente tem horário marcado. Cancele ou recuse antes de anonimizar."
        )
    cliente.nome = NOME_ANONIMO
    cliente.celular = _celular_anonimo()
    cliente.email = ""
    cliente.observacoes = ""
    cliente.token_area_hash = None
    cliente.ativo = False
    cliente.anonimizado_em = agora
    cliente.save()
    Agendamento.objects.filter(cliente=cliente).update(observacao="")
    return cliente


def retencao_vencida():
    """Clientes sem nenhum atendimento, venda ou combo válido nos últimos `retencao_meses` (P-11: 24)."""
    meses = Configuracao.obter().retencao_meses
    agora = relogio.agora()
    corte = agora - timedelta(days=30 * meses)
    return Cliente.objects.filter(anonimizado_em__isnull=True, criado_em__lt=corte).exclude(
        Exists(Agendamento.objects.filter(cliente=OuterRef("pk"), inicio__gte=corte))
    ).exclude(
        Exists(Venda.objects.filter(cliente=OuterRef("pk"), vendida_em__gte=corte.date()))
    ).exclude(
        Exists(ComboCliente.objects.filter(cliente=OuterRef("pk"), status=StatusCombo.ATIVO))
    )


def aplicar_retencao() -> int:
    total = 0
    for cliente in retencao_vencida():
        anonimizar(cliente.pk)
        total += 1
    return total
