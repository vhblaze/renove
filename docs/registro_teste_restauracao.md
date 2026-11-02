# Registro de testes de restauração (RNF-16)

Um teste por linha da tabela-resumo; acrescente o detalhe de cada um abaixo. Procedimento em
[`guia_backup_restauracao.md`](guia_backup_restauracao.md). O teste que vale para a **entrega** é o de produção
(ou homologação com a mesma configuração), com a pessoa responsável assinando no fim.

| # | Data | Ambiente | Origem do dump | Resultado | Responsável |
|---|---|---|---|---|---|
| 1 | 01/11/2026 | Desenvolvimento (PostgreSQL 16 em contêiner, cliente 16.15) | `pg_dump` do banco local com carga inicial | **APROVADO** (17 tabelas, 99 linhas, 22 migrações, idênticas) | Frente 1 (automatizado) |
| 2 | 02/11/2026 | CI (workflow *Teste de restauração de backup*, PostgreSQL 16 + cliente 16) | banco do serviço do CI com carga inicial e a conta da Ana | **APROVADO** (17 tabelas idênticas; `contas_usuario` 1, `catalogo_servico` 3, 22 migrações; dump de 45 KB) — [execução](https://github.com/vhblaze/renove/actions/runs/41373887526) | Automatizado (CI) |
| 3 |  | Homologação | backup do workflow `backup-diario` | _pendente_ |  |
| 4 |  | **Produção (antes da entrega)** | backup do workflow `backup-diario` | _pendente_ |  |

---

## Modelo de registro detalhado (copie para cada teste manual)

- **Data/hora:**
- **Quem executou:**
- **Ambiente de origem do dump:** (produção / homologação / local) · **Versão do PostgreSQL (servidor / cliente):**
- **Como o dump foi obtido:** (rotina `backup_banco` / artefato do workflow / manual) · **Nome e tamanho do arquivo:**
- **Dump descriptografado com sucesso?** ( ) sim ( ) não ( ) não se aplica
- **Onde foi restaurado:** (banco/servidor) · **Tempo de restauração:**
- **Comando usado:** `python manage.py testar_restauracao` ( ) ou passo a passo manual ( )

| Conferência | Origem | Restaurado | OK? |
|---|---:|---:|:---:|
| `contas_usuario` (linhas) |  |  | ( ) |
| `catalogo_servico` (linhas) |  |  | ( ) |
| `catalogo_planocombo` (linhas) |  |  | ( ) |
| `django_migrations` (linhas) |  |  | ( ) |
| `manage.py migrate --check` sem pendências |  |  | ( ) |
| Login da Ana funciona no banco restaurado |  |  | ( ) |

- **Resultado:** ( ) APROVADO ( ) REPROVADO
- **Problemas encontrados e como foram resolvidos:**
- **Perda de dados estimada num desastre real** (tempo desde o último backup): 
- **Assinatura / responsável:** ____________________  Data: ____/____/2026
