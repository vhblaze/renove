"""Feed .ics somente leitura (RF-21, risco R-04): a Ana assina no Google Agenda e vê os atendimentos lá.

A URL é secreta (token de 256 bits; só o SHA-256 fica no banco) porque o feed traz nomes de clientes.
Gerar um novo link desliga o anterior. Datas em UTC (formato aceito por qualquer calendário).
"""

import hashlib
import secrets
from datetime import UTC, timedelta

from agenda.models import Agendamento, Bloqueio, StatusAgendamento
from configuracao.models import Configuracao
from core import relogio

S = StatusAgendamento
DIAS_PASSADOS, DIAS_FUTUROS = 30, 180


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def novo_token() -> str:
    token = secrets.token_urlsafe(32)
    Configuracao.objects.filter(pk=Configuracao.obter().pk).update(feed_ics_hash=_hash(token))
    return token


def desligar() -> None:
    Configuracao.objects.filter(pk=Configuracao.obter().pk).update(feed_ics_hash="")


def token_valido(token: str) -> bool:
    esperado = Configuracao.obter().feed_ics_hash
    return bool(esperado) and bool(token) and secrets.compare_digest(esperado, _hash(token))


def _utc(momento) -> str:
    return momento.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _escapar(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace(";", "\;").replace(",", "\,").replace("\n", "\n")


def gerar() -> str:
    agora = relogio.agora()
    de, ate = agora - timedelta(days=DIAS_PASSADOS), agora + timedelta(days=DIAS_FUTUROS)
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Renove//Agenda//PT-BR", "CALSCALE:GREGORIAN",
              "X-WR-CALNAME:Renove", "X-WR-TIMEZONE:America/Sao_Paulo"]
    agendamentos = (
        Agendamento.objects.select_related("cliente")
        .filter(inicio__gte=de, inicio__lte=ate, status__in=(S.SOLICITADO, S.CONFIRMADO, S.REALIZADO))
        .exclude(status=S.SOLICITADO, expira_em__lte=agora)
    )
    for a in agendamentos:
        pendente = " (aguardando aprovação)" if a.status == S.SOLICITADO else ""
        linhas += ["BEGIN:VEVENT", f"UID:{a.id}@renove", f"DTSTAMP:{_utc(agora)}", f"DTSTART:{_utc(a.inicio)}",
                   f"DTEND:{_utc(a.fim)}", f"SUMMARY:{_escapar(a.cliente.nome + ' — ' + a.servico_nome + pendente)}",
                   f"DESCRIPTION:{_escapar('Código ' + a.codigo + (' · combo' if a.combo_id else ''))}",
                   "END:VEVENT"]
    for b in Bloqueio.objects.filter(fim__gte=de, inicio__lte=ate):
        linhas += ["BEGIN:VEVENT", f"UID:{b.id}@renove-bloqueio", f"DTSTAMP:{_utc(agora)}", f"DTSTART:{_utc(b.inicio)}",
                   f"DTEND:{_utc(b.fim)}", f"SUMMARY:{_escapar('Bloqueado' + (': ' + b.motivo if b.motivo else ''))}",
                   "END:VEVENT"]
    linhas.append("END:VCALENDAR")
    return "\r\n".join(linhas) + "\r\n"
