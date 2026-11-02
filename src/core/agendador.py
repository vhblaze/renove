"""Agendador de rotinas (UC18) que funciona em hospedagem gratuita, sem worker permanente.

Como funciona: qualquer coisa (cron do servidor, GitHub Actions `schedule`, monitor
externo...) chama a cada ~5 min

    python manage.py rodar_rotinas          # ou POST /api/interno/rotinas com X-Cron-Token

e o agendador executa só as rotinas "devidas", conforme a última execução gravada no
banco. Se o disparo atrasar, a rotina recupera na próxima chamada.

Para criar uma rotina (qualquer frente), em `<app>/rotinas.py`:

    from core.agendador import rotina, a_cada, diaria, mensal

    @rotina("expirar_pedidos", a_cada(minutos=5))
    def expirar_pedidos():
        ...           # DEVE ser idempotente
        return "3 pedidos expirados"   # texto opcional, vira o 'último resultado'
"""

import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction

from . import relogio
from .models import ExecucaoRotina

logger = logging.getLogger(__name__)

# Tolerância para disparos que chegam alguns segundos "antes" do intervalo cheio.
FOLGA_SEGUNDOS = 30


@dataclass(frozen=True)
class AgendaIntervalo:
    minutos: int

    def devida(self, ultima: datetime | None, agora: datetime) -> bool:
        if ultima is None:
            return True
        return agora - ultima >= timedelta(minutes=self.minutos) - timedelta(seconds=FOLGA_SEGUNDOS)


@dataclass(frozen=True)
class AgendaDiaria:
    hora: int
    minuto: int = 0

    def devida(self, ultima: datetime | None, agora: datetime) -> bool:
        previsto = agora.replace(hour=self.hora, minute=self.minuto, second=0, microsecond=0)
        return agora >= previsto and (ultima is None or ultima < previsto)


@dataclass(frozen=True)
class AgendaMensal:
    dia: int
    hora: int = 0
    minuto: int = 0

    def devida(self, ultima: datetime | None, agora: datetime) -> bool:
        previsto = agora.replace(
            day=self.dia, hour=self.hora, minute=self.minuto, second=0, microsecond=0
        )
        return agora >= previsto and (ultima is None or ultima < previsto)


def a_cada(minutos: int) -> AgendaIntervalo:
    return AgendaIntervalo(minutos)


def diaria(hora: int, minuto: int = 0) -> AgendaDiaria:
    return AgendaDiaria(hora, minuto)


def mensal(dia: int = 1, hora: int = 0, minuto: int = 0) -> AgendaMensal:
    if not 1 <= dia <= 28:
        raise ValueError("Dia do mês deve estar entre 1 e 28.")
    return AgendaMensal(dia, hora, minuto)


@dataclass(frozen=True)
class Rotina:
    nome: str
    agenda: AgendaIntervalo | AgendaDiaria | AgendaMensal
    funcao: Callable[[], str | None]


_registro: dict[str, Rotina] = {}


def rotina(nome: str, agenda):
    def registrar(funcao):
        _registro[nome] = Rotina(nome, agenda, funcao)
        return funcao

    return registrar


def rotinas_registradas() -> list[Rotina]:
    return sorted(_registro.values(), key=lambda r: r.nome)


@dataclass
class ResultadoRotina:
    nome: str
    executada: bool
    resultado: str = ""
    erro: str = ""


def _executar_uma(r: Rotina, forcar: bool) -> ResultadoRotina:
    agora = relogio.agora()
    try:
        with transaction.atomic():
            controle, _ = ExecucaoRotina.objects.select_for_update().get_or_create(nome=r.nome)
            if not forcar and not r.agenda.devida(controle.ultima_execucao, agora):
                return ResultadoRotina(r.nome, executada=False)
            texto = r.funcao() or ""
            controle.ultima_execucao = agora
            controle.ultimo_resultado = texto
            controle.ultimo_erro = ""
            controle.save()
            return ResultadoRotina(r.nome, executada=True, resultado=texto)
    except Exception:  # noqa: BLE001 — uma rotina com erro não pode derrubar as outras
        erro = traceback.format_exc()
        logger.error("Rotina %s falhou:\n%s", r.nome, erro)
        # A transação da rotina foi desfeita; registra a falha à parte. Sem atualizar
        # `ultima_execucao`, a rotina é tentada de novo no próximo disparo.
        controle, _ = ExecucaoRotina.objects.get_or_create(nome=r.nome)
        controle.ultimo_erro = erro[-2000:]
        controle.ultimo_erro_em = agora
        controle.save(update_fields=["ultimo_erro", "ultimo_erro_em"])
        return ResultadoRotina(r.nome, executada=True, erro=erro.strip().splitlines()[-1])


def executar_devidas(nome: str | None = None, forcar: bool = False) -> list[ResultadoRotina]:
    """Executa as rotinas devidas (ou a rotina `nome`; com `forcar`, mesmo que não devida)."""
    alvo = rotinas_registradas()
    if nome:
        alvo = [r for r in alvo if r.nome == nome]
        if not alvo:
            raise KeyError(f"Rotina desconhecida: {nome}")
    return [_executar_uma(r, forcar) for r in alvo]
