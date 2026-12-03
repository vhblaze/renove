# Frente 6 — Gestão, qualidade e implantação

**Dono:** _a definir_ · **Papel sugerido:** full-stack + QA / ponte com o Grupo 8 e com a cliente
**Leia antes:** `00_visao_geral.md` · **Seções do documento original:** 8.10 (anonimização), 8.12, 8.13, 9.9, 9.10, 14, 15, 16, 17, 18, 19

## Status da entrega (atualizado em 01/12/2026)

**Implementado e testado** (`src/tests/test_gestao.py`): despesas (RF-29), indicadores do período com clientes atendidas/novas/
recorrentes, receita por serviço e plano, despesas, saldo e faltas (RF-30, US-12), clientes sem retorno há mais de 60 dias com
WhatsApp, lembretes de amanhã por `wa.me` (RF-19), anonimização a pedido e rotina de retenção (RF-31, RN-28, CT-34) e exportação
CSV (RF-32). Tela **Gestão** (`/painel/gestao/`). Manual da Ana: [`../manual_ana.md`](../manual_ana.md).

**Também entregues (03/12/2026):** aviso de novo pedido por e-mail (RF-18), lembrete por e-mail 24 h antes (RF-20, liga na
Configuração), feed `.ics` para o Google Agenda (RF-21), histórico do agendamento na agenda (RF-17), saldo "combo 2/5" junto
do atendimento (seção 11.3), link da Minha área na mensagem de confirmação (US-06). RNF-06 medido em teste (`test_desempenho.py`:
p95 de ~10 ms em horários livres e ~50 ms na agenda do dia, com 2.555 agendamentos). RNF-15: cobertura de 96% em agenda e combos,
exigida (≥ 80%) no CI.

**E-mail:** o envio está em `core/email.py`, com provedor trocável por `EMAIL_PROVEDOR` (`console`, `smtp`, `brevo`, `resend`).
O Render Free bloqueia SMTP: em produção use `brevo` ou `resend` (API HTTPS, plano gratuito) com `EMAIL_REMETENTE` verificado e
`EMAIL_API_KEY`. Enquanto não houver conta, fica em `console` (só registra no log) e nada quebra.
**Depende de pessoas:** deploy nas contas da Ana, teste com 5 pessoas (RNF-04), aparelhos reais (RNF-13), respostas Q-01 a Q-12.

## Objetivo

Duas missões:

1. **Gestão (Sprint 2):** despesas, painel de indicadores focado em **clientes**, lembretes, anonimização (LGPD) e exportação.
2. **Qualidade e entrega (o tempo todo):** é a frente que transforma os critérios de aceite em testes, garante a cobertura de regras, conduz a homologação com a Ana, prepara a implantação e leva as perguntas em aberto (Q-01 a Q-12) à cliente.

Como a parte de gestão só pesa no Sprint 2, **no Sprint 1 esta frente apoia as demais com testes** (especialmente os de concorrência CT-07, CT-08, CT-20) e prepara o ambiente de homologação.

## Entregas — Gestão

### RF-29 / UC15 — Despesas (Should, Sprint 2)
Incluir, editar e **excluir** despesas (descrição ≤ 120, categoria ≤ 40, valor em centavos, data). Categorias livres, **sugeridas a partir das já usadas**. Rota `GET/POST/PUT/DELETE /api/despesas`. Tela **T12**.

### RF-30 / UC16 — Painel de indicadores (Should, Sprint 2) — US-12
Período escolhido (semana, mês, ano, personalizado). **Valores calculados** a partir de vendas, despesas e agendamentos — **nunca digitados**.
- Clientes **atendidas**, **novas**, **recorrentes** e **sem retorno há mais de 60 dias** (lista com botão de WhatsApp).
- **Receita por serviço e por plano**, despesas, saldo, faltas.
- Mês sem lançamentos ⇒ valores zerados e "sem dados no período".
- Meta de desempenho: horários/agenda em ≤ 1,5 s (p95) com ~2.500 agendamentos (RNF-06).
- Tela **T13**. Rota `GET /api/indicadores?de=&ate=`.

> **Definir com a Ana/Grupo 8** (o documento não detalha): o que conta como cliente "atendida" (≥ 1 REALIZADO no período), "nova" (primeiro atendimento no período) e "recorrente" (tinha atendimento anterior). Registrar a definição no código e no manual.

### US-12 — Acompanhar resultados (Should, 5 pts)
- **Dado** um mês com atendimentos, vendas e despesas, **quando** abro o painel, **então** vejo clientes atendidas, novas e recorrentes, a receita por serviço e por plano, as despesas e o saldo.
- **Dado** clientes sem atendimento há mais de 60 dias, **quando** abro o painel, **então** vejo a lista delas, com botão de WhatsApp.
- **Dado** um mês sem lançamentos, **quando** abro o painel, **então** vejo os valores zerados e a indicação "sem dados no período".

### RF-31 / RN-28 — Anonimização (Should, Sprint 2) — parte da US-10
- Anonimizar uma cliente **a pedido** (`POST /api/clientes/{id}/anonimizacao`, com confirmação explícita) e executar a **rotina mensal de retenção** (inativas há > 24 meses, P-11), registrando a quantidade processada.
- Nome, celular, e-mail e observações são **substituídos por valores anônimos**; agendamentos, vendas e combos **permanecem** para estatística, sem identificação (CT-34).
- Critério: **Dado** um pedido de exclusão de dados (LGPD), **quando** confirmo a anonimização, **então** nome, celular e e-mail são substituídos e os atendimentos permanecem sem identificação.

### RF-19 / RF-20 / RF-21 — Lembretes (US-13, Should wa.me / Could e-mail)
- Tela **"Lembretes"**: sessões CONFIRMADAS de amanhã, cada uma com **botão `wa.me`** com a mensagem pronta (use o helper da Frente 4): *"Olá, Carla! Lembrando sua sessão amanhã, sex 23/10 às 14:00. Até lá!"*
- **Could:** e-mail automático 24 h antes para clientes com e-mail (exceto se o agendamento foi cancelado) — RF-20. **Could:** feed `.ics` somente leitura com URL secreta para a Ana ver a agenda no Google Agenda — RF-21 (reduz o risco R-04).
- **Could (RF-32):** exportar receitas, despesas e atendimentos em **CSV** (`GET /api/exportacoes/{tipo}.csv`); PDF se sobrar tempo.

## Entregas — Qualidade

### Estratégia de testes (seção 15.1)

| Nível | O que cobre | Ferramenta (exemplo) |
|---|---|---|
| Unitário | Disponibilidade com intervalo, janela de pedido, expiração, transições, saldo de combo | Framework da linguagem |
| Integração | Transações, trava da agenda, restrição de exclusão, débito atômico | **Banco real em contêiner** |
| API | Autorização (token/sessão), códigos de erro, idempotência | Coleção de requisições automatizada |
| Ponta a ponta | UC02, UC05, UC07, UC10 e UC14 no navegador | Playwright ou Cypress |
| Aceitação | Casos CT diante da cliente | Roteiro manual em homologação |

- Usar **relógio injetável** e datas relativas em todos os testes de prazo, expiração e vencimento (fornecido pela Frente 1).
- RNF-15: testes automatizados das regras RN-01 a RN-22, **cobertura ≥ 80%** nos módulos de agenda e combo (relatório na Review).
- RNF-17: teste de que **nenhuma operação de agendamento/combo ocorre sem evento/movimento**.

### Quem é dono de cada CT

| Frente | CTs |
|---|---|
| 1 | CT-31, 32, 35 |
| 2 | CT-01 a 08, 12, 13, 33 |
| 3 | CT-09, 10, 11, 16, 17, 18 |
| 4 | CT-14, 15 (e apoio a CT-24, 26) |
| 5 | CT-11, 19 a 30 |
| **6** | **CT-34, 36 e consolidação de todos** |

Sua função: manter a **planilha de rastreabilidade** (seção 19) viva — cada história Must precisa de ao menos um teste automatizável; toda regra RN-01 a RN-28 deve aparecer em teste, RNF ou caso de uso.

### Pontos de risco que você deve vigiar
- **CT-07:** 20 pedidos simultâneos, 1 gravado e 19 com 409, **repetir 10×**.
- **CT-08:** pedido × bloqueio simultâneos.
- **CT-20:** duas requisições "realizado" simultâneas ⇒ um débito.
- **RNF-03 / CT-36:** 360 px, sem rolagem horizontal, alvos ≥ 44 px (celular real).
- **RNF-04:** teste cronometrado — 4 de 5 pessoas enviam um pedido em ≤ 90 s.
- **RNF-13:** compatibilidade Chrome, Safari iOS, Firefox, Edge (registrar versões testadas).

## Entregas — Implantação (seção 16)

1. Produção em **contas da Ana** (P-12) — com a Frente 1.
2. **Carga inicial** validada com a Ana: serviços, preços, planos, funcionamento, parâmetros. Conta da Ana por comando, troca de senha e código de recuperação.
3. **Migração das clientes e combos ativos** (manual assistida) com débito/estorno de ajuste "migração" — com a Frente 5.
4. **Migração da agenda:** lançar pelo painel (UC08) os agendamentos futuros do Google Agenda em dia combinado.
5. **Treinamento de 30 min** no celular da Ana: aprovar pedido, agendar, realizado e falta, vender combo, ver indicadores.
6. **Abertura do link público** após conferência dos passos 3 e 4; link na bio do Instagram e na saudação do WhatsApp Business.
7. **Entrega:** credenciais, **manual de uma página**, README técnico e registro do teste de restauração.

## Entregas — Cliente e documentação

- Levar as **perguntas Q-01 a Q-12** à Ana (via Grupo 8) e registrar as respostas. Até lá valem as premissas:

| Q | Pergunta | Premissa até a resposta | Bloqueia? |
|---|---|---|---|
| Q-01 | Validade de cada combo e destino das sessões não usadas | Quinzenal 30 d, Mensal 60 d; perdidas (P-05) | Não |
| Q-02 | Combos valem para Relaxante e Drenagem? Pode misturar? Renascer? | Sim, misturáveis; Renascer não (P-06) | Não |
| Q-03 | 50 ou 60 min por sessão? | 60 min (P-01) | Não |
| Q-04 | Tempo de resposta aos pedidos | Expira 24 h ou 2 h antes (P-04) | Não |
| Q-05 | Cancelamento < 24 h desconta do combo? E avulsa? | Desconta do combo (pode desmarcar); avulsa sem efeito (P-07) | Não |
| Q-06 | Formas de pagamento | Dinheiro, Pix, débito, crédito (P-09) | Não |
| Q-07 | Combo pode ser usado por outra pessoa? | Não (P-10) | Não |
| Q-08 | E-mail para avisos; quer ver agenda no Google Agenda? | E-mail na implantação (P-14); `.ics` Could | **Sim, para a implantação** |
| Q-09 | Quer registrar despesas? Categorias? | Sim, categorias livres | Não |
| Q-10 | Início de 30 em 30 min serve? | Sim (P-02) | Não |
| Q-11 | Relaxante: pedras quentes ou ventosa na hora do pedido? | Preferência no pedido (D-09) | Não |
| Q-12 | Nome "Renove", logotipo, cores, domínio | Nome Renove; identidade a combinar | Não |

- **Termo de validação** (modelo da seção 18.2) ou mensagem escrita da cliente citando a versão do documento.
- **Review 1:** apresentar as decisões de engenharia (D-xx) à Ana. Roteiro da Review 1 está no `00_visao_geral.md`.
- Manter o **registro de riscos** (seção 17) atualizado.

## Regras de negócio e requisitos desta frente

| ID | Resumo |
|---|---|
| RN-28 | Anonimização a pedido ou ao fim da retenção; mantém agendamentos, vendas e combos sem identificação |
| P-11 | Retenção de 24 meses |
| P-13 | Promoções = desconto na venda com motivo (não há módulo de campanhas) |
| RNF-10 | Privacidade/LGPD: só nome, celular, e-mail opcional; nenhum dado de saúde; resposta pública sem dados de clientes; teste da rotina e inspeção da API sem sessão |
| RNF-15 | Testabilidade (cobertura ≥ 80% em agenda e combo) |
| RNF-17 | Auditoria: nenhuma operação sem evento |

## Dependências

- **Depende de:** Frente 5 (vendas, clientes, combos para indicadores e anonimização), Frente 2 (agendamentos), Frente 4 (helper `wa.me`), Frente 1 (CI, agendador, relógio injetável).
- **Fornece para todos:** suíte de testes, rastreabilidade, plano de homologação, ponte com a cliente.

## Armadilhas

- Indicadores digitados ou calculados com ponto flutuante ⇒ sempre derivados e em centavos.
- Anonimização que apaga agendamentos/vendas ⇒ elas **permanecem**, sem identificação.
- Testar concorrência com banco em memória ⇒ não vale.
- Deixar a homologação para a última semana ⇒ marcar com a Ana ainda na Review do Sprint 1.
- Escopo crescer (anamnese, contratos — R-06): mudanças só via PO e backlog.
