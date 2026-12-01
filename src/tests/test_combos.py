"""Combos, vendas e conclusão de atendimentos (Frente 5 + ações da Frente 4): CT-19 a CT-30.

"Agora" = segunda 02/11/2026 10:00 (tests/utilagenda.py). Quinta = +3 dias (05/11).
"""

from datetime import date, timedelta

import pytest
from django.db import connection

from agenda.models import Agendamento, Origem, StatusAgendamento
from agenda.servicos import reservar
from catalogo.models import PlanoCombo
from combos.models import ComboCliente, MotivoMovimento, MovimentoCombo, StatusCombo, TipoVenda, Venda
from combos.servicos import combos_aplicaveis, registrar_venda, vencer_combos
from core import relogio
from tests.utilagenda import AGORA, disparar_simultaneamente, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]
S = StatusAgendamento


@pytest.fixture
def planos(carga):
    return {"mensal": PlanoCombo.objects.get(nome="Combo Mensal"), "quinzenal": PlanoCombo.objects.get(nome="Combo Quinzenal")}


def vender(cliente, plano, vendida_em=None, usadas=0):
    venda = registrar_venda(cliente=cliente, tipo=TipoVenda.COMBO, forma_pagamento="PIX", plano=plano,
                            vendida_em=vendida_em, sessoes_ja_usadas=usadas)
    return venda.combo


def agendar(api_ana, cliente, servico, inicio, combo=None):
    corpo = {"cliente_id": str(cliente.id), "servico_id": str(servico.id), "inicio": inicio.isoformat()}
    if combo:
        corpo["combo_id"] = str(combo.id)
    return api_ana.post("/api/agendamentos", corpo, format="json")


def concluir(api_ana, ag_id, acao, **extra):
    ag = Agendamento.objects.get(pk=ag_id)
    return api_ana.post(f"/api/agendamentos/{ag_id}/{acao}", {"versao": ag.versao, **extra}, format="json")


def saldo(combo):
    combo.refresh_from_db()
    return combo.sessoes_usadas


# ---- Vendas (RF-24, RN-19, RN-20) ---------------------------------------------------------------------


def test_ct28_venda_de_combo_mensal_em_16_10_vale_ate_15_12(api_ana, cliente, planos):
    resposta = api_ana.post("/api/vendas", {"cliente_id": str(cliente.id), "tipo": "COMBO", "forma_pagamento": "PIX",
                                            "plano_id": str(planos["mensal"].id), "vendida_em": "2026-10-16"},
                            format="json")
    assert resposta.status_code == 201, resposta.json()
    combo = resposta.json()["combo"]
    assert (combo["total"], combo["valido_ate"], combo["status"]) == (5, "2026-12-15", "ATIVO")
    assert resposta.json()["valor_cobrado_centavos"] == 35000


def test_ct29_desconto_sem_motivo_e_recusado_e_com_motivo_aceito(api_ana, cliente, planos):
    corpo = {"cliente_id": str(cliente.id), "tipo": "COMBO", "forma_pagamento": "DINHEIRO",
             "plano_id": str(planos["mensal"].id), "valor_cobrado_centavos": 30000}
    resposta = api_ana.post("/api/vendas", corpo, format="json")
    assert resposta.status_code == 422 and "motivo_desconto" in resposta.json()["detalhes"]["campos"]
    assert not ComboCliente.objects.exists()  # nada pela metade
    ok = api_ana.post("/api/vendas", {**corpo, "motivo_desconto": "Dia das Mães"}, format="json")
    assert ok.status_code == 201 and ok.json()["valor_cobrado_centavos"] == 30000


def test_valor_maior_que_a_tabela_e_recusado(api_ana, cliente, servicos):
    resposta = api_ana.post("/api/vendas", {"cliente_id": str(cliente.id), "tipo": "SESSAO_AVULSA", "forma_pagamento": "PIX",
                                            "servico_id": str(servicos["drenagem"].id), "valor_cobrado_centavos": 9001},
                            format="json")
    assert resposta.status_code == 422


def test_migracao_lanca_sessoes_ja_usadas_como_debitos_rastreaveis(cliente, planos):
    combo = vender(cliente, planos["mensal"], vendida_em=date(2026, 10, 20), usadas=2)
    assert combo.sessoes_usadas == 2
    assert list(combo.movimentos.values_list("motivo", flat=True)) == [MotivoMovimento.MIGRACAO] * 2


def test_ct30_estorno_de_venda_de_combo_com_sessao_usada_e_recusado(api_ana, cliente, planos):
    usado = vender(cliente, planos["mensal"], usadas=1)
    resposta = api_ana.post(f"/api/vendas/{usado.venda.id}/estorno", {"motivo": "Desistiu"}, format="json")
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "COMBO_COM_USO"

    novo = vender(cliente, planos["quinzenal"])
    assert api_ana.post(f"/api/vendas/{novo.venda.id}/estorno", {"motivo": ""}, format="json").status_code == 422
    assert api_ana.post(f"/api/vendas/{novo.venda.id}/estorno", {"motivo": "Desistiu"}, format="json").status_code == 200
    novo.refresh_from_db()
    assert novo.status == StatusCombo.ESTORNADO


def test_combo_com_sessao_agendada_tambem_nao_estorna(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"])
    agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo)
    resposta = api_ana.post(f"/api/vendas/{combo.venda.id}/estorno", {"motivo": "x"}, format="json")
    assert resposta.json()["codigo"] == "COMBO_COM_USO"


# ---- Vínculo (RN-16): CT-23, CT-24, CT-25 --------------------------------------------------------------


def test_agendar_direto_com_combo_compromete_uma_sessao(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"])
    resposta = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo)
    assert resposta.status_code == 201, resposta.json()
    assert resposta.json()["status"] == S.CONFIRMADO and resposta.json()["avisar_cliente"].startswith("https://wa.me/")
    detalhe = api_ana.get(f"/api/combos/{combo.id}").json()
    assert (detalhe["usadas"], detalhe["agendadas"], detalhe["disponiveis"]) == (0, 1, 4)


def test_ct23_sem_saldo_disponivel_o_vinculo_e_recusado(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"], usadas=4)
    assert agendar(api_ana, cliente, servicos["drenagem"], quando(3, "09:00"), combo).status_code == 201
    resposta = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo)
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "COMBO_SEM_SALDO"
    assert Agendamento.objects.count() == 1  # a recusa desfaz o agendamento inteiro


def test_ct24_combo_nao_cobre_a_data(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["quinzenal"])  # 02/11 + 30 d = 02/12
    resposta = agendar(api_ana, cliente, servicos["drenagem"], quando(31, "14:00"), combo)  # 03/12
    assert resposta.status_code == 409 and resposta.json()["codigo"] == "COMBO_NAO_COBRE_A_DATA"


def test_ct25_renascer_nao_aceita_combo(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"])
    resposta = agendar(api_ana, cliente, servicos["renascer"], quando(3, "14:00"), combo)
    assert resposta.json()["codigo"] == "COMBO_NAO_ACEITO"
    assert combos_aplicaveis(cliente, servicos["renascer"], date(2026, 11, 5)) == []


def test_combo_de_outra_cliente_nao_pode_ser_usado(api_ana, novo_cliente, planos, servicos):
    dona, outra = novo_cliente("Dona"), novo_cliente("Outra")
    combo = vender(dona, planos["mensal"])
    assert agendar(api_ana, outra, servicos["drenagem"], quando(3, "14:00"), combo).json()["codigo"] == "COMBO_INDISPONIVEL"


def test_lista_de_aplicaveis_traz_o_que_vence_primeiro(api_ana, cliente, planos, servicos):
    mensal = vender(cliente, planos["mensal"])
    quinzenal = vender(cliente, planos["quinzenal"])
    url = f"/api/clientes/{cliente.id}/combos?servico={servicos['drenagem'].id}&data=2026-11-05"
    assert [c["id"] for c in api_ana.get(url).json()] == [str(quinzenal.id), str(mensal.id)]


def test_aprovar_pedido_vinculando_combo(api, api_ana, servicos, planos):
    from clientes.models import Cliente

    api.post("/api/publico/solicitacoes", {"servico": str(servicos["drenagem"].id), "inicio": quando(3, "14:00").isoformat(),
                                           "nome": "Carla", "celular": "(34) 98888-0000", "aceite_privacidade": True},
             format="json", HTTP_IDEMPOTENCY_KEY="chave-de-teste-0001")
    carla = Cliente.objects.get()
    combo = vender(carla, planos["mensal"])
    pedido = Agendamento.objects.get()
    resposta = api_ana.post(f"/api/solicitacoes/{pedido.id}/aprovacao", {"versao": pedido.versao, "combo_id": str(combo.id)},
                            format="json")
    assert resposta.status_code == 200, resposta.json()
    assert resposta.json()["combo_id"] == str(combo.id)
    assert api_ana.get(f"/api/combos/{combo.id}").json()["agendadas"] == 1


def test_aprovacao_com_combo_invalido_nao_aprova_nem_vincula(api_ana, cliente, servicos, planos):
    pedido = reservar(cliente=cliente, servico=servicos["renascer"], inicio=quando(3, "14:00"), origem=Origem.SITE)
    combo = vender(cliente, planos["mensal"])
    resposta = api_ana.post(f"/api/solicitacoes/{pedido.id}/aprovacao", {"versao": pedido.versao, "combo_id": str(combo.id)},
                            format="json")
    assert resposta.status_code == 409
    pedido.refresh_from_db()
    assert pedido.status == S.SOLICITADO and pedido.combo_id is None


# ---- Realizado / falta (RN-14, RN-15): CT-19, CT-21, CT-22 ----------------------------------------------


@pytest.fixture
def depois_do_inicio():
    with relogio.congelado(quando(3, "15:00")):
        yield


def test_ct19_realizado_com_combo_debita_uma_sessao(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"], usadas=2)
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo).json()["id"]
    with relogio.congelado(quando(3, "15:00")):
        resposta = concluir(api_ana, ag_id, "realizado")
    assert resposta.status_code == 200 and resposta.json()["sugerir_venda"] is None
    assert saldo(combo) == 3
    mov = combo.movimentos.last()
    assert (mov.tipo, mov.motivo, str(mov.agendamento_id)) == ("DEBITO", "REALIZADO", ag_id)


def test_realizado_antes_do_inicio_e_recusado_sem_debito(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"])
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo).json()["id"]
    resposta = concluir(api_ana, ag_id, "realizado")
    assert resposta.json()["codigo"] == "AINDA_NAO_COMECOU" and saldo(combo) == 0


def test_ct21_falta_com_combo_debita_e_sem_combo_so_muda_a_situacao(api_ana, novo_cliente, planos, servicos):
    com, sem = novo_cliente("Com Combo"), novo_cliente("Sem Combo")
    combo = vender(com, planos["mensal"])
    a = agendar(api_ana, com, servicos["drenagem"], quando(3, "09:00"), combo).json()["id"]
    b = agendar(api_ana, sem, servicos["drenagem"], quando(3, "14:00")).json()["id"]
    with relogio.congelado(quando(3, "16:00")):
        assert concluir(api_ana, a, "falta").json()["status"] == S.NAO_COMPARECEU
        assert concluir(api_ana, b, "falta").json()["status"] == S.NAO_COMPARECEU
    assert combo.movimentos.get().motivo == MotivoMovimento.FALTA
    assert MovimentoCombo.objects.count() == 1


def test_ct22_ultimo_debito_esgota_o_combo(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["quinzenal"], usadas=1)
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo).json()["id"]
    with relogio.congelado(quando(3, "15:00")):
        concluir(api_ana, ag_id, "realizado")
    combo.refresh_from_db()
    assert (combo.sessoes_usadas, combo.status) == (2, StatusCombo.ESGOTADO)


def test_correcao_de_falta_mantem_um_unico_debito(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"])
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo).json()["id"]
    with relogio.congelado(quando(3, "15:00")):
        concluir(api_ana, ag_id, "falta")
        assert concluir(api_ana, ag_id, "correcao", motivo="").status_code == 422
        assert concluir(api_ana, ag_id, "correcao", motivo="Marquei errado").json()["status"] == S.REALIZADO
    assert saldo(combo) == 1


def test_realizado_avulso_sugere_a_venda_e_ela_so_e_registrada_uma_vez(api_ana, cliente, servicos):
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00")).json()["id"]
    with relogio.congelado(quando(3, "15:00")):
        sugestao = concluir(api_ana, ag_id, "realizado").json()["sugerir_venda"]
        assert sugestao == {"agendamento_id": ag_id, "cliente_id": str(cliente.id),
                            "descricao": "Drenagem Linfática (avulsa)", "valor_centavos": 9000}
        corpo = {"cliente_id": str(cliente.id), "tipo": "SESSAO_AVULSA", "forma_pagamento": "PIX", "agendamento_id": ag_id}
        assert api_ana.post("/api/vendas", corpo, format="json").status_code == 201
        assert api_ana.post("/api/vendas", corpo, format="json").json()["codigo"] == "VENDA_JA_REGISTRADA"
        item = api_ana.get("/api/agenda?de=2026-11-05&ate=2026-11-05").json()["agendamentos"][0]
    assert item["venda_registrada"] is True and item["combo_nome"] is None


def test_agenda_mostra_o_nome_do_combo(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["mensal"])
    agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo)
    item = api_ana.get("/api/agenda?de=2026-11-05&ate=2026-11-05").json()["agendamentos"][0]
    assert item["combo_nome"] == "Combo Mensal"


# ---- Cancelamento tardio (CT-26), estorno, vencimento (CT-27), remarcação ----------------------------------


@pytest.mark.parametrize(("debitar", "esperado"), [(True, 1), (False, 0)])
def test_ct26_cancelamento_tardio_pela_ana(api_ana, cliente, planos, servicos, debitar, esperado):
    combo = vender(cliente, planos["mensal"])
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(0, "20:00") - timedelta(hours=1), combo).json()["id"]
    resposta = concluir(api_ana, ag_id, "cancelamento", motivo="Pediu para desmarcar", debitar_tardio=debitar)
    assert resposta.status_code == 200
    assert saldo(combo) == esperado


def test_estorno_de_debito_devolve_a_sessao_e_reativa_o_combo(api_ana, cliente, planos):
    combo = vender(cliente, planos["quinzenal"], usadas=2)
    assert combo.status == StatusCombo.ESGOTADO
    assert api_ana.post(f"/api/combos/{combo.id}/estornos", {"motivo": ""}, format="json").status_code == 422
    resposta = api_ana.post(f"/api/combos/{combo.id}/estornos", {"motivo": "Lançado a mais"}, format="json")
    assert resposta.json()["usadas"] == 1 and resposta.json()["status"] == "ATIVO"
    assert resposta.json()["movimentos"][-1]["tipo"] == "ESTORNO"


def test_ct27_rotina_vence_combo_e_ele_deixa_de_ser_aplicavel(cliente, planos, servicos):
    combo = vender(cliente, planos["quinzenal"], vendida_em=date(2026, 10, 2))  # válido até 01/11 (ontem)
    combo.status = StatusCombo.ATIVO
    combo.save(update_fields=["status"])
    assert vencer_combos() == 1 and vencer_combos() == 0  # idempotente
    combo.refresh_from_db()
    assert combo.status == StatusCombo.VENCIDO
    assert combos_aplicaveis(cliente, servicos["drenagem"], date(2026, 11, 2)) == []


def test_remarcar_para_alem_da_validade_do_combo_e_recusado(api_ana, cliente, planos, servicos):
    combo = vender(cliente, planos["quinzenal"])  # até 02/12
    ag_id = agendar(api_ana, cliente, servicos["drenagem"], quando(3, "14:00"), combo).json()["id"]
    resposta = concluir(api_ana, ag_id, "remarcacao", inicio=quando(31, "14:00").isoformat(), motivo="")
    assert resposta.json()["codigo"] == "COMBO_NAO_COBRE_A_DATA"
    ok = concluir(api_ana, ag_id, "remarcacao", inicio=quando(4, "10:00").isoformat(), motivo="Pedido da cliente")
    assert ok.status_code == 200 and ok.json()["inicio"] == "2026-11-06T10:00:00-03:00"
    assert "remarcado" in ok.json()["avisar_cliente"]


def test_movimento_e_imutavel(cliente, planos):
    mov = vender(cliente, planos["mensal"], usadas=1).movimentos.get()
    with pytest.raises(RuntimeError):
        mov.save()
    with pytest.raises(RuntimeError):
        mov.delete()


# ---- Agendar direto (US-06) -----------------------------------------------------------------------------


def test_agendar_direto_cria_cliente_nova_e_desfaz_se_o_horario_estiver_ocupado(api_ana, cliente, servicos):
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    corpo = {"nome": "Nova Cliente", "celular": "(34) 91234-5678", "servico_id": str(servicos["drenagem"].id),
             "inicio": quando(3, "14:00").isoformat()}
    resposta = api_ana.post("/api/agendamentos", corpo, format="json")
    assert resposta.json()["codigo"] == "HORARIO_OCUPADO"
    from clientes.models import Cliente

    assert not Cliente.objects.filter(celular="+5534912345678").exists()
    ok = api_ana.post("/api/agendamentos", {**corpo, "inicio": quando(3, "16:00").isoformat()}, format="json")
    assert ok.status_code == 201 and ok.json()["cliente"]["nome"] == "Nova Cliente"


def test_agendar_direto_exige_a_ana(api, servicos):
    assert api.post("/api/agendamentos", {}, format="json").status_code in (401, 403)


# ---- Concorrência real (CT-20, PostgreSQL) -----------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_ct20_dois_realizados_simultaneos_geram_um_unico_debito(cliente, planos, servicos):
    if connection.vendor != "postgresql":
        pytest.skip("Concorrência só vale em PostgreSQL.")
    from agenda.transicoes import transicionar
    from core.erros import ErroDominio

    combo = vender(cliente, planos["mensal"])
    ag = reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL,
                  combo_id=combo.id)

    def tarefa(_):
        with relogio.congelado(quando(3, "15:00")):
            try:
                transicionar(ag.pk, S.REALIZADO, autor="ANA", versao=ag.versao)
                return "ok"
            except ErroDominio as erro:
                return erro.codigo

    resultados, erros = disparar_simultaneamente(10, tarefa)
    assert not erros
    assert sorted(set(resultados)) == ["VERSAO_DESATUALIZADA", "ok"] and resultados.count("ok") == 1
    assert saldo(combo) == 1 and MovimentoCombo.objects.count() == 1


def test_venda_avulsa_antecipada_sem_atendimento(api_ana, cliente, servicos):
    resposta = api_ana.post("/api/vendas", {"cliente_id": str(cliente.id), "tipo": "SESSAO_AVULSA", "forma_pagamento": "CREDITO",
                                            "servico_id": str(servicos["renascer"].id)}, format="json")
    assert resposta.status_code == 201 and resposta.json()["valor_cobrado_centavos"] == 12000
    lista = api_ana.get("/api/vendas?de=2026-11-01&ate=2026-11-30").json()
    assert [v["descricao"] for v in lista] == ["Renascer (avulsa)"]
    assert Venda.objects.get().vendida_em == AGORA.date()
