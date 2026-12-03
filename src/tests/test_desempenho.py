"""RNF-06: horários livres e agenda do dia em até 1,5 s no percentil 95, com 1 ano de dados (≈ 2.500 agendamentos).

Verificação pedida pela especificação: 30 medições registradas. O teste cria ~2.550 agendamentos (7 por dia, sem
sobreposição, de 300 dias atrás a 65 dias à frente), mede 30 consultas de cada rota e imprime o p95.
"""

import statistics
import time
from datetime import datetime, timedelta

import pytest

from agenda.models import Agendamento, Origem, StatusAgendamento, gerar_codigo
from tests.utilagenda import AGORA, FUSO

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

INICIOS = ["08:00", "09:30", "11:00", "12:30", "14:00", "15:30", "17:00"]
META_P95_S = 1.5
MEDICOES = 30


@pytest.fixture
def um_ano_de_agenda(servicos, novo_cliente):
    clientes = [novo_cliente(f"Cliente {i:02d}") for i in range(40)]
    drenagem = servicos["drenagem"]
    codigos, lote = set(), []
    for d in range(-300, 65):
        dia = (AGORA + timedelta(days=d)).date()
        for n, hhmm in enumerate(INICIOS):
            h, m = (int(x) for x in hhmm.split(":"))
            inicio = datetime(dia.year, dia.month, dia.day, h, m, tzinfo=FUSO)
            codigo = gerar_codigo()
            while codigo in codigos:
                codigo = gerar_codigo()
            codigos.add(codigo)
            lote.append(Agendamento(
                codigo=codigo, cliente=clientes[(d + n) % len(clientes)], servico=drenagem,
                servico_nome=drenagem.nome, duracao_min=60, preco_centavos=9000, inicio=inicio,
                fim=inicio + timedelta(minutes=60), ocupa_ate=inicio + timedelta(minutes=70),
                status=StatusAgendamento.REALIZADO if d < 0 else StatusAgendamento.CONFIRMADO, origem=Origem.PAINEL,
            ))
    Agendamento.objects.bulk_create(lote, batch_size=500)
    assert Agendamento.objects.count() >= 2500
    return drenagem


def _p95(cliente_http, url):
    tempos = []
    for _ in range(MEDICOES):
        inicio = time.perf_counter()
        assert cliente_http.get(url).status_code == 200
        tempos.append(time.perf_counter() - inicio)
    return statistics.quantiles(tempos, n=20)[18]  # 95º percentil


def test_rnf06_horarios_livres_e_agenda_do_dia_com_um_ano_de_dados(api, api_ana, um_ano_de_agenda):
    dia = (AGORA + timedelta(days=3)).date().isoformat()
    livres = _p95(api, f"/api/publico/disponibilidade?servico={um_ano_de_agenda.id}&data={dia}")
    agenda = _p95(api_ana, f"/api/agenda?de={dia}&ate={dia}")
    print(f"\nRNF-06 ({MEDICOES} medições cada): p95 horários livres = {livres * 1000:.0f} ms; "
          f"p95 agenda do dia = {agenda * 1000:.0f} ms")
    assert livres < META_P95_S and agenda < META_P95_S
