"""Ciclo de vida do agendamento (seção 6.3, RN-23): SÓ as transições da tabela são aceitas.

`transicionar` é o único caminho para mudar a situação. Numa transação, com a linha travada, ele:
confere a `versao`, valida a transição e suas condições, grava a mudança e o evento (RN-26) e chama
os ganchos (D-08: a Frente 5 debita o combo na MESMA transação; um gancho pode vetar com ErroDominio).
"""

from datetime import timedelta

from django.db import transaction

from configuracao.models import Configuracao
from core import ganchos, relogio
from core.erros import ErroDominio

from .models import Agendamento, Autor, StatusAgendamento
from .servicos import erro_validacao, registrar_evento

S = StatusAgendamento
A = Autor

# (de, para) -> (tipo do evento, quem pode)
REGRAS: dict[tuple[str, str], tuple[str, frozenset]] = {
    (S.SOLICITADO, S.CONFIRMADO): ("APROVADO", frozenset({A.ANA})),
    (S.SOLICITADO, S.RECUSADO): ("RECUSADO", frozenset({A.ANA})),
    (S.SOLICITADO, S.EXPIRADO): ("EXPIRADO", frozenset({A.SISTEMA})),
    (S.SOLICITADO, S.CANCELADO): ("CANCELADO", frozenset({A.CLIENTE})),
    (S.CONFIRMADO, S.CANCELADO): ("CANCELADO", frozenset({A.CLIENTE, A.ANA})),
    (S.CONFIRMADO, S.REALIZADO): ("REALIZADO", frozenset({A.ANA})),
    (S.CONFIRMADO, S.NAO_COMPARECEU): ("FALTA", frozenset({A.ANA})),
    (S.NAO_COMPARECEU, S.REALIZADO): ("CORRECAO", frozenset({A.ANA})),  # marcada por engano
}
# A remarcação (CONFIRMADO → CONFIRMADO) é `agenda.servicos.remarcar`: muda a data, não a situação.


def _exigir_motivo(motivo: str):
    if not motivo:
        raise erro_validacao("motivo", "Informe o motivo.")


@transaction.atomic
def transicionar(
    agendamento_id,
    novo_status: str,
    *,
    autor: str,
    motivo: str = "",
    versao: int | None = None,
    debitar_tardio: bool = True,
) -> Agendamento:
    """Aplica uma transição. Erros (`ErroDominio`, sempre 409 salvo indicação):

    NAO_ENCONTRADO (404) · VERSAO_DESATUALIZADA · EXPIRADO (pedido vencido, CT-14) ·
    TRANSICAO_INVALIDA · FORA_DO_PRAZO (cliente cancelando com menos de 24 h, RN-12) ·
    AINDA_NAO_COMECOU (realizado/falta antes do início, RN-14/15) · VALIDACAO 422 (motivo obrigatório).

    `debitar_tardio` só vale para cancelamento pela Ana com menos de 24 h (RN-13): a Ana pode
    desmarcar o débito. A decisão de debitar é da Frente 5, que lê `opcoes` no gancho.
    """
    agora = relogio.agora()
    cfg = Configuracao.obter()
    motivo = (motivo or "").strip()

    try:
        ag = Agendamento.objects.select_for_update().get(pk=agendamento_id)
    except Agendamento.DoesNotExist as erro:
        raise ErroDominio("NAO_ENCONTRADO", "Agendamento não encontrado.", status=404) from erro

    if versao is not None and versao != ag.versao:  # CT-20: a 2ª aba recebe isto, nunca um 2º débito
        raise ErroDominio("VERSAO_DESATUALIZADA", "O agendamento foi alterado; confira a situação atual.")

    de = ag.status
    vencido = de == S.SOLICITADO and ag.expira_em is not None and ag.expira_em <= agora
    if novo_status != S.EXPIRADO and (de == S.EXPIRADO or vencido):
        raise ErroDominio("EXPIRADO", "Este pedido expirou e o horário foi liberado.")

    regra = REGRAS.get((de, novo_status))
    if regra is None or autor not in regra[1]:
        raise ErroDominio(
            "TRANSICAO_INVALIDA",
            "Essa mudança de situação não é permitida.",
            {"de": de, "para": novo_status, "autor": autor},
        )
    tipo = regra[0]
    opcoes: dict = {}

    if (de, novo_status) == (S.SOLICITADO, S.EXPIRADO) and not vencido:
        raise ErroDominio("TRANSICAO_INVALIDA", "O pedido ainda não venceu.", {"de": de, "para": novo_status})

    if novo_status == S.RECUSADO or (de, novo_status) == (S.NAO_COMPARECEU, S.REALIZADO):
        _exigir_motivo(motivo)

    if novo_status == S.CANCELADO and autor == A.CLIENTE:
        limite = ag.inicio if de == S.SOLICITADO else ag.inicio - timedelta(hours=cfg.cancelamento_sem_prejuizo_horas)
        # RN-12: pedido SOLICITADO, a qualquer momento antes do início; CONFIRMADO, até 24 h antes (24 h exatas vale)
        if (agora >= limite) if de == S.SOLICITADO else (agora > limite):
            raise ErroDominio(
                "FORA_DO_PRAZO", "Cancelamentos com menos de 24 h precisam ser combinados com a Ana."
            )

    if novo_status == S.CANCELADO and autor == A.ANA:
        _exigir_motivo(motivo)
        tardio = (ag.inicio - agora) < timedelta(hours=cfg.cancelamento_sem_prejuizo_horas)
        opcoes = {"tardio": tardio, "debitar_tardio": bool(debitar_tardio)}

    if novo_status in (S.REALIZADO, S.NAO_COMPARECEU) and de == S.CONFIRMADO and agora < ag.inicio:
        raise ErroDominio("AINDA_NAO_COMECOU", "O atendimento ainda não começou.")

    ag.status = novo_status
    if motivo:
        ag.motivo = motivo[:200]
    ag.versao += 1
    ag.save(update_fields=["status", "motivo", "versao", "atualizado_em"])
    evento = registrar_evento(ag, tipo, de, novo_status, autor, motivo, agora=agora)
    ganchos.executar_apos_transicao_agendamento(ag, evento, opcoes)
    return ag
