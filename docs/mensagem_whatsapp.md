# Mensagem e enquetes para o grupo (WhatsApp)

## 1. Mensagem de abertura (copiar e colar)

```
Pessoal, dividi a especificação do Renove em 6 frentes pra gente trabalhar em paralelo sem pisar um no pé do outro. 🚀

Cada frente tem um arquivo com tudo que a pessoa precisa: histórias, critérios de aceite, regras de negócio, testes e dependências. Está no repositório, pasta docs/divisao/. Todo mundo lê o 00_visao_geral.md primeiro.

As frentes:
1️⃣ Fundação, acesso e configuração (repo, CI, deploy, banco, login da Ana, config)
2️⃣ Motor da agenda (horários livres, conflito, expiração, bloqueios) — back-end puro, a parte mais delicada
3️⃣ Área pública (site da cliente, pedido de horário, Minha área)
4️⃣ Painel da Ana: agenda e pedidos (aprovar/recusar, agendar, cancelar/remarcar, WhatsApp)
5️⃣ Clientes, combos e vendas (débito atômico, saldo) — a mais pesada em pontos
6️⃣ Gestão, qualidade e implantação (testes, despesas, indicadores, LGPD, contato com a cliente)

Vou mandar 2 enquetes:
• Enquete 1: qual frente cada um quer (votem em até 2, por ordem de preferência na cabeça)
• Enquete 2: stack do projeto

Fechamos as duas até [DIA/HORA]. Depois eu distribuo as frentes sem sobrar ninguém sem nada e a gente marca uma call rápida (30 min) pra combinar modelo de dados e contrato de API.

⚠️ Prazo de entrega: 03/12. Quanto antes distribuir, melhor.
```

## 2. Enquete 1 — Frentes

No WhatsApp: **clipe/＋ → Enquete**.

- **Pergunta:** `Qual frente você quer pegar? (vote em até 2)`
- **Opções** (mantenha curtas para não cortar no celular):
  1. `1 - Fundação/Infra/Config`
  2. `2 - Motor da agenda (back)`
  3. `3 - Área pública (cliente)`
  4. `4 - Painel da Ana (agenda/pedidos)`
  5. `5 - Clientes/Combos/Vendas`
  6. `6 - Gestão/QA/Implantação`
- **Ative "Permitir várias respostas".**

### Como decidir o resultado
1. Enquete do WhatsApp **não é anônima** — dá pra ver quem votou em quê.
2. **Uma frente com 1 voto só** → fica com a pessoa.
3. **Conflito** (2+ pessoas na mesma frente) → a pessoa que tem a **segunda opção livre** cede; se continuar empatado, quem **tem mais experiência no tema** (ex.: Frente 2 e 5 pedem quem é bom em banco/transações) fica, ou sorteio.
4. **Frente sem voto** → vai para quem ainda não tem nada, no papo.
5. Anote o resultado na tabela do `README.md` (coluna "Dono").

### Sugestão de afinidade (para ajudar a desempatar)
| Perfil | Frentes ideais |
|---|---|
| Quem gosta de banco, SQL, transações | 2, 5 |
| Quem gosta de infra, deploy, segurança | 1 |
| Quem gosta de front-end/mobile | 3, 4 |
| Quem gosta de teste, documentação, falar com cliente | 6 |

Obs.: as frentes **2 e 5** são as de maior risco técnico (concorrência, débito atômico) — evite colocar duas pessoas inexperientes nelas. A **1** é a que destrava todo mundo, então vale quem tem mais autonomia.

## 3. Enquete 2 — Stack

- **Pergunta:** `Qual stack usamos? (a que a MAIORIA já domina)`
- **Opções:**
  1. `Node + TypeScript (Next/React + NestJS/Express) + PostgreSQL`
  2. `Python/Django + PostgreSQL`
  3. `C#/ASP.NET Core (Blazor/Razor) + PostgreSQL`
  4. `Java/Spring Boot + Vue/Nuxt + PostgreSQL`
- **Desative** "Permitir várias respostas" (é uma escolha só).
- Em qualquer opção o banco é **PostgreSQL** (a especificação usa tipo de intervalo e restrição de exclusão contra sobreposição).
- Critério de ouro: **o que o grupo domina**. Prazo curto, não é hora de aprender stack nova.
- Resultado vai para `docs/adr/0001-stack.md`.

## 4. (Opcional) Enquete 3 — Horário da call

- **Pergunta:** `Melhor horário pra call de 30 min (combinar modelo de dados e API)?`
- Opções: 3 a 4 janelas de dia/hora. Permitir várias respostas.

## 5. Mensagem de fechamento (depois do resultado)

```
Resultado fechado ✅
1️⃣ Fundação: @___
2️⃣ Motor da agenda: @___
3️⃣ Área pública: @___
4️⃣ Painel da Ana: @___
5️⃣ Clientes/Combos/Vendas: @___
6️⃣ Gestão/QA: @___

Stack: ___ (ADR 0001)

Próximos passos:
1. Cada um lê o 00_visao_geral.md e o arquivo da sua frente
2. Call dia ___ às ___ pra fechar modelo de dados e contrato de API
3. @___ (Frente 1) cria o esqueleto do projeto + CI e avisa no grupo
4. Issues do Sprint 1 abertas por frente, com os IDs da especificação (US/RF/RN)
```
