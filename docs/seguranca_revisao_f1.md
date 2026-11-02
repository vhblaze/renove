# Revisão de segurança da Frente 1 (RNF-08, RNF-09, RNF-10)

Revisão feita sobre o código da base em 02/11/2026. Verificação "Revisão de código e configuração" do RNF-08.
Cada achado foi **provado** (execução ou consulta), não só lido; os que viraram teste de regressão estão em `src/tests/test_seguranca.py`.

## Confirmado como correto (e protegido por teste)

| Requisito | Situação |
|---|---|
| Senha com Argon2 (RNF-08) | Argon2 é o primeiro hasher; o código de recuperação também usa hash |
| Cookie HttpOnly, Secure, SameSite=Lax | Sessão e CSRF; verificado em modo produção (`test_producao_tem_admin_desligado_e_cookies_seguros`) |
| CSRF | Login e recuperação exigem token (403 sem ele); demais rotas via `SessionAuthentication` |
| Mensagem de login genérica (CT-35) | Mesma resposta para senha errada e e-mail inexistente; o bloqueio vale também para e-mails inexistentes |
| Nega por padrão | Toda rota `/api/` exige a Ana; só 4 respondem a anônimo, todas intencionais |
| Sessão após recuperar a senha | Todas as outras sessões abertas são derrubadas |
| Sem segredos no repositório | Varredura de padrões de chaves/tokens sem achados; `.env.example` só com valores fictícios |
| XSS | Front monta o DOM com `textContent`; templates com autoescape |

## Achados e correções

| # | Sev. | Achado | Correção | Teste |
|---|---|---|---|---|
| H1 | Alta | `/admin/login/` é um segundo login **sem o bloqueio de 5 falhas**: 12 senhas erradas e a certa ainda entrou | Admin só existe com `ADMIN_HABILITADO` (padrão = `DEBUG`) | `test_admin_fica_desligado_quando_nao_habilitado` |
| H2 | Alta | DRF 3.16.1 com 5 vulnerabilidades conhecidas; 3 nos afetam (DoS sem login: corpo acima do limite, `Accept` com custo quadrático, `charset` que estoura memória) | DRF `>=3.18.3,<3.19`; `DATA_UPLOAD_MAX_MEMORY_SIZE` = 64 KiB; Dependabot e `pip-audit` semanal | `test_corpo_gigante_e_recusado_antes_de_ser_processado` (falha no DRF 3.16.1, passa no 3.18.3) |
| M1 | Média | Chave do bloqueio guardava o e-mail cru: com 254 caracteres estoura o campo no PostgreSQL (erro 500) e a falha não contava | Chave = HMAC-SHA256 do e-mail (também deixa de guardar e-mails digitados por quem erra) | `test_email_de_254_caracteres_...`, `test_chave_do_pior_caso_cabe_no_campo` |
| M3 | Média | Sem limite por IP em login, recuperação e cron | 30/h, 10/h e 60/h por IP (ver risco aceito abaixo) | `test_login_tem_limite_por_ip` e similares |
| L1 | Baixa | Sem `Cache-Control: no-store` (a recuperação devolve um código secreto) | Middleware `SemCacheMiddleware` | `test_respostas_sensiveis_nao_sao_cacheaveis` |
| L2 | Baixa | Tabela de tentativas de login nunca era limpa | Rotina diária remove o que tem mais de 1 dia | `test_rotina_remove_so_tentativas_com_mais_de_um_dia` |
| L3 | Baixa | Sem `DATABASE_URL`, produção usaria `renove:renove@localhost` em silêncio | Obrigatório fora de `DEBUG` | `test_producao_exige_database_url` |
| L4 | Baixa | Token da Minha área vai no caminho da URL (contrato 13.2) e apareceria nos logs | Filtro de log mascara `/area/<token>` | `test_mascarar_token_na_url` |

## Riscos aceitos e pendências (decisão ou ação humana)

| # | Item | Situação |
|---|---|---|
| R1 | **Bloqueio por e-mail permite travar a Ana de propósito** (login e recuperação, 15 min por vez). O bloqueio é exigência da especificação (UC06/RNF-08); o limite por IP só encarece o ataque. | Risco aceito. Plano B: troca manual via `criar_ana`/shell no servidor |
| R2 | **Atrás de proxy**, sem `CONFIAR_X_FORWARDED_FOR=1` todos os visitantes dividem um IP e o site inteiro fica com 20 pedidos/h; sem `CONFIAR_PROXY_HTTPS=1` o redirect para HTTPS entra em loop. Com a variável ligada num proxy que **não** anexa o IP, o limite é burlável | **Resolvido no código:** `PROXIES_CONFIAVEIS` (N-ésima entrada contada do fim) e `GET /api/interno/ip` para descobrir o valor certo; procedimento no [guia de deploy](guia_deploy_homologacao.md#45-conferir-https-e-ip-obrigatório-antes-de-abrir-o-site). Falta executar no ambiente real |
| R3 | **CSP** (`Content-Security-Policy`) e `Permissions-Policy` ausentes. Os templates têm `<script>` inline; uma CSP estrita exige mover tudo para arquivos | PR à parte (mover scripts + CSP). Não bloqueia o MVP |
| R4 | HSTS de 1 h por padrão | Subir para 1 ano (`HSTS_SEGUNDOS=31536000`) depois que o HTTPS estiver validado em produção |
| R5 | **Branch protection indisponível**: repositório privado em plano gratuito (a API responde "Upgrade to GitHub Pro or make this repository public"). "Nada na `main`" é só convenção | Decisão do grupo: manter convenção, ou repositório público (sem segredos), ou plano pago |
| R6 | Secret scanning / alertas do Dependabot: o estado em `security_and_analysis` voltou vazio e **não foi verificado** | Conferir em Settings > Code security do repositório no GitHub |
| R7 | O token da Minha área na URL ainda pode vazar por outros canais (histórico do navegador, proxies). `Referrer-Policy: same-origin` já evita vazar para terceiros | Frente 3 pode avaliar enviar o token em corpo `POST` em vez de na URL |
