/* Utilidades das telas da Ana (Frentes 4 e 5). Tudo com textContent: nome de cliente nunca vira código.
   Datas chegam do servidor já no fuso do negócio (RN-27): só recortamos o texto. Dinheiro em centavos. */
window.PainelUtil = (function () {
  const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
  const FORMAS = [["PIX", "Pix"], ["DINHEIRO", "Dinheiro"], ["DEBITO", "Cartão de débito"], ["CREDITO", "Cartão de crédito"]];

  function el(tag, atributos, filhos) {
    const e = document.createElement(tag);
    Object.entries(atributos || {}).forEach(function ([k, v]) {
      if (v === null || v === undefined || v === false) return;
      if (k === "texto") e.textContent = v; else e.setAttribute(k, v);
    });
    (filhos || []).forEach(function (f) { if (f !== null && f !== undefined && f !== false) e.append(f); });
    return e;
  }

  function moeda(centavos) {
    const reais = Math.floor(centavos / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return "R$ " + reais + "," + String(centavos % 100).padStart(2, "0");
  }
  function dataBR(iso) { return iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(0, 4); }
  function ddmm(iso) { return iso.slice(8, 10) + "/" + iso.slice(5, 7); }
  function hora(iso) { return iso.slice(11, 16); }
  function semana(iso) {
    const p = iso.slice(0, 10).split("-");
    return DIAS[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
  }
  function quando(iso) { return semana(iso) + " " + ddmm(iso) + " " + hora(iso); }
  function celular(e164) {
    const d = (e164 || "").replace(/\D/g, "").replace(/^55(?=\d{11}$)/, "");
    return d.length === 11 ? "(" + d.slice(0, 2) + ") " + d.slice(2, 7) + "-" + d.slice(7) : e164;
  }

  function saldoTexto(c) {
    return c.disponiveis + (c.disponiveis === 1 ? " disponível" : " disponíveis") + " · " + c.usadas + " de " + c.total +
      " usadas" + (c.agendadas ? " · " + c.agendadas + " agendada" + (c.agendadas > 1 ? "s" : "") : "") +
      " · até " + dataBR(c.valido_ate);
  }

  function tratarErro(erro, caixa) {
    if (erro.status === 401) { window.location.href = "/entrar/"; return; }
    Renove.mostrar(caixa, "erro", Renove.linhasDoErro(erro));
  }

  function linkWhatsApp(href, texto) {
    return el("a", { class: "botao secundario", href: href, target: "_blank", rel: "noopener", texto: texto || "Avisar no WhatsApp" });
  }

  let catalogo = null;
  async function obterCatalogo() {
    if (!catalogo) {
      const [servicos, planos] = await Promise.all([
        Renove.api("GET", "/api/servicos?ativo=true"), Renove.api("GET", "/api/planos?ativo=true"),
      ]);
      catalogo = { servicos: servicos, planos: planos };
    }
    return catalogo;
  }

  let contador = 0;
  function novoId(prefixo) { contador += 1; return prefixo + "-" + contador; }

  function campo(rotulo, entrada, ajuda) {
    const id = entrada.id || novoId("campo");
    entrada.id = id;
    return el("div", { class: "campo" }, [el("label", { for: id, texto: rotulo }), entrada,
      ajuda ? el("p", { class: "suave pequeno", texto: ajuda }) : null]);
  }

  function select(opcoes, valor) {
    const s = el("select");
    opcoes.forEach(function ([v, t]) { const o = el("option", { value: v, texto: t }); if (v === valor) o.selected = true; s.append(o); });
    return s;
  }

  /* Formulário de venda (UC14, RF-24). `opcoes`:
     { clienteId, tipo?: "COMBO"|"SESSAO_AVULSA", agendamentoId?, descricao?, valorCentavos?, hoje, aoConcluir(venda) } */
  async function formVenda(opcoes) {
    const cat = await obterCatalogo();
    const caixa = el("div", { class: "msg", role: "alert" });
    const fixoAvulsa = !!opcoes.agendamentoId;
    const tipo = select([["COMBO", "Combo"], ["SESSAO_AVULSA", "Sessão avulsa"]], opcoes.tipo || "COMBO");
    const plano = select(cat.planos.map(function (p) {
      return [p.id, p.nome + " — " + p.quantidade_sessoes + " sessões, " + p.validade_dias + " dias, " + moeda(p.preco_centavos)];
    }));
    const servico = select(cat.servicos.map(function (s) { return [s.id, s.nome + " — " + moeda(s.preco_avulso_centavos)]; }));
    const forma = select(FORMAS, "PIX");
    const valor = el("input", { type: "text", inputmode: "decimal", autocomplete: "off" });
    const motivo = el("input", { type: "text", maxlength: "120", placeholder: "Ex.: promoção Dia das Mães" });
    const data = el("input", { type: "date", value: opcoes.hoje, max: opcoes.hoje });
    const usadas = el("input", { type: "number", min: "0", max: "20", value: "0" });
    const blocoMotivo = campo("Motivo do desconto (obrigatório quando cobra menos)", motivo);
    const blocoPlano = campo("Plano", plano);
    const blocoServico = campo("Serviço", servico);
    const implantacao = el("details", { class: "implantacao" }, [
      el("summary", { texto: "Combo comprado antes do sistema (implantação)" }),
      campo("Data da compra original", data),
      campo("Sessões já usadas", usadas, "Cada uma vira um débito “migração”, para o saldo bater com o caderno."),
    ]);

    function tabela() {
      if (fixoAvulsa) return opcoes.valorCentavos;
      if (tipo.value === "COMBO") return cat.planos.find(function (p) { return p.id === plano.value; }).preco_centavos;
      return cat.servicos.find(function (s) { return s.id === servico.value; }).preco_avulso_centavos;
    }
    function atualizar() {
      const combo = tipo.value === "COMBO" && !fixoAvulsa;
      blocoPlano.hidden = !combo;
      blocoServico.hidden = combo || fixoAvulsa;
      implantacao.hidden = !combo;
      valor.value = Renove.centavosParaReais(tabela());
      blocoMotivo.hidden = true;
    }
    valor.addEventListener("input", function () {
      const c = Renove.reaisParaCentavos(valor.value);
      blocoMotivo.hidden = !(c !== null && c < tabela());
    });
    [tipo, plano, servico].forEach(function (s) { s.addEventListener("change", atualizar); });

    const salvar = el("button", { type: "submit", texto: "Registrar venda" });
    const fechar = el("button", { type: "button", class: "secundario", texto: "Fechar" });
    const form = el("form", { class: "cartao form-venda", novalidate: "novalidate" }, [
      el("h3", { texto: fixoAvulsa ? "Registrar venda: " + opcoes.descricao : "Nova venda" }),
      fixoAvulsa ? null : campo("Tipo", tipo),
      blocoPlano, blocoServico,
      campo("Forma de pagamento", forma),
      campo("Valor cobrado (R$)", valor),
      blocoMotivo, implantacao, caixa,
      el("div", { class: "acoes" }, [salvar, fechar]),
    ]);
    atualizar();
    fechar.addEventListener("click", function () { form.remove(); if (opcoes.aoFechar) opcoes.aoFechar(); });
    form.addEventListener("submit", async function (evento) {
      evento.preventDefault();
      Renove.limpar(caixa);
      const centavos = Renove.reaisParaCentavos(valor.value);
      if (centavos === null) { Renove.mostrar(caixa, "erro", "Valor inválido. Use, por exemplo, 90,00."); return; }
      const corpo = {
        cliente_id: opcoes.clienteId,
        tipo: fixoAvulsa ? "SESSAO_AVULSA" : tipo.value,
        forma_pagamento: forma.value,
        valor_cobrado_centavos: centavos,
        motivo_desconto: motivo.value.trim(),
      };
      if (fixoAvulsa) corpo.agendamento_id = opcoes.agendamentoId;
      else if (tipo.value === "COMBO") {
        corpo.plano_id = plano.value;
        if (implantacao.open) { corpo.vendida_em = data.value; corpo.sessoes_ja_usadas = parseInt(usadas.value || "0", 10); }
      } else corpo.servico_id = servico.value;
      salvar.disabled = true;
      try {
        const venda = await Renove.api("POST", "/api/vendas", corpo);
        opcoes.aoConcluir(venda);
      } catch (erro) { tratarErro(erro, caixa); } finally { salvar.disabled = false; }
    });
    return form;
  }

  /* Dois toques para ações sem volta (seção 9: confirmar antes de marcar falta, estornar...). */
  function confirmarDuasVezes(botao, textoConfirmar, acao) {
    const original = botao.textContent;
    let armado = false;
    botao.addEventListener("click", async function () {
      if (!armado) {
        armado = true;
        botao.textContent = textoConfirmar;
        botao.classList.add("perigo");
        setTimeout(function () { armado = false; botao.textContent = original; botao.classList.remove("perigo"); }, 5000);
        return;
      }
      botao.disabled = true;
      try { await acao(); } finally { botao.disabled = false; armado = false; botao.textContent = original; botao.classList.remove("perigo"); }
    });
  }

  return { el, moeda, dataBR, ddmm, hora, quando, celular, saldoTexto, tratarErro, linkWhatsApp, obterCatalogo,
    campo, select, formVenda, confirmarDuasVezes, novoId };
})();
