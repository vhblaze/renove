# Renove — Visão geral e divisão do trabalho

> Leitura obrigatória para os 6 integrantes. Fonte: *Especificação Renove v1.0 (16/10/2026)*. Os números entre parênteses (RN-xx, RF-xx, US-xx, CT-xx, D-xx, P-xx...) são os IDs do documento original — use-os nas tarefas, commits e PRs.

## 1. O que estamos construindo

Aplicação web (mobile-first) para a massoterapeuta **Ana Victoria (Renove)**:

- A **cliente** vê horários livres no site, **pede** um horário (nome + celular) e acompanha tudo pela **Minha área** (link secreto, sem senha).
- A **Ana** recebe os pedidos, **aprova ou recusa**, mantém uma **agenda única sem conflitos**, vende **combos** de sessões, registra **realizado/falta** (com débito automático do combo), controla clientes, vendas, despesas e vê indicadores.
- **Custo operacional zero** (planos gratuitos), interface em pt-BR, sem pagamento online, sem anamnese, sem contratos, sem integração por API com WhatsApp/Google Agenda (só links `wa.me` e feed `.ics` opcional).

Prazo: **entrega final 03/12/2026**. Sprint Planning 22/10, Reviews 05/11 e 19/11.

## 2. Frentes e donos

| # | Frente | Arquivo | Dono |
|---|---|---|---|
| 1 | Fundação, acesso e configuração | `01_fundacao_acesso_config.md` | _a definir_ |
| 2 | Motor da agenda | `02_motor_agenda.md` | _a definir_ |
| 3 | Área pública (cliente) | `03_area_publica.md` | _a definir_ |
| 4 | Painel da Ana: agenda e pedidos | `04_painel_agenda_pedidos.md` | _a definir_ |
| 5 | Clientes, combos e vendas | `05_clientes_combos_vendas.md` | _a definir_ |
| 6 | Gestão, qualidade e implantação | `06_gestao_qualidade.md` | _a definir_ |

## 3. Mapa de dependências

```
            ┌────────────────────────── 1 Fundação (banco, auth, config, deploy) ──────────────────────────┐
            │                                                                                                │
            ▼                                                                                                ▼
   2 Motor da agenda ───────────────┬──────────────► 3 Área pública (UI + API pública)          6 Gestão/QA (testes, despesas,
   (disponibilidade, conflito,      │                                                               indicadores, LGPD, implantação)
    transições, expiração,          ├──────────────► 4 Painel da Ana (agenda, pedidos, cancelar/remarcar)
    bloqueios, eventos)             │
            ▲                       └──────────────► 5 Clientes/Combos/Vendas (débito atômico, saldo)
            │                                              ▲        │
            └──────── 5 chama transições de 2 ─────────────┘        └─► fornece saldo para 3 (RF-07) e 4 (vínculo de combo)
```

**Interfaces internas que precisam ser combinadas na Sprint 0** (sugestão de dono entre parênteses):

| Interface | Quem implementa | Quem usa |
|---|---|---|
| `horariosLivres(servico, data)` | Frente 2 | 3, 4 (UC08) |
| `reservar(...)` — cria agendamento sob a trava da agenda (SOLICITADO ou CONFIRMADO) | Frente 2 | 3 (pedido), 4 (agendar direto, remarcar) |
| `transicionar(agendamento, novoStatus, autor, motivo, versao)` — valida RN-23 e grava evento | Frente 2 | 3 (cancelar), 4, 5 |
| `localizarOuCriarClientePorCelular(...)` | Frente 5 | 3, 4 |
| `saldoDisponivel(combo)` e `vincularCombo(agendamento, combo)` (RN-16) | Frente 5 | 3 (exibir), 4 (aprovar) |
| `debitar(combo, agendamento, motivo)` / `estornar(...)` | Frente 5 | 4 (cancelamento tardio), 5 (realizado/falta) |
| Helper de links `wa.me` | Frente 4 | 3, 6 |
| Configuração (parâmetros 5.1) | Frente 1 | todos |
| Relógio injetável (`agora()`) | Frente 1 | todos (testes de prazo) |

## 4. Decisões que o grupo todo precisa tomar juntos (Sprint 0)

1. **Stack** (a seção 13 só recomenda; a escolha é do grupo): ver opções em 13.1. Recomendação do documento: monólito modular + PostgreSQL (precisa do tipo de intervalo e da restrição de exclusão).
2. **Modelo de dados** — partir do diagrama de classes (seção 6.1).
3. **Contrato de API** — partir da seção 13.2 (formato de erro uniforme: `{ "codigo", "mensagem", "detalhes" }`).
4. **Estrutura do repositório e convenção de branches/PR** (code review obrigatório, inclusive de código gerado por IA — DoD).
5. **Número do WhatsApp da Ana** e e-mail para avisos (P-14, Q-08) — são configuração, não código.

## 5. Modelo de domínio (resumo)

Entidades: `Cliente`, `Servico`, `PlanoCombo`, `ComboCliente`, `MovimentoCombo`, `Agendamento`, `EventoAgendamento`, `Bloqueio`, `Venda`, `Despesa`, `Configuracao`.

- Dinheiro **sempre em centavos (inteiro)**.
- Datas/horas com fuso; **o servidor decide "agora"** (America/Sao_Paulo) — RN-27.
- `Cliente.celular` em E.164, único. `Cliente.tokenAreaHash` = SHA-256 do token (≥ 128 bits, gerador criptográfico).
- `Agendamento` copia `servicoNome`, `duracaoMin`, preço do serviço na criação (RN-03); tem `versao` para controle de concorrência otimista; `codigo` de 8 caracteres único; `origem` = SITE | PAINEL; `expiraEm` só para pedidos do site.
- `ComboCliente.sessoesUsadas` é **derivado dos movimentos** (débitos − estornos), nunca editado à mão (RN-17).
- `MovimentoCombo` e `EventoAgendamento` são **imutáveis**.

## 6. Ciclo de vida do agendamento (RN-22 e RN-23)

Ocupam a agenda: **SOLICITADO, CONFIRMADO, REALIZADO, NAO_COMPARECEU**. Liberam: RECUSADO, EXPIRADO, CANCELADO.

| De | Para | Quem | Condição | Efeito |
|---|---|---|---|---|
| (novo) | SOLICITADO | Cliente (site) | RN-01, 02, 05, 08, 09 | Ocupa horário; calcula `expiraEm`; avisa a Ana (Should) |
| (novo) | CONFIRMADO | Ana (painel) | RN-01, 02, 10 | Ocupa horário |
| SOLICITADO | CONFIRMADO | Ana | Não expirado (RN-11) | Pode vincular combo (RN-16) |
| SOLICITADO | RECUSADO | Ana | Motivo obrigatório | Libera horário |
| SOLICITADO | EXPIRADO | Relógio | agora ≥ `expiraEm` | Libera horário |
| SOLICITADO | CANCELADO | Cliente (link) | Antes do início | Libera horário |
| CONFIRMADO | CONFIRMADO (remarcado) | Ana | RN-01, 02; combo válido na nova data | Novo intervalo; libera o antigo |
| CONFIRMADO | CANCELADO | Cliente (link) | agora ≤ início − 24 h | Libera; sem débito |
| CONFIRMADO | CANCELADO | Ana | Motivo; tardio se < 24 h (RN-13) | Libera; débito se tardio e com combo |
| CONFIRMADO | REALIZADO | Ana | agora ≥ início | Débito se combo; sugere venda se avulso |
| CONFIRMADO | NAO_COMPARECEU | Ana | agora ≥ início | Débito se combo |
| NAO_COMPARECEU | REALIZADO | Ana | Motivo (engano) | Mantém débito (combo) ou oferece venda |

Qualquer outra transição é recusada pelo servidor.

## 7. Ciclo de vida do combo

`(novo) → ATIVO` (venda, RN-19) · `ATIVO → ESGOTADO` (último débito) · `ESGOTADO → ATIVO` (estorno de débito) · `ATIVO → VENCIDO` (rotina diária, hoje > validoAte, RN-18) · `ATIVO → ESTORNADO` (estorno da venda sem sessões usadas, RN-20).

## 8. Parâmetros iniciais e catálogo (carga inicial)

| Parâmetro | Valor |
|---|---|
| Fuso | America/Sao_Paulo |
| Funcionamento | Seg–Sáb 08:00–20:00; Dom fechado |
| Intervalo entre atendimentos | 10 min |
| Grade de inícios | 30 min |
| Antecedência mínima (site) | 3 h |
| Horizonte (site) | 30 dias |
| Expiração do pedido | min(criado + 24 h, início − 2 h) |
| Cancelar sem prejuízo | 24 h |
| Limite por celular (site) | 2 futuros SOLICITADO/CONFIRMADO |
| Retenção de inativas | 24 meses |

| Serviço | Duração | Preço | Aceita combo |
|---|---|---|---|
| Massagem Relaxante (pedras quentes ou ventosa = preferência, D-09) | 60 min | R$ 90,00 | Sim |
| Drenagem Linfática | 60 min | R$ 90,00 | Sim |
| Renascer (D-01) | 90 min | R$ 120,00 | **Não** |

| Plano | Sessões | Preço | Validade |
|---|---|---|---|
| Combo Quinzenal | 2 | R$ 150,00 | 30 dias |
| Combo Mensal | 5 | R$ 350,00 | 60 dias |

## 9. Regras que valem para todo mundo

- **Permissões sempre no servidor.** Visitante, Cliente (token), Ana (login). O token só dá acesso aos dados daquela cliente (RN-25).
- **Privacidade pública:** o site nunca mostra nomes, celulares ou motivos de bloqueio.
- **Auditoria:** toda mudança de agendamento gera evento imutável (autor CLIENTE/ANA/SISTEMA, status anterior/novo, motivo, momento) e todo movimento de combo é registrado (RNF-17).
- **Formatos pt-BR:** `dd/mm/aaaa`, hora 24 h, `R$ 1.234,56` (RNF-18).
- **Mobile first:** 360 px, sem rolagem horizontal, texto ≥ 16 px, alvos ≥ 44 px (RNF-03). Situação nunca só por cor. Confirmação antes de ações irreversíveis (cancelar, marcar falta, estornar, anonimizar).
- **Fora do escopo (Won't):** anamnese, contratos/assinatura, pagamento online/NF, API de WhatsApp/Google Agenda, múltiplas profissionais, app nativo, fidelidade.

## 10. Definition of Ready / Done

**Ready:** critérios de aceite claros, dependências resolvidas, premissas confirmadas (ou aceitas como risco), estimativa feita.

**Done:**
- critérios de aceite atendidos e demonstráveis;
- testes automatizados das regras envolvidas passando na CI;
- code review por pelo menos um colega (inclusive código de IA);
- funciona em celular de 360 px;
- implantado em homologação com dados fictícios;
- README e migrações atualizados.

## 11. Plano de sprints

| Etapa | Período | Meta | Itens | Pontos |
|---|---|---|---|---|
| Sprint 0 | até 22/10 | Repo, CI, deploy "olá mundo", banco com migrações, carga inicial, conta da Ana por comando | — | — |
| Sprint 1 | 22/10 → 05/11 | "A cliente pede, a Ana aprova, a sessão acontece e o combo é debitado." | US-01, 02, 04, 05, 06, 07, 08 (cancelar), 09 (sem estorno e vencimento), 10 (sem anonimização), 11 | ≈ 47 |
| Sprint 2 | 05/11 → 19/11 | "A Ana administra o negócio pelo sistema." | US-03, 08 (remarcar, histórico), 09 (vencimento, estornos), 12, 13 (wa.me), RF-18, RF-31 | ≈ 22 |
| Buffer | 19/11 → 03/12 | Teste com a Ana, carga de clientes/combos ativos, ajustes, manual; Could se sobrar tempo (RF-20, 21, 32) | — | — |
| Entrega | 03/12/2026 | Produção, apresentação, credenciais e manual | — | — |

> Se a velocidade ficar abaixo de 40 pontos no Sprint 1, mover a US-11 (configuração pela tela) para o Sprint 2, deixando os valores iniciais na carga do banco.

> **Atenção às datas:** o plano acima foi escrito com datas de outubro/2026. Confirmem com o professor o cronograma atual antes de montar o board — algumas datas podem já ter passado.

**Roteiro da Review 1:** a cliente pede um horário pelo celular → o horário some do site → a Ana vê o contador, aprova vinculando o combo → avisa pelo WhatsApp → tenta agendar outro horário colado (sem intervalo) e é impedida → marca realizado → o saldo do combo cai de 5 para 4 → a cliente vê o horário na Minha área.

## 12. Premissas e decisões de engenharia (a confirmar com a cliente)

Decisões (D): D-01 Renascer é serviço (90 min), não combo · D-02 Minha área por link secreto, sem senha · D-03 e-mail opcional, celular é o identificador · D-04 pedido reserva o horário · D-05 remarcação só pela Ana · D-06 combo vinculado na aprovação, sessão fica "comprometida" · D-07 intervalo vale entre atendimentos, não entre atendimento e bloqueio · D-08 débito na mesma transação da mudança de status · D-09 técnica da Relaxante é preferência no pedido · D-10 anamnese/contratos/assinatura fora · D-11 senha da Ana recuperada por código gerado na implantação · D-12 lembretes por botão `wa.me` (Should) e e-mail 24 h antes (Could).

Premissas (P): P-01 60 min reservados para Relaxante/Drenagem · P-02 início de 30 em 30 min · P-03 pedido com 3 h de antecedência e até 30 dias · P-04 expira em 24 h ou 2 h antes · P-05 validade Quinzenal 30 d / Mensal 60 d, sessões não usadas perdidas · P-06 combos valem p/ Relaxante e Drenagem (misturáveis), não p/ Renascer · P-07 cancelamento pela Ana < 24 h debita combo (pode desmarcar); avulsa sem efeito · P-08 máx. 2 pedidos/agendamentos futuros por celular · P-09 pagamentos: dinheiro, Pix, débito, crédito · P-10 combo intransferível · P-11 anonimização após 24 meses · P-12 contas em nome da Ana · P-13 promoções = desconto na venda com motivo · P-14 Ana tem e-mail para avisos.

Perguntas abertas para a Ana: Q-01 a Q-12 (seção 18 do documento original) — responsável por levar à cliente: **Frente 6** em conjunto com o Grupo 8.

## 13. Riscos principais

R-01 pedidos expiram sem a Ana ver (contador em destaque + e-mail) · R-02 saldo de combo errado por concorrência (débito atômico, CT-20 obrigatório) · R-03 premissas de combo erradas (parametrizar) · R-04 Ana continuar só no Google Agenda (feed `.ics`, agendar em poucos toques) · R-05 plano gratuito hiberna/expira · R-06 escopo crescer (anamnese/contratos) · R-07 pedidos falsos (limites por celular e IP + aprovação manual) · R-08 código de IA sem compreensão (code review).
