"""Clientes no painel da Ana (Frente 5: RF-22, US-10, T10). Todas exigem a Ana (permissão padrão).

    GET  /api/clientes?q=&situacao=ativas|inativas|todas   busca por nome ou celular
    POST /api/clientes                                      201 · 409 CELULAR_EXISTENTE (detalhes.id = a ficha existente)
    GET  /api/clientes/{id}                                 ficha: dados, histórico, combos com saldo, vendas
    PUT  /api/clientes/{id}                                 editar ou inativar (nunca excluir quem tem histórico)
    POST /api/clientes/{id}/novo-link                       novo link da Minha área (invalida o anterior)
    GET  /api/clientes/{id}/combos?servico=&data=           combos que podem ser vinculados (RN-16)
"""

import re

from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.serializers import agendamento_para_dict
from agenda.views import _parse_data, _parse_servico
from combos.models import ComboCliente
from combos.servicos import combos_aplicaveis, saldo_para_dict
from combos.vendas_dict import movimento_para_dict, venda_para_dict
from core.erros import ErroDominio
from core.formatos import link_whatsapp

from . import servicos
from .models import Cliente
from .serializers import ClienteEntradaSerializer

LIMITE_LISTA = 100


def cliente_para_dict(c: Cliente) -> dict:
    return {
        "id": str(c.id),
        "nome": c.nome,
        "celular": c.celular,
        "email": c.email,
        "observacoes": c.observacoes,
        "ativo": c.ativo,
        "tem_link_area": bool(c.token_area_hash),
        "criado_em": c.criado_em.isoformat(),
    }


def obter_cliente(pk) -> Cliente:
    try:
        return Cliente.objects.get(pk=pk, anonimizado_em__isnull=True)
    except Cliente.DoesNotExist as erro:
        raise ErroDominio("NAO_ENCONTRADO", "Cliente não encontrada.", status=404) from erro


def _celular_existente(celular, ignorar_id=None):
    existente = Cliente.objects.filter(celular=celular).exclude(pk=ignorar_id).first()
    if existente:
        raise ErroDominio(
            "CELULAR_EXISTENTE",
            f"Este celular já é de {existente.nome}.",
            {"id": str(existente.id), "nome": existente.nome},
        )


class ClientesView(APIView):
    def get(self, request):
        consulta = Cliente.objects.filter(anonimizado_em__isnull=True)
        situacao = request.query_params.get("situacao", "ativas")
        if situacao == "ativas":
            consulta = consulta.filter(ativo=True)
        elif situacao == "inativas":
            consulta = consulta.filter(ativo=False)
        termo = (request.query_params.get("q") or "").strip()
        if termo:
            digitos = re.sub(r"\D", "", termo)
            filtro = Q(nome__icontains=termo)
            if len(digitos) >= 4:
                filtro |= Q(celular__contains=digitos)
            consulta = consulta.filter(filtro)
        return Response([cliente_para_dict(c) for c in consulta.order_by("nome")[:LIMITE_LISTA]])

    def post(self, request):
        entrada = ClienteEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        _celular_existente(dados["celular"])
        try:
            with transaction.atomic():
                cliente = Cliente.objects.create(**dados)
        except IntegrityError:  # corrida com outro cadastro do mesmo celular
            _celular_existente(dados["celular"])
            raise
        return Response(cliente_para_dict(cliente), status=201)


class ClienteDetalheView(APIView):
    def get(self, request, pk):
        cliente = obter_cliente(pk)
        combos = list(cliente.combos.order_by("-comprado_em", "-criado_em"))
        dados = cliente_para_dict(cliente)
        dados["agendamentos"] = [
            agendamento_para_dict(a) for a in cliente.agendamentos.select_related("cliente").order_by("-inicio")[:100]
        ]
        dados["combos"] = [
            {**saldo_para_dict(c), "movimentos": [movimento_para_dict(m) for m in c.movimentos.all()]} for c in combos
        ]
        dados["vendas"] = [venda_para_dict(v) for v in cliente.vendas.all()[:100]]
        return Response(dados)

    def put(self, request, pk):
        cliente = obter_cliente(pk)
        entrada = ClienteEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        _celular_existente(dados["celular"], ignorar_id=cliente.pk)
        for campo, valor in dados.items():
            setattr(cliente, campo, valor)
        cliente.save()
        return Response(cliente_para_dict(cliente))


class NovoLinkView(APIView):
    """Gera o link da Minha área e devolve o texto pronto para mandar no WhatsApp da cliente (D-02)."""

    def post(self, request, pk):
        cliente = obter_cliente(pk)
        token = servicos.novo_token_area(cliente)
        link = request.build_absolute_uri(f"/area/{token}/")
        primeiro = cliente.nome.split()[0] if cliente.nome.split() else ""
        mensagem = f"Olá, {primeiro}! Este é o link da sua área na Renove, para acompanhar seus horários e combos: {link}"
        return Response({"link": link, "avisar_cliente": link_whatsapp(cliente.celular, mensagem)})


class CombosDaClienteView(APIView):
    def get(self, request, pk):
        cliente = obter_cliente(pk)
        if request.query_params.get("servico"):
            servico = _parse_servico(request.query_params.get("servico"))
            data = _parse_data(request.query_params.get("data"), "data")
            combos = combos_aplicaveis(cliente, servico, data)
        else:
            combos = ComboCliente.objects.filter(cliente=cliente)
        return Response([saldo_para_dict(c) for c in combos])

