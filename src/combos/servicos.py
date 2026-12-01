"""Regras de combos e vendas (Frente 5). Funções para as outras frentes:

    comprometidas(combo) / disponivel(combo)      RN-16: disponível = total − usadas − comprometidas
    combos_aplicaveis(cliente, servico, data)     o que a Ana pode vincular (vence primeiro, aparece primeiro)
    exigir_vinculo_valido(combo_id, agendamento)  RN-16, chamado pelo gancho da agenda (CT-23, CT-24, CT-25)
    debitar(...) / estornar_debito(...)           RN-17, sempre com o combo TRAVADO e gerando movimento
    registrar_venda(...) / estornar_venda(...)    RF-24, RN-19, RN-20, CT-28 a CT-30
    vencer_combos()                               RN-18, rotina diária (CT-27)

Todas as escritas travam o combo (`select_for_update`) antes de ler o saldo: duas telas ao mesmo tempo nunca
gastam a mesma sessão (R-02).
"""

from datetime import date, timedelta

from django.db import IntegrityError, transaction

from agenda.models import Agendamento, StatusAgendamento
from core import relogio
from core.erros import ErroDominio

from .models import (
    ComboCliente,
    MotivoMovimento,
    MovimentoCombo,
    StatusCombo,
    TipoMovimento,
    TipoVenda,
    Venda,
)

S = StatusAgendamento


def _erro_validacao(campo: str, mensagem: str) -> ErroDominio:
    return ErroDominio("VALIDACAO", "Confira os campos informados.", {"campos": {campo: [mensagem]}}, status=422)


# ---- Saldo (RN-16, D-06) ----------------------------------------------------------------------------------


def comprometidas(combo, ignorar_agendamento_id=None) -> int:
    """Sessões reservadas: agendamentos CONFIRMADO ligados ao combo e ainda não concluídos (D-06)."""
    consulta = Agendamento.objects.filter(combo_id=combo.id, status=S.CONFIRMADO)
    if ignorar_agendamento_id:
        consulta = consulta.exclude(pk=ignorar_agendamento_id)
    return consulta.count()


def disponivel(combo, ignorar_agendamento_id=None) -> int:
    return combo.total_sessoes - combo.sessoes_usadas - comprometidas(combo, ignorar_agendamento_id)


def saldo_para_dict(combo) -> dict:
    """Resumo do combo para a Ana e para a Minha área (RF-07): só números e datas, nada interno."""
    reservadas = comprometidas(combo)
    return {
        "id": str(combo.id),
        "nome": combo.nome,
        "status": combo.status,
        "total": combo.total_sessoes,
        "usadas": combo.sessoes_usadas,
        "agendadas": reservadas,
        "disponiveis": max(0, combo.total_sessoes - combo.sessoes_usadas - reservadas),
        "comprado_em": combo.comprado_em.isoformat(),
        "valido_ate": combo.valido_ate.isoformat(),
    }


def combos_aplicaveis(cliente, servico, data: date) -> list[ComboCliente]:
    """Combos que podem ser vinculados a um atendimento de `servico` em `data` (RN-16), o que vence primeiro antes."""
    if not servico.aceita_combo:
        return []
    candidatos = ComboCliente.objects.filter(cliente=cliente, status=StatusCombo.ATIVO, valido_ate__gte=data)
    return [c for c in candidatos.order_by("valido_ate", "criado_em") if disponivel(c) >= 1]


def _travar(combo_id) -> ComboCliente:
    try:
        return ComboCliente.objects.select_for_update().get(pk=combo_id)
    except ComboCliente.DoesNotExist as erro:
        raise ErroDominio("COMBO_INDISPONIVEL", "Combo não encontrado.", status=404) from erro


def exigir_vinculo_valido(combo_id, agendamento) -> ComboCliente:
    """RN-16. Chamar DENTRO da transação: trava o combo e confere tudo. O próprio agendamento não conta como
    "comprometido" (ele pode já estar CONFIRMADO quando o gancho roda)."""
    combo = _travar(combo_id)
    local = agendamento.inicio.astimezone(relogio.fuso()).date()
    if combo.cliente_id != agendamento.cliente_id:
        raise ErroDominio("COMBO_INDISPONIVEL", "Este combo é de outra cliente (combo é intransferível).")
    if not agendamento.servico.aceita_combo:
        raise ErroDominio("COMBO_NAO_ACEITO", "Este serviço não pode ser feito com combo.")
    if combo.status != StatusCombo.ATIVO:
        raise ErroDominio("COMBO_INDISPONIVEL", "Este combo não está ativo.", {"status": combo.status})
    if local > combo.valido_ate:
        raise ErroDominio(
            "COMBO_NAO_COBRE_A_DATA",
            f"O combo vale até {combo.valido_ate:%d/%m}. Escolha uma data até lá ou agende como sessão avulsa.",
        )
    if disponivel(combo, ignorar_agendamento_id=agendamento.pk) < 1:
        raise ErroDominio("COMBO_SEM_SALDO", "Este combo não tem sessões disponíveis (todas usadas ou já agendadas).")
    return combo


# ---- Movimentos (RN-17) ---------------------------------------------------------------------------------


def _status_apos_movimento(combo, hoje: date) -> str:
    if combo.status == StatusCombo.ESTORNADO:
        return combo.status
    if combo.sessoes_usadas >= combo.total_sessoes:
        return StatusCombo.ESGOTADO
    return StatusCombo.VENCIDO if hoje > combo.valido_ate else StatusCombo.ATIVO


def _movimentar(combo, tipo, motivo, agendamento=None, observacao="") -> MovimentoCombo:
    """Grava o movimento e ajusta o contador NA MESMA TRANSAÇÃO. `combo` precisa estar travado."""
    combo.sessoes_usadas += 1 if tipo == TipoMovimento.DEBITO else -1
    combo.status = _status_apos_movimento(combo, relogio.hoje())
    combo.save(update_fields=["sessoes_usadas", "status"])
    return MovimentoCombo.objects.create(
        combo=combo, numero=combo.movimentos.count() + 1, tipo=tipo, motivo=motivo, agendamento=agendamento, observacao=observacao[:200],
        ocorrido_em=relogio.agora(),
    )


def debitar(combo_id, agendamento, motivo: str, observacao: str = "") -> MovimentoCombo:
    """Débito de uma sessão (CT-19, CT-21, CT-22). Último débito ⇒ ESGOTADO.

    Um combo VENCIDO ainda aceita o débito de um atendimento feito dentro da validade (marcado depois).
    """
    combo = _travar(combo_id)
    if combo.status == StatusCombo.ESTORNADO:
        raise ErroDominio("COMBO_INDISPONIVEL", "A venda deste combo foi estornada.")
    if combo.sessoes_usadas >= combo.total_sessoes:
        raise ErroDominio("COMBO_SEM_SALDO", "Este combo não tem sessões disponíveis (todas usadas ou já agendadas).")
    return _movimentar(combo, TipoMovimento.DEBITO, motivo, agendamento, observacao)


@transaction.atomic
def estornar_debito(combo_id, motivo: str, agendamento_id=None) -> MovimentoCombo:
    """Devolve uma sessão ao combo (RF-27, correção). Motivo obrigatório. ESGOTADO volta a ATIVO."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise _erro_validacao("motivo", "Informe o motivo do estorno.")
    combo = _travar(combo_id)
    if combo.sessoes_usadas < 1:
        raise ErroDominio("SEM_DEBITO", "Este combo não tem sessão debitada para estornar.")
    agendamento = None
    if agendamento_id:
        agendamento = Agendamento.objects.filter(pk=agendamento_id, combo_id=combo.id).first()
    return _movimentar(combo, TipoMovimento.ESTORNO, MotivoMovimento.CORRECAO, agendamento, motivo)


# ---- Vendas (RF-24, RN-19, RN-20) ------------------------------------------------------------------------


def _conferir_valor(tabela: int, cobrado: int | None, motivo: str) -> int:
    if cobrado is None:
        return tabela
    if cobrado > tabela:
        raise _erro_validacao("valor_cobrado_centavos", "O valor cobrado não pode ser maior que o de tabela.")
    if cobrado < tabela and not motivo:
        raise _erro_validacao("motivo_desconto", "Informe o motivo do desconto.")  # CT-29
    return cobrado


@transaction.atomic
def registrar_venda(
    *,
    cliente,
    tipo: str,
    forma_pagamento: str,
    plano=None,
    agendamento=None,
    servico=None,
    valor_cobrado_centavos: int | None = None,
    motivo_desconto: str = "",
    vendida_em: date | None = None,
    sessoes_ja_usadas: int = 0,
) -> Venda:
    """UC14. Venda de combo cria o combo NA MESMA TRANSAÇÃO (RN-19).

    `vendida_em` no passado + `sessoes_ja_usadas` servem para a implantação (seção 16): a Ana lança os combos em
    andamento com a data original, e as sessões já feitas viram débitos com motivo MIGRACAO (rastreáveis).
    """
    motivo_desconto = (motivo_desconto or "").strip()
    hoje = relogio.hoje()
    vendida_em = vendida_em or hoje
    if vendida_em > hoje:
        raise _erro_validacao("vendida_em", "A data da venda não pode ser futura.")
    agora = relogio.agora()

    if tipo == TipoVenda.COMBO:
        if plano is None:
            raise _erro_validacao("plano", "Escolha o plano do combo.")
        if not plano.ativo and vendida_em == hoje:
            raise ErroDominio("PLANO_INDISPONIVEL", "Este plano não está mais à venda.", status=422)
        if not 0 <= sessoes_ja_usadas <= plano.quantidade_sessoes:
            raise _erro_validacao("sessoes_ja_usadas", "Informe entre 0 e o total de sessões do plano.")
        cobrado = _conferir_valor(plano.preco_centavos, valor_cobrado_centavos, motivo_desconto)
        combo = ComboCliente.objects.create(
            cliente=cliente,
            plano=plano,
            nome=plano.nome,
            total_sessoes=plano.quantidade_sessoes,
            comprado_em=vendida_em,
            valido_ate=vendida_em + timedelta(days=plano.validade_dias),  # CT-28: 16/10 + 60 d = 15/12
        )
        for _ in range(sessoes_ja_usadas):
            _movimentar(combo, TipoMovimento.DEBITO, MotivoMovimento.MIGRACAO, observacao="Sessão anterior ao sistema")
        if combo.status == StatusCombo.ATIVO and hoje > combo.valido_ate:
            combo.status = StatusCombo.VENCIDO
            combo.save(update_fields=["status"])
        return Venda.objects.create(
            cliente=cliente, tipo=tipo, descricao=plano.nome, plano=plano, combo=combo,
            valor_tabela_centavos=plano.preco_centavos, valor_cobrado_centavos=cobrado,
            motivo_desconto=motivo_desconto if cobrado < plano.preco_centavos else "",
            forma_pagamento=forma_pagamento, vendida_em=vendida_em, registrada_em=agora,
        )

    if tipo != TipoVenda.SESSAO_AVULSA:
        raise _erro_validacao("tipo", "Tipo de venda inválido.")
    if agendamento is not None:
        if agendamento.cliente_id != cliente.pk:
            raise _erro_validacao("agendamento", "O atendimento é de outra cliente.")
        if agendamento.combo_id:
            raise ErroDominio("ATENDIMENTO_COM_COMBO", "Este atendimento usa combo: não há sessão avulsa a vender.")
        tabela, descricao = agendamento.preco_centavos, f"{agendamento.servico_nome} (avulsa)"
    elif servico is not None:
        tabela, descricao = servico.preco_avulso_centavos, f"{servico.nome} (avulsa)"
    else:
        raise _erro_validacao("servico", "Informe o serviço ou o atendimento.")
    cobrado = _conferir_valor(tabela, valor_cobrado_centavos, motivo_desconto)
    try:
        with transaction.atomic():
            return Venda.objects.create(
                cliente=cliente, tipo=tipo, descricao=descricao, agendamento=agendamento,
                valor_tabela_centavos=tabela, valor_cobrado_centavos=cobrado,
                motivo_desconto=motivo_desconto if cobrado < tabela else "",
                forma_pagamento=forma_pagamento, vendida_em=vendida_em, registrada_em=agora,
            )
    except IntegrityError as erro:
        raise ErroDominio("VENDA_JA_REGISTRADA", "A venda deste atendimento já foi registrada.") from erro


@transaction.atomic
def estornar_venda(venda_id, motivo: str) -> Venda:
    """RN-20: combo só é estornável sem nenhuma sessão usada ou agendada (CT-30) ⇒ combo ESTORNADO."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise _erro_validacao("motivo", "Informe o motivo do estorno.")
    try:
        venda = Venda.objects.select_for_update().get(pk=venda_id)
    except Venda.DoesNotExist as erro:
        raise ErroDominio("NAO_ENCONTRADO", "Venda não encontrada.", status=404) from erro
    if venda.estornada_em:
        raise ErroDominio("VENDA_JA_ESTORNADA", "Esta venda já foi estornada.")
    if venda.combo_id:
        combo = _travar(venda.combo_id)
        if combo.sessoes_usadas or comprometidas(combo):
            raise ErroDominio("COMBO_COM_USO", "Este combo já tem sessão usada ou agendada: a venda não pode ser estornada.")
        combo.status = StatusCombo.ESTORNADO
        combo.save(update_fields=["status"])
    venda.estornada_em = relogio.agora()
    venda.motivo_estorno = motivo[:200]
    venda.save(update_fields=["estornada_em", "motivo_estorno"])
    return venda


# ---- Vencimento (RN-18) ---------------------------------------------------------------------------------


@transaction.atomic
def vencer_combos(hoje: date | None = None) -> int:
    """ATIVO com hoje > validoAte ⇒ VENCIDO. Idempotente (CT-27)."""
    hoje = hoje or relogio.hoje()
    return ComboCliente.objects.filter(status=StatusCombo.ATIVO, valido_ate__lt=hoje).update(status=StatusCombo.VENCIDO)
