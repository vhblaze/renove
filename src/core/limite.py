"""Limite de requisições por IP, com contador atômico no banco (funciona com vários processos)."""

import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from . import relogio
from .models import LimiteRequisicao


def ip_do_cliente(request) -> str:
    """IP usado nos limites. Atrás de proxies confiáveis, é a N-ésima entrada de X-Forwarded-For
    contada do FIM da lista (N = settings.PROXIES_CONFIAVEIS): cada proxy confiável anexa o IP de
    quem falou com ele, então o IP do cliente real fica na posição -N. Entradas à esquerda podem
    ser forjadas pelo cliente e nunca são usadas. Use GET /api/interno/ip para descobrir o N."""
    if settings.CONFIAR_X_FORWARDED_FOR:
        itens = [i.strip() for i in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if i.strip()]
        if len(itens) >= settings.PROXIES_CONFIAVEIS:
            return itens[-settings.PROXIES_CONFIAVEIS]
    return request.META.get("REMOTE_ADDR", "")


def _chave(nome_regra: str, ip: str) -> str:
    assinatura = hmac.new(settings.SECRET_KEY.encode(), ip.encode(), hashlib.sha256).hexdigest()
    return f"{nome_regra}:{assinatura[:40]}"


def consumir(nome_regra: str, ip: str, maximo: int, janela_s: int) -> tuple[bool, int]:
    """Registra uma requisição. Devolve (permitida, segundos_ate_liberar)."""
    agora = relogio.agora()
    chave = _chave(nome_regra, ip)
    with transaction.atomic():
        registro, _ = LimiteRequisicao.objects.select_for_update().get_or_create(
            chave=chave, defaults={"janela_inicio": agora, "contagem": 0}
        )
        if agora - registro.janela_inicio >= timedelta(seconds=janela_s):
            registro.janela_inicio = agora
            registro.contagem = 0
        if registro.contagem >= maximo:
            restante = janela_s - int((agora - registro.janela_inicio).total_seconds())
            return False, max(restante, 1)
        registro.contagem += 1
        registro.save(update_fields=["janela_inicio", "contagem"])
        return True, 0


def limpar_expirados(janela_maxima_s: int = 24 * 3600) -> int:
    corte = relogio.agora() - timedelta(seconds=janela_maxima_s)
    apagados, _ = LimiteRequisicao.objects.filter(janela_inicio__lt=corte).delete()
    return apagados
