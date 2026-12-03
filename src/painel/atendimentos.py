"""Ações da Ana sobre o atendimento (Frentes 4 e 5): camada fina sobre o motor da agenda.

    POST /api/agendamentos                     agendar direto (UC08, US-06) · 201 · 409 HORARIO_OCUPADO · 409 COMBO_*
    POST /api/agendamentos/{id}/realizado      {versao}           RN-15 · débito do combo na mesma transação (CT-19)
    POST /api/agendamentos/{id}/falta          {versao}           RN-14 · débito "falta" se usa combo (CT-21)
    POST /api/agendamentos/{id}/correcao       {versao, motivo}   falta marcada por engano ⇒ realizado (mantém débito)
    POST /api/agendamentos/{id}/remarcacao     {versao, inicio, motivo}   US-08 · combo precisa cobrir a nova data

Realizado/correção de sessão AVULSA devolvem `sugerir_venda` com o valor copiado do atendimento (RN-15, UC14).
O débito em si é da Frente 5 (`combos.ganchos`), disparado pelo motor dentro da mesma transação (D-08, CT-20).
"""

from django.db import transaction
from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.models import Autor, Origem, StatusAgendamento
from agenda.serializers import agendamento_para_dict
from agenda.servicos import remarcar, reservar
from agenda.transicoes import transicionar
from catalogo.models import Servico
from clientes import servicos as clientes
from clientes.views import obter_cliente
from combos.models import Venda
from core.erros import ErroDominio

from . import whatsapp
from .serializers import AcaoComVersaoSerializer, AgendarSerializer, CorrecaoSerializer, RemarcacaoSerializer

S = StatusAgendamento


def _sugestao_de_venda(ag) -> dict | None:
    """Sessão avulsa concluída e ainda sem venda ⇒ a tela oferece registrar (preço COPIADO no agendamento, RN-03)."""
    if ag.combo_id or ag.status != S.REALIZADO:
        return None
    if Venda.objects.filter(agendamento=ag, estornada_em__isnull=True).exists():
        return None
    return {
        "agendamento_id": str(ag.id),
        "cliente_id": str(ag.cliente_id),
        "descricao": f"{ag.servico_nome} (avulsa)",
        "valor_centavos": ag.preco_centavos,
    }


def _resposta_conclusao(ag) -> Response:
    dados = agendamento_para_dict(ag)
    dados["sugerir_venda"] = _sugestao_de_venda(ag)
    return Response(dados)


class RealizadoView(APIView):
    def post(self, request, pk):
        entrada = AcaoComVersaoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return _resposta_conclusao(transicionar(pk, S.REALIZADO, autor=Autor.ANA, versao=entrada.validated_data["versao"]))


class FaltaView(APIView):
    def post(self, request, pk):
        entrada = AcaoComVersaoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        ag = transicionar(pk, S.NAO_COMPARECEU, autor=Autor.ANA, versao=entrada.validated_data["versao"])
        return Response(agendamento_para_dict(ag))


class CorrecaoView(APIView):
    def post(self, request, pk):
        entrada = CorrecaoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        return _resposta_conclusao(transicionar(pk, S.REALIZADO, autor=Autor.ANA, motivo=d["motivo"], versao=d["versao"]))


class RemarcacaoView(APIView):
    def post(self, request, pk):
        entrada = RemarcacaoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        ag = remarcar(pk, d["inicio"], motivo=d["motivo"], versao=d["versao"])
        dados = agendamento_para_dict(ag)
        primeiro = whatsapp.primeiro_nome(ag.cliente.nome)
        texto = f"Olá{', ' + primeiro if primeiro else ''}! Seu horário foi remarcado: {ag.servico_nome}, {whatsapp.quando(ag)}."
        dados["avisar_cliente"] = whatsapp.link_para_cliente(ag, texto)
        return Response(dados)


class AgendarView(APIView):
    @transaction.atomic
    def post(self, request):
        entrada = AgendarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        if d.get("cliente_id"):
            cliente = obter_cliente(d["cliente_id"])
        else:
            cliente = clientes.localizar_ou_criar_por_celular(
                nome=d["nome"], celular=d["celular"], email=d.get("email", "")
            ).cliente
        if not cliente.ativo:
            raise ErroDominio("CLIENTE_INATIVA", "Esta cliente está inativa. Reative a ficha para agendar.", status=422)
        servico = Servico.objects.filter(pk=d["servico_id"]).first()
        if servico is None:
            raise ErroDominio("SERVICO_INDISPONIVEL", "Este serviço não está disponível.", status=422)
        ag = reservar(
            cliente=cliente,
            servico=servico,
            inicio=d["inicio"],
            origem=Origem.PAINEL,
            preferencia=d.get("preferencia", ""),
            observacao=d.get("observacao", ""),
            combo_id=d.get("combo_id"),
        )
        dados = agendamento_para_dict(ag)
        link_area = clientes.link_area_para_aviso(cliente, request)  # US-06: confirmação + link da Minha área
        dados["avisar_cliente"] = whatsapp.link_para_cliente(ag, whatsapp.mensagem_aprovacao(ag, link_area))
        return Response(dados, status=201)
