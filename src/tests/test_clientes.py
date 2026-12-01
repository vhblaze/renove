"""Clientes no painel (Frente 5: RF-22, US-10) e o saldo de combos na Minha área (RF-07, US-03)."""

from datetime import date

import pytest

from catalogo.models import PlanoCombo
from clientes import servicos
from combos.models import TipoVenda
from combos.servicos import registrar_venda

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]


def criar(api_ana, **dados):
    return api_ana.post("/api/clientes", {"nome": "Carla Souza", "celular": "(34) 98888-0000", **dados}, format="json")


def test_cadastro_normaliza_o_celular(api_ana):
    resposta = criar(api_ana, email="carla@exemplo.com")
    assert resposta.status_code == 201
    assert resposta.json()["celular"] == "+5534988880000" and resposta.json()["ativo"] is True


def test_celular_existente_avisa_e_aponta_a_ficha(api_ana):
    primeira = criar(api_ana).json()
    resposta = criar(api_ana, nome="Outra Pessoa")
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "CELULAR_EXISTENTE"
    assert resposta.json()["detalhes"]["id"] == primeira["id"]


def test_busca_por_nome_ou_celular_e_por_situacao(api_ana, novo_cliente):
    novo_cliente("Mariana Costa")
    inativa = novo_cliente("Beatriz Lima")
    inativa.ativo = False
    inativa.save()
    assert [c["nome"] for c in api_ana.get("/api/clientes?q=mari").json()] == ["Mariana Costa"]
    assert [c["nome"] for c in api_ana.get("/api/clientes?q=0001").json()] == ["Mariana Costa"]
    assert [c["nome"] for c in api_ana.get("/api/clientes").json()] == ["Mariana Costa"]
    assert [c["nome"] for c in api_ana.get("/api/clientes?situacao=inativas").json()] == ["Beatriz Lima"]


def test_editar_e_inativar_sem_excluir(api_ana, cliente):
    url = f"/api/clientes/{cliente.id}"
    resposta = api_ana.put(url, {"nome": "Mariana C.", "celular": cliente.celular, "ativo": False}, format="json")
    assert resposta.status_code == 200 and resposta.json()["ativo"] is False
    assert api_ana.delete(url).status_code == 405  # US-10: só inativa


def test_editar_para_celular_de_outra_e_recusado(api_ana, novo_cliente):
    a, b = novo_cliente("A Cliente"), novo_cliente("B Cliente")
    resposta = api_ana.put(f"/api/clientes/{a.id}", {"nome": a.nome, "celular": b.celular}, format="json")
    assert resposta.json()["codigo"] == "CELULAR_EXISTENTE"


def test_ficha_traz_historico_combos_e_vendas(api_ana, cliente, carga):
    registrar_venda(cliente=cliente, tipo=TipoVenda.COMBO, forma_pagamento="PIX",
                    plano=PlanoCombo.objects.get(nome="Combo Mensal"), sessoes_ja_usadas=1)
    ficha = api_ana.get(f"/api/clientes/{cliente.id}").json()
    assert ficha["combos"][0]["usadas"] == 1 and len(ficha["combos"][0]["movimentos"]) == 1
    assert ficha["vendas"][0]["descricao"] == "Combo Mensal"
    assert ficha["agendamentos"] == []


def test_novo_link_invalida_o_anterior(api, api_ana, cliente):
    antigo = servicos.novo_token_area(cliente)
    resposta = api_ana.post(f"/api/clientes/{cliente.id}/novo-link").json()
    novo = resposta["link"].rstrip("/").split("/")[-1]
    assert resposta["avisar_cliente"].startswith("https://wa.me/55")
    assert api.get(f"/api/publico/area/{antigo}").status_code == 404
    assert api.get(f"/api/publico/area/{novo}").status_code == 200


def test_rotas_de_clientes_exigem_a_ana(api, cliente):
    assert api.get("/api/clientes").status_code in (401, 403)
    assert api.get(f"/api/clientes/{cliente.id}").status_code in (401, 403)


def test_minha_area_mostra_saldo_e_validade_dos_combos(api, cliente, carga):
    mensal = PlanoCombo.objects.get(nome="Combo Mensal")
    registrar_venda(cliente=cliente, tipo=TipoVenda.COMBO, forma_pagamento="PIX", plano=mensal, sessoes_ja_usadas=2)
    vencido = registrar_venda(cliente=cliente, tipo=TipoVenda.COMBO, forma_pagamento="PIX",
                              plano=PlanoCombo.objects.get(nome="Combo Quinzenal"), vendida_em=date(2026, 9, 20))
    token = servicos.novo_token_area(cliente)
    combos = api.get(f"/api/publico/area/{token}").json()["combos"]
    assert [(c["nome"], c["status"]) for c in combos] == [("Combo Quinzenal", "VENCIDO"), ("Combo Mensal", "ATIVO")]
    mensal_area = combos[1]
    assert (mensal_area["total"], mensal_area["usadas"], mensal_area["agendadas"], mensal_area["disponiveis"]) == (5, 2, 0, 3)
    assert "id" not in mensal_area
    assert vencido.combo.status == "VENCIDO"


# ---- Páginas -----------------------------------------------------------------------------------------------


def test_paginas_de_clientes_exigem_a_ana(client, cliente):
    assert client.get("/painel/clientes/")["Location"] == "/entrar/"
    assert client.get(f"/painel/clientes/{cliente.id}/")["Location"] == "/entrar/"


def test_paginas_de_clientes_tem_menu_e_scripts(client, ana, cliente):
    client.force_login(ana)
    lista = client.get("/painel/clientes/").content.decode()
    ficha = client.get(f"/painel/clientes/{cliente.id}/").content.decode()
    assert 'id="contador-pendentes"' in lista and "js/painel_clientes.js" in lista
    assert "js/painel_ficha.js" in ficha and 'href="/painel/clientes/"' in ficha
