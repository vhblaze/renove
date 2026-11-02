# Backup e restauração (RNF-16)

Meta: **backup diário com retenção de 7 dias** e **restauração testada e registrada** antes da entrega.

## 1. Quatro camadas (use as que a hospedagem permitir)

| Camada | O que é | Quando usar |
|---|---|---|
| A. Backup do provedor do banco | Histórico/snapshots do próprio serviço | Sempre que existir, mas confira o prazo: no Neon gratuito a janela de restauração é de **6 horas** ([plans](https://neon.com/docs/introduction/plans)), pouco para "7 dias" |
| B. Rotina `backup_banco` (03:00) | `pg_dump` para `BACKUP_DIR`, apaga o que passa de 7 dias | Servidor próprio ou disco persistente. **No Render gratuito não serve**: o disco é apagado a cada deploy/reinício e não aceita disco persistente ([Render Free](https://render.com/docs/free)) |
| C. Workflow `backup-diario` (GitHub) | `pg_dump` feito de fora, **criptografado** e guardado como artefato por 7 dias | Recomendado em plano gratuito. Fica desligado até configurar os segredos |
| D. Cópia manual antes de mudanças arriscadas | Comando da seção 3 | Antes de migração grande ou da carga real de clientes |

> **LGPD:** o dump tem nome, celular e e-mail das clientes. Por isso a camada C criptografa (AES-256) antes de guardar e o repositório precisa continuar **privado**. Guarde a `BACKUP_PASSPHRASE` também fora do GitHub (gerenciador de senhas da Ana): sem ela o backup é inútil. Decisão do grupo/Ana: aceitar guardar dados de clientes (criptografados) em artefatos do GitHub, ou preferir só as camadas A e D.

## 2. Teste automatizado de restauração

```bash
cd src
python manage.py testar_restauracao                 # usa o banco do DATABASE_URL, só LÊ
python manage.py testar_restauracao --relatorio r.md  # também grava o resultado em Markdown
```

O que ele faz: dump do banco atual → cria um banco temporário → `pg_restore` nele → compara **linhas por tabela** e **migrações aplicadas** → apaga o temporário. Termina com erro se algo diferir.

Pré-requisitos (o comando explica se faltar):
- Banco PostgreSQL e usuário com permissão de `CREATE DATABASE`.
- `pg_dump` e `pg_restore` no PATH **com a mesma versão major do servidor**. Um cliente 17 grava `SET transaction_timeout`, que um servidor 16 recusa ao restaurar (isso apareceu de verdade nos nossos testes). Ubuntu: `sudo apt install postgresql-client-16`. Sem cliente instalado, rode dentro de um contêiner: `docker run --rm -it --entrypoint bash -v "$PWD:/repo" postgres:16` e instale o Python lá.
- Rode em horário calmo se for em produção: escrita no meio do teste vira diferença que não é falha do backup.

**O CI já faz isso toda semana** (workflow *Teste de restauração de backup*): cria banco com dados, restaura e publica o relatório no resumo da execução. Em PRs que mexem no backup ele roda também.

## 3. Passo a passo manual (o que fazer num desastre de verdade)

1. **Parar a escrita** (colocar o site em manutenção ou parar o serviço) para o backup restaurado não ficar defasado.
2. **Obter o dump**: se veio do workflow `backup-diario`, baixe o artefato (aba *Actions* > execução > *Artifacts*) e descriptografe:
   ```bash
   openssl enc -d -aes-256-cbc -pbkdf2 -in renove.dump.enc -out renove.dump -pass pass:'SUA_PASSPHRASE'
   ```
3. **Criar um banco vazio** no destino (mesma versão major do PostgreSQL):
   ```bash
   createdb -h HOST -U USUARIO renove_restaurado
   ```
4. **Restaurar**:
   ```bash
   pg_restore --no-owner --exit-on-error -h HOST -U USUARIO -d renove_restaurado renove.dump
   ```
5. **Conferir** antes de apontar o sistema para ele:
   ```bash
   psql -h HOST -U USUARIO -d renove_restaurado -c "SELECT count(*) FROM contas_usuario" \
        -c "SELECT count(*) FROM catalogo_servico" -c "SELECT count(*) FROM django_migrations"
   ```
   Em seguida `python manage.py migrate --check` (com `DATABASE_URL` apontando para o banco restaurado) deve confirmar que não há migração pendente.
6. **Apontar** o `DATABASE_URL` do serviço para o banco restaurado, subir e testar login da Ana, `/api/saude` e a agenda.
7. **Registrar** o ocorrido (data, causa, dump usado, perda de dados estimada = tempo desde o último backup).

### Exercício com o `docker-compose.yml` local (para treinar sem risco)
```bash
docker compose up -d db
docker compose exec -T db pg_dump -U renove --format=custom --no-owner --file=/tmp/renove.dump renove
docker compose cp db:/tmp/renove.dump ./renove.dump          # o dump agora está na sua máquina
docker compose cp ./renove.dump db:/tmp/restaurar.dump
docker compose exec -T db createdb -U renove renove_restaurado
docker compose exec -T db pg_restore -U renove --no-owner --exit-on-error -d renove_restaurado /tmp/restaurar.dump
docker compose exec -T db psql -U renove -d renove_restaurado -c "SELECT count(*) FROM django_migrations"
docker compose exec -T db dropdb -U renove renove_restaurado   # limpeza
```
- O cliente roda **dentro** do contêiner, então a versão já é a do servidor.
- **Não use `> renove.dump`** no PowerShell: o redirecionamento do Windows PowerShell 5.1 regrava a saída em UTF-16 e **corrompe o dump binário**. Por isso o exemplo usa `--file` + `docker compose cp`.
- No Git Bash do Windows, caminhos como `/tmp/...` são convertidos para caminhos do Windows; se der erro "could not open output file", rode com `MSYS_NO_PATHCONV=1` na frente.
- Testado em 01/11/2026 com `postgres:16`.

## 4. Backup externo diário (workflow `backup-diario`)

1. No GitHub: *Settings > Secrets and variables > Actions*.
2. Criar o segredo `DATABASE_URL_PRODUCAO` (URL do banco; se o provedor permitir, use um usuário **somente leitura**).
3. Criar o segredo `BACKUP_PASSPHRASE` (por exemplo `openssl rand -base64 32`) e **guardar uma cópia fora do GitHub**.
4. Se o servidor de produção não for PostgreSQL 16, criar a variável `PG_MAJOR` com a versão certa.
5. Rodar manualmente uma vez (*Actions > Backup diário (externo) > Run workflow*), conferir que gerou o artefato e **fazer o teste de restauração da seção 3 com ele**. Só depois disso o backup conta como testado.

## 5. Registro obrigatório

Preencha [`registro_teste_restauracao.md`](registro_teste_restauracao.md) a cada teste (inclusive o de antes da entrega).
