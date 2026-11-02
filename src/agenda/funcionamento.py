"""Gancho de RF-28 / CT-32: mudança de funcionamento que deixaria agendamentos futuros fora do horário."""

from core import relogio

from .disponibilidade import cabe_no_funcionamento
from .models import STATUS_ATIVOS, Agendamento


def agendamentos_fora_do_novo_horario(periodos: list[tuple]) -> list[dict]:
    """Registrado em `AgendaConfig.ready()` via `core.ganchos.validador_funcionamento`.

    `periodos`: [(dia_semana, time_inicio, time_fim), ...] — o NOVO funcionamento proposto.
    """
    por_dia: dict[int, list] = {}
    for dia, abre, fecha in periodos:
        por_dia.setdefault(dia, []).append((abre, fecha))

    agora, fuso = relogio.agora(), relogio.fuso()
    afetados = []
    futuros = Agendamento.objects.filter(status__in=STATUS_ATIVOS, inicio__gte=agora).order_by("inicio")
    for ag in futuros:
        if ag.status == "SOLICITADO" and ag.expira_em and ag.expira_em <= agora:
            continue  # pedido vencido já não ocupa o horário
        dia = ag.inicio.astimezone(fuso).weekday()
        if not cabe_no_funcionamento(ag.inicio, ag.fim, por_dia.get(dia, []), fuso):
            afetados.append(
                {
                    "codigo": ag.codigo,
                    "inicio": ag.inicio.astimezone(fuso).isoformat(),
                    "servico": ag.servico_nome,
                    "status": ag.status,
                }
            )
    return afetados
