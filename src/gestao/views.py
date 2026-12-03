"""Gestão (Frente 6). Todas exigem a Ana.

    GET/POST /api/despesas?de=&ate=        RF-29 · GET /api/despesas/categorias (sugestões)
    PUT/DELETE /api/despesas/{id}
    GET  /api/indicadores?de=&ate=         RF-30, US-12
    GET  /api/lembretes                    RF-19: sessões CONFIRMADAS de amanhã com o link wa.me pronto
    POST /api/clientes/{id}/anonimizacao   RF-31 {"confirmar": true}
    GET  /api/exportacoes/{vendas|despesas|atendimentos}.csv?de=&ate=   RF-32 (Could)
    GET  /api/exportacoes/{vendas|despesas|atendimentos}.pdf?de=&ate=   RF-32: o mesmo relatório em PDF
    POST/DELETE /api/configuracao/feed-ics  RF-21: gera (ou desliga) o link secreto do feed .ics
    GET  /agenda/{token}.ics               o feed em si (fora de /api: é lido pelo Google Agenda, sem sessão)
"""

import csv
from datetime import timedelta

from django.http import Http404, HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.models import Agendamento, StatusAgendamento
from agenda.views import _parse_data
from combos.models import Venda
from configuracao.models import Configuracao
from core import relogio
from core.erros import ErroDominio
from painel import whatsapp

from . import anonimizacao, ics, indicadores, pdf
from .models import Despesa
from .serializers import DespesaSerializer

MAXIMO_DIAS = 370


def _periodo(request):
    de = _parse_data(request.query_params.get("de"), "de")
    ate = _parse_data(request.query_params.get("ate"), "ate")
    if ate < de or ate - de > timedelta(days=MAXIMO_DIAS):
        raise ErroDominio("VALIDACAO", "Período inválido.", {"campos": {"ate": ["De 1 dia a 1 ano."]}}, status=422)
    return de, ate


def despesa_para_dict(d: Despesa) -> dict:
    return {"id": str(d.id), "descricao": d.descricao, "categoria": d.categoria,
            "valor_centavos": d.valor_centavos, "data": d.data.isoformat()}


def _obter_despesa(pk) -> Despesa:
    try:
        return Despesa.objects.get(pk=pk)
    except Despesa.DoesNotExist as erro:
        raise ErroDominio("NAO_ENCONTRADO", "Despesa não encontrada.", status=404) from erro


class DespesasView(APIView):
    def get(self, request):
        de, ate = _periodo(request)
        return Response([despesa_para_dict(d) for d in Despesa.objects.filter(data__gte=de, data__lte=ate)])

    def post(self, request):
        entrada = DespesaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return Response(despesa_para_dict(Despesa.objects.create(**entrada.validated_data)), status=201)


class DespesaDetalheView(APIView):
    def put(self, request, pk):
        despesa = _obter_despesa(pk)
        entrada = DespesaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        for campo, valor in entrada.validated_data.items():
            setattr(despesa, campo, valor)
        despesa.save()
        return Response(despesa_para_dict(despesa))

    def delete(self, request, pk):
        _obter_despesa(pk).delete()
        return Response(status=204)


class CategoriasView(APIView):
    def get(self, request):
        return Response(sorted(set(Despesa.objects.values_list("categoria", flat=True))))


class IndicadoresView(APIView):
    def get(self, request):
        de, ate = _periodo(request)
        return Response(indicadores.calcular(de, ate))


class LembretesView(APIView):
    def get(self, request):
        amanha = relogio.hoje() + timedelta(days=1)
        inicio, fim = indicadores._limites(amanha, amanha)
        sessoes = Agendamento.objects.select_related("cliente").filter(
            status=StatusAgendamento.CONFIRMADO, inicio__gte=inicio, inicio__lt=fim
        )
        return Response({
            "dia": amanha.isoformat(),
            "lembretes": [
                {"id": str(a.id), "cliente": a.cliente.nome, "servico_nome": a.servico_nome,
                 "inicio": a.inicio.astimezone(relogio.fuso()).isoformat(),
                 "whatsapp": whatsapp.link_para_cliente(a, whatsapp.mensagem_lembrete(a))}
                for a in sessoes
            ],
        })


class AnonimizacaoView(APIView):
    def post(self, request, pk):
        if request.data.get("confirmar") is not True:
            raise ErroDominio("VALIDACAO", "Confirme a anonimização.", {"campos": {"confirmar": ["Obrigatório."]}}, status=422)
        cliente = anonimizacao.anonimizar(pk)
        return Response({"id": str(cliente.id), "nome": cliente.nome, "anonimizado_em": cliente.anonimizado_em.isoformat()})


def _reais(centavos: int) -> str:
    return f"{centavos // 100},{centavos % 100:02d}"


TITULOS = {"vendas": "Vendas", "despesas": "Despesas", "atendimentos": "Atendimentos"}


def _tabela(tipo: str, de, ate) -> tuple[list, list[list], list, list | None]:
    """Dados de uma exportação: (cabeçalho, linhas, alinhamento das colunas, linha de total).
    A mesma tabela alimenta o CSV e o PDF, para os dois nunca divergirem."""
    fuso = relogio.fuso()
    if tipo == "vendas":
        vendas = list(Venda.objects.select_related("cliente").filter(vendida_em__gte=de, vendida_em__lte=ate).order_by("vendida_em"))
        linhas = [[v.vendida_em.strftime("%d/%m/%Y"), v.cliente.nome, v.descricao, _reais(v.valor_tabela_centavos),
                   _reais(v.valor_cobrado_centavos), v.motivo_desconto, v.forma_pagamento, "sim" if v.estornada_em else "não"]
                  for v in vendas]
        recebido = sum(v.valor_cobrado_centavos for v in vendas if not v.estornada_em)
        return (["data", "cliente", "descricao", "tabela_reais", "cobrado_reais", "motivo_desconto", "pagamento", "estornada"],
                linhas, [None, None, None, pdf.DIREITA, pdf.DIREITA, None, None, None],
                ["", "", "Total recebido (sem estornadas)", "", _reais(recebido), "", "", ""])
    if tipo == "despesas":
        despesas = list(Despesa.objects.filter(data__gte=de, data__lte=ate).order_by("data"))
        linhas = [[d.data.strftime("%d/%m/%Y"), d.descricao, d.categoria, _reais(d.valor_centavos)] for d in despesas]
        return (["data", "descricao", "categoria", "valor_reais"], linhas, [None, None, None, pdf.DIREITA],
                ["", "Total", "", _reais(sum(d.valor_centavos for d in despesas))])
    if tipo == "atendimentos":
        inicio, fim = indicadores._limites(de, ate)
        linhas = []
        for a in Agendamento.objects.select_related("cliente").filter(inicio__gte=inicio, inicio__lt=fim).order_by("inicio"):
            local = a.inicio.astimezone(fuso)
            linhas.append([local.strftime("%d/%m/%Y"), local.strftime("%H:%M"), a.cliente.nome, a.servico_nome,
                           a.status, "sim" if a.combo_id else "não", a.codigo])
        return ["data", "hora", "cliente", "servico", "situacao", "combo", "codigo"], linhas, [None] * 7, None
    raise ErroDominio("NAO_ENCONTRADO", "Exportação não encontrada.", status=404)


class ExportacaoView(APIView):
    """CSV com separador ";" e vírgula decimal: abre direto no Excel em português."""

    def get(self, request, tipo):
        de, ate = _periodo(request)
        cabecalho, linhas, _, _ = _tabela(tipo, de, ate)
        resposta = HttpResponse(content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = f'attachment; filename="renove-{tipo}-{de}-a-{ate}.csv"'
        resposta.write("\ufeff")  # BOM: o Excel reconhece o UTF-8 (acentos)
        escrita = csv.writer(resposta, delimiter=";")
        escrita.writerow(cabecalho)
        escrita.writerows(linhas)
        return resposta


class ExportacaoPdfView(APIView):
    """O mesmo relatório em PDF (A4 deitado), com total no fim, para imprimir ou mandar ao contador."""

    def get(self, request, tipo):
        de, ate = _periodo(request)
        cabecalho, linhas, alinhamento, total = _tabela(tipo, de, ate)
        periodo = f"{de.strftime('%d/%m/%Y')} a {ate.strftime('%d/%m/%Y')}"
        emitido = relogio.agora().astimezone(relogio.fuso()).strftime("%d/%m/%Y %H:%M")
        conteudo = pdf.gerar(f"Renove · {TITULOS[tipo]}", f"Período: {periodo} · {len(linhas)} registro(s) · emitido em {emitido}",
                             cabecalho, linhas, alinhamento, total)
        resposta = HttpResponse(conteudo, content_type="application/pdf")
        resposta["Content-Disposition"] = f'attachment; filename="renove-{tipo}-{de}-a-{ate}.pdf"'
        resposta["Cache-Control"] = "no-store"
        return resposta


class FeedIcsView(APIView):
    def get(self, request):
        return Response({"ativo": bool(Configuracao.obter().feed_ics_hash)})

    def post(self, request):
        token = ics.novo_token()
        return Response({"ativo": True, "url": request.build_absolute_uri(f"/agenda/{token}.ics")})

    def delete(self, request):
        ics.desligar()
        return Response({"ativo": False})


def feed_ics(request, token):
    """Público por URL secreta. Token errado ⇒ 404 sem detalhes."""
    if not ics.token_valido(token):
        raise Http404
    resposta = HttpResponse(ics.gerar(), content_type="text/calendar; charset=utf-8")
    resposta["Cache-Control"] = "no-store"
    return resposta
