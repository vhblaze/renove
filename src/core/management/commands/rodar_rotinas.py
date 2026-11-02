from django.core.management.base import BaseCommand, CommandError

from core import agendador


class Command(BaseCommand):
    help = "Executa as rotinas agendadas devidas (chame a cada ~5 min). Veja core/agendador.py."

    def add_arguments(self, parser):
        parser.add_argument("--nome", help="Executa só esta rotina")
        parser.add_argument("--forcar", action="store_true", help="Ignora a agenda e executa agora")
        parser.add_argument("--listar", action="store_true", help="Lista as rotinas registradas")

    def handle(self, *args, **opcoes):
        if opcoes["listar"]:
            for r in agendador.rotinas_registradas():
                self.stdout.write(f"{r.nome:32} {r.agenda}")
            return
        try:
            resultados = agendador.executar_devidas(opcoes["nome"], opcoes["forcar"])
        except KeyError as erro:
            raise CommandError(str(erro)) from erro
        for r in resultados:
            if not r.executada:
                self.stdout.write(f"- {r.nome}: não devida")
            elif r.erro:
                self.stdout.write(self.style.ERROR(f"x {r.nome}: ERRO {r.erro}"))
            else:
                self.stdout.write(self.style.SUCCESS(f"✓ {r.nome}: {r.resultado or 'ok'}"))
