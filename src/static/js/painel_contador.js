/* Contador de pedidos pendentes no menu de TODAS as telas da Ana (RF-10, risco R-01: pedido esquecido expira).
   Atualiza ao abrir a página, a cada minuto e quando uma tela chama RenovePainel.atualizarContador(). */
window.RenovePainel = (function () {
  const INTERVALO_MS = 60 * 1000;

  async function atualizarContador() {
    const alvo = document.getElementById("contador-pendentes");
    if (!alvo) return null;
    try {
      const dados = await Renove.api("GET", "/api/solicitacoes/contador");
      const n = dados.pendentes;
      alvo.textContent = String(n);
      alvo.hidden = false;
      // Leitores de tela ouvem "Pedidos, 3 pendentes" em vez de só "3".
      alvo.setAttribute("aria-label", n === 1 ? "1 pendente" : n + " pendentes");
      return n;
    } catch (erro) {
      if (erro.status === 401) window.location.href = "/entrar/";
      return null; // sem rede: mantém o último número; tenta de novo no próximo ciclo
    }
  }

  atualizarContador();
  setInterval(atualizarContador, INTERVALO_MS);
  return { atualizarContador };
})();
