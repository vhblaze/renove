from datetime import timedelta

from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from agenda.disponibilidade import horarios_livres
from catalogo.models import PlanoCombo, Servico
from configuracao.models import Configuracao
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
        {"servicos": servicos, "planos": planos, "proximo": proximo, "whatsapp_ana": link_whatsapp_ana(cfg)},
    )


@ensure_csrf_cookie
def agendar(request):  # T02, T03 e T04 (uma página, três passos)
    return render(request, "publico/agendar.html")


@ensure_csrf_cookie
def area(request, token):  # T05: o token é lido pelo script a partir do endereço; a página não o repete
    return render(request, "publico/area.html")
