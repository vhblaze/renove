"""Ponta a ponta no navegador (seção 15.1): UC02 pedir horário, UC05 cancelar, UC07 aprovar,
UC10 registrar resultado e UC14 registrar venda. Segue o roteiro da Review 1 (seção 14.3)."""

from datetime import timedelta

import pytest

from agenda.models import Agendamento, Origem, StatusAgendamento
from agenda.servicos import reservar
from catalogo.models import PlanoCombo, Servico
from clientes.models import Cliente
from combos.models import ComboCliente, MovimentoCombo, Venda
from core import relogio
from tests.utilagenda import quando

from .conftest import conferir_tela

pytestmark = pytest.mark.e2e
S = StatusAgendamento
DIA_DO_PEDIDO = quando(3).date().isoformat()


def pedir_primeiro_horario(pagina, nome, celular):
    """UC02 pela tela: serviço e dia → horário → dados. Devolve o horário escolhido ("HH:MM")."""
    pagina.goto("/agendar/")
    pagina.get_by_label("Drenagem Linfática").check()
    # Quinta 05/11, daqui a 3 dias: longe o bastante para a cliente poder cancelar sozinha (RN-12).
    pagina.locator(f'#faixa-dias .dia-chip[data-dia="{DIA_DO_PEDIDO}"]').click()
    pagina.get_by_text("05/11").first.wait_for()
    horario = pagina.locator("button.horario").first
    hora = horario.inner_text()
    conferir_tela(pagina, "pedido-escolher-horario")
    horario.click()
    pagina.fill("#nome", nome)
    pagina.fill("#celular", celular)
    pagina.check("#aceite")
    conferir_tela(pagina, "pedido-seus-dados")
    pagina.click("#form-pedido button[type=submit]")
    pagina.wait_for_selector("#passo-enviado:not([hidden])")
    return hora


def horarios_da_drenagem(pagina) -> list[str]:
    pagina.get_by_label("Drenagem Linfática").check()
    with pagina.expect_response(lambda resposta: "/api/publico/disponibilidade?" in resposta.url):
        pagina.locator(f'#faixa-dias .dia-chip[data-dia="{DIA_DO_PEDIDO}"]').click()
    pagina.wait_for_selector("button.horario")
    return pagina.locator("button.horario").all_inner_texts()


def test_cliente_pede_ana_aprova_cliente_acompanha_e_cancela(abrir, entrar_como_ana):
    # ---- UC02: a cliente pede pelo celular --------------------------------------------------
    cliente = abrir()
    cliente.goto("/")
    conferir_tela(cliente, "site-inicio")
    hora = pedir_primeiro_horario(cliente, "Mariana Costa", "(34) 99999-0001")
    assert "Ainda não é uma confirmação" in cliente.inner_text("#passo-enviado")
    conferir_tela(cliente, "pedido-enviado")

    pedido = Agendamento.objects.get()
    assert pedido.status == S.SOLICITADO and pedido.origem == Origem.SITE
    assert cliente.inner_text("#codigo-pedido") == pedido.codigo
    link_area = cliente.inner_text("#link-area")
    assert "/area/" in link_area

    # O horário pedido some do site para a próxima visitante (RN-06).
    outra = abrir()
    outra.goto(f"/agendar/?data={DIA_DO_PEDIDO}")
    assert hora not in horarios_da_drenagem(outra)

    # ---- UC07: a Ana vê o contador e aprova -------------------------------------------------
    ana = entrar_como_ana()
    conferir_tela(ana, "painel-agenda")
    ana.goto("/painel/pedidos/")
    cartao = ana.get_by_label("Pedido de Mariana Costa")
    cartao.wait_for()
    assert "1" in ana.inner_text("#resumo")
    conferir_tela(ana, "painel-pedidos")
    cartao.get_by_role("button", name="Aprovar").click()
    ana.get_by_role("link", name="Avisar cliente no WhatsApp").wait_for()
    assert "wa.me" in ana.get_by_role("link", name="Avisar cliente no WhatsApp").get_attribute("href")
    conferir_tela(ana, "painel-pedido-aprovado")
    pedido.refresh_from_db()
    assert pedido.status == S.CONFIRMADO

    # ---- UC04/UC05: a cliente vê "confirmado" e cancela, com confirmação explícita ----------
    cliente.goto(link_area)
    cliente.wait_for_selector("#conteudo-area:not([hidden])")
    assert "Olá, Mariana!" in cliente.inner_text("#ola")
    assert "Confirmado" in cliente.inner_text("#proximos")
    conferir_tela(cliente, "minha-area-confirmado")
    cliente.get_by_role("button", name="Cancelar", exact=True).click()
    conferir_tela(cliente, "minha-area-confirmar-cancelamento")
    cliente.get_by_role("button", name="Sim, cancelar").click()
    cliente.get_by_text("Horário cancelado").wait_for()
    pedido.refresh_from_db()
    assert pedido.status == S.CANCELADO
    assert pedido.eventos.order_by("-ocorrido_em").first().autor == "CLIENTE"

    # O horário volta a aparecer no site (US-02).
    outra.reload()
    assert hora in horarios_da_drenagem(outra)


def test_link_adulterado_nao_mostra_nada(abrir):
    pagina = abrir()
    pagina.goto("/area/" + "x" * 43 + "/")
    pagina.get_by_text("Link inválido").wait_for()
    assert pagina.locator("#conteudo-area").is_hidden()
    conferir_tela(pagina, "minha-area-link-invalido")


def test_ana_marca_realizado_de_sessao_avulsa_e_registra_a_venda(entrar_como_ana):
    # Sessão avulsa confirmada para hoje às 11:00; o relógio anda para 12:30 (depois do início).
    carla = Cliente.objects.create(nome="Carla Souza", celular="+5534999990002")
    drenagem = Servico.objects.get(nome="Drenagem Linfática")
    sessao = reservar(cliente=carla, servico=drenagem, inicio=quando(0, "11:00"), origem=Origem.PAINEL)
    relogio.fixar(quando(0, "12:30"))

    # ---- UC10: realizado, em dois toques ----------------------------------------------------
    ana = entrar_como_ana()
    item = ana.locator("li.item-agenda", has_text="Carla Souza")
    item.wait_for()
    botao = item.get_by_role("button", name="Realizado")
    botao.click()
    item.get_by_role("button", name="Confirmar realizado").click()

    # ---- UC14: a venda já vem preenchida com o preço copiado (RN-15) --------------------------
    formulario = ana.locator("form.form-venda")
    formulario.wait_for()
    assert "Drenagem Linfática" in formulario.inner_text()
    assert formulario.locator("input[inputmode=decimal]").input_value() == "90,00"
    conferir_tela(ana, "painel-venda-sugerida")
    formulario.get_by_role("button", name="Registrar venda").click()
    ana.get_by_text("Venda registrada.").wait_for()

    sessao.refresh_from_db()
    assert sessao.status == S.REALIZADO
    venda = Venda.objects.get()
    assert venda.cliente == carla and venda.valor_cobrado_centavos == 9000 and venda.forma_pagamento == "PIX"


def test_ana_vende_combo_pela_ficha_e_o_realizado_debita_uma_sessao(entrar_como_ana):
    carla = Cliente.objects.create(nome="Carla Souza", celular="+5534999990002")
    mensal = PlanoCombo.objects.get(nome="Combo Mensal")

    # ---- UC14: venda de combo na ficha da cliente ---------------------------------------------
    ana = entrar_como_ana()
    ana.goto(f"/painel/clientes/{carla.id}/")
    ana.get_by_role("button", name="+ Nova venda").click()
    formulario = ana.locator("form.form-venda")
    formulario.wait_for()
    formulario.locator("select").nth(1).select_option(str(mensal.id))
    assert formulario.locator("input[inputmode=decimal]").input_value() == "350,00"
    conferir_tela(ana, "painel-ficha-nova-venda")
    formulario.get_by_role("button", name="Registrar venda").click()
    ana.get_by_text("Movimentos (0)").wait_for()
    combo = ComboCliente.objects.get(cliente=carla)
    assert combo.total_sessoes == 5 and combo.valido_ate == relogio.hoje() + timedelta(days=60)
    conferir_tela(ana, "painel-ficha-combo")

    # ---- UC10: sessão com combo ⇒ realizado debita uma sessão, na mesma transação (D-08) ------
    relaxante = Servico.objects.get(nome="Massagem Relaxante")
    sessao = reservar(cliente=carla, servico=relaxante, inicio=quando(0, "11:00"), origem=Origem.PAINEL, combo_id=combo.id)
    relogio.fixar(quando(0, "12:30"))
    ana.goto("/painel/")
    item = ana.locator("li.item-agenda", has_text="Carla Souza")
    item.wait_for()
    assert "0/5" in item.inner_text()  # seção 11.3: saldo do combo junto do atendimento
    conferir_tela(ana, "painel-agenda-com-combo")
    item.get_by_role("button", name="Realizado").click()
    item.get_by_role("button", name="Confirmar realizado").click()
    ana.get_by_text("Uma sessão do combo foi descontada.").wait_for()

    sessao.refresh_from_db()
    assert sessao.status == S.REALIZADO
    movimento = MovimentoCombo.objects.get(combo=combo)
    assert movimento.tipo == "DEBITO" and movimento.agendamento_id == sessao.id
    ana.reload()
    ana.locator("li.item-agenda", has_text="1/5").wait_for()


def test_ana_recupera_a_senha_pelo_link_do_email(abrir, ana, settings):
    """D-11 (Should): pede o link, abre o endereço que chegou no e-mail, cria a senha e entra."""
    import re

    from django.core import mail

    settings.EMAIL_PROVEDOR = "smtp"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.EMAIL_REMETENTE = "avisos@renove.test"

    pagina = abrir()
    pagina.goto("/recuperar/")
    pagina.fill("#email-link", ana.email)
    pagina.get_by_role("button", name="Enviar link por e-mail").click()
    pagina.get_by_text("o link chega em instantes").wait_for()
    conferir_tela(pagina, "recuperar-senha-link-enviado")

    link = re.search(r"http\S+", mail.outbox[0].body).group()
    pagina.goto(link)
    pagina.wait_for_selector("#passo-link:not([hidden])")
    assert "#link=" not in pagina.url  # o token sai da barra de endereço assim que é lido
    pagina.fill("#nova_senha_link", "SenhaNova#2026")
    conferir_tela(pagina, "recuperar-senha-criar-nova")
    pagina.get_by_role("button", name="Redefinir senha").click()
    pagina.get_by_role("link", name="Ir para o login").click()
    pagina.fill("#email", ana.email)
    pagina.fill("#senha", "SenhaNova#2026")
    pagina.click("button[type=submit]")
    pagina.wait_for_url("**/painel/")


def test_gestao_oferece_os_relatorios_em_csv_e_pdf(entrar_como_ana):
    ana = entrar_como_ana()
    ana.goto("/painel/gestao/")
    botao = ana.get_by_role("link", name="Vendas (PDF)")
    ana.wait_for_function("document.getElementById('pdf-vendas').href.includes('.pdf?de=')")
    conferir_tela(ana, "painel-gestao")
    with ana.expect_download() as baixado:
        botao.click()
    arquivo = baixado.value
    assert arquivo.suggested_filename.startswith("renove-vendas-") and arquivo.suggested_filename.endswith(".pdf")
    with open(arquivo.path(), "rb") as conteudo:
        assert conteudo.read(8) == b"%PDF-1.4"
