"""Funções de cliente usadas pelas outras frentes (contrato da seção 3 da visão geral).

    localizar_ou_criar_por_celular(...)  Frente 3 (pedido do site) e Frente 4 (agendar direto) — RN-09
    novo_token_area(cliente)             gera o link da Minha área; invalida o anterior (D-02, RN-25)
    cliente_pelo_token(token)            abre a Minha área; None se o token não vale (CT-18)

A Frente 5 é a dona deste app: pode acrescentar CRUD, ficha e anonimização sem mudar estas assinaturas.

Token da Minha área (RNF-09/RNF-10): >= 128 bits de um gerador criptográfico; só o SHA-256 vai para o banco.
O token em claro existe apenas na resposta que entrega o link: nunca em log, nunca no banco.
"""

import hashlib
import secrets
from dataclasses import dataclass

from django.db import IntegrityError, transaction

from .models import Cliente

BYTES_TOKEN = 32  # 256 bits (a especificação pede >= 128)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def gerar_token() -> str:
    return secrets.token_urlsafe(BYTES_TOKEN)


def definir_token_area(cliente: Cliente, token: str) -> None:
    """Grava o hash de `token` como o link vigente (o anterior deixa de valer)."""
    cliente.token_area_hash = hash_token(token)
    cliente.save(update_fields=["token_area_hash"])


def novo_token_area(cliente: Cliente) -> str:
    """Gera um link novo da Minha área e devolve o token EM CLARO (mostre uma vez e descarte)."""
    token = gerar_token()
    definir_token_area(cliente, token)
    return token


def cliente_pelo_token(token: str) -> Cliente | None:
    """Cliente dona do token, ou None. Token vazio, adulterado ou de cliente anonimizada ⇒ None (RN-25)."""
    if not token or len(token) > 200:
        return None
    return Cliente.objects.filter(
        token_area_hash=hash_token(token), ativo=True, anonimizado_em__isnull=True
    ).first()


@dataclass
class ClienteLocalizada:
    cliente: Cliente
    criada: bool
    nome_divergente: bool  # UC02 A5: o celular já existia com outro nome


def _mesmo_nome(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def localizar_ou_criar_por_celular(*, nome: str, celular: str, email: str = "") -> ClienteLocalizada:
    """RN-09: o celular (E.164, já normalizado) identifica a cliente.

    Celular novo ⇒ cria a cliente. Celular existente ⇒ devolve a existente SEM alterar nada dela (nem nome,
    nem e-mail): quem digitou pode não ser ela, e nenhum dado dela pode ser revelado (CT-11).
    Seguro contra dois pedidos simultâneos do mesmo celular novo (a restrição única decide).
    """
    nome = " ".join(nome.split())
    existente = Cliente.objects.filter(celular=celular).first()
    if existente is None:
        try:
            with transaction.atomic():  # savepoint: a corrida perdida não quebra a transação de fora
                return ClienteLocalizada(
                    Cliente.objects.create(nome=nome, celular=celular, email=email), True, False
                )
        except IntegrityError:
            existente = Cliente.objects.get(celular=celular)
    return ClienteLocalizada(existente, False, not _mesmo_nome(existente.nome, nome))


def link_area_para_aviso(cliente: Cliente, request) -> str:
    """Link da Minha área para a mensagem de confirmação (US-06, seção 11.5).

    Só gera quando a cliente AINDA NÃO tem link (ex.: cadastrada pela Ana). Quem já tem (pedido pelo site) recebeu o
    link na confirmação do pedido; gerar outro aqui desligaria o dela sem aviso. Devolve "" nesse caso.
    """
    if cliente.token_area_hash:
        return ""
    return request.build_absolute_uri(f"/area/{novo_token_area(cliente)}/")
