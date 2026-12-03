"""PDF de tabela simples, sem biblioteca externa (RF-32: "CSV e PDF, se sobrar tempo").

Por que escrever o PDF à mão: o relatório é só texto em colunas, e uma dependência a mais pesaria no
plano gratuito (512 MB) e no build. O arquivo usa as fontes padrão do PDF (Courier e Helvetica), que
todo leitor já tem: nada é embutido. Texto em cp1252 (WinAnsi), que cobre os acentos do português.

Folha A4 deitada, fonte de largura fixa: cada caractere ocupa 0,6 × o tamanho da fonte, então alinhar
colunas é só completar com espaços.
"""

LARGURA, ALTURA = 842, 595  # A4 paisagem, em pontos
MARGEM = 36
CORPO = 9  # tamanho da fonte da tabela
ENTRELINHA = 13
COLUNAS_MAX = int((LARGURA - 2 * MARGEM) / (CORPO * 0.6))  # caracteres por linha
LINHAS_POR_PAGINA = int((ALTURA - 2 * MARGEM - 60) / ENTRELINHA)
DIREITA = "direita"


def _texto(valor) -> bytes:
    """String do PDF: cp1252, com \\ ( ) escapados. O que não existe em cp1252 vira "?"."""
    bruto = str(valor).replace("\r", " ").replace("\n", " ").encode("cp1252", "replace")
    return bruto.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _larguras(cabecalho, linhas) -> list[int]:
    """Largura de cada coluna = maior conteúdo; se a soma passar da folha, encolhe a mais larga."""
    larguras = [max(len(str(x)) for x in coluna) for coluna in zip(cabecalho, *linhas, strict=True)]
    while sum(larguras) + 2 * (len(larguras) - 1) > COLUNAS_MAX and max(larguras) > 8:
        larguras[larguras.index(max(larguras))] -= 1
    return larguras


def _linha(valores, larguras, alinhamento) -> str:
    celulas = []
    for valor, largura, lado in zip(valores, larguras, alinhamento, strict=True):
        texto = str(valor)
        if len(texto) > largura:
            texto = texto[: largura - 1] + "…"
        celulas.append(texto.rjust(largura) if lado == DIREITA else texto.ljust(largura))
    return "  ".join(celulas).rstrip()


def _pagina(titulo, subtitulo, linhas_texto, numero, total) -> bytes:
    y = ALTURA - MARGEM - 14
    partes = [
        b"BT /F2 14 Tf %d %d Td (%s) Tj ET" % (MARGEM, y, _texto(titulo)),
        b"BT /F1 %d Tf %d %d Td (%s) Tj ET" % (CORPO, MARGEM, y - 16, _texto(subtitulo)),
        b"BT /F1 %d Tf %d TL %d %d Td" % (CORPO, ENTRELINHA, MARGEM, y - 44),
    ]
    partes += [b"(%s) '" % _texto(linha) for linha in linhas_texto]
    partes.append(b"ET")
    rodape = f"Página {numero} de {total}"
    partes.append(b"BT /F1 8 Tf %d %d Td (%s) Tj ET" % (MARGEM, MARGEM - 14, _texto(rodape)))
    return b"\n".join(partes)


def gerar(titulo: str, subtitulo: str, cabecalho: list, linhas: list[list], alinhamento: list | None = None,
          rodape: list | None = None) -> bytes:
    """Monta o PDF. `alinhamento`: "direita" para números. `rodape`: linha final (totais), em todas as colunas."""
    alinhamento = alinhamento or [None] * len(cabecalho)
    corpo = linhas + ([rodape] if rodape else [])
    larguras = _larguras(cabecalho, corpo)
    topo = _linha(cabecalho, larguras, alinhamento)
    regua = "-" * len(topo)
    textos = [_linha(valores, larguras, alinhamento) for valores in linhas]
    if not linhas:
        textos = ["Sem dados no período."]
    if rodape:
        textos += [regua, _linha(rodape, larguras, alinhamento)]
    blocos = [textos[i : i + LINHAS_POR_PAGINA] for i in range(0, len(textos), LINHAS_POR_PAGINA)]
    conteudos = [_pagina(titulo, subtitulo, [topo, regua, *bloco], n, len(blocos)) for n, bloco in enumerate(blocos, 1)]

    # Objetos: 1 catálogo, 2 árvore de páginas, 3 e 4 fontes; depois, para cada página, a página e o conteúdo.
    fonte = b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>"
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>"
        % (b" ".join(b"%d 0 R" % (5 + 2 * i) for i in range(len(conteudos))), len(conteudos)),
        fonte % b"Courier",
        fonte % b"Helvetica-Bold",
    ]
    for i, conteudo in enumerate(conteudos):
        objetos.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
            b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>" % (LARGURA, ALTURA, 6 + 2 * i)
        )
        objetos.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(conteudo), conteudo))

    saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posicoes = []
    for numero, objeto in enumerate(objetos, 1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj\n%s\nendobj\n" % (numero, objeto)
    inicio_xref = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    saida += b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    saida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, inicio_xref)
    return bytes(saida)
