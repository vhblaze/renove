/* Tela T08 — Pedidos pendentes (RF-10, US-04, UC07).
   Monta tudo com textContent (nada de innerHTML: o nome da cliente nunca vira código).
   Aprovar = 2 toques a partir do painel: "Pedidos" e "Aprovar" (RNF-05 pede até 3).
   Recusar exige motivo (CT-15). Toda ação envia a `versao` que a tela mostrou (CT-20). */
(function () {
  const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
  const URGENTE_MIN = 120; // menos de 2 h para expirar: destaque com ícone e texto

  const lista = document.getElementById("lista");
  const resumo = document.getElementById("resumo");
  const msgGeral = document.getElementById("msg-geral");
  let pendentes = 0;

  function el(tag, atributos, filhos) {
    const e = document.createElement(tag);
    Object.entries(atributos || {}).forEach(function ([k, v]) {
      if (k === "texto") e.textContent = v; else e.setAttribute(k, v);
    });
    (filhos || []).forEach(function (f) { if (f) e.append(f); });
    return e;
  }

  /* "2026-11-06T09:00:00-03:00" já vem no fuso do negócio: lemos as partes do texto,
     sem converter pelo fuso do celular (RN-27). */
  function partes(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
    const diaSemana = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).getUTCDay();
    return { dia: m[3], mes: m[2], hora: m[4] + ":" + m[5], semana: DIAS[diaSemana] };
  }

  function quando(pedido) {
    const i = partes(pedido.inicio), f = partes(pedido.fim);
    const semana = i.semana.charAt(0).toUpperCase() + i.semana.slice(1);
    return semana + " " + i.dia + "/" + i.mes + " · " + i.hora + "–" + f.hora;
  }

  function prazo(minutos) {
    if (minutos < 60) return "expira em " + Math.max(minutos, 1) + " min";
    const horas = Math.floor(minutos / 60);
    if (horas < 48) return "expira em " + horas + " h";
    return "expira em " + Math.floor(horas / 24) + " dias";
  }

  /* "+5534999990001" -> "(34) 99999-0001" (formato brasileiro, RNF-18). */
  function celular(e164) {
    const d = e164.replace(/\D/g, "").replace(/^55(?=\d{11}$)/, "");
    return d.length === 11 ? "(" + d.slice(0, 2) + ") " + d.slice(2, 7) + "-" + d.slice(7) : e164;
  }

  function atualizarResumo() {
    resumo.textContent = pendentes === 0
      ? "Nenhum pedido aguardando você."
      : pendentes === 1 ? "1 pedido aguardando você" : pendentes + " pedidos aguardando você";
    if (window.RenovePainel) RenovePainel.atualizarContador();
  }

  function linkWhatsApp(href, texto) {
    return el("a", { class: "botao secundario", href: href, target: "_blank", rel: "noopener", texto: texto });
  }

  /* Conflitos esperados (expirou, outra aba mudou, já foi decidido): avisa e recarrega a lista. */
  const RECARREGAR = ["EXPIRADO", "VERSAO_DESATUALIZADA", "TRANSICAO_INVALIDA", "NAO_ENCONTRADO"];

  function tratarErro(erro, caixa) {
    if (erro.status === 401) { window.location.href = "/entrar/"; return; }
    if (RECARREGAR.indexOf(erro.codigo) >= 0) {
      Renove.mostrar(msgGeral, "erro", [erro.mensagem, "A lista foi atualizada."]);
      carregar();
      return;
    }
    Renove.mostrar(caixa, "erro", Renove.linhasDoErro(erro));
  }

  function concluir(cartao, texto, linkAvisar) {
    cartao.textContent = "";
    const caixa = el("div", { class: "msg ok", role: "status" });
    caixa.textContent = texto;
    cartao.append(caixa, el("div", { class: "acoes" }, [linkWhatsApp(linkAvisar, "Avisar cliente no WhatsApp")]));
    pendentes = Math.max(0, pendentes - 1);
    atualizarResumo();
  }

  function cartaoDoPedido(p) {
    const cartao = el("article", { class: "cartao pedido", "aria-label": "Pedido de " + p.cliente.nome });
    const urgente = p.expira_em_minutos < URGENTE_MIN;
    const caixa = el("div", { class: "msg", role: "alert", "aria-live": "polite" });

    const aprovar = el("button", { type: "button", texto: "Aprovar" });
    const recusar = el("button", { type: "button", class: "secundario", texto: "Recusar" });

    const idMotivo = "motivo-" + p.id;
    const motivo = el("input", { type: "text", id: idMotivo, maxlength: "200", required: "required",
      placeholder: "Ex.: tenho um curso nesse horário" });
    const confirmar = el("button", { type: "submit", texto: "Confirmar recusa" });
    const voltar = el("button", { type: "button", class: "secundario", texto: "Voltar" });
    // novalidate: quem avisa da falta de motivo é a nossa mensagem (pt-BR, com ícone), não o balão do navegador.
    const formRecusa = el("form", { class: "recusa", hidden: "hidden", novalidate: "novalidate" }, [
      el("label", { for: idMotivo, texto: "Motivo da recusa (obrigatório)" }), motivo,
      el("div", { class: "acoes" }, [confirmar, voltar]),
    ]);

    // Combo (D-06, RN-16): se a cliente tem combo que cobre este atendimento, já vem escolhido o que vence primeiro.
    const idCombo = "combo-" + p.id;
    const combo = el("select", { id: idCombo });
    const blocoCombo = el("div", { class: "campo", hidden: "hidden" }, [el("label", { for: idCombo, texto: "Usar combo" }), combo]);
    Renove.api("GET", "/api/clientes/" + p.cliente.id + "/combos?servico=" + p.servico_id + "&data=" + p.inicio.slice(0, 10))
      .then(function (lista) {
        if (!lista.length) return;
        lista.forEach(function (c) { combo.append(el("option", { value: c.id, texto: c.nome + " — " + PainelUtil.saldoTexto(c) })); });
        combo.append(el("option", { value: "", texto: "Não usar combo (sessão avulsa)" }));
        blocoCombo.hidden = false;
      })
      .catch(function () { /* sem combos: aprova como avulsa */ });

    // Linhas opcionais (preferência, observação) chegam como null: append(null) escreveria "null" na tela.
    const linhas = [
      el("div", { class: "quando", texto: quando(p) }),
      el("span", { class: "prazo" + (urgente ? " urgente" : ""),
        texto: (urgente ? "⚠ " : "⏳ ") + prazo(p.expira_em_minutos) }),
      el("div", { class: "linha" }, [el("strong", { texto: p.cliente.nome }), " — " + p.servico_nome]),
      p.preferencia ? el("div", { class: "linha suave", texto: "Preferência: " + p.preferencia }) : null,
      p.observacao ? el("div", { class: "linha suave", texto: "Obs.: " + p.observacao }) : null,
      el("div", { class: "linha suave", texto: celular(p.cliente.celular) + " · pedido " + p.codigo }),
      caixa,
      blocoCombo,
      el("div", { class: "acoes" }, [aprovar, recusar, linkWhatsApp(p.whatsapp, "WhatsApp")]),
      formRecusa,
    ];
    cartao.append(...linhas.filter(Boolean));

    aprovar.addEventListener("click", async function () {
      Renove.limpar(caixa);
      aprovar.disabled = recusar.disabled = true;
      try {
        const corpo = { versao: p.versao };
        if (!blocoCombo.hidden && combo.value) corpo.combo_id = combo.value;
        const r = await Renove.api("POST", "/api/solicitacoes/" + p.id + "/aprovacao", corpo);
        concluir(cartao, "Aprovado: " + p.cliente.nome + ", " + p.servico_nome + ", " + quando(r) + (r.combo_id ? " (combo)." : "."),
          r.avisar_cliente);
      } catch (erro) {
        tratarErro(erro, caixa);
        aprovar.disabled = recusar.disabled = false;
      }
    });

    recusar.addEventListener("click", function () {
      formRecusa.hidden = false;
      motivo.focus();
    });
    voltar.addEventListener("click", function () {
      formRecusa.hidden = true;
      Renove.limpar(caixa);
    });

    formRecusa.addEventListener("submit", async function (evento) {
      evento.preventDefault();
      Renove.limpar(caixa);
      const texto = motivo.value.trim();
      if (!texto) { Renove.mostrar(caixa, "erro", "Informe o motivo da recusa."); motivo.focus(); return; }
      confirmar.disabled = true;
      try {
        const r = await Renove.api("POST", "/api/solicitacoes/" + p.id + "/recusa", { versao: p.versao, motivo: texto });
        concluir(cartao, "Recusado: " + p.cliente.nome + ", " + quando(r) + ". O horário voltou para o site.",
          r.avisar_cliente);
      } catch (erro) {
        tratarErro(erro, caixa);
        confirmar.disabled = false;
      }
    });

    return cartao;
  }

  async function carregar() {
    try {
      const pedidos = await Renove.api("GET", "/api/solicitacoes");
      lista.textContent = "";
      pendentes = pedidos.length;
      atualizarResumo();
      if (!pedidos.length) {
        lista.append(el("div", { class: "cartao vazio" }, [
          el("p", { texto: "✔ Tudo em dia! Nenhum pedido para decidir agora." }),
        ]));
        return;
      }
      pedidos.forEach(function (p) { lista.append(cartaoDoPedido(p)); });
    } catch (erro) {
      if (erro.status === 401) { window.location.href = "/entrar/"; return; }
      resumo.textContent = "";
      Renove.mostrar(msgGeral, "erro", Renove.linhasDoErro(erro));
    }
  }

  document.getElementById("atualizar").addEventListener("click", function () {
    Renove.limpar(msgGeral);
    carregar();
  });
  carregar();
})();
