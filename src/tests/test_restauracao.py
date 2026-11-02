"""Teste de restauração (RNF-16). A parte de lógica roda em qualquer banco; a restauração de
verdade só roda em PostgreSQL com pg_dump/pg_restore instalados (o CI do workflow
`restauracao-backup` garante isso)."""

import shutil
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from core import restauracao
from core.restauracao import LinhaTabela, Relatorio, comparar_contagens


def pular_se_cliente_incompativel():
    """Runners e máquinas costumam ter um pg_dump de versão diferente do servidor (o do GitHub é o 18).
    Nesse caso o comando se recusa de propósito; a restauração real é coberta pelo workflow
    `restauracao-backup`, que instala o cliente da versão certa."""
    cliente, servidor = restauracao.versao_major_do_cliente(), connection.pg_version // 10000
    if cliente != servidor:
        pytest.skip(f"pg_restore {cliente} difere do servidor {servidor}: coberto pelo workflow restauracao-backup")


def relatorio(tabelas, **extra):
    base = dict(banco_origem="renove", banco_temporario="renove_restauracao_x", tamanho_dump=1234,
                segundos_dump=0.5, segundos_restauracao=0.7, tabelas=tabelas, executado_em="02/11/2026 10:00")
    return Relatorio(**{**base, **extra})  # fmt: skip


def test_contagens_iguais_aprovam():
    linhas = comparar_contagens({"a": 3, "b": 0}, {"a": 3, "b": 0})
    assert all(linha.ok for linha in linhas)
    assert relatorio(linhas).ok


def test_contagem_diferente_reprova():
    linhas = comparar_contagens({"a": 3}, {"a": 2})
    assert not linhas[0].ok and not relatorio(linhas).ok


def test_tabela_que_so_existe_de_um_lado_reprova():
    linhas = {linha.tabela: linha for linha in comparar_contagens({"a": 1, "so_origem": 1}, {"a": 1, "so_restaurado": 1})}
    assert not linhas["so_origem"].ok and not linhas["so_restaurado"].ok and linhas["a"].ok


def test_migracao_divergente_reprova():
    linhas = comparar_contagens({"a": 1}, {"a": 1})
    assert not relatorio(linhas, migracoes_so_na_origem=["contas.0002_x"]).ok
    assert not relatorio(linhas, migracoes_so_no_restaurado=["contas.0002_x"]).ok


def test_relatorio_sem_nenhuma_tabela_nao_pode_aprovar():
    assert not relatorio([]).ok  # um banco "vazio" não prova nada


def test_relatorio_em_markdown():
    texto = relatorio([LinhaTabela("catalogo_servico", 3, 3), LinhaTabela("contas_usuario", 1, 0)]).como_markdown()
    assert "REPROVADO" in texto
    assert "| catalogo_servico | 3 | 3 | ✔ |" in texto
    assert "| contas_usuario | 1 | 0 | ✖ DIFERENTE |" in texto


@pytest.mark.skipif(connection.vendor == "postgresql", reason="este teste cobre o banco NÃO-PostgreSQL")
def test_recusa_banco_que_nao_e_postgresql():
    with pytest.raises(CommandError, match="só vale para PostgreSQL"):
        call_command("testar_restauracao", stdout=StringIO())


@pytest.mark.skipif(connection.vendor != "postgresql", reason="precisa de PostgreSQL")
def test_avisa_quando_faltam_as_ferramentas_do_postgres(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda nome: None)
    with pytest.raises(CommandError, match="pg_dump"):
        call_command("testar_restauracao", stdout=StringIO())


@pytest.mark.skipif(
    connection.vendor != "postgresql" or not shutil.which("pg_dump") or not shutil.which("pg_restore"),
    reason="precisa de PostgreSQL com pg_dump/pg_restore no PATH",
)
@pytest.mark.django_db(transaction=True)
def test_restauracao_de_verdade_reproduz_o_banco():
    from django.core.management import call_command as chamar

    pular_se_cliente_incompativel()
    chamar("carga_inicial", verbosity=0)
    saida = StringIO()
    chamar("testar_restauracao", stdout=saida)
    texto = saida.getvalue()
    assert "RESTAURAÇÃO APROVADA" in texto
    assert "catalogo_servico" in texto and "origem=3  restaurado=3" in texto


@pytest.mark.skipif(
    connection.vendor != "postgresql" or not shutil.which("pg_dump") or not shutil.which("pg_restore"),
    reason="precisa de PostgreSQL com pg_dump/pg_restore no PATH",
)
@pytest.mark.django_db(transaction=True)
def test_apaga_o_banco_temporario_e_mantem_quando_pedido():
    import psycopg

    from core import backup

    pular_se_cliente_incompativel()

    def temporarios():
        params = backup.parametros_conexao()
        with restauracao._conectar(params, "postgres") as admin:
            return [r[0] for r in admin.execute("SELECT datname FROM pg_database WHERE datname LIKE %s", (f"{params['dbname']}\\_restauracao\\_%",))]

    antes = temporarios()
    restauracao.testar_restauracao()
    assert temporarios() == antes  # limpou
    rel = restauracao.testar_restauracao(manter=True)
    try:
        assert rel.banco_temporario in temporarios()
    finally:
        params = backup.parametros_conexao()
        with restauracao._conectar(params, "postgres") as admin:
            admin.execute(psycopg.sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(psycopg.sql.Identifier(rel.banco_temporario)))


@pytest.mark.skipif(connection.vendor != "postgresql" or not shutil.which("pg_restore"), reason="precisa de PostgreSQL com pg_restore")
@pytest.mark.django_db
def test_recusa_cliente_com_versao_diferente_do_servidor(monkeypatch):
    servidor = connection.pg_version // 10000
    monkeypatch.setattr(restauracao, "versao_major_do_cliente", lambda: servidor + 1)
    with pytest.raises(CommandError, match=f"PostgreSQL {servidor}"):
        call_command("testar_restauracao", stdout=StringIO())
