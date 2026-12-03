"""Avisos por e-mail (RF-18, RF-20), feed .ics (RF-21), link da Minha área no aviso (US-06) e saldo na agenda (11.3).
"Agora" = segunda 02/11/2026 10:00."""

from datetime import timedelta

import pytest
from django.core import mail

from agenda.models import Agendamento, Origem, StatusAgendamento
from agenda.servicos import reservar
from agenda.transicoes import transicionar
from catalogo.models import PlanoCombo
from clientes import servicos as clientes
from combos.servicos import registrar_venda
from configuracao.models import Configuracao
from core.logs import mascarar
from gestao.avisos import enviar_lembretes
from tests.utilagenda import AGORA, quando

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]
S = StatusAgendamento


@pytest.fixture
def email_smtp(settings):
    settings.EMAIL_PROVEDOR = "smtp"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.EMAIL_REMETENTE = "avisos@renove.test"


def pedir(api, servicos, inicio, chave="chave-de-teste-0001"):
    return api.post("/api/publico/solicitacoes", {
        "servico": str(servicos["drenagem"].id), "inicio": inicio.isoformat(), "nome": "Mariana Costa",
        "celular": "(34) 98888-1111", "aceite_privacidade": True,
    }, format="json", HTTP_IDEMPOTENCY_KEY=chave)


# ---- RF-18: aviso de novo pedido ------------------------------------------------------------------------


def test_rf18_novo_pedido_avisa_a_ana_por_email_depois_do_commit(api, servicos, email_smtp, django_capture_on_commit_callbacks):
    Configuracao.objects.update(email_avisos="ana@renove.test")
    with django_capture_on_commit_callbacks(execute=True):
        assert pedir(api, servicos, quando(3, "14:00")).status_code == 201
    assert len(mail.outbox) == 1
    mensagem = mail.outbox[0]
    assert mensagem.to == ["ana@renove.test"] and "novo pedido" in mensagem.subject
    assert "Mariana Costa" in mensagem.body and "Responda até" in mensagem.body


def test_rf18_pedido_recusado_pela_agenda_nao_manda_email(api, servicos, cliente, email_smtp, django_capture_on_commit_callbacks):
    Configuracao.objects.update(email_avisos="ana@renove.test")
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    with django_capture_on_commit_callbacks(execute=True):
        assert pedir(api, servicos, quando(3, "14:00")).status_code == 409
    assert mail.outbox == []


def test_rf18_falha_do_email_nao_desfaz_o_pedido(api, servicos, settings, monkeypatch, django_capture_on_commit_callbacks):
    settings.EMAIL_PROVEDOR = "smtp"
    Configuracao.objects.update(email_avisos="ana@renove.test")

    def quebrar(*args, **kwargs):
        raise OSError("servidor de e-mail fora do ar")

    monkeypatch.setattr("core.email.send_mail", quebrar)
    with django_capture_on_commit_callbacks(execute=True):
        assert pedir(api, servicos, quando(3, "14:00")).status_code == 201
    assert Agendamento.objects.filter(status=S.SOLICITADO).count() == 1


def test_rf18_sem_email_configurado_nada_e_enviado(api, servicos, email_smtp, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        pedir(api, servicos, quando(3, "14:00"))
    assert mail.outbox == []


# ---- RF-20: lembrete 24 h antes ---------------------------------------------------------------------------


@pytest.fixture
def com_email(novo_cliente):
    c = novo_cliente("Carla Souza")
    c.email = "carla@exemplo.com"
    c.save()
    return c


def test_rf20_lembrete_vai_uma_vez_so_e_so_para_confirmado(com_email, servicos, email_smtp, django_capture_on_commit_callbacks):
    Configuracao.objects.update(lembrete_email_ativo=True)
    amanha = reservar(cliente=com_email, servico=servicos["drenagem"], inicio=quando(1, "09:00"), origem=Origem.PAINEL)
    cancelado = reservar(cliente=com_email, servico=servicos["drenagem"], inicio=quando(0, "15:00"), origem=Origem.PAINEL)
    transicionar(cancelado.pk, S.CANCELADO, autor="ANA", motivo="Pediu")
    reservar(cliente=com_email, servico=servicos["drenagem"], inicio=quando(2, "14:00"), origem=Origem.PAINEL)  # > 24 h
    with django_capture_on_commit_callbacks(execute=True):
        assert enviar_lembretes() == 1
    with django_capture_on_commit_callbacks(execute=True):
        assert enviar_lembretes() == 0  # não repete
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["carla@exemplo.com"]
    amanha.refresh_from_db()
    assert amanha.lembrete_email_em == AGORA and amanha.versao == 1  # marcar o lembrete não mexe na versão


def test_rf20_desligado_por_padrao(com_email, servicos, email_smtp):
    reservar(cliente=com_email, servico=servicos["drenagem"], inicio=quando(1, "09:00"), origem=Origem.PAINEL)
    assert enviar_lembretes() == 0


def test_configuracao_liga_o_lembrete(api_ana, carga):
    cfg = api_ana.get("/api/configuracao").json()
    cfg["lembrete_email_ativo"] = True
    assert api_ana.put("/api/configuracao", cfg, format="json").json()["lembrete_email_ativo"] is True


# ---- RF-21: feed .ics ---------------------------------------------------------------------------------------


def test_rf21_feed_ics_por_url_secreta(client, api_ana, cliente, servicos):
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    assert client.get("/agenda/qualquer-coisa.ics").status_code == 404  # desligado

    url = api_ana.post("/api/configuracao/feed-ics").json()["url"]
    caminho = url.split("testserver")[1]
    resposta = client.get(caminho)
    assert resposta.status_code == 200 and resposta["Content-Type"].startswith("text/calendar")
    texto = resposta.content.decode()
    assert "BEGIN:VCALENDAR" in texto and "Mariana Costa — Drenagem Linfática" in texto
    assert "DTSTART:20261105T170000Z" in texto  # 14:00 em São Paulo = 17:00 UTC

    novo = api_ana.post("/api/configuracao/feed-ics").json()["url"].split("testserver")[1]
    assert client.get(caminho).status_code == 404 and client.get(novo).status_code == 200  # o antigo parou
    assert api_ana.delete("/api/configuracao/feed-ics").json() == {"ativo": False}
    assert client.get(novo).status_code == 404


def test_rf21_token_do_feed_some_dos_logs():
    assert "segredo123" not in mascarar('"GET /agenda/segredo123.ics HTTP/1.1" 200')
    assert mascarar('"GET /api/agenda?de=2026-11-01 HTTP/1.1"') == '"GET /api/agenda?de=2026-11-01 HTTP/1.1"'


def test_rf21_gerar_feed_exige_a_ana(api):
    assert api.post("/api/configuracao/feed-ics").status_code in (401, 403)


# ---- US-06: confirmação com o link da Minha área ------------------------------------------------------------


def test_us06_agendar_direto_manda_o_link_da_minha_area_para_cliente_sem_link(api, api_ana, cliente, servicos):
    corpo = {"cliente_id": str(cliente.id), "servico_id": str(servicos["drenagem"].id), "inicio": quando(3, "14:00").isoformat()}
    aviso = api_ana.post("/api/agendamentos", corpo, format="json").json()["avisar_cliente"]
    assert "/area/" in aviso and "confirmado" in aviso
    cliente.refresh_from_db()
    assert cliente.token_area_hash


def test_us06_cliente_que_ja_tem_link_nao_perde_o_dela(api, api_ana, cliente, servicos):
    token = clientes.novo_token_area(cliente)
    corpo = {"cliente_id": str(cliente.id), "servico_id": str(servicos["drenagem"].id), "inicio": quando(3, "14:00").isoformat()}
    aviso = api_ana.post("/api/agendamentos", corpo, format="json").json()["avisar_cliente"]
    assert "/area/" not in aviso
    assert api.get(f"/api/publico/area/{token}").status_code == 200


# ---- Seção 11.3: saldo do combo junto do agendamento --------------------------------------------------------


def test_agenda_mostra_o_saldo_do_combo(api_ana, cliente, servicos, carga):
    combo = registrar_venda(cliente=cliente, tipo="COMBO", forma_pagamento="PIX",
                            plano=PlanoCombo.objects.get(nome="Combo Mensal"), sessoes_ja_usadas=2).combo
    reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL, combo_id=combo.id)
    item = api_ana.get("/api/agenda?de=2026-11-05&ate=2026-11-05").json()["agendamentos"][0]
    assert (item["combo_nome"], item["combo_usadas"], item["combo_total"]) == ("Combo Mensal", 2, 5)


def test_historico_do_agendamento_tem_autor_e_motivo(api_ana, cliente, servicos):
    ag = reservar(cliente=cliente, servico=servicos["drenagem"], inicio=quando(3, "14:00"), origem=Origem.PAINEL)
    transicionar(ag.pk, S.CANCELADO, autor="ANA", motivo="Pediu pelo WhatsApp")
    eventos = api_ana.get(f"/api/agendamentos/{ag.id}/historico").json()
    assert [(e["tipo"], e["autor"]) for e in eventos] == [("CRIADO", "ANA"), ("CANCELADO", "ANA")]
    assert eventos[-1]["motivo"] == "Pediu pelo WhatsApp" and eventos[-1]["ocorrido_em"]
    assert AGORA - timedelta(days=1) < AGORA  # relógio fixo
