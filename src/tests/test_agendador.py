"""Agendador de rotinas (UC18): a infra que as Frentes 2, 5 e 6 usam."""

from datetime import datetime, timedelta
from io import StringIO

import pytest
from django.core.management import call_command

from core import agendador, backup, relogio
from core.agendador import a_cada, diaria, mensal, rotina
from core.models import ExecucaoRotina


def em(*args):
    return datetime(*args, tzinfo=relogio.fuso())


# ---- Quando uma rotina é devida --------------------------------------------


def test_intervalo_devida():
    agenda = a_cada(5)
    t0 = em(2026, 11, 2, 10, 0)
    assert agenda.devida(None, t0)
    assert not agenda.devida(t0, t0 + timedelta(minutes=2))
    assert agenda.devida(t0, t0 + timedelta(minutes=4, seconds=45))  # disparo levemente adiantado
    assert agenda.devida(t0, t0 + timedelta(minutes=5))
    assert agenda.devida(t0, t0 + timedelta(hours=3))  # recupera atrasos


def test_diaria_so_depois_do_horario_e_uma_vez_por_dia():
    agenda = diaria(hora=0, minuto=10)
    assert not agenda.devida(None, em(2026, 11, 2, 0, 5))  # ainda não deu 00:10
    assert agenda.devida(None, em(2026, 11, 2, 0, 11))
    rodou = em(2026, 11, 2, 0, 11)
    assert not agenda.devida(rodou, em(2026, 11, 2, 23, 0))
    assert not agenda.devida(rodou, em(2026, 11, 3, 0, 9))
    assert agenda.devida(rodou, em(2026, 11, 3, 0, 10))
    assert agenda.devida(em(2026, 11, 1, 0, 11), em(2026, 11, 3, 15, 0))  # perdeu um dia: recupera


def test_mensal():
    agenda = mensal(dia=1, hora=2)
    assert not agenda.devida(None, em(2026, 11, 1, 1, 0))
    assert agenda.devida(None, em(2026, 11, 1, 2, 0))
    rodou = em(2026, 11, 1, 2, 5)
    assert not agenda.devida(rodou, em(2026, 11, 20, 12, 0))
    assert agenda.devida(rodou, em(2026, 12, 1, 2, 0))
    with pytest.raises(ValueError):
        mensal(dia=31)


# ---- Execução e registro ------------------------------------------------------


@pytest.fixture
def contador():
    chamadas = []

    @rotina("rotina_de_teste", a_cada(5))
    def _rotina():
        chamadas.append(1)
        return f"execucao {len(chamadas)}"

    yield chamadas
    agendador._registro.pop("rotina_de_teste", None)


@pytest.mark.django_db
def test_executa_so_quando_devida(contador):
    primeira = agendador.executar_devidas(nome="rotina_de_teste")[0]
    assert primeira.executada and primeira.resultado == "execucao 1"

    assert not agendador.executar_devidas(nome="rotina_de_teste")[0].executada
    assert contador == [1]

    with relogio.congelado(relogio.agora() + timedelta(minutes=6)):
        assert agendador.executar_devidas(nome="rotina_de_teste")[0].executada
    assert contador == [1, 1]

    assert agendador.executar_devidas(nome="rotina_de_teste", forcar=True)[0].executada
    assert len(contador) == 3
    assert ExecucaoRotina.objects.get(nome="rotina_de_teste").ultimo_resultado == "execucao 3"


@pytest.mark.django_db
def test_rotina_com_erro_e_registrada_e_tentada_de_novo():
    tentativas = []

    @rotina("rotina_quebrada", a_cada(5))
    def _quebrada():
        tentativas.append(1)
        raise RuntimeError("falhou de propósito")

    try:
        resultado = agendador.executar_devidas(nome="rotina_quebrada")[0]
        assert resultado.executada and "falhou de propósito" in resultado.erro
        controle = ExecucaoRotina.objects.get(nome="rotina_quebrada")
        assert controle.ultima_execucao is None  # não conta como executada
        assert "RuntimeError" in controle.ultimo_erro and controle.ultimo_erro_em is not None

        agendador.executar_devidas(nome="rotina_quebrada")  # devida de novo, sem esperar 5 min
        assert len(tentativas) == 2
    finally:
        agendador._registro.pop("rotina_quebrada", None)


@pytest.mark.django_db
def test_uma_rotina_com_erro_nao_derruba_as_outras(contador):
    @rotina("rotina_quebrada_2", a_cada(5))
    def _quebrada():
        raise RuntimeError("x")

    try:
        resultados = {r.nome: r for r in agendador.executar_devidas()}
        assert resultados["rotina_quebrada_2"].erro
        assert resultados["rotina_de_teste"].executada and not resultados["rotina_de_teste"].erro
    finally:
        agendador._registro.pop("rotina_quebrada_2", None)


@pytest.mark.django_db
def test_rotina_desconhecida():
    with pytest.raises(KeyError):
        agendador.executar_devidas(nome="nao_existe")


def test_rotinas_de_infraestrutura_estao_registradas():
    nomes = {r.nome for r in agendador.rotinas_registradas()}
    assert {"backup_banco", "limpar_limites_requisicao"} <= nomes


@pytest.mark.django_db
def test_comando_rodar_rotinas(contador):
    saida = StringIO()
    call_command("rodar_rotinas", "--nome", "rotina_de_teste", stdout=saida)
    assert "rotina_de_teste" in saida.getvalue() and contador == [1]
    saida = StringIO()
    call_command("rodar_rotinas", "--listar", stdout=saida)
    assert "backup_banco" in saida.getvalue()


@pytest.mark.django_db
def test_backup_sem_diretorio_configurado_e_ignorado(settings):
    settings.BACKUP_DIR = ""
    assert backup.executar_backup().startswith("ignorado")


@pytest.mark.django_db
def test_backup_retencao_remove_so_os_antigos(tmp_path, settings):
    import os
    import time

    settings.BACKUP_DIR = str(tmp_path)
    settings.BACKUP_RETENCAO_DIAS = 7
    antigo = tmp_path / "renove_20260101_000000.dump"
    recente = tmp_path / "renove_20261101_000000.dump"
    outro = tmp_path / "anotacoes.txt"
    for arquivo in (antigo, recente, outro):
        arquivo.write_text("x")
    velho = time.time() - 8 * 86400
    os.utime(antigo, (velho, velho))
    os.utime(outro, (velho, velho))

    assert backup._aplicar_retencao(tmp_path) == 1
    assert not antigo.exists() and recente.exists() and outro.exists()
