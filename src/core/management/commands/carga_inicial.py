from datetime import time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogo.models import PlanoCombo, Servico
from configuracao.models import Configuracao, FuncionamentoPeriodo, substituir_periodos
from core.formatos import normalizar_celular_br

# Catálogo informado pela cliente em 08/10/2026 (seção 5.1 da especificação).
SERVICOS = [
    # nome, duração (min), preço (centavos), aceita combo
    ("Massagem Relaxante", 60, 9000, True),  # pedras quentes ou ventosa = preferência (D-09)
    ("Drenagem Linfática", 60, 9000, True),
    ("Renascer", 90, 12000, False),  # serviço de 90 min, não combo (D-01, P-06)
]
PLANOS = [
    # nome, sessões, validade (dias), preço (centavos)
    ("Combo Quinzenal", 2, 30, 15000),
    ("Combo Mensal", 5, 60, 35000),
]


class Command(BaseCommand):
    help = (
        "Carga inicial: parâmetros, funcionamento (seg–sáb 08–20), serviços e planos. "
        "Idempotente: não sobrescreve nada que a Ana já tenha alterado."
    )

    def add_arguments(self, parser):
        parser.add_argument("--whatsapp", help="WhatsApp da Ana (ex.: '(34) 99999-0000')")
        parser.add_argument("--email-avisos", help="E-mail que recebe o aviso de novos pedidos")

    @transaction.atomic
    def handle(self, *args, **opcoes):
        cfg = Configuracao.obter()
        if opcoes["whatsapp"]:
            try:
                cfg.whatsapp_ana = normalizar_celular_br(opcoes["whatsapp"])
            except ValueError as erro:
                raise CommandError(f"WhatsApp inválido: {erro}") from erro
        if opcoes["email_avisos"]:
            cfg.email_avisos = opcoes["email_avisos"]
        cfg.save()

        if not FuncionamentoPeriodo.objects.exists():
            substituir_periodos([(dia, time(8, 0), time(20, 0)) for dia in range(6)])  # seg..sáb
            self.stdout.write("Funcionamento: seg–sáb 08:00–20:00 (domingo fechado)")

        novos = 0
        for nome, duracao, preco, aceita in SERVICOS:
            _, criado = Servico.objects.get_or_create(
                nome=nome,
                defaults={"duracao_min": duracao, "preco_avulso_centavos": preco, "aceita_combo": aceita},
            )
            novos += criado
        self.stdout.write(f"Serviços: {novos} criado(s), {len(SERVICOS) - novos} já existia(m)")

        novos = 0
        for nome, sessoes, validade, preco in PLANOS:
            _, criado = PlanoCombo.objects.get_or_create(
                nome=nome,
                defaults={"quantidade_sessoes": sessoes, "validade_dias": validade, "preco_centavos": preco},
            )
            novos += criado
        self.stdout.write(f"Planos: {novos} criado(s), {len(PLANOS) - novos} já existia(m)")
        self.stdout.write(self.style.SUCCESS("Carga inicial concluída."))
