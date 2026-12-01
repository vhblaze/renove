/* Minha área (T05, UC04/UC05). O token está no endereço (/area/<token>/) e só vai ao servidor: nada é
   guardado no aparelho. Se o botão Cancelar aparece ou não, quem decide é o servidor (`pode_cancelar`, RN-27). */
(function () {
  const P = window.Publico;
  const $ = function (id) { return document.getElementById(id); };
  const token = (window.location.pathname.match(/^\/area\/([^/]+)/) || [])[1] || "";
  const base = "/api/publico/area/" + encodeURIComponent(token);
  let dados = null;

  const MENSAGENS = {
    EXPIRADO: "Este pedido não foi confirmado a tempo e o horário foi liberado. Faça um novo pedido ou fale com a Ana.",
    RECUSADO: "A Ana não pôde confirmar este horário. Faça um novo pedido ou fale com ela.",
  };

  function botaoWhatsapp(texto) {
    if (!dados.whatsapp_ana) return null;
    const a = P.el("a", "botao secundario", texto || "Falar com a Ana no WhatsApp");
    a.href = dados.whatsapp_ana;
    a.target = "_blank";
    a.rel = "noopener";
    return a;
  }

  function cartao(item, comAcoes) {
    const c = P.el("article", "cartao agendamento");
    c.append(
      P.el("h3", "", item.servico_nome),
      P.el("p", "quando", P.diaLegivel(item.inicio) + ", das " + P.hora(item.inicio) + " às " + P.hora(item.fim)),
      P.etiquetaSituacao(item.status)
    );
    if (item.preferencia) c.append(P.el("p", "suave", "Preferência: " + item.preferencia));
    c.append(P.el("p", "suave pequeno", "Código " + item.codigo));
    if (MENSAGENS[item.status]) c.append(P.el("p", "msg aviso", MENSAGENS[item.status]));
    if (!comAcoes) return c;

    const acoes = P.el("div", "acoes");
    if (item.pode_cancelar) {
      const botao = P.el("button", "secundario", "Cancelar");
      botao.type = "button";
      botao.addEventListener("click", function () { pedirConfirmacao(c, acoes, item); });
      acoes.append(botao);
    } else if (item.combinar_com_ana) {
      c.append(P.el("p", "msg aviso", "Para cancelar com menos de " + dados.cancelamento_horas + " h, fale com a Ana."));
      const zap = botaoWhatsapp();
      if (zap) acoes.append(zap);
    }
    if (acoes.childNodes.length) c.append(acoes);
    return c;
  }

  /* Confirmação explícita antes de cancelar (RF-06): a ação só acontece no segundo toque. */
  function pedirConfirmacao(cartaoEl, acoes, item) {
    acoes.hidden = true;
    const caixa = P.el("div", "confirmacao");
    caixa.setAttribute("role", "alertdialog");
    caixa.append(P.el("p", "", "Cancelar " + item.servico_nome + " de " + P.quando(item.inicio) + "? O horário será liberado."));
    const sim = P.el("button", "perigo", "Sim, cancelar");
    sim.type = "button";
    const nao = P.el("button", "secundario", "Voltar");
    nao.type = "button";
    const msg = P.el("div", "msg");
    msg.setAttribute("role", "alert");
    const linha = P.el("div", "acoes");
    linha.append(sim, nao);
    caixa.append(linha, msg);
    cartaoEl.append(caixa);
    nao.focus();

    nao.addEventListener("click", function () { caixa.remove(); acoes.hidden = false; });
    sim.addEventListener("click", async function () {
      sim.disabled = nao.disabled = true;
      try {
        await Renove.api("POST", base + "/agendamentos/" + encodeURIComponent(item.codigo) + "/cancelamento");
        Renove.mostrar($("msg-area"), "ok", "Horário cancelado. Ele já está livre para outras pessoas.");
        await carregar();
      } catch (erro) {
        sim.disabled = nao.disabled = false;
        if (erro.codigo === "FORA_DO_PRAZO") {
          Renove.mostrar(msg, "erro", "Cancelamentos com menos de " + dados.cancelamento_horas + " h precisam ser combinados com a Ana.");
          const zap = botaoWhatsapp();
          if (zap) msg.append(zap);
        } else if (erro.codigo === "EXPIRADO" || erro.codigo === "TRANSICAO_INVALIDA") {
          Renove.mostrar(msg, "erro", "A situação deste horário mudou. Atualizando…");
          setTimeout(carregar, 1500);
        } else {
          Renove.mostrar(msg, "erro", Renove.linhasDoErro(erro));
        }
      }
    });
  }

  function desenhar() {
    $("ola").textContent = dados.primeiro_nome ? "Olá, " + dados.primeiro_nome + "!" : "Olá!";

    const proximos = $("proximos");
    proximos.textContent = "";
    if (!dados.proximos.length) {
      proximos.append(P.el("p", "cartao suave", "Você não tem horários marcados."));
    }
    dados.proximos.forEach(function (item) { proximos.append(cartao(item, true)); });

    const anteriores = $("anteriores");
    anteriores.textContent = "";
    dados.anteriores.forEach(function (item) { anteriores.append(cartao(item, false)); });
    $("secao-anteriores").hidden = !dados.anteriores.length;

    // RF-07 / US-03: saldo e validade dos combos.
    const combos = $("combos");
    combos.textContent = "";
    (dados.combos || []).forEach(function (combo) {
      const c = P.el("article", "cartao combo");
      const etiqueta = {
        ATIVO: "✔ Ativo", ESGOTADO: "• Todas as sessões usadas", VENCIDO: "⌛ Vencido",
      }[combo.status] || combo.status;
      c.append(
        P.el("h3", "", combo.nome),
        P.el("span", "situacao " + (combo.status === "ATIVO" ? "confirmado" : "liberado"), etiqueta),
        P.el("p", "", combo.total + " sessões · " + combo.usadas + (combo.usadas === 1 ? " usada · " : " usadas · ") +
          combo.agendadas + (combo.agendadas === 1 ? " agendada · " : " agendadas · ") +
          combo.disponiveis + (combo.disponiveis === 1 ? " disponível" : " disponíveis")),
        P.el("p", "suave", (combo.status === "VENCIDO" ? "Venceu em " : "Válido até ") + P.ddmmaaaa(combo.valido_ate))
      );
      if (combo.status === "VENCIDO" && combo.disponiveis > 0) {
        c.append(P.el("p", "msg aviso", combo.disponiveis + (combo.disponiveis === 1 ? " sessão não usada foi perdida" : " sessões não usadas foram perdidas") + " com o vencimento."));
      }
      combos.append(c);
    });
    $("secao-combos").hidden = !(dados.combos && dados.combos.length);

    const zap = $("whatsapp-ana");
    zap.hidden = !dados.whatsapp_ana;
    if (dados.whatsapp_ana) zap.href = dados.whatsapp_ana;
  }

  async function carregar() {
    try {
      dados = await Renove.api("GET", base);
    } catch (erro) {
      $("carregando").hidden = true;
      $("conteudo-area").hidden = true;
      // Link inválido: nenhuma informação além da orientação (CT-18).
      Renove.mostrar($("msg-area"), "erro", erro.status === 404
        ? "Link inválido. Peça um novo link à Ana."
        : (erro.mensagem || "Não foi possível carregar. Tente de novo."));
      return;
    }
    $("carregando").hidden = true;
    $("conteudo-area").hidden = false;
    desenhar();
  }

  carregar();
})();
