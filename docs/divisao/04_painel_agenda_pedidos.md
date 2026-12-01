# Frente 4 — Painel da Ana: agenda e pedidos

**Dono:** _a definir_ · **Papel sugerido:** full-stack com foco em UI do painel (mobile)
**Leia antes:** `00_visao_geral.md` · **Seções do documento original:** 4.2, 8.4–8.6, 8.8, 9.5, 9.6, 11

## Status da entrega (atualizado em 01/12/2026)

**Implementado e testado:** pedidos pendentes (aprovar com ou sem combo, recusar), agenda do dia/semana com bloqueios,
**+ Agendar** (US-06, cliente cadastrada ou nova, horário livre, combo aplicável), **Realizado / Faltou** com confirmação,
**corrigir falta**, **remarcar** com horários livres (US-08), cancelar (com débito tardio opcional) e venda sugerida ao
concluir sessão avulsa. Rotas em `painel/atendimentos.py` e `painel/views.py`.

**Pendente (Should):** tela do histórico do agendamento (a API `GET /api/agendamentos/{id}/historico` já existe).

## Objetivo

O dia a dia da Ana, **no celular, entre uma sessão e outra**: ver a agenda, decidir pedidos rapidamente, agendar quem chamou no WhatsApp, cancelar/remarcar e avisar as clientes com um toque (`wa.me`). Pedido esquecido expira — o contador de pendentes é a peça-chave (R-01).

## Telas

| Tela | Conteúdo |
|---|---|
| **T07 Agenda (dia/semana)** | Lista do dia em ordem: hora, cliente, serviço (com combo, ex. "combo 2/5"), situação (texto/ícone, nunca só cor); bloqueios; botões `<` `Hoje` `>`, **+ Agendar**, **+ Bloqueio**; ações por item: Concluir, Falta, Remarcar, Cancelar, Venda |
| **T08 Pedidos pendentes** | "3 pedidos aguardando você"; tabela Quando / Cliente-serviço / Expira em; combo ativo da cliente (seleção); botões **Aprovar**, **Recusar**, **WhatsApp** |
| **T09 Detalhe do agendamento** | Dados, situação, combo, histórico de eventos, ações válidas, "Avisar cliente" |

**Contador de pedidos pendentes visível em todas as telas da Ana.** Lista ordenada pelo prazo de expiração.

## Histórias e critérios de aceite

### US-04 — Aprovar ou recusar pedidos (Must, 5 pts) — RF-10, RF-15, RF-18

- **Dado** pedidos pendentes, **quando** abro o painel, **então** vejo o contador e a lista ordenada pelo prazo de expiração.
- **Dado** um pedido de uma cliente com combo ativo e saldo, **quando** aprovo, **então** o sistema **sugere vincular o combo que vence primeiro**, e eu posso trocar ou não vincular.
- **Dado** um pedido, **quando** recuso sem informar motivo, **então** o sistema pede o motivo.
- **Dado** um pedido sem resposta, **quando** chega o prazo de expiração, **então** ele passa a expirado, uma única vez, e o horário é liberado. *(lógica na Frente 2)*
- **Dado** um pedido que expirou enquanto eu olhava a tela, **quando** tento aprovar, **então** o sistema recusa e informa que expirou.

### US-05 — Ver e organizar minha agenda (Must, 5 pts) — RF-08, RF-09, RF-12

*(login é da Frente 1, lógica de bloqueio da Frente 2; você faz a UI)*
- **Dado** que estou autenticada, **quando** abro a agenda, **então** vejo os atendimentos do dia em ordem, com cliente, serviço, situação e uso de combo, e os bloqueios.
- **Dado** um período livre, **quando** bloqueio "tarde", **então** nenhum horário entre 12:00 e 20:00 é oferecido no site.
- **Dado** um agendamento confirmado às 15:00, **quando** tento bloquear a tarde, **então** o sistema recusa e lista o agendamento em conflito.

### US-06 — Agendar uma cliente que chamou no WhatsApp (Must, 3 pts) — RF-11, RF-19

- **Dado** um horário livre, **quando** escolho a cliente (ou cadastro uma nova), o serviço e o horário, **então** o agendamento é criado como confirmado e some do site.
- **Dado** um horário a menos de 10 min do fim de outro atendimento, **quando** tento agendar, **então** o sistema recusa por falta de intervalo.
- **Dado** o agendamento criado, **quando** toco em "Avisar cliente", **então** abre o WhatsApp com a mensagem de confirmação e o link da Minha área.

### US-08 — Cancelar ou remarcar pelo painel (Must cancelar / Should remarcar e histórico, 5 pts) — RF-14, RF-16, RF-17

- **Dado** uma sessão com combo para daqui a 10 horas, **quando** cancelo, **então** o sistema marca como **cancelamento tardio** e informa que a sessão será debitada, e eu posso **desmarcar essa opção** antes de confirmar.
- **Dado** uma sessão para daqui a 3 dias, **quando** cancelo com motivo, **então** ela é cancelada sem débito.
- **Dado** uma sessão com combo válido até 30/10, **quando** tento remarcá-la para 05/11, **então** o sistema avisa que o combo não cobre a nova data e pede para desvincular ou escolher outra data.
- **Dado** um agendamento com mudanças, **quando** abro o histórico, **então** vejo cada evento com data, hora, autor e motivo.

## Requisitos funcionais

| ID | Requisito | Prior. | Sprint |
|---|---|---|---|
| RF-09 | Agenda por dia e por semana, com atendimentos (cliente, serviço, situação, combo) e bloqueios | Must | 1 |
| RF-10 | Lista de pendentes por prazo de expiração, contador em todas as telas; aprovar (combo opcional) e recusar (motivo) | Must | 1 |
| RF-11 | Agendar diretamente pelo painel (cliente existente ou nova), já CONFIRMADO | Must | 1 |
| RF-12 | Criar/remover bloqueios (período livre, atalhos manhã/tarde/dia inteiro) — **UI**, lógica na Frente 2 | Must | 1 |
| RF-13 | Botões Realizado / Falta / Corrigir falta — **UI**, endpoint na Frente 5 | Must | 1 |
| RF-14 | Cancelar pelo painel com motivo e tratamento de cancelamento tardio | Must | 1 |
| RF-16 | Remarcar pelo painel, revalidando agenda e combo | Should | 2 |
| RF-17 | Exibir o histórico (eventos) de cada agendamento | Should | 2 |
| RF-18 | Avisar a Ana por e-mail a cada novo pedido (P-14) | Should | 2 |
| RF-19 | Botões `wa.me` com mensagem pronta: aprovação/recusa, lembrete do dia seguinte, link da Minha área | Should | 2 |

## Casos de uso

### UC07 — Aprovar ou recusar solicitação
1. Ana abre "Pedidos pendentes" (T08).
2. Sistema mostra o pedido, o histórico da cliente e os combos dela com saldo disponível.
3. Ana escolhe **Aprovar**. Se houver combo aplicável, sugere o que vence primeiro; ela confirma, troca ou não vincula.
4. Servidor revalida que o pedido segue SOLICITADO e não expirou (RN-11), valida o combo (RN-16) e grava CONFIRMADO + evento.
5. Sistema oferece o botão "Avisar cliente" (`wa.me`).

Alternativos: **A1 Recusar** ⇒ motivo obrigatório, RECUSADO, horário liberado, botão de avisar. **A2** combo sem saldo ou vencido na data ⇒ não permite o vínculo e explica. **E1** pedido expirou entre os passos 2 e 4 ⇒ informa e atualiza a lista.

### UC08 — Agendar pelo painel
1. "+ Agendar" → 2. busca cliente por nome/celular ou cadastra nova (nome e celular) → 3. escolhe serviço, data e horário (mostra os livres) e, opcionalmente, um combo → 4. servidor valida RN-01, 02, 10 e 16 numa transação e grava → 5. mostra o agendamento e "Avisar cliente". **A1** conflito ⇒ mostra o item em conflito e volta ao passo 3.

### UC11 — Remarcar ou cancelar pelo painel
Cancelar: motivo obrigatório; **tardio** se < 24 h com combo (padrão debita; Ana pode desmarcar). Remarcar: revalida agenda **e** validade do combo na nova data; combo continua válido. Ambos geram evento.

## Regras de negócio desta frente

| ID | Regra |
|---|---|
| RN-10 | Agendamento pela Ana nasce CONFIRMADO, sem limite de antecedência ou horizonte, respeitando RN-01 e RN-02 (e **não conta** no limite por celular, RN-08) |
| RN-11 | Ao aprovar, confere que continua SOLICITADO e não expirou; se vincular combo, aplica RN-16 |
| RN-13 | Cancelamento pela Ana exige motivo; < 24 h + combo = tardio, debita (a menos que desmarque) |
| RN-16 | Só combo ATIVO da mesma cliente, serviço que aceita combo, data ≤ `validoAte`, saldo disponível ≥ 1 *(lógica na Frente 5)* |
| RN-26 | Toda mudança gera evento *(via `transicionar` da Frente 2)* |
| D-05 | Remarcação só pela Ana |
| D-06 | Combo vinculado na aprovação (ou agendamento direto) |

## Textos do WhatsApp (seção 11.5)

```
Aprovação: Olá, Mariana! Seu horário está confirmado: Drenagem Linfática,
           qui 22/10 às 14:00. Acompanhe ou cancele (até 24 h antes): <link>
Recusa:    Olá, Mariana! Infelizmente não consigo atender qui 22/10 às 14:00.
           Que tal outro horário? <link do site>
Lembrete:  Olá, Carla! Lembrando sua sessão amanhã, sex 23/10 às 14:00. Até lá!
```

Você implementa o **helper de links `wa.me`** (URL com telefone E.164 + texto codificado), reutilizado pelas Frentes 3 e 6. Sem integração por API.

## Diretrizes de UX específicas

- **RNF-05 (Should):** aprovar um pedido em até **3 toques** a partir do painel.
- **Confirmação antes de ações irreversíveis:** cancelar, marcar falta, estornar.
- Saldo do combo sempre visível junto do agendamento ("combo 2/5").
- Mobile first, alvos ≥ 44 px, sem rolagem horizontal (CT-36).

## API que você consome / expõe (seção 13.2)

| Rota | Dono do endpoint | Obs. |
|---|---|---|
| `GET /api/agenda?de=&ate=` | Frente 2 | você monta a tela |
| `GET /api/solicitacoes?status=SOLICITADO` | **Você** | RF-10 |
| `POST /api/solicitacoes/{id}/aprovacao` · `/recusa` | **Você** | 200, 409 `EXPIRADO` / `COMBO_INDISPONIVEL` |
| `POST /api/agendamentos` | **Você** (usa `reservar` da F2) | RF-11 — 201, 409 |
| `POST /api/agendamentos/{id}/cancelamento` · `/remarcacao` | **Você** | 200, 409 `TRANSICAO_INVALIDA` / `VERSAO_DESATUALIZADA` |
| `POST /api/agendamentos/{id}/realizado` · `/falta` · `/correcao` | Frente 5 | você só chama |
| `GET /api/agendamentos/{id}/historico` | Frente 2 | exibe em T09 |
| `POST /api/bloqueios` · `DELETE /api/bloqueios/{id}` | Frente 2 | UI aqui |

Enviar `versao` do agendamento nas ações; em `VERSAO_DESATUALIZADA` recarregar e mostrar "O agendamento foi alterado; confira a situação atual".

## Aviso por e-mail (RF-18)

E-mail transacional em plano gratuito **isolado atrás de uma interface** (para trocar de provedor sem mexer nas regras). Disparar após o COMMIT do pedido (falha de e-mail **não** pode desfazer o pedido). Destinatário = e-mail da Ana (P-14, Q-08).

## Testes de aceitação relacionados

CT-03, CT-04 (agendamento direto sem intervalo), CT-14 (aprovar expirado ⇒ 409), CT-15 (recusar sem motivo ⇒ 422; com motivo ⇒ RECUSADO e horário liberado), CT-24 (combo válido até 30/10 em 02/11 ⇒ recusado), CT-26 (cancelamento tardio com combo: padrão debita; desmarcado não debita; ambos com motivo), CT-05/08 (bloqueio), CT-36 (360 px).

## Dependências

- **Depende de:** Frente 2 (`reservar`, `transicionar`, agenda, bloqueios, histórico), Frente 5 (clientes, combos, `vincularCombo`, `debitar`, endpoints realizado/falta), Frente 1 (login, config, e-mail).
- **Fornece para:** Frente 3 e 6 (helper `wa.me`).
- **Dica:** enquanto as outras frentes não entregam, desenvolva a UI com **dados simulados (mocks)** seguindo o contrato de API combinado.

## Armadilhas

- Ação em tela desatualizada ⇒ usar `versao` e tratar 409.
- Deixar de mostrar o contador em todas as telas.
- Agendar fora da grade esquecendo que a Ana pode lançar sem horizonte/antecedência (RN-10) mas **não** sem respeitar RN-01/02.
