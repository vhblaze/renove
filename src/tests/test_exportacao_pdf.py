"""Exportação em PDF (RF-32, "CSV e PDF, se sobrar tempo"). "Agora" = segunda 02/11/2026 10:00."""

import re
from datetime import date

import pytest

from combos.servicos import registrar_venda
from gestao import pdf
from gestao.models import Despesa

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("relogio_fixo")]
PERIODO = "de=2026-11-01&ate=2026-11-30"


def conferir_estrutura(conteudo: bytes) -> int:
    """Confere o que um leitor de PDF exige: cabeçalho, tabela xref apontando para cada objeto,
    tamanho declarado de cada conteúdo e %%EOF. Devolve a quantidade de páginas."""
    assert conteudo.startswith(b"%PDF-1.4") and conteudo.rstrip().endswith(b"%%EOF")
    inicio_xref = int(re.search(rb"startxref\n(\d+)", conteudo).group(1))
    assert conteudo[inicio_xref:].startswith(b"xref\n")
    posicoes = [int(p) for p in re.findall(rb"(\d{10}) 00000 n ", conteudo[inicio_xref:])]
    assert posicoes
    for numero, posicao in enumerate(posicoes, 1):
        assert conteudo[posicao:].startswith(b"%d 0 obj" % numero)
    conteudos = re.findall(rb"/Length (\d+) >>\nstream\n(.*?)\nendstream", conteudo, re.S)
    for tamanho, corpo in conteudos:
        assert int(tamanho) == len(corpo)
    paginas = int(re.search(rb"/Count (\d+)", conteudo).group(1))
    assert paginas == len(conteudos)
    return paginas


def test_pdf_tem_os_mesmos_dados_do_csv_e_o_total(api_ana, cliente, servicos):
    registrar_venda(cliente=cliente, tipo="SESSAO_AVULSA", forma_pagamento="PIX", servico=servicos["drenagem"])
    Despesa.objects.create(descricao="Óleo (de amêndoas)", categoria="Material", valor_centavos=4550, data=date(2026, 11, 2))

    resposta = api_ana.get(f"/api/exportacoes/vendas.pdf?{PERIODO}")
    assert resposta.status_code == 200 and resposta["Content-Type"] == "application/pdf"
    assert resposta["Content-Disposition"] == 'attachment; filename="renove-vendas-2026-11-01-a-2026-11-30.pdf"'
    assert conferir_estrutura(resposta.content) == 1
    texto = resposta.content.decode("cp1252")
    assert "Renove · Vendas" in texto and "Período: 01/11/2026 a 30/11/2026 · 1 registro" in texto
    assert "Mariana Costa" in texto and r"Drenagem Linfática \(avulsa\)" in texto  # parênteses escapados
    assert "Total recebido" in texto and "90,00" in texto

    despesas = api_ana.get(f"/api/exportacoes/despesas.pdf?{PERIODO}").content.decode("cp1252")
    assert r"Óleo \(de amêndoas\)" in despesas and "45,50" in despesas


def test_pdf_sem_dados_tipo_desconhecido_e_sem_login(api, api_ana):
    vazio = api_ana.get(f"/api/exportacoes/atendimentos.pdf?{PERIODO}")
    assert conferir_estrutura(vazio.content) == 1 and "Sem dados no período.".encode("cp1252") in vazio.content
    assert api_ana.get(f"/api/exportacoes/senhas.pdf?{PERIODO}").status_code == 404
    assert api.get(f"/api/exportacoes/vendas.pdf?{PERIODO}").status_code in (401, 403)


def test_pdf_quebra_em_paginas_e_encolhe_colunas_largas():
    linhas = [[f"{i:03d}", "Descrição bem comprida " * 12, "1.234,56"] for i in range(100)]
    conteudo = pdf.gerar("Título", "Subtítulo", ["n", "descricao", "valor"], linhas, [None, None, pdf.DIREITA], ["", "Total", "9,99"])
    paginas = conferir_estrutura(conteudo)
    assert paginas == -(-102 // pdf.LINHAS_POR_PAGINA)  # 100 linhas + régua + total
    texto = conteudo.decode("cp1252")
    assert f"Página {paginas} de {paginas}" in texto
    linhas_da_tabela = [x for x in texto.split("\n") if x.startswith("(0")]
    assert len(linhas_da_tabela) == 100
    assert max(len(x) for x in linhas_da_tabela) <= pdf.COLUNAS_MAX + len("() '")  # nada passa da folha
    assert all(x.endswith("1.234,56) '") for x in linhas_da_tabela)  # a coluna de valor não foi cortada


def test_texto_do_pdf_troca_o_que_nao_existe_em_cp1252():
    assert pdf._texto("emoji 🙂 e “aspas”") == "emoji ? e “aspas”".encode("cp1252")
    assert pdf._texto("a\\b (c)\nd") == rb"a\\b \(c\) d"
