"""Vendas e combos no painel (Frente 5: RF-24 a RF-27, T11). Todas exigem a Ana.

    GET  /api/vendas?de=&ate=           vendas do período (também alimenta os indicadores)
    POST /api/vendas                    201 · 422 (desconto sem motivo, CT-29) · 409 VENDA_JA_REGISTRADA
    POST /api/vendas/{id}/estorno       200 · 409 COMBO_COM_USO (CT-30)
    GET  /api/combos/{id}               saldo e movimentos
    POST /api/combos/{id}/estornos      devolve uma sessão (correção, motivo obrigatório)
"""

from datetime import timedelta

from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.models import Agendamento
from agenda.views import _parse_data
from catalogo.models import PlanoCombo, Servico
from clientes.views import obter_cliente
from core.erros import ErroDominio

from . import servicos
from .models import ComboCliente, Venda
from .serializers import MotivoSerializer, VendaEntradaSerializer
from .vendas_dict import movimento_para_dict, venda_para_dict

MAXIMO_DIAS = 370


def _ou_404(modelo, pk, nome):
    if pk is None:
        return None
    try:
        return modelo.objects.get(pk=pk)
    except modelo.DoesNotExist as erro:
        raise ErroDominio("NAO_ENCONTRADO", f"{nome} não encontrado.", status=404) from erro


def combo_detalhe(combo) -> dict:
    return {**servicos.saldo_para_dict(combo), "movimentos": [movimento_para_dict(m) for m in combo.movimentos.all()]}


class VendasView(APIView):
    def get(self, request):
        de = _parse_data(request.query_params.get("de"), "de")
        ate = _parse_data(request.query_params.get("ate"), "ate")
        if ate < de or ate - de > timedelta(days=MAXIMO_DIAS):
            raise ErroDominio("VALIDACAO", "Período inválido.", {"campos": {"ate": ["Até 1 ano."]}}, status=422)
        vendas = Venda.objects.select_related("cliente").filter(vendida_em__gte=de, vendida_em__lte=ate)
        return Response([venda_para_dict(v) for v in vendas])

    def post(self, request):
        entrada = VendaEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        venda = servicos.registrar_venda(
            cliente=obter_cliente(d["cliente_id"]),
            tipo=d["tipo"],
            forma_pagamento=d["forma_pagamento"],
            plano=_ou_404(PlanoCombo, d.get("plano_id"), "Plano"),
            agendamento=_ou_404(Agendamento, d.get("agendamento_id"), "Agendamento"),
            servico=_ou_404(Servico, d.get("servico_id"), "Serviço"),
            valor_cobrado_centavos=d.get("valor_cobrado_centavos"),
            motivo_desconto=d["motivo_desconto"],
            vendida_em=d.get("vendida_em"),
            sessoes_ja_usadas=d["sessoes_ja_usadas"],
        )
        resposta = venda_para_dict(venda)
        if venda.combo_id:
            resposta["combo"] = servicos.saldo_para_dict(venda.combo)
        return Response(resposta, status=201)


class EstornoVendaView(APIView):
    def post(self, request, pk):
        entrada = MotivoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return Response(venda_para_dict(servicos.estornar_venda(pk, entrada.validated_data["motivo"])))


class ComboView(APIView):
    def get(self, request, pk):
        return Response(combo_detalhe(_ou_404(ComboCliente, pk, "Combo")))


class EstornoDebitoView(APIView):
    def post(self, request, pk):
        entrada = MotivoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        servicos.estornar_debito(pk, entrada.validated_data["motivo"], entrada.validated_data.get("agendamento_id"))
        return Response(combo_detalhe(ComboCliente.objects.get(pk=pk)))
