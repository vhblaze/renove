"""API dos pedidos pendentes do painel da Ana (Frente 4: RF-10, US-04, UC07).

Camada fina sobre o motor da agenda (Frente 2, `docs/agenda_contrato.md`): valida a entrada, chama
`transicionar` e devolve `agendamento_para_dict`. Nenhuma regra de agenda é reimplementada aqui.

    GET  /api/solicitacoes?status=SOLICITADO     lista ordenada pelo prazo de expiração
    GET  /api/solicitacoes/contador               {"pendentes": n} para o menu de todas as telas
    POST /api/solicitacoes/{id}/aprovacao         {"versao"}            200 · 409 EXPIRADO ...
    POST /api/solicitacoes/{id}/recusa            {"versao","motivo"}   200 · 422 sem motivo

Cada pedido vem com `expira_em_minutos` (pelo relógio do SERVIDOR, RN-27: a tela não usa o relógio do
celular) e `whatsapp` (link para conversar com a cliente). Aprovar e recusar devolvem `avisar_cliente`:
o link `wa.me` com a mensagem pronta da seção 11.5 (RF-19).

    POST /api/agendamentos/{id}/cancelamento      {"versao","motivo","debitar_tardio"}  200 · 422 sem motivo
    GET  /api/painel/hoje                         {"hoje", "agora", "fuso_offset"} para a Agenda

Todas exigem a Ana autenticada (permissão padrão `EhAna`).
"""

from django.db import transaction
from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.models import Agendamento, Autor, StatusAgendamento
from agenda.serializers import agendamento_para_dict
from agenda.servicos import erro_validacao
from agenda.transicoes import transicionar
from clientes import servicos as clientes
from core import relogio

from . import whatsapp
from .serializers import AprovacaoSerializer, CancelamentoSerializer, RecusaSerializer


def pedidos_pendentes():
    """Pedidos SOLICITADO que ainda não venceram.

    A expiração é "preguiçosa" (contrato da agenda, item 4): um pedido com `expira_em <= agora` já liberou
    o horário mesmo antes de a rotina rodar. Então ele não pode aparecer nem contar como pendente.
    """
    return Agendamento.objects.filter(status=StatusAgendamento.SOLICITADO).exclude(
        expira_em__lte=relogio.agora()
    )


def pedido_para_dict(pedido, agora) -> dict:
    dados = agendamento_para_dict(pedido)
    dados["expira_em_minutos"] = max(0, int((pedido.expira_em - agora).total_seconds() // 60))
    dados["whatsapp"] = whatsapp.link_para_cliente(pedido)
    return dados


class SolicitacoesView(APIView):
    """GET /api/solicitacoes?status=SOLICITADO: o que vence primeiro aparece primeiro (RF-10)."""

    def get(self, request):
        status = request.query_params.get("status", StatusAgendamento.SOLICITADO)
        if status != StatusAgendamento.SOLICITADO:
            raise erro_validacao("status", "Só a lista de pedidos pendentes (SOLICITADO) está disponível.")
        agora = relogio.agora()
        pedidos = pedidos_pendentes().select_related("cliente").order_by("expira_em", "inicio")
        return Response([pedido_para_dict(p, agora) for p in pedidos])


class ContadorPendentesView(APIView):
    """GET /api/solicitacoes/contador: o número do menu, presente em todas as telas da Ana (R-01)."""

    def get(self, request):
        return Response({"pendentes": pedidos_pendentes().count()})


class AprovacaoView(APIView):
    """POST /api/solicitacoes/{id}/aprovacao: SOLICITADO → CONFIRMADO (UC07, RN-11).

    O motor revalida, sob trava, que o pedido segue SOLICITADO e não expirou (409 EXPIRADO, CT-14).

    Vínculo com combo (D-06, RN-16): `combo_id` opcional; a Frente 5 valida saldo, validade e serviço.
    """

    @transaction.atomic
    def post(self, request, pk):
        entrada = AprovacaoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        if dados.get("combo_id"):
            # Grava o vínculo na MESMA transação da aprovação; a Frente 5 (gancho APROVADO) trava o combo e
            # confere RN-16. Se algo falhar, nem o vínculo nem a aprovação ficam (CT-23 a CT-25).
            Agendamento.objects.filter(pk=pk, status=StatusAgendamento.SOLICITADO, versao=dados["versao"]).update(
                combo_id=dados["combo_id"]
            )
        agendamento = transicionar(pk, StatusAgendamento.CONFIRMADO, autor=Autor.ANA, versao=dados["versao"])
        resposta = agendamento_para_dict(agendamento)
        link_area = clientes.link_area_para_aviso(agendamento.cliente, request)
        resposta["avisar_cliente"] = whatsapp.link_para_cliente(
            agendamento, whatsapp.mensagem_aprovacao(agendamento, link_area)
        )
        return Response(resposta)


class RecusaView(APIView):
    """POST /api/solicitacoes/{id}/recusa: SOLICITADO → RECUSADO, motivo obrigatório (UC07 A1, CT-15)."""

    def post(self, request, pk):
        entrada = RecusaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        agendamento = transicionar(
            pk,
            StatusAgendamento.RECUSADO,
            autor=Autor.ANA,
            motivo=dados["motivo"],
            versao=dados["versao"],
        )
        resposta = agendamento_para_dict(agendamento)
        mensagem = whatsapp.mensagem_recusa(agendamento, request.build_absolute_uri("/"))
        resposta["avisar_cliente"] = whatsapp.link_para_cliente(agendamento, mensagem)
        return Response(resposta)


class HojeView(APIView):
    """GET /api/painel/hoje: a data oficial (RN-27). A Agenda abre no "hoje" do SERVIDOR, nunca do celular.

    `fuso_offset` (ex.: "-03:00") serve para a tela montar o início e o fim de um bloqueio em período livre,
    já que o motor recusa horário sem fuso.
    """

    def get(self, request):
        agora = relogio.agora()
        return Response(
            {
                "hoje": agora.date().isoformat(),
                "agora": agora.isoformat(),
                "fuso_offset": agora.isoformat()[-6:],
            }
        )


class CancelamentoView(APIView):
    """POST /api/agendamentos/{id}/cancelamento: CONFIRMADO → CANCELADO pela Ana (UC11, RN-13, CT-26).

    Pedido ainda SOLICITADO não se cancela por aqui: a Ana RECUSA (motivo vai para a cliente pelo WhatsApp).
    O motor responde 409 TRANSICAO_INVALIDA nesse caso. O horário volta para o site.
    """

    def post(self, request, pk):
        entrada = CancelamentoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        agendamento = transicionar(
            pk,
            StatusAgendamento.CANCELADO,
            autor=Autor.ANA,
            motivo=dados["motivo"],
            versao=dados["versao"],
            debitar_tardio=dados["debitar_tardio"],
        )
        return Response(agendamento_para_dict(agendamento))
