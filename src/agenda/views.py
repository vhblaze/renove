from datetime import date, datetime, time, timedelta
from uuid import UUID

from django.db.models import Exists, OuterRef, Q, Subquery
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from catalogo.models import Servico
from core import relogio
from core.erros import ErroDominio

from . import bloqueios as servico_bloqueios
from .disponibilidade import combinar, horarios_livres
from .models import STATUS_QUE_OCUPAM, Agendamento, Bloqueio, StatusAgendamento
from .serializers import (
    BloqueioEntradaSerializer,
    agendamento_para_dict,
    bloqueio_para_dict,
    evento_para_dict,
)
from .servicos import erro_validacao

MAXIMO_DIAS_NA_AGENDA = 62


def _parse_data(texto: str | None, campo: str) -> date:
    try:
        return datetime.strptime(texto or "", "%Y-%m-%d").date()
    except ValueError as erro:
        raise erro_validacao(campo, "Use o formato AAAA-MM-DD.") from erro


def _parse_servico(texto: str | None) -> Servico:
    try:
        return Servico.objects.get(pk=UUID(texto or ""), ativo=True)
    except (ValueError, Servico.DoesNotExist) as erro:
        raise ErroDominio("NAO_ENCONTRADO", "Serviço não encontrado.", status=404) from erro


def _janelas(opcoes) -> list[dict]:
    fuso = relogio.fuso()
    return [
        {"inicio": j.inicio.astimezone(fuso).isoformat(), "fim": j.fim.astimezone(fuso).isoformat()}
        for j in opcoes
    ]


class DisponibilidadePublicaView(APIView):
    """GET /api/publico/disponibilidade?servico=<uuid>&data=AAAA-MM-DD (RF-02, UC01).

    Pública: devolve SÓ janelas {inicio, fim}, sem nomes, celulares nem motivos de bloqueio (RN-25, CT-33).
    Dia fechado, data passada ou além do horizonte ⇒ lista vazia.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        servico = _parse_servico(request.query_params.get("servico"))
        data = _parse_data(request.query_params.get("data"), "data")
        return Response(_janelas(horarios_livres(servico, data, para_site=True)))


class DiasComVagaPublicaView(APIView):
    """GET /api/publico/disponibilidade/dias?servico=<uuid>&de=AAAA-MM-DD: quantos horários livres há em cada um
    dos 14 dias a partir de `de`. Serve para a faixa de dias do site mostrar onde há vaga antes do toque.

    Pública como a de cima: devolve só {data, livres}, pelas mesmas regras do site (RN-05, RN-25).
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []
    DIAS = 14

    def get(self, request):
        servico = _parse_servico(request.query_params.get("servico"))
        de = _parse_data(request.query_params.get("de"), "de")
        dias = [de + timedelta(days=i) for i in range(self.DIAS)]
        return Response([{"data": d.isoformat(), "livres": len(horarios_livres(servico, d, para_site=True))} for d in dias])


class HorariosLivresPainelView(APIView):
    """GET /api/agenda/horarios-livres: para a Ana agendar direto (UC08), sem antecedência nem horizonte (RN-10)."""

    def get(self, request):
        servico = _parse_servico(request.query_params.get("servico"))
        data = _parse_data(request.query_params.get("data"), "data")
        return Response(_janelas(horarios_livres(servico, data, para_site=False)))


def _anotar_combo_e_venda(consulta):
    """Para a tela da agenda: nome do combo vinculado e se a sessão avulsa já tem venda (Frente 5).
    Import tardio: a agenda não depende dos combos para funcionar; só a TELA mostra esses dados."""
    from combos.models import ComboCliente, Venda

    return consulta.annotate(
        combo_nome=Subquery(ComboCliente.objects.filter(pk=OuterRef("combo_id")).values("nome")[:1]),
        combo_usadas=Subquery(ComboCliente.objects.filter(pk=OuterRef("combo_id")).values("sessoes_usadas")[:1]),
        combo_total=Subquery(ComboCliente.objects.filter(pk=OuterRef("combo_id")).values("total_sessoes")[:1]),
        venda_registrada=Exists(Venda.objects.filter(agendamento=OuterRef("pk"), estornada_em__isnull=True)),
    )


class AgendaView(APIView):
    """GET /api/agenda?de=AAAA-MM-DD&ate=AAAA-MM-DD (RF-09).

    `incluir_liberados=1` traz também recusados, expirados e cancelados.
    """

    def get(self, request):
        de = _parse_data(request.query_params.get("de"), "de")
        ate = _parse_data(request.query_params.get("ate"), "ate")
        if ate < de or (ate - de).days >= MAXIMO_DIAS_NA_AGENDA:
            raise erro_validacao("ate", f"O período deve ter de 1 a {MAXIMO_DIAS_NA_AGENDA} dias.")

        fuso, agora = relogio.fuso(), relogio.agora()
        inicio = combinar(de, time.min, fuso)
        fim = combinar(ate, time.min, fuso) + timedelta(days=1)
        agendamentos = _anotar_combo_e_venda(
            Agendamento.objects.select_related("cliente").filter(inicio__lt=fim, fim__gt=inicio)
        )
        if request.query_params.get("incluir_liberados") != "1":
            agendamentos = agendamentos.filter(status__in=STATUS_QUE_OCUPAM).exclude(
                Q(status=StatusAgendamento.SOLICITADO, expira_em__lte=agora)
            )
        bloqueios = Bloqueio.objects.filter(inicio__lt=fim, fim__gt=inicio)
        return Response(
            {
                "agendamentos": [agendamento_para_dict(a) for a in agendamentos],
                "bloqueios": [bloqueio_para_dict(b) for b in bloqueios],
            }
        )


class BloqueiosView(APIView):
    """POST /api/bloqueios: 201, 409 BLOQUEIO_CONFLITA (com a lista de conflitos), 422 (RN-24)."""

    def post(self, request):
        dados = BloqueioEntradaSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        v = dados.validated_data
        if "atalho" in v:
            inicio, fim = servico_bloqueios.periodo_do_atalho(v["data"], v["atalho"])
        else:
            inicio, fim = v["inicio"], v["fim"]
        bloqueio = servico_bloqueios.criar_bloqueio(inicio, fim, v.get("motivo", ""))
        return Response(bloqueio_para_dict(bloqueio), status=201)


class BloqueioDetalheView(APIView):
    """DELETE /api/bloqueios/{id}: a tela pede confirmação antes (UC09)."""

    def delete(self, request, pk):
        servico_bloqueios.remover_bloqueio(pk)
        return Response(status=204)


class HistoricoView(APIView):
    """GET /api/agendamentos/{id}/historico: eventos imutáveis com autor e motivo (RF-17, RN-26)."""

    def get(self, request, pk):
        try:
            ag = Agendamento.objects.get(pk=pk)
        except Agendamento.DoesNotExist as erro:
            raise ErroDominio("NAO_ENCONTRADO", "Agendamento não encontrado.", status=404) from erro
        return Response([evento_para_dict(e) for e in ag.eventos.all()])
