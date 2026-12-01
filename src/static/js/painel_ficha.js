/* T10/T11 — Ficha da cliente: dados, link da Minha área, combos (saldo e movimentos), vendas e histórico.
   O saldo nunca é editado à mão (RN-17): só por venda, débito automático ou estorno com motivo. */
(function () {
  const U = window.PainelUtil;
  const el = U.el;
  const id = (window.location.pathname.match(/clientes\/([0-9a-f-]{36})/) || [])[1];
  const raiz = document.getElementById("ficha");
  const msg = document.getElementById("msg-ficha");
  let hoje = null;

  const SITUACAO = {
    SOLICITADO: "⏳ Aguardando aprovação", CONFIRMADO: "✔ Confirmado", REALIZADO: "✔ Realizado",
    NAO_COMPARECEU: "✖ Faltou", RECUSADO: "✖ Recusado", EXPIRADO: "⌛ Expirado", CANCELADO: "✖ Cancelado",
  };
  const COMBO = { ATIVO: "✔ Ativo", ESGOTADO: "• Esgotado", VENCIDO: "⌛ Vencido", ESTORNADO: "✖ Estornado" };
  const MOTIVO = { REALIZADO: "realizado", FALTA: "falta", CANCELAMENTO_TARDIO: "cancelamento tardio",
    CORRECAO: "correção", MIGRACAO: "migração" };
  const FORMA = { PIX: "Pix", DINHEIRO: "Dinheiro", DEBITO: "Débito", CREDITO: "Crédito" };

  function secao(titulo, filhos) {
    return el("section", { class: "cartao" }, [el("h2", { texto: titulo })].concat(filhos));
  }

  /* Ação com motivo obrigatório (estornos): abre um campo, confirma e chama `executar(motivo)`. */
  function acaoComMotivo(rotulo, placeholder, executar) {
    const botao = el("button", { type: "button", class: "secundario pequeno", texto: rotulo });
    const area = el("div", { class: "acoes" }, [botao]);
    botao.addEventListener("click", function () {
      const motivo = el("input", { type: "text", maxlength: "200", placeholder: placeholder });
      const ok = el("button", { type: "button", class: "pequeno perigo", texto: "Confirmar" });
      const nao = el("button", { type: "button", class: "secundario pequeno", texto: "Voltar" });
      const caixa = el("div", { class: "msg", role: "alert" });
      area.textContent = "";
      area.append(motivo, ok, nao, caixa);
      motivo.focus();
      nao.addEventListener("click", function () { area.textContent = ""; area.append(botao); });
      ok.addEventListener("click", async function () {
        if (!motivo.value.trim()) { Renove.mostrar(caixa, "erro", "Informe o motivo."); return; }
        ok.disabled = true;
        try { await executar(motivo.value.trim()); } catch (erro) { U.tratarErro(erro, caixa); ok.disabled = false; }
      });
    });
    return area;
  }

  function dados(c) {
    const nome = el("input", { type: "text", value: c.nome, maxlength: "100" });
    const celular = el("input", { type: "tel", value: U.celular(c.celular) });
    const email = el("input", { type: "email", value: c.email, maxlength: "120" });
    const obs = el("input", { type: "text", value: c.observacoes, maxlength: "300" });
    const ativo = el("input", { type: "checkbox" });
    ativo.checked = c.ativo;
    const caixa = el("div", { class: "msg", role: "alert" });
    const salvar = el("button", { type: "submit", texto: "Salvar dados" });
    const form = el("form", { novalidate: "novalidate" }, [
      U.campo("Nome", nome), U.campo("Celular (WhatsApp)", celular), U.campo("E-mail", email), U.campo("Observações", obs),
      el("label", { class: "inline" }, [ativo, "Cliente ativa (inativar não apaga o histórico)"]),
      caixa, el("div", { class: "acoes" }, [salvar]),
    ]);
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      Renove.limpar(caixa);
      salvar.disabled = true;
      try {
        await Renove.api("PUT", "/api/clientes/" + id, { nome: nome.value, celular: celular.value, email: email.value.trim(),
          observacoes: obs.value.trim(), ativo: ativo.checked });
        Renove.mostrar(caixa, "ok", "Dados salvos.");
      } catch (erro) { U.tratarErro(erro, caixa); } finally { salvar.disabled = false; }
    });

    // Novo link da Minha área (D-02): invalida o anterior; a Ana manda pelo WhatsApp.
    const caixaLink = el("div", { class: "msg", role: "alert" });
    const gerar = el("button", { type: "button", class: "secundario", texto: c.tem_link_area ? "Gerar novo link da Minha área" : "Gerar link da Minha área" });
    U.confirmarDuasVezes(gerar, c.tem_link_area ? "Confirmar: o link antigo para de funcionar" : "Confirmar", async function () {
      try {
        const r = await Renove.api("POST", "/api/clientes/" + id + "/novo-link");
        Renove.mostrar(caixaLink, "ok", "Link gerado. Envie para a cliente:");
        caixaLink.append(el("div", { class: "link-area", texto: r.link }), el("div", { class: "acoes" }, [U.linkWhatsApp(r.avisar_cliente, "Enviar no WhatsApp")]));
      } catch (erro) { U.tratarErro(erro, caixaLink); }
    });
    // LGPD (RF-31, RN-28): apaga nome, celular e e-mail; atendimentos e vendas ficam, sem identificação.
    const caixaLgpd = el("div", { class: "msg", role: "alert" });
    const anonimizar = el("button", { type: "button", class: "secundario pequeno", texto: "Anonimizar dados (LGPD)" });
    U.confirmarDuasVezes(anonimizar, "Confirmar: não dá para desfazer", async function () {
      try {
        await Renove.api("POST", "/api/clientes/" + id + "/anonimizacao", { confirmar: true });
        window.location.href = "/painel/clientes/";
      } catch (erro) { U.tratarErro(erro, caixaLgpd); }
    });
    return secao(c.nome, [
      el("div", { class: "acoes" }, [U.linkWhatsApp("https://wa.me/" + c.celular.replace(/\D/g, ""), "Conversar no WhatsApp"), gerar]),
      caixaLink, form,
      el("details", { class: "lgpd" }, [el("summary", { texto: "Pedido de exclusão de dados" }),
        el("p", { class: "suave", texto: "Substitui nome, celular e e-mail. Os atendimentos e vendas continuam nos relatórios, sem identificar a cliente." }),
        anonimizar, caixaLgpd]),
    ]);
  }

  function combos(lista, vendas) {
    const filhos = [];
    if (!lista.length) filhos.push(el("p", { class: "suave", texto: "Nenhum combo." }));
    lista.forEach(function (c) {
      const venda = vendas.find(function (v) { return v.combo_id === c.id; });
      const movimentos = el("details", {}, [el("summary", { texto: "Movimentos (" + c.movimentos.length + ")" }),
        el("ul", { class: "movimentos" }, c.movimentos.map(function (m) {
          return el("li", { texto: (m.tipo === "DEBITO" ? "− débito" : "+ estorno") + " · " + (MOTIVO[m.motivo] || m.motivo) +
            (m.agendamento_codigo ? " · atendimento " + m.agendamento_codigo : "") + (m.observacao ? " · " + m.observacao : "") +
            " · " + U.dataBR(m.ocorrido_em) });
        }))]);
      const acoes = [];
      if (c.usadas > 0 && c.status !== "ESTORNADO") {
        acoes.push(acaoComMotivo("Devolver 1 sessão (correção)", "Motivo, ex.: débito lançado a mais", async function (motivo) {
          await Renove.api("POST", "/api/combos/" + c.id + "/estornos", { motivo: motivo });
          Renove.mostrar(msg, "ok", "Sessão devolvida ao combo.");
          carregar();
        }));
      }
      if (venda && !venda.estornada && c.usadas === 0 && c.agendadas === 0) {
        acoes.push(acaoComMotivo("Estornar a venda", "Motivo do estorno", async function (motivo) {
          await Renove.api("POST", "/api/vendas/" + venda.id + "/estorno", { motivo: motivo });
          Renove.mostrar(msg, "ok", "Venda estornada; o combo foi cancelado.");
          carregar();
        }));
      }
      filhos.push(el("article", { class: "item combo-item" + (c.status === "ATIVO" ? "" : " inativo") }, [
        el("strong", { texto: c.nome }), " ", el("span", { class: "etiqueta", texto: COMBO[c.status] || c.status }),
        el("p", { texto: U.saldoTexto(c) }),
        el("p", { class: "suave pequeno", texto: "Comprado em " + U.dataBR(c.comprado_em) }),
        movimentos,
      ].concat(acoes)));
    });
    const nova = el("button", { type: "button", texto: "+ Nova venda" });
    const area = el("div");
    nova.addEventListener("click", async function () {
      nova.hidden = true;
      area.append(await U.formVenda({ clienteId: id, hoje: hoje, tipo: "COMBO",
        aoConcluir: function (v) {
          Renove.mostrar(msg, "ok", "Venda registrada: " + v.descricao + ", " + U.moeda(v.valor_cobrado_centavos) +
            (v.combo ? ". Combo válido até " + U.dataBR(v.combo.valido_ate) + "." : "."));
          carregar();
        },
        aoFechar: function () { nova.hidden = false; } }));
    });
    return secao("Combos", filhos.concat([el("div", { class: "acoes" }, [nova]), area]));
  }

  function listaVendas(vendas) {
    if (!vendas.length) return secao("Vendas", [el("p", { class: "suave", texto: "Nenhuma venda." })]);
    return secao("Vendas", [el("ul", { class: "lista-simples" }, vendas.map(function (v) {
      const desconto = v.valor_cobrado_centavos < v.valor_tabela_centavos ? " (tabela " + U.moeda(v.valor_tabela_centavos) + ": " + v.motivo_desconto + ")" : "";
      const li = el("li", { class: v.estornada ? "estornada" : "" }, [
        el("span", { texto: U.dataBR(v.vendida_em) + " · " + v.descricao + " · " + U.moeda(v.valor_cobrado_centavos) +
          desconto + " · " + (FORMA[v.forma_pagamento] || v.forma_pagamento) + (v.estornada ? " · ✖ estornada: " + v.motivo_estorno : "") }),
      ]);
      if (!v.estornada && v.tipo === "SESSAO_AVULSA") {
        li.append(acaoComMotivo("Estornar", "Motivo do estorno", async function (motivo) {
          await Renove.api("POST", "/api/vendas/" + v.id + "/estorno", { motivo: motivo });
          Renove.mostrar(msg, "ok", "Venda estornada.");
          carregar();
        }));
      }
      return li;
    }))]);
  }

  function historico(ags) {
    if (!ags.length) return secao("Atendimentos", [el("p", { class: "suave", texto: "Nenhum atendimento ainda." })]);
    return secao("Atendimentos", [el("ul", { class: "lista-simples" }, ags.map(function (a) {
      return el("li", { texto: U.quando(a.inicio) + " · " + a.servico_nome + " · " + (SITUACAO[a.status] || a.status) +
        (a.combo_id ? " · combo" : "") + (a.motivo ? " · " + a.motivo : "") });
    }))]);
  }

  async function carregar() {
    try {
      const [c, h] = await Promise.all([Renove.api("GET", "/api/clientes/" + id), Renove.api("GET", "/api/painel/hoje")]);
      hoje = h.hoje;
      document.title = c.nome + " · Renove";
      raiz.textContent = "";
      raiz.append(dados(c), combos(c.combos, c.vendas), listaVendas(c.vendas), historico(c.agendamentos));
    } catch (erro) {
      raiz.textContent = "";
      U.tratarErro(erro, msg);
    }
  }

  carregar();
})();
