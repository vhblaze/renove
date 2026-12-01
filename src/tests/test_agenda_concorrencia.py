"""Concorrência da agenda em PostgreSQL REAL: CT-07, CT-08, CT-13 (corrida), CT-20 e a restrição de exclusão.

Só rodam em PostgreSQL (SQLite não tem `SELECT ... FOR UPDATE` nem restrição de exclusão). Cada teste
usa `transaction=True` (sem isso as threads nunca disputam nada) e a barreira de `disparar_simultaneamente`.
"""

from datetime import timedelta

import pytest
from django.db import IntegrityError, connection, transaction

from agenda import bloqueios
from agenda.models import (
    STATUS_ATIVOS,
    Agendamento,
    Autor,
    Bloqueio,
    EventoAgendamento,
    Origem,
    StatusAgendamento,
)
from agenda.servicos import expirar_vencidos, reservar
from agenda.transicoes import transicionar
from configuracao.models import Configuracao
from core import relogio
from core.erros import ErroDominio
from tests.utilagenda import AGORA, disparar_simultaneamente, quando

pytestmark = [
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Concorrência só vale em PostgreSQL."),
    pytest.mark.usefixtures("relogio_fixo"),
]

# 10 horários distintos (terça a sábado, de manhã e à tarde): um por repetição
RODADAS = [(1 + r % 5, "09:00" if r < 5 else "15:00") for r in range(10)]


def resultado(chamada):
    """Normaliza o desfecho de uma thread: ("ok", id) ou ("erro", codigo)."""
    try:
        return ("ok", chamada().pk)
    except ErroDominio as erro:
        return ("erro", erro.codigo)


@pytest.mark.django_db(transaction=True)
def test_ct07_vinte_pedidos_simultaneos_para_o_mesmo_horario_so_um_e_gravado(servicos, novo_cliente):
    Configuracao.objects.filter(pk=1).update(limite_pedidos_celular=20)  # o foco aqui é o conflito, não o limite
    for rodada, (dias, hhmm) in enumerate(RODADAS):
        clientes = [novo_cliente(f"Cliente {rodada}-{i}") for i in range(20)]
        inicio = quando(dias, hhmm)

        resultados, erros = disparar_simultaneamente(
            20,
            lambda i, c=clientes, ini=inicio: resultado(
                lambda: reservar(cliente=c[i], servico=servicos["drenagem"], inicio=ini, origem=Origem.SITE)
            ),
        )

        assert erros == [], f"rodada {rodada}: exceção inesperada em thread: {erros}"
        ok = [r for r in resultados if r[0] == "ok"]
        recusados = [r[1] for r in resultados if r[0] == "erro"]
        assert len(ok) == 1, f"rodada {rodada}: {len(ok)} gravados (esperado 1)"
        assert recusados == ["HORARIO_OCUPADO"] * 19, f"rodada {rodada}: {recusados}"  # os 19 recebem 409
        assert Agendamento.objects.filter(inicio=inicio).count() == 1


@pytest.mark.django_db(transaction=True)
def test_ct07_pedidos_que_se_sobrepoem_so_pelo_intervalo_tambem_nao_passam(servicos, novo_cliente):
    """Horários DIFERENTES, mas que se encostam sem os 10 min (14:00–15:00 e 15:00–16:00): só 1 vale."""
    Configuracao.objects.filter(pk=1).update(limite_pedidos_celular=20)
    clientes = [novo_cliente(f"C{i}") for i in range(10)]
    horarios = ["14:00", "15:00"] * 5
    resultados, erros = disparar_simultaneamente(
        10,
        lambda i: resultado(
            lambda: reservar(cliente=clientes[i], servico=servicos["drenagem"], inicio=quando(3, horarios[i]), origem=Origem.PAINEL)
        ),
    )
    assert erros == []
    assert sum(1 for r in resultados if r[0] == "ok") == 1
    assert Agendamento.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_ct08_pedido_e_bloqueio_simultaneos_sobre_o_mesmo_horario_so_um_e_gravado(servicos, novo_cliente):
    for rodada, (dias, hhmm) in enumerate(RODADAS):
        cliente = novo_cliente(f"Cliente {rodada}")
        inicio = quando(dias, hhmm)

        resultados, erros = disparar_simultaneamente(2, _par_pedido_e_bloqueio(cliente, servicos["drenagem"], inicio))

        assert erros == [], erros
        assert sorted(r[0] for r in resultados) == ["erro", "ok"], f"rodada {rodada}: {resultados}"
        assert {r[1] for r in resultados if r[0] == "erro"} <= {"HORARIO_OCUPADO", "BLOQUEIO_CONFLITA"}
        # invariante: nunca um agendamento ativo debaixo de um bloqueio
        assert not _agendamento_sob_bloqueio()


@pytest.mark.django_db(transaction=True)
def test_ct08_tempestade_de_pedidos_e_bloqueios_mantem_a_invariante(servicos, novo_cliente):
    Configuracao.objects.filter(pk=1).update(limite_pedidos_celular=20)
    clientes = [novo_cliente(f"C{i}") for i in range(10)]

    def tarefa(i):
        if i % 2 == 0:  # pedidos: 10:00, 11:00, 12:00 ... (todos se tocam nos bloqueios abaixo)
            return resultado(lambda: reservar(cliente=clientes[i // 2], servico=servicos["drenagem"], inicio=quando(3, f"{10 + i // 2 * 1:02d}:00"), origem=Origem.PAINEL))
        h = 10 + i // 2
        return resultado(lambda: bloqueios.criar_bloqueio(quando(3, f"{h}:30"), quando(3, f"{h + 1}:30")))

    resultados, erros = disparar_simultaneamente(20, tarefa)
    assert erros == []
    assert any(r[0] == "ok" for r in resultados)
    assert all(r[1] in {"HORARIO_OCUPADO", "BLOQUEIO_CONFLITA"} for r in resultados if r[0] == "erro")
    assert not _agendamento_sob_bloqueio()
    assert _sem_sobreposicao_entre_agendamentos()


def _par_pedido_e_bloqueio(cliente, servico, inicio):
    """Tarefa de 2 threads: a 0 faz o pedido; a 1 bloqueia uma janela que o cobre."""
    def tarefa(i):
        if i == 0:
            return resultado(lambda: reservar(cliente=cliente, servico=servico, inicio=inicio, origem=Origem.SITE))
        return resultado(lambda: bloqueios.criar_bloqueio(inicio - timedelta(minutes=30), inicio + timedelta(minutes=90)))

    return tarefa


def _agendamento_sob_bloqueio() -> bool:
    for ag in Agendamento.objects.filter(status__in=STATUS_ATIVOS):
        if Bloqueio.objects.filter(inicio__lt=ag.fim, fim__gt=ag.inicio).exists():
            return True
    return False


def _sem_sobreposicao_entre_agendamentos() -> bool:
    ativos = list(Agendamento.objects.filter(status__in=STATUS_ATIVOS).order_by("inicio"))
    return all(a.ocupa_ate <= b.inicio for a, b in zip(ativos, ativos[1:], strict=False))


@pytest.mark.django_db(transaction=True)
def test_ct20_duas_telas_marcando_realizado_ao_mesmo_tempo_geram_uma_unica_mudanca(servicos, novo_cliente):
    passados = [(-3, "09:00"), (-4, "09:00"), (-5, "09:00"), (-6, "09:00"), (-7, "09:00"),
                (-3, "15:00"), (-4, "15:00"), (-5, "15:00"), (-6, "15:00"), (-7, "15:00")]  # fmt: skip
    for rodada, (dias, hhmm) in enumerate(passados):
        ag = reservar(cliente=novo_cliente(f"C{rodada}"), servico=servicos["drenagem"], inicio=quando(dias, hhmm), origem=Origem.PAINEL)
        resultados, erros = disparar_simultaneamente(
            2, lambda i, ag=ag: resultado(lambda: transicionar(ag.pk, StatusAgendamento.REALIZADO, autor=Autor.ANA, versao=1))
        )
        assert erros == []
        assert sorted(resultados, key=lambda r: r[0]) == sorted(
            [("ok", ag.pk), ("erro", "VERSAO_DESATUALIZADA")], key=lambda r: r[0]
        ), f"rodada {rodada}: {resultados}"
        ag.refresh_from_db()
        assert ag.status == StatusAgendamento.REALIZADO and ag.versao == 2
        assert ag.eventos.filter(tipo="REALIZADO").count() == 1  # nunca dois (portanto nunca dois débitos)


@pytest.mark.django_db(transaction=True)
def test_ct13_expiracao_concorrente_expira_cada_pedido_uma_unica_vez(servicos, novo_cliente):
    Configuracao.objects.filter(pk=1).update(limite_pedidos_celular=20)
    for i in range(6):
        reservar(cliente=novo_cliente(f"C{i}"), servico=servicos["drenagem"], inicio=quando(1 + i % 5, "09:00" if i < 5 else "15:00"), origem=Origem.SITE)
    with relogio.congelado(AGORA + timedelta(days=10)):  # todos vencidos; a rotina ainda não rodou
        resultados, erros = disparar_simultaneamente(8, lambda i: expirar_vencidos())
    assert erros == []
    assert sum(resultados) == 6  # cada pedido foi expirado por exatamente uma das 8 execuções
    assert Agendamento.objects.filter(status=StatusAgendamento.EXPIRADO).count() == 6
    assert EventoAgendamento.objects.filter(tipo="EXPIRADO").count() == 6
    assert not Agendamento.objects.exclude(status=StatusAgendamento.EXPIRADO).exists()


# ---- A restrição de exclusão do PostgreSQL (segunda linha de defesa) ---------------------------------------


def _criar(cliente, servico, inicio, status=StatusAgendamento.CONFIRMADO, gap=10):
    fim = inicio + timedelta(minutes=60)
    return Agendamento.objects.create(
        cliente=cliente, servico=servico, servico_nome=servico.nome, duracao_min=60, preco_centavos=9000,
        inicio=inicio, fim=fim, ocupa_ate=fim + timedelta(minutes=gap), status=status, origem=Origem.PAINEL,
    )  # fmt: skip


@pytest.mark.django_db
def test_o_banco_recusa_sobreposicao_mesmo_sem_passar_pelo_servico(cliente, servicos):
    _criar(cliente, servicos["drenagem"], quando(3, "14:00"))
    for deslocamento in (0, 30, 59, 60, 69):  # inclusive "encostado sem o intervalo de 10 min"
        with pytest.raises(IntegrityError), transaction.atomic():
            _criar(cliente, servicos["drenagem"], quando(3, "14:00") + timedelta(minutes=deslocamento))


@pytest.mark.django_db
def test_o_banco_aceita_o_horario_exatamente_no_fim_do_intervalo(cliente, servicos):
    _criar(cliente, servicos["drenagem"], quando(3, "14:00"))  # ocupa até 15:10
    assert _criar(cliente, servicos["drenagem"], quando(3, "15:10"))  # intervalos [) não se tocam


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["RECUSADO", "EXPIRADO", "CANCELADO"])
def test_o_banco_deixa_sobrepor_quem_libera_o_horario(cliente, servicos, status):
    _criar(cliente, servicos["drenagem"], quando(3, "14:00"), status=status)
    assert _criar(cliente, servicos["drenagem"], quando(3, "14:00"))
    assert _criar(cliente, servicos["drenagem"], quando(3, "14:00"), status=status)  # liberados convivem


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["SOLICITADO", "REALIZADO", "NAO_COMPARECEU"])
def test_o_banco_trata_como_ocupados_todos_os_status_do_rn22(cliente, servicos, status):
    _criar(cliente, servicos["drenagem"], quando(3, "14:00"), status=status)
    with pytest.raises(IntegrityError), transaction.atomic():
        _criar(cliente, servicos["drenagem"], quando(3, "14:30"))


@pytest.mark.django_db
def test_reativar_um_cancelado_sobre_um_horario_tomado_e_barrado_pelo_banco(cliente, servicos):
    antigo = _criar(cliente, servicos["drenagem"], quando(3, "14:00"), status=StatusAgendamento.CANCELADO)
    _criar(cliente, servicos["drenagem"], quando(3, "14:00"))
    with pytest.raises(IntegrityError), transaction.atomic():
        Agendamento.objects.filter(pk=antigo.pk).update(status=StatusAgendamento.CONFIRMADO)
