import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from contas import servicos


class Command(BaseCommand):
    help = (
        "Define a senha da Ana a partir das variáveis de ambiente ANA_EMAIL e ANA_SENHA (para hospedagens sem "
        "terminal, como o Render gratuito). Cria a conta se ainda não existir. A senha NUNCA é escrita na saída "
        "nem passada como argumento (não aparece em logs nem na lista de processos)."
    )

    def handle(self, *args, **opcoes):
        email = servicos.normalizar_email(os.environ.get("ANA_EMAIL", ""))
        senha = os.environ.get("ANA_SENHA", "")
        if not email or not senha:
            raise CommandError("Defina as variáveis de ambiente ANA_EMAIL e ANA_SENHA.")

        Usuario = get_user_model()
        usuario = Usuario.objects.filter(email=email).first()
        try:
            validate_password(senha, user=usuario)
        except ValidationError as erro:
            raise CommandError("ANA_SENHA recusada: " + " ".join(erro.messages)) from erro

        if usuario is None:
            usuario, _, codigo = servicos.criar_conta_ana(email, "Ana Victoria")
            self.stdout.write(self.style.SUCCESS(f"Conta criada: {usuario.email}"))
            self.stdout.write(f"  Código de recuperação:   {codigo}")
            self.stdout.write(self.style.WARNING("Guarde o código de recuperação. Ele NÃO será exibido novamente."))
        elif usuario.check_password(senha):
            self.stdout.write("Senha da Ana já está igual à de ANA_SENHA. Nada a fazer.")
            return

        usuario.set_password(senha)
        usuario.deve_trocar_senha = False  # a senha foi escolhida por quem administra a hospedagem
        usuario.save(update_fields=["password", "deve_trocar_senha"])
        servicos.limpar_falhas(servicos.chave_tentativa("login", email))  # desfaz bloqueio por tentativas erradas
        self.stdout.write(self.style.SUCCESS(f"Senha definida para {usuario.email} (a partir de ANA_SENHA)."))
