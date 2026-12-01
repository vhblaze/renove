# Frente 1 — Fundação, acesso e configuração

**Dono:** _a definir_ · **Papel sugerido:** líder técnico / DevOps
**Leia antes:** `00_visao_geral.md` · **Seções do documento original:** 3.4, 5.1, 12, 13, 16

## Status da entrega (atualizado em 02/11/2026)

**Feito e testado** (177 testes em PostgreSQL 16, CI verde): esqueleto Django/DRF, migrações, carga inicial, conta da Ana por comando
(senha temporária + código de recuperação), login com bloqueio (5 falhas/15 min), sessão de 8 h, troca obrigatória de senha, recuperação por código,
serviços e planos (API), configuração e funcionamento (API) com gancho para agendamentos afetados, relógio injetável, formatos pt-BR,
limites por IP, agendador de rotinas (+ endpoint para cron), backup e **teste de restauração**, revisão de segurança, README testado do zero,
guia de deploy gratuito, CI, telas T06 e T14.

**Pendente (depende de contas, dispositivos e decisões):** tudo está em [`../checklist_final_frente1.md`](../checklist_final_frente1.md):
deploy em homologação/produção, monitor e cron, teste em celular de 360 px e nos navegadores do RNF-13, backup externo com segredos, decisões D1 a D9.

Guias: [técnico](../guia_base_tecnica.md) · [deploy](../guia_deploy_homologacao.md) · [backup](../guia_backup_restauracao.md) · [segurança](../seguranca_revisao_f1.md).

## Objetivo

Deixar todo mundo desbloqueado: repositório, CI, deploy, banco com migrações e carga inicial, autenticação da Ana, tela de configuração e cadastro de serviços e planos. É a base sobre a qual as outras 5 frentes trabalham.

## Entregas

### Sprint 0 (até o Sprint Planning)
- Repositório, estrutura de pastas, convenção de branches e PR, **CI rodando testes**.
- **Deploy de "olá mundo"** em homologação, em plano gratuito, com HTTPS.
- Banco relacional com **migrações versionadas** e **carga inicial**: serviços, planos, funcionamento e parâmetros (tabelas na seção 8 do `00_visao_geral.md`).
- **Conta da Ana criada por comando de implantação** (nunca senha fixa no código), com troca obrigatória de senha no primeiro acesso e geração do **código de recuperação** (D-11).
- **Relógio injetável** (`agora()` por fuso configurado) para todos usarem nos testes de prazo/expiração/vencimento.
- Infra de **testes com banco real em contêiner** (não usar banco em memória para testar concorrência — seção 15.1).
- Módulo de **configuração** (leitura dos parâmetros 5.1) acessível pelas demais frentes.
- Middleware de **rate limit**: 20 pedidos/hora por IP nas rotas públicas (RNF-09), em apoio à Frente 3.
- Cabeçalho de segurança: HTTPS, CSRF, cookie `HttpOnly; Secure; SameSite=Lax`.

### Sprint 1
- **RF-08 / UC06 — Login da Ana:** e-mail e senha, sair, **5 falhas em 15 min ⇒ espera de 15 min**, sessão expira após **8 h sem uso**, recuperação por código (D-11). Senha com bcrypt ou Argon2. Mensagem de erro genérica (CT-35).
- **RF-23 / UC13 — Manter serviços e planos:** serviços (nome, duração, preço, aceita combo) e planos (sessões, validade, preço). **Desativar** tira do site e preserva histórico. Alterações valem só para o futuro (RN-21, RN-03).
- **RF-28 / UC17 — Configurar funcionamento e parâmetros:** períodos por dia da semana + parâmetros da seção 5.1. **Recusar** mudança que deixe agendamentos futuros fora do horário e **listar os afetados** (CT-32) — usa consulta de agendamentos futuros da Frente 2.
- **US-11** (veja critérios abaixo). Telas **T06 (Login)** e **T14 (Configuração)**.

### Sprint 2 / Buffer
- Backup diário com retenção de 7 dias e **teste de restauração** registrado (RNF-16).
- Monitor externo gratuito a cada 5 min para evitar hibernação do plano gratuito (RNF-07: site disponível 07:00–21:00; primeira requisição ≤ 5 s).
- Rotinas agendadas rodando (expirar a cada 5 min, vencer combos 00:10, retenção mensal, backup) — a infraestrutura de agendador é desta frente; a lógica de cada rotina é das frentes 2, 5 e 6.
- README com setup local em ≤ 30 min (RNF-14).
- Contas de produção em **nome da Ana** (P-12): hospedagem, banco, e-mail transacional, domínio (se houver), monitor. Entrega de credenciais.

## US-11 — Configurar serviços, planos e funcionamento (Must, 5 pts)

*Como Ana, quero ajustar preços, planos e horários, para que o site mostre a realidade do meu negócio.*

- **Dado** que mudo o preço da Drenagem para R$ 100, **quando** salvo, **então** novos agendamentos e vendas usam R$ 100 e os anteriores mantêm R$ 90.
- **Dado** agendamentos às 19:00 de sábado, **quando** tento mudar o fechamento de sábado para 18:00, **então** o sistema recusa e lista os afetados.
- **Dado** que mudo a validade do Combo Mensal para 90 dias, **quando** vendo um novo combo, **então** ele vale 90 dias, e os já vendidos mantêm a validade original.

> Se a velocidade do Sprint 1 ficar abaixo de 40 pontos, esta história pode ir para o Sprint 2 (valores iniciais ficam só na carga do banco).

## Regras de negócio desta frente

- **RN-03** nome, duração e preço do serviço são **copiados** para o agendamento — mudanças no catálogo não afetam o que já existe.
- **RN-21** alterações de preços/validades valem só para novas vendas e agendamentos.
- **RN-02** (validação ao mudar funcionamento) e **RN-27** (hora oficial do servidor).
- **Parâmetros nunca alteram em silêncio** agendamentos ou combos existentes (seção 5.1).

## Requisitos não funcionais sob sua responsabilidade

| ID | Resumo |
|---|---|
| RNF-07 | Disponibilidade 07:00–21:00; 1ª requisição ≤ 5 s |
| RNF-08 | Segurança do login (bcrypt/Argon2, HTTPS, cookie, 5 tentativas/15 min, CSRF, sem segredo no repo) |
| RNF-09 | Token ≥ 128 bits (suporte), 20 pedidos/h por IP |
| RNF-12 | Custo R$ 0; contas em nome da Ana |
| RNF-13 | Chrome (Android/desktop), Safari iOS, Firefox, Edge — duas últimas versões |
| RNF-14 | README, migrações versionadas, CI |
| RNF-16 | Backup diário, restauração testada |
| RNF-18 | Formatos pt-BR (utilitários de formatação compartilhados) |

## API (seção 13.2)

| Método e rota | Uso |
|---|---|
| `POST /api/auth/login` · `logout` · `recuperacao` | RF-08 — 200, 401, 429 |
| `GET/PUT /api/configuracao` | RF-28 — 200, 409 (agendamentos afetados) |
| `GET/POST/PUT /api/servicos` · `/planos` | RF-23 — 200 |

## Testes de aceitação relacionados

CT-31 (mudar preço mantém preço copiado), CT-32 (fechamento de sábado com agendamentos), CT-35 (6 tentativas de login erradas), CT-36 (360 px, em conjunto com as demais frentes).

## Dependências

- **Fornece para todos:** ambiente, banco, CI, relógio injetável, configuração, autenticação da Ana.
- **Depende de:** Frente 2 (consulta de agendamentos futuros para validar mudança de funcionamento).

## Armadilhas

- Senha inicial da Ana fixa no código ⇒ usar comando de implantação + troca obrigatória.
- Plano gratuito que "dorme" ou expira ⇒ conferir limites do banco gratuito antes de escolher (tamanho, expiração, pausa por inatividade).
- Segredos no repositório ⇒ variáveis de ambiente; revisar antes de cada merge.

## Perguntas pendentes que impactam esta frente

Q-08 (e-mail para avisos / feed `.ics`), Q-12 (nome, logotipo, cores, domínio), WhatsApp da Ana (para os botões `wa.me`).
