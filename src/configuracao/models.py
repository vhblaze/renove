from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction


class Configuracao(models.Model):
    """Parâmetros do negócio (seção 5.1). Existe UMA linha (id=1).

    Essa mesma linha é a TRAVA da agenda (seção 10.2): a Frente 2 faz
    `Configuracao.obter_travada()` dentro da transação antes de gravar qualquer
    agendamento, pedido, remarcação ou bloqueio, serializando todas as escritas de agenda.

    O fuso horário NÃO fica aqui: é configuração de implantação (settings.TIME_ZONE),
    para o relógio oficial não depender de consulta ao banco.
    """

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    intervalo_min = models.PositiveSmallIntegerField(
        "Intervalo entre atendimentos (min)", default=10, validators=[MaxValueValidator(60)]
    )
    grade_min = models.PositiveSmallIntegerField(
        "Grade de inícios (min)", default=30, validators=[MinValueValidator(5), MaxValueValidator(120)]
    )
    antecedencia_pedido_horas = models.PositiveSmallIntegerField(
        "Antecedência mínima para pedir pelo site (h)", default=3, validators=[MaxValueValidator(168)]
    )
    horizonte_dias = models.PositiveSmallIntegerField(
        "Horizonte para pedir pelo site (dias)",
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    expiracao_pedido_horas = models.PositiveSmallIntegerField(
        "Expiração do pedido após criado (h)",
        default=24,
        validators=[MinValueValidator(1), MaxValueValidator(168)],
    )
    expiracao_antes_inicio_horas = models.PositiveSmallIntegerField(
        "Expiração do pedido antes do início (h)", default=2, validators=[MaxValueValidator(48)]
    )
    cancelamento_sem_prejuizo_horas = models.PositiveSmallIntegerField(
        "Antecedência para cancelar sem prejuízo (h)", default=24, validators=[MaxValueValidator(168)]
    )
    limite_pedidos_celular = models.PositiveSmallIntegerField(
        "Limite de pedidos/agendamentos futuros por celular (site)",
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    retencao_meses = models.PositiveSmallIntegerField(
        "Retenção de dados de clientes inativas (meses)",
        default=24,
        validators=[MinValueValidator(1), MaxValueValidator(120)],
    )
    # Contato da Ana (botões wa.me e avisos de novo pedido — P-14)
    whatsapp_ana = models.CharField("WhatsApp da Ana (E.164)", max_length=14, blank=True)
    email_avisos = models.EmailField("E-mail para avisos de novos pedidos", blank=True)
    # RF-20 (Could): lembrete automático por e-mail 24 h antes, para clientes com e-mail
    lembrete_email_ativo = models.BooleanField("Lembrete automático por e-mail 24 h antes", default=False)
    # RF-21 (Could): SHA-256 do token do feed .ics da agenda; vazio = feed desligado
    feed_ics_hash = models.CharField(max_length=64, blank=True)

    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração"
        verbose_name_plural = "configurações"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("A configuração não pode ser apagada.")

    @classmethod
    def obter(cls) -> "Configuracao":
        return cls.objects.get_or_create(pk=1)[0]

    @classmethod
    def obter_travada(cls) -> "Configuracao":
        """Lê a linha com `SELECT ... FOR UPDATE`. SÓ dentro de `transaction.atomic()`."""
        cls.objects.get_or_create(pk=1)
        return cls.objects.select_for_update().get(pk=1)


class FuncionamentoPeriodo(models.Model):
    """Um período de funcionamento num dia da semana. Dia sem períodos = fechado.

    `dia_semana` segue o Python: 0 = segunda ... 5 = sábado, 6 = domingo.
    Um dia pode ter mais de um período (ex.: 08–12 e 14–20).
    """

    dia_semana = models.PositiveSmallIntegerField(
        choices=[(0, "Segunda"), (1, "Terça"), (2, "Quarta"), (3, "Quinta"), (4, "Sexta"), (5, "Sábado"), (6, "Domingo")]
    )
    inicio = models.TimeField()
    fim = models.TimeField()

    class Meta:
        ordering = ["dia_semana", "inicio"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(inicio__lt=models.F("fim")), name="funcionamento_inicio_antes_do_fim"
            ),
            models.CheckConstraint(
                condition=models.Q(dia_semana__lte=6), name="funcionamento_dia_semana_valido"
            ),
        ]

    def __str__(self):
        return f"{self.get_dia_semana_display()} {self.inicio:%H:%M}–{self.fim:%H:%M}"


def periodos_atuais() -> list[tuple]:
    """[(dia_semana, inicio, fim), ...] ordenado. Usado pelas outras frentes e pelo gancho."""
    return list(FuncionamentoPeriodo.objects.values_list("dia_semana", "inicio", "fim"))


def periodos_do_dia(dia_semana: int) -> list[tuple]:
    """[(inicio, fim), ...] do dia (0 = segunda). Lista vazia = dia fechado."""
    return list(
        FuncionamentoPeriodo.objects.filter(dia_semana=dia_semana).values_list("inicio", "fim")
    )


def substituir_periodos(novos: list[tuple]) -> None:
    with transaction.atomic():
        FuncionamentoPeriodo.objects.all().delete()
        FuncionamentoPeriodo.objects.bulk_create(
            [FuncionamentoPeriodo(dia_semana=d, inicio=i, fim=f) for d, i, f in novos]
        )
