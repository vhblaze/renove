"""Agenda (seção 6 da especificação): Agendamento, EventoAgendamento e Bloqueio.

Quem escreve nestas tabelas é SEMPRE `agenda.servicos` / `agenda.transicoes` / `agenda.bloqueios`
(sob a trava da agenda e com evento de auditoria). Não grave `Agendamento` direto de outro app.
"""

import secrets
import uuid

from django.db import models
from django.db.models import F, Q


class StatusAgendamento(models.TextChoices):
    SOLICITADO = "SOLICITADO"
    CONFIRMADO = "CONFIRMADO"
    REALIZADO = "REALIZADO"
    RECUSADO = "RECUSADO"
    EXPIRADO = "EXPIRADO"
    CANCELADO = "CANCELADO"
    NAO_COMPARECEU = "NAO_COMPARECEU"


# RN-22: o que ocupa a agenda (e o que libera o horário).
STATUS_QUE_OCUPAM = (
    StatusAgendamento.SOLICITADO,
    StatusAgendamento.CONFIRMADO,
    StatusAgendamento.REALIZADO,
    StatusAgendamento.NAO_COMPARECEU,
)
STATUS_QUE_LIBERAM = (
    StatusAgendamento.RECUSADO,
    StatusAgendamento.EXPIRADO,
    StatusAgendamento.CANCELADO,
)
# Ainda "vivos" para efeito de RN-08 (limite por celular) e de RN-24 (bloqueio não derruba).
STATUS_ATIVOS = (StatusAgendamento.SOLICITADO, StatusAgendamento.CONFIRMADO)


class Origem(models.TextChoices):
    SITE = "SITE"
    PAINEL = "PAINEL"


class Autor(models.TextChoices):
    CLIENTE = "CLIENTE"
    ANA = "ANA"
    SISTEMA = "SISTEMA"


_ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem I, O, 0, 1


def gerar_codigo() -> str:
    """Código curto do pedido (8 caracteres), mostrado à cliente. Não é segredo nem identifica a cliente."""
    return "".join(secrets.choice(_ALFABETO_CODIGO) for _ in range(8))


class Agendamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    codigo = models.CharField(max_length=8, unique=True, default=gerar_codigo)

    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, related_name="agendamentos")
    servico = models.ForeignKey("catalogo.Servico", on_delete=models.PROTECT, related_name="+")
    # RN-03: nome, duração e preço são COPIADOS na criação; mudar o catálogo não altera o que já existe.
    servico_nome = models.CharField(max_length=60)
    duracao_min = models.PositiveSmallIntegerField()
    preco_centavos = models.PositiveIntegerField()

    inicio = models.DateTimeField()
    fim = models.DateTimeField()  # sempre calculado no servidor: inicio + duracao_min
    # fim + intervalo entre atendimentos, vigente na criação. É a fronteira usada pelo teste de
    # sobreposição (RN-01) e pela restrição de exclusão do PostgreSQL. Mudar o parâmetro depois não
    # reescreve agendamentos existentes (seção 5.1).
    ocupa_ate = models.DateTimeField()

    status = models.CharField(max_length=20, choices=StatusAgendamento.choices)
    origem = models.CharField(max_length=10, choices=Origem.choices)
    preferencia = models.CharField(max_length=120, blank=True)  # ex.: "pedras quentes" (D-09)
    observacao = models.CharField(max_length=200, blank=True)  # ex.: nome informado diferente (UC02 A5)
    motivo = models.CharField(max_length=200, blank=True)  # recusa / cancelamento
    expira_em = models.DateTimeField(null=True, blank=True)  # só pedidos do site (RN-07)

    # Combo da Frente 5 (D-06). Fica como UUID simples porque a tabela do combo nasce na Frente 5;
    # ela pode trocar por ForeignKey numa migração (os valores já são os ids do combo).
    combo_id = models.UUIDField(null=True, blank=True)

    versao = models.PositiveIntegerField(default=1)  # controle otimista: sobe a cada mudança
    lembrete_email_em = models.DateTimeField(null=True, blank=True)  # RF-20: lembrete enviado (uma vez só)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["inicio"]
        indexes = [
            models.Index(fields=["status", "inicio"]),
            models.Index(fields=["inicio", "ocupa_ate"]),
            models.Index(fields=["status", "expira_em"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(fim__gt=F("inicio")), name="agendamento_fim_depois_do_inicio"),
            models.CheckConstraint(condition=Q(ocupa_ate__gte=F("fim")), name="agendamento_ocupa_ate_depois_do_fim"),
        ]
        # A restrição de exclusão contra sobreposição (seção 10.2) é PostgreSQL-only e fica na
        # migração 0002 (RunSQL), para o resto do projeto continuar abrindo em SQLite.

    def __str__(self):
        return f"{self.codigo} {self.servico_nome} {self.inicio:%d/%m %H:%M} [{self.status}]"


class EventoAgendamento(models.Model):
    """Trilha de auditoria IMUTÁVEL (RN-26, RNF-17): toda criação e mudança de agendamento gera um."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agendamento = models.ForeignKey(Agendamento, on_delete=models.PROTECT, related_name="eventos")
    tipo = models.CharField(max_length=30)  # CRIADO, APROVADO, RECUSADO, EXPIRADO, CANCELADO, REMARCADO, ...
    status_anterior = models.CharField(max_length=20, choices=StatusAgendamento.choices, null=True, blank=True)
    status_novo = models.CharField(max_length=20, choices=StatusAgendamento.choices, null=True, blank=True)
    autor = models.CharField(max_length=10, choices=Autor.choices)
    motivo = models.CharField(max_length=200, blank=True)
    ocorrido_em = models.DateTimeField()
    # Versão do agendamento DEPOIS deste evento. Ordena o histórico sem depender do relógio (dois
    # eventos podem ter o mesmo instante) e garante UM evento por mudança (RN-26).
    versao = models.PositiveIntegerField()

    class Meta:
        ordering = ["versao", "ocorrido_em"]
        indexes = [models.Index(fields=["agendamento", "ocorrido_em"])]
        constraints = [models.UniqueConstraint(fields=["agendamento", "versao"], name="evento_um_por_versao")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Evento de agendamento é imutável.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Evento de agendamento é imutável.")


class Bloqueio(models.Model):
    """Período em que a Ana não atende (RF-12). O motivo é INTERNO: nunca vai a respostas públicas (RN-25)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    motivo = models.CharField(max_length=120, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["inicio"]
        indexes = [models.Index(fields=["inicio", "fim"])]
        constraints = [models.CheckConstraint(condition=Q(fim__gt=F("inicio")), name="bloqueio_fim_depois_do_inicio")]

    def __str__(self):
        return f"Bloqueio {self.inicio:%d/%m %H:%M}–{self.fim:%H:%M}"
