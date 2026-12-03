"""Dados FICTÍCIOS para a homologação (Definition of Done: "implantado em homologação com dados fictícios").

    python manage.py dados_demo --sim-sao-dados-ficticios

Cria clientes, combos, vendas, atendimentos passados (realizados, falta), agendamentos futuros, pedidos pendentes
do site e despesas, sempre pelas regras do sistema (reservar, transicionar, registrar_venda): eventos e movimentos
ficam iguais aos de uso real. Os celulares são +55 34 90000-00xx (inexistentes) e as clientes levam "[demo]" nas
observações.

Proteções: exige a confirmação explícita, exige a carga inicial e RECUSA rodar se já houver cliente que não seja de
demonstração (para nunca misturar com dados reais). Rodar de novo não duplica nada.
"""

from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from agenda.disponibilidade import horarios_livres
from agenda.models import Origem
from agenda.servicos import reservar
from agenda.transicoes import transicionar
from catalogo.models import PlanoCombo, Servico
from clientes.models import Cliente
from clientes.servicos import novo_token_area
from combos.servicos import registrar_venda, vencer_combos
from core import relogio
from gestao.models import Despesa

MARCA = "[demo] dado fictício"
CLIENTES = [
    ("Carla Souza", "carla.demo@exemplo.com"),
    ("Mariana Costa", ""),
    ("Beatriz Lima", "beatriz.demo@exemplo.com"),
    ("Juliana Alves", ""),
    ("Fernanda Rocha", ""),
    ("Patrícia Melo", "patricia.demo@exemplo.com"),
    ("Renata Dias", ""),
    ("Luciana Prado", ""),
]


def _dia_util(base, deslocamento):
    """Dia `deslocamento` dias a partir de `base`, pulando domingo (a Renove fecha)."""
    dia = base + timedelta(days=deslocamento)
    while dia.weekday() == 6:
        dia += timedelta(days=1 if deslocamento >= 0 else -1)
    return dia


class Command(BaseCommand):
    help = "Preenche a homologação com dados FICTÍCIOS (nunca use em produção com dados reais)."

    def add_arguments(self, parser):
        parser.add_argument("--sim-sao-dados-ficticios", action="store_true", dest="confirmado",
                            help="Confirmação obrigatória: este banco é de homologação/testes.")

    def handle(self, *args, confirmado=False, **opcoes):
        if not confirmado:
            raise CommandError("Confirme com --sim-sao-dados-ficticios (só para homologação).")
        if not Servico.objects.exists() or not PlanoCombo.objects.exists():
            raise CommandError("Rode antes: python manage.py carga_inicial")
        if Cliente.objects.exclude(observacoes=MARCA).exists():
            raise CommandError("Há clientes reais neste banco. Os dados de demonstração não serão misturados a eles.")
        if Cliente.objects.filter(observacoes=MARCA).exists():
            self.stdout.write("Os dados de demonstração já estão carregados. Nada a fazer.")
            return
        with transaction.atomic():
            link = self._carregar()
        self.stdout.write(self.style.SUCCESS("Dados de demonstração carregados."))
        self.stdout.write(f"Minha área da Carla (cliente fictícia): /area/{link}/")

    def _carregar(self):
        fuso, agora, hoje = relogio.fuso(), relogio.agora(), relogio.hoje()
        s = {x.nome: x for x in Servico.objects.all()}
        drenagem, relaxante, renascer = s["Drenagem Linfática"], s["Massagem Relaxante"], s["Renascer"]
        mensal, quinzenal = PlanoCombo.objects.get(nome="Combo Mensal"), PlanoCombo.objects.get(nome="Combo Quinzenal")

        c = {}
        for i, (nome, email) in enumerate(CLIENTES, start=1):
            c[nome.split()[0]] = Cliente.objects.create(
                nome=nome, celular=f"+553490000{i:04d}", email=email, observacoes=MARCA
            )

        def momento(dia, hhmm):
            h, m = (int(x) for x in hhmm.split(":"))
            return datetime.combine(dia, time(h, m), tzinfo=fuso)

        def passado(cliente, servico, dias_atras, hhmm, resultado="REALIZADO", combo=None):
            """Atendimento no passado: cria com o relógio "voltado" para antes e conclui depois do início."""
            inicio = momento(_dia_util(hoje, -dias_atras), hhmm)
            with relogio.congelado(inicio - timedelta(days=1)):
                ag = reservar(cliente=cliente, servico=servico, inicio=inicio, origem=Origem.PAINEL,
                              combo_id=combo.id if combo else None)
            with relogio.congelado(inicio + timedelta(minutes=servico.duracao_min)):
                transicionar(ag.pk, resultado, autor="ANA")
            return ag

        def vender_avulsa(ag, forma="PIX"):
            with relogio.congelado(ag.fim + timedelta(minutes=5)):
                registrar_venda(cliente=ag.cliente, tipo="SESSAO_AVULSA", forma_pagamento=forma, agendamento=ag)

        def proximo_horario(servico, dias, depois_de="08:00"):
            """Primeiro horário livre (regras do painel) a partir de `dias` dias de hoje."""
            for d in range(dias, dias + 14):
                dia = hoje + timedelta(days=d)
                for janela in horarios_livres(servico, dia, para_site=False):
                    if janela.inicio.astimezone(fuso).strftime("%H:%M") >= depois_de:
                        return janela.inicio
            raise CommandError("Não encontrei horário livre para os dados de demonstração.")

        # Combos: a Carla comprou um Mensal há 25 dias; a Beatriz tem um Quinzenal que já venceu.
        with relogio.congelado(agora - timedelta(days=25)):
            combo_carla = registrar_venda(cliente=c["Carla"], tipo="COMBO", forma_pagamento="PIX", plano=mensal).combo
        with relogio.congelado(agora - timedelta(days=50)):
            registrar_venda(cliente=c["Beatriz"], tipo="COMBO", forma_pagamento="DINHEIRO", plano=quinzenal,
                            valor_cobrado_centavos=13500, motivo_desconto="Promoção de aniversário")

        # Histórico: atendimentos realizados (com e sem combo), uma falta e clientes antigas (sem retorno > 60 dias).
        passado(c["Carla"], drenagem, 20, "09:00", combo=combo_carla)
        passado(c["Carla"], relaxante, 10, "10:30", combo=combo_carla)
        passado(c["Beatriz"], drenagem, 40, "14:00")
        vender_avulsa(passado(c["Mariana"], relaxante, 8, "15:30"))
        vender_avulsa(passado(c["Juliana"], renascer, 5, "16:00"), forma="CREDITO")
        passado(c["Fernanda"], drenagem, 3, "11:00", resultado="NAO_COMPARECEU")
        vender_avulsa(passado(c["Renata"], drenagem, 75, "09:00"))
        vender_avulsa(passado(c["Luciana"], relaxante, 90, "17:00"), forma="DINHEIRO")

        # Futuro: confirmados (um amanhã, para os lembretes) e pedidos do site aguardando a Ana.
        reservar(cliente=c["Carla"], servico=drenagem, inicio=proximo_horario(drenagem, 1, "09:00"),
                 origem=Origem.PAINEL, combo_id=combo_carla.id)
        reservar(cliente=c["Patrícia"], servico=relaxante, inicio=proximo_horario(relaxante, 2, "14:00"),
                 origem=Origem.PAINEL, preferencia="Pedras quentes")
        reservar(cliente=c["Juliana"], servico=renascer, inicio=proximo_horario(renascer, 4, "10:00"), origem=Origem.PAINEL)
        for nome, servico, dias, hora in (("Mariana", drenagem, 2, "16:00"), ("Fernanda", relaxante, 3, "10:00")):
            inicio = proximo_horario(servico, dias, hora)
            if inicio >= agora + timedelta(hours=3):  # pedido do site respeita a antecedência mínima (RN-05)
                reservar(cliente=c[nome], servico=servico, inicio=inicio, origem=Origem.SITE)

        for descricao, categoria, valor, dias in (("Óleo de massagem", "Materiais", 4590, 12),
                                                  ("Lençóis descartáveis", "Materiais", 3200, 6),
                                                  ("Aluguel da sala", "Sala", 60000, 2)):
            Despesa.objects.create(descricao=descricao, categoria=categoria, valor_centavos=valor,
                                   data=hoje - timedelta(days=dias))

        vencer_combos()  # o que a rotina diária faria: o Quinzenal da Beatriz passa a VENCIDO (RN-18)
        return novo_token_area(c["Carla"])
