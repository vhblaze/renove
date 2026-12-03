# Renove — Agenda, clientes e combos (massoterapia)

Aplicação web para a massoterapeuta **Ana Victoria** organizar a agenda, receber pedidos de horário pelo site, controlar clientes e combos de sessões, registrar vendas e acompanhar resultados.

Projeto da disciplina — UNITRI (N385 Ciência da Computação / N392 ADS), 2026-2. Especificação de referência: **Especificação Renove v1.0** (Prof. Milton Miranda Neto). **Entrega final: 03/12/2026.**

## Onde está cada coisa

| Pasta / arquivo | Conteúdo |
|---|---|
| [`docs/divisao/`](docs/divisao/00_visao_geral.md) | Visão geral e **uma frente por integrante** (leia a sua) |
| [`docs/adr/`](docs/adr/) | Decisões de arquitetura (stack, hospedagem...) |
| [`docs/Especificacao_Renove.pdf`](docs/) | Especificação original (v1.0, 16/10/2026) |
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
- [x] Motor da agenda (Frente 2) e painel da Ana: pedidos, agenda, agendar direto, realizado/falta, remarcar (Frente 4)
- [x] Clientes, combos e vendas com débito atômico (Frente 5)
- [x] Gestão: despesas, indicadores, lembretes, LGPD e CSV (Frente 6) · [manual da Ana](docs/manual_ana.md)
- [x] Área pública (Frente 3): início, pedido em 3 passos e Minha área com cancelamento ([status](docs/divisao/03_area_publica.md))
- [x] Itens finais: recuperação de senha por link de e-mail (D-11), relatórios em PDF (RF-32) e testes ponta a ponta no navegador (seção 15.1: `pip install -r requirements-e2e.txt && python -m playwright install chromium && pytest -m e2e`)
- [ ] Modelo de dados e contrato de API acordados entre as frentes
- [ ] Deploy de "olá mundo" em homologação (contas da Ana — P-12)

## Como rodar na sua máquina (cerca de 10 minutos)

**Antes de começar, tenha:** Git · Python 3.12 ou 3.13 (o CI testa essas duas; a 3.14 também funcionou) · Docker Desktop **aberto e rodando** (sem Docker, use um PostgreSQL 16 seu e ajuste o `DATABASE_URL` no `.env`).

Os comandos abaixo valem para Git Bash, PowerShell, Linux e macOS, salvo onde indicado.

```bash
# 1. Baixar o projeto
git clone https://github.com/vhblaze/renove.git
cd renove

# 2. Criar o arquivo de configuração local (os valores padrão já servem)
cp .env.example .env                    # PowerShell: Copy-Item .env.example .env

# 3. Subir o PostgreSQL (espera ficar saudável)
docker compose up -d --wait db

# 4. Ambiente Python
cd src
python -m venv .venv
```

**5. Ativar o ambiente** (escolha o seu terminal; o prompt passa a mostrar `(.venv)`):

| Terminal | Comando |
|---|---|
| Git Bash | `source .venv/Scripts/activate` |
| PowerShell | `.venv\Scripts\Activate.ps1` (se bloquear: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`) |
| cmd | `.venv\Scripts\activate.bat` |
| Linux / macOS | `source .venv/bin/activate` |

```bash
# 6. Dependências
pip install -r requirements-dev.txt

# 7. Banco: tabelas, serviços/planos/horários e a conta da Ana
python manage.py migrate
python manage.py carga_inicial
python manage.py criar_ana --email voce@exemplo.com   # anote a SENHA TEMPORÁRIA e o CÓDIGO DE RECUPERAÇÃO

# 8. Rodar e testar
python manage.py runserver              # abra http://localhost:8000/entrar/
pytest                                  # em outro terminal (com o ambiente ativado)
```

**Primeiro acesso:** entre com o e-mail e a senha temporária; o sistema pede para trocar a senha. O código de recuperação aparece **uma única vez** (no `criar_ana`): guarde-o.

### Se algo der errado

| O que você vê | Causa e solução |
|---|---|
| `password authentication failed for user "renove"` | Você já tem um PostgreSQL instalado e ele responde na porta 5432 no lugar do contêiner. No `.env`, troque `PORTA_BANCO=5432` por `5433`, rode `docker compose up -d --wait db` de novo e repita o passo 7 |
| `failed to connect to the docker API` / `cannot find the file specified` | O Docker Desktop não está aberto. Abra-o, espere ficar "running" e repita o passo 3 |
| `Defina a variável de ambiente SECRET_KEY` | Falta o `.env` na raiz do repositório (passo 2) ou ele está sem `DEBUG=1` |
| `ModuleNotFoundError` (django, rest_framework...) | O ambiente Python não está ativado, ou o passo 6 não rodou |
| PowerShell: "a execução de scripts foi desabilitada" | Use o comando do passo 5 indicado para PowerShell (`Set-ExecutionPolicy`) |
| Testes de concorrência pulados | Normal em SQLite. Eles exigem o PostgreSQL do passo 3 |

Mais detalhes, convenções da API e ferramentas compartilhadas: [`docs/guia_base_tecnica.md`](docs/guia_base_tecnica.md).
