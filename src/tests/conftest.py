import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from catalogo.models import Servico
from clientes.models import Cliente
from contas.models import Usuario
from core import ganchos, relogio

SENHA = "SenhaForte#2026"


@pytest.fixture(autouse=True)
def _isolar_estado_global():
    """Relógio e ganchos são globais: nenhum teste pode vazar estado para o próximo.
    Os ganchos voltam ao que os apps registraram ao subir (ex.: o validador de funcionamento da agenda)."""
    foto = ganchos.copiar_registro()
    yield
    relogio.liberar()
    ganchos.restaurar_registro(foto)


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


# ---- Agenda -------------------------------------------------------------------------------


@pytest.fixture
def relogio_fixo():
    """Congela o relógio oficial em segunda-feira, 02/11/2026 10:00 (veja tests/utilagenda.py)."""
    from tests.utilagenda import AGORA

    with relogio.congelado(AGORA):
        yield AGORA


@pytest.fixture
def novo_cliente(db):
    """Fábrica de clientes com celular único: novo_cliente("Mariana")."""
    contador = {"n": 0}

    def criar(nome="Mariana Costa"):
        contador["n"] += 1
        return Cliente.objects.create(nome=nome, celular=f"+55349{contador['n']:08d}")

    return criar


@pytest.fixture
def cliente(novo_cliente):
    return novo_cliente()


@pytest.fixture
def servicos(carga):
    """Os três serviços da carga inicial: relaxante, drenagem (60 min) e renascer (90 min)."""
    return {
        "relaxante": Servico.objects.get(nome="Massagem Relaxante"),
        "drenagem": Servico.objects.get(nome="Drenagem Linfática"),
        "renascer": Servico.objects.get(nome="Renascer"),
    }
