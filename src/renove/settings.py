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

# O Render define RENDER_EXTERNAL_HOSTNAME (ex.: renove.onrender.com) em todo serviço web.
_host_render = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
if _host_render:
    ALLOWED_HOSTS.append(_host_render)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_host_render}")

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
    # Frente 2 (o esqueleto de `clientes` é da Frente 5; a agenda precisa dele)
    "clientes",
    "agenda",
    # Frente 3
    "publico",
    # Frente 4
    "painel",
    # Frente 5
    "combos",
    # Frente 6
    "gestao",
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
    "core.middleware.SemCacheMiddleware",
]

# Os corpos JSON do sistema são minúsculos; o padrão do Django (2,5 MB) é folgado demais para
# endpoints públicos. Só vale de verdade com o DRF >= 3.18.3 (versões antigas ignoravam o limite).
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024

# O /admin/ do Django tem login PRÓPRIO, sem o bloqueio de 5 falhas/15 min da Ana (RNF-08):
# ficaria como porta dos fundos para força bruta. Por isso só existe em desenvolvimento, a menos
# que alguém ligue de propósito (ADMIN_HABILITADO=1) e por tempo limitado.
ADMIN_HABILITADO = env_bool("ADMIN_HABILITADO", DEBUG)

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

# Fora do modo dev o banco precisa ser informado de propósito: um padrão "renove:renove@localhost"
# silencioso em produção esconderia erro de configuração.
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    if DEBUG:
        DATABASE_URL = "postgres://renove:renove@localhost:5432/renove"
    else:
        raise ImproperlyConfigured("Defina a variável de ambiente DATABASE_URL (veja .env.example).")

DATABASES = {
    "default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, conn_health_checks=True)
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
# Validade do link de redefinição de senha enviado por e-mail (D-11, Should).
PASSWORD_RESET_TIMEOUT = 60 * 60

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
    # Minha área (Frente 3): o token tem 256 bits, então adivinhar é inviável; o limite só corta abuso.
    {"nome": "area_leitura", "metodo": "GET", "prefixo": "/api/publico/area/", "maximo": 300, "janela_s": 3600},
    {"nome": "area_cancelamento", "metodo": "POST", "prefixo": "/api/publico/area/", "maximo": 30, "janela_s": 3600},
    # O bloqueio do login é por e-mail (exigência da especificação) e permite travar a Ana de
    # propósito; estes limites por IP encarecem a força bruta e o abuso, sem substituir o bloqueio.
    {"nome": "login", "metodo": "POST", "prefixo": "/api/auth/login", "maximo": 30, "janela_s": 3600},
    {"nome": "recuperacao", "metodo": "POST", "prefixo": "/api/auth/recuperacao", "maximo": 10, "janela_s": 3600},
    # O cron externo chama a cada ~5 min (12/h); sobra margem para disparos manuais.
    {"nome": "cron", "metodo": "POST", "prefixo": "/api/interno/rotinas", "maximo": 60, "janela_s": 3600},
    {"nome": "diagnostico_ip", "metodo": "GET", "prefixo": "/api/interno/ip", "maximo": 30, "janela_s": 3600},
]
# Ative só atrás de um proxy confiável: usa o ÚLTIMO IP de X-Forwarded-For (o que o proxy anexou).
CONFIAR_X_FORWARDED_FOR = env_bool("CONFIAR_X_FORWARDED_FOR", False)
# Quantos proxies confiáveis existem entre o cliente e o Django (hospedagem + CDN...). O IP do
# cliente é a N-ésima entrada de X-Forwarded-For contada do fim. Descubra com GET /api/interno/ip.
PROXIES_CONFIAVEIS = max(1, env_int("PROXIES_CONFIAVEIS", 1))

# --- Rotinas agendadas e backup ---------------------------------------------

# Token para disparar as rotinas por HTTP (cron externo gratuito). Vazio = endpoint desligado.
CRON_TOKEN = os.environ.get("CRON_TOKEN", "")
BACKUP_DIR = os.environ.get("BACKUP_DIR", "")
BACKUP_RETENCAO_DIAS = env_int("BACKUP_RETENCAO_DIAS", 7)

# --- E-mail transacional (RF-18, RF-20) --- veja core/email.py
EMAIL_PROVEDOR = os.environ.get("EMAIL_PROVEDOR", "console")
EMAIL_REMETENTE = os.environ.get("EMAIL_REMETENTE", "")
EMAIL_API_KEY = os.environ.get("EMAIL_API_KEY", "")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    # O token da Minha área viaja no caminho da URL (contrato 13.2) e nunca pode ir para o log (RNF-09).
    "filters": {"mascarar_tokens": {"()": "core.logs.MascararTokens"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "filters": ["mascarar_tokens"]}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}
