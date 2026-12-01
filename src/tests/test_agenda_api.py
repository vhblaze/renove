"""API da agenda (seção 13.2): disponibilidade pública (CT-33), agenda da Ana, bloqueios e histórico."""

from datetime import timedelta

import pytest

from agenda.models import Agendamento, Bloqueio, Origem, StatusAgendamento
from agenda.servicos import reservar
from agenda.transicoes import transicionar
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]

QUINTA = (AGORA + timedelta(days=3)).date().isoformat()  # 2026-11-05


def direto(cliente, servicos, dias, hhmm, chave="drenagem"):
    return reservar(cliente=cliente, servico=servicos[chave], inicio=quando(dias, hhmm), origem=Origem.PAINEL)


def disponibilidade(api, servico, data=QUINTA):
    return api.get("/api/publico/disponibilidade", {"servico": str(servico.pk), "data": data})


# ---- Disponibilidade pública ----------------------------------------------------------------------------------


def test_disponibilidade_e_publica_e_devolve_so_janelas(api, servicos):
    resposta = disponibilidade(api, servicos["drenagem"])
    assert resposta.status_code == 200
    janelas = resposta.json()
    assert janelas[0] == {"inicio": "2026-11-05T08:00:00-03:00", "fim": "2026-11-05T09:00:00-03:00"}
    assert janelas[-1]["inicio"] == "2026-11-05T19:00:00-03:00"
    assert all(set(j) == {"inicio", "fim"} for j in janelas)


def test_ct33_resposta_publica_nao_vaza_nomes_celulares_nem_motivos(api, cliente, servicos):
    direto(cliente, servicos, 3, "14:00")
    Bloqueio.objects.create(inicio=quando(3, "10:00"), fim=quando(3, "11:00"), motivo="Consulta médica da Ana")
    resposta = disponibilidade(api, servicos["drenagem"])
    texto = resposta.content.decode()
    for segredo in (cliente.nome, cliente.celular, "Consulta", "médica", "Bloqueio", "codigo"):
        assert segredo not in texto
    inicios = {j["inicio"][11:16] for j in resposta.json()}
    assert not inicios & {"14:00", "10:00", "10:30"}  # os horários ocupados simplesmente não aparecem


def test_disponibilidade_respeita_ocupados_e_bloqueios(api, cliente, servicos):
    direto(cliente, servicos, 3, "14:00")
    Bloqueio.objects.create(inicio=quando(3, "10:00"), fim=quando(3, "11:00"))
    horas = {j["inicio"][11:16] for j in disponibilidade(api, servicos["drenagem"]).json()}
    assert "15:00" not in horas and "15:30" in horas and "13:00" not in horas  # intervalo nos dois lados
    assert "10:00" not in horas and "10:30" not in horas and "11:00" in horas  # bloqueio sem intervalo


def test_disponibilidade_do_hoje_comeca_3_horas_depois(api, servicos):
    horas = [j["inicio"][11:16] for j in disponibilidade(api, servicos["drenagem"], AGORA.date().isoformat()).json()]
    assert horas[0] == "13:00"


def test_disponibilidade_vazia_para_domingo_passado_e_alem_do_horizonte(api, servicos):
    for dias in (6, -1, 40):  # domingo, ontem, depois de 30 dias
        assert disponibilidade(api, servicos["drenagem"], (AGORA + timedelta(days=dias)).date().isoformat()).json() == []


def test_disponibilidade_ignora_pedido_vencido_sem_esperar_a_rotina(api, cliente, servicos):
    ag = reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.SITE)
    assert "14:00" not in {j["inicio"][11:16] for j in disponibilidade(api, servicos["drenagem"]).json()}
    from core import relogio

    with relogio.congelado(ag.expira_em + timedelta(minutes=1)):
        assert "14:00" in {j["inicio"][11:16] for j in disponibilidade(api, servicos["drenagem"]).json()}


@pytest.mark.parametrize(
    ("params", "status", "codigo"),
    [
        ({"data": QUINTA}, 404, "NAO_ENCONTRADO"),
        ({"servico": "nao-e-uuid", "data": QUINTA}, 404, "NAO_ENCONTRADO"),
        ({"servico": "00000000-0000-0000-0000-000000000000", "data": QUINTA}, 404, "NAO_ENCONTRADO"),
    ],
)
def test_disponibilidade_servico_invalido(api, params, status, codigo):
    resposta = api.get("/api/publico/disponibilidade", params)
    assert (resposta.status_code, resposta.json()["codigo"]) == (status, codigo)


def test_disponibilidade_data_invalida_ou_servico_inativo(api, servicos):
    for data in ("", "05/11/2026", "2026-13-40"):
        resposta = api.get("/api/publico/disponibilidade", {"servico": str(servicos["drenagem"].pk), "data": data})
        assert resposta.status_code == 422 and resposta.json()["codigo"] == "VALIDACAO"
    servicos["drenagem"].ativo = False
    servicos["drenagem"].save()
    assert disponibilidade(api, servicos["drenagem"]).status_code == 404


# ---- Horários livres para a Ana ---------------------------------------------------------------------------------


def test_horarios_livres_do_painel_exigem_a_ana_e_nao_tem_antecedencia(api, api_ana, servicos):
    params = {"servico": str(servicos["drenagem"].pk), "data": AGORA.date().isoformat()}
    assert api.get("/api/agenda/horarios-livres", params).status_code == 401
    horas = [j["inicio"][11:16] for j in api_ana.get("/api/agenda/horarios-livres", params).json()]
    assert horas[0] == "10:00"  # agora, sem as 3 h do site (RN-10)
    longe = {"servico": params["servico"], "data": (AGORA + timedelta(days=60)).date().isoformat()}
    assert api_ana.get("/api/agenda/horarios-livres", longe).json() != []  # sem horizonte


# ---- Agenda da Ana (RF-09) ---------------------------------------------------------------------------------------


def test_agenda_exige_a_ana(api):
    assert api.get("/api/agenda", {"de": QUINTA, "ate": QUINTA}).status_code == 401


def test_agenda_lista_atendimentos_com_cliente_e_bloqueios(api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    Bloqueio.objects.create(inicio=quando(3, "10:00"), fim=quando(3, "11:00"), motivo="Curso")
    corpo = api_ana.get("/api/agenda", {"de": QUINTA, "ate": QUINTA}).json()
    assert [a["codigo"] for a in corpo["agendamentos"]] == [ag.codigo]
    a = corpo["agendamentos"][0]
    assert a["cliente"]["nome"] == cliente.nome and a["servico_nome"] == "Drenagem Linfática"
    assert (a["inicio"], a["status"], a["origem"], a["versao"]) == ("2026-11-05T14:00:00-03:00", "CONFIRMADO", "PAINEL", 1)
    assert corpo["bloqueios"][0]["motivo"] == "Curso"  # a Ana vê o motivo; o público não


def test_agenda_so_traz_o_periodo_pedido_e_ordena_por_horario(api_ana, cliente, servicos):
    direto(cliente, servicos, 3, "16:00")
    direto(cliente, servicos, 3, "09:00")
    direto(cliente, servicos, 4, "09:00")
    horas = [a["inicio"][11:16] for a in api_ana.get("/api/agenda", {"de": QUINTA, "ate": QUINTA}).json()["agendamentos"]]
    assert horas == ["09:00", "16:00"]
    semana = api_ana.get("/api/agenda", {"de": QUINTA, "ate": (AGORA + timedelta(days=4)).date().isoformat()}).json()
    assert len(semana["agendamentos"]) == 3


def test_agenda_esconde_liberados_e_pedido_vencido_por_padrao(api_ana, cliente, novo_cliente, servicos):
    cancelado = direto(cliente, servicos, 3, "09:00")
    transicionar(cancelado.pk, StatusAgendamento.CANCELADO, autor="ANA", motivo="x")
    pedido = reservar(cliente=novo_cliente("Outra"), servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.SITE)
    consulta = {"de": QUINTA, "ate": QUINTA}
    assert [a["status"] for a in api_ana.get("/api/agenda", consulta).json()["agendamentos"]] == ["SOLICITADO"]
    todos = api_ana.get("/api/agenda", {**consulta, "incluir_liberados": "1"}).json()["agendamentos"]
    assert {a["status"] for a in todos} == {"CANCELADO", "SOLICITADO"}
    from core import relogio

    with relogio.congelado(pedido.expira_em + timedelta(minutes=1)):  # a rotina ainda não rodou
        assert api_ana.get("/api/agenda", consulta).json()["agendamentos"] == []


@pytest.mark.parametrize(
    "params",
    [{}, {"de": QUINTA}, {"de": "x", "ate": QUINTA}, {"de": QUINTA, "ate": "2026-11-01"}, {"de": "2026-01-01", "ate": "2026-12-31"}],
)
def test_agenda_periodo_invalido_ou_grande_demais_e_422(api_ana, params):
    resposta = api_ana.get("/api/agenda", params)
    assert resposta.status_code == 422 and resposta.json()["codigo"] == "VALIDACAO"


# ---- Bloqueios (RF-12) ------------------------------------------------------------------------------------------


def test_bloqueios_exigem_a_ana(api):
    assert api.post("/api/bloqueios", {"data": QUINTA, "atalho": "tarde"}, format="json").status_code == 401
    assert api.delete("/api/bloqueios/00000000-0000-0000-0000-000000000000").status_code == 401


def test_us05_bloquear_a_tarde_e_o_site_deixa_de_oferecer_12_a_20(api, api_ana, servicos):
    resposta = api_ana.post("/api/bloqueios", {"data": QUINTA, "atalho": "tarde", "motivo": "Curso"}, format="json")
    assert resposta.status_code == 201
    assert (resposta.json()["inicio"], resposta.json()["fim"]) == ("2026-11-05T12:00:00-03:00", "2026-11-05T20:00:00-03:00")
    horas = [j["inicio"][11:16] for j in disponibilidade(api, servicos["drenagem"]).json()]
    assert horas and max(horas) == "11:00"


def test_us05_bloquear_a_tarde_com_agendamento_as_15h_e_recusado_listando_o_conflito(api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "15:00")
    resposta = api_ana.post("/api/bloqueios", {"data": QUINTA, "atalho": "tarde"}, format="json")
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "BLOQUEIO_CONFLITA"
    assert resposta.json()["detalhes"]["agendamentos"][0]["codigo"] == ag.codigo
    assert Bloqueio.objects.count() == 0


def test_bloqueio_com_periodo_livre_em_horario_local(api_ana):
    resposta = api_ana.post(
        "/api/bloqueios", {"inicio": "2026-11-05T10:00:00-03:00", "fim": "2026-11-05T11:30:00-03:00", "motivo": "Dentista"}, format="json"
    )
    assert resposta.status_code == 201 and resposta.json()["motivo"] == "Dentista"


def test_bloqueio_sem_fuso_vale_no_horario_do_negocio(api_ana):
    resposta = api_ana.post("/api/bloqueios", {"inicio": "2026-11-05T10:00:00", "fim": "2026-11-05T11:00:00"}, format="json")
    assert resposta.status_code == 201 and resposta.json()["inicio"] == "2026-11-05T10:00:00-03:00"


@pytest.mark.parametrize(
    "corpo",
    [{}, {"data": QUINTA}, {"inicio": "2026-11-05T10:00:00-03:00"}, {"data": QUINTA, "atalho": "noite"},
     {"inicio": "2026-11-05T10:00:00-03:00", "fim": "2026-11-05T09:00:00-03:00"},
     {"inicio": "2026-11-05T10:00:00-03:00", "fim": "2026-11-05T11:00:00-03:00", "data": QUINTA, "atalho": "tarde"}],
)
def test_bloqueio_com_dados_invalidos_e_422(api_ana, corpo):
    assert api_ana.post("/api/bloqueios", corpo, format="json").status_code == 422


def test_remover_bloqueio(api_ana):
    criado = api_ana.post("/api/bloqueios", {"data": QUINTA, "atalho": "manha"}, format="json").json()
    assert api_ana.delete(f"/api/bloqueios/{criado['id']}").status_code == 204
    assert Bloqueio.objects.count() == 0
    assert api_ana.delete(f"/api/bloqueios/{criado['id']}").status_code == 404


# ---- Histórico (RF-17) -----------------------------------------------------------------------------------------------


def test_historico_lista_os_eventos_em_ordem(api_ana, cliente, servicos):
    ag = reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.SITE)
    transicionar(ag.pk, StatusAgendamento.CONFIRMADO, autor="ANA")
    corpo = api_ana.get(f"/api/agendamentos/{ag.pk}/historico").json()
    assert [(e["tipo"], e["autor"], e["status_novo"]) for e in corpo] == [
        ("CRIADO", "CLIENTE", "SOLICITADO"),
        ("APROVADO", "ANA", "CONFIRMADO"),
    ]
    assert corpo[0]["ocorrido_em"].endswith("-03:00")


def test_historico_exige_a_ana_e_da_404(api, api_ana, cliente, servicos):
    ag = direto(cliente, servicos, 3, "14:00")
    assert api.get(f"/api/agendamentos/{ag.pk}/historico").status_code == 401
    assert api_ana.get("/api/agendamentos/00000000-0000-0000-0000-000000000000/historico").status_code == 404
    assert Agendamento.objects.count() == 1
