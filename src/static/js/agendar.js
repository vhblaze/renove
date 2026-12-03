/* Pedido de horário pelo site (T02 → T03 → T04, UC02). Três passos numa página só: assim, depois de um
   conflito (409), a cliente volta aos horários SEM perder o que digitou (UC02 A2). */
(function () {
  const P = window.Publico;
  const $ = function (id) { return document.getElementById(id); };

  const estado = {
    catalogo: null,
    servico: null,   // objeto do catálogo
    dia: null,       // "AAAA-MM-DD"
    horario: null,   // { inicio, fim }
    chave: null,     // Idempotency-Key do formulário aberto
    vagas: {},       // "servico|AAAA-MM-DD" -> quantidade de horários livres (faixa de dias)
    faixaDe: null,   // primeiro dia mostrado na faixa
  };

  const RELAXANTE = /relaxante/i; // D-09: só a Relaxante tem preferência de técnica

  // ---- Navegação entre passos ------------------------------------------------------------------

  function mostrarPasso(passo) {
    $("passo-horario").hidden = passo !== "horario";
    $("passo-dados").hidden = passo !== "dados";
    $("passo-enviado").hidden = passo !== "enviado";
    const etapaAtual = { horario: estado.servico ? 2 : 1, dados: 3, enviado: 3 }[passo];
    document.querySelectorAll(".trilha li").forEach(function (li) {
      if (Number(li.dataset.etapa) === etapaAtual) li.setAttribute("aria-current", "step");
      else li.removeAttribute("aria-current");
    });
    document.querySelector(".trilha").hidden = passo === "enviado";
    window.scrollTo(0, 0);
  }

  // ---- Passos 1 e 2: serviço, dia e horário ----------------------------------------------------

  function desenharServicos() {
    const lista = $("lista-servicos");
    lista.textContent = "";
    estado.catalogo.servicos.forEach(function (s) {
      const rotulo = P.el("label", "opcao-servico");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "servico";
      radio.value = s.id;
      radio.checked = estado.servico && estado.servico.id === s.id;
      radio.addEventListener("change", function () {
        estado.servico = s;
        estado.horario = null;
        mostrarPasso("horario");
        carregarHorarios();
      });
      const texto = P.el("span", "opcao-texto");
      texto.append(P.el("strong", "", s.nome), P.el("span", "suave", P.duracao(s.duracao_min) + " · " + P.moeda(s.preco_centavos)));
      rotulo.append(radio, texto);
      lista.append(rotulo);
    });
    if (!estado.catalogo.servicos.length) lista.append(P.el("p", "suave", "Nenhum serviço disponível no momento."));
  }

  function desenharDia() {
    const c = estado.catalogo;
    $("dia-texto").textContent = (estado.dia === c.hoje ? "Hoje, " : "") + P.diaLegivel(estado.dia);
    $("dia-input").value = estado.dia;
    $("dia-anterior").disabled = estado.dia <= c.hoje;
    $("dia-seguinte").disabled = estado.dia >= c.ultimo_dia;
    desenharFaixa();
  }

  const DIAS_CURTOS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
  const DIAS_NA_FAIXA = 14;

  /* Faixa com os próximos dias: um toque troca o dia. A janela acompanha o dia escolhido. */
  function desenharFaixa() {
    const c = estado.catalogo;
    const faixa = $("faixa-dias");
    faixa.textContent = "";
    let primeiro = c.hoje;
    while (P.somarDias(primeiro, DIAS_NA_FAIXA - 1) < estado.dia) primeiro = P.somarDias(primeiro, 7);
    estado.faixaDe = primeiro;
    for (let i = 0; i < DIAS_NA_FAIXA; i++) {
      const dia = P.somarDias(primeiro, i);
      if (dia > c.ultimo_dia) break;
      const semana = dia === c.hoje ? "hoje" : DIAS_CURTOS[new Date(dia + "T12:00:00Z").getUTCDay()];
      const botao = P.el("button", "dia-chip");
      botao.type = "button";
      botao.append(P.el("span", "", semana), P.el("strong", "", dia.slice(8, 10)));
      botao.dataset.dia = dia;
      botao.dataset.rotulo = (dia === c.hoje ? "Hoje, " : "") + P.diaLegivel(dia);
      botao.setAttribute("aria-label", botao.dataset.rotulo);
      botao.setAttribute("aria-pressed", String(dia === estado.dia));
      botao.addEventListener("click", function () { mudarDia(dia); });
      faixa.append(botao);
      if (dia === estado.dia) setTimeout(function () { botao.scrollIntoView({ block: "nearest", inline: "nearest" }); }, 0);
    }
  }

  /* Marca na faixa os dias com e sem horário (texto no rótulo + forma, não só cor). */
  function pintarVagas() {
    if (!estado.servico) return;
    document.querySelectorAll("#faixa-dias .dia-chip").forEach(function (botao) {
      const n = estado.vagas[estado.servico.id + "|" + botao.dataset.dia];
      if (n === undefined) return;
      botao.classList.toggle("sem-vaga", n === 0);
      botao.classList.toggle("com-vaga", n > 0);
      botao.setAttribute("aria-label", botao.dataset.rotulo + (n === 0 ? ", sem horários livres" : ", " + n + (n === 1 ? " horário livre" : " horários livres")));
    });
  }

  async function carregarVagas() {
    if (!estado.servico || !estado.faixaDe) return;
    const servico = estado.servico.id, de = estado.faixaDe;
    if (estado.vagas[servico + "|" + de] === undefined) {
      try {
        const dias = await Renove.api("GET", "/api/publico/disponibilidade/dias?servico=" + encodeURIComponent(servico) + "&de=" + de);
        dias.forEach(function (d) { estado.vagas[servico + "|" + d.data] = d.livres; });
      } catch (erro) { return; } // sem a contagem a faixa continua funcionando, só não mostra as marcas
    }
    pintarVagas();
    oferecerProximoDia();
  }

  /* Dia sem horário: em vez de "tente o próximo", um botão que leva ao próximo dia que tem vaga. */
  function oferecerProximoDia() {
    const vazio = document.querySelector("#horarios .vazio");
    if (!vazio || !estado.servico || vazio.querySelector("button")) return;
    for (let i = 1; i <= DIAS_NA_FAIXA; i++) {
      const dia = P.somarDias(estado.dia, i);
      if (estado.vagas[estado.servico.id + "|" + dia] > 0) {
        const botao = P.el("button", "secundario", "Ir para " + P.diaLegivel(dia).toLowerCase());
        botao.type = "button";
        botao.addEventListener("click", function () { mudarDia(dia); });
        vazio.append(document.createElement("br"), botao);
        return;
      }
    }
  }

  function mudarDia(novo) {
    const c = estado.catalogo;
    if (!novo || novo < c.hoje || novo > c.ultimo_dia) return;
    estado.dia = novo;
    desenharDia();
    carregarHorarios();
  }

  function grupoDoHorario(hhmm) {
    if (hhmm < "12:00") return "Manhã";
    if (hhmm < "18:00") return "Tarde";
    return "Noite";
  }

  async function carregarHorarios() {
    const area = $("horarios");
    area.textContent = "";
    if (!estado.servico) {
      area.append(P.el("p", "suave", "Escolha um serviço para ver os horários livres."));
      return;
    }
    area.append(P.el("p", "suave", "Buscando horários…"));
    const pedidoDoDia = estado.dia + estado.servico.id;
    let janelas;
    try {
      janelas = await Renove.api("GET", "/api/publico/disponibilidade?servico=" + encodeURIComponent(estado.servico.id) + "&data=" + estado.dia);
    } catch (erro) {
      area.textContent = "";
      Renove.mostrar(area.appendChild(P.el("div", "msg")), "erro", Renove.linhasDoErro(erro));
      return;
    }
    if (pedidoDoDia !== estado.dia + estado.servico.id) return; // a cliente já trocou de dia/serviço
    area.textContent = "";
    if (!janelas.length) {
      area.append(P.el("p", "vazio", "Nenhum horário livre neste dia."));
      carregarVagas();
      return;
    }
    carregarVagas();
    const grupos = {};
    janelas.forEach(function (j) {
      const nome = grupoDoHorario(P.hora(j.inicio));
      (grupos[nome] = grupos[nome] || []).push(j);
    });
    ["Manhã", "Tarde", "Noite"].forEach(function (nome) {
      if (!grupos[nome]) return;
      area.append(P.el("h3", "grupo-horarios", nome));
      const grade = P.el("div", "grade-horarios");
      grupos[nome].forEach(function (j) {
        const botao = P.el("button", "horario", P.hora(j.inicio));
        botao.type = "button";
        botao.setAttribute("aria-label", "Escolher " + P.hora(j.inicio) + ", até " + P.hora(j.fim));
        botao.addEventListener("click", function () { escolherHorario(j); });
        grade.append(botao);
      });
      area.append(grade);
    });
  }

  // ---- Passo 3: dados -------------------------------------------------------------------------

  function resumo(destino, servicoNome, duracaoMin, precoCentavos, inicio, fim) {
    destino.textContent = "";
    destino.append(
      P.el("strong", "", servicoNome),
      P.el("span", "", P.diaLegivel(inicio) + ", das " + P.hora(inicio) + " às " + P.hora(fim)),
      P.el("span", "suave", P.duracao(duracaoMin) + " · " + P.moeda(precoCentavos))
    );
  }

  function escolherHorario(janela) {
    const mudou = !estado.horario || estado.horario.inicio !== janela.inicio;
    estado.horario = janela;
    if (mudou || !estado.chave) estado.chave = P.novaChave(); // um envio = uma chave (CT-09)
    const s = estado.servico;
    resumo($("resumo"), s.nome, s.duracao_min, s.preco_centavos, janela.inicio, janela.fim);
    $("bloco-preferencia").hidden = !RELAXANTE.test(s.nome);
    if ($("bloco-preferencia").hidden) $("preferencia").value = "";
    Renove.limpar($("msg-envio"));
    Renove.limpar($("msg-geral"));
    mostrarPasso("dados");
    $("nome").focus();
  }

  function limparErrosDeCampo() {
    document.querySelectorAll(".erro-campo").forEach(function (p) { p.textContent = ""; });
    document.querySelectorAll("[aria-invalid]").forEach(function (c) { c.removeAttribute("aria-invalid"); });
  }

  function marcarCampo(nome, mensagem) {
    const p = $("erro-" + nome);
    if (!p) return false;
    p.textContent = mensagem;
    const campo = nome === "aceite_privacidade" ? $("aceite") : $(nome);
    if (campo) campo.setAttribute("aria-invalid", "true");
    return true;
  }

  /* Validação no navegador só para ajudar; quem decide é o servidor (RN-09). */
  function validarLocal(dados) {
    const erros = [];
    if (dados.nome.trim().length < 2) erros.push(["nome", "Informe seu nome."]);
    if (dados.celular.replace(/\D/g, "").length < 10) erros.push(["celular", "Informe o celular com DDD, ex.: (34) 99999-0000."]);
    if (!dados.aceite_privacidade) erros.push(["aceite_privacidade", "Confirme que leu o aviso de privacidade."]);
    erros.forEach(function (e) { marcarCampo(e[0], e[1]); });
    return erros.length === 0;
  }

  async function enviar(evento) {
    evento.preventDefault();
    const form = $("form-pedido");
    const botao = form.querySelector('button[type="submit"]');
    limparErrosDeCampo();
    Renove.limpar($("msg-envio"));
    const dados = {
      servico: estado.servico.id,
      inicio: estado.horario.inicio,
      nome: $("nome").value,
      celular: $("celular").value,
      email: $("email").value.trim(),
      preferencia: $("preferencia").value,
      observacao: $("observacao").value.trim(),
      aceite_privacidade: $("aceite").checked,
    };
    if (!validarLocal(dados)) return;

    botao.disabled = true;
    botao.textContent = "Enviando…";
    try {
      const confirmacao = await Renove.api("POST", "/api/publico/solicitacoes", dados, { "Idempotency-Key": estado.chave });
      mostrarEnviado(confirmacao, dados);
    } catch (erro) {
      tratarErro(erro);
    } finally {
      botao.disabled = false;
      botao.textContent = "Enviar pedido";
    }
  }

  function tratarErro(erro) {
    const msg = $("msg-envio");
    switch (erro.codigo) {
      case "HORARIO_OCUPADO":
      case "FORA_DA_JANELA":
      case "FORA_DO_FUNCIONAMENTO":
        // UC02 A2: volta aos horários atualizados; o formulário continua preenchido.
        Renove.mostrar($("msg-geral"), "erro", erro.codigo === "HORARIO_OCUPADO"
          ? "Esse horário acabou de ser reservado. Atualizamos a lista para você escolher outro."
          : "Esse horário não está mais disponível para pedidos pelo site. Escolha outro.");
        estado.horario = null;
        mostrarPasso("horario");
        carregarHorarios();
        return;
      case "LIMITE_CELULAR":
        Renove.mostrar(msg, "erro", "Você já tem " + estado.catalogo.limite_pedidos + " horários em aberto. Para marcar mais, fale com a Ana pelo WhatsApp.");
        anexarWhatsapp(msg);
        return;
      case "SERVICO_INDISPONIVEL":
        Renove.mostrar(msg, "erro", "Este serviço não está mais disponível. Escolha outro.");
        return;
      case "LIMITE_REQUISICOES":
        Renove.mostrar(msg, "erro", "Muitos pedidos enviados desta conexão. Tente mais tarde ou fale com a Ana.");
        anexarWhatsapp(msg);
        return;
      case "CHAVE_REUTILIZADA":
        estado.chave = P.novaChave();
        Renove.mostrar(msg, "erro", "Algo mudou desde o último envio. Confira os dados e toque em Enviar de novo.");
        return;
      case "VALIDACAO": {
        const campos = (erro.detalhes && erro.detalhes.campos) || {};
        let algum = false;
        Object.keys(campos).forEach(function (nome) {
          algum = marcarCampo(nome, [].concat(campos[nome])[0]) || algum;
        });
        Renove.mostrar(msg, "erro", algum ? "Confira os campos destacados." : Renove.linhasDoErro(erro));
        return;
      }
      default:
        // UC02 E1: falha técnica ⇒ deixar claro que o pedido NÃO foi enviado.
        Renove.mostrar(msg, "erro", (erro.mensagem || "Não foi possível enviar.") + " Seu pedido não foi enviado; tente de novo.");
    }
  }

  function anexarWhatsapp(destino) {
    const link = estado.catalogo && estado.catalogo.whatsapp_ana;
    if (!link) return;
    const a = P.el("a", "botao secundario", "Falar com a Ana no WhatsApp");
    a.href = link;
    a.target = "_blank";
    a.rel = "noopener";
    const linha = P.el("div", "acoes");
    linha.append(a);
    destino.append(linha);
  }

  // ---- T04: pedido enviado --------------------------------------------------------------------

  function mostrarEnviado(c, dados) {
    resumo($("resumo-enviado"), c.servico_nome, c.duracao_min, c.preco_centavos, c.inicio, c.fim);
    $("codigo-pedido").textContent = c.codigo;
    $("bloco-link").hidden = !c.link_area;
    $("bloco-sem-link").hidden = !!c.link_area;
    if (c.link_area) {
      const url = window.location.origin + c.link_area;
      $("link-area").textContent = url;
      $("copiar-link").onclick = function () { copiar(url); };
      const celular = dados.celular.replace(/\D/g, "");
      const numero = celular.length === 11 ? "55" + celular : celular;
      const texto = "Renove: meu pedido " + c.codigo + " (" + c.servico_nome + ", " + P.quando(c.inicio) + "). Minha área: " + url;
      $("enviar-whatsapp").href = "https://wa.me/" + numero + "?text=" + encodeURIComponent(texto);
    }
    const zap = estado.catalogo.whatsapp_ana;
    $("whatsapp-ana-fim").hidden = !zap;
    if (zap) $("whatsapp-ana-fim").href = zap;
    estado.chave = null; // novo pedido exige nova chave
    mostrarPasso("enviado");
    $("titulo-enviado").focus();
  }

  async function copiar(texto) {
    try {
      await navigator.clipboard.writeText(texto);
    } catch (e) {
      const area = document.createElement("textarea");
      area.value = texto;
      document.body.append(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    $("copiado").textContent = "Link copiado.";
  }

  // ---- Início ---------------------------------------------------------------------------------

  async function iniciar() {
    try {
      estado.catalogo = await Renove.api("GET", "/api/publico/catalogo");
    } catch (erro) {
      Renove.mostrar($("msg-geral"), "erro", "Não foi possível carregar os serviços. Verifique a internet e recarregue a página.");
      return;
    }
    const c = estado.catalogo;
    const parametros = new URLSearchParams(window.location.search);
    const diaPedido = parametros.get("data") || "";
    const diaValido = /^\d{4}-\d{2}-\d{2}$/.test(diaPedido) && diaPedido >= c.hoje && diaPedido <= c.ultimo_dia;
    estado.dia = diaValido ? diaPedido : c.hoje;
    const pedido = parametros.get("servico");
    estado.servico = c.servicos.find(function (s) { return s.id === pedido; }) || (c.servicos.length === 1 ? c.servicos[0] : null);

    $("dia-input").min = c.hoje;
    $("dia-input").max = c.ultimo_dia;
    $("dia-anterior").addEventListener("click", function () { mudarDia(P.somarDias(estado.dia, -1)); });
    $("dia-seguinte").addEventListener("click", function () { mudarDia(P.somarDias(estado.dia, 1)); });
    $("dia-input").addEventListener("change", function (e) { mudarDia(e.target.value); });
    $("trocar-horario").addEventListener("click", function () { mostrarPasso("horario"); carregarHorarios(); });
    $("form-pedido").addEventListener("submit", enviar);

    desenharServicos();
    desenharDia();
    mostrarPasso("horario");
    carregarHorarios();
  }

  iniciar();
})();
