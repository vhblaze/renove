from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def _criar(self, email, password, **extra):
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        usuario = self.model(email=self.normalize_email(email).strip().lower(), **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        return self._criar(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._criar(email, password, **extra)


class Usuario(AbstractBaseUser, PermissionsMixin):
    """Quem faz login: a Ana (administradora) e, se necessário, a equipe técnica.

    A cliente NÃO é um Usuario: ela acessa a Minha área por link secreto (D-02).
    """

    email = models.EmailField(unique=True)
    nome = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    # Troca obrigatória da senha no primeiro acesso (senha temporária gerada por comando).
    deve_trocar_senha = models.BooleanField(default=False)
    # Hash do código de recuperação (D-11). O código em claro é mostrado uma única vez.
    codigo_recuperacao_hash = models.CharField(max_length=255, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = UsuarioManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    def __str__(self):
        return self.email


class TentativaAutenticacao(models.Model):
    """Falhas de login/recuperação para o bloqueio temporário (5 falhas em 15 min)."""

    # "login:<hmac-sha256 do e-mail>" ou "recuperacao:<...>" (74 a 78 caracteres; veja servicos.chave_tentativa)
    chave = models.CharField(max_length=200)
    criado_em = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["chave", "criado_em"])]
