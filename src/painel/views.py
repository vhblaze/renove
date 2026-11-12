"""API dos pedidos pendentes do painel da Ana (Frente 4: RF-10, US-04, UC07).

Camada fina sobre o motor da agenda (Frente 2, `docs/agenda_contrato.md`): valida a entrada, chama
`transicionar` e devolve `agendamento_para_dict`. Nenhuma regra de agenda é reimplementada aqui.

    GET  /api/solicitacoes?status=SOLICITADO     lista ordenada pelo prazo de expiração
    GET  /api/solicitacoes/contador               {"pendentes": n} para o menu de todas as telas
    POST /api/solicitacoes/{id}/aprovacao         {"versao"}            200 · 409 EXPIRADO ...
    POST /api/solicitacoes/{id}/recusa            {"versao","motivo"}   200 · 422 sem motivo

Todas exigem a Ana autenticada (permissão padrão `EhAna`).
"""

from rest_framework.response import Response
from rest_framework.views import APIView

from agenda.models import Agendamento, Autor, StatusAgendamento
from agenda.serializers import agendamento_para_dict
from agenda.servicos import erro_validacao
from agenda.transicoes import transicionar
from core import relogio
from core.erros import ErroDominio

from .serializers import AcaoComVersaoSerializer, RecusaSerializer


def pedidos_pendentes():
    """Pedidos SOLICITADO que ainda não venceram.

    A expiração é "preguiçosa" (contrato da agenda, item 4): um pedido com `expira_em <= agora` já liberou
    o horário mesmo antes de a rotina rodar. Então ele não pode aparecer nem contar como pendente.
    """
    return Agendamento.objects.filter(status=StatusAgendamento.SOLICITADO).exclude(
        expira_em__lte=relogio.agora()
    )


class SolicitacoesView(APIView):
    """GET /api/solicitacoes?status=SOLICITADO: o que vence primeiro aparece primeiro (RF-10)."""

    def get(self, request):
        status = request.query_params.get("status", StatusAgendamento.SOLICITADO)
        if status != StatusAgendamento.SOLICITADO:
            raise erro_validacao("status", "Só a lista de pedidos pendentes (SOLICITADO) está disponível.")
        pedidos = pedidos_pendentes().select_related("cliente").order_by("expira_em", "inicio")
        return Response([agendamento_para_dict(p) for p in pedidos])


class ContadorPendentesView(APIView):
    """GET /api/solicitacoes/contador: o número do menu, presente em todas as telas da Ana (R-01)."""

    def get(self, request):
        return Response({"pendentes": pedidos_pendentes().count()})


class AprovacaoView(APIView):
    """POST /api/solicitacoes/{id}/aprovacao: SOLICITADO → CONFIRMADO (UC07, RN-11).

    O motor revalida, sob trava, que o pedido segue SOLICITADO e não expirou (409 EXPIRADO, CT-14).

    Vínculo com combo (D-06, RN-16): depende da Frente 5, que ainda não existe. Até lá, um `combo_id`
    enviado é RECUSADO com 409 COMBO_INDISPONIVEL, em vez de ignorado: a Ana nunca pode achar que
    vinculou um combo que não foi vinculado.
    """

    def post(self, request, pk):
        if request.data.get("combo_id"):
            raise ErroDominio(
                "COMBO_INDISPONIVEL", "O vínculo com combo ainda não está disponível. Aprove sem combo."
            )
        entrada = AcaoComVersaoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        agendamento = transicionar(
            pk, StatusAgendamento.CONFIRMADO, autor=Autor.ANA, versao=entrada.validated_data["versao"]
        )
        return Response(agendamento_para_dict(agendamento))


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
        return Response(agendamento_para_dict(agendamento))
