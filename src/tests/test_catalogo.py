"""Serviços e planos (RF-23, UC13, RN-21)."""

import pytest

from catalogo.models import PlanoCombo, Servico

pytestmark = pytest.mark.django_db

NOVO_SERVICO = {"nome": "Massagem com Pedras", "duracao_min": 45, "preco_avulso_centavos": 10000, "aceita_combo": True}


def test_api_exige_a_ana(api):
    resposta = api.get("/api/servicos")
    assert resposta.status_code == 401
    assert resposta.json()["codigo"] == "NAO_AUTENTICADO"
    assert api.get("/api/planos").status_code == 401
    assert api.post("/api/servicos", NOVO_SERVICO, format="json").status_code == 401


def test_criar_e_listar_servico(api_ana):
    criado = api_ana.post("/api/servicos", NOVO_SERVICO, format="json")
    assert criado.status_code == 201
    assert criado.json()["ativo"] is True
    listagem = api_ana.get("/api/servicos").json()
    assert [s["nome"] for s in listagem] == ["Massagem com Pedras"]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("duracao_min", 20), ("duracao_min", 181), ("nome", "A"), ("preco_avulso_centavos", -1)],
)
def test_servico_invalido_retorna_422(api_ana, campo, valor):
    resposta = api_ana.post("/api/servicos", {**NOVO_SERVICO, campo: valor}, format="json")
    assert resposta.status_code == 422
    corpo = resposta.json()
    assert corpo["codigo"] == "VALIDACAO"
    assert campo in corpo["detalhes"]["campos"]


def test_alterar_preco_so_vale_para_o_futuro(api_ana, carga):
    """A cópia do preço no agendamento é da Frente 2; aqui garantimos que editar o catálogo
    altera apenas o serviço (CT-31 depende disso)."""
    drenagem = Servico.objects.get(nome="Drenagem Linfática")
    resposta = api_ana.put(
        f"/api/servicos/{drenagem.id}",
        {**NOVO_SERVICO, "nome": drenagem.nome, "duracao_min": 60, "preco_avulso_centavos": 10000},
        format="json",
    )
    assert resposta.status_code == 200
    drenagem.refresh_from_db()
    assert drenagem.preco_avulso_centavos == 10000
    assert Servico.objects.get(nome="Massagem Relaxante").preco_avulso_centavos == 9000


def test_desativar_preserva_o_registro_e_filtra(api_ana, carga):
    renascer = Servico.objects.get(nome="Renascer")
    assert api_ana.patch(f"/api/servicos/{renascer.id}", {"ativo": False}, format="json").status_code == 200
    assert Servico.objects.filter(pk=renascer.pk).exists()
    ativos = {s["nome"] for s in api_ana.get("/api/servicos?ativo=true").json()}
    inativos = {s["nome"] for s in api_ana.get("/api/servicos?ativo=false").json()}
    assert "Renascer" not in ativos and inativos == {"Renascer"}


def test_nao_existe_exclusao(api_ana, carga):
    servico = Servico.objects.first()
    resposta = api_ana.delete(f"/api/servicos/{servico.id}")
    assert resposta.status_code == 405
    assert resposta.json()["codigo"] == "METODO_NAO_PERMITIDO"
    assert Servico.objects.filter(pk=servico.pk).exists()


def test_planos_crud_e_validacao(api_ana):
    plano = {"nome": "Combo Trimestral", "quantidade_sessoes": 10, "validade_dias": 120, "preco_centavos": 65000}
    criado = api_ana.post("/api/planos", plano, format="json")
    assert criado.status_code == 201
    assert api_ana.post("/api/planos", {**plano, "quantidade_sessoes": 1}, format="json").status_code == 422
    assert api_ana.post("/api/planos", {**plano, "quantidade_sessoes": 21}, format="json").status_code == 422
    assert api_ana.post("/api/planos", {**plano, "validade_dias": 0}, format="json").status_code == 422
    alterado = api_ana.patch(f"/api/planos/{criado.json()['id']}", {"validade_dias": 90}, format="json")
    assert alterado.json()["validade_dias"] == 90
    assert PlanoCombo.objects.count() == 1


def test_valores_monetarios_saem_em_centavos_inteiros(api_ana, carga):
    servicos = api_ana.get("/api/servicos").json()
    assert all(isinstance(s["preco_avulso_centavos"], int) for s in servicos)
