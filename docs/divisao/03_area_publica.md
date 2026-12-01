# Frente 3 — Área pública (cliente)

**Dono:** _a definir_ · **Papel sugerido:** full-stack com foco em front-end mobile
**Leia antes:** `00_visao_geral.md` · **Seções do documento original:** 4, 8.1–8.3, 9.3, 9.4, 11, 12

## Status da entrega (atualizado em 01/12/2026)

**Implementado e testado** (`src/tests/test_publico.py`): T01 Início (`/`), T02–T04 pedido em três passos (`/agendar/`),
T05 Minha área (`/area/<token>/`) e as rotas `GET /api/publico/catalogo`, `POST /api/publico/solicitacoes`
(CSRF + `Idempotency-Key` + limite por IP), `GET /api/publico/area/{token}` e
`POST /api/publico/area/{token}/agendamentos/{codigo}/cancelamento`. CT-09, CT-10, CT-11, CT-16, CT-17 e CT-18 automatizados;
CT-36 conferido num celular emulado de 360 px (sem rolagem horizontal, fluxo pedir → acompanhar → cancelar).

Do mínimo da Frente 5 que a área pública precisava, ficou pronto `clientes/servicos.py`: `localizar_ou_criar_por_celular`
(RN-09, UC02 A5), `novo_token_area` e `cliente_pelo_token`.

**Decisões que o grupo precisa conhecer**

| Decisão | Por quê |
|---|---|
| O link da Minha área só aparece na confirmação quando a cliente **nasceu naquele pedido** | Com celular já cadastrado, quem digitou pode não ser a dona do número; devolver um link abriria os dados dela (RN-09, RN-25, CT-11). Ela usa o link que já tem ou pede um novo à Ana |
| Token derivado da `Idempotency-Key` com HMAC da `SECRET_KEY` (256 bits) | A repetição do mesmo envio (CT-09) devolve o **mesmo** link sem guardar o token em claro (só o SHA-256 vai ao banco) |
| A página da Minha área fica em `/area/<token>/` | O filtro de log (`core.logs`) já mascara qualquer caminho com `/area/`; a página também é `no-store` |
| Pedido vencido aparece como "Expirado" na hora | Expiração "preguiçosa" do contrato da agenda (item 4) |

**Pendências**

- **RF-07 (saldo de combos na Minha área):** a API já devolve `combos: []` e a tela esconde a seção; falta a Frente 5 (`ComboCliente`).
- **Novo link da Minha área pelo painel da Ana:** a função `clientes.servicos.novo_token_area` existe; falta o botão/rota no painel (Frente 4/5).
- RNF-04 (teste com 5 pessoas enviando pedido em até 90 s) e teste em aparelhos reais (RNF-13).

## Objetivo

Tudo que a visitante e a cliente veem **sem login**: ver serviços e preços, escolher horário, enviar pedido em 3 passos e acompanhar tudo pela **Minha área** (link secreto). É a porta de entrada do negócio (OBJ-01: ≥ 30% dos agendamentos vindos do site).

## Personas

- **Mariana, 32** — cliente nova, veio do Instagram; quer ver horários e pedir sem conversar antes. ⇒ pedido em 3 passos, sem cadastro com senha.
- **Carla, 45** — cliente fiel do Combo Mensal; quer saber quantas sessões restam e até quando valem. ⇒ Minha área com saldo e validade.

## Telas

| Tela | Conteúdo |
|---|---|
| **T01 Início** | Serviços e preços, planos de combo |
| **T02 Escolher data e horário** | Serviço (com duração e preço), data com setas, horários agrupados em Manhã/Tarde/Noite; aviso "Seu pedido será confirmado pela Ana." |
| **T03 Seus dados** | Resumo (serviço, data, horário), nome, celular (WhatsApp), e-mail (opcional), preferência/obs., checkbox "Li o aviso de privacidade", botão **Enviar pedido** |
| **T04 Pedido enviado** | "Pedido enviado, aguarde a confirmação da Ana", **código do pedido**, link da Minha área (copiar + enviar ao próprio WhatsApp) |
| **T05 Minha área** | "Olá, Mariana!", próximos horários com situação e botão Cancelar, Meus combos (saldo/validade), botão "Falar com a Ana no WhatsApp" |

Diretrizes: mobile first (360 px), **três passos** (serviço e data → horário → dados), deixar claro que **pedido não é confirmação**, situação nunca só por cor, confirmação explícita antes de cancelar.

## Histórias e critérios de aceite

### US-01 — Pedir horário pelo site (Must, 8 pts) — RF-01 a RF-04

- **Dado** o serviço Drenagem (60 min) numa quinta-feira, **quando** consulto a data, **então** vejo só inícios de 30 em 30 min em que a sessão cabe até as 20:00, respeitando 10 min de intervalo em relação aos atendimentos existentes.
- **Dado** um atendimento das 14:00 às 15:00, **quando** consulto, **então** 15:00 não aparece (sem intervalo) e 15:30 aparece.
- **Dado** que agora são 10:00, **quando** consulto o dia de hoje, **então** nenhum horário antes das 13:00 aparece.
- **Dado** um horário livre, **quando** informo nome e celular válidos e envio, **então** vejo "Pedido enviado, aguarde a confirmação da Ana", o código do pedido e o link da Minha área.
- **Dado** que outra pessoa pediu o mesmo horário segundos antes, **quando** envio, **então** vejo "Esse horário acabou de ser reservado" com os horários atualizados, **e meus dados continuam preenchidos**.
- **Dado** que já tenho 2 pedidos ou agendamentos futuros, **quando** envio um terceiro, **então** o sistema recusa e oferece falar com a Ana no WhatsApp.

### US-02 — Acompanhar e cancelar meus horários (Must, 5 pts) — RF-05, RF-06

- **Dado** o link da Minha área, **quando** abro, **então** vejo só os meus horários, com a situação (aguardando confirmação, confirmado, recusado, expirado...).
- **Dado** um agendamento confirmado para daqui a 3 dias, **quando** cancelo e confirmo, **então** ele passa a cancelado e o horário volta a aparecer no site.
- **Dado** um agendamento confirmado para daqui a 20 horas, **quando** abro a Minha área, **então** o botão de cancelar **não aparece** e há a orientação "Para cancelar com menos de 24 h, fale com a Ana", com o botão do WhatsApp.
- **Dado** um link adulterado, **quando** o abro, **então** vejo "Link inválido", sem nenhum dado.

### US-03 — Ver o saldo dos meus combos (Should, 3 pts, Sprint 2) — RF-07

- **Dado** um Combo Mensal com 2 sessões realizadas e 1 confirmada, **quando** abro a Minha área, **então** vejo "5 sessões · 2 usadas · 1 agendada · 2 disponíveis · válido até dd/mm".
- **Dado** um combo vencido, **quando** abro, **então** ele aparece como vencido, com as sessões perdidas.

## Requisitos funcionais

| ID | Requisito | Prioridade | Sprint |
|---|---|---|---|
| RF-01 | Exibir serviços ativos (nome, duração, preço) e planos de combo ativos (sessões, preço, validade) | Must | 1 |
| RF-02 | Exibir horários livres de um serviço numa data (algoritmo é da Frente 2; você consome e exibe) | Must | 1 |
| RF-03 | Enviar pedido com nome, celular, e-mail opcional, preferência/obs. e ciência do aviso de privacidade. **Operação atômica e idempotente** | Must | 1 |
| RF-04 | Confirmar envio e mostrar link da Minha área (copiar / enviar ao próprio WhatsApp) | Must | 1 |
| RF-05 | Minha área: listar agendamentos futuros e recentes, com situação, a partir do token | Must | 1 |
| RF-06 | Minha área: cancelar dentro das regras, com confirmação explícita | Must | 1 |
| RF-07 | Minha área: combos com sessões usadas, comprometidas, disponíveis e validade | Should | 2 |

## Caso de uso UC02 — Solicitar horário (fluxo)

1. Visitante escolhe serviço e data; sistema executa UC01 e mostra os horários livres.
2. Escolhe um horário.
3. Sistema mostra resumo (serviço, data, horário, preço) e pede nome, celular, e-mail opcional e preferência (ex.: pedras quentes ou ventosa) + ciência do aviso de privacidade.
4. Ao enviar, o navegador inclui a **chave de idempotência** gerada ao abrir o formulário (`Idempotency-Key`).
5. O servidor, **numa transação**: trava a agenda, revalida RN-01, 02, 05 e 08, localiza ou cria a cliente pelo celular (RN-09), grava o agendamento SOLICITADO com `expiraEm` (RN-07) e o evento.
6. Mostra a confirmação (T04) com código e link da Minha área.

Alternativos: **A1** dados inválidos ⇒ indica cada campo e mantém o digitado · **A2** conflito ⇒ informa e volta ao passo 2 com horários atualizados · **A3** repetição (mesma chave) ⇒ devolve a mesma confirmação · **A4** limite por celular ⇒ recusa e oferece WhatsApp da Ana · **A5** celular já cadastrado com outro nome ⇒ vincula à cliente existente **sem alterar o nome dela** e registra o nome informado na observação do pedido. **E1** falha técnica ⇒ desfaz tudo e informa que o pedido **não** foi enviado.

## Caso de uso UC05 — Cancelar agendamento (cliente)

Token válido → cliente escolhe "Cancelar" → sistema pede confirmação → cliente confirma → servidor revalida token, situação e prazo (RN-12) e grava o cancelamento (autor CLIENTE) → mostra situação atualizada. **A1** desiste ⇒ nada muda. **E1** prazo venceu entre os passos ⇒ recusa e mostra orientação para falar com a Ana. **E2** token inválido ⇒ "Link inválido", sem dados.

## Regras de negócio desta frente

| ID | Regra |
|---|---|
| RN-04 | Todo pedido do site nasce SOLICITADO; só a Ana o confirma ou recusa |
| RN-08 | Máx. 2 agendamentos futuros SOLICITADO/CONFIRMADO por celular (só para origem SITE; os lançados pela Ana não contam) |
| RN-09 | Nome 2–100 caracteres, celular brasileiro com DDD (guardar em **E.164**), e-mail opcional válido. Celular existente ⇒ vincula à cliente **sem revelar nenhum dado dela** |
| RN-12 | Cliente cancela pedido SOLICITADO a qualquer momento antes do início; CONFIRMADO só se `agora ≤ início − 24 h`. Depois disso, orientar a falar com a Ana pelo WhatsApp |
| RN-25 | Site nunca mostra nomes/celulares de clientes nem motivos de bloqueio. Minha área só abre com token (≥ 128 bits, guardado como **hash SHA-256**) |
| D-02 | Minha área por link secreto, sem senha |
| D-05 | A cliente cancela pelo link e faz novo pedido (sem remarcação pela cliente) |

## Segurança e privacidade (RNF-09, RNF-10)

- Token gerado por **gerador criptográfico**, ≥ 128 bits, **só o hash** vai para o banco, **nunca registrar o token em log**.
- Token inválido ⇒ `404` genérico, **sem dados**.
- Limite de 20 pedidos/hora por IP (middleware da Frente 1).
- Coletar só nome, celular e e-mail opcional; **nenhum dado de saúde**; aviso de finalidade no formulário.

## Mensagens padrão (seção 11.4)

| Situação | Mensagem |
|---|---|
| Pedido enviado | "Pedido enviado! A Ana vai confirmar seu horário em breve. Acompanhe pela sua área: [link]" |
| Conflito no envio | "Esse horário acabou de ser reservado. Atualizamos a lista para você escolher outro." |
| Limite por celular | "Você já tem 2 horários em aberto. Para marcar mais, fale com a Ana pelo WhatsApp." |
| Cancelamento fora do prazo | "Cancelamentos com menos de 24 h precisam ser combinados com a Ana. [Falar no WhatsApp]" |
| Pedido expirado (Minha área) | "Este pedido não foi confirmado a tempo e o horário foi liberado. Faça um novo pedido ou fale com a Ana." |
| Combo sem saldo | "Este combo não tem sessões disponíveis (todas usadas ou já agendadas)." |
| Combo não cobre a data | "O combo vale até dd/mm. Escolha uma data até lá ou agende como sessão avulsa." |
| Link inválido | "Link inválido. Peça um novo link à Ana." |
| Aviso de privacidade | "Usamos seu nome, celular e e-mail (se informado) só para agendar e acompanhar seus atendimentos na Renove. Seus dados não aparecem para outras pessoas." |

O front-end escolhe o texto a partir do campo `codigo` do erro da API.

## API (seção 13.2)

| Método e rota | Uso | Respostas |
|---|---|---|
| `GET /api/publico/catalogo` | RF-01 | 200 |
| `GET /api/publico/disponibilidade?servico=&data=` | RF-02 | 200 (Frente 2 implementa a lógica) |
| `POST /api/publico/solicitacoes` + `Idempotency-Key` | RF-03 | 201, 409 `HORARIO_OCUPADO`, 422 `VALIDACAO`, 429 `LIMITE_CELULAR` |
| `GET /api/publico/area/{token}` | RF-05, RF-07 | 200, 404 genérico |
| `POST /api/publico/area/{token}/agendamentos/{codigo}/cancelamento` | RF-06 | 200, 409 `FORA_DO_PRAZO` |

## Testes de aceitação (você é dono destes)

| CT | Cenário | Esperado |
|---|---|---|
| CT-09 | Mesma `Idempotency-Key` enviada 2× | Um pedido; respostas iguais |
| CT-10 | Terceiro pedido futuro com o mesmo celular | 429 com orientação; pela Ana é permitido |
| CT-11 | Pedido com celular existente e outro nome | Vinculado à cliente existente; nome dela não muda; nada exposto |
| CT-16 | Cliente cancela confirmado com 25 h e 23 h | 25 h: aceito · 23 h: 409 com orientação |
| CT-17 | Cliente cancela SOLICITADO 1 h antes do início | Aceito |
| CT-18 | Token adulterado | 404 genérico |
| CT-36 | Uso em 360 px | Sem rolagem horizontal; alvos ≥ 44 px |

RNF-04 (Should): 4 de 5 pessoas que nunca usaram o sistema enviam um pedido em até 90 s, sem ajuda.

## Dependências

- **Depende de:** Frente 2 (`horariosLivres`, `reservar`, `transicionar`), Frente 5 (`localizarOuCriarClientePorCelular`, saldo do combo para RF-07), Frente 1 (config, rate limit, deploy).
- **Combinar:** número do WhatsApp da Ana (config) para os botões "Falar com a Ana"; helper `wa.me` da Frente 4.

## Armadilhas

- Tratar pedido como confirmação ⇒ textos claros "Aguardando confirmação".
- Expor qualquer dado de outra cliente ao reutilizar um celular existente.
- Perder o que a cliente digitou após um 409 de conflito.
- Calcular "agora" no navegador para decidir se o botão de cancelar aparece ⇒ **o servidor decide** (RN-27).
