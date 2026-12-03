# Deploy em homologação, gratuito, com HTTPS e monitor (RNF-12, RNF-07)

Limites conferidos em **02/11/2026** nas páginas oficiais citadas. Planos gratuitos mudam: **reconfira antes de criar as contas**.
Itens que não consegui verificar estão marcados com ⚠️.

## 1. Resumo

| Peça | Serviço (plano gratuito) | Papel |
|---|---|---|
| Aplicação web | **Render** (Web Service Free) | Roda o Django com HTTPS automático |
| Banco | **Neon** (Postgres Free) | PostgreSQL 16+; o Postgres gratuito do Render **expira em 30 dias** |
| Monitor (RNF-07) | **UptimeRobot** (Free) | Bate em `/api/saude` a cada 5 min: alerta se cair e impede a hibernação |
| Rotinas agendadas | **cron-job.org** (gratuito) | Chama `POST /api/interno/rotinas` (expirar pedidos, vencer combos...) |
| Backup | Workflow `backup-diario` do GitHub | Veja [`guia_backup_restauracao.md`](guia_backup_restauracao.md) |

Custo: R$ 0. **Atenção:** o gargalo é o banco (seção 3). Para **produção** com a Ana, releia a seção 3 antes de prometer "sempre no ar e de graça".

## 2. Limites oficiais conferidos

| Serviço | Limite | Fonte |
|---|---|---|
| Render Free (web) | Hiberna após **15 min** sem tráfego; acordar leva **~1 min** | [Render: Deploy for Free](https://render.com/docs/free) |
| Render Free (web) | **750 horas/mês** por workspace (um serviço 24/7 usa ~744); estourou, suspende até o mês seguinte | idem |
| Render Free (web) | Sem disco persistente (arquivos somem a cada deploy/reinício); **sem shell/SSH**; saída nas portas **25, 465 e 587 bloqueada**; pode reiniciar a qualquer momento; 0,1 CPU e 512 MB | idem; CPU/RAM: [Blueprint spec](https://render.com/docs/blueprint-spec) |
| Render Free (web) | TLS gerenciado gratuito; HTTP é redirecionado para HTTPS; o balanceador termina o SSL e repassa por HTTP | [Render: Web Services](https://render.com/docs/web-services) |
| Render (qualquer) | **Pre-deploy command só em serviços pagos** → migrações vão no *build* | [Render: Deploys](https://render.com/docs/deploys) |
| Render Free (Postgres) | 1 GB, **expira 30 dias após a criação** (14 dias de carência), sem backups | [Render: Deploy for Free](https://render.com/docs/free) |
| Render | Python padrão de serviços novos é **3.14.8**; fixe a versão com `.python-version` na raiz | [Render: Python version](https://render.com/docs/python-version) |
| Neon Free | **1 GB** por projeto; **100 CU-horas/mês** por projeto; computação até 2 CU | [Neon: Plans](https://neon.com/docs/introduction/plans) |
| Neon Free | Suspende após **5 min** sem atividade e **não dá para desligar**; reativa em centenas de ms | [Neon: Scale to zero](https://neon.com/docs/introduction/scale-to-zero) |
| Neon Free | Restauração de histórico de **6 h**; 5 GB de saída de dados/mês | [Neon: Plans](https://neon.com/docs/introduction/plans) |
| Neon | Menor compute: **0,25 CU (1 GB RAM)**; "computes maiores consomem mais horas" | [Neon: Computes](https://neon.com/docs/manage/computes) |
| UptimeRobot Free | **50 monitores**, intervalo de **5 min**, retenção de 3 meses; página diz "bom para projetos pessoais **e comerciais**" | [UptimeRobot: Pricing](https://uptimerobot.com/pricing/) |
| cron-job.org | Gratuito (mantido por doações), execuções de até **1 por minuto**, permite escolher método, cabeçalhos e corpo, avisa quando o job falha | [cron-job.org](https://cron-job.org/en/) |

⚠️ **Não verificado:** se o Render/Neon/UptimeRobot exigem cartão no cadastro; se o fuso horário do cron-job.org é configurável por job; se o Render envia `X-Forwarded-Proto` (a documentação não diz; por isso o endpoint de diagnóstico da seção 6); se manter o serviço acordado com monitor é aceito pelos termos do Render; a **região** mais próxima do Brasil de cada serviço; limite de tempo por requisição do cron-job.org.

## 3. O risco do banco gratuito (leia antes de decidir)

O Neon cobra **horas de computação ativa**: 100 CU-h/mês grátis. O menor compute é 0,25 CU. Ele só dorme depois de **5 min sem atividade**.

| Quem fala com o banco | Compute ativo por mês (estimativa) | CU-h a 0,25 CU |
|---|---:|---:|
| Cron a cada **5 min**, 24 h | ~744 h (nunca dorme) | **~186 ✗ (estoura)** |
| Cron a cada 5 min, só 07–21 h | ~434 h | **~108 ✗** |
| Cron a cada **10 min**, 07–21 h | ~240 h | ~60 ✓ |
| Cron a cada **15 min**, 07–21 h | ~150 h | ~38 ✓ |

(Contas minhas, a partir dos limites oficiais: ativo ≈ janela × (5 min + intervalo)/intervalo. Somam-se as visitas reais.) Se o compute mínimo do projeto for maior que 0,25 CU, os números sobem proporcionalmente: **no console do Neon, deixe o autoscaling com mínimo de 0,25 CU** e acompanhe o consumo na primeira semana.

Por isso:
- `GET /api/saude` **não consulta o banco** (use `?banco=1` só em checagem manual): o monitor de 5 em 5 min mantém o Render acordado **sem** acordar o Neon.
- O cron das rotinas roda **a cada 15 min, das 07:00 às 21:00** (RNF-07: site disponível nesse horário). A especificação sugere 5 min para expirar pedidos (RF-15): com 15 min, um pedido vencido pode ocupar o horário por até 15 min a mais. **Mitigação para a Frente 2:** `horariosLivres` e a aprovação já devem tratar `SOLICITADO` com `expiraEm <= agora` como livre/expirado, sem esperar a rotina (RN-07 diz que a expiração vale quando `agora ≥ expiraEm`).
- ⚠️ Conexões abertas e `conn_max_age=60` do Django podem contar como atividade (a documentação do Neon não diz o que conta). Se o consumo ficar alto, reduza `conn_max_age`.

**Se o consumo estourar ou o grupo/Ana quiser disponibilidade total:** o RS-02 (custo zero) e o RNF-07 (sempre disponível) podem conflitar. Alternativas, em ordem de custo: (1) cron a cada 30 min; (2) outro Postgres gratuito sem suspensão (⚠️ não pesquisei); (3) um plano pago mínimo. É decisão do grupo com a Ana; registre no ADR.

## 4. Passo a passo

### 4.1 Contas (P-12: em nome da Ana)
Crie com **o e-mail da Ana** (ou um e-mail do negócio que ela controle): GitHub (já existe o repositório; dê acesso), Render, Neon, UptimeRobot, cron-job.org. Anote as credenciais num gerenciador de senhas e entregue a ela. O projeto acadêmico fica sem suporte depois da entrega (RS-06): deixe isso claro.

### 4.2 Banco no Neon
1. Novo projeto, versão do PostgreSQL **16** (ou a mais próxima de 16; guarde a versão para o backup, `PG_MAJOR`).
2. Em *Compute*, autoscaling com **mínimo 0,25 CU**.
3. Copie a *connection string* (formato `postgres://usuario:senha@host/banco?sslmode=require`). Ela é um **segredo**.

### 4.3 Preparar o banco (o plano gratuito do Render não tem shell)
Rode **da sua máquina**, apontando para o Neon só nesses comandos (não grave a URL no `.env`):

```bash
cd src
# Git Bash / Linux / macOS
DEBUG=1 DATABASE_URL='cole-a-url-do-neon' python manage.py carga_inicial --whatsapp "(34) 99999-0000" --email-avisos ana@exemplo.com
DEBUG=1 DATABASE_URL='cole-a-url-do-neon' python manage.py criar_ana --email ana@exemplo.com
```
```powershell
# PowerShell
$env:DEBUG="1"; $env:DATABASE_URL="cole-a-url-do-neon"
python manage.py carga_inicial --whatsapp "(34) 99999-0000" --email-avisos ana@exemplo.com
python manage.py criar_ana --email ana@exemplo.com
Remove-Item Env:DATABASE_URL
```
**Dados fictícios para testar (só homologação):** depois da carga, rode também
`python manage.py dados_demo --sim-sao-dados-ficticios` (mesma `DATABASE_URL`). Ele cria 8 clientes fictícias, combos, vendas,
atendimentos passados e futuros, 2 pedidos aguardando aprovação e despesas, e mostra o link da Minha área de uma delas.
Ele se recusa a rodar se houver clientes reais no banco. **Não rode na produção da Ana.**

> **Atalho (recomendado):** o build do Render executa `src/preparar_banco.sh`, que roda `migrate` e `carga_inicial` sozinho. Com `DADOS_DEMO=1` ele também carrega os dados fictícios, e com `ANA_EMAIL` definido cria a conta da Ana (senha temporária e código de recuperação aparecem uma vez no log do build). Com `ANA_EMAIL` **e** `ANA_SENHA`, a senha passa a ser a de `ANA_SENHA` (mínimo de 10 caracteres), inclusive se a conta já existir: é o jeito de redefinir a senha sem terminal. Depois do primeiro acesso, apague `ANA_SENHA` do painel. Os comandos manuais abaixo só são necessários para informar WhatsApp e e-mail de avisos, que também podem ser preenchidos depois na tela Configuração.

O `migrate` já roda no build do Render, então **faça este passo depois do primeiro deploy** (ou rode `migrate` antes, igual). O `criar_ana` mostra a **senha temporária** e o **código de recuperação**: entregue à Ana por canal seguro e peça para ela trocar a senha no primeiro acesso.

### 4.4 Aplicação no Render
1. *New > Blueprint* e escolha o repositório (o Render pede autorização do GitHub para repositórios privados).
2. Ele lê o [`render.yaml`](../render.yaml): serviço `renove`, plano `free`, build com `collectstatic` e `migrate`, `gunicorn` com 1 worker e 2 threads, `healthCheckPath=/api/saude`, deploy só depois que o CI passar.
3. Quando pedir, preencha `DATABASE_URL` com a URL do Neon. `SECRET_KEY` e `CRON_TOKEN` são gerados pelo Render.
4. O Python vem do `.python-version` (3.13), que é o testado no CI (o padrão do Render hoje é 3.14.8).
5. O `RENDER_EXTERNAL_HOSTNAME` do Render é aceito automaticamente em `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`. Domínio próprio: acrescente em `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`.
6. Primeiro deploy leva alguns minutos. Abra `https://<seu-servico>.onrender.com/entrar/`.

### 4.5 Conferir HTTPS e IP (obrigatório antes de abrir o site)
Pegue o `CRON_TOKEN` no painel do Render (*Environment*) e rode **da sua máquina**:

```bash
curl -s https://SEU-SERVICO.onrender.com/api/interno/ip -H "X-Cron-Token: SEU_TOKEN"
```
Veja a resposta e compare com o **seu IP público** (pesquise "qual meu ip"):
- `requisicao_segura` deve ser **true**. Se for `false`, o Django não reconhece o HTTPS (o site entraria em laço de redirecionamento): confirme `CONFIAR_PROXY_HTTPS=1` e se `x_forwarded_proto` veio `https`; se o cabeçalho for outro, avise o grupo.
- Em `x_forwarded_for`, ache o **seu IP** e conte em que posição ele está **contando do fim**. Essa posição é o `PROXIES_CONFIAVEIS` (último = 1, penúltimo = 2...). `ip_considerado` precisa ser o seu IP; se não for, ajuste a variável no Render e repita.
- Sem esse ajuste, o limite de 20 pedidos/hora por IP vira um limite do **site inteiro** (todos veriam o mesmo IP do proxy).

### 4.6 Monitor (UptimeRobot) — RNF-07
1. *Add New Monitor* → tipo **HTTP(s)**, URL `https://SEU-SERVICO.onrender.com/api/saude`, intervalo **5 min** (o mínimo do plano gratuito).
2. Alerta por e-mail para a Ana e para o grupo.
3. A cada 5 min o serviço nunca passa dos 15 min de inatividade: não hiberna e o "primeiro acesso em até 5 s" do RNF-07 vale. Um serviço 24/7 usa ~744 das 750 horas/mês: **não crie outro serviço gratuito no mesmo workspace**.

### 4.7 Rotinas (cron-job.org)
1. Novo *cronjob*: URL `https://SEU-SERVICO.onrender.com/api/interno/rotinas`, método **POST**, cabeçalho `X-Cron-Token: SEU_TOKEN`.
2. Agenda: **a cada 15 minutos, das 07:00 às 20:59**, no fuso `America/Sao_Paulo` (⚠️ confirme que o fuso é configurável por job; senão converta para UTC).
3. Ative o aviso de falha. Resposta esperada: 200 com a lista de rotinas (`expirar pedidos`, `vencer combos`... conforme as frentes forem entregando).
4. Os limites do sistema aceitam até 60 chamadas/hora por IP nessa rota.

### 4.8 Conferir tudo
- [ ] `https://.../entrar/` abre com cadeado; `http://` redireciona para `https://`.
- [ ] Login da Ana com a senha temporária pede a troca.
- [ ] `/api/interno/ip` com `requisicao_segura: true` e `ip_considerado` correto.
- [ ] UptimeRobot verde por 24 h; o serviço não hibernou.
- [ ] **Teste de primeira requisição (RNF-07):** com o monitor pausado por 20 min, `curl -o /dev/null -s -w "%{time_total}s\n" https://.../api/saude` (a requisição que acorda o serviço leva ~1 min no plano gratuito; com o monitor ativo, o tempo deve ser < 5 s).
- [ ] Console do Neon: consumo de CU-h depois de 3 dias, projetado para 30 dias < 100.
- [ ] Teste de restauração com o backup externo (guia de backup) registrado.

## 5. Limitações do plano gratuito que afetam o sistema

- **E-mail (RF-18, Should):** o Render Free **bloqueia SMTP** (portas 25, 465, 587). O aviso de novo pedido precisa de um provedor com **API por HTTPS** (⚠️ não pesquisei qual tem plano gratuito); isso deve ser decidido antes da Sprint 2.
- **Arquivos locais:** somem a cada deploy/reinício. Nada de upload ou backup em disco do servidor.
- **Reinícios:** "o Render pode reiniciar um serviço gratuito a qualquer momento": as rotinas são idempotentes e recuperam atraso (já é assim).
- **Memória (512 MB):** o Argon2 do Django usa ~100 MiB por verificação de senha; por isso `--threads 2` e o limite por IP no login.
- **Log de acesso:** deixe desligado: a URL da Minha área contém o token da cliente (RNF-09). O log do Django já mascara `/area/<token>`.

## 6. Voltar atrás e atualizar

- Deploy automático acontece ao integrar na `main`, **depois** do CI passar (`autoDeployTrigger: checksPass`).
- Para voltar uma versão: ⚠️ não verifiquei o procedimento atual de rollback do Render (procure em *Deploys* no painel). Qualquer rollback de código **não desfaz migrações** já aplicadas no banco: faça backup antes de migrações destrutivas (guia de backup).
- Mudou uma variável de ambiente: o Render reinicia o serviço.
