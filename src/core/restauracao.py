"""Teste de restauração de backup (RNF-16): "backup que nunca foi restaurado não é backup".

Fluxo: gera um dump do banco atual -> cria um banco TEMPORÁRIO -> restaura o dump nele ->
compara, tabela a tabela, a quantidade de linhas e as migrações aplicadas -> apaga o temporário.
O banco de origem só é LIDO; nada é alterado nele.
"""

import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from django.db import connection
from psycopg import sql

from . import backup, relogio


class RestauracaoImpossivel(Exception):
    """Pré-requisito ausente (banco não é PostgreSQL, falta pg_dump/pg_restore...)."""


@dataclass
class LinhaTabela:
    tabela: str
    origem: int | None
    restaurado: int | None

    @property
    def ok(self) -> bool:
        return self.origem is not None and self.origem == self.restaurado


@dataclass
class Relatorio:
    banco_origem: str
    banco_temporario: str
    tamanho_dump: int
    segundos_dump: float
    segundos_restauracao: float
    tabelas: list[LinhaTabela] = field(default_factory=list)
    migracoes_so_na_origem: list[str] = field(default_factory=list)
    migracoes_so_no_restaurado: list[str] = field(default_factory=list)
    executado_em: str = ""

    @property
    def tabelas_com_diferenca(self) -> list[LinhaTabela]:
        return [t for t in self.tabelas if not t.ok]

    @property
    def ok(self) -> bool:
        return (
            bool(self.tabelas)
            and not self.tabelas_com_diferenca
            and not self.migracoes_so_na_origem
            and not self.migracoes_so_no_restaurado
        )

    def como_markdown(self) -> str:
        """Texto pronto para colar em docs/registro_teste_restauracao.md ou no resumo do CI."""
        total = sum(t.origem or 0 for t in self.tabelas)
        linhas = [
            f"### Teste de restauração — {'APROVADO' if self.ok else 'REPROVADO'}",
            "",
            f"- Executado em: {self.executado_em}",
            f"- Banco de origem: `{self.banco_origem}` · temporário: `{self.banco_temporario}` (apagado ao final)",
            f"- Dump: {self.tamanho_dump:,} bytes em {self.segundos_dump:.1f} s · restauração em {self.segundos_restauracao:.1f} s".replace(",", "."),
            f"- Tabelas comparadas: {len(self.tabelas)} · linhas na origem: {total}",
            f"- Migrações só na origem: {self.migracoes_so_na_origem or 'nenhuma'} · só no restaurado: {self.migracoes_so_no_restaurado or 'nenhuma'}",
            "",
            "| Tabela | Origem | Restaurado | |",
            "|---|---:|---:|---|",
        ]  # fmt: skip
        for t in self.tabelas:
            marca = "✔" if t.ok else "✖ DIFERENTE"
            linhas.append(f"| {t.tabela} | {t.origem if t.origem is not None else '—'} | {t.restaurado if t.restaurado is not None else '—'} | {marca} |")
        return "\n".join(linhas) + "\n"


def comparar_contagens(origem: dict[str, int], restaurado: dict[str, int]) -> list[LinhaTabela]:
    """Compara as contagens por tabela. Tabela que só existe de um lado conta como diferença."""
    return [LinhaTabela(t, origem.get(t), restaurado.get(t)) for t in sorted(set(origem) | set(restaurado))]


def _conectar(params: dict, dbname: str) -> psycopg.Connection:
    argumentos = {k: params[k] for k in ("host", "port", "user", "password")}
    if params["sslmode"]:
        argumentos["sslmode"] = params["sslmode"]
    return psycopg.connect(dbname=dbname, autocommit=True, **argumentos)


def contar_linhas(conexao: psycopg.Connection) -> dict[str, int]:
    tabelas = [
        linha[0]
        for linha in conexao.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        )
    ]
    return {
        tabela: conexao.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(tabela))).fetchone()[0]
        for tabela in tabelas
    }


def migracoes_aplicadas(conexao: psycopg.Connection) -> set[str]:
    return {f"{app}.{nome}" for app, nome in conexao.execute("SELECT app, name FROM django_migrations")}


def versao_major_do_cliente() -> int | None:
    """Versão major do pg_restore instalado (ex.: 16), ou None se não der para ler."""
    saida = subprocess.run(["pg_restore", "--version"], capture_output=True, text=True, timeout=30).stdout
    achado = re.search(r"\(PostgreSQL\)\s+(\d+)", saida)
    return int(achado.group(1)) if achado else None


def exigir_pre_requisitos() -> None:
    if connection.vendor != "postgresql":
        raise RestauracaoImpossivel(
            f"O banco atual é {connection.vendor}. O teste de restauração só vale para PostgreSQL "
            "(aponte DATABASE_URL para um PostgreSQL)."
        )
    ausentes = [f for f in ("pg_dump", "pg_restore") if shutil.which(f) is None]
    if ausentes:
        raise RestauracaoImpossivel(
            f"Ferramentas não encontradas no PATH: {', '.join(ausentes)}. Instale o cliente do PostgreSQL "
            "(Linux: postgresql-client; macOS: brew install libpq; Windows: PostgreSQL Command Line Tools)."
        )
    # O pg_dump grava comandos da versão do CLIENTE: um cliente 17 gera `SET transaction_timeout`,
    # que um servidor 16 recusa na restauração. Cliente e servidor precisam ter o mesmo major.
    connection.ensure_connection()
    servidor, cliente = connection.pg_version // 10000, versao_major_do_cliente()
    if cliente != servidor:
        raise RestauracaoImpossivel(
            f"O servidor é PostgreSQL {servidor}, mas o pg_restore instalado é {cliente or 'de versão desconhecida'}. "
            f"Use as ferramentas do PostgreSQL {servidor} (Ubuntu: apt install postgresql-client-{servidor}; "
            f"ou rode dentro de um contêiner postgres:{servidor})."
        )


def testar_restauracao(manter: bool = False, banco_admin: str = "postgres") -> Relatorio:
    exigir_pre_requisitos()
    params = backup.parametros_conexao()
    nome_temporario = f"{params['dbname']}_restauracao_{relogio.agora():%Y%m%d%H%M%S}"

    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "teste.dump"
        t0 = time.monotonic()
        backup.gerar_dump(params, arquivo)
        segundos_dump = time.monotonic() - t0
        tamanho = arquivo.stat().st_size

        # Contagens da origem DEPOIS do dump (o mais perto possível dele). Em produção, rode em
        # horário calmo: escrita no meio do teste causa diferença que não é falha do backup.
        with _conectar(params, params["dbname"]) as origem:
            contagens_origem = contar_linhas(origem)
            migracoes_origem = migracoes_aplicadas(origem)

        with _conectar(params, banco_admin) as admin:
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(nome_temporario))
            )
        try:
            t1 = time.monotonic()
            comando = [
                "pg_restore", "--no-owner", "--exit-on-error", *backup._argumentos_conexao(params),
                f"--dbname={nome_temporario}", str(arquivo),
            ]  # fmt: skip
            resultado = subprocess.run(
                comando, env=backup.ambiente_pg(params), capture_output=True, text=True, timeout=600
            )
            if resultado.returncode != 0:
                raise RestauracaoImpossivel(f"pg_restore falhou: {resultado.stderr.strip()[-600:]}")
            segundos_restauracao = time.monotonic() - t1

            with _conectar(params, nome_temporario) as restaurado:
                contagens_restaurado = contar_linhas(restaurado)
                migracoes_restaurado = migracoes_aplicadas(restaurado)
        finally:
            if not manter:
                with _conectar(params, banco_admin) as admin:
                    admin.execute(
                        sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nome_temporario))
                    )

    return Relatorio(
        banco_origem=params["dbname"],
        banco_temporario=nome_temporario,
        tamanho_dump=tamanho,
        segundos_dump=segundos_dump,
        segundos_restauracao=segundos_restauracao,
        tabelas=comparar_contagens(contagens_origem, contagens_restaurado),
        migracoes_so_na_origem=sorted(migracoes_origem - migracoes_restaurado),
        migracoes_so_no_restaurado=sorted(migracoes_restaurado - migracoes_origem),
        executado_em=f"{relogio.agora():%d/%m/%Y %H:%M} ({relogio.fuso().key})",
    )
