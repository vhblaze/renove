"""Backup diário do banco com retenção de 7 dias (RNF-16).

Usa `pg_dump` (precisa estar instalado no ambiente que roda a rotina). O destino
(`BACKUP_DIR`) precisa ser um disco PERSISTENTE ou sincronizado para fora — em muitas
hospedagens gratuitas o disco do servidor é efêmero; nesse caso prefira o backup
gerenciado do próprio provedor do banco e deixe BACKUP_DIR vazio.
"""

import os
import subprocess
import time
from pathlib import Path

from django.conf import settings
from django.db import connection

from . import relogio


def executar_backup() -> str:
    destino = settings.BACKUP_DIR
    if not destino:
        return "ignorado: BACKUP_DIR não configurado"
    if connection.vendor != "postgresql":
        return f"ignorado: banco {connection.vendor} (backup só para PostgreSQL)"

    pasta = Path(destino)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"renove_{relogio.agora():%Y%m%d_%H%M%S}.dump"

    cfg = connection.settings_dict
    ambiente = {**os.environ, "PGPASSWORD": cfg.get("PASSWORD") or ""}
    comando = [
        "pg_dump",
        "--format=custom",
        "--no-owner",
        f"--host={cfg.get('HOST') or 'localhost'}",
        f"--port={cfg.get('PORT') or 5432}",
        f"--username={cfg.get('USER')}",
        f"--file={arquivo}",
        cfg["NAME"],
    ]
    subprocess.run(comando, check=True, env=ambiente, capture_output=True, timeout=600)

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
