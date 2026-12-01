/* T10 — Lista de clientes: busca, filtro por situação e cadastro (RF-22, US-10). */
(function () {
  const U = window.PainelUtil;
  const el = U.el;
  const lista = document.getElementById("lista-clientes");
  const busca = document.getElementById("busca");
  const situacao = document.getElementById("situacao");
  const msgLista = document.getElementById("msg-lista");
  const form = document.getElementById("form-nova");
  const msgNova = document.getElementById("msg-nova");

  async function carregar() {
    const url = "/api/clientes?situacao=" + situacao.value + "&q=" + encodeURIComponent(busca.value.trim());
    try {
      const clientes = await Renove.api("GET", url);
      lista.textContent = "";
      if (!clientes.length) lista.append(el("li", { class: "cartao suave", texto: "Nenhuma cliente encontrada." }));
      clientes.forEach(function (c) {
        lista.append(el("li", {}, [el("a", { class: "cartao item-cliente", href: "/painel/clientes/" + c.id + "/" }, [
          el("strong", { texto: c.nome }),
          el("span", { class: "suave", texto: U.celular(c.celular) + (c.ativo ? "" : " · inativa") }),
        ])]));
      });
    } catch (erro) { U.tratarErro(erro, msgLista); }
  }

  let temporizador = null;
  busca.addEventListener("input", function () { clearTimeout(temporizador); temporizador = setTimeout(carregar, 250); });
  situacao.addEventListener("change", carregar);

  document.getElementById("abrir-nova").addEventListener("click", function () {
    form.hidden = false;
    Renove.limpar(msgNova);
    document.getElementById("nova-nome").focus();
  });
  document.getElementById("fechar-nova").addEventListener("click", function () { form.hidden = true; });
  form.addEventListener("submit", async function (evento) {
    evento.preventDefault();
    Renove.limpar(msgNova);
    const botao = form.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      const c = await Renove.api("POST", "/api/clientes", {
        nome: document.getElementById("nova-nome").value,
        celular: document.getElementById("nova-celular").value,
        email: document.getElementById("nova-email").value.trim(),
      });
      window.location.href = "/painel/clientes/" + c.id + "/";
    } catch (erro) {
      U.tratarErro(erro, msgNova);
      if (erro.codigo === "CELULAR_EXISTENTE") {
        // US-10: avisa e leva à ficha existente.
        msgNova.append(el("div", {}, [el("a", { href: "/painel/clientes/" + erro.detalhes.id + "/", texto: "Abrir a ficha de " + erro.detalhes.nome })]));
      }
    } finally { botao.disabled = false; }
  });

  carregar();
})();
