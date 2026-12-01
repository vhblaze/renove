from datetime import timedelta

from core import relogio
from core.agendador import diaria, rotina

from .models import TentativaAutenticacao


@rotina("limpar_tentativas_login", diaria(hora=4, minuto=30))
def limpar_tentativas_login():
    """O bloqueio só olha os últimos 15 min; guardar mais de 1 dia só faria a tabela crescer."""
    apagadas, _ = TentativaAutenticacao.objects.filter(
        criado_em__lt=relogio.agora() - timedelta(days=1)
    ).delete()
    return f"{apagadas} tentativa(s) antiga(s) removida(s)"
