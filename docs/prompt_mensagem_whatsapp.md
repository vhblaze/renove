# Prompt para outro Claude refinar a mensagem do WhatsApp

Copie tudo abaixo da linha e cole no Claude.

---

Você é meu assistente de comunicação. Preciso da sua ajuda para escrever uma mensagem de WhatsApp para o meu grupo de faculdade. Analise o contexto, me faça no máximo 3 perguntas se algo essencial faltar e depois entregue a mensagem final.

## Contexto
Somos 6 alunos (UNITRI, Ciência da Computação / ADS) construindo juntos o sistema "Renove": uma aplicação web de agenda, clientes e combos de sessões para uma massoterapeuta chamada Ana Victoria. O professor nos entregou uma especificação de software completa (60 páginas) e nós vamos desenvolver o sistema. Entrega final: 03/12/2026. Hoje é 01/11/2026, então o tempo está apertado.

Eu dividi a especificação em 6 frentes de trabalho, uma por integrante, cada uma com um arquivo de instruções no repositório (pasta docs/divisao/):
1. Fundação, acesso e configuração: repositório, CI, deploy, banco, login da Ana, tela de configuração. Destrava todo mundo.
2. Motor da agenda: horários livres, conflito de horário, expiração de pedidos, bloqueios. Só back-end e é a parte mais delicada (concorrência).
3. Área pública: site da cliente, pedido de horário, "Minha área".
4. Painel da Ana: agenda e pedidos (aprovar/recusar, agendar, cancelar/remarcar, botões de WhatsApp).
5. Clientes, combos e vendas: débito atômico de sessões, saldo. É a frente mais pesada em pontos.
6. Gestão, qualidade e implantação: testes, despesas, indicadores, LGPD, contato com a cliente.

Também montei o repositório base no Git (README, CONTRIBUTING, templates de PR e issues, decisão pendente da stack).

## O que preciso que a mensagem faça
1. Apresentar a divisão em 6 frentes de forma clara e rápida de ler no celular.
2. Mandar todo mundo ler o arquivo 00_visao_geral.md e o arquivo da própria frente.
3. Avisar que vou mandar duas enquetes: (a) qual frente cada um quer (votar em até 2, com "permitir várias respostas") e (b) qual stack usar (PostgreSQL em qualquer opção; Node/TS, Django, ASP.NET ou Spring Boot; escolher a que a maioria domina).
4. Definir um prazo para fechar as enquetes, deixando um [DIA/HORA] para eu preencher.
5. Dizer que depois das enquetes eu distribuo as frentes (resolvendo conflitos) e marcamos uma call de 30 min para combinar modelo de dados e contrato de API.
6. Passar urgência sem soar mandão: somos colegas, não tenho autoridade sobre ninguém, e quero que o grupo se sinta parte da decisão.

## Restrições de estilo
- Português do Brasil, tom natural de grupo de faculdade (informal, mas profissional o suficiente para um trabalho que vale nota).
- Formatação que funciona no WhatsApp: *negrito* com asteriscos, listas simples, poucos emojis (no máximo uns 5, sem exagero).
- Curta: o ideal é caber em 1 a 2 telas de celular. Se for inevitável ser maior, divida em 2 mensagens (uma de contexto/divisão e outra com as instruções e o prazo).
- Nada de jargão que nem todo mundo conheça sem explicar em meia frase (por exemplo "ADR", "CI", "contrato de API").

## Rascunho atual (melhore, encurte e deixe mais natural)
"Pessoal, dividi a especificação do Renove em 6 frentes pra gente trabalhar em paralelo sem pisar um no pé do outro. 🚀

Cada frente tem um arquivo com tudo que a pessoa precisa: histórias, critérios de aceite, regras de negócio, testes e dependências. Está no repositório, pasta docs/divisao/. Todo mundo lê o 00_visao_geral.md primeiro.

As frentes:
1️⃣ Fundação, acesso e configuração (repo, CI, deploy, banco, login da Ana, config)
2️⃣ Motor da agenda (horários livres, conflito, expiração, bloqueios), back-end puro, a parte mais delicada
3️⃣ Área pública (site da cliente, pedido de horário, Minha área)
4️⃣ Painel da Ana: agenda e pedidos (aprovar/recusar, agendar, cancelar/remarcar, WhatsApp)
5️⃣ Clientes, combos e vendas (débito atômico, saldo), a mais pesada em pontos
6️⃣ Gestão, qualidade e implantação (testes, despesas, indicadores, LGPD, contato com a cliente)

Vou mandar 2 enquetes:
• Enquete 1: qual frente cada um quer (votem em até 2)
• Enquete 2: stack do projeto

Fechamos as duas até [DIA/HORA]. Depois eu distribuo as frentes sem sobrar ninguém sem nada e a gente marca uma call rápida (30 min) pra combinar modelo de dados e contrato de API.

Prazo de entrega: 03/12. Quanto antes distribuir, melhor."

## O que quero de volta
1. A versão final da mensagem principal, pronta para copiar e colar.
2. Os textos exatos para as duas enquetes (pergunta + opções curtas, que não cortem na tela do celular).
3. Uma mensagem curta de fechamento para eu postar depois do resultado, com espaços @___ para os nomes dos donos de cada frente.
4. Uma frase curta de lembrete para quem não votar até o prazo.
5. Em 2 ou 3 linhas, o que você mudou e por quê, para eu aprender com a revisão.
