# ADR 0001 — Stack tecnológica

- **Status:** Adotada provisoriamente pela Frente 1 para destravar o projeto; **confirmar na enquete do grupo** (veja `docs/mensagem_whatsapp.md`). Se o grupo escolher outra stack, só a Frente 1 está pronta e precisa ser refeita — decidir logo.
- **Responsável:** Frente 1

## Contexto

A especificação (seção 13) **recomenda, mas não impõe**, a tecnologia (RS-05). Restrições: custo operacional **R$ 0** (planos gratuitos, RS-02), entrega em 03/12/2026, uma usuária administrativa e dezenas de pedidos por semana. Precisa de banco relacional com **transações, lock e restrição de exclusão** e de rotinas agendadas.

## Decisão

**Python 3.12+ · Django 5.2 LTS · Django REST Framework · PostgreSQL 16**, monólito modular com páginas servidas pelo Django (HTML + JS simples, sem build de front-end).

- **Banco:** PostgreSQL (tipos de intervalo e `EXCLUDE USING gist` contra sobreposição — seção 10.2). SQLite só para teste rápido, nunca para concorrência.
- **Auth:** sessão do Django (cookie HttpOnly) + CSRF; senha com Argon2; usuária única (a Ana). A cliente não tem conta (link secreto — D-02).
- **Rotinas agendadas:** agendador próprio acionado por cron externo (`rodar_rotinas` / `POST /api/interno/rotinas`), porque planos gratuitos não mantêm worker.
- **Fuso horário:** configuração de **implantação** (`APP_TIMEZONE`, padrão America/Sao_Paulo), não do banco — o relógio oficial não depende de consulta ao banco. Difere da seção 5.1, que lista o fuso como parâmetro editável.
- **Front-end:** templates Django + JavaScript puro (`static/js/api.js`). Sem framework de front-end: menos peso para o grupo e para a hospedagem gratuita.
- **API:** DRF; JSON em snake_case; erro uniforme `{codigo, mensagem, detalhes}`.

## Alternativas consideradas (seção 13.1)

| Front-end | Back-end | Observação |
|---|---|---|
| React / Next.js | Node.js (NestJS/Express) | TypeScript de ponta a ponta |
| Templates no servidor | **Python (Django)** | Django Admin acelera dados de apoio — **escolhida** |
| Blazor / Razor Pages | C# / ASP.NET Core | Alinhado à bibliografia da disciplina |
| Vue / Nuxt | Java (Spring Boot) | Mais verboso, muito robusto |

## Consequências

- ✔ Poucas peças, ORM com migrações, `select_for_update`, testes com banco real, painel `/admin/` para a equipe.
- ✔ Hospedagem gratuita com Python + PostgreSQL gerenciado é comum (verificar limites: tamanho, expiração do plano, hibernação — RNF-07).
- ✖ Front-end sem componentes reutilizáveis de framework: telas ricas (agenda do dia/semana, Frente 4) exigirão mais JavaScript manual.
- ✖ O grupo precisa dominar Python/Django (se a maioria não domina, reavaliar já).

## Pendente

Escolha da hospedagem e do provedor de e-mail transacional (contas em nome da Ana — P-12).
