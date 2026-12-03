"""Base dos testes ponta a ponta (seção 15.1): um navegador de verdade contra um servidor de verdade.

Como rodar:
    pip install -r requirements-e2e.txt
    python -m playwright install chromium
    pytest -m e2e

Sem o Playwright instalado, estes testes são PULADOS (a suíte normal não depende de navegador).

- A tela é a de um celular de 360 px (RNF-03): cada teste também confere que não há rolagem horizontal.
- O relógio do servidor fica congelado em segunda, 02/11/2026 10:00 (o mesmo dos outros testes). O relógio do
  navegador é o real e é ignorado pelas telas (RN-27), então os testes não dependem do dia em que rodam.
- E2E_FOTOS=<pasta> grava uma imagem de cada passo (serve para o manual e para a apresentação).
"""

import os
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright não instalado (pip install -r requirements-e2e.txt)")

# O Playwright síncrono mantém um laço de eventos na thread do teste, e o Django recusa usar o banco
# "de dentro de código assíncrono". Aqui é seguro: o teste só usa o banco entre uma ação e outra do navegador.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

from core import relogio  # noqa: E402
from tests.conftest import SENHA  # noqa: E402
from tests.utilagenda import AGORA  # noqa: E402

CELULAR = {"width": 360, "height": 740}


@pytest.fixture(scope="session")
def navegador():
    with sync_api.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except sync_api.Error as erro:  # navegador não baixado
            pytest.skip(f"Chromium do Playwright indisponível (python -m playwright install chromium): {erro}")
        yield navegador
        navegador.close()


@pytest.fixture
def site(live_server, transactional_db):
    """Servidor no ar, com a carga inicial e o relógio congelado. Devolve a URL base."""
    from django.core.management import call_command

    call_command("carga_inicial", verbosity=0)
    relogio.fixar(AGORA)  # o conftest geral libera o relógio ao fim de cada teste
    return live_server.url


@pytest.fixture
def abrir(navegador, site):
    """Fábrica de "aparelhos": cada chamada é um celular separado (cookies próprios), como cliente e Ana."""
    contextos = []

    def nova_pagina():
        contexto = navegador.new_context(viewport=CELULAR, locale="pt-BR", base_url=site, is_mobile=True, has_touch=True)
        contexto.set_default_timeout(10_000)
        contextos.append(contexto)
        pagina = contexto.new_page()
        pagina.erros_js = []
        pagina.on("pageerror", lambda erro: pagina.erros_js.append(str(erro)))
        return pagina

    yield nova_pagina
    for contexto in contextos:
        for pagina in contexto.pages:
            assert pagina.erros_js == [], f"Erro de JavaScript em {pagina.url}: {pagina.erros_js}"
        contexto.close()


@pytest.fixture
def entrar_como_ana(abrir, ana):
    """Abre um aparelho e faz o login da Ana pela tela (T06)."""

    def entrar():
        pagina = abrir()
        pagina.goto("/entrar/")
        pagina.fill("#email", ana.email)
        pagina.fill("#senha", SENHA)
        pagina.click("button[type=submit]")
        pagina.wait_for_url("**/painel/")
        return pagina

    return entrar


_contador_fotos = {"n": 0}


def conferir_tela(pagina, nome: str) -> None:
    """RNF-03 / CT-36: sem rolagem horizontal em 360 px. Com E2E_FOTOS, grava a imagem do passo."""
    largura_conteudo = pagina.evaluate("document.documentElement.scrollWidth")
    assert largura_conteudo <= CELULAR["width"], f"{nome}: rolagem horizontal ({largura_conteudo} px em {CELULAR['width']} px)"
    pasta = os.environ.get("E2E_FOTOS")
    if pasta:
        _contador_fotos["n"] += 1
        Path(pasta).mkdir(parents=True, exist_ok=True)
        pagina.screenshot(path=str(Path(pasta) / f"{_contador_fotos['n']:02d}-{nome}.png"), full_page=True)
