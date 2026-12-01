from datetime import timedelta

from core import relogio
from core.agendador import diaria, rotina

from .models import PedidoIdempotente

RETENCAO_DIAS = 7


@rotina("limpar_chaves_idempotencia", diaria(hora=4, minuto=45))
def limpar_chaves_idempotencia():
    """Repetições acontecem em segundos ou minutos; uma semana é folga de sobra."""
    apagadas, _ = PedidoIdempotente.objects.filter(
        criado_em__lt=relogio.agora() - timedelta(days=RETENCAO_DIAS)
    ).delete()
    return f"{apagadas} chave(s) de idempotência antiga(s) removida(s)"
