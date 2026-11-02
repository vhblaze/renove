# Checklist final da Frente 1: o que depende de você (e do grupo)

Estado em **02/11/2026**. Tudo o que dava para fazer dentro do repositório está feito e testado; o que sobra exige **contas, dispositivos ou decisões** que só pessoas podem fornecer.
Legenda: ✅ feito e verificado · ⬜ pendente (ação humana) · ⚠️ decisão necessária.

## 1. Pull requests: ordem de integração

| # | PR | Conteúdo | CI |
|---|---|---|---|
| 1 | #1 `ci/f1-revisao-workflow` | CI endurecido (matriz 3.12/3.13, permissões mínimas, Node 24) + teste de concorrência modelo | ✅ |
| 2 | #2 `fix/f1-seguranca` | Revisão de segurança: admin desligado, DRF 3.18.3, limites por IP, no-store, máscara de token | ✅ |
| 3 | #3 `feat/f1-restauracao-backup` | Teste de restauração, backup externo criptografado, guia e registro | ✅ |
| 4 | #4 `docs/f1-readme-setup` | README testado do zero, `PORTA_BANCO` | ✅ |
| 5 | #5 `feat/f1-deploy-homologacao` | Guia de deploy gratuito, `render.yaml`, IP atrás de proxy (**base: #2**) | ✅ |
| 6 | #6 `docs/f1-checklist-final` | Este checklist (**base: #5**) | ✅ |
| 7 | #7 `feat/f2-motor-agenda` | **Frente 2 (motor da agenda)** adiantada: horários livres, reserva sem conflito, ciclo de vida, bloqueios (**base: #6**) | ✅ |

- **Ordem sugerida:** #1 → #2 → #3 → #4 → #5 → #6 → #7. Os PRs #5, #6 e #7 são empilhados: integre na ordem e apague cada branch ao integrar (o GitHub passa a base do seguinte para `main`).
- Simulei a integração de todos na `main`: **sem conflitos**, 172 testes passando em SQLite e **177 em PostgreSQL 16** (1 pulado: o teste exclusivo de banco não-PostgreSQL).
- ⬜ Cada PR precisa de **1 revisor de outra frente** (CONTRIBUTING). O código foi gerado com IA: **quem submeter precisa conseguir explicar cada trecho** (veja a seção "Como defender" em cada PR).
- ⬜ Depois de integrar: conferir se o CI da `main` ficou verde e os workflows *Teste de restauração* e *Auditoria de dependências* rodaram.

> **Frente 2:** o PR #7 entrega o motor da agenda (328 testes em PostgreSQL, concorrência validada por mutação). Quem pegar a Frente 2 no grupo deve **partir dele** e ler [`agenda_contrato.md`](agenda_contrato.md); os endpoints de aprovar/recusar/cancelar/realizado/falta/remarcar ficam para a Frente 4, e o débito de combo para a Frente 5.

## 2. Decisões (⚠️)

| # | Decisão | Quem decide | Contexto |
|---|---|---|---|
| D1 | **Confirmar a stack (Django + PostgreSQL)** na enquete do grupo | Grupo | Foi adotada provisoriamente ([ADR 0001](adr/0001-stack.md)). Se for outra, só a Frente 1 precisa ser refeita: decidir **antes** das outras frentes avançarem |
| D2 | **Banco gratuito em produção** | Grupo + Ana | Neon Free: 100 CU-h/mês. Cron a cada 5 min estoura (~186 CU-h). Recomendado: cron a cada 15 min, 07–21 h (~38 CU-h). Custo zero (RS-02) pode conflitar com disponibilidade total (RNF-07). Veja [guia de deploy, seção 3](guia_deploy_homologacao.md#3-o-risco-do-banco-gratuito-leia-antes-de-decidir) |
| D3 | **Proteção da `main`** | Grupo | Indisponível em repositório privado no plano gratuito ("Upgrade to GitHub Pro or make this repository public"). Opções: manter só a convenção, tornar o repositório público (hoje não há segredos, mas confira antes), ou plano pago |
| D4 | **Guardar dump criptografado de clientes como artefato do GitHub** (7 dias) | Grupo + Ana (LGPD) | Alternativa: só backup do provedor + cópia manual. Veja [guia de backup](guia_backup_restauracao.md) |
| D5 | **Risco aceito R1:** o bloqueio por e-mail permite travar a Ana de propósito (15 min por vez) | Grupo | Exigência da especificação; o limite por IP só encarece o ataque. Plano B: redefinir pelo servidor |
| D6 | **Provedor de e-mail com API HTTPS** (aviso de novo pedido, RF-18, Should) | Grupo | O Render Free bloqueia SMTP. Decidir antes da Sprint 2 |
| D7 | **Expiração "preguiçosa" na Frente 2** | Frente 2 | Com o cron a cada 15 min, `horariosLivres` e a aprovação devem tratar `SOLICITADO` com `expiraEm <= agora` como livre/expirado sem esperar a rotina |
| D8 | **CSP** (`Content-Security-Policy`) | Grupo | Exige mover os scripts inline dos templates para arquivos. PR à parte; não bloqueia o MVP (ver [revisão de segurança](seguranca_revisao_f1.md), R3) |
| D9 | Cronograma real do semestre | Professor | O plano de sprints do documento original usa datas de outubro, algumas já passadas |

## 3. Contas e deploy (P-12: **em nome da Ana**)

Siga o [guia de deploy](guia_deploy_homologacao.md); resumo na ordem certa:

- [ ] Criar as contas com o e-mail da Ana: **Render, Neon, UptimeRobot, cron-job.org** (e dar acesso ao GitHub). ⚠️ Verificar se algum exige cartão
- [ ] Neon: projeto PostgreSQL 16, **compute mínimo 0,25 CU**, copiar a URL (segredo)
- [ ] Render: criar o Blueprint a partir do `render.yaml`, colar `DATABASE_URL`, aguardar o primeiro deploy
- [ ] **Da sua máquina**, apontando para o Neon: `carga_inicial` (com WhatsApp e e-mail da Ana) e `criar_ana`. Entregar a senha temporária e o **código de recuperação** à Ana por canal seguro
- [ ] `GET /api/interno/ip` → conferir `requisicao_segura: true` e ajustar `PROXIES_CONFIAVEIS` até `ip_considerado` ser o seu IP **(obrigatório antes de abrir o site: senão o limite de 20 pedidos/h vira do site inteiro)**
- [ ] UptimeRobot: monitor em `/api/saude` a cada 5 min, alerta por e-mail
- [ ] cron-job.org: `POST /api/interno/rotinas` com `X-Cron-Token`, a cada 15 min, das 07:00 às 20:59 (⚠️ confirmar fuso)
- [ ] Subir `HSTS_SEGUNDOS` para 31536000 depois de validar o HTTPS
- [ ] Neon: conferir consumo de CU-h após 3 dias (projeção < 100/mês)
- [ ] Teste do RNF-07: primeira requisição após inatividade em < 5 s com o monitor ativo
- [ ] Credenciais, manual de **uma página** e README técnico entregues à Ana (RS-06: sem suporte após o semestre)

## 4. Backup e restauração (RNF-16)

- ✅ Teste automatizado de restauração: aprovado localmente e no CI (17 tabelas idênticas), registrado em [`registro_teste_restauracao.md`](registro_teste_restauracao.md)
- ⬜ GitHub: criar os segredos `DATABASE_URL_PRODUCAO` e `BACKUP_PASSPHRASE` (**guardar a senha também fora do GitHub**) e a variável `PG_MAJOR` se não for 16 (decisão D4)
- ⬜ Rodar o workflow *Backup diário (externo)* uma vez à mão e **restaurar o artefato** pelo passo a passo manual (o caminho "com segredos" do workflow **ainda não foi executado**)
- ⬜ Preencher as linhas 3 (homologação) e 4 (produção) do registro, com assinatura, **antes da entrega**
- ⬜ Conferir no Neon a janela de restauração do plano (a documentação diz 6 h no Free)

## 5. Testes que só uma pessoa com o dispositivo faz

Nada abaixo foi executado em navegador ou celular: **só verifiquei as páginas por requisições HTTP e a sintaxe do JavaScript**.

### 5.1 Celular de 360 px (RNF-03, CT-36): telas T06 Login, Trocar senha, Recuperar senha, T14 Configuração
Em um celular real (ou Chrome DevTools em 360 px):
- [ ] Sem rolagem horizontal
- [ ] Texto ≥ 16 px; alvos de toque ≥ 44 px
- [ ] Login com senha errada mostra mensagem (com texto e ícone, não só cor)
- [ ] Primeiro acesso: senha temporária → troca obrigatória → painel
- [ ] Recuperação: novo código aparece uma vez e fica legível/selecionável
- [ ] T14: adicionar/remover período de funcionamento (inclusive 2 períodos no mesmo dia), salvar parâmetros, criar/editar/desativar serviço e plano, WhatsApp digitado como `(34) 99999-0000`
- [ ] T14: tentar fechar o sábado às 18:00 com um agendamento às 19:00 → só testável quando a Frente 2 registrar o gancho (CT-32 já está coberto por teste automatizado)

### 5.2 Navegadores (RNF-13, duas últimas versões de cada) — registre as versões testadas

| Navegador | Versão | Login | T14 | Recuperação | Resultado |
|---|---|:---:|:---:|:---:|---|
| Chrome (Android) |  | ☐ | ☐ | ☐ |  |
| Chrome (desktop) |  | ☐ | ☐ | ☐ |  |
| Safari (iOS) |  | ☐ | ☐ | ☐ |  |
| Firefox |  | ☐ | ☐ | ☐ |  |
| Edge |  | ☐ | ☐ | ☐ |  |

## 6. GitHub (validação do CI e ajustes de repositório)

- ✅ CI rodou no GitHub: PostgreSQL 16 real, Python 3.12 e 3.13, lint, migrações em dia, `check --deploy`, testes (incluindo 2 de concorrência e a restauração real)
- ✅ `pip-audit` rodou: sem vulnerabilidades conhecidas nas dependências de produção
- ⬜ *Settings > Code security*: ligar **alertas do Dependabot** e **secret scanning**, se o plano permitir (⚠️ não consegui verificar o estado: a API devolveu vazio)
- ⬜ Criar as **labels** (CONTRIBUTING) e abrir as **issues** do Sprint 1 com os IDs da especificação
- ⬜ Conferir se o Dependabot abriu PRs na primeira semana e quem os revisa

## 7. Status da Frente 1 contra a especificação

| Item (documento de divisão) | Situação | Evidência |
|---|---|---|
| Repositório, CI, convenção de PR | ✅ | PRs #1 a #5, CI verde |
| Banco, migrações, carga inicial | ✅ | `carga_inicial`; testes |
| Conta da Ana por comando + troca obrigatória + código de recuperação | ✅ | `criar_ana`; testes |
| Relógio injetável; testes com banco real | ✅ | `core/relogio.py`; CI em PostgreSQL |
| Rate limit 20 pedidos/h/IP; cabeçalhos; cookies | ✅ | testes + simulação de produção em Linux |
| RF-08 login (5 falhas/15 min, 8 h, recuperação) | ✅ | CT-35 |
| RF-23 serviços e planos; RF-28 configuração (CT-32) | ✅ | testes; **gancho da Frente 2 pendente** |
| T06 e T14 | ✅ código / ⬜ teste em dispositivo | seção 5 |
| Rotinas agendadas (infra) | ✅ | `core/agendador.py`; **as rotinas de negócio são das Frentes 2, 5 e 6** |
| Backup diário + teste de restauração (RNF-16) | ✅ código / ⬜ produção | seção 4 |
| README ≤ 30 min (RNF-14) | ✅ | do zero em ~60 s com cache; ~10 min estimados em máquina nova |
| Deploy em homologação com HTTPS (RNF-12), monitor (RNF-07) | ⬜ | guia pronto; depende das contas (seção 3) |
| Contas em nome da Ana (P-12) | ⬜ | seção 3 |

## 8. O que **não** foi verificado (para ninguém assumir que foi)

- Deploy real em qualquer hospedagem; `render.yaml` não foi validado pelo Render
- Se o Render envia `X-Forwarded-Proto` e qual é a posição do IP do cliente em `X-Forwarded-For`
- Consumo real de CU-horas no Neon (a estimativa é minha)
- Execução do workflow `backup-diario` com segredos
- Qualquer tela em navegador ou celular; macOS e Linux (só Windows e contêineres Linux)
- Termos de uso: manter o Render acordado com monitor; uso comercial dos planos gratuitos
