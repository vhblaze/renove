# Como contribuir

## Fluxo de trabalho

1. **Nada de commit direto na `main`.** Ela só recebe código via Pull Request revisado.
2. Cada tarefa vira uma **issue** (template "História / tarefa") ligada a IDs da especificação (US-xx, RF-xx, RN-xx).
3. Crie uma branch a partir da `main` atualizada:

   ```
   git checkout main && git pull
   git checkout -b <tipo>/<frente>-<descricao-curta>
   ```

   Exemplos: `feat/f2-horarios-livres`, `fix/f5-debito-duplicado`, `test/f6-concorrencia-ct07`, `docs/f1-readme-setup`.

4. Commits pequenos, no padrão **Conventional Commits**, em português:

   ```
   feat(agenda): calcula horários livres com intervalo de 10 min (RN-01)
   fix(combos): impede débito duplicado em requisições simultâneas (CT-20)
   test(agenda): CT-07 com 20 pedidos simultâneos
   docs: atualiza contrato de API
   ```

   Tipos: `feat`, `fix`, `test`, `docs`, `refactor`, `chore`, `ci`.
5. Abra o **Pull Request** (o template já traz o checklist). **Pelo menos 1 revisor** de outra frente aprova antes do merge.
6. Merge por **squash**; apague a branch depois.

## Regras de ouro do projeto

- **Permissões sempre verificadas no servidor.**
- **Dinheiro em centavos (inteiro)**, nunca ponto flutuante.
- **Hora e "agora" decididos pelo servidor** (America/Sao_Paulo); nos testes use o relógio injetável.
- **Nenhum segredo no repositório** (senhas, tokens, chaves). Use `.env` local (ignorado) e mantenha um `.env.example` sem valores reais.
- **Nunca expor dados de clientes** em respostas públicas.
- Toda mudança de agendamento gera evento; todo débito/estorno de combo gera movimento (imutáveis).

## Código gerado por IA

É permitido, **desde que** passe por code review como qualquer outro e que quem o submete **consiga explicar cada trecho** (Plano de Ensino 6.2, R-08).

## Definition of Done (checklist de todo PR)

- [ ] Critérios de aceite da história atendidos e demonstráveis
- [ ] Testes automatizados das regras envolvidas, passando na CI
- [ ] Code review por pelo menos um colega
- [ ] Funciona em celular de 360 px (se tiver tela)
- [ ] Implantado em homologação com dados fictícios
- [ ] README e migrações atualizados

## Labels sugeridas (criar no GitHub)

- Frente: `f1-fundacao`, `f2-agenda`, `f3-publico`, `f4-painel`, `f5-combos`, `f6-qualidade`
- Prioridade: `must`, `should`, `could`
- Sprint: `sprint-0`, `sprint-1`, `sprint-2`
- Tipo: `historia`, `bug`, `tarefa`, `bloqueado`

## Reuniões e comunicação

- Daily curta (ou assíncrona no grupo): o que fiz, o que vou fazer, o que me bloqueia.
- Mudou um **contrato** (API, modelo de dados, função compartilhada)? Avise o grupo e atualize `docs/` **no mesmo PR**.
- Dúvida sobre regra de negócio: procure o ID (RN-xx) em `docs/divisao/00_visao_geral.md` ou no PDF antes de perguntar.
