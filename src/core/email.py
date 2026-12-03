"""Envio de e-mail transacional isolado numa interface (seção 13.1): trocar de provedor não mexe nas regras.

Provedor escolhido por variável de ambiente EMAIL_PROVEDOR:
    console  (padrão) só registra no log; serve para desenvolvimento e enquanto não houver conta
    smtp     backend SMTP do Django (EMAIL_HOST etc.); NÃO funciona no Render Free, que bloqueia SMTP
    brevo    API HTTPS da Brevo (plano gratuito); exige EMAIL_API_KEY
    resend   API HTTPS da Resend (plano gratuito); exige EMAIL_API_KEY
EMAIL_REMETENTE: endereço "de" (precisa estar verificado no provedor).

Regra de ouro: falha de e-mail NUNCA desfaz uma operação de negócio. Quem chama usa `enviar_depois_do_commit`.
"""

import json
import logging
import urllib.request

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

log = logging.getLogger("renove.email")
TEMPO_LIMITE_S = 10


def _post_json(url: str, cabecalhos: dict, corpo: dict) -> None:
    requisicao = urllib.request.Request(
        url, data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json", **cabecalhos}, method="POST"
    )
    with urllib.request.urlopen(requisicao, timeout=TEMPO_LIMITE_S) as resposta:  # noqa: S310 - URL fixa abaixo
        resposta.read()


def enviar(para: str, assunto: str, texto: str) -> bool:
    """Envia agora. Devolve True se o provedor aceitou; nunca levanta exceção."""
    provedor = getattr(settings, "EMAIL_PROVEDOR", "console")
    remetente = getattr(settings, "EMAIL_REMETENTE", "")
    chave = getattr(settings, "EMAIL_API_KEY", "")
    try:
        if provedor == "console":
            log.info("E-mail (console) para %s: %s", para, assunto)
        elif provedor == "smtp":
            send_mail(assunto, texto, remetente, [para], fail_silently=False)
        elif provedor == "brevo":
            _post_json("https://api.brevo.com/v3/smtp/email", {"api-key": chave},
                       {"sender": {"email": remetente, "name": "Renove"}, "to": [{"email": para}],
                        "subject": assunto, "textContent": texto})
        elif provedor == "resend":
            _post_json("https://api.resend.com/emails", {"Authorization": f"Bearer {chave}"},
                       {"from": f"Renove <{remetente}>", "to": [para], "subject": assunto, "text": texto})
        else:
            log.error("EMAIL_PROVEDOR desconhecido: %s", provedor)
            return False
        return True
    except Exception:  # noqa: BLE001 - e-mail é acessório: registra e segue
        log.exception("Falha ao enviar e-mail (%s) para %s", provedor, para)
        return False


def enviar_depois_do_commit(para: str, assunto: str, texto: str) -> None:
    """Agenda o envio para depois do COMMIT: se a transação for desfeita, nada é enviado."""
    if para:
        transaction.on_commit(lambda: enviar(para, assunto, texto))
