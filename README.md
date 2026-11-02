# Renove — Agenda, clientes e combos (massoterapia)

Aplicação web para a massoterapeuta **Ana Victoria** organizar a agenda, receber pedidos de horário pelo site, controlar clientes e combos de sessões, registrar vendas e acompanhar resultados.

Projeto da disciplina — UNITRI (N385 Ciência da Computação / N392 ADS), 2026-2. Especificação de referência: **Especificação Renove v1.0** (Prof. Milton Miranda Neto). **Entrega final: 03/12/2026.**

## Onde está cada coisa

| Pasta / arquivo | Conteúdo |
|---|---|
| [`docs/divisao/`](docs/divisao/00_visao_geral.md) | Visão geral e **uma frente por integrante** (leia a sua) |
| [`docs/adr/`](docs/adr/) | Decisões de arquitetura (stack, hospedagem...) |
| [`docs/Especificacao_Renove.pdf`](docs/) | Especificação original (colocar aqui o PDF) |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Como trabalhar: branches, commits, PRs, Definition of Done |
| `.github/` | Templates de PR e de issues |
| [`docs/guia_base_tecnica.md`](docs/guia_base_tecnica.md) | **Guia da base técnica**: como rodar, convenções da API, relógio, rotinas, ganchos |
| `src/` | Código (Django + DRF + PostgreSQL) |
| `docker-compose.yml` · `.env.example` | PostgreSQL local e variáveis de ambiente |

## Frentes

| # | Frente | Dono |
|---|---|---|
| 1 | Fundação, acesso e configuração | _a definir_ |
| 2 | Motor da agenda | _a definir_ |
| 3 | Área pública (cliente) | _a definir_ |
| 4 | Painel da Ana: agenda e pedidos | _a definir_ |
| 5 | Clientes, combos e vendas | _a definir_ |
| 6 | Gestão, qualidade e implantação | _a definir_ |

## Status

- [ ] Frentes distribuídas (enquete)
- [ ] Stack confirmada pelo grupo — **adotada provisoriamente: Django + PostgreSQL** ([ADR 0001](docs/adr/0001-stack.md))
- [x] Base do projeto (Frente 1): esqueleto Django, CI, login da Ana, configuração, serviços/planos, carga inicial, rotinas agendadas
- [ ] Modelo de dados e contrato de API acordados entre as frentes
- [ ] Deploy de "olá mundo" em homologação (contas da Ana — P-12)

## Como rodar

Passo a passo completo em [`docs/guia_base_tecnica.md`](docs/guia_base_tecnica.md). Resumo:

```bash
docker compose up -d db                 # PostgreSQL local
cd src && python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
cp ../.env.example ../.env              # no Windows: copy ..\.env.example ..\.env
python manage.py migrate
python manage.py carga_inicial
python manage.py criar_ana --email voce@exemplo.com
python manage.py runserver              # http://localhost:8000/entrar/
pytest                                  # testes
```
