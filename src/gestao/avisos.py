"""Avisos por e-mail (RF-18, RF-20). O envio em si fica em core.email (provedor trocável).

- Novo pedido do site ⇒ e-mail para a Ana (Configuracao.email_avisos), depois do COMMIT (falha não desfaz o pedido).
- Lembrete 24 h antes ⇒ e-mail para a cliente com e-mail, se a Ana ligou a opção; uma única vez por agendamento
  e nunca para agendamento cancelado (só CONFIRMADO recebe).
"""

from datetime import timedelta

from django.db import transaction

from agenda.models import Agendamento, StatusAgendamento
from configuracao.models import Configuracao
from core import email, relogio
from painel.whatsapp import primeiro_nome, quando


def aviso_novo_pedido(agendamento) -> None:
    destino = Configuracao.obter().email_avisos
    if not destino:
        return
    expira = agendamento.expira_em.astimezone(relogio.fuso())
    texto = (
        f"Novo pedido de horário pelo site:\n\n"
        f"{agendamento.servico_nome}, {quando(agendamento)}\n"
        f"Cliente: {agendamento.cliente.nome}\n"
        f"Código: {agendamento.codigo}\n\n"
        f"Responda até {expira:%d/%m às %H:%M}; depois disso o pedido expira e o horário volta para o site.\n"
        f"Abra o painel em Pedidos para aprovar ou recusar."
    )
    email.enviar_depois_do_commit(destino, f"Renove: novo pedido para {quando(agendamento)}", texto)


def enviar_lembretes(agora=None) -> int:
    """Rotina (a cada 15 min): CONFIRMADO começando nas próximas 24 h, cliente com e-mail, ainda sem lembrete."""
    if not Configuracao.obter().lembrete_email_ativo:
        return 0
    agora = agora or relogio.agora()
    enviados = 0
    with transaction.atomic():
        pendentes = (
            Agendamento.objects.select_for_update(skip_locked=True)
            .select_related("cliente")
            .filter(status=StatusAgendamento.CONFIRMADO, inicio__gt=agora, inicio__lte=agora + timedelta(hours=24),
                    lembrete_email_em__isnull=True)
            .exclude(cliente__email="")
        )
        for ag in pendentes:
            texto = (
                f"Olá, {primeiro_nome(ag.cliente.nome)}! Lembrando sua sessão na Renove: {ag.servico_nome}, "
                f"{quando(ag)}.\n\nSe precisar remarcar, fale com a Ana pelo WhatsApp. Até lá!"
            )
            email.enviar_depois_do_commit(ag.cliente.email, f"Lembrete: sua sessão {quando(ag)}", texto)
            Agendamento.objects.filter(pk=ag.pk).update(lembrete_email_em=agora)  # sem mexer na versao
            enviados += 1
    return enviados
