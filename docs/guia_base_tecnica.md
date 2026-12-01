# Guia da base técnica (Frente 1)

Para quem vai escrever código nas Frentes 2 a 6. Stack: **Python 3.12+ · Django 5.2 · Django REST Framework · PostgreSQL 16**.

## 1. Rodando na sua máquina

```bash
# 1) Banco PostgreSQL (precisa do Docker). Sem Docker, veja "SQLite" abaixo.
docker compose up -d db

# 2) Ambiente Python
cd src
python -m venv .venv
.venv\Scripts\activate            # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements-dev.txt

# 3) Configuração: copie .env.example (na raiz do repo) para .env — os valores padrão já servem.
copy ..\.env.example ..\.env      # Linux/macOS: cp ../.env.example ../.env

# 4) Banco, dados iniciais e a conta da Ana
python manage.py migrate
python manage.py carga_inicial --whatsapp "(34) 99999-0000"
python manage.py criar_ana --email voce@exemplo.com   # mostra senha temporária e código de recuperação

# 5) Rodar
python manage.py runserver        # http://localhost:8000/entrar/

# 6) Testes e lint
pytest
ruff check .
```

**SQLite (só para teste rápido).** Sem Docker: `DATABASE_URL=sqlite:///dev.sqlite3`. Serve para quase tudo,
**mas não vale para os testes de concorrência** (CT-07, CT-08, CT-20): travas e restrição de exclusão só existem no PostgreSQL.
Antes de abrir PR, rode a suíte no PostgreSQL (o CI faz isso, em Python 3.12 e 3.13).

### Escrevendo teste de concorrência (CT-07, CT-08, CT-20)

Veja o modelo pronto em [`src/tests/test_concorrencia_infra.py`](../src/tests/test_concorrencia_infra.py). Cuidados que pegam todo mundo:

- **`@pytest.mark.django_db(transaction=True)`** é obrigatório. Sem ele, o pytest-django roda o teste inteiro dentro de uma transação e
  as threads nunca disputam nada: o teste passa **sem provar coisa alguma**.
- Cada thread usa a **própria conexão** e a fecha no fim (`connections.close_all()` no `finally`).
- Solte todas as threads juntas com `threading.Barrier`, e **colete as exceções das threads** (uma exceção numa thread some em silêncio).
- Só vale em PostgreSQL; marque com `skipif(connection.vendor != "postgresql")` como no modelo.

## 2. Estrutura e donos

```
src/
├── renove/          settings.py (tudo por variável de ambiente), urls.py (cada frente adiciona seu include)
├── core/            [F1] relógio, formatos pt-BR, erros, ganchos, agendador de rotinas, limite por IP, backup
├── contas/          [F1] login da Ana, bloqueio por tentativas, recuperação, permissões da API
├── configuracao/    [F1] parâmetros (5.1), funcionamento, trava da agenda, tela T14
├── catalogo/        [F1] Servico e PlanoCombo
├── tests/           testes (pytest)
├── templates/  static/
```

Novo app (ex.: `agenda`): crie a pasta, adicione em `INSTALLED_APPS` e o `include` em `renove/urls.py`, e escreva
testes em `tests/test_<app>.py`. Mudou modelo? `python manage.py makemigrations` e commite a migração (o CI recusa PR sem ela).

## 3. Convenções da API (valem para todas as frentes)

| Assunto | Regra |
|---|---|
| Rotas | `/api/...` **sem barra final** (ex.: `/api/servicos`, `/api/servicos/<uuid>`). Contrato: seção 13.2 da especificação |
| Campos JSON | **snake_case** (`duracao_min`, `preco_avulso_centavos`). IDs de entidades = UUID |
| Dinheiro | **inteiro em centavos**, sempre (`..._centavos`). Formate só na tela (`core.formatos.formatar_moeda`) |
| Datas/horas | ISO 8601 com fuso; horários de funcionamento como `"HH:MM"` |
| Permissão padrão | **Todo endpoint exige a Ana** (`contas.permissoes.EhAna`). Endpoint público precisa declarar `permission_classes = [AllowAny]` e `authentication_classes = []` |
| Erro | `{ "codigo": "...", "mensagem": "...", "detalhes": {...} }` — o front escolhe o texto pelo `codigo` |
| Códigos HTTP | 422 `VALIDACAO` (campos em `detalhes.campos`) · 409 conflito de regra · 401 `NAO_AUTENTICADO` · 403 `ACESSO_NEGADO` / `TROCA_SENHA_OBRIGATORIA` · 404 `NAO_ENCONTRADO` · 429 limites |
| Regra de negócio violada | `raise ErroDominio("HORARIO_OCUPADO", "mensagem", {"detalhes": ...}, status=409)` (`core.erros`) |
| CSRF | Páginas recebem o token em `<meta name="csrf-token">`; `static/js/api.js` já envia `X-CSRFToken`. Endpoints públicos que alteram dados e não usam sessão devem usar `@method_decorator(csrf_protect, name="dispatch")` como o login |
| Sessão | Cookie `HttpOnly`, `SameSite=Lax`, expira com 8 h sem uso |

## 4. O que a base já oferece

### Relógio oficial — `core.relogio` (RN-27)
```python
from core import relogio
relogio.agora()   # datetime com fuso America/Sao_Paulo   |   relogio.hoje()
```
**Nunca** use `datetime.now()` / `timezone.now()` em regra de negócio. Nos testes:
```python
with relogio.congelado(datetime(2026, 10, 22, 10, 0, tzinfo=relogio.fuso())):
    ...   # simula "agora"; sempre desfeito ao sair (há fixture que garante isso)
```

### Trava da agenda — `Configuracao.obter_travada()` (seção 10.2) — **Frente 2**
```python
from django.db import transaction
from configuracao.models import Configuracao

with transaction.atomic():
    Configuracao.obter_travada()   # SELECT ... FOR UPDATE na linha única de configuração
    ...revalidar conflito e gravar...
```
Pedido, agendamento direto, remarcação e bloqueio **todos** passam por essa mesma trava.

### Configuração — lida pelas frentes
```python
from configuracao.models import Configuracao, periodos_do_dia
cfg = Configuracao.obter()        # intervalo_min, grade_min, antecedencia_pedido_horas, horizonte_dias, ...
periodos_do_dia(0)                # [(time(8,0), time(20,0))] — 0 = segunda ... 6 = domingo; [] = fechado
```

### Ganchos entre frentes — `core.ganchos`
A tela de configuração precisa saber se uma mudança de horário deixa agendamentos fora do funcionamento (CT-32),
mas não pode importar a Frente 2. A **Frente 2 registra** (uma vez, ex. em `agenda/apps.py` `ready()`):
```python
from core import ganchos

@ganchos.validador_funcionamento
def agendamentos_fora_do_novo_horario(periodos):   # periodos: [(dia_semana, time_inicio, time_fim), ...]
    return [{"codigo": "ABC12345", "inicio": "...", "servico": "..."}]   # vazio = ok
```
Se retornar itens, `PUT /api/configuracao` responde `409 AGENDAMENTOS_AFETADOS` com a lista.

### Rotinas agendadas — `core.agendador` (UC18)
Funciona em hospedagem gratuita, sem worker permanente: um cron externo chama a cada ~5 min
`python manage.py rodar_rotinas` **ou** `POST /api/interno/rotinas` com o cabeçalho `X-Cron-Token`.
Cada frente declara as suas em `<app>/rotinas.py` (descoberto automaticamente):
```python
from core.agendador import rotina, a_cada, diaria, mensal

@rotina("expirar_pedidos", a_cada(minutos=5))      # Frente 2
def expirar_pedidos():
    ...          # DEVE ser idempotente; roda dentro de uma transação
    return "3 pedidos expirados"

@rotina("vencer_combos", diaria(hora=0, minuto=10))   # Frente 5
@rotina("retencao_lgpd", mensal(dia=1, hora=2))       # Frente 6
```
Se uma rotina falhar, o erro fica em `ExecucaoRotina.ultimo_erro` e ela é tentada de novo no próximo disparo.
`python manage.py rodar_rotinas --listar` mostra o que está registrado; `--nome X --forcar` executa na hora.

### Formatos e utilidades — `core.formatos`
`formatar_moeda(9000) -> "R$ 90,00"` · `reais_para_centavos("90,00") -> 9000` ·
`normalizar_celular_br("(34) 99999-0000") -> "+5534999990000"` (RN-09, E.164) · `formatar_celular_br` ·
`link_whatsapp(e164, mensagem) -> "https://wa.me/...?text=..."` (botões de WhatsApp, sem API).

### Autenticação e permissões
- `EhAna` (padrão): Ana autenticada, ativa e com a senha já trocada.
- `EhAnaTrocaPendente`: só para logout / `eu` / trocar senha.
- Páginas do painel: decorator `contas.paginas.exige_ana` (manda para `/entrar/` ou `/trocar-senha/`).
- Endpoints: `POST /api/auth/login | logout | trocar-senha | recuperacao`, `GET /api/auth/eu | csrf`.

### Limite por IP — `settings.LIMITES_REQUISICAO`
Já configurado: **20 `POST /api/publico/solicitacoes` por hora por IP** (RNF-09). O IP é guardado só como hash.
Atrás de proxy, `CONFIAR_X_FORWARDED_FOR=1` (usa o último IP da lista).

### Segurança que a base já aplica (veja [`seguranca_revisao_f1.md`](seguranca_revisao_f1.md))
- **`/admin/` só existe em desenvolvimento** (`ADMIN_HABILITADO`): o login dele burlaria o bloqueio de 5 falhas/15 min da Ana.
- **Limite por IP** em `POST` de `/api/publico/solicitacoes` (20/h), `/api/auth/login` (30/h), `/api/auth/recuperacao` (10/h) e `/api/interno/rotinas` (60/h). Para novas rotas, acrescente em `settings.LIMITES_REQUISICAO`.
- **`Cache-Control: no-store`** em tudo sob `/api/` e nas páginas da Ana. Se um endpoint público puder ser cacheado (ex.: catálogo), defina o `Cache-Control` na própria resposta e o middleware respeita.
- **Corpo de requisição limitado a 64 KiB** (`DATA_UPLOAD_MAX_MEMORY_SIZE`). Se algum endpoint futuro precisar de mais, trate o caso específico.
- **Token da Minha área nunca nos logs:** o filtro `core.logs.MascararTokens` troca `/area/<token>` por `/area/***`. Não registre o token por conta própria (nem em `print`, nem em mensagens de exceção).
- **Teste de "nega por padrão":** `tests/test_seguranca.py` varre todas as rotas `/api/` e falha se uma rota nova responder a anônimo. Rota pública legítima: acrescente em `ABERTAS` no mesmo PR e justifique no code review.

### Telas
`templates/base.html` (público) e `templates/painel_base.html` (Ana: menu + sair). `static/css/renove.css` já traz alvos de toque ≥ 44 px e
texto ≥ 16 px; cores são *tokens* em `:root` (identidade visual será combinada com a cliente — Q-12).
**Frente 4:** o contador de pedidos pendentes deve ir no menu de `painel_base.html` (há um comentário no ponto certo).

## 5. Implantação (resumo para a Sprint 0 / Buffer)

1. Variáveis de ambiente de produção: ver `.env.example` (`SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CONFIAR_PROXY_HTTPS`, `CRON_TOKEN`).
2. `pip install -r requirements.txt` · `python manage.py migrate` · `python manage.py collectstatic --noinput` · `gunicorn renove.wsgi`.
3. `python manage.py carga_inicial --whatsapp ... --email-avisos ...` e `python manage.py criar_ana --email ...` (entregar à Ana a senha temporária e o **código de recuperação**).
4. Cron externo gratuito chamando `POST /api/interno/rotinas` a cada 5 min; monitor externo em `GET /api/saude` (RNF-07).
5. Backup: ou o backup gerenciado do provedor do banco (preferível em plano gratuito) ou `BACKUP_DIR` + `pg_dump` (rotina `backup_banco`, 03:00, retenção de 7 dias).
   **Teste a restauração e registre** (RNF-16).
