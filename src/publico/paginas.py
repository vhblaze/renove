from datetime import timedelta

from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from agenda.disponibilidade import horarios_livres
from catalogo.models import PlanoCombo, Servico
from configuracao.models import Configuracao, FuncionamentoPeriodo
from core import relogio
from core.formatos import formatar_hora, formatar_moeda

from .servicos import link_whatsapp_ana


def _duracao(minutos: int) -> str:
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas} h" + (f" {resto} min" if resto else "")


DIAS_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
DIAS_DE_BUSCA = 7  # a capa procura a próxima vaga só na semana seguinte: é um convite, não a agenda inteira


def _quando_legivel(inicio, hoje) -> str:
    """'hoje às 14:00', 'amanhã às 09:30' ou 'quinta, 05/11 às 14:00' (fuso do negócio)."""
    local = inicio.astimezone(relogio.fuso())
    dia, hora = local.date(), formatar_hora(local)
    if dia == hoje:
        return f"hoje às {hora}"
    if dia == hoje + timedelta(days=1):
        return f"amanhã às {hora}"
    return f"{DIAS_SEMANA[dia.weekday()]}, {dia:%d/%m} às {hora}"


def _proxima_vaga(servico, hoje):
    """Primeiro horário livre do serviço pelas regras do site (RN-05). Só janelas: nunca dados de clientes (RN-25)."""
    for d in range(DIAS_DE_BUSCA):
        janelas = horarios_livres(servico, hoje + timedelta(days=d), para_site=True)
        if janelas:
            return janelas[0].inicio
    return None


DIAS_CURTOS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def _funcionamento_resumido() -> list[str]:
    """['Seg a sáb: 08:00 às 20:00', 'Dom: fechado'] a partir da configuração (dias seguidos iguais ficam juntos)."""
    por_dia = {d: [] for d in range(7)}
    for periodo in FuncionamentoPeriodo.objects.all():
        por_dia[periodo.dia_semana].append(f"{formatar_hora(periodo.inicio)} às {formatar_hora(periodo.fim)}")
    grupos = []  # [primeiro_dia, ultimo_dia, texto]
    for dia in range(7):
        texto = " e ".join(por_dia[dia]) or "fechado"
        if grupos and grupos[-1][2] == texto:
            grupos[-1][1] = dia
        else:
            grupos.append([dia, dia, texto])
    linhas = []
    for primeiro, ultimo, texto in grupos:
        dias = DIAS_CURTOS[primeiro] if primeiro == ultimo else f"{DIAS_CURTOS[primeiro]} a {DIAS_CURTOS[ultimo]}"
        linhas.append(f"{dias.capitalize()}: {texto}")
    return linhas


def inicio(request):  # T01
    cfg = Configuracao.obter()
    hoje = relogio.hoje()
    servicos, proximo = [], None
    for s in Servico.objects.filter(ativo=True):
        vaga = _proxima_vaga(s, hoje)
        item = {"id": s.id, "nome": s.nome, "duracao": _duracao(s.duracao_min),
                "preco": formatar_moeda(s.preco_avulso_centavos), "aceita_combo": s.aceita_combo,
                "proxima_vaga": _quando_legivel(vaga, hoje) if vaga else "",
                "proxima_data": vaga.astimezone(relogio.fuso()).date().isoformat() if vaga else ""}
        servicos.append(item)
        if vaga and (proximo is None or vaga < proximo["inicio"]):
            proximo = {"inicio": vaga, "quando": item["proxima_vaga"], "data": item["proxima_data"],
                       "servico": s.nome, "servico_id": s.id, "duracao": item["duracao"], "preco": item["preco"]}
    planos = [
        {"nome": p.nome, "sessoes": p.quantidade_sessoes, "validade_dias": p.validade_dias,
         "preco": formatar_moeda(p.preco_centavos),
         "por_sessao": formatar_moeda(p.preco_centavos // p.quantidade_sessoes)}
        for p in PlanoCombo.objects.filter(ativo=True)
    ]
    return render(
        request,
        "publico/inicio.html",
        {"servicos": servicos, "planos": planos, "proximo": proximo, "whatsapp_ana": link_whatsapp_ana(cfg),
         "funcionamento": _funcionamento_resumido(), "cancelamento_horas": cfg.cancelamento_sem_prejuizo_horas},
    )


@ensure_csrf_cookie
def agendar(request):  # T02, T03 e T04 (uma página, três passos)
    return render(request, "publico/agendar.html")


@ensure_csrf_cookie
def area(request, token):  # T05: o token é lido pelo script a partir do endereço; a página não o repete
    return render(request, "publico/area.html")
