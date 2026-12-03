#!/usr/bin/env bash
# Prepara o banco a cada deploy (o Render gratuito não tem shell nem "pre-deploy command").
# Tudo aqui é idempotente: rodar de novo não duplica nem apaga nada.
set -euo pipefail

python manage.py migrate --noinput
# Catálogo e parâmetros iniciais (seção 5 da especificação). Sem isso o site abre sem serviços.
python manage.py carga_inicial

# Só na HOMOLOGAÇÃO: defina DADOS_DEMO=1 para carregar clientes e agendamentos fictícios.
# O comando se recusa a rodar se já houver clientes reais; nesse caso o deploy segue normalmente.
if [ "${DADOS_DEMO:-0}" = "1" ]; then
  python manage.py dados_demo --sim-sao-dados-ficticios || echo "dados_demo: não carregado (veja a mensagem acima)."
fi

# Conta da Ana. Duas formas:
#  - ANA_EMAIL + ANA_SENHA: cria a conta (se faltar) e define essa senha. A senha fica só no painel da hospedagem.
#  - só ANA_EMAIL: cria a conta com senha temporária aleatória, mostrada UMA vez no log deste build.
if [ -n "${ANA_EMAIL:-}" ] && [ -n "${ANA_SENHA:-}" ]; then
  python manage.py definir_senha_ana
elif [ -n "${ANA_EMAIL:-}" ]; then
  python manage.py criar_ana --email "$ANA_EMAIL" || echo "criar_ana: conta não criada (provavelmente já existe)."
fi
