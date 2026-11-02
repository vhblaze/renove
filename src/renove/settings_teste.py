"""Configurações usadas pelo pytest. O banco vem de DATABASE_URL (Postgres no CI)."""

import os

os.environ.setdefault("SECRET_KEY", "chave-somente-para-testes")
os.environ.setdefault("DEBUG", "1")

from .settings import *  # noqa: E402,F401,F403

# Hash rápido: o Argon2 real deixaria a suíte lenta sem ganho de cobertura.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
ALLOWED_HOSTS = ["testserver", "localhost"]
CRON_TOKEN = "token-de-teste"
