"""Tela T08 (Pedidos pendentes), contador no menu e mensagens do WhatsApp (Frente 4: RF-10, RF-19, US-04).

"Agora" fixo: segunda-feira, 02/11/2026, 10:00 (tests/utilagenda.py).
"""

from urllib.parse import parse_qs, urlparse

import pytest

from agenda.models import Origem
from agenda.servicos import reservar
from painel import whatsapp
from tests.utilagenda import quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]


def pedido(cliente, servicos, dias=3, hhmm="14:00", chave="drenagem"):
    return reservar(cliente=cliente, servico=servicos[chave], inicio=quando(dias, hhmm), origem=Origem.SITE)


def texto_do_link(link: str) -> tuple[str, str]:
    """'https://wa.me/5534...?text=Ol%C3%A1...' -> ('5534...', 'Olá...')."""
    url = urlparse(link)
    assert url.netloc == "wa.me"
    return url.path.strip("/"), parse_qs(url.query)["text"][0]


# ---- Páginas ------------------------------------------------------------------------------------------------


def test_pagina_de_pedidos_exige_login(client):
    resposta = client.get("/painel/pedidos/")
    assert resposta.status_code == 302 and resposta["Location"] == "/entrar/"


def test_pagina_de_pedidos_abre_para_a_ana(client, ana):
    client.force_login(ana)
    resposta = client.get("/painel/pedidos/")
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert 'id="lista"' in html and "js/painel_pedidos.js" in html


@pytest.mark.parametrize("rota", ["/painel/", "/painel/pedidos/", "/painel/configuracao/"])
def test_contador_de_pendentes_aparece_em_todas_as_telas_da_ana(client, ana, rota):
    client.force_login(ana)
    html = client.get(rota).content.decode()
    assert 'id="contador-pendentes"' in html
    assert "js/painel_contador.js" in html
    assert 'href="/painel/pedidos/"' in html


def test_pagina_publica_nao_tem_o_menu_da_ana(client):
    html = client.get("/").content.decode()
    assert "contador-pendentes" not in html and "painel_contador.js" not in html


# ---- Dados para a tela ------------------------------------------------------------------------------------------


def test_lista_traz_prazo_em_minutos_pelo_relogio_do_servidor(api_ana, cliente, servicos):
    pedido(cliente, servicos, 0, "15:00")  # expira hoje 13:00; agora 10:00 ⇒ 180 min
    item = api_ana.get("/api/solicitacoes").json()[0]
    assert item["expira_em_minutos"] == 180


def test_lista_traz_link_do_whatsapp_da_cliente_sem_mensagem(api_ana, novo_cliente, servicos):
    c = novo_cliente("Paula Rocha")
    pedido(c, servicos)
    link = api_ana.get("/api/solicitacoes").json()[0]["whatsapp"]
    assert link == f"https://wa.me/{c.celular.lstrip('+')}"


def test_aprovar_devolve_link_com_a_mensagem_de_confirmacao(api_ana, novo_cliente, servicos):
    c = novo_cliente("Mariana Costa")
    ag = pedido(c, servicos, 3, "14:00")  # quinta, 05/11

    r = api_ana.post(f"/api/solicitacoes/{ag.pk}/aprovacao", {"versao": ag.versao}, format="json").json()

    numero, texto = texto_do_link(r["avisar_cliente"])
    assert numero == c.celular.lstrip("+")
    # Seção 11.5: confirmação + link da Minha área (a cliente desta fixture ainda não tinha link)
    assert texto.startswith("Olá, Mariana! Seu horário está confirmado: Drenagem Linfática, qui 05/11 às 14:00. "
                            "Acompanhe ou cancele (até 24 h antes): http://testserver/area/")


def test_recusar_devolve_link_com_a_mensagem_de_recusa_e_o_site(api_ana, novo_cliente, servicos):
    ag = pedido(novo_cliente("Mariana Costa"), servicos, 3, "14:00")

    r = api_ana.post(
        f"/api/solicitacoes/{ag.pk}/recusa", {"versao": ag.versao, "motivo": "Curso"}, format="json"
    ).json()

    _, texto = texto_do_link(r["avisar_cliente"])
    assert (
        texto
        == "Olá, Mariana! Infelizmente não consigo atender qui 05/11 às 14:00. Que tal outro horário? http://testserver/"
    )
    assert "Curso" not in texto  # o motivo é interno: não vai para a cliente


# ---- Textos do WhatsApp (seção 11.5) -----------------------------------------------------------------------------


def test_mensagem_de_lembrete(novo_cliente, servicos):
    ag = reservar(
        cliente=novo_cliente("Carla Teixeira"),
        servico=servicos["relaxante"],
        inicio=quando(4, "14:00"),
        origem=Origem.PAINEL,
    )  # sexta, 06/11
    assert (
        whatsapp.mensagem_lembrete(ag)
        == "Olá, Carla! Lembrando sua sessão amanhã, sex 06/11 às 14:00. Até lá!"
    )


def test_mensagem_de_aprovacao_com_link_da_minha_area(novo_cliente, servicos):
    ag = pedido(novo_cliente("Mariana Costa"), servicos)
    texto = whatsapp.mensagem_aprovacao(ag, "https://renove.test/area/abc")
    assert texto.endswith(
        "qui 05/11 às 14:00. Acompanhe ou cancele (até 24 h antes): https://renove.test/area/abc"
    )


def test_dia_da_semana_e_hora_usam_o_fuso_do_negocio(novo_cliente, servicos):
    """Sábado 07/11 às 08:00 em São Paulo é 11:00 UTC: a mensagem nunca pode mostrar a hora UTC."""
    ag = pedido(novo_cliente(), servicos, 5, "08:00")
    assert whatsapp.quando(ag) == "sáb 07/11 às 08:00"


def test_saudacao_sem_nome_nao_quebra(novo_cliente, servicos):
    ag = pedido(novo_cliente("   "), servicos)
    assert whatsapp.mensagem_lembrete(ag).startswith("Olá! Lembrando")
