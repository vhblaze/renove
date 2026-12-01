"""Escritas na agenda sob a TRAVA ÚNICA (seção 10.2): pedido, agendamento direto, remarcação e expiração.

Garantia contra horários duplicados em duas camadas:
1. `Configuracao.obter_travada()` (SELECT ... FOR UPDATE na linha única de configuração) serializa
   todas as escritas de agenda; dentro dela revalidamos o conflito e gravamos;
2. restrição de exclusão do PostgreSQL (migração 0002) como segunda linha de defesa.

Funções públicas para as outras frentes:
    reservar(...)            Frente 3 (pedido do site) e Frente 4 (agendar direto no painel)
    remarcar(...)            Frente 4
    expirar_vencidos()       rotina e chamadas internas
    localizar_conflitos(...) Frente 4 (mostrar o item em conflito, UC08 A1)
    registrar_evento(...)    uso interno e transicoes.py
"""

from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q

from configuracao.models import Configuracao, periodos_do_dia
from core import ganchos, relogio
from core.erros import ErroDominio

from .disponibilidade import cabe_no_funcionamento
from .models import (
    STATUS_QUE_OCUPAM,
    Agendamento,
    Autor,
    Bloqueio,
    EventoAgendamento,
    Origem,
    StatusAgendamento,
    gerar_codigo,
)


def erro_validacao(campo: str, mensagem: str) -> ErroDominio:
    return ErroDominio("VALIDACAO", "Confira os campos informados.", {"campos": {campo: [mensagem]}}, status=422)


def registrar_evento(agendamento, tipo, anterior, novo, autor, motivo="", agora=None) -> EventoAgendamento:
    """Grava o evento imutável (RN-26). Toda mudança de agendamento passa por aqui."""
    return EventoAgendamento.objects.create(
        agendamento=agendamento,
        tipo=tipo,
        status_anterior=anterior,
        status_novo=novo,
        autor=autor,
        motivo=motivo[:200],
        ocorrido_em=agora or relogio.agora(),
        versao=agendamento.versao,  # chamar DEPOIS de incrementar a versão do agendamento
    )


def _vencido(agora):
    return Q(status=StatusAgendamento.SOLICITADO, expira_em__lte=agora)


def expirar_vencidos(agora: datetime | None = None) -> int:
    """SOLICITADO com `agora >= expiraEm` vira EXPIRADO e libera o horário (RN-07, UC18). Idempotente.

    `skip_locked`: uma aprovação em andamento (linha travada) não é atropelada; ou vence a aprovação
    ou vence a expiração, nunca as duas (seção 10.2).
    """
    agora = agora or relogio.agora()
    with transaction.atomic():
        vencidos = list(
            Agendamento.objects.select_for_update(skip_locked=True).filter(_vencido(agora))
        )
        for ag in vencidos:
            ag.status = StatusAgendamento.EXPIRADO
            ag.versao += 1
            ag.save(update_fields=["status", "versao", "atualizado_em"])
            evento = registrar_evento(
                ag, "EXPIRADO", StatusAgendamento.SOLICITADO, StatusAgendamento.EXPIRADO, Autor.SISTEMA, agora=agora
            )
            ganchos.executar_apos_transicao_agendamento(ag, evento, {})
    return len(vencidos)


def localizar_conflitos(inicio: datetime, fim: datetime, ignorar_id=None) -> dict:
    """Itens que impedem [inicio, fim): para a Ana ver o que está em conflito (UC08 A1).

    Devolve dados completos: NUNCA repasse isto a respostas públicas (RN-25).
    """
    cfg = Configuracao.obter()
    ocupa_ate = fim + timedelta(minutes=cfg.intervalo_min)
    agendamentos = Agendamento.objects.filter(
        status__in=STATUS_QUE_OCUPAM, inicio__lt=ocupa_ate, ocupa_ate__gt=inicio
    ).exclude(_vencido(relogio.agora()))
    if ignorar_id:
        agendamentos = agendamentos.exclude(pk=ignorar_id)
    bloqueios = Bloqueio.objects.filter(inicio__lt=fim, fim__gt=inicio)  # com bloqueio não há intervalo (D-07)
    return {"agendamentos": list(agendamentos), "bloqueios": list(bloqueios)}


def _exigir_livre(inicio, fim, ocupa_ate, ignorar_id=None):
    """RN-01 (e RN-24 no sentido pedido × bloqueio). Chamar SOB A TRAVA."""
    agendamentos = Agendamento.objects.filter(status__in=STATUS_QUE_OCUPAM, inicio__lt=ocupa_ate, ocupa_ate__gt=inicio)
    if ignorar_id:
        agendamentos = agendamentos.exclude(pk=ignorar_id)
    # Sem detalhes de propósito: a resposta pode chegar à cliente (RN-25). Quem precisa dos detalhes
    # usa `localizar_conflitos`.
    if agendamentos.exists() or Bloqueio.objects.filter(inicio__lt=fim, fim__gt=inicio).exists():
        raise ErroDominio("HORARIO_OCUPADO", "Esse horário acabou de ser reservado.")


def _exigir_dentro_do_funcionamento(inicio, fim, fuso):
    periodos = periodos_do_dia(inicio.astimezone(fuso).weekday())
    if not cabe_no_funcionamento(inicio, fim, periodos, fuso):
        raise ErroDominio(
            "FORA_DO_FUNCIONAMENTO", "O atendimento precisa caber no horário de funcionamento.", status=422
        )


def _exigir_horario_valido(inicio: datetime):
    if inicio.tzinfo is None:
        raise erro_validacao("inicio", "Informe data e hora com fuso horário.")
    if inicio.second or inicio.microsecond:
        raise erro_validacao("inicio", "O horário deve estar em minutos cheios.")


@transaction.atomic
def reservar(
    *,
    cliente,
    servico,
    inicio: datetime,
    origem: str,
    preferencia: str = "",
    observacao: str = "",
    combo_id=None,
) -> Agendamento:
    """Cria o pedido (SITE ⇒ SOLICITADO, RN-04) ou o agendamento direto (PAINEL ⇒ CONFIRMADO, RN-10).

    Tudo sob a trava, na mesma transação: expira o que venceu, revalida RN-01, 02, 05 e 08, grava o
    agendamento e o evento. Erros (todos `ErroDominio`): FORA_DA_JANELA (RN-05) e FORA_DO_FUNCIONAMENTO
    (RN-02) ⇒ 422; HORARIO_OCUPADO (RN-01) ⇒ 409; LIMITE_CELULAR (RN-08) ⇒ 429.

    `combo_id` é só guardado: a validação do combo (RN-16) é da Frente 5, pelo gancho
    `core.ganchos.apos_transicao_agendamento` (evento CRIADO).
    """
    cfg = Configuracao.obter_travada()
    agora, fuso = relogio.agora(), relogio.fuso()
    _exigir_horario_valido(inicio)
    inicio = inicio.astimezone(fuso)
    expirar_vencidos(agora)

    if not servico.ativo:
        raise ErroDominio("SERVICO_INDISPONIVEL", "Este serviço não está disponível.", status=422)

    fim = inicio + timedelta(minutes=servico.duracao_min)
    ocupa_ate = fim + timedelta(minutes=cfg.intervalo_min)
    pelo_site = origem == Origem.SITE

    if pelo_site:
        hoje = agora.date()
        if inicio < agora + timedelta(hours=cfg.antecedencia_pedido_horas) or inicio.date() > hoje + timedelta(
            days=cfg.horizonte_dias
        ):
            raise ErroDominio(
                "FORA_DA_JANELA", "Escolha um horário com a antecedência mínima e dentro do prazo.", status=422
            )
        if (inicio.hour * 60 + inicio.minute) % cfg.grade_min:
            raise erro_validacao("inicio", f"O horário deve ser de {cfg.grade_min} em {cfg.grade_min} minutos.")

    _exigir_dentro_do_funcionamento(inicio, fim, fuso)
    _exigir_livre(inicio, fim, ocupa_ate)

    if pelo_site:  # RN-08: lançamentos da Ana não contam
        futuros = Agendamento.objects.filter(
            cliente=cliente,
            origem=Origem.SITE,
            status__in=(StatusAgendamento.SOLICITADO, StatusAgendamento.CONFIRMADO),
            inicio__gt=agora,
        ).count()
        if futuros >= cfg.limite_pedidos_celular:
            raise ErroDominio(
                "LIMITE_CELULAR", "Você já tem horários em aberto. Fale com a Ana pelo WhatsApp.", status=429
            )

    status = StatusAgendamento.SOLICITADO if pelo_site else StatusAgendamento.CONFIRMADO
    expira_em = None
    if pelo_site:  # RN-07: expiraEm = min(criadoEm + 24 h, início − 2 h)
        expira_em = min(
            agora + timedelta(hours=cfg.expiracao_pedido_horas),
            inicio - timedelta(hours=cfg.expiracao_antes_inicio_horas),
        )

    codigo = gerar_codigo()
    while Agendamento.objects.filter(codigo=codigo).exists():
        codigo = gerar_codigo()

    try:
        with transaction.atomic():  # savepoint: a restrição de exclusão não pode quebrar a transação externa
            agendamento = Agendamento.objects.create(
                codigo=codigo,
                cliente=cliente,
                servico=servico,
                servico_nome=servico.nome,
                duracao_min=servico.duracao_min,
                preco_centavos=servico.preco_avulso_centavos,
                inicio=inicio,
                fim=fim,
                ocupa_ate=ocupa_ate,
                status=status,
                origem=origem,
                preferencia=preferencia[:120],
                observacao=observacao[:200],
                expira_em=expira_em,
                combo_id=combo_id,
            )
    except IntegrityError as erro:  # segunda linha de defesa (migração 0002)
        raise ErroDominio("HORARIO_OCUPADO", "Esse horário acabou de ser reservado.") from erro

    autor = Autor.CLIENTE if pelo_site else Autor.ANA
    evento = registrar_evento(agendamento, "CRIADO", None, status, autor, agora=agora)
    ganchos.executar_apos_transicao_agendamento(agendamento, evento, {})
    return agendamento


@transaction.atomic
def remarcar(agendamento_id, novo_inicio: datetime, *, motivo: str = "", versao: int | None = None) -> Agendamento:
    """Remarca um CONFIRMADO (só a Ana, D-05). Revalida RN-01 e RN-02 na nova data.

    O gancho `apos_transicao_agendamento` recebe o evento REMARCADO e `{"inicio_anterior": ...}`: a
    Frente 5 veta (ErroDominio) se o combo não cobre a nova data (US-08).
    """
    cfg = Configuracao.obter_travada()
    agora, fuso = relogio.agora(), relogio.fuso()
    _exigir_horario_valido(novo_inicio)
    novo_inicio = novo_inicio.astimezone(fuso)
    expirar_vencidos(agora)

    try:
        ag = Agendamento.objects.select_for_update().get(pk=agendamento_id)
    except Agendamento.DoesNotExist as erro:
        raise ErroDominio("NAO_ENCONTRADO", "Agendamento não encontrado.", status=404) from erro
    if versao is not None and versao != ag.versao:
        raise ErroDominio("VERSAO_DESATUALIZADA", "O agendamento foi alterado; confira a situação atual.")
    if ag.status != StatusAgendamento.CONFIRMADO:
        raise ErroDominio(
            "TRANSICAO_INVALIDA", "Só é possível remarcar um agendamento confirmado.", {"de": ag.status}
        )

    novo_fim = novo_inicio + timedelta(minutes=ag.duracao_min)
    nova_ocupa_ate = novo_fim + timedelta(minutes=cfg.intervalo_min)
    _exigir_dentro_do_funcionamento(novo_inicio, novo_fim, fuso)
    _exigir_livre(novo_inicio, novo_fim, nova_ocupa_ate, ignorar_id=ag.pk)

    inicio_anterior = ag.inicio
    ag.inicio, ag.fim, ag.ocupa_ate = novo_inicio, novo_fim, nova_ocupa_ate
    ag.versao += 1
    try:
        with transaction.atomic():
            ag.save(update_fields=["inicio", "fim", "ocupa_ate", "versao", "atualizado_em"])
    except IntegrityError as erro:
        raise ErroDominio("HORARIO_OCUPADO", "Esse horário acabou de ser reservado.") from erro

    descricao = f"{inicio_anterior.astimezone(fuso):%d/%m %H:%M} → {novo_inicio:%d/%m %H:%M}"
    evento = registrar_evento(
        ag, "REMARCADO", ag.status, ag.status, Autor.ANA, f"{descricao}. {motivo}".strip(), agora=agora
    )
    ganchos.executar_apos_transicao_agendamento(ag, evento, {"inicio_anterior": inicio_anterior})
    return ag
