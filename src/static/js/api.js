/* Cliente mínimo da API do Renove. Erros chegam no formato { codigo, mensagem, detalhes }. */
window.Renove = (function () {
  function csrf() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  /* `cabecalhos` (opcional) acrescenta cabeçalhos, ex.: { "Idempotency-Key": "..." } no pedido do site. */
  async function api(metodo, url, corpo, cabecalhos) {
    const opcoes = {
      method: metodo,
      credentials: "same-origin",
      headers: Object.assign({ "Content-Type": "application/json", "X-CSRFToken": csrf() }, cabecalhos || {}),
    };
    if (corpo !== undefined) opcoes.body = JSON.stringify(corpo);
    let resposta;
    try {
      resposta = await fetch(url, opcoes);
    } catch (e) {
      throw { status: 0, codigo: "SEM_CONEXAO", mensagem: "Sem conexão. Verifique a internet e tente novamente." };
    }
    let dados = null;
    try { dados = await resposta.json(); } catch (e) { /* corpo vazio */ }
    if (!resposta.ok) {
      throw Object.assign(
        { status: resposta.status, codigo: "ERRO", mensagem: "Não foi possível concluir. Tente novamente." },
        dados || {}
      );
    }
    return dados;
  }

  /* Transforma um erro da API numa lista de linhas de texto para exibir. */
  function linhasDoErro(erro) {
    const linhas = [erro.mensagem || "Erro inesperado."];
    const campos = erro.detalhes && erro.detalhes.campos;
    if (campos && typeof campos === "object") {
      Object.keys(campos).forEach(function (campo) {
        [].concat(campos[campo]).forEach(function (msg) {
          linhas.push(typeof msg === "string" ? campo + ": " + msg : campo + ": " + JSON.stringify(msg));
        });
      });
    }
    const afetados = erro.detalhes && erro.detalhes.agendamentos;
    if (afetados && afetados.length) {
      afetados.forEach(function (a) {
        linhas.push("Agendamento afetado: " + [a.inicio, a.servico, a.codigo].filter(Boolean).join(" · "));
      });
    }
    return linhas;
  }

  function mostrar(elemento, tipo, linhas) {
    elemento.className = "msg " + tipo;
    elemento.textContent = "";
    [].concat(linhas).forEach(function (linha, i) {
      if (i === 0) { elemento.append(linha); return; }
      const item = document.createElement("div");
      item.textContent = linha;
      elemento.append(item);
    });
  }

  function limpar(elemento) {
    elemento.className = "msg";
    elemento.textContent = "";
  }

  /* "90,00" -> 9000 (sem ponto flutuante). Devolve null se inválido. */
  function reaisParaCentavos(texto) {
    const limpo = String(texto).replace(/R\$|\s/g, "").replace(/\.(?=\d{3}(\D|$))/g, "");
    const m = limpo.match(/^(\d+)(?:[.,](\d{1,2}))?$/);
    if (!m) return null;
    return parseInt(m[1], 10) * 100 + parseInt((m[2] || "0").padEnd(2, "0"), 10);
  }

  function centavosParaReais(centavos) {
    return Math.floor(centavos / 100) + "," + String(centavos % 100).padStart(2, "0");
  }

  /* Liga um <form> a uma chamada de API, tratando "enviando..." e erros. */
  function ligarFormulario(form, aoEnviar, caixaMsg) {
    form.addEventListener("submit", async function (evento) {
      evento.preventDefault();
      const botao = form.querySelector('button[type="submit"]');
      limpar(caixaMsg);
      botao.disabled = true;
      try {
        await aoEnviar(Object.fromEntries(new FormData(form)));
      } catch (erro) {
        mostrar(caixaMsg, "erro", linhasDoErro(erro));
      } finally {
        botao.disabled = false;
      }
    });
  }

  return { api, linhasDoErro, mostrar, limpar, reaisParaCentavos, centavosParaReais, ligarFormulario };
})();
