"""Painel de indicadores (RF-30, UC16, US-12). Tudo CALCULADO a partir de agendamentos, vendas e despesas;
nada é digitado. Dinheiro em centavos (soma de inteiros, sem ponto flutuante).

Definições (registradas também no manual; a especificação pede para combinar com a Ana):
- atendida: cliente com pelo menos 1 atendimento REALIZADO no período;
- nova: atendida cujo PRIMEIRO realizado da vida está no período;
- recorrente: atendida que já tinha realizado antes do período;
- sem retorno: cliente ativa cujo último realizado foi há mais de 60 dias e sem horário futuro marcado.
"""

from datetime import date, datetime, time, timedelta

from django.db.models import Count, Max, Min, Q, Sum

from agenda.models import Agendamento, StatusAgendamento
from clientes.models import Cliente
from combos.models import TipoVenda, Venda
from core import relogio
from core.formatos import link_whatsapp
from painel.whatsapp import primeiro_nome

from .models import Despesa

S = StatusAgendamento
DIAS_SEM_RETORNO = 60


def _limites(de: date, ate: date):
    fuso = relogio.fuso()
    return datetime.combine(de, time.min, tzinfo=fuso), datetime.combine(ate + timedelta(days=1), time.min, tzinfo=fuso)


def _receita_por(vendas, tipo) -> list[dict]:
    grupos = (
        vendas.filter(tipo=tipo)
        .values("descricao")
        .annotate(total=Sum("valor_cobrado_centavos"), quantidade=Count("id"))
        .order_by("-total", "descricao")
    )
    return [{"nome": g["descricao"], "total_centavos": g["total"], "quantidade": g["quantidade"]} for g in grupos]


def sem_retorno(hoje: date, dias: int = DIAS_SEM_RETORNO) -> list[dict]:
    corte = datetime.combine(hoje - timedelta(days=dias), time.min, tzinfo=relogio.fuso())
    agora = relogio.agora()
    candidatas = (
        Cliente.objects.filter(ativo=True, anonimizado_em__isnull=True)
        .annotate(
            ultimo=Max("agendamentos__inicio", filter=Q(agendamentos__status=S.REALIZADO)),
            futuros=Count(
                "agendamentos",
                filter=Q(agendamentos__status__in=(S.SOLICITADO, S.CONFIRMADO), agendamentos__inicio__gt=agora),
            ),
        )
        .filter(ultimo__lt=corte, futuros=0)
        .order_by("ultimo")
    )
    resultado = []
    for c in candidatas:
        mensagem = f"Olá, {primeiro_nome(c.nome)}! Sentimos sua falta na Renove. Que tal agendar uma sessão?"
        resultado.append({
            "id": str(c.id),
            "nome": c.nome,
            "ultimo_atendimento": c.ultimo.astimezone(relogio.fuso()).date().isoformat(),
            "dias": (hoje - c.ultimo.astimezone(relogio.fuso()).date()).days,
            "whatsapp": link_whatsapp(c.celular, mensagem),
        })
    return resultado


def calcular(de: date, ate: date) -> dict:
    inicio, fim = _limites(de, ate)
    no_periodo = Agendamento.objects.filter(inicio__gte=inicio, inicio__lt=fim)
    realizados = no_periodo.filter(status=S.REALIZADO)
    atendidas = set(realizados.values_list("cliente_id", flat=True))
    primeiros = dict(
        Agendamento.objects.filter(status=S.REALIZADO, cliente_id__in=atendidas)
        .values("cliente_id")
        .annotate(primeiro=Min("inicio"))
        .values_list("cliente_id", "primeiro")
    )
    novas = {c for c, primeiro in primeiros.items() if primeiro >= inicio}

    vendas = Venda.objects.filter(vendida_em__gte=de, vendida_em__lte=ate, estornada_em__isnull=True)
    despesas = Despesa.objects.filter(data__gte=de, data__lte=ate)
    receita = vendas.aggregate(t=Sum("valor_cobrado_centavos"))["t"] or 0
    total_despesas = despesas.aggregate(t=Sum("valor_centavos"))["t"] or 0
    por_categoria = [
        {"categoria": g["categoria"], "total_centavos": g["total"]}
        for g in despesas.values("categoria").annotate(total=Sum("valor_centavos")).order_by("-total")
    ]
    return {
        "de": de.isoformat(),
        "ate": ate.isoformat(),
        "sem_dados": not (no_periodo.exists() or vendas.exists() or despesas.exists()),
        "clientes": {"atendidas": len(atendidas), "novas": len(novas), "recorrentes": len(atendidas - novas)},
        "atendimentos": {
            "realizados": realizados.count(),
            "faltas": no_periodo.filter(status=S.NAO_COMPARECEU).count(),
            "cancelados": no_periodo.filter(status=S.CANCELADO).count(),
        },
        "receita_centavos": receita,
        "receita_por_servico": _receita_por(vendas, TipoVenda.SESSAO_AVULSA),
        "receita_por_plano": _receita_por(vendas, TipoVenda.COMBO),
        "despesas_centavos": total_despesas,
        "despesas_por_categoria": por_categoria,
        "saldo_centavos": receita - total_despesas,
        "sem_retorno": sem_retorno(relogio.hoje()),
    }
