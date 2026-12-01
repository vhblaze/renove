"""Apoio dos testes da agenda. "Agora" fixo: segunda-feira, 02/11/2026, 10:00 (America/Sao_Paulo).

Dias relativos a AGORA: +1 terça, +3 quinta (05/11), +4 sexta, +5 sábado (07/11), +6 domingo (fechado).
"""

import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")
AGORA = datetime(2026, 11, 2, 10, 0, tzinfo=FUSO)


def quando(dias: int, hhmm: str = "09:00") -> datetime:
    """Momento `dias` depois de AGORA, na hora `hhmm` (hora local)."""
    hora, minuto = (int(x) for x in hhmm.split(":"))
    return (AGORA + timedelta(days=dias)).replace(hour=hora, minute=minuto, second=0, microsecond=0)


def disparar_simultaneamente(quantidade, tarefa):
    """Roda `tarefa(indice)` em `quantidade` threads ao mesmo tempo (barreira).

    Devolve (resultados, erros), onde erros guarda as exceções de cada thread (nada some em silêncio).
    Cada thread usa a própria conexão e a fecha no fim. Só vale em PostgreSQL, com
    @pytest.mark.django_db(transaction=True).
    """
    from django.db import connections

    barreira = threading.Barrier(quantidade)
    resultados, erros = [], []

    def executar(indice):
        try:
            barreira.wait(timeout=30)
            resultados.append(tarefa(indice))
        except Exception as erro:  # noqa: BLE001 - queremos ver QUALQUER resultado de cada thread
            erros.append(erro)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=executar, args=(i,)) for i in range(quantidade)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    return resultados, erros
