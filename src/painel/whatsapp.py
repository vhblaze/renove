"""Mensagens prontas do WhatsApp (seção 11.5, RF-19, D-12): só links `wa.me`, sem integração por API.

Helper da Frente 4, reutilizável pelas Frentes 3 e 6. O link em si vem de `core.formatos.link_whatsapp`
(Frente 1); aqui ficam os TEXTOS, com data e hora no fuso do negócio (RN-27), em pt-BR (RNF-18).

Exemplos (seção 11.5):
    Aprovação: Olá, Mariana! Seu horário está confirmado: Drenagem Linfática, qui 22/10 às 14:00. ...
    Recusa:    Olá, Mariana! Infelizmente não consigo atender qui 22/10 às 14:00. Que tal outro horário? <link>
    Lembrete:  Olá, Carla! Lembrando sua sessão amanhã, sex 23/10 às 14:00. Até lá!
"""

from configuracao.models import Configuracao
from core import relogio
from core.formatos import link_whatsapp

DIAS_DA_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def quando(agendamento) -> str:
    """'qui 22/10 às 14:00', sempre no fuso configurado (nunca no do servidor ou do celular)."""
    local = agendamento.inicio.astimezone(relogio.fuso())
    return f"{DIAS_DA_SEMANA[local.weekday()]} {local:%d/%m} às {local:%H:%M}"


def primeiro_nome(nome: str) -> str:
    partes = (nome or "").split()
    return partes[0] if partes else ""


def _saudacao(agendamento) -> str:
    nome = primeiro_nome(agendamento.cliente.nome)
    return f"Olá, {nome}!" if nome else "Olá!"


def mensagem_aprovacao(agendamento, link_minha_area: str = "") -> str:
    """Texto de horário confirmado. O link da Minha área entra quando a Frente 5 gerar o token (D-02)."""
    texto = f"{_saudacao(agendamento)} Seu horário está confirmado: {agendamento.servico_nome}, {quando(agendamento)}."
    if link_minha_area:
        horas = Configuracao.obter().cancelamento_sem_prejuizo_horas
        texto += f" Acompanhe ou cancele (até {horas} h antes): {link_minha_area}"
    return texto


def mensagem_recusa(agendamento, link_site: str) -> str:
    return (
        f"{_saudacao(agendamento)} Infelizmente não consigo atender {quando(agendamento)}. "
        f"Que tal outro horário? {link_site}"
    )


def mensagem_lembrete(agendamento) -> str:
    return f"{_saudacao(agendamento)} Lembrando sua sessão amanhã, {quando(agendamento)}. Até lá!"


def link_para_cliente(agendamento, mensagem: str = "") -> str:
    """Abre a conversa com a cliente do agendamento, com a mensagem já escrita (se houver)."""
    return link_whatsapp(agendamento.cliente.celular, mensagem)
