/* "+ Agendar" (US-06, UC08): a cliente chamou no WhatsApp e a Ana agenda direto, já CONFIRMADO.
   Escolhe a cliente (busca ou nova), o serviço, o dia e um horário livre; se houver combo aplicável, pode vincular.
   Ao terminar, dispara o evento "agenda:recarregar" (ouvido por painel_agenda.js). */
(function () {
  const U = window.PainelUtil;
  const el = U.el;
  const abrir = document.getElementById("abrir-agendar");
  const area = document.getElementById("area-agendar");
  if (!abrir || !area) return;

  const RELAXANTE = /relaxante/i;

  async function montar() {
    const caixa = el("div", { class: "msg", role: "alert" });
    let cat, hoje;
    try {
      cat = await U.obterCatalogo();
      hoje = (await Renove.api("GET", "/api/painel/hoje")).hoje;
    } catch (erro) { U.tratarErro(erro, caixa); area.append(caixa); return; }

    const estado = { cliente: null, nova: false, horario: null };

    // ---- Cliente ----
    const busca = el("input", { type: "search", placeholder: "Nome ou celular", autocomplete: "off" });
    const resultados = el("div", { class: "resultados" });
    const escolhida = el("p", { class: "escolhida", hidden: "hidden" });
    const trocar = el("button", { type: "button", class: "link-botao", texto: "trocar", hidden: "hidden" });
    const nome = el("input", { type: "text", maxlength: "100", autocomplete: "off" });
    const celular = el("input", { type: "tel", inputmode: "tel", placeholder: "(34) 99999-0000" });
    const blocoNova = el("div", { hidden: "hidden" }, [U.campo("Nome", nome), U.campo("Celular (WhatsApp)", celular)]);
    const botaoNova = el("button", { type: "button", class: "secundario pequeno", texto: "+ Cliente nova" });

    let temporizador = null;
    busca.addEventListener("input", function () {
      clearTimeout(temporizador);
      temporizador = setTimeout(async function () {
        resultados.textContent = "";
        const termo = busca.value.trim();
        if (termo.length < 2) return;
        try {
          const lista = await Renove.api("GET", "/api/clientes?q=" + encodeURIComponent(termo));
          if (!lista.length) resultados.append(el("p", { class: "suave", texto: "Nenhuma cliente encontrada." }));
          lista.slice(0, 8).forEach(function (c) {
            const b = el("button", { type: "button", class: "secundario resultado", texto: c.nome + " · " + U.celular(c.celular) });
            b.addEventListener("click", function () { escolherCliente(c); });
            resultados.append(b);
          });
        } catch (erro) { U.tratarErro(erro, caixa); }
      }, 250);
    });
    function escolherCliente(c) {
      estado.cliente = c;
      estado.nova = false;
      escolhida.textContent = "Cliente: " + c.nome + " · " + U.celular(c.celular) + " ";
      escolhida.append(trocar);
      escolhida.hidden = trocar.hidden = false;
      busca.hidden = true;
      botaoNova.hidden = true;
      blocoNova.hidden = true;
      resultados.textContent = "";
      carregarCombos();
    }
    trocar.addEventListener("click", function () {
      estado.cliente = null;
      escolhida.hidden = true;
      busca.hidden = false;
      botaoNova.hidden = false;
      busca.value = "";
      busca.focus();
      carregarCombos();
    });
    botaoNova.addEventListener("click", function () {
      estado.nova = !estado.nova;
      blocoNova.hidden = !estado.nova;
      busca.hidden = estado.nova;
      resultados.textContent = "";
      botaoNova.textContent = estado.nova ? "Buscar cadastrada" : "+ Cliente nova";
      if (estado.nova) nome.focus();
      carregarCombos();
    });

    // ---- Serviço, dia, horário, combo ----
    const servico = U.select(cat.servicos.map(function (s) { return [s.id, s.nome + " (" + s.duracao_min + " min)"]; }));
    const dia = el("input", { type: "date", value: hoje, min: hoje });
    const grade = el("div", { class: "grade-horarios" });
    const resumoHorario = el("p", { class: "suave", texto: "Escolha um horário." });
    const combo = el("select");
    const blocoCombo = U.campo("Usar combo", combo);
    blocoCombo.hidden = true;
    const preferencia = U.select([["", "Sem preferência"], ["Pedras quentes", "Pedras quentes"], ["Ventosa", "Ventosa"]]);
    const blocoPref = U.campo("Preferência", preferencia);

    function servicoAtual() { return cat.servicos.find(function (s) { return s.id === servico.value; }); }

    async function carregarHorarios() {
      estado.horario = null;
      resumoHorario.textContent = "Escolha um horário.";
      grade.textContent = "Carregando…";
      blocoPref.hidden = !RELAXANTE.test(servicoAtual().nome);
      try {
        const janelas = await Renove.api("GET", "/api/agenda/horarios-livres?servico=" + servico.value + "&data=" + dia.value);
        grade.textContent = "";
        if (!janelas.length) grade.append(el("p", { class: "suave", texto: "Nenhum horário livre neste dia." }));
        janelas.forEach(function (j) {
          const b = el("button", { type: "button", class: "horario", "aria-pressed": "false", texto: U.hora(j.inicio) });
          b.addEventListener("click", function () {
            grade.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", "false"); });
            b.setAttribute("aria-pressed", "true");
            estado.horario = j;
            resumoHorario.textContent = "Horário: " + U.quando(j.inicio) + "–" + U.hora(j.fim);
          });
          grade.append(b);
        });
      } catch (erro) { grade.textContent = ""; U.tratarErro(erro, caixa); }
      carregarCombos();
    }

    async function carregarCombos() {
      combo.textContent = "";
      blocoCombo.hidden = true;
      if (!estado.cliente || estado.nova || !servicoAtual().aceita_combo) return;
      try {
        const lista = await Renove.api("GET", "/api/clientes/" + estado.cliente.id + "/combos?servico=" + servico.value + "&data=" + dia.value);
        if (!lista.length) return;
        lista.forEach(function (c) { combo.append(el("option", { value: c.id, texto: c.nome + " — " + U.saldoTexto(c) })); });
        combo.append(el("option", { value: "", texto: "Não usar combo (sessão avulsa)" }));
        blocoCombo.hidden = false;
      } catch (erro) { U.tratarErro(erro, caixa); }
    }

    servico.addEventListener("change", carregarHorarios);
    dia.addEventListener("change", carregarHorarios);

    const salvar = el("button", { type: "submit", texto: "Agendar" });
    const fechar = el("button", { type: "button", class: "secundario", texto: "Fechar" });
    const form = el("form", { class: "cartao", novalidate: "novalidate" }, [
      el("h2", { texto: "Agendar cliente" }),
      el("p", { class: "suave", texto: "Fica confirmado na hora. Depois, avise a cliente pelo WhatsApp." }),
      el("fieldset", { class: "opcoes" }, [el("legend", { texto: "Cliente" }), busca, resultados, escolhida, botaoNova, blocoNova]),
      U.campo("Serviço", servico), U.campo("Dia", dia), grade, resumoHorario, blocoCombo, blocoPref, caixa,
      el("div", { class: "acoes" }, [salvar, fechar]),
    ]);
    fechar.addEventListener("click", function () { area.textContent = ""; abrir.hidden = false; });

    form.addEventListener("submit", async function (evento) {
      evento.preventDefault();
      Renove.limpar(caixa);
      if (!estado.cliente && !estado.nova) { Renove.mostrar(caixa, "erro", "Escolha a cliente ou cadastre uma nova."); return; }
      if (!estado.horario) { Renove.mostrar(caixa, "erro", "Escolha um horário."); return; }
      const corpo = { servico_id: servico.value, inicio: estado.horario.inicio, preferencia: blocoPref.hidden ? "" : preferencia.value };
      if (estado.nova) { corpo.nome = nome.value.trim(); corpo.celular = celular.value; } else corpo.cliente_id = estado.cliente.id;
      if (!blocoCombo.hidden && combo.value) corpo.combo_id = combo.value;
      salvar.disabled = true;
      try {
        const r = await Renove.api("POST", "/api/agendamentos", corpo);
        area.textContent = "";
        abrir.hidden = false;
        const msg = document.getElementById("msg-agenda");
        Renove.mostrar(msg, "ok", "Agendado: " + r.cliente.nome + ", " + r.servico_nome + ", " + U.quando(r.inicio) + (r.combo_id ? " (combo)." : "."));
        msg.append(el("div", { class: "acoes" }, [U.linkWhatsApp(r.avisar_cliente, "Avisar cliente no WhatsApp")]));
        document.dispatchEvent(new CustomEvent("agenda:recarregar", { detail: { data: r.inicio.slice(0, 10) } }));
      } catch (erro) {
        U.tratarErro(erro, caixa);
        if (erro.codigo === "HORARIO_OCUPADO") carregarHorarios();
      } finally { salvar.disabled = false; }
    });

    area.append(form);
    carregarHorarios();
    busca.focus();
  }

  abrir.addEventListener("click", function () { abrir.hidden = true; area.textContent = ""; montar(); });
})();
