/* Tela T14 — Configuração (RF-23, RF-28). Monta tudo com textContent/value (nada de innerHTML). */
(function () {
  const DIAS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
  const PARAMETROS = [
    ["intervalo_min", "Intervalo entre atendimentos (min)"],
    ["grade_min", "Grade de inícios (min)"],
    ["antecedencia_pedido_horas", "Antecedência mínima para pedir pelo site (h)"],
    ["horizonte_dias", "Horizonte para pedir pelo site (dias)"],
    ["expiracao_pedido_horas", "Expiração do pedido após criado (h)"],
    ["expiracao_antes_inicio_horas", "Expiração do pedido antes do início (h)"],
    ["cancelamento_sem_prejuizo_horas", "Cancelar sem prejuízo até (h antes)"],
    ["limite_pedidos_celular", "Limite de pedidos futuros por celular (site)"],
    ["retencao_meses", "Retenção de dados de clientes inativas (meses)"],
  ];

  function el(tag, atributos, filhos) {
    const e = document.createElement(tag);
    Object.entries(atributos || {}).forEach(function ([k, v]) {
      if (k === "texto") e.textContent = v; else e.setAttribute(k, v);
    });
    (filhos || []).forEach(function (f) { e.append(f); });
    return e;
  }

  function campo(rotulo, input) {
    const id = "c" + Math.random().toString(36).slice(2, 9);
    input.id = id;
    return el("div", {}, [el("label", { for: id, texto: rotulo }), input]);
  }

  function caixaCheck(rotulo, marcado) {
    const input = el("input", { type: "checkbox" });
    input.checked = marcado;
    return { input, rotulo: el("label", { class: "inline" }, [input, rotulo]) };
  }

  function executar(botao, caixa, tarefa, textoOk) {
    Renove.limpar(caixa);
    botao.disabled = true;
    return tarefa()
      .then(function () { Renove.mostrar(caixa, "ok", textoOk); return true; })
      .catch(function (erro) {
        if (erro.status === 401) { window.location.href = "/entrar/"; return false; }
        Renove.mostrar(caixa, "erro", Renove.linhasDoErro(erro));
        return false;
      })
      .finally(function () { botao.disabled = false; });
  }

  /* ---------- Funcionamento ---------- */
  const blocoFunc = document.getElementById("funcionamento");
  let camposFunc = []; // [{ dia_semana, inicio: <input>, fim: <input> }] do que está na tela

  function coletarFuncionamento() {
    return camposFunc.map(function (c) {
      return { dia_semana: c.dia_semana, inicio: c.inicio.value, fim: c.fim.value };
    });
  }

  /* Redesenha a seção inteira a partir de uma lista de períodos. */
  function desenharFuncionamento(periodos) {
    blocoFunc.textContent = "";
    camposFunc = [];
    DIAS.forEach(function (nome, dia) {
      const bloco = el("div", { class: "dia" }, [el("h3", { texto: nome })]);
      const doDia = periodos.filter(function (p) { return p.dia_semana === dia; });
      doDia.forEach(function (p) {
        const inicio = el("input", { type: "time", "aria-label": "Abre às, " + nome });
        const fim = el("input", { type: "time", "aria-label": "Fecha às, " + nome });
        inicio.value = p.inicio;
        fim.value = p.fim;
        const campos = { dia_semana: dia, inicio, fim };
        camposFunc.push(campos);
        const remover = el("button", { type: "button", class: "secundario", "aria-label": "Remover período de " + nome, texto: "✕" });
        remover.addEventListener("click", function () {
          desenharFuncionamento(coletarFuncionamento().filter(function (_, i) { return camposFunc[i] !== campos; }));
        });
        bloco.append(el("div", { class: "periodo" }, [inicio, el("span", { texto: "às" }), fim, remover]));
      });
      if (!doDia.length) bloco.append(el("div", { class: "fechado", texto: "Fechado" }));
      const adicionar = el("button", { type: "button", class: "secundario", texto: "+ período" });
      adicionar.addEventListener("click", function () {
        desenharFuncionamento(coletarFuncionamento().concat([{ dia_semana: dia, inicio: "08:00", fim: "20:00" }]));
      });
      bloco.append(adicionar);
      blocoFunc.append(bloco);
    });
  }

  document.getElementById("salvar-funcionamento").addEventListener("click", function (e) {
    executar(e.currentTarget, document.getElementById("msg-funcionamento"), function () {
      return Renove.api("PUT", "/api/configuracao", { funcionamento: coletarFuncionamento() });
    }, "Funcionamento salvo.");
  });

  /* ---------- Parâmetros ---------- */
  const blocoParam = document.getElementById("parametros");
  const entradasParam = {};

  function carregarParametros(cfg) {
    blocoParam.textContent = "";
    PARAMETROS.forEach(function ([nome, rotulo]) {
      const input = el("input", { type: "number", inputmode: "numeric", min: "0" });
      input.value = cfg[nome];
      entradasParam[nome] = input;
      blocoParam.append(campo(rotulo, input));
    });
    const whats = el("input", { type: "text", inputmode: "tel", placeholder: "(34) 99999-0000" });
    whats.value = cfg.whatsapp_ana ? formatarCelular(cfg.whatsapp_ana) : "";
    entradasParam.whatsapp_ana = whats;
    blocoParam.append(campo("WhatsApp da Ana (botões de mensagem)", whats));
    const email = el("input", { type: "email", inputmode: "email" });
    email.value = cfg.email_avisos || "";
    entradasParam.email_avisos = email;
    blocoParam.append(campo("E-mail para avisos de novos pedidos", email));
    // RF-20 (Could): lembrete automático por e-mail 24 h antes, para clientes com e-mail.
    const lembrete = el("input", { type: "checkbox", id: "lembrete-email" });
    lembrete.checked = !!cfg.lembrete_email_ativo;
    entradasParam.lembrete_email_ativo = lembrete;
    const rotulo = el("label", { class: "inline", for: "lembrete-email" });
    rotulo.append(lembrete, "Mandar lembrete por e-mail 24 h antes (para clientes com e-mail)");
    blocoParam.append(rotulo);
    blocoParam.append(el("p", { class: "suave", texto: "Fuso horário: " + cfg.fuso_horario + " (definido na implantação)." }));
  }

  function formatarCelular(e164) {
    const d = e164.replace(/\D/g, "").replace(/^55/, "");
    return d.length === 11 ? "(" + d.slice(0, 2) + ") " + d.slice(2, 7) + "-" + d.slice(7) : e164;
  }

  document.getElementById("salvar-parametros").addEventListener("click", function (e) {
    const corpo = {};
    PARAMETROS.forEach(function ([nome]) { corpo[nome] = parseInt(entradasParam[nome].value, 10); });
    corpo.whatsapp_ana = entradasParam.whatsapp_ana.value.trim();
    corpo.email_avisos = entradasParam.email_avisos.value.trim();
    corpo.lembrete_email_ativo = entradasParam.lembrete_email_ativo.checked;
    executar(e.currentTarget, document.getElementById("msg-parametros"), function () {
      return Renove.api("PUT", "/api/configuracao", corpo);
    }, "Regras e contato salvos.");
  });

  /* ---------- Feed .ics para o Google Agenda (RF-21) ---------- */
  const feedSituacao = document.getElementById("feed-situacao");
  const feedLink = document.getElementById("feed-link");
  const feedDesligar = document.getElementById("feed-desligar");
  const msgFeed = document.getElementById("msg-feed");
  function mostrarFeed(r) {
    feedSituacao.textContent = r.ativo ? "✔ Endereço ativo." : "Desligado.";
    feedDesligar.hidden = !r.ativo;
    feedLink.hidden = !r.url;
    feedLink.textContent = r.url || "";
    document.getElementById("feed-gerar").textContent = r.ativo ? "Gerar novo endereço" : "Gerar endereço";
  }
  document.getElementById("feed-gerar").addEventListener("click", async function () {
    Renove.limpar(msgFeed);
    try { mostrarFeed(await Renove.api("POST", "/api/configuracao/feed-ics")); Renove.mostrar(msgFeed, "ok", "Copie o endereço acima e cole no Google Agenda."); }
    catch (erro) { Renove.mostrar(msgFeed, "erro", Renove.linhasDoErro(erro)); }
  });
  feedDesligar.addEventListener("click", async function () {
    try { mostrarFeed(await Renove.api("DELETE", "/api/configuracao/feed-ics")); } catch (erro) { Renove.mostrar(msgFeed, "erro", Renove.linhasDoErro(erro)); }
  });
  Renove.api("GET", "/api/configuracao/feed-ics").then(mostrarFeed).catch(function () {});

  /* ---------- Serviços e planos (mesmo desenho) ---------- */
  function montarLista(config) {
    const bloco = document.getElementById(config.bloco);
    const caixa = document.getElementById(config.msg);

    function desenharItem(dados) {
      const novo = !dados.id;
      const nome = el("input", { type: "text", maxlength: "60" });
      nome.value = dados.nome || "";
      const campos = config.campos.map(function (c) {
        const input = el("input", { type: c.tipo, inputmode: c.tipo === "number" ? "numeric" : "text" });
        input.value = c.ler(dados);
        return { c, input };
      });
      const ativo = caixaCheck("Ativo (aparece no site)", dados.ativo !== false);
      const extra = config.checks.map(function (k) { return { k, ...caixaCheck(k.rotulo, novo ? k.padrao : dados[k.nome]) }; });
      const salvar = el("button", { type: "button", texto: novo ? "Criar" : "Salvar" });

      const filhos = [campo("Nome", nome)];
      campos.forEach(function (x) { filhos.push(campo(x.c.rotulo, x.input)); });
      extra.forEach(function (x) { filhos.push(x.rotulo); });
      filhos.push(ativo.rotulo, el("div", { class: "acoes" }, [salvar]));
      const cartao = el("div", { class: "item" + (dados.ativo === false ? " inativo" : "") }, filhos);
      if (dados.ativo === false) cartao.prepend(el("span", { class: "etiqueta", texto: "Inativo" }));

      salvar.addEventListener("click", function () {
        const corpo = { nome: nome.value.trim(), ativo: ativo.input.checked };
        let invalido = null;
        campos.forEach(function (x) {
          const valor = x.c.escrever(x.input.value);
          if (valor === null || Number.isNaN(valor)) invalido = x.c.rotulo; else corpo[x.c.nome] = valor;
        });
        extra.forEach(function (x) { corpo[x.k.nome] = x.input.checked; });
        if (invalido) { Renove.mostrar(caixa, "erro", "Confira o campo: " + invalido); return; }
        executar(salvar, caixa, function () {
          return Renove.api(novo ? "POST" : "PUT", novo ? config.url : config.url + "/" + dados.id, corpo)
            .then(recarregar);
        }, novo ? "Criado." : "Salvo.");
      });
      return cartao;
    }

    function desenhar(lista) {
      bloco.textContent = "";
      lista.forEach(function (d) { bloco.append(desenharItem(d)); });
    }
    function recarregar() { return Renove.api("GET", config.url).then(desenhar); }

    document.getElementById(config.botaoNovo).addEventListener("click", function () {
      const item = desenharItem({});
      bloco.append(item);
      item.querySelector("input").focus();
    });
    return recarregar;
  }

  const inteiro = function (nome, rotulo) {
    return { nome, rotulo, tipo: "number", ler: function (d) { return d[nome] === undefined ? "" : d[nome]; }, escrever: function (v) { return v === "" ? null : parseInt(v, 10); } };
  };
  const dinheiro = function (nome, rotulo) {
    return { nome, rotulo, tipo: "text", ler: function (d) { return d[nome] === undefined ? "" : Renove.centavosParaReais(d[nome]); }, escrever: Renove.reaisParaCentavos };
  };

  const carregarServicos = montarLista({
    url: "/api/servicos", bloco: "servicos", msg: "msg-servicos", botaoNovo: "novo-servico",
    campos: [inteiro("duracao_min", "Duração (min)"), dinheiro("preco_avulso_centavos", "Preço avulso (R$)")],
    checks: [{ nome: "aceita_combo", rotulo: "Aceita combo", padrao: true }],
  });
  const carregarPlanos = montarLista({
    url: "/api/planos", bloco: "planos", msg: "msg-planos", botaoNovo: "novo-plano",
    campos: [inteiro("quantidade_sessoes", "Sessões"), inteiro("validade_dias", "Validade (dias)"), dinheiro("preco_centavos", "Preço (R$)")],
    checks: [],
  });

  /* ---------- Início ---------- */
  Renove.api("GET", "/api/configuracao")
    .then(function (cfg) { desenharFuncionamento(cfg.funcionamento); carregarParametros(cfg); })
    .then(carregarServicos)
    .then(carregarPlanos)
    .catch(function (erro) {
      if (erro.status === 401) { window.location.href = "/entrar/"; return; }
      Renove.mostrar(document.getElementById("msg-funcionamento"), "erro", Renove.linhasDoErro(erro));
    });
})();
