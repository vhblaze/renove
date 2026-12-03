"""Gestão (Frente 6): despesas (RF-29), indicadores (RF-30, US-12), lembretes (RF-19), anonimização (RF-31, CT-34)
e exportação CSV e PDF (RF-32). "Agora" = segunda 02/11/2026 10:00."""

from datetime import date, datetime, timedelta

import pytest

from agenda.models import Agendamento, Origem, StatusAgendamento
from agenda.servicos import reservar
from agenda.transicoes import transicionar
from catalogo.models import PlanoCombo
from clientes import servicos as clientes
from clientes.models import Cliente
from combos.models import Venda
from combos.servicos import registrar_venda
from core import relogio
from gestao.anonimizacao import NOME_ANONIMO, aplicar_retencao
from gestao.models import Despesa
from tests.utilagenda import AGORA, FUSO, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]
S = StatusAgendamento


def realizado(cliente, servico, inicio):
    """Cria um atendimento REALIZADO em `inicio` (o relógio é congelado antes e depois)."""
    with relogio.congelado(inicio - timedelta(hours=1)):
        ag = reservar(cliente=cliente, servico=servico, inicio=inicio, origem=Origem.PAINEL)
    with relogio.congelado(inicio + timedelta(hours=1)):
        transicionar(ag.pk, S.REALIZADO, autor="ANA")
    return ag


# ---- Despesas -------------------------------------------------------------------------------------------


def test_despesas_crud_e_categorias_sugeridas(api_ana):
    corpo = {"descricao": "Óleo de massagem", "categoria": "  materiais ", "valor_centavos": 4590, "data": "2026-11-02"}
    criada = api_ana.post("/api/despesas", corpo, format="json")
    assert criada.status_code == 201 and criada.json()["categoria"] == "Materiais"
    pk = criada.json()["id"]
    assert api_ana.put(f"/api/despesas/{pk}", {**corpo, "valor_centavos": 5000}, format="json").json()["valor_centavos"] == 5000
    assert api_ana.get("/api/despesas/categorias").json() == ["Materiais"]
    assert [d["id"] for d in api_ana.get("/api/despesas?de=2026-11-01&ate=2026-11-30").json()] == [pk]
    assert api_ana.delete(f"/api/despesas/{pk}").status_code == 204
    assert not Despesa.objects.exists()


def test_despesa_sem_valor_e_recusada(api_ana):
    resposta = api_ana.post("/api/despesas", {"descricao": "x x", "categoria": "Aluguel", "valor_centavos": 0, "data": "2026-11-02"},
                            format="json")
    assert resposta.status_code == 422


# ---- Indicadores (US-12) --------------------------------------------------------------------------------


def test_indicadores_do_mes(api_ana, novo_cliente, servicos, carga):
    antiga, nova = novo_cliente("Antiga Cliente"), novo_cliente("Nova Cliente")
    realizado(antiga, servicos["drenagem"], datetime(2026, 10, 1, 9, 0, tzinfo=FUSO))  # antes do período
    realizado(antiga, servicos["drenagem"], datetime(2026, 11, 2, 8, 0, tzinfo=FUSO))
    realizado(nova, servicos["relaxante"], datetime(2026, 11, 2, 9, 30, tzinfo=FUSO))
    with relogio.congelado(datetime(2026, 11, 1, 9, 0, tzinfo=FUSO)):
        falta = reservar(cliente=nova, servico=servicos["drenagem"], inicio=datetime(2026, 11, 2, 11, 0, tzinfo=FUSO), origem=Origem.PAINEL)
    with relogio.congelado(datetime(2026, 11, 2, 12, 30, tzinfo=FUSO)):
        transicionar(falta.pk, S.NAO_COMPARECEU, autor="ANA")
    registrar_venda(cliente=nova, tipo="SESSAO_AVULSA", forma_pagamento="PIX", servico=servicos["relaxante"])
    registrar_venda(cliente=antiga, tipo="COMBO", forma_pagamento="PIX", plano=PlanoCombo.objects.get(nome="Combo Mensal"),
                    valor_cobrado_centavos=30000, motivo_desconto="Promoção")
    estornada = registrar_venda(cliente=nova, tipo="SESSAO_AVULSA", forma_pagamento="PIX", servico=servicos["renascer"])
    Venda.objects.filter(pk=estornada.pk).update(estornada_em=AGORA)
    Despesa.objects.create(descricao="Aluguel", categoria="Sala", valor_centavos=50000, data=date(2026, 11, 2))

    d = api_ana.get("/api/indicadores?de=2026-11-01&ate=2026-11-30").json()
    assert d["sem_dados"] is False
    assert d["clientes"] == {"atendidas": 2, "novas": 1, "recorrentes": 1}
    assert d["atendimentos"] == {"realizados": 2, "faltas": 1, "cancelados": 0}
    assert d["receita_centavos"] == 9000 + 30000  # estornada não conta
    assert d["receita_por_servico"] == [{"nome": "Massagem Relaxante (avulsa)", "total_centavos": 9000, "quantidade": 1}]
    assert d["receita_por_plano"] == [{"nome": "Combo Mensal", "total_centavos": 30000, "quantidade": 1}]
    assert (d["despesas_centavos"], d["saldo_centavos"]) == (50000, -11000)


def test_mes_sem_lancamentos_mostra_zero_e_sem_dados(api_ana):
    d = api_ana.get("/api/indicadores?de=2026-01-01&ate=2026-01-31").json()
    assert d["sem_dados"] is True and d["receita_centavos"] == 0 and d["clientes"]["atendidas"] == 0


def test_sem_retorno_ha_mais_de_60_dias_com_whatsapp(api_ana, novo_cliente, servicos, carga):
    sumida, voltou, marcada = novo_cliente("Sumida"), novo_cliente("Voltou"), novo_cliente("Marcada")
    for hora, c in ((9, sumida), (11, voltou), (14, marcada)):
        realizado(c, servicos["drenagem"], datetime(2026, 8, 3, hora, 0, tzinfo=FUSO))
    realizado(voltou, servicos["drenagem"], datetime(2026, 10, 20, 9, 0, tzinfo=FUSO))
    reservar(cliente=marcada, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    lista = api_ana.get("/api/indicadores?de=2026-11-01&ate=2026-11-30").json()["sem_retorno"]
    assert [c["nome"] for c in lista] == ["Sumida"]
    assert lista[0]["dias"] == 91 and lista[0]["whatsapp"].startswith("https://wa.me/55")


# ---- Lembretes (RF-19) ----------------------------------------------------------------------------------


def test_lembretes_de_amanha_com_mensagem_pronta(api_ana, cliente, servicos):
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(1, "14:00"), origem=Origem.PAINEL)
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(2, "14:00"), origem=Origem.PAINEL)  # depois de amanhã
    r = api_ana.get("/api/lembretes").json()
    assert r["dia"] == "2026-11-03" and len(r["lembretes"]) == 1
    assert "amanh%C3%A3" in r["lembretes"][0]["whatsapp"]


# ---- Anonimização (CT-34) -------------------------------------------------------------------------------


def test_ct34_anonimizar_mantem_atendimentos_sem_identificacao(api, api_ana, novo_cliente, servicos):
    carla = novo_cliente("Carla Souza")
    carla.email = "carla@exemplo.com"
    carla.save()
    token = clientes.novo_token_area(carla)
    ag = realizado(carla, servicos["drenagem"], datetime(2026, 10, 20, 9, 0, tzinfo=FUSO))
    Agendamento.objects.filter(pk=ag.pk).update(observacao="Nome informado no pedido: Carla S.")

    assert api_ana.post(f"/api/clientes/{carla.id}/anonimizacao", {}, format="json").status_code == 422
    resposta = api_ana.post(f"/api/clientes/{carla.id}/anonimizacao", {"confirmar": True}, format="json")
    assert resposta.status_code == 200
    carla.refresh_from_db()
    assert carla.nome == NOME_ANONIMO and carla.email == "" and "3" not in carla.celular[:5]
    assert carla.token_area_hash is None and carla.ativo is False
    ag.refresh_from_db()
    assert ag.status == S.REALIZADO and ag.observacao == ""
    assert api.get(f"/api/publico/area/{token}").status_code == 404
    assert api_ana.get(f"/api/clientes/{carla.id}").status_code == 404
    repetida = api_ana.post(f"/api/clientes/{carla.id}/anonimizacao", {"confirmar": True}, format="json")
    assert repetida.json()["codigo"] == "JA_ANONIMIZADA"


def test_nao_anonimiza_com_horario_futuro(api_ana, cliente, servicos):
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    resposta = api_ana.post(f"/api/clientes/{cliente.id}/anonimizacao", {"confirmar": True}, format="json")
    assert resposta.json()["codigo"] == "TEM_HORARIO_FUTURO"


def test_rotina_de_retencao_anonimiza_so_quem_passou_de_24_meses(novo_cliente, servicos):
    velha, recente = novo_cliente("Velha"), novo_cliente("Recente")
    Cliente.objects.filter(pk__in=[velha.pk, recente.pk]).update(criado_em=AGORA - timedelta(days=800))
    realizado(recente, servicos["drenagem"], datetime(2026, 10, 1, 9, 0, tzinfo=FUSO))
    assert aplicar_retencao() == 1 and aplicar_retencao() == 0  # idempotente
    velha.refresh_from_db()
    recente.refresh_from_db()
    assert velha.anonimizado_em is not None and recente.anonimizado_em is None


# ---- Exportação e permissões --------------------------------------------------------------------------------


def test_exportacao_csv_em_formato_brasileiro(api_ana, cliente, servicos):
    registrar_venda(cliente=cliente, tipo="SESSAO_AVULSA", forma_pagamento="PIX", servico=servicos["drenagem"])
    resposta = api_ana.get("/api/exportacoes/vendas.csv?de=2026-11-01&ate=2026-11-30")
    assert resposta.status_code == 200 and resposta["Content-Type"].startswith("text/csv")
    texto = resposta.content.decode("utf-8-sig")
    assert "02/11/2026;Mariana Costa;Drenagem Linfática (avulsa);90,00;90,00" in texto
    assert api_ana.get("/api/exportacoes/senhas.csv?de=2026-11-01&ate=2026-11-30").status_code == 404


@pytest.mark.parametrize("url", ["/api/despesas?de=2026-11-01&ate=2026-11-30", "/api/indicadores?de=2026-11-01&ate=2026-11-30",
                                 "/api/lembretes", "/api/exportacoes/vendas.csv?de=2026-11-01&ate=2026-11-30",
                                 "/api/exportacoes/vendas.pdf?de=2026-11-01&ate=2026-11-30"])
def test_gestao_exige_a_ana(api, url):
    assert api.get(url).status_code in (401, 403)


def test_pagina_de_gestao(client, ana):
    assert client.get("/painel/gestao/")["Location"] == "/entrar/"
    client.force_login(ana)
    html = client.get("/painel/gestao/").content.decode()
    assert "js/painel_gestao.js" in html and 'href="/painel/gestao/"' in html
