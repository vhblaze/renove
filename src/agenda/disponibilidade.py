"""Cálculo de horários livres (seção 10.1, RF-02, UC01).

`calcular_opcoes` é uma função PURA (sem banco, sem relógio): recebe tudo pronto, o que a torna
trivial de testar. `horarios_livres` junta o banco e o relógio oficial. O cálculo serve só para
EXIBIÇÃO; quem garante a ausência de conflito é a gravação sob trava (`agenda.servicos`).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q

from configuracao.models import Configuracao, periodos_do_dia
from core import relogio

from .models import STATUS_QUE_OCUPAM, Agendamento, Bloqueio, StatusAgendamento


@dataclass(frozen=True)
class Janela:
    inicio: datetime
    fim: datetime


def combinar(dia: date, hora: time, fuso: ZoneInfo) -> datetime:
    return datetime.combine(dia, hora, tzinfo=fuso)


def cabe_no_funcionamento(inicio: datetime, fim: datetime, periodos: Iterable[tuple[time, time]], fuso: ZoneInfo) -> bool:
    """RN-02: o atendimento INTEIRO [inicio, fim) cabe num período do dia. Terminar às 20:00 é válido."""
    inicio, fim = inicio.astimezone(fuso), fim.astimezone(fuso)
    if inicio.date() != fim.date():
        return False
    return any(abre <= inicio.time() and fim.time() <= fecha for abre, fecha in periodos)


def calcular_opcoes(
    *,
    duracao_min: int,
    data: date,
    agora: datetime,
    fuso: ZoneInfo,
    periodos: Iterable[tuple[time, time]],
    ocupados: Iterable[tuple[datetime, datetime]],
    bloqueios: Iterable[tuple[datetime, datetime]],
    grade_min: int,
    intervalo_min: int,
    a_partir_de: datetime,
    horizonte_dias: int | None = None,
) -> list[Janela]:
    """Inícios possíveis (de `grade_min` em `grade_min` minutos) para um atendimento de `duracao_min`.

    - `ocupados`: pares (inicio, ocupa_ate) dos agendamentos que ocupam a agenda (RN-22). O intervalo
      vale nos DOIS lados: o candidato ocupa [s, f + intervalo) e o existente [inicio, ocupa_ate).
    - `bloqueios`: pares (inicio, fim). Com bloqueio NÃO há intervalo (D-07).
    - `a_partir_de`: nenhum início anterior a ele é oferecido (site: agora + antecedência; painel: agora).
    - `horizonte_dias`: só para o site (RN-05); None = sem limite (painel, RN-10).
    """
    if data < agora.astimezone(fuso).date():
        return []
    if horizonte_dias is not None and data > agora.astimezone(fuso).date() + timedelta(days=horizonte_dias):
        return []

    gap = timedelta(minutes=intervalo_min)
    duracao = timedelta(minutes=duracao_min)
    meia_noite = combinar(data, time.min, fuso)
    ocupados, bloqueios = list(ocupados), list(bloqueios)
    opcoes: list[Janela] = []

    for abre, fecha in periodos:
        abre_min = abre.hour * 60 + abre.minute
        fecha_min = fecha.hour * 60 + fecha.minute
        inicio_min = -(-abre_min // grade_min) * grade_min  # primeiro múltiplo da grade >= abertura
        while inicio_min + duracao_min <= fecha_min:  # RN-02: termina até o fechamento (20:00 vale)
            s = meia_noite + timedelta(minutes=inicio_min)
            f = s + duracao
            inicio_min += grade_min

            if s < a_partir_de:
                continue
            if any(s < ocupa_ate and inicio_a < f + gap for inicio_a, ocupa_ate in ocupados):
                continue
            if any(s < fim_b and inicio_b < f for inicio_b, fim_b in bloqueios):
                continue
            opcoes.append(Janela(s, f))
    return opcoes


def horarios_livres(servico, data: date, *, para_site: bool = True) -> list[Janela]:
    """Horários livres de `servico` em `data`, com o banco e o relógio oficial.

    `para_site=True` aplica antecedência mínima e horizonte (RN-05); `False` é para a Ana agendando
    direto (RN-10: sem limite de antecedência ou horizonte, mas sem oferecer o que já passou).
    Nunca expõe nomes, celulares ou motivos de bloqueio (RN-25): só devolve janelas.
    """
    cfg = Configuracao.obter()
    agora, fuso = relogio.agora(), relogio.fuso()
    inicio_dia = combinar(data, time.min, fuso)
    fim_dia = inicio_dia + timedelta(days=1)
    gap = timedelta(minutes=cfg.intervalo_min)

    # Pedido vencido (expira_em <= agora) já não ocupa o horário, mesmo que a rotina de expiração
    # ainda não tenha rodado.
    vencido = Q(status=StatusAgendamento.SOLICITADO, expira_em__lte=agora)
    ocupados = (
        Agendamento.objects.filter(status__in=STATUS_QUE_OCUPAM, inicio__lt=fim_dia + gap, ocupa_ate__gt=inicio_dia)
        .exclude(vencido)
        .values_list("inicio", "ocupa_ate")
    )
    bloqueios = Bloqueio.objects.filter(inicio__lt=fim_dia, fim__gt=inicio_dia).values_list("inicio", "fim")

    return calcular_opcoes(
        duracao_min=servico.duracao_min,
        data=data,
        agora=agora,
        fuso=fuso,
        periodos=periodos_do_dia(data.weekday()),
        ocupados=ocupados,
        bloqueios=bloqueios,
        grade_min=cfg.grade_min,
        intervalo_min=cfg.intervalo_min,
        a_partir_de=agora + timedelta(hours=cfg.antecedencia_pedido_horas) if para_site else agora,
        horizonte_dias=cfg.horizonte_dias if para_site else None,
    )
