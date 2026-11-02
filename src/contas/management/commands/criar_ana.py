from django.core.management.base import BaseCommand, CommandError

from contas import servicos
from core.erros import ErroDominio


class Command(BaseCommand):
    help = (
        "Cria a conta da Ana (implantação). Gera uma senha TEMPORÁRIA aleatória (troca obrigatória "
        "no 1º acesso) e o código de recuperação. Ambos aparecem UMA vez: entregue à Ana."
    )

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--nome", default="Ana Victoria")

    def handle(self, *args, **opcoes):
        try:
            usuario, senha, codigo = servicos.criar_conta_ana(opcoes["email"], opcoes["nome"])
        except ErroDominio as erro:
            raise CommandError(erro.mensagem) from erro
        self.stdout.write(self.style.SUCCESS(f"Conta criada: {usuario.email}"))
        self.stdout.write(f"  Senha temporária:        {senha}")
        self.stdout.write(f"  Código de recuperação:   {codigo}")
        self.stdout.write(
            self.style.WARNING(
                "Guarde o código de recuperação em local seguro. Ele NÃO será exibido novamente."
            )
        )
