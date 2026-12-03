"""Filtro de log que mascara o token da Minha área (RNF-09: "nunca registrado em log")."""

import logging
import re

# /api/publico/area/<token>/...  ->  /api/publico/area/***/...
_TOKEN_NA_URL = re.compile(r"(/area/)[^/\s?#'\"]+")
# /agenda/<token>.ics (feed do Google Agenda, RF-21) também é segredo
_TOKEN_DO_FEED = re.compile(r"(/agenda/)[^/\s?#'\"]+(\.ics)")


def mascarar(texto: str) -> str:
    return _TOKEN_DO_FEED.sub(r"\1***\2", _TOKEN_NA_URL.sub(r"\1***", texto))


class MascararTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Formata a mensagem já com os argumentos (o caminho costuma vir em record.args)
        # e troca por uma versão mascarada.
        record.msg = mascarar(record.getMessage())
        record.args = ()
        return True
