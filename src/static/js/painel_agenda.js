/* Tela T07 — Agenda do dia e da semana, com bloqueios (Frente 4: RF-09, RF-12, US-05, UC09).
   Toda a regra fica no servidor (Frente 2): esta tela só mostra GET /api/agenda e chama /api/bloqueios.
   Datas são texto "AAAA-MM-DD" e a conta de dias é feita em UTC, para o fuso do celular nunca mudar o dia.
   Monta tudo com textContent (nada de innerHTML: nome de cliente e motivo nunca viram código). */
(function () {
  const DIAS = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
  // Situação sempre com texto e ícone, nunca só cor (seção 11.3).
  const SITUACAO = {
    SOLICITADO: "⏳ Aguardando sua aprovação",
    CONFIRMADO: "✔ Confirmado",
    REALIZADO: "✔ Realizado",
    NAO_COMPARECEU: "✖ Não compareceu",
  };

  const lista = document.getElementById("agenda-lista");
  const titulo = document.getElementById("titulo-periodo");
  const msgAgenda = document.getElementById("msg-agenda");
  const botaoDia = document.getElementById("modo-dia");
  const botaoSemana = document.getElementById("modo-semana");

  let hoje = null;          // "AAAA-MM-DD" do SERVIDOR (RN-27)
  let agoraServidorMs = 0;  // "agora" do servidor quando a tela abriu ...
  let abertoEmMs = 0;       // ... e quanto tempo passou desde então (performance.now, imune ao relógio do celular)
  const PRAZO_SEM_PREJUIZO_MS = 24 * 60 * 60 * 1000;
  let fusoOffset = "-03:00";
  let data = null;          // dia em foco
  let modo = "dia";

  function el(tag, atributos, filhos) {
    const e = document.createElement(tag);
    Object.entries(atributos || {}).forEach(function ([k, v]) {
      if (k === "texto") e.textContent = v; else e.setAttribute(k, v);
    });
    (filhos || []).filter(Boolean).forEach(function (f) { e.append(f); });
    return e;
  }

  /* ---------- Datas como texto, contas em UTC ---------- */
  function paraUTC(iso) { const p = iso.split("-"); return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])); }
  function deUTC(d) { return d.toISOString().slice(0, 10); }
  function somarDias(iso, n) { const d = paraUTC(iso); d.setUTCDate(d.getUTCDate() + n); return deUTC(d); }
  function diaDaSemana(iso) { return paraUTC(iso).getUTCDay(); }
  function segundaDaSemana(iso) { const dow = diaDaSemana(iso); return somarDias(iso, dow === 0 ? -6 : 1 - dow); }
  function ddmm(iso) { return iso.slice(8, 10) + "/" + iso.slice(5, 7); }
  function rotuloDia(iso) {
    const nome = DIAS[diaDaSemana(iso)] + ", " + ddmm(iso);
    return iso === hoje ? nome + " (hoje)" : nome;
  }
  /* "2026-11-12T14:00:00-03:00" já vem no fuso do negócio: só lemos o texto. */
  function diaDe(isoHora) { return isoHora.slice(0, 10); }
  function horaDe(isoHora) { return isoHora.slice(11, 16); }

  function periodo() {
    if (modo === "dia") return { de: data, ate: data };
    const de = segundaDaSemana(data);
    return { de: de, ate: somarDias(de, 6) };
  }

  /* ---------- Desenho ---------- */
  function agoraEstimado() { return agoraServidorMs + (performance.now() - abertoEmMs); }

  /* Cancelar pelo painel (UC11, RN-13). Só serve para AVISAR a Ana: quem decide se é tardio é o servidor. */
  function formCancelamento(a, aoTerminar) {
    const tardio = Date.parse(a.inicio) - agoraEstimado() < PRAZO_SEM_PREJUIZO_MS;
    const idMotivo = "cancelar-motivo-" + a.id;
    const motivo = el("input", { type: "text", id: idMotivo, maxlength: "200",
      placeholder: "Ex.: a cliente pediu pelo WhatsApp" });
    const debitar = el("input", { type: "checkbox" });
    debitar.checked = true; // P-07: o padrão é debitar; a Ana pode desmarcar
    const caixa = el("div", { class: "msg", role: "alert", "aria-live": "polite" });
    const confirmar = el("button", { type: "submit", class: "pequeno", texto: "Confirmar cancelamento" });
    const voltar = el("button", { type: "button", class: "secundario pequeno", texto: "Voltar" });

    const form = el("form", { class: "cancelamento", novalidate: "novalidate" }, [
      el("label", { for: idMotivo, texto: "Motivo do cancelamento (obrigatório)" }), motivo,
      tardio && a.combo_id ? el("label", { class: "inline" }, [debitar,
        "Descontar a sessão do combo (faltam menos de 24 h)"]) : null,
      tardio && !a.combo_id ? el("p", { class: "suave", texto: "Faltam menos de 24 h. Sessão avulsa: nada é cobrado." }) : null,
      caixa,
      el("div", { class: "acoes" }, [confirmar, voltar]),
    ]);
    voltar.addEventListener("click", function () { aoTerminar(false); });
    motivo.addEventListener("input", function () { Renove.limpar(caixa); }); // o aviso some ao começar a digitar
    form.addEventListener("submit", async function (evento) {
      evento.preventDefault();
      Renove.limpar(caixa);
      const texto = motivo.value.trim();
      if (!texto) { Renove.mostrar(caixa, "erro", "Informe o motivo do cancelamento."); motivo.focus(); return; }
      confirmar.disabled = voltar.disabled = true;
      try {
        await Renove.api("POST", "/api/agendamentos/" + a.id + "/cancelamento",
          { versao: a.versao, motivo: texto, debitar_tardio: debitar.checked });
        const numero = a.cliente.celular.replace(/\D/g, "");
        Renove.mostrar(msgAgenda, "ok", "Cancelado: " + a.cliente.nome + ", " + horaDe(a.inicio) + ". O horário voltou para o site.");
        msgAgenda.append(el("div", {}, [el("a", { href: "https://wa.me/" + numero, target: "_blank", rel: "noopener",
          texto: "Conversar com " + a.cliente.nome + " no WhatsApp" })]));
        aoTerminar(true);
      } catch (erro) {
        if (erro.status === 401) { window.location.href = "/entrar/"; return; }
        Renove.mostrar(caixa, "erro", Renove.linhasDoErro(erro));
        if (erro.codigo === "VERSAO_DESATUALIZADA" || erro.codigo === "TRANSICAO_INVALIDA") {
          caixa.append(el("div", { texto: "A agenda foi atualizada." }));
          setTimeout(carregar, 1500);
        }
        confirmar.disabled = voltar.disabled = false;
      }
    });
    setTimeout(function () { motivo.focus(); }, 0);
    return form;
  }

  /* Realizado / falta / correção (US-07): o débito do combo acontece no servidor, na mesma transação. */
  async function concluirAtendimento(a, acao, corpoExtra, caixa, acoes) {
    try {
      const r = await Renove.api("POST", "/api/agendamentos/" + a.id + "/" + acao, Object.assign({ versao: a.versao }, corpoExtra || {}));
      const textos = { realizado: "Realizado", falta: "Falta registrada", correcao: "Corrigido para realizado" };
      const debito = a.combo_id && acao !== "correcao" ? " Uma sessão do combo foi descontada." : "";
      Renove.mostrar(msgAgenda, "ok", textos[acao] + ": " + a.cliente.nome + ", " + horaDe(a.inicio) + "." + debito);
      if (r.sugerir_venda) {
        // RN-15: sessão avulsa concluída ⇒ oferece registrar a venda com o preço copiado do agendamento.
        acoes.textContent = "";
        acoes.append(await PainelUtil.formVenda({
          clienteId: r.sugerir_venda.cliente_id, agendamentoId: r.sugerir_venda.agendamento_id,
          descricao: r.sugerir_venda.descricao, valorCentavos: r.sugerir_venda.valor_centavos, hoje: hoje,
          aoConcluir: function () { Renove.mostrar(msgAgenda, "ok", "Venda registrada."); carregar(); },
          aoFechar: carregar,
        }));
        return;
      }
      carregar();
    } catch (erro) {
      tratarErro(erro, caixa);
      if (["VERSAO_DESATUALIZADA", "TRANSICAO_INVALIDA", "AINDA_NAO_COMECOU"].indexOf(erro.codigo) >= 0) setTimeout(carregar, 1500);
    }
  }

  function botaoConfirmado(texto, confirmar, acao) {
    const b = el("button", { type: "button", class: "secundario pequeno", texto: texto });
    PainelUtil.confirmarDuasVezes(b, confirmar, acao);
    return b;
  }

  /* Remarcar (US-08): escolhe o dia, vê os horários livres do painel e confirma. Só a Ana remarca (D-05). */
  function formRemarcar(a, aoTerminar) {
    const caixa = el("div", { class: "msg", role: "alert" });
    const dia = el("input", { type: "date", value: diaDe(a.inicio) });
    const idDia = "remarcar-dia-" + a.id;
    dia.id = idDia;
    const motivo = el("input", { type: "text", maxlength: "150", placeholder: "Motivo (opcional)" });
    const grade = el("div", { class: "grade-horarios" });
    const voltar = el("button", { type: "button", class: "secundario pequeno", texto: "Voltar" });
    const form = el("div", { class: "cancelamento" }, [
      el("label", { for: idDia, texto: "Novo dia" }), dia, el("p", { class: "suave", texto: "Escolha o novo horário:" }),
      grade, motivo, caixa, el("div", { class: "acoes" }, [voltar]),
    ]);
    async function carregarHorarios() {
      grade.textContent = "Carregando…";
      try {
        const janelas = await Renove.api("GET", "/api/agenda/horarios-livres?servico=" + a.servico_id + "&data=" + dia.value);
        grade.textContent = "";
        if (!janelas.length) grade.append(el("p", { class: "suave", texto: "Nenhum horário livre neste dia." }));
        janelas.forEach(function (j) {
          const b = el("button", { type: "button", class: "horario", texto: horaDe(j.inicio) });
          b.addEventListener("click", async function () {
            b.disabled = true;
            try {
              const r = await Renove.api("POST", "/api/agendamentos/" + a.id + "/remarcacao",
                { versao: a.versao, inicio: j.inicio, motivo: motivo.value.trim() });
              Renove.mostrar(msgAgenda, "ok", "Remarcado: " + a.cliente.nome + " para " + rotuloDia(diaDe(r.inicio)) + " às " + horaDe(r.inicio) + ".");
              msgAgenda.append(el("div", { class: "acoes" }, [PainelUtil.linkWhatsApp(r.avisar_cliente, "Avisar cliente no WhatsApp")]));
              data = diaDe(r.inicio);
              aoTerminar(true);
            } catch (erro) { tratarErro(erro, caixa); b.disabled = false; }
          });
          grade.append(b);
        });
      } catch (erro) { grade.textContent = ""; tratarErro(erro, caixa); }
    }
    dia.addEventListener("change", carregarHorarios);
    voltar.addEventListener("click", function () { aoTerminar(false); });
    carregarHorarios();
    return form;
  }

  /* RF-17 / US-08: histórico do agendamento, com data, hora, autor e motivo de cada evento. */
  const AUTOR = { CLIENTE: "cliente", ANA: "você", SISTEMA: "sistema" };
  const EVENTO = { CRIADO: "Criado", APROVADO: "Aprovado", RECUSADO: "Recusado", EXPIRADO: "Expirou", CANCELADO: "Cancelado",
    REMARCADO: "Remarcado", REALIZADO: "Realizado", FALTA: "Falta", CORRECAO: "Corrigido para realizado" };
  function botaoHistorico(a) {
    const detalhes = el("details", { class: "historico" }, [el("summary", { texto: "Histórico · código " + a.codigo })]);
    detalhes.addEventListener("toggle", async function () {
      if (!detalhes.open || detalhes.dataset.carregado) return;
      detalhes.dataset.carregado = "1";
      const lista = el("ul", { class: "lista-simples" });
      detalhes.append(lista);
      try {
        const eventos = await Renove.api("GET", "/api/agendamentos/" + a.id + "/historico");
        eventos.forEach(function (e) {
          const quando = e.ocorrido_em.slice(8, 10) + "/" + e.ocorrido_em.slice(5, 7) + " " + horaDe(e.ocorrido_em);
          lista.append(el("li", { texto: quando + " · " + (EVENTO[e.tipo] || e.tipo) + " por " + (AUTOR[e.autor] || e.autor) +
            (e.motivo ? " · " + e.motivo : "") }));
        });
      } catch (erro) { tratarErro(erro, msgAgenda); }
    });
    return detalhes;
  }

  function linhaAgendamento(a) {
    // Seção 11.3: saldo do combo sempre visível junto do agendamento ("combo 2/5").
    const combo = a.combo_id ? " · " + (a.combo_nome || "combo") +
      (a.combo_total ? " " + a.combo_usadas + "/" + a.combo_total : "") : "";
    const caixa = el("div", { class: "msg", role: "alert" });
    let acoes = null;
    if (a.status === "CONFIRMADO") {
      const comecou = Date.parse(a.inicio) <= agoraEstimado();
      const cancelar = el("button", { type: "button", class: "secundario pequeno", texto: "Cancelar" });
      const botoes = [];
      if (comecou) {
        botoes.push(
          botaoConfirmado("✔ Realizado", "Confirmar realizado", function () { return concluirAtendimento(a, "realizado", null, caixa, acoes); }),
          botaoConfirmado("✖ Faltou", "Confirmar falta", function () { return concluirAtendimento(a, "falta", null, caixa, acoes); })
        );
      } else {
        const remarcar = el("button", { type: "button", class: "secundario pequeno", texto: "Remarcar" });
        remarcar.addEventListener("click", function () {
          acoes.textContent = "";
          acoes.append(formRemarcar(a, function (feito) { if (feito) { carregar(); return; } restaurar(); }));
        });
        botoes.push(remarcar);
      }
      botoes.push(cancelar);
      acoes = el("div", { class: "acoes" }, botoes.concat([caixa]));
      function restaurar() { acoes.textContent = ""; botoes.concat([caixa]).forEach(function (b) { acoes.append(b); }); }
      cancelar.addEventListener("click", function () {
        acoes.textContent = "";
        acoes.append(formCancelamento(a, function (cancelou) {
          if (cancelou) { carregar(); return; }
          restaurar();
        }));
      });
    } else if (a.status === "NAO_COMPARECEU") {
      const corrigir = el("button", { type: "button", class: "secundario pequeno", texto: "Corrigir: foi realizado" });
      acoes = el("div", { class: "acoes" }, [corrigir, caixa]);
      corrigir.addEventListener("click", function () {
        const motivo = el("input", { type: "text", maxlength: "200", placeholder: "Motivo (obrigatório), ex.: marquei errado" });
        const ok = el("button", { type: "button", class: "pequeno", texto: "Confirmar correção" });
        acoes.textContent = "";
        acoes.append(motivo, ok, caixa);
        motivo.focus();
        ok.addEventListener("click", function () {
          if (!motivo.value.trim()) { Renove.mostrar(caixa, "erro", "Informe o motivo da correção."); return; }
          concluirAtendimento(a, "correcao", { motivo: motivo.value.trim() }, caixa, acoes);
        });
      });
    } else if (a.status === "REALIZADO" && !a.combo_id && a.venda_registrada === false) {
      const vender = el("button", { type: "button", class: "secundario pequeno", texto: "Registrar venda (" + PainelUtil.moeda(a.preco_centavos) + ")" });
      acoes = el("div", { class: "acoes" }, [vender]);
      vender.addEventListener("click", async function () {
        acoes.textContent = "";
        acoes.append(await PainelUtil.formVenda({
          clienteId: a.cliente.id, agendamentoId: a.id, descricao: a.servico_nome + " (avulsa)",
          valorCentavos: a.preco_centavos, hoje: hoje,
          aoConcluir: function () { Renove.mostrar(msgAgenda, "ok", "Venda registrada."); carregar(); },
          aoFechar: carregar,
        }));
      });
    }
    const filhos = [
      el("div", { class: "hora", texto: horaDe(a.inicio) + "–" + horaDe(a.fim) }),
      el("div", { class: "corpo" }, [
        el("div", {}, [el("a", { href: "/painel/clientes/" + a.cliente.id + "/", texto: a.cliente.nome }), " — " + a.servico_nome + combo]),
        el("div", { class: "situacao situacao-" + a.status.toLowerCase(), texto: SITUACAO[a.status] || a.status }),
        a.status === "SOLICITADO" ? el("a", { href: "/painel/pedidos/", texto: "Decidir em Pedidos" }) : null,
      ]),
      acoes, // fora da coluna estreita: o formulário de cancelamento usa a largura toda
      botaoHistorico(a),
    ];
    return el("li", { class: "item-agenda" }, filhos);
  }

  function linhaBloqueio(b) {
    const corpo = el("div", { class: "corpo" }, [
      el("div", {}, [el("strong", { texto: "⛔ Bloqueado" }), b.motivo ? " — " + b.motivo : ""]),
    ]);
    const remover = el("button", { type: "button", class: "secundario pequeno", texto: "Remover" });
    const acoes = el("div", { class: "acoes" }, [remover]);
    corpo.append(acoes);

    // Remover pede confirmação (UC09): o 1º toque troca o botão; só o 2º apaga.
    remover.addEventListener("click", function () {
      acoes.textContent = "";
      const sim = el("button", { type: "button", class: "pequeno", texto: "Confirmar remoção" });
      const nao = el("button", { type: "button", class: "secundario pequeno", texto: "Manter" });
      acoes.append(sim, nao);
      nao.addEventListener("click", function () { acoes.textContent = ""; acoes.append(remover); });
      sim.addEventListener("click", async function () {
        sim.disabled = nao.disabled = true;
        try {
          await Renove.api("DELETE", "/api/bloqueios/" + b.id);
          Renove.mostrar(msgAgenda, "ok", "Bloqueio removido. Esses horários voltaram para o site.");
          carregar();
        } catch (erro) { tratarErro(erro, msgAgenda); sim.disabled = nao.disabled = false; }
      });
    });

    const inicioDia = diaDe(b.inicio), fimDia = diaDe(b.fim);
    const diaInteiro = horaDe(b.inicio) === "00:00" && horaDe(b.fim) === "00:00" && fimDia === somarDias(inicioDia, 1);
    const hora = diaInteiro ? "Dia todo" : horaDe(b.inicio) + "–" + horaDe(b.fim);
    return el("li", { class: "item-agenda bloqueio" }, [el("div", { class: "hora", texto: hora }), corpo]);
  }

  function desenhar(dados) {
    lista.textContent = "";
    const { de, ate } = periodo();
    titulo.textContent = modo === "dia" ? rotuloDia(data) : "Semana de " + ddmm(de) + " a " + ddmm(ate);

    // Agrupa por dia: agendamentos e bloqueios juntos, na ordem do horário.
    const porDia = {};
    dados.agendamentos.forEach(function (a) { (porDia[diaDe(a.inicio)] = porDia[diaDe(a.inicio)] || []).push({ ini: a.inicio, no: linhaAgendamento(a) }); });
    dados.bloqueios.forEach(function (b) { (porDia[diaDe(b.inicio)] = porDia[diaDe(b.inicio)] || []).push({ ini: b.inicio, no: linhaBloqueio(b) }); });

    let dia = de;
    while (dia <= ate) {
      const itens = (porDia[dia] || []).sort(function (x, y) { return x.ini < y.ini ? -1 : 1; });
      const bloco = el("section", { class: "cartao dia-agenda", "aria-label": rotuloDia(dia) });
      if (modo === "semana") {
        const link = el("button", { type: "button", class: "link-dia", texto: rotuloDia(dia) });
        link.addEventListener("click", function (d) { return function () { data = d; mudarModo("dia"); }; }(dia));
        bloco.append(el("h3", {}, [link]));
      }
      if (itens.length) {
        const ul = el("ul", { class: "lista-agenda" });
        itens.forEach(function (i) { ul.append(i.no); });
        bloco.append(ul);
      } else {
        bloco.append(el("p", { class: "suave", texto: "Nada marcado neste dia." }));
      }
      // Na semana, domingo vazio não ocupa espaço (a Renove fecha aos domingos).
      if (!(modo === "semana" && diaDaSemana(dia) === 0 && !itens.length)) lista.append(bloco);
      dia = somarDias(dia, 1);
    }
  }

  async function carregar() {
    const { de, ate } = periodo();
    try {
      desenhar(await Renove.api("GET", "/api/agenda?de=" + de + "&ate=" + ate));
    } catch (erro) { tratarErro(erro, msgAgenda); }
  }

  function tratarErro(erro, caixa) {
    if (erro.status === 401) { window.location.href = "/entrar/"; return; }
    Renove.mostrar(caixa, "erro", Renove.linhasDoErro(erro));
  }

  function mudarModo(novo) {
    modo = novo;
    botaoDia.setAttribute("aria-pressed", String(modo === "dia"));
    botaoSemana.setAttribute("aria-pressed", String(modo === "semana"));
    Renove.limpar(msgAgenda);
    carregar();
  }

  function andar(sentido) {
    data = somarDias(data, sentido * (modo === "dia" ? 1 : 7));
    Renove.limpar(msgAgenda);
    carregar();
  }

  botaoDia.addEventListener("click", function () { mudarModo("dia"); });
  botaoSemana.addEventListener("click", function () { mudarModo("semana"); });
  document.getElementById("anterior").addEventListener("click", function () { andar(-1); });
  document.getElementById("proximo").addEventListener("click", function () { andar(1); });
  document.getElementById("hoje").addEventListener("click", function () { data = hoje; Renove.limpar(msgAgenda); carregar(); });

  /* ---------- + Bloqueio (UC09) ---------- */
  const form = document.getElementById("form-bloqueio");
  const msgBloqueio = document.getElementById("msg-bloqueio");
  const campoData = document.getElementById("bloqueio-data");
  const blocoLivre = document.getElementById("bloqueio-livre");

  function atalhoEscolhido() { return form.querySelector('input[name="atalho"]:checked').value; }

  document.getElementById("abrir-bloqueio").addEventListener("click", function () {
    form.hidden = false;
    campoData.value = data;
    Renove.limpar(msgBloqueio);
    campoData.focus();
  });
  document.getElementById("fechar-bloqueio").addEventListener("click", function () { form.hidden = true; });
  form.querySelectorAll('input[name="atalho"]').forEach(function (r) {
    r.addEventListener("change", function () { blocoLivre.hidden = atalhoEscolhido() !== "livre"; });
  });

  form.addEventListener("submit", async function (evento) {
    evento.preventDefault();
    Renove.limpar(msgBloqueio);
    const dia = campoData.value;
    if (!dia) { Renove.mostrar(msgBloqueio, "erro", "Escolha o dia."); return; }
    const motivo = document.getElementById("bloqueio-motivo").value.trim();
    const atalho = atalhoEscolhido();
    let corpo;
    if (atalho === "livre") {
      const ini = document.getElementById("bloqueio-inicio").value, fim = document.getElementById("bloqueio-fim").value;
      if (!ini || !fim || fim <= ini) { Renove.mostrar(msgBloqueio, "erro", "O fim precisa ser depois do início."); return; }
      corpo = { inicio: dia + "T" + ini + ":00" + fusoOffset, fim: dia + "T" + fim + ":00" + fusoOffset, motivo: motivo };
    } else {
      corpo = { data: dia, atalho: atalho, motivo: motivo };
    }
    const botao = document.getElementById("salvar-bloqueio");
    botao.disabled = true;
    try {
      await Renove.api("POST", "/api/bloqueios", corpo);
      form.hidden = true;
      form.reset();
      blocoLivre.hidden = true;
      data = dia;
      Renove.mostrar(msgAgenda, "ok", "Horário bloqueado. O site não oferece mais esse período.");
      carregar();
    } catch (erro) {
      if (erro.status === 401) { window.location.href = "/entrar/"; return; }
      // RN-24: bloqueio nunca derruba agendamento. Listamos cada conflito com hora e serviço legíveis.
      const conflitos = (erro.codigo === "BLOQUEIO_CONFLITA" && erro.detalhes && erro.detalhes.agendamentos) || [];
      if (conflitos.length) {
        Renove.mostrar(msgBloqueio, "erro", [erro.mensagem].concat(conflitos.map(function (c) {
          const situacao = (SITUACAO[c.status] || c.status).replace(/^\S+\s/, "");
          return ddmm(diaDe(c.inicio)) + " " + horaDe(c.inicio) + " · " + c.servico + " (" + situacao + ")";
        })));
      } else {
        Renove.mostrar(msgBloqueio, "erro", Renove.linhasDoErro(erro));
      }
    } finally { botao.disabled = false; }
  });

  // "+ Agendar" (painel_agendar.js) avisa quando gravou: a agenda vai para o dia do novo agendamento.
  document.addEventListener("agenda:recarregar", function (e) {
    if (e.detail && e.detail.data) data = e.detail.data;
    carregar();
  });

  /* ---------- Início: o "hoje" vem do servidor ---------- */
  (async function iniciar() {
    try {
      const r = await Renove.api("GET", "/api/painel/hoje");
      hoje = data = r.hoje;
      agoraServidorMs = Date.parse(r.agora);
      abertoEmMs = performance.now();
      fusoOffset = r.fuso_offset;
      carregar();
    } catch (erro) { tratarErro(erro, msgAgenda); }
  })();
})();
