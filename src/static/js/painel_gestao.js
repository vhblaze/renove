/* Gestão (Frente 6): lembretes de amanhã (RF-19), indicadores do período (RF-30, US-12), clientes sem retorno,
   despesas (RF-29) e exportação CSV (RF-32). Todos os números vêm calculados do servidor. */
(function () {
  const U = window.PainelUtil;
  const el = U.el;
  const $ = function (id) { return document.getElementById(id); };
  let hoje = null;
  let periodo = { de: null, ate: null };
  let editando = null;

  function somarDias(iso, n) { const p = iso.split("-"); const d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2] + n)); return d.toISOString().slice(0, 10); }
  function fimDoMes(ano, mes) { return new Date(Date.UTC(ano, mes, 0)).toISOString().slice(0, 10); }

  function calcularPeriodo() {
    const [a, m] = hoje.split("-").map(Number);
    const escolha = $("periodo").value;
    $("periodo-livre").hidden = escolha !== "outro";
    if (escolha === "mes") return { de: hoje.slice(0, 8) + "01", ate: fimDoMes(a, m) };
    if (escolha === "mes_passado") {
      const ma = m === 1 ? 12 : m - 1, aa = m === 1 ? a - 1 : a;
      return { de: aa + "-" + String(ma).padStart(2, "0") + "-01", ate: fimDoMes(aa, ma) };
    }
    if (escolha === "semana") {
      const p = hoje.split("-"); const dow = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay();
      const seg = somarDias(hoje, dow === 0 ? -6 : 1 - dow);
      return { de: seg, ate: somarDias(seg, 6) };
    }
    if (escolha === "ano") return { de: a + "-01-01", ate: a + "-12-31" };
    return { de: $("de").value || hoje, ate: $("ate").value || hoje };
  }

  function bloco(titulo, valor, detalhe) {
    return el("div", { class: "indicador" }, [el("span", { class: "rotulo", texto: titulo }), el("strong", { texto: valor }),
      detalhe ? el("span", { class: "suave pequeno", texto: detalhe }) : null]);
  }

  function tabela(titulo, linhas) {
    if (!linhas.length) return el("p", { class: "suave", texto: titulo + ": nada no período." });
    return el("div", {}, [el("h3", { texto: titulo }), el("ul", { class: "lista-simples" }, linhas.map(function (l) {
      return el("li", { texto: l });
    }))]);
  }

  async function carregarIndicadores() {
    periodo = calcularPeriodo();
    const area = $("indicadores");
    Renove.limpar($("msg-indicadores"));
    ["vendas", "despesas", "atendimentos"].forEach(function (t) {
      ["csv", "pdf"].forEach(function (formato) {
        $(formato + "-" + t).href = "/api/exportacoes/" + t + "." + formato + "?de=" + periodo.de + "&ate=" + periodo.ate;
      });
    });
    try {
      const d = await Renove.api("GET", "/api/indicadores?de=" + periodo.de + "&ate=" + periodo.ate);
      area.textContent = "";
      area.append(el("p", { class: "suave", texto: U.dataBR(d.de) + " a " + U.dataBR(d.ate) }));
      if (d.sem_dados) area.append(el("p", { class: "msg aviso", texto: "Sem dados no período." }));
      area.append(el("div", { class: "grade-indicadores" }, [
        bloco("Receita", U.moeda(d.receita_centavos)),
        bloco("Despesas", U.moeda(d.despesas_centavos)),
        bloco("Saldo", (d.saldo_centavos < 0 ? "−" : "") + U.moeda(Math.abs(d.saldo_centavos))),
        bloco("Clientes atendidas", String(d.clientes.atendidas), d.clientes.novas + " novas · " + d.clientes.recorrentes + " recorrentes"),
        bloco("Atendimentos realizados", String(d.atendimentos.realizados)),
        bloco("Faltas", String(d.atendimentos.faltas), d.atendimentos.cancelados + " cancelados"),
      ]));
      area.append(
        tabela("Receita por serviço (avulsas)", d.receita_por_servico.map(function (r) { return r.nome + " — " + r.quantidade + "× — " + U.moeda(r.total_centavos); })),
        tabela("Receita por plano (combos)", d.receita_por_plano.map(function (r) { return r.nome + " — " + r.quantidade + "× — " + U.moeda(r.total_centavos); })),
        tabela("Despesas por categoria", d.despesas_por_categoria.map(function (r) { return r.categoria + " — " + U.moeda(r.total_centavos); }))
      );
      const lista = $("sem-retorno");
      lista.textContent = "";
      if (!d.sem_retorno.length) lista.append(el("p", { class: "suave", texto: "Ninguém: todas voltaram nos últimos 60 dias." }));
      d.sem_retorno.forEach(function (c) {
        lista.append(el("div", { class: "item" }, [
          el("a", { href: "/painel/clientes/" + c.id + "/", texto: c.nome }),
          el("p", { class: "suave", texto: "Último atendimento: " + U.dataBR(c.ultimo_atendimento) + " (" + c.dias + " dias)" }),
          U.linkWhatsApp(c.whatsapp, "Chamar no WhatsApp"),
        ]));
      });
    } catch (erro) { U.tratarErro(erro, $("msg-indicadores")); }
    carregarDespesas();
  }

  async function carregarLembretes() {
    const area = $("lembretes");
    try {
      const r = await Renove.api("GET", "/api/lembretes");
      area.textContent = "";
      area.append(el("p", { class: "suave", texto: "Sessões confirmadas para " + U.dataBR(r.dia) + "." }));
      if (!r.lembretes.length) area.append(el("p", { texto: "Nenhuma sessão confirmada para amanhã." }));
      r.lembretes.forEach(function (l) {
        area.append(el("div", { class: "item" }, [
          el("strong", { texto: U.hora(l.inicio) + " · " + l.cliente }), " — " + l.servico_nome,
          el("div", { class: "acoes" }, [U.linkWhatsApp(l.whatsapp, "Enviar lembrete")]),
        ]));
      });
    } catch (erro) { area.textContent = ""; U.tratarErro(erro, area); }
  }

  async function carregarDespesas() {
    const lista = $("despesas");
    try {
      const [despesas, categorias] = await Promise.all([
        Renove.api("GET", "/api/despesas?de=" + periodo.de + "&ate=" + periodo.ate),
        Renove.api("GET", "/api/despesas/categorias"),
      ]);
      const datalist = $("categorias");
      datalist.textContent = "";
      categorias.forEach(function (c) { datalist.append(el("option", { value: c })); });
      lista.textContent = "";
      if (!despesas.length) lista.append(el("li", { class: "suave", texto: "Nenhuma despesa no período." }));
      despesas.forEach(function (d) {
        const editar = el("button", { type: "button", class: "secundario pequeno", texto: "Editar" });
        const excluir = el("button", { type: "button", class: "secundario pequeno", texto: "Excluir" });
        editar.addEventListener("click", function () {
          editando = d;
          $("despesa-descricao").value = d.descricao;
          $("despesa-categoria").value = d.categoria;
          $("despesa-valor").value = Renove.centavosParaReais(d.valor_centavos);
          $("despesa-data").value = d.data;
          $("salvar-despesa").textContent = "Salvar alteração";
          $("cancelar-edicao").hidden = false;
          $("despesa-descricao").focus();
        });
        U.confirmarDuasVezes(excluir, "Confirmar exclusão", async function () {
          try { await Renove.api("DELETE", "/api/despesas/" + d.id); carregarIndicadores(); }
          catch (erro) { U.tratarErro(erro, $("msg-despesa")); }
        });
        lista.append(el("li", {}, [
          el("span", { texto: U.dataBR(d.data) + " · " + d.descricao + " · " + d.categoria + " · " + U.moeda(d.valor_centavos) }),
          el("div", { class: "acoes" }, [editar, excluir]),
        ]));
      });
    } catch (erro) { U.tratarErro(erro, $("msg-despesa")); }
  }

  function limparFormulario() {
    editando = null;
    $("form-despesa").reset();
    $("despesa-data").value = hoje;
    $("salvar-despesa").textContent = "Adicionar despesa";
    $("cancelar-edicao").hidden = true;
  }

  $("form-despesa").addEventListener("submit", async function (e) {
    e.preventDefault();
    const caixa = $("msg-despesa");
    Renove.limpar(caixa);
    const valor = Renove.reaisParaCentavos($("despesa-valor").value);
    if (!valor) { Renove.mostrar(caixa, "erro", "Informe o valor, ex.: 45,90."); return; }
    const corpo = { descricao: $("despesa-descricao").value.trim(), categoria: $("despesa-categoria").value.trim(),
      valor_centavos: valor, data: $("despesa-data").value };
    try {
      if (editando) await Renove.api("PUT", "/api/despesas/" + editando.id, corpo);
      else await Renove.api("POST", "/api/despesas", corpo);
      Renove.mostrar(caixa, "ok", editando ? "Despesa alterada." : "Despesa adicionada.");
      limparFormulario();
      carregarIndicadores();
    } catch (erro) { U.tratarErro(erro, caixa); }
  });
  $("cancelar-edicao").addEventListener("click", limparFormulario);
  $("periodo").addEventListener("change", carregarIndicadores);
  $("de").addEventListener("change", carregarIndicadores);
  $("ate").addEventListener("change", carregarIndicadores);

  (async function iniciar() {
    try {
      hoje = (await Renove.api("GET", "/api/painel/hoje")).hoje;
      $("despesa-data").value = hoje;
      $("de").value = hoje.slice(0, 8) + "01";
      $("ate").value = hoje;
      carregarLembretes();
      carregarIndicadores();
    } catch (erro) { U.tratarErro(erro, $("msg-indicadores")); }
  })();
})();
