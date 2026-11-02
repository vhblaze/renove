"""Segunda linha de defesa contra horários duplicados (seção 10.2).

A primeira é a trava (`Configuracao.obter_travada()`); esta é uma restrição de exclusão do
PostgreSQL: dois agendamentos que OCUPAM a agenda não podem ter períodos [inicio, ocupa_ate)
sobrepostos. `ocupa_ate` já inclui o intervalo entre atendimentos, então o intervalo de 10 min vale
nos dois sentidos (RN-01). Em outros bancos (SQLite local) a migração não faz nada.
"""

from django.db import migrations

CRIAR = """
ALTER TABLE agenda_agendamento ADD CONSTRAINT agendamento_sem_sobreposicao
  EXCLUDE USING gist (tstzrange(inicio, ocupa_ate, '[)') WITH &&)
  WHERE (status IN ('SOLICITADO', 'CONFIRMADO', 'REALIZADO', 'NAO_COMPARECEU'))
"""
REMOVER = "ALTER TABLE agenda_agendamento DROP CONSTRAINT IF EXISTS agendamento_sem_sobreposicao"


def criar(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(CRIAR)


def remover(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(REMOVER)


class Migration(migrations.Migration):
    dependencies = [("agenda", "0001_initial")]
    operations = [migrations.RunPython(criar, remover)]
