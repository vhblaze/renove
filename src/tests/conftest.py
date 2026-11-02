import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from contas.models import Usuario
from core import ganchos, relogio

SENHA = "SenhaForte#2026"


@pytest.fixture(autouse=True)
def _isolar_estado_global():
    """Relógio e ganchos são globais: nenhum teste pode vazar estado para o próximo."""
    yield
    relogio.liberar()
    ganchos.limpar_validadores_para_teste()


@pytest.fixture
def ana(db):
    return Usuario.objects.create_user(
        email="ana@renove.test", password=SENHA, is_staff=True, nome="Ana Victoria"
    )


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def api_ana(ana):
    cliente = APIClient()
    cliente.force_login(ana)
    return cliente


@pytest.fixture
def carga(db):
    call_command("carga_inicial", verbosity=0)
