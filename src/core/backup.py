"""Backup do banco com retenção (RNF-16) — a base também usada pelo teste de restauração.

Usa `pg_dump` (precisa estar instalado no ambiente que roda a rotina). O destino
(`BACKUP_DIR`) precisa ser um disco PERSISTENTE ou sincronizado para fora: em hospedagens
gratuitas (ex.: Render) o disco do servidor é efêmero e apagado a cada deploy/reinício. Nesse
caso use o backup externo (workflow `backup-diario` do GitHub) e deixe BACKUP_DIR vazio.
Veja docs/guia_backup_restauracao.md.
"""

import os
import subprocess
import time
from pathlib import Path

from django.conf import settings
from django.db import connection

from . import relogio


def parametros_conexao() -> dict:
    """Dados da conexão atual (do DATABASE_URL), no formato que o psycopg e o pg_dump entendem."""
    cfg = connection.settings_dict
    return {
        "host": cfg.get("HOST") or "localhost",
        "port": int(cfg.get("PORT") or 5432),
        "user": cfg.get("USER") or "",
        "password": cfg.get("PASSWORD") or "",
        "dbname": cfg["NAME"],
        "sslmode": (cfg.get("OPTIONS") or {}).get("sslmode", ""),
    }


def ambiente_pg(params: dict) -> dict:
    """Variáveis de ambiente das ferramentas do PostgreSQL. A senha NÃO vai na linha de comando."""
    env = {**os.environ, "PGPASSWORD": params["password"]}
    if params["sslmode"]:
        env["PGSSLMODE"] = params["sslmode"]
    return env


def _argumentos_conexao(params: dict) -> list[str]:
    return [f"--host={params['host']}", f"--port={params['port']}", f"--username={params['user']}"]


def gerar_dump(params: dict, arquivo: Path) -> None:
    """pg_dump em formato custom (compactado; permite pg_restore seletivo)."""
    comando = [
        "pg_dump", "--format=custom", "--no-owner", *_argumentos_conexao(params),
        f"--file={arquivo}", params["dbname"],
    ]  # fmt: skip
    subprocess.run(comando, check=True, env=ambiente_pg(params), capture_output=True, timeout=600)


def executar_backup() -> str:
    destino = settings.BACKUP_DIR
    if not destino:
        return "ignorado: BACKUP_DIR não configurado"
    if connection.vendor != "postgresql":
        return f"ignorado: banco {connection.vendor} (backup só para PostgreSQL)"

    pasta = Path(destino)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"renove_{relogio.agora():%Y%m%d_%H%M%S}.dump"
    gerar_dump(parametros_conexao(), arquivo)

    removidos = _aplicar_retencao(pasta)
    return f"backup {arquivo.name} ({arquivo.stat().st_size} bytes); {removidos} antigo(s) removido(s)"


def _aplicar_retencao(pasta: Path) -> int:
    limite = time.time() - settings.BACKUP_RETENCAO_DIAS * 86400
    removidos = 0
    for arquivo in pasta.glob("renove_*.dump"):
        if arquivo.stat().st_mtime < limite:
            arquivo.unlink()
            removidos += 1
    return removidos
