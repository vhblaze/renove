"""API pública (Frente 3, seção 13.2). Sem login: toda rota aqui declara `AllowAny` e está na lista branca
do teste de segurança (tests/test_seguranca.py, ABERTAS). Nenhuma resposta traz dado de outra cliente (RN-25).

    GET  /api/publico/catalogo                                        RF-01
    POST /api/publico/solicitacoes   (cabeçalho Idempotency-Key)      RF-03 · 201 · 409 HORARIO_OCUPADO ·
                                                                      422 VALIDACAO/FORA_DA_JANELA · 429 LIMITE_CELULAR
    GET  /api/publico/area/{token}                                    RF-05 · 404 genérico (CT-18)
    POST /api/publico/area/{token}/agendamentos/{codigo}/cancelamento RF-06 · 200 · 409 FORA_DO_PRAZO

Os horários livres (RF-02) já existem: GET /api/publico/disponibilidade (Frente 2).
O token da Minha área viaja no caminho; o filtro core.logs.MascararTokens o tira dos logs.
"""

import re
from datetime import timedelta

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from catalogo.models import PlanoCombo, Servico
from clientes.servicos import cliente_pelo_token
from configuracao.models import Configuracao
from core import relogio
from core.erros import ErroDominio

from . import servicos
from .serializers import PedidoSerializer

_CHAVE_VALIDA = re.compile(r"^[A-Za-z0-9_\-]{16,100}$")


class _Publica(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []


def _link_invalido():
    # Mesma resposta para token inexistente, adulterado ou de cliente anonimizada: nada a descobrir (CT-18).
    return ErroDominio("LINK_INVALIDO", "Link inválido. Peça um novo link à Ana.", status=404)


class CatalogoView(_Publica):
    """Serviços e planos ATIVOS (T01) e o que a tela de pedido precisa saber do calendário."""

    def get(self, request):
        cfg, hoje = Configuracao.obter(), relogio.hoje()
        resposta = Response(
            {
                "servicos": [
                    {
                        "id": str(s.id),
                        "nome": s.nome,
                        "duracao_min": s.duracao_min,
                        "preco_centavos": s.preco_avulso_centavos,
                        "aceita_combo": s.aceita_combo,
                    }
                    for s in Servico.objects.filter(ativo=True)
                ],
                "planos": [
                    {
                        "id": str(p.id),
                        "nome": p.nome,
                        "quantidade_sessoes": p.quantidade_sessoes,
                        "validade_dias": p.validade_dias,
                        "preco_centavos": p.preco_centavos,
                    }
                    for p in PlanoCombo.objects.filter(ativo=True)
                ],
                "hoje": hoje.isoformat(),  # "hoje" do SERVIDOR (RN-27), nunca o do celular
                "ultimo_dia": (hoje + timedelta(days=cfg.horizonte_dias)).isoformat(),
                "antecedencia_horas": cfg.antecedencia_pedido_horas,
                "cancelamento_horas": cfg.cancelamento_sem_prejuizo_horas,
                "limite_pedidos": cfg.limite_pedidos_celular,
                "whatsapp_ana": servicos.link_whatsapp_ana(cfg),
            }
        )
        resposta["Cache-Control"] = "no-cache"  # pode guardar, mas confere com o servidor a cada uso
        return resposta


@method_decorator(csrf_protect, name="dispatch")
class SolicitacoesView(_Publica):
    def post(self, request):
        chave = request.headers.get("Idempotency-Key", "")
        if not _CHAVE_VALIDA.match(chave):
            raise ErroDominio(
                "VALIDACAO",
                "Recarregue a página e tente de novo.",
                {"campos": {"Idempotency-Key": ["Cabeçalho obrigatório (16 a 100 caracteres)."]}},
                status=422,
            )
        dados = PedidoSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        return Response(servicos.criar_pedido(chave, dict(dados.validated_data)), status=201)


class AreaView(_Publica):
    def get(self, request, token):
        cliente = cliente_pelo_token(token)
        if cliente is None:
            raise _link_invalido()
        return Response(servicos.dados_da_area(cliente))


@method_decorator(csrf_protect, name="dispatch")
class CancelamentoView(_Publica):
    def post(self, request, token, codigo):
        cliente = cliente_pelo_token(token)
        if cliente is None:
            raise _link_invalido()
        return Response(servicos.cancelar_pela_cliente(cliente, codigo))
