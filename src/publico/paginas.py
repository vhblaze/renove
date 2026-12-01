from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from catalogo.models import PlanoCombo, Servico
from configuracao.models import Configuracao
from core.formatos import formatar_moeda

from .servicos import link_whatsapp_ana


def _duracao(minutos: int) -> str:
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas} h" + (f" {resto} min" if resto else "")


def inicio(request):  # T01
    cfg = Configuracao.obter()
    servicos = [
        {"id": s.id, "nome": s.nome, "duracao": _duracao(s.duracao_min), "preco": formatar_moeda(s.preco_avulso_centavos),
         "aceita_combo": s.aceita_combo}
        for s in Servico.objects.filter(ativo=True)
    ]
    planos = [
        {"nome": p.nome, "sessoes": p.quantidade_sessoes, "validade_dias": p.validade_dias,
         "preco": formatar_moeda(p.preco_centavos),
         "por_sessao": formatar_moeda(p.preco_centavos // p.quantidade_sessoes)}
        for p in PlanoCombo.objects.filter(ativo=True)
    ]
    return render(
        request,
        "publico/inicio.html",
        {"servicos": servicos, "planos": planos, "whatsapp_ana": link_whatsapp_ana(cfg)},
    )


@ensure_csrf_cookie
def agendar(request):  # T02, T03 e T04 (uma página, três passos)
    return render(request, "publico/agendar.html")


@ensure_csrf_cookie
def area(request, token):  # T05: o token é lido pelo script a partir do endereço; a página não o repete
    return render(request, "publico/area.html")
