"""Prova de que a infraestrutura de testes pega corrida DE VERDADE (só PostgreSQL).

Serve de modelo para os testes CT-07, CT-08 e CT-20 das Frentes 2 e 5:
  - `@pytest.mark.django_db(transaction=True)`: sem isso o pytest-django envolve o teste numa
    transação única e as threads nunca disputam nada (o teste "passa" sem provar coisa alguma);
  - cada thread usa a PRÓPRIA conexão e a fecha no fim;
  - uma barreira solta todas as threads ao mesmo tempo, para maximizar a disputa;
  - erros nas threads são coletados e checados (senão uma exceção some silenciosamente).
"""

import threading

import pytest
from django.db import connection, connections

from core import limite
from core.models import LimiteRequisicao

pytestmark = pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Concorrência só é válida em PostgreSQL (rode com DATABASE_URL de um Postgres).",
)


def disparar_simultaneamente(quantidade, tarefa):
    """Roda `tarefa()` em `quantidade` threads ao mesmo tempo. Devolve (resultados, erros)."""
    barreira = threading.Barrier(quantidade)
    resultados, erros = [], []

    def executar():
        try:
            barreira.wait(timeout=30)
            resultados.append(tarefa())
        except Exception as erro:  # noqa: BLE001 — queremos ver QUALQUER falha da thread
            erros.append(repr(erro))
        finally:
            connections.close_all()

    threads = [threading.Thread(target=executar) for _ in range(quantidade)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    return resultados, erros


@pytest.mark.django_db(transaction=True)
def test_limite_por_ip_libera_exatamente_o_maximo_sob_20_requisicoes_simultaneas():
    maximo, requisicoes = 5, 20

    resultados, erros = disparar_simultaneamente(
        requisicoes, lambda: limite.consumir("teste_concorrencia", "203.0.113.9", maximo, 3600)[0]
    )

    assert erros == []
    assert len(resultados) == requisicoes
    assert sum(resultados) == maximo  # exatamente 5 liberadas e 15 barradas
    assert LimiteRequisicao.objects.get().contagem == maximo


@pytest.mark.django_db(transaction=True)
def test_a_trava_da_agenda_serializa_transacoes_concorrentes():
    """Base do CT-07: `Configuracao.obter_travada()` faz as escritas de agenda entrarem em fila.
    Cada thread lê, espera um instante e incrementa um contador; sem a trava haveria perda de
    atualizações (lost update) e o total seria menor que o número de threads."""
    from django.db import transaction

    from configuracao.models import Configuracao

    Configuracao.obter()
    contador = {"valor": 0}  # estado "da agenda", protegido APENAS pela trava do banco

    def escrever_sob_trava():
        with transaction.atomic():
            Configuracao.obter_travada()
            atual = contador["valor"]
            threading.Event().wait(0.01)  # alarga a janela da corrida
            contador["valor"] = atual + 1

    _, erros = disparar_simultaneamente(10, escrever_sob_trava)

    assert erros == []
    assert contador["valor"] == 10
