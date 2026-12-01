# Frente 5 — Clientes, combos e vendas

**Dono:** _a definir_ · **Papel sugerido:** back-end com forte atenção a transações (+ telas de clientes/vendas)
**Leia antes:** `00_visao_geral.md` · **Seções do documento original:** 5.2, 6.2, 6.4, 8.7, 8.9, 8.10, 9.7, 9.8, 10.3, 16

## Status da entrega (atualizado em 01/12/2026)

**Implementado e testado** (`src/tests/test_combos.py`, `src/tests/test_clientes.py`): app `combos` (ComboCliente, MovimentoCombo imutável
com número sequencial, Venda), débito/estorno com o combo travado, débito na MESMA transação da agenda pelo gancho
(`combos/ganchos.py`), vínculo RN-16 na criação, aprovação e remarcação, vendas com desconto/motivo e estorno, vencimento
diário (00:10), migração de combos em andamento (data original + sessões já usadas viram débitos "migração").
Telas: Clientes (T10), ficha com combos, movimentos, vendas e novo link da Minha área (T11).
CT-19 a CT-30 automatizados; CT-20 com combo roda em PostgreSQL (CI).

## Objetivo

Acabar com o controle de combos "de memória" (PR-02, PR-03): cadastro de clientes, venda de combos/sessões, **saldo calculado a partir de movimentos imutáveis** e **débito atômico** em realizado, falta e cancelamento tardio. É a frente com maior risco de bug financeiro (R-02) e a mais pesada em pontos do Sprint 1 (US-09 = 8 pts).

> "O saldo do combo não é um número que se edita: ele é calculado a partir dos movimentos (débitos e estornos). Assim sempre é possível responder 'por que a Carla tem 3 sessões?'."

## Telas

- **T10 Clientes e ficha da cliente:** buscar por nome ou celular, incluir/editar/inativar, histórico de atendimentos, combos e compras, **gerar novo link da Minha área** (invalida o anterior).
- **T11 Vendas e combos:** registrar venda (cliente, tipo, valor de tabela pré-preenchido, forma de pagamento, desconto + motivo), listar combos da cliente com saldo e movimentos.
- Botões de **Realizado / Falta** ficam na agenda (Frente 4) e chamam o seu endpoint.

## Histórias e critérios de aceite

### US-07 — Registrar realizado ou falta (Must, 5 pts) — RF-13, RF-25

- **Dado** uma sessão confirmada com combo (3 disponíveis), **quando** marco realizado, **então** a situação muda e o combo passa a ter 2 disponíveis, com um movimento "débito — realizado".
- **Dado** uma sessão confirmada com combo, **quando** marco falta, **então** a sessão é debitada com o motivo "falta".
- **Dado** uma sessão avulsa, **quando** marco realizado, **então** o sistema oferece registrar a venda de R$ 90,00 já preenchida.
- **Dado** o último débito de um combo, **quando** ele acontece, **então** o combo passa a esgotado.
- **Dado** uma sessão que ainda não começou, **quando** tento marcar realizado ou falta, **então** o sistema recusa.

### US-09 — Vender combos e controlar o saldo (Must, 8 pts) — RF-24 a RF-27

- **Dado** a cliente Carla, **quando** registro a venda de um Combo Mensal por Pix em 16/10, **então** é criado um combo de 5 sessões válido até 15/12 (60 dias).
- **Dado** um combo com 5 sessões, 4 usadas e 1 agendada, **quando** tento vincular outro agendamento, **então** o sistema recusa por falta de saldo disponível.
- **Dado** um combo com validade até ontem e sessões restantes, **quando** a rotina diária roda, **então** ele passa a vencido.
- **Dado** uma venda com desconto de Dia das Mães, **quando** informo valor menor sem motivo, **então** o sistema pede o motivo.

### US-10 — Manter minhas clientes (Must, 3 pts) — RF-22 (a anonimização, RF-31, é da Frente 6)

- **Dado** um celular já cadastrado, **quando** tento cadastrar outra cliente com ele, **então** o sistema avisa e mostra a ficha existente.
- **Dado** uma cliente com histórico, **quando** tento excluí-la, **então** o sistema só permite inativar.

## Requisitos funcionais

| ID | Requisito | Prior. | Sprint |
|---|---|---|---|
| RF-13 | Registrar REALIZADO e NAO_COMPARECEU com débito automático do combo; corrigir falta por engano com motivo | Must | 1 |
| RF-22 | Manter clientes: incluir, editar, inativar (sem excluir quem tem histórico), buscar; ficha com histórico; gerar novo link da Minha área | Must | 1 |
| RF-24 | Venda de sessão avulsa ou combo, com valor, desconto, motivo e forma de pagamento; venda de combo cria o combo da cliente | Must | 1 |
| RF-25 | Controle de combos: vínculo ao agendamento, saldo disponível, débito e estorno com movimentos, ESGOTADO | Must | 1 |
| RF-26 | Vencer automaticamente os combos (rotina diária) | Must | 2 |
| RF-27 | Estornar venda (combo sem uso) e estornar débito (correção), com motivo | Should | 2 |

## Regras de negócio (todas suas)

| ID | Regra |
|---|---|
| RN-09 | Identificação da cliente: nome 2–100, celular E.164 **único**, e-mail opcional |
| RN-14 | **Falta:** a partir do início, Ana marca NAO_COMPARECEU; com combo, **debita** |
| RN-15 | **Realizado:** a partir do início; com combo, debita; avulso ⇒ oferece venda com preço copiado |
| RN-16 | **Vínculo:** só combo **ATIVO** da mesma cliente, serviço que **aceita combo**, data do agendamento ≤ `validoAte`, saldo disponível ≥ 1. `disponível = total − usadas − comprometidas` |
| RN-17 | **Movimentos:** todo débito/estorno gera movimento imutável ligado ao agendamento; `sessoesUsadas = débitos − estornos`, sempre entre 0 e o total; ao chegar ao total ⇒ ESGOTADO |
| RN-18 | **Vencimento:** diariamente, ATIVO com `hoje > validoAte` ⇒ VENCIDO; saldo restante perdido |
| RN-19 | **Venda de combo:** cria combo da cliente com **cópia** do nome e quantidade de sessões; `validoAte = compra + validade do plano` |
| RN-20 | **Desconto:** valor cobrado pode ser menor que o de tabela, **motivo obrigatório**. Venda de combo só estornável se **nenhuma sessão foi usada** ⇒ combo ESTORNADO |
| RN-28 | (apoio) anonimização — endpoint na Frente 6 |
| P-06 | Combos valem p/ Relaxante e Drenagem (misturáveis), **não** p/ Renascer |
| P-10 | Combo intransferível |
| D-06 | Sessão fica **comprometida** quando o combo é vinculado a um agendamento CONFIRMADO |
| D-08 | **Débito na mesma transação** da mudança de status |

### Comprometidas
`comprometidas` = agendamentos CONFIRMADO (ou SOLICITADO já com combo sugerido, se a equipe optar) ainda não realizados e vinculados ao combo.

## Fluxo crítico — débito atômico (seção 10.3)

```
Painel → POST /api/agendamentos/{id}/realizado|falta  (versao)
API:  BEGIN; trava agendamento e combo vinculado
      valida transição e agora ≥ início
      se usa combo:
           INSERT MovimentoCombo DEBITO (motivo REALIZADO ou FALTA)
           sessoesUsadas + 1; se = total → ESGOTADO
      senão, se avulsa e conclusão:
           sugere registrar venda (UC14) com preço de tabela pré-preenchido
      UPDATE status + evento
      COMMIT
```

- Usar a função `transicionar` da **Frente 2** (valida transição, versão, grava evento) **dentro da mesma transação**.
- Duas abas marcando "realizado" ao mesmo tempo **não podem gerar dois débitos**: a segunda falha pela verificação de `versao` ⇒ `VERSAO_DESATUALIZADA` (CT-20, RNF-02).
- **Estornos também são movimentos** — nunca edição direta de `sessoesUsadas`.
- Correção NAO_COMPARECEU ⇒ REALIZADO (com motivo): **mantém o débito** (combo) ou **oferece venda** (avulso).
- Cancelamento tardio pela Ana (RN-13): a Frente 4 chama seu `debitar(motivo = CANCELAMENTO_TARDIO)`.

## UC14 — Registrar venda
1. Ana escolhe a cliente e o tipo: sessão avulsa (vinculada a um agendamento) ou combo (plano).
2. Sistema preenche o valor de tabela.
3. Ana informa forma de pagamento (dinheiro, Pix, débito, crédito — P-09) e, se houver desconto, o valor cobrado e o motivo.
4. Servidor valida (RN-20) e grava; se for combo, **cria o combo da cliente (RN-19) na mesma transação**.
5. Mostra a venda e, se combo, o combo criado com validade.

Alternativos: **A1 Estorno de venda** (combo sem sessões usadas ⇒ ESTORNADO) · **A2 Venda sem agendamento** (avulsa antecipada, sem vínculo).

## Dicionário de dados (seção 6.2)

| Atributo | Regra |
|---|---|
| `Cliente.celular` | texto E.164, único, chave de identificação |
| `Cliente.tokenAreaHash` | SHA-256 do token; gerar novo link invalida o anterior |
| `ComboCliente.validoAte` | data = compra + validade do plano |
| `ComboCliente.sessoesUsadas` | derivado dos movimentos; nunca editado à mão |
| `MovimentoCombo` | imutável: tipo (DEBITO/ESTORNO), motivo (REALIZADO, FALTA, CANCELAMENTO_TARDIO, CORRECAO), agendamento, momento |
| `Venda.valorCobradoCentavos` | **inteiro em centavos**, nunca ponto flutuante |
| `Venda.motivoDesconto` | obrigatório quando cobrado < tabela |

Enumerações: `StatusCombo` = ATIVO, ESGOTADO, VENCIDO, ESTORNADO · `FormaPagamento` = DINHEIRO, PIX, DEBITO, CREDITO · `Venda.tipo` = SESSAO_AVULSA | COMBO.

## Rotina diária (UC18) — Vencer combos
Todo dia às **00:10**: `ATIVO` com `hoje > validoAte` ⇒ `VENCIDO`. **Idempotente**. (O agendador é da Frente 1.)

## Migração na implantação (seção 16, passo 3)
A Ana cadastra clientes com combo em andamento e registra cada combo com a **data da compra original** e as sessões já usadas via **débito/estorno de ajuste com motivo "migração"**. Preveja isso no modelo (motivo CORRECAO ou campo de observação) e na UI.

## API (seção 13.2)

| Rota | Uso | Respostas |
|---|---|---|
| `GET/POST/PUT /api/clientes` · `POST /api/clientes/{id}/novo-link` | RF-22 | 200, 409 `CELULAR_EXISTENTE` |
| `POST /api/vendas` · `POST /api/vendas/{id}/estorno` | RF-24, 27 | 201, 409 `COMBO_COM_USO` |
| `GET /api/clientes/{id}/combos` · `POST /api/combos/{id}/estornos` | RF-25, 27 | 200 |
| `POST /api/agendamentos/{id}/realizado` · `/falta` · `/correcao` | RF-13 | 200, 409 `TRANSICAO_INVALIDA` / `VERSAO_DESATUALIZADA` |

## Funções que você expõe para as outras frentes

- `localizarOuCriarClientePorCelular(nome, celular, email?)` — **sem revelar dados** a quem consulta pelo site (Frente 3).
- `saldoDisponivel(combo)`, `combosAplicaveis(cliente, servico, data)` (ordenados pelo que vence primeiro), `vincularCombo(agendamento, combo)` — Frentes 3 (RF-07) e 4 (aprovação).
- `debitar(...)`, `estornar(...)` — Frente 4 (cancelamento tardio).

## Testes de aceitação (você é dono destes)

| CT | Cenário | Esperado |
|---|---|---|
| CT-19 | Realizado com combo (5 total, 2 usadas) | Usadas = 3; movimento "débito — realizado" |
| CT-20 | Duas requisições "realizado" simultâneas | Um débito só; a segunda recebe `VERSAO_DESATUALIZADA` |
| CT-21 | Falta com combo; falta sem combo | Com combo: débito "falta". Sem: só muda a situação |
| CT-22 | Último débito do combo | Combo ESGOTADO |
| CT-23 | Vincular combo com 5 total, 4 usadas e 1 comprometida | Recusado (disponível = 0) |
| CT-24 | Combo válido até 30/10 vinculado a agendamento em 02/11 | Recusado |
| CT-25 | Vincular combo ao Renascer | Recusado (serviço não aceita combo) |
| CT-26 | Cancelamento pela Ana 10 h antes, com combo | Padrão debita; desmarcado não debita |
| CT-27 | Rotina diária com combo vencido ontem | VENCIDO; saldo não usável |
| CT-28 | Venda de Combo Mensal em 16/10 | Combo de 5 sessões, válido até 15/12 |
| CT-29 | Venda com valor menor sem motivo | 422 |
| CT-30 | Estorno de venda de combo com 1 sessão usada | 409 `COMBO_COM_USO` |
| CT-11 | Celular existente com outro nome | Vinculada à cliente existente; nome não muda |

CT-20 deve rodar com **operações concorrentes e banco real** (RNF-02). Teste também a soma com centavos (RNF-18).

## Dependências

- **Depende de:** Frente 1 (banco, config, planos), Frente 2 (`transicionar`, eventos).
- **Fornece para:** Frentes 3, 4 e 6 (clientes, saldo, vínculo, débito, vendas para indicadores).

## Armadilhas

- Guardar `sessoesUsadas` como campo editável ⇒ derive dos movimentos ou atualize só **na mesma transação** do movimento.
- Dinheiro em ponto flutuante ⇒ centavos inteiros; formatar só na tela.
- Débito fora da transação da mudança de status ⇒ nunca combo debitado sem agendamento concluído/faltado.
- Esquecer de travar o combo (lock) além do agendamento.
- Esquecer que o combo não vale para o Renascer (D-01, P-06).
