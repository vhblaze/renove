# Contrato da agenda (Frente 2) para as Frentes 3, 4 e 5

Tudo que escreve ou lê horários passa pelo app `agenda`. **Nunca** grave `Agendamento` direto de outro app: as funções abaixo
fazem a trava, as validações, o evento de auditoria e os ganchos na mesma transação.

## 1. O que cada frente chama

| Quem | Precisa de | Função / rota |
|---|---|---|
| Frente 3 (pedido do site) | Horários livres públicos | `GET /api/publico/disponibilidade?servico=<uuid>&data=AAAA-MM-DD` |
| Frente 3 | Criar o pedido | `agenda.servicos.reservar(cliente=, servico=, inicio=, origem="SITE", preferencia="", observacao="")` |
| Frente 3 | Cliente cancela pelo link | `agenda.transicoes.transicionar(id, "CANCELADO", autor="CLIENTE")` |
| Frente 4 (painel) | Aprovar / recusar | `transicionar(id, "CONFIRMADO", autor="ANA", versao=N)` · `transicionar(id, "RECUSADO", autor="ANA", motivo="...")` |
| Frente 4 | Agendar direto | `reservar(..., origem="PAINEL")` (nasce CONFIRMADO) |
| Frente 4 | Cancelar pela Ana | `transicionar(id, "CANCELADO", autor="ANA", motivo="...", debitar_tardio=True)` |
| Frente 4 | Remarcar | `agenda.servicos.remarcar(id, novo_inicio, motivo="", versao=N)` |
| Frente 4 | Realizado / falta / correção | `transicionar(id, "REALIZADO"/"NAO_COMPARECEU", autor="ANA")` · correção: `NAO_COMPARECEU → REALIZADO` com `motivo` |
| Frente 4 | Mostrar o item em conflito (UC08 A1) | `agenda.servicos.localizar_conflitos(inicio, fim, ignorar_id=None)` → `{"agendamentos": [...], "bloqueios": [...]}` (**só para a Ana**) |
| Frente 4 | Horários livres para agendar direto | `GET /api/agenda/horarios-livres?servico=&data=` (sem antecedência nem horizonte, RN-10) |
| Frente 4 | Agenda e histórico | `GET /api/agenda?de=&ate=` · `GET /api/agendamentos/{id}/historico` |
| Frente 4 | Bloqueios | `POST /api/bloqueios` (`{"data","atalho":"manha\|tarde\|dia_inteiro"}` ou `{"inicio","fim"}`) · `DELETE /api/bloqueios/{id}` |
| Frente 5 (combos) | Debitar **na mesma transação** (D-08) | gancho `core.ganchos.apos_transicao_agendamento` (seção 3) |
| Frente 5 | Cliente | o esqueleto `clientes.Cliente` já existe (seção 4) |

As rotas de aprovar/recusar/cancelar/realizado/falta/remarcar **ainda não têm endpoint HTTP**: são da Frente 4 (e a lógica de combo da Frente 5). As funções de domínio já estão prontas e testadas; o endpoint é uma camada fina em cima (valide a entrada, chame a função, devolva `agendamento_para_dict`).

## 2. Erros (`ErroDominio`: `codigo`, `status`) — o front escolhe o texto pelo código

| Código | HTTP | Quando |
|---|---|---|
| `HORARIO_OCUPADO` | 409 | Conflito com agendamento ou bloqueio (RN-01). **Sem detalhes de propósito** (a resposta pode ir à cliente, RN-25) |
| `FORA_DA_JANELA` | 422 | Site: menos de 3 h de antecedência ou além de 30 dias (RN-05) |
| `FORA_DO_FUNCIONAMENTO` | 422 | O atendimento inteiro não cabe no horário (RN-02, CT-02) |
| `LIMITE_CELULAR` | 429 | 3º pedido futuro do mesmo celular pelo site (RN-08) |
| `SERVICO_INDISPONIVEL` | 422 | Serviço inativo |
| `VALIDACAO` | 422 | Horário sem fuso, fora da grade (site), motivo obrigatório ausente |
| `EXPIRADO` | 409 | Agir sobre pedido vencido ou já expirado (CT-14) |
| `TRANSICAO_INVALIDA` | 409 | Transição fora da tabela da seção 6.3 ou autor não permitido |
| `VERSAO_DESATUALIZADA` | 409 | `versao` enviada ≠ atual (CT-20) |
| `FORA_DO_PRAZO` | 409 | Cliente cancelando com menos de 24 h (RN-12) |
| `AINDA_NAO_COMECOU` | 409 | Realizado/falta antes do início (RN-14/15) |
| `BLOQUEIO_CONFLITA` | 409 | Bloqueio sobre SOLICITADO/CONFIRMADO; `detalhes.agendamentos` lista os conflitos (RN-24) |
| `NAO_ENCONTRADO` | 404 | Id inexistente |

## 3. Ganchos: como a Frente 5 debita o combo sem a agenda conhecer combos

```python
from core import ganchos
from core.erros import ErroDominio

@ganchos.apos_transicao_agendamento          # registre em <app>/apps.py -> ready()
def debitar_combo(agendamento, evento, opcoes):
    # Roda DENTRO da transação, depois de gravar a mudança e o evento. Levantar ErroDominio desfaz TUDO.
    if not agendamento.combo_id:
        return
    if evento.tipo in ("REALIZADO", "FALTA", "CORRECAO"): ...   # débito "realizado"/"falta"; CORRECAO mantém o débito
    if evento.tipo == "CANCELADO" and opcoes["tardio"] and opcoes["debitar_tardio"]: ...  # cancelamento tardio (P-07)
    if evento.tipo == "REMARCADO": ...   # opcoes["inicio_anterior"]; vetar se o combo não cobre a nova data (US-08)
    if evento.tipo == "CRIADO": ...      # validar RN-16 (saldo, validade, serviço aceita combo)
```

- `evento.tipo`: `CRIADO`, `APROVADO`, `RECUSADO`, `EXPIRADO`, `CANCELADO`, `REMARCADO`, `REALIZADO`, `FALTA`, `CORRECAO`.
- Como o gancho roda na transação da mudança, **nunca existe "realizado" sem o débito**, e duas abas não geram dois débitos (a 2ª recebe `VERSAO_DESATUALIZADA`, CT-20).
- Nos testes, os ganchos voltam ao estado de partida a cada teste (`tests/conftest.py`).

## 4. Decisões de modelagem que as outras frentes precisam saber

1. **`clientes.Cliente` é só o esqueleto**, criado porque `Agendamento` aponta para ele. A **Frente 5 é a dona**: CRUD, anonimização, `localizar_ou_criar_por_celular`, link da Minha área. Pode acrescentar campos e migrações; a agenda só usa `id`, `nome`, `celular`.
2. **`Agendamento.combo_id` é um UUID simples**, não uma `ForeignKey`, porque a tabela do combo nasce na Frente 5. Ao criar `ComboCliente`, troque por `ForeignKey` numa migração (os valores já são os ids).
3. **`ocupa_ate` = fim + intervalo vigente na criação.** Usamos ele (no banco e nas consultas) em vez de `fim + 10 min` fixo: assim o intervalo vale nos dois lados, a restrição de exclusão acompanha a configuração e **mudar o parâmetro nunca reescreve agendamentos existentes** (seção 5.1).
4. **Expiração "preguiçosa":** um pedido com `expira_em <= agora` **já não ocupa o horário**, mesmo antes da rotina. Horários livres, a agenda, o bloqueio e a própria reserva tratam o vencido como livre (e `reservar` o marca EXPIRADO sob a trava). A rotina `expirar_pedidos` (`agenda/rotinas.py`) só organiza o banco; por isso pode rodar a cada 15 min no plano gratuito (veja o guia de deploy).
5. **Cada evento carrega a `versao`** do agendamento; há **um evento por versão** (restrição única). Isso ordena o histórico sem depender do relógio e impede evento duplicado.
6. **Uma única trava** (`Configuracao.obter_travada()`) para pedido, agendamento direto, remarcação e bloqueio. A restrição de exclusão do PostgreSQL (migração `0002`) é a segunda linha de defesa e **só existe em PostgreSQL**: em SQLite a trava não serializa nada, então **não confie em SQLite para concorrência**.
7. **Privacidade (RN-25):** `GET /api/publico/disponibilidade` devolve só janelas `{inicio, fim}`. O erro `HORARIO_OCUPADO` não diz se foi agendamento ou bloqueio. `localizar_conflitos` e `agendamento_para_dict` trazem dados da cliente: **só para a Ana**.

## 5. Validador de funcionamento (CT-32)

`agenda/funcionamento.py` está registrado em `AgendaConfig.ready()`: `PUT /api/configuracao` que deixaria agendamentos futuros
(SOLICITADO vigente ou CONFIRMADO) fora do horário responde `409 AGENDAMENTOS_AFETADOS` com a lista (`codigo`, `inicio`, `servico`, `status`).

## 6. Testes

| CT | Onde |
|---|---|
| CT-01 a CT-06 | `tests/test_agenda_disponibilidade.py` (função pura) e `tests/test_agenda_reserva.py` |
| CT-07, CT-08 | `tests/test_agenda_concorrencia.py` (**PostgreSQL**: 20 pedidos simultâneos × 10 repetições; pedido × bloqueio; tempestade mista) |
| CT-10, CT-12, CT-13, CT-14, CT-15, CT-16, CT-17, CT-26 | `tests/test_agenda_reserva.py`, `tests/test_agenda_transicoes.py` |
| CT-20 | `tests/test_agenda_transicoes.py` (sequencial) e `tests/test_agenda_concorrencia.py` (simultâneo) |
| CT-32, CT-33 | `tests/test_agenda_bloqueios_funcionamento.py`, `tests/test_agenda_api.py` |

Os testes de concorrência foram **validados por mutação**: sem a trava, os de pedido × bloqueio falham; sem trava, sem checagem e sem a restrição do banco, o CT-07 falha ("20 gravados, esperado 1").
