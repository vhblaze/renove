from rest_framework import serializers

from core import relogio

from .models import Agendamento, Bloqueio, EventoAgendamento


def _iso(momento) -> str | None:
    return momento.astimezone(relogio.fuso()).isoformat() if momento else None


def agendamento_para_dict(ag: Agendamento) -> dict:
    """Visão da ANA (tem nome e celular da cliente). Nunca use em respostas públicas (RN-25)."""
    return {
        "id": str(ag.id),
        "codigo": ag.codigo,
        "cliente": {"id": str(ag.cliente_id), "nome": ag.cliente.nome, "celular": ag.cliente.celular},
        "servico_id": str(ag.servico_id),
        "servico_nome": ag.servico_nome,
        "duracao_min": ag.duracao_min,
        "preco_centavos": ag.preco_centavos,
        "inicio": _iso(ag.inicio),
        "fim": _iso(ag.fim),
        "status": ag.status,
        "origem": ag.origem,
        "combo_id": str(ag.combo_id) if ag.combo_id else None,
        "preferencia": ag.preferencia,
        "observacao": ag.observacao,
        "motivo": ag.motivo,
        "expira_em": _iso(ag.expira_em),
        "versao": ag.versao,
        # Preenchidos só quando a consulta anota (GET /api/agenda): nome do combo e se a sessão avulsa já foi vendida.
        "combo_nome": getattr(ag, "combo_nome", None),
        "combo_usadas": getattr(ag, "combo_usadas", None),  # saldo junto do agendamento: "combo 2/5" (seção 11.3)
        "combo_total": getattr(ag, "combo_total", None),
        "venda_registrada": getattr(ag, "venda_registrada", None),
    }


def bloqueio_para_dict(b: Bloqueio) -> dict:
    return {"id": str(b.id), "inicio": _iso(b.inicio), "fim": _iso(b.fim), "motivo": b.motivo}


def evento_para_dict(e: EventoAgendamento) -> dict:
    return {
        "tipo": e.tipo,
        "status_anterior": e.status_anterior,
        "status_novo": e.status_novo,
        "autor": e.autor,
        "motivo": e.motivo,
        "ocorrido_em": _iso(e.ocorrido_em),
    }


class BloqueioEntradaSerializer(serializers.Serializer):
    """Ou (inicio, fim) livres, ou (data, atalho) com manha | tarde | dia_inteiro (UC09)."""

    inicio = serializers.DateTimeField(required=False)
    fim = serializers.DateTimeField(required=False)
    data = serializers.DateField(required=False)
    atalho = serializers.ChoiceField(choices=["manha", "tarde", "dia_inteiro"], required=False)
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=120)

    def validate(self, dados):
        livre = "inicio" in dados and "fim" in dados
        atalho = "data" in dados and "atalho" in dados
        if livre == atalho:
            raise serializers.ValidationError("Informe (inicio e fim) OU (data e atalho).")
        return dados
