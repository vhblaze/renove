"""Configurações do Renove.

Tudo que muda entre máquinas/ambientes vem de variáveis de ambiente (ou de um
arquivo .env na raiz do repositório). Veja .env.example.
"""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Não sobrescreve variáveis já definidas no ambiente (ex.: CI, hospedagem).
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv(BASE_DIR / ".env")


def env_bool(nome, padrao=False):
    valor = os.environ.get(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


def env_int(nome, padrao):
    valor = os.environ.get(nome)
    return int(valor) if valor not in (None, "") else padrao


def env_lista(nome, padrao=()):
    valor = os.environ.get(nome)
    if not valor:
        return list(padrao)
    return [item.strip() for item in valor.split(",") if item.strip()]


DEBUG = env_bool("DEBUG", False)

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-inseguro-nao-usar-em-producao"
    else:
        raise ImproperlyConfigured(
            "Defina a variável de ambiente SECRET_KEY (ou DEBUG=1 só para desenvolvimento local)."
        )

ALLOWED_HOSTS = env_lista(
    "ALLOWED_HOSTS", ["localhost", "127.0.0.1", "testserver"] if DEBUG else []
)
CSRF_TRUSTED_ORIGINS = env_lista("CSRF_TRUSTED_ORIGINS")

# --- Aplicações --------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    # Frente 1
    "core",
    "contas",
    "catalogo",
    "configuracao",
    # As demais frentes adicionam seus apps aqui (agenda, clientes, combos, ...)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.LimiteRequisicoesMiddleware",
]

ROOT_URLCONF = "renove.urls"
WSGI_APPLICATION = "renove.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Banco -------------------------------------------------------------------
# PostgreSQL é o banco do projeto (intervalos e restrição de exclusão — seção 10.2).
# Local: `docker compose up -d db` (veja docker-compose.yml).

DATABASES = {
    "default": dj_database_url.config(
        env="DATABASE_URL",
        default="postgres://renove:renove@localhost:5432/renove",
        conn_max_age=60,
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Autenticação ------------------------------------------------------------

AUTH_USER_MODEL = "contas.Usuario"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "/entrar/"

# Sessão da Ana expira após 8 h sem uso (UC06). SAVE_EVERY_REQUEST renova o prazo a cada uso.
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_HTTPONLY = True  # o token vai para o JS via <meta name="csrf-token">
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG

# Política de bloqueio de login (RNF-08 / UC06): 5 falhas em 15 min => espera de 15 min.
LOGIN_MAX_FALHAS = 5
LOGIN_JANELA_MINUTOS = 15

# --- HTTPS e cabeçalhos ------------------------------------------------------

SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", not DEBUG)
SECURE_HSTS_SECONDS = env_int("HSTS_SEGUNDOS", 0 if DEBUG else 3600)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if env_bool("CONFIAR_PROXY_HTTPS", False):
    # Ligue em hospedagens que terminam o HTTPS num proxy e enviam X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- API (DRF) ---------------------------------------------------------------
# Padrão SEGURO: todo endpoint exige a Ana autenticada. Endpoints públicos precisam
# declarar permission_classes = [AllowAny] explicitamente.

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["contas.permissoes.EhAna"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "core.erros.tratar_excecao",
}

# --- Internacionalização / tempo --------------------------------------------
# O fuso do negócio é uma configuração de implantação (não do banco): o relógio
# oficial do servidor (core.relogio) usa este valor. RN-27.

LANGUAGE_CODE = "pt-br"
TIME_ZONE = os.environ.get("APP_TIMEZONE", "America/Sao_Paulo")
USE_I18N = True
USE_TZ = True

# --- Arquivos estáticos ------------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# --- Limite de requisições por IP (RNF-09) ----------------------------------
# Cada regra: método, prefixo da URL, máximo de requisições na janela (segundos).

LIMITES_REQUISICAO = [
    {
        "nome": "pedidos_publicos",
        "metodo": "POST",
        "prefixo": "/api/publico/solicitacoes",
        "maximo": 20,
        "janela_s": 3600,
    },
]
# Ative só atrás de um proxy confiável: usa o ÚLTIMO IP de X-Forwarded-For (o que o proxy anexou).
CONFIAR_X_FORWARDED_FOR = env_bool("CONFIAR_X_FORWARDED_FOR", False)

# --- Rotinas agendadas e backup ---------------------------------------------

# Token para disparar as rotinas por HTTP (cron externo gratuito). Vazio = endpoint desligado.
CRON_TOKEN = os.environ.get("CRON_TOKEN", "")
BACKUP_DIR = os.environ.get("BACKUP_DIR", "")
BACKUP_RETENCAO_DIAS = env_int("BACKUP_RETENCAO_DIAS", 7)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}
