/* Utilidades das telas públicas (Frente 3). Datas e horas vêm do SERVIDOR já no fuso do negócio (RN-27):
   aqui só recortamos o texto ISO, nunca convertemos para o fuso do celular. */
window.Publico = (function () {
  const DIAS = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];
  const DIAS_CURTOS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];

  /* "2026-11-05" -> objeto Date em UTC (só para descobrir o dia da semana, sem depender do fuso do aparelho). */
  function dataUTC(iso) {
    const p = iso.slice(0, 10).split("-").map(Number);
    return new Date(Date.UTC(p[0], p[1] - 1, p[2]));
  }

  function somarDias(iso, dias) {
    const d = dataUTC(iso);
    d.setUTCDate(d.getUTCDate() + dias);
    return d.toISOString().slice(0, 10);
  }

  function ddmm(iso) { return iso.slice(8, 10) + "/" + iso.slice(5, 7); }
  function ddmmaaaa(iso) { return ddmm(iso) + "/" + iso.slice(0, 4); }
  function hora(iso) { return iso.slice(11, 16); }

  /* "quinta, 05/11" */
  function diaLegivel(iso) { return DIAS[dataUTC(iso).getUTCDay()] + ", " + ddmm(iso); }

  /* "qui 05/11 às 14:00" */
  function quando(iso) { return DIAS_CURTOS[dataUTC(iso).getUTCDay()] + " " + ddmm(iso) + " às " + hora(iso); }

  function moeda(centavos) {
    const reais = Math.floor(centavos / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return "R$ " + reais + "," + String(centavos % 100).padStart(2, "0");
  }

  function duracao(min) {
    const h = Math.floor(min / 60), m = min % 60;
    if (!h) return m + " min";
    return h + " h" + (m ? " " + m + " min" : "");
  }

  /* Situação sempre com texto e símbolo, nunca só cor (seção 11.3). */
  const SITUACOES = {
    SOLICITADO: { texto: "Aguardando confirmação da Ana", simbolo: "⏳", classe: "aguardando" },
    CONFIRMADO: { texto: "Confirmado", simbolo: "✔", classe: "confirmado" },
    REALIZADO: { texto: "Realizado", simbolo: "✔", classe: "neutro" },
    RECUSADO: { texto: "Não confirmado", simbolo: "✖", classe: "liberado" },
    EXPIRADO: { texto: "Expirado", simbolo: "⌛", classe: "liberado" },
    CANCELADO: { texto: "Cancelado", simbolo: "✖", classe: "liberado" },
    NAO_COMPARECEU: { texto: "Falta registrada", simbolo: "•", classe: "liberado" },
  };

  function etiquetaSituacao(status) {
    const s = SITUACOES[status] || { texto: status, simbolo: "•", classe: "neutro" };
    const span = document.createElement("span");
    span.className = "situacao " + s.classe;
    span.textContent = s.simbolo + " " + s.texto;
    return span;
  }

  /* Chave de idempotência (UC02 passo 4). randomUUID só existe em HTTPS/localhost: há alternativa. */
  function novaChave() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, function (b) { return b.toString(16).padStart(2, "0"); }).join("");
  }

  function el(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  return { somarDias, ddmmaaaa, hora, diaLegivel, quando, moeda, duracao, etiquetaSituacao, novaChave, el };
})();
