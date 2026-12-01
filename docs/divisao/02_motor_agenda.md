# Frente 2 — Motor da agenda

**Dono:** _a definir_ · **Papel sugerido:** back-end sênior (domínio e concorrência)
**Leia antes:** `00_visao_geral.md` · **Seções do documento original:** 5.2, 6.3, 10.1, 10.2, 12 (RNF-01), 15.2

## Status da entrega (atualizado em 02/11/2026)

**Implementado e testado** (328 testes em PostgreSQL 16; os de concorrência exigem PostgreSQL): cálculo de horários livres (CT-01 a CT-06),
`reservar` sob trava com RN-01/02/05/07/08, ciclo de vida completo da seção 6.3 (`transicionar`) com versão, eventos imutáveis e ganchos transacionais,
remarcação, bloqueios com atalhos e RN-24, expiração (idempotente e "preguiçosa"), validador de funcionamento (CT-32), restrição de exclusão no PostgreSQL,
e as rotas `GET /api/publico/disponibilidade`, `GET /api/agenda`, `GET /api/agenda/horarios-livres`, `POST/DELETE /api/bloqueios`, `GET /api/agendamentos/{id}/historico`.
Testes de concorrência validados por mutação (CT-07, CT-08, CT-20).

**Contrato para as Frentes 3, 4 e 5:** [`../agenda_contrato.md`](../agenda_contrato.md).

**Fica para as outras frentes:** os endpoints HTTP de aprovar, recusar, cancelar, realizado, falta e remarcar (Frente 4), o `POST /api/publico/solicitacoes` (Frente 3, que chama `reservar`),
e o débito de combo pelo gancho (Frente 5). O modelo `Cliente` é só um esqueleto (Frente 5).

## Objetivo

Garantir que **nunca existam dois atendimentos no mesmo horário** e que o ciclo de vida do agendamento só avance por transições válidas. É o coração do sistema: todas as outras frentes de agenda chamam o que esta frente entrega.

Camada de domínio **sem dependência de framework** (facilita testar — seção 13.1).

## Entregas

### 1. Cálculo de horários livres (RF-02 / UC01)

Pseudocódigo de referência (seção 10.1):

```
funcao horariosLivres(servico, data):
    se data < hoje ou data > hoje + horizonte ou diaFechado(data): retornar []
    dur     <- servico.duracaoMin
    gap     <- config.intervaloMin                  # 10
    limite  <- agora + config.antecedenciaPedido    # 3 h
    ocupados <- agendamentos(data, status em {SOLICITADO, CONFIRMADO,
                                              REALIZADO, NAO_COMPARECEU})
    bloqs   <- bloqueios(data)
    opcoes  <- []
    para janela em funcionamento(data):
        s <- primeiro múltiplo da grade (30 min) >= janela.inicio
        enquanto s + dur <= janela.fim:             # RN-02
            f <- s + dur
            livre <- s >= limite
                 e nao existe a em ocupados com (s < a.fim + gap e a.inicio < f + gap)
                 e nao existe b em bloqs    com (s < b.fim e b.inicio < f)
            se livre: opcoes.adicionar(s, f)
            s <- s + grade
    retornar opcoes
```

Pontos de atenção:
- O intervalo vale **nos dois lados** (não começar < 10 min depois do fim de outro, nem terminar < 10 min antes do início do seguinte).
- **SOLICITADO ocupa a agenda** (RN-06) — senão duas clientes veem o mesmo horário livre.
- O intervalo **não** vale entre atendimento e bloqueio (D-07).
- "Hoje" e "agora" vêm do servidor, no fuso configurado (RN-27).
- O cálculo é só para **exibição**; a garantia vem da gravação transacional.
- A resposta pública **não pode ter nomes, celulares ou motivos de bloqueio** (RN-25, CT-33).

### 2. Gravação sem conflito (seção 10.2)

- **Serializar todas as escritas de agenda:** dentro da transação, travar uma linha fixa (ex.: a de configuração com `SELECT ... FOR UPDATE`, ou advisory lock), **revalidar o conflito** e gravar. Pedidos, agendamentos diretos, remarcações e bloqueios passam pela **mesma trava**.
- **Segunda linha de defesa** no banco (PostgreSQL), sobre o período estendido pelo intervalo:

```sql
-- periodo_ocupado = tstzrange(inicio, fim + interval '10 minutes', '[)')
ALTER TABLE agendamento ADD CONSTRAINT sem_sobreposicao
  EXCLUDE USING gist (periodo_ocupado WITH &&)
  WHERE (status IN ('SOLICITADO','CONFIRMADO','REALIZADO','NAO_COMPARECEU'));
```

- Conflito ⇒ erro de domínio que a API traduz em **409 `HORARIO_OCUPADO`**.
- Expor função `reservar(...)` usada pela Frente 3 (pedido do site) e Frente 4 (agendar direto e remarcar).

### 3. Ciclo de vida e eventos (RN-22, RN-23, RN-26)

- Função `transicionar(agendamento, novoStatus, autor, motivo, versao)` que:
  - aceita **somente** as transições da tabela da seção 6 do `00_visao_geral.md`;
  - confere `versao` (controle otimista) ⇒ `409 VERSAO_DESATUALIZADA` / `TRANSICAO_INVALIDA`;
  - incrementa `versao` e grava **EventoAgendamento** imutável (autor CLIENTE/ANA/SISTEMA, status anterior/novo, motivo, momento);
  - **todas** as mudanças de agendamento passam por aqui (RNF-17: nenhuma operação sem evento).
- Verificar regras temporais: realizado/falta só com `agora ≥ início` (RN-14, RN-15) — mas o **débito do combo** é feito pela Frente 5 dentro da **mesma transação** (D-08). Combinar o ponto de extensão (ex.: callback/hook transacional).
- `RF-17` backend: `GET /api/agendamentos/{id}/historico` (Should, Sprint 2).

### 4. Expiração de pedidos (RF-15 / UC18)

- Rotina **a cada 5 min**: `UPDATE ... SET status='EXPIRADO' WHERE status='SOLICITADO' AND expira_em <= now()` — **atualização condicional**, idempotente, recupera atrasos, gera evento com autor SISTEMA (CT-13).
- `expiraEm = min(criadoEm + 24 h, inicio − 2 h)` (RN-07). Exemplo (CT-12): criado às 10:00 para amanhã às 09:00 ⇒ `expiraEm` = amanhã 07:00.
- Se a Ana aprovar no mesmo instante, **só uma das duas operações vence** (CT-14: aprovar expirado ⇒ 409 `EXPIRADO`).
- O agendador em si é da Frente 1; a lógica é sua.

### 5. Bloqueios (RF-12 / UC09 / RN-24)

- Criar e remover bloqueios: período livre ou atalhos **manhã (08–12)**, **tarde (12–20)**, **dia inteiro**.
- Bloqueio sobre agendamento **SOLICITADO ou CONFIRMADO é recusado** e a resposta lista os conflitos (409 com lista) — CT-08.
- Remover bloqueio pede confirmação (UI na Frente 4).
- Conflito bloqueio × agendamento: `A.inicio < X.fim e X.inicio < A.fim` (**sem** intervalo).

### 6. Consultas de apoio
- `GET /api/agenda?de=&ate=` (RF-09) — atendimentos e bloqueios de um período (a Frente 4 monta a tela).
- Consulta de **agendamentos futuros fora de um novo horário de funcionamento** (para a Frente 1 recusar mudanças — CT-32).
- Contagem de agendamentos futuros SOLICITADO/CONFIRMADO por celular com origem SITE (RN-08) — para a Frente 3.

## Regras de negócio desta frente

| ID | Regra (resumo) |
|---|---|
| RN-01 | Sem sobreposição: `A.inicio < B.fim + intervalo` **e** `B.inicio < A.fim + intervalo`. Atendimento × bloqueio sem intervalo |
| RN-02 | Atendimento inteiro cabe num período de funcionamento (terminar às 20:00 é válido) |
| RN-05 | Pedido pelo site: início ≥ agora + 3 h e até hoje + 30 dias |
| RN-06 | SOLICITADO ocupa o horário até ser aprovado, recusado, cancelado ou expirar |
| RN-07 | Expiração `min(criadoEm + 24 h, início − 2 h)` |
| RN-22 | Quais status ocupam a agenda |
| RN-23 | Só as transições da seção 6.3 |
| RN-24 | Bloqueio não derruba agendamento |
| RN-26 | Trilha de auditoria imutável |
| RN-27 | Hora oficial = relógio do servidor |

## Testes de aceitação (você é dono destes)

| CT | Cenário | Esperado |
|---|---|---|
| CT-01 | Drenagem às 19:00, fecha às 20:00 | Oferecido; termina às 20:00 |
| CT-02 | Renascer (90 min) às 19:00 | Não oferecido; forçado pela API ⇒ 422 |
| CT-03 | Atend. 14:00–15:00; consultar 15:00 e 15:30 | 15:00 indisponível; 15:30 disponível |
| CT-04 | Atend. às 16:00; Drenagem às 15:00 | Indisponível (sem 10 min antes do próximo) |
| CT-05 | Bloqueio 12:00–14:00; consultar 14:00 | Disponível |
| CT-06 | Agora 10:00; consultar hoje 12:30 e 13:00 | 12:30 não aparece; 13:00 aparece |
| CT-07 | **20 pedidos simultâneos** para o mesmo horário | 1 gravado, 19 com 409; **repetir 10×** |
| CT-08 | Pedido e bloqueio simultâneos | Só um é gravado |
| CT-12 | Pedido às 10:00 p/ amanhã 09:00 | `expiraEm` = amanhã 07:00 |
| CT-13 | Rotina de expiração 2× | Um único EXPIRADO |
| CT-33 | Resposta pública de disponibilidade | Sem nomes, celulares ou motivos |

CT-07 e CT-08 devem rodar contra **banco real em contêiner** (RNF-01).

## API (seção 13.2)

| Rota | Respostas |
|---|---|
| `GET /api/publico/disponibilidade?servico=&data=` | 200 (lista de `{inicio, fim}`) |
| `GET /api/agenda?de=&ate=` | 200 |
| `POST /api/bloqueios` · `DELETE /api/bloqueios/{id}` | 201, 409 (com conflitos) |
| `GET /api/agendamentos/{id}/historico` | 200 |

## Dependências

- **Depende de:** Frente 1 (banco, configuração, relógio injetável, agendador).
- **Fornece para:** Frentes 3, 4 e 5 (`horariosLivres`, `reservar`, `transicionar`, eventos).
- **Combinar com a Frente 5:** o ponto em que o débito do combo entra na mesma transação da transição (D-08).

## Armadilhas

- Esquecer o intervalo de 10 min na verificação ⇒ comparar com o período estendido (`fim + intervalo`) **nos dois sentidos**.
- Não considerar SOLICITADO como ocupado.
- Calcular "agora"/"hoje" no navegador ⇒ servidor decide.
- Rotina de expiração que sobrescreve uma aprovação ⇒ atualização condicional por status.
- Testar concorrência com banco em memória ⇒ não vale.
