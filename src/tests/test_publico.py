"""Área pública (Frente 3): catálogo, pedido idempotente, Minha área e cancelamento pela cliente.

CT-09 (idempotência), CT-10 (limite por celular), CT-11 (celular existente), CT-16/CT-17 (prazo de cancelamento),
CT-18 (token adulterado) e a privacidade da RN-25. "Agora" = segunda 02/11/2026 10:00 (tests/utilagenda.py).
"""

from datetime import timedelta

import pytest
from rest_framework.test import APIClient

from agenda.models import Agendamento, Bloqueio, Origem, StatusAgendamento
from agenda.servicos import reservar
from catalogo.models import Servico
from clientes import servicos as clientes
from clientes.models import Cliente
from configuracao.models import Configuracao
from core import relogio
from core.logs import mascarar
from publico.servicos import token_da_chave
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]
S = StatusAgendamento
URL = "/api/publico/solicitacoes"


def corpo(servicos, **extra):
    dados = {
        "servico": str(servicos["drenagem"].id),
        "inicio": quando(3, "14:00").isoformat(),  # quinta 05/11 14:00
        "nome": "Mariana Costa",
        "celular": "(34) 98888-1111",
        "email": "",
        "preferencia": "",
        "observacao": "",
        "aceite_privacidade": True,
    }
    dados.update(extra)
    return dados


def pedir(api, servicos, chave="chave-de-teste-0001", **extra):
    return api.post(URL, corpo(servicos, **extra), format="json", HTTP_IDEMPOTENCY_KEY=chave)


def token_do(resposta) -> str:
    return resposta.json()["link_area"].split("/")[2]


# ---- Catálogo (RF-01) ---------------------------------------------------------------------------------


def test_catalogo_traz_so_servicos_e_planos_ativos_e_o_calendario_do_servidor(api, servicos):
    Servico.objects.filter(nome="Renascer").update(ativo=False)
    Configuracao.objects.update(whatsapp_ana="+5534999990000")
    dados = api.get("/api/publico/catalogo").json()
    assert {s["nome"] for s in dados["servicos"]} == {"Massagem Relaxante", "Drenagem Linfática"}
    assert {p["nome"] for p in dados["planos"]} == {"Combo Quinzenal", "Combo Mensal"}
    assert dados["hoje"] == "2026-11-02" and dados["ultimo_dia"] == "2026-12-02"
    assert dados["limite_pedidos"] == 2
    assert dados["whatsapp_ana"].startswith("https://wa.me/5534999990000?text=")


# ---- Pedido (RF-03, RF-04, UC02) ------------------------------------------------------------------------


def test_pedido_cria_solicitado_com_cliente_nova_e_link_da_minha_area(api, servicos):
    resposta = pedir(api, servicos)
    assert resposta.status_code == 201, resposta.json()
    dados = resposta.json()
    ag = Agendamento.objects.get(codigo=dados["codigo"])
    assert ag.status == S.SOLICITADO and ag.origem == Origem.SITE
    assert ag.cliente.celular == "+5534988881111" and ag.cliente.nome == "Mariana Costa"
    assert dados["inicio"] == "2026-11-05T14:00:00-03:00" and dados["expira_em"]
    # Só o hash vai ao banco; o link abre a área desta cliente
    token = token_do(resposta)
    assert ag.cliente.token_area_hash == clientes.hash_token(token) != token
    assert api.get(f"/api/publico/area/{token}").status_code == 200


def test_ct09_mesma_chave_duas_vezes_gera_um_pedido_e_respostas_iguais(api, servicos):
    primeira, segunda = pedir(api, servicos), pedir(api, servicos)
    assert primeira.status_code == segunda.status_code == 201
    assert primeira.json() == segunda.json()
    assert Agendamento.objects.count() == 1


def test_mesma_chave_com_outro_conteudo_e_recusada(api, servicos):
    pedir(api, servicos)
    resposta = pedir(api, servicos, inicio=quando(3, "16:00").isoformat())
    assert resposta.status_code == 422 and resposta.json()["codigo"] == "CHAVE_REUTILIZADA"
    assert Agendamento.objects.count() == 1


def test_pedido_sem_chave_de_idempotencia_e_recusado(api, servicos):
    resposta = api.post(URL, corpo(servicos), format="json")
    assert resposta.status_code == 422 and "Idempotency-Key" in resposta.json()["detalhes"]["campos"]


def test_repeticao_depois_de_link_novo_da_ana_nao_devolve_o_link_antigo(api, servicos):
    primeira = pedir(api, servicos)
    clientes.novo_token_area(Cliente.objects.get())
    assert pedir(api, servicos).json()["link_area"] is None
    assert api.get(f"/api/publico/area/{token_do(primeira)}").status_code == 404


def test_ct10_terceiro_pedido_futuro_do_mesmo_celular_e_recusado(api, servicos):
    assert pedir(api, servicos, chave="chave-numero-um-0001").status_code == 201
    assert pedir(api, servicos, chave="chave-numero-dois-002", inicio=quando(4, "14:00").isoformat()).status_code == 201
    terceira = pedir(api, servicos, chave="chave-numero-tres-03", inicio=quando(5, "14:00").isoformat())
    assert terceira.status_code == 429 and terceira.json()["codigo"] == "LIMITE_CELULAR"


def test_ct11_celular_existente_com_outro_nome_vincula_sem_alterar_nem_revelar(api, servicos):
    carla = Cliente.objects.create(nome="Carla Souza", celular="+5534988881111", email="carla@exemplo.com")
    clientes.novo_token_area(carla)
    hash_antes = Cliente.objects.get().token_area_hash

    resposta = pedir(api, servicos, nome="Outra Pessoa", email="outra@exemplo.com")
    assert resposta.status_code == 201
    carla.refresh_from_db()
    assert Cliente.objects.count() == 1
    assert (carla.nome, carla.email, carla.token_area_hash) == ("Carla Souza", "carla@exemplo.com", hash_antes)
    ag = Agendamento.objects.get()
    assert ag.cliente == carla and "Outra Pessoa" in ag.observacao
    # Nenhum dado da Carla, e nenhum link para a área dela
    texto = resposta.content.decode()
    assert resposta.json()["link_area"] is None
    assert "Carla" not in texto and "carla@" not in texto


def test_mesmo_nome_com_outra_grafia_nao_vira_observacao(api, servicos):
    Cliente.objects.create(nome="Mariana Costa", celular="+5534988881111")
    pedir(api, servicos, nome="  mariana   COSTA ")
    assert Agendamento.objects.get().observacao == ""


def test_horario_ocupado_responde_409_e_desfaz_a_cliente_criada(api, servicos, cliente):
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    resposta = pedir(api, servicos)
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "HORARIO_OCUPADO"
    assert resposta.json()["detalhes"] == {}  # nada sobre quem ocupa (RN-25)
    assert not Cliente.objects.filter(celular="+5534988881111").exists()  # UC02 E1: desfaz tudo


def test_fora_da_antecedencia_minima_responde_422(api, servicos):
    resposta = pedir(api, servicos, inicio=quando(0, "12:00").isoformat())  # agora 10:00, mínimo 13:00
    assert resposta.status_code == 422 and resposta.json()["codigo"] == "FORA_DA_JANELA"


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("celular", "12345"), ("celular", "(34) 3333-4444"), ("nome", "A"), ("email", "nao-e-email"),
     ("aceite_privacidade", False)],
)
def test_dados_invalidos_apontam_o_campo(api, servicos, campo, valor):
    resposta = pedir(api, servicos, **{campo: valor})
    assert resposta.status_code == 422
    assert campo in resposta.json()["detalhes"]["campos"]
    assert not Agendamento.objects.exists()


def test_servico_inativo_e_recusado(api, servicos):
    Servico.objects.filter(pk=servicos["drenagem"].pk).update(ativo=False)
    resposta = pedir(api, servicos)
    assert resposta.status_code == 422 and resposta.json()["codigo"] == "SERVICO_INDISPONIVEL"


def test_pedido_exige_csrf_quando_o_navegador_tem_cookie(servicos):
    navegador = APIClient(enforce_csrf_checks=True)
    resposta = navegador.post(URL, corpo(servicos), format="json", HTTP_IDEMPOTENCY_KEY="chave-de-teste-0001")
    assert resposta.status_code == 403
    assert not Agendamento.objects.exists()


def test_token_derivado_da_chave_e_longo_e_depende_da_chave():
    assert len(token_da_chave("chave-a-000000000001")) >= 43  # 256 bits em base64url
    assert token_da_chave("chave-a-000000000001") != token_da_chave("chave-b-000000000001")


# ---- Minha área (RF-05, RF-06, UC04, UC05) -----------------------------------------------------------


@pytest.fixture
def mariana(api, servicos):
    """Cliente com link da Minha área e um pedido SOLICITADO na quinta 14:00."""
    resposta = pedir(api, servicos)
    return {"token": token_do(resposta), "codigo": resposta.json()["codigo"], "cliente": Cliente.objects.get()}


def area(api, token):
    return api.get(f"/api/publico/area/{token}")


def cancelar(api, token, codigo):
    return api.post(f"/api/publico/area/{token}/agendamentos/{codigo}/cancelamento", format="json")


def test_minha_area_mostra_so_os_horarios_da_cliente_sem_dados_internos(api, servicos, mariana, novo_cliente):
    outra = novo_cliente("Outra Cliente")
    reservar(cliente=outra, servico=servicos["relaxante"], inicio=quando(4, "09:00"), origem=Origem.PAINEL)
    resposta = area(api, mariana["token"])
    assert resposta.status_code == 200
    assert resposta["Cache-Control"].startswith("max-age=0") or "no-store" in resposta["Cache-Control"]
    dados = resposta.json()
    assert dados["primeiro_nome"] == "Mariana"
    assert [i["codigo"] for i in dados["proximos"]] == [mariana["codigo"]]
    item = dados["proximos"][0]
    assert item["status"] == S.SOLICITADO and item["pode_cancelar"] is True
    assert not {"id", "cliente", "motivo", "observacao", "versao"} & set(item)
    assert "Outra" not in resposta.content.decode()


@pytest.mark.parametrize("token", ["x", "a" * 43, "token-adulterado-com-um-caractere-trocado-0000"])
def test_ct18_token_adulterado_responde_404_generico(api, mariana, token):
    resposta = area(api, token)
    assert resposta.status_code == 404
    assert resposta.json() == {"codigo": "LINK_INVALIDO", "mensagem": "Link inválido. Peça um novo link à Ana.",
                               "detalhes": {}}
    assert cancelar(api, token, mariana["codigo"]).status_code == 404


def test_token_de_cliente_anonimizada_nao_abre(api, mariana):
    Cliente.objects.update(anonimizado_em=AGORA)
    assert area(api, mariana["token"]).status_code == 404


def test_cliente_cancela_pedido_e_o_horario_volta_ao_site(api, servicos, mariana):
    url_livres = f"/api/publico/disponibilidade?servico={servicos['drenagem'].id}&data=2026-11-05"
    assert "2026-11-05T14:00:00-03:00" not in [j["inicio"] for j in api.get(url_livres).json()]
    resposta = cancelar(api, mariana["token"], mariana["codigo"])
    assert resposta.status_code == 200 and resposta.json()["status"] == S.CANCELADO
    assert "2026-11-05T14:00:00-03:00" in [j["inicio"] for j in api.get(url_livres).json()]
    assert Agendamento.objects.get().eventos.last().autor == "CLIENTE"


def test_codigo_de_outra_cliente_responde_404(api, servicos, mariana, novo_cliente):
    outro = reservar(cliente=novo_cliente("Outra"), servico=servicos["relaxante"], inicio=quando(4, "09:00"),
                     origem=Origem.PAINEL)
    assert cancelar(api, mariana["token"], outro.codigo).status_code == 404
    assert Agendamento.objects.get(pk=outro.pk).status == S.CONFIRMADO


def _confirmar_em(mariana, horas):
    """Deixa o agendamento da Mariana CONFIRMADO começando `horas` depois de AGORA."""
    inicio = AGORA + timedelta(hours=horas)
    Agendamento.objects.filter(codigo=mariana["codigo"]).update(
        status=S.CONFIRMADO, inicio=inicio, fim=inicio + timedelta(hours=1),
        ocupa_ate=inicio + timedelta(hours=1, minutes=10), expira_em=None,
    )


def test_ct16_confirmado_com_25_h_cancela(api, mariana):
    _confirmar_em(mariana, 25)
    item = area(api, mariana["token"]).json()["proximos"][0]
    assert item["pode_cancelar"] is True and item["combinar_com_ana"] is False
    assert cancelar(api, mariana["token"], mariana["codigo"]).status_code == 200


def test_ct16_confirmado_com_23_h_orienta_falar_com_a_ana(api, mariana):
    _confirmar_em(mariana, 23)
    item = area(api, mariana["token"]).json()["proximos"][0]
    assert item["pode_cancelar"] is False and item["combinar_com_ana"] is True
    resposta = cancelar(api, mariana["token"], mariana["codigo"])
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "FORA_DO_PRAZO"


def test_ct17_solicitado_uma_hora_antes_do_inicio_cancela(api, mariana):
    inicio = AGORA + timedelta(hours=1)
    Agendamento.objects.filter(codigo=mariana["codigo"]).update(
        inicio=inicio, fim=inicio + timedelta(hours=1), ocupa_ate=inicio + timedelta(hours=1, minutes=10),
        expira_em=AGORA + timedelta(minutes=30),
    )
    assert cancelar(api, mariana["token"], mariana["codigo"]).status_code == 200


def test_pedido_vencido_aparece_expirado_mesmo_antes_da_rotina(api, mariana):
    ag = Agendamento.objects.get(codigo=mariana["codigo"])
    with relogio.congelado(ag.expira_em + timedelta(minutes=1)):
        item = area(api, mariana["token"]).json()["proximos"][0]
        assert item["status"] == S.EXPIRADO and item["pode_cancelar"] is False
        assert cancelar(api, mariana["token"], mariana["codigo"]).json()["codigo"] == "EXPIRADO"


def test_atendimento_passado_vai_para_recentes(api, mariana):
    Agendamento.objects.filter(codigo=mariana["codigo"]).update(status=S.CONFIRMADO, expira_em=None)
    with relogio.congelado(quando(3, "16:00")):
        dados = area(api, mariana["token"]).json()
    assert dados["proximos"] == [] and [i["codigo"] for i in dados["anteriores"]] == [mariana["codigo"]]


# ---- Páginas ------------------------------------------------------------------------------------------


def test_inicio_mostra_servicos_e_combos_com_precos_em_reais(client, servicos):
    html = client.get("/").content.decode()
    assert "Drenagem Linfática" in html and "R$ 90,00" in html and "R$ 120,00" in html
    assert "Combo Mensal" in html and "R$ 350,00" in html
    assert f'/agendar/?servico={servicos["drenagem"].id}' in html


def test_pagina_de_agendar_entrega_o_cookie_csrf(client, servicos):
    resposta = client.get("/agendar/")
    assert resposta.status_code == 200 and "csrftoken" in resposta.cookies
    assert "js/agendar.js" in resposta.content.decode()


def test_pagina_da_minha_area_nao_fica_em_cache_nem_repete_o_token(client, mariana):
    resposta = client.get(f"/area/{mariana['token']}/")
    assert resposta.status_code == 200 and "no-store" in resposta["Cache-Control"]
    assert mariana["token"] not in resposta.content.decode()


def test_token_da_pagina_e_da_api_some_dos_logs(mariana):
    token = mariana["token"]
    assert token not in mascarar(f'"GET /area/{token}/ HTTP/1.1" 200')
    assert token not in mascarar(f'"POST /api/publico/area/{token}/agendamentos/X/cancelamento" 409')


def test_capa_mostra_o_proximo_horario_livre_real(client, servicos):
    """Agora é seg 02/11 10:00; com 3 h de antecedência (RN-05) e grade de 30 min, a primeira vaga é hoje 13:00."""
    html = client.get("/").content.decode()
    assert "Próximo horário livre" in html and "hoje às 13:00" in html
    assert "&amp;data=2026-11-02" in html  # o botão já abre o agendamento naquele dia


def test_capa_sem_vaga_na_semana_nao_inventa_horario(client, servicos):
    Bloqueio.objects.create(inicio=quando(0, "00:00"), fim=quando(8, "00:00"), motivo="Férias")
    html = client.get("/").content.decode()
    assert "Próximo horário livre" not in html and "Férias" not in html
    assert "Ver horários livres" in html


def test_capa_mostra_horario_de_atendimento_e_prazo_de_cancelamento_da_configuracao(client, servicos):
    html = client.get("/").content.decode()
    assert "Seg a sáb: 08:00 às 20:00" in html and "Dom: fechado" in html
    assert "até 24 h antes" in html


def test_dias_com_vaga_conta_janelas_por_dia_sem_dados_de_clientes(api, servicos, cliente):
    """Seg 02/11 10:00: hoje ainda tem horários; domingo 08/11 é fechado; um dia bloqueado inteiro fica com zero."""
    Bloqueio.objects.create(inicio=quando(1, "00:00"), fim=quando(2, "00:00"), motivo="Curso")
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(2, "09:00"), origem=Origem.PAINEL)
    r = api.get(f"/api/publico/disponibilidade/dias?servico={servicos['drenagem'].id}&de=2026-11-02")
    assert r.status_code == 200
    dias = {d["data"]: d["livres"] for d in r.json()}
    assert len(dias) == 14 and dias["2026-11-02"] > 0
    assert dias["2026-11-03"] == 0 and dias["2026-11-08"] == 0
    assert 0 < dias["2026-11-04"] < dias["2026-11-05"]  # o agendamento das 09:00 tira horários da quarta
    assert set(r.json()[0]) == {"data", "livres"} and "Curso" not in r.content.decode()


def test_dias_com_vaga_valida_parametros(api, servicos):
    assert api.get("/api/publico/disponibilidade/dias?servico=nao-e-uuid&de=2026-11-02").status_code in (400, 404, 422)
    assert api.get(f"/api/publico/disponibilidade/dias?servico={servicos['drenagem'].id}&de=ontem").status_code in (400, 422)
