"""Regras da área pública (Frente 3). Nada de agenda é reimplementado aqui: o pedido passa por
`agenda.servicos.reservar` e o cancelamento por `agenda.transicoes.transicionar` (docs/agenda_contrato.md).

    criar_pedido(chave, dados)       UC02 / RF-03 / RF-04: pedido atômico e idempotente
    dados_da_area(cliente)           UC04 / RF-05: o que a Minha área mostra (só dados DESTA cliente)
    cancelar_pela_cliente(...)       UC05 / RF-06: o servidor decide o prazo (RN-12, RN-27)
"""

import base64
import hashlib
import hmac
import json
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from agenda.models import Autor, Origem, StatusAgendamento
from agenda.servicos import reservar
from agenda.transicoes import transicionar
from clientes import servicos as clientes
from combos.models import StatusCombo
from combos.servicos import saldo_para_dict
from configuracao.models import Configuracao
from core import relogio
from core.erros import ErroDominio
from core.formatos import link_whatsapp
from gestao.avisos import aviso_novo_pedido

from .models import PedidoIdempotente

S = StatusAgendamento
DIAS_DE_HISTORICO = 60  # "agendamentos futuros e recentes" (RF-05)


def _sha256(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def _iso(momento):
    return momento.astimezone(relogio.fuso()).isoformat() if momento else None


def token_da_chave(chave: str) -> str:
    """Token da Minha área derivado da Idempotency-Key com a SECRET_KEY (HMAC-SHA256, 256 bits).

    Por que derivar em vez de sortear: a repetição do mesmo envio (CT-09) precisa devolver o MESMO link, e o
    token em claro não pode ser guardado (só o hash). Sem a SECRET_KEY ninguém calcula o token a partir da chave.
    """
    assinatura = hmac.new(settings.SECRET_KEY.encode(), f"minha-area:{chave}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(assinatura).rstrip(b"=").decode()


def link_area(token: str) -> str:
    return f"/area/{token}/"


def link_whatsapp_ana(cfg: Configuracao, mensagem: str = "Olá, Ana! Vim pelo site da Renove.") -> str | None:
    return link_whatsapp(cfg.whatsapp_ana, mensagem) if cfg.whatsapp_ana else None


# ---- Pedido (UC02) --------------------------------------------------------------------------------------


def _confirmacao(agendamento, token: str | None) -> dict:
    return {
        "codigo": agendamento.codigo,
        "servico_nome": agendamento.servico_nome,
        "duracao_min": agendamento.duracao_min,
        "preco_centavos": agendamento.preco_centavos,
        "inicio": _iso(agendamento.inicio),
        "fim": _iso(agendamento.fim),
        "expira_em": _iso(agendamento.expira_em),
        "link_area": link_area(token) if token else None,
    }


def _observacao(nome_informado: str, nome_divergente: bool, observacao: str) -> str:
    """UC02 A5: celular existente com outro nome ⇒ o nome digitado fica registrado na observação do pedido."""
    if not nome_divergente:
        return observacao
    return f"Nome informado no pedido: {nome_informado}. {observacao}".strip()


@transaction.atomic
def criar_pedido(chave: str, dados: dict) -> dict:
    """Cria o pedido SOLICITADO numa única transação (UC02 passo 5) ou repete a confirmação da mesma chave.

    `dados` vem validado (PedidoSerializer): servico (objeto), inicio, nome, celular (E.164), email,
    preferencia, observacao. Qualquer erro desfaz TUDO, inclusive a cliente recém-criada (UC02 E1).

    Link da Minha área: só vai na resposta quando a cliente nasceu NESTE pedido. Celular já cadastrado ⇒ sem link:
    quem digitou pode não ser a dona do número, e o link abriria os dados dela (RN-09, RN-25, CT-11).
    A dona usa o link que já recebeu ou pede um novo à Ana.
    """
    impressao = _sha256(json.dumps({**dados, "servico": str(dados["servico"].pk)}, sort_keys=True, default=str))
    chave_hash = _sha256(chave)

    # A trava da agenda vem ANTES de consultar a chave: dois envios simultâneos com a mesma chave são
    # serializados e o segundo encontra o registro do primeiro (em vez de tentar reservar de novo).
    Configuracao.obter_travada()
    anterior = PedidoIdempotente.objects.select_related("agendamento__cliente").filter(chave_hash=chave_hash).first()
    if anterior:
        if anterior.impressao != impressao:
            raise ErroDominio(
                "CHAVE_REUTILIZADA", "Este envio já foi usado para outro pedido. Recarregue a página.", status=422
            )
        token = token_da_chave(chave) if anterior.gerou_link else None
        if token and anterior.agendamento.cliente.token_area_hash != clientes.hash_token(token):
            token = None  # a Ana gerou um link novo depois: o antigo não vale mais
        return _confirmacao(anterior.agendamento, token)

    localizada = clientes.localizar_ou_criar_por_celular(
        nome=dados["nome"], celular=dados["celular"], email=dados.get("email", "")
    )
    agendamento = reservar(
        cliente=localizada.cliente,
        servico=dados["servico"],
        inicio=dados["inicio"],
        origem=Origem.SITE,
        preferencia=dados.get("preferencia", ""),
        observacao=_observacao(dados["nome"], localizada.nome_divergente, dados.get("observacao", "")),
    )
    token = None
    if localizada.criada:
        token = token_da_chave(chave)
        clientes.definir_token_area(localizada.cliente, token)
    aviso_novo_pedido(agendamento)  # RF-18: e-mail para a Ana, só depois do COMMIT
    PedidoIdempotente.objects.create(
        chave_hash=chave_hash,
        impressao=impressao,
        agendamento=agendamento,
        gerou_link=localizada.criada,
        criado_em=relogio.agora(),
    )
    return _confirmacao(agendamento, token)


# ---- Minha área (UC04 / UC05) ---------------------------------------------------------------------------


def _situacao(ag, agora) -> str:
    """Expiração "preguiçosa" (contrato da agenda, item 4): pedido vencido já aparece como expirado."""
    if ag.status == S.SOLICITADO and ag.expira_em and ag.expira_em <= agora:
        return S.EXPIRADO
    return ag.status


def _pode_cancelar(ag, situacao, agora, cfg) -> bool:
    """RN-12, decidido no SERVIDOR (RN-27): a tela só mostra o botão quando isto é verdadeiro."""
    if situacao == S.SOLICITADO:
        return agora < ag.inicio
    if situacao == S.CONFIRMADO:
        return agora <= ag.inicio - timedelta(hours=cfg.cancelamento_sem_prejuizo_horas)
    return False


def item_da_area(ag, agora, cfg) -> dict:
    """Visão da CLIENTE do próprio agendamento: sem motivo interno, sem ids, sem dados de terceiros."""
    situacao = _situacao(ag, agora)
    pode_cancelar = _pode_cancelar(ag, situacao, agora, cfg)
    return {
        "codigo": ag.codigo,
        "servico_nome": ag.servico_nome,
        "duracao_min": ag.duracao_min,
        "preco_centavos": ag.preco_centavos,
        "inicio": _iso(ag.inicio),
        "fim": _iso(ag.fim),
        "status": situacao,
        "preferencia": ag.preferencia,
        "pode_cancelar": pode_cancelar,
        # Confirmado, ainda por vir, mas dentro das 24 h: orientar a falar com a Ana (US-02)
        "combinar_com_ana": situacao == S.CONFIRMADO and ag.inicio > agora and not pode_cancelar,
    }


def dados_da_area(cliente) -> dict:
    agora, cfg = relogio.agora(), Configuracao.obter()
    recentes = cliente.agendamentos.filter(inicio__gte=agora - timedelta(days=DIAS_DE_HISTORICO))
    proximos = [item_da_area(a, agora, cfg) for a in recentes.filter(fim__gt=agora).order_by("inicio")]
    anteriores = [item_da_area(a, agora, cfg) for a in recentes.filter(fim__lte=agora).order_by("-inicio")]
    partes = cliente.nome.split()
    return {
        "primeiro_nome": partes[0] if partes else "",
        "proximos": proximos,
        "anteriores": anteriores,
        "combos": combos_da_area(cliente, agora),
        "whatsapp_ana": link_whatsapp_ana(cfg),
        "cancelamento_horas": cfg.cancelamento_sem_prejuizo_horas,
    }


def combos_da_area(cliente, agora) -> list[dict]:
    """RF-07 / US-03: saldo e validade. Vencidos aparecem por 60 dias, com as sessões perdidas; estornados não."""
    corte = agora.date() - timedelta(days=DIAS_DE_HISTORICO)
    combos = cliente.combos.exclude(status=StatusCombo.ESTORNADO).filter(valido_ate__gte=corte)
    return [
        {k: v for k, v in saldo_para_dict(c).items() if k != "id"}
        for c in combos.order_by("valido_ate")
    ]


def cancelar_pela_cliente(cliente, codigo: str) -> dict:
    """UC05. O agendamento precisa ser DESTA cliente: código de outra pessoa ⇒ 404, igual a inexistente (RN-25)."""
    ag = cliente.agendamentos.filter(codigo=(codigo or "").upper()).first()
    if ag is None:
        raise ErroDominio("NAO_ENCONTRADO", "Agendamento não encontrado.", status=404)
    ag = transicionar(ag.pk, S.CANCELADO, autor=Autor.CLIENTE)
    return item_da_area(ag, relogio.agora(), Configuracao.obter())
