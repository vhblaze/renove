from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core import restauracao


class Command(BaseCommand):
    help = (
        "Teste de restauração (RNF-16): gera um dump do banco atual, restaura num banco temporário "
        "e compara as tabelas. Só LÊ o banco atual. Sai com erro se algo não bater."
    )

    def add_arguments(self, parser):
        parser.add_argument("--manter", action="store_true", help="Não apaga o banco temporário (para inspecionar)")
        parser.add_argument("--banco-admin", default="postgres", help="Banco usado para criar/apagar o temporário")
        parser.add_argument("--relatorio", help="Acrescenta o relatório em Markdown a este arquivo (ex.: $GITHUB_STEP_SUMMARY)")

    def handle(self, *args, **opcoes):
        try:
            relatorio = restauracao.testar_restauracao(opcoes["manter"], opcoes["banco_admin"])
        except restauracao.RestauracaoImpossivel as erro:
            raise CommandError(str(erro)) from erro

        for t in relatorio.tabelas:
            marca = "✔" if t.ok else "✖"
            self.stdout.write(f"{marca} {t.tabela:42} origem={t.origem}  restaurado={t.restaurado}")
        for m in relatorio.migracoes_so_na_origem + relatorio.migracoes_so_no_restaurado:
            self.stdout.write(self.style.ERROR(f"✖ migração divergente: {m}"))
        self.stdout.write(
            f"\nDump {relatorio.tamanho_dump} bytes em {relatorio.segundos_dump:.1f}s; "
            f"restauração em {relatorio.segundos_restauracao:.1f}s; {len(relatorio.tabelas)} tabelas."
        )
        if opcoes["relatorio"]:
            with Path(opcoes["relatorio"]).open("a", encoding="utf-8") as arquivo:
                arquivo.write(relatorio.como_markdown() + "\n")
        if not relatorio.ok:
            raise CommandError("RESTAURAÇÃO REPROVADA: o banco restaurado difere do original.")
        self.stdout.write(self.style.SUCCESS("RESTAURAÇÃO APROVADA: o backup restaura um banco idêntico ao original."))
        if opcoes["manter"]:
            self.stdout.write(f"Banco temporário mantido: {relatorio.banco_temporario}")
