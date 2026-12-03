# Renove — sistema visual (MASTER)

Fonte da verdade da identidade visual. O código que a aplica está em `src/static/css/renove.css` (tokens em `:root`)
e `src/static/css/painel.css` (painel da Ana, só consome tokens). Nenhuma cor, raio, sombra ou duração deve existir
fora do bloco de tokens.

> **Situação: proposta do grupo, ainda não validada pela Ana.** A pergunta Q-12 da especificação (nome, logotipo,
> cores) segue aberta. Para trocar a identidade depois, mude os valores dos tokens: os nomes não mudam.

## Teses

**Tese visual.** Fundo de linho claro com texto e botões em basalto (quase preto, quente) e a argila como única cor
de marca, usada só em marca, seleção e links; títulos e horários em Fraunces, serifa de traço macio (pessoal, de quem atende pelo
nome), texto e números tabulares em sans do sistema; espaço generoso sobre base de 4 px; componentes planos com
borda fina, e horários em forma de seixo (botões totalmente arredondados).

- `First screen:` a capa mostra o próximo horário livre real da agenda da Ana ("Hoje às 18:30") com o botão para
  pedir aquele horário. Só este sistema sabe essa informação.
- Face dos títulos: Fraunces (licença OFL), hospedada em `src/static/fontes/` para o título sair igual em todo
  aparelho, sem requisição a terceiros. Reserva: serifas do sistema (Iowan Old Style, Palatino, Noto Serif, Georgia).
- Foto: uma só, na capa, de pedras quentes (técnica real da Massagem Relaxante), marcada como ilustrativa e com
  crédito no rodapé. Sem rostos e sem fotos de salas, para não passar por retrato da Ana ou do espaço dela.
  Origens e licenças em `src/static/fontes/LEIAME.md`. Trocar pelas fotos da Ana quando ela enviar.

**Tese de interação.** Transições calmas de 140 a 320 ms numa curva só (`cubic-bezier(.2, 0, 0, 1)`); no hover muda
apenas o tom do fundo e da borda, sem escala; no toque o botão encolhe para 0,97; a rolagem não anima nada;
proibidos: quique, paralaxe, revelação ao rolar, escala no hover e qualquer laço que não represente uma espera real.

- `The one motion:` o ponto de "aguardando". Enquanto um pedido espera a Ana, o ponto ao lado da situação respira
  (2,4 s) na Minha área, na agenda e no contador de Pedidos do menu; quando a Ana confirma, ele para. Gatilho: o
  estado SOLICITADO. Com movimento reduzido: ponto parado.
- `Allowed patterns:` fundo de linho quente (o lençol da maca); horários em forma de seixo (as pedras quentes da
  Massagem Relaxante); símbolo de três pedras empilhadas; laço do ponto de "aguardando" e do anel do contador
  (espera real, R-01); títulos em serifa; uma foto ilustrativa na capa; três garantias em lista com ícone (regras reais do sistema);
  ponto mediano "·" entre duração e preço (padrão anterior do projeto).

## Cor

| Token | Valor | Papel |
|---|---|---|
| `--cor-fundo` | `#f4eee6` | Fundo da página (linho) |
| `--cor-superficie` | `#fffdf9` | Cartões e campos |
| `--cor-superficie-funda` | `#ebe3d7` | Áreas rebaixadas, vazio, hover neutro |
| `--cor-texto` | `#2a2421` | Texto (basalto) |
| `--cor-texto-suave` | `#62574f` | Texto de apoio |
| `--cor-primaria` | `#2e2723` | Botão principal, topo do painel |
| `--cor-primaria-escura` | `#171311` | Hover do botão principal |
| `--cor-sobre-primaria` | `#fffdf9` | Texto sobre primária, argila forte e erro |
| `--cor-destaque` | `#b4532f` | Argila: símbolo, trilha, filete do resumo (nunca texto pequeno) |
| `--cor-destaque-forte` | `#8a3819` | Links, seleção, horário escolhido |
| `--cor-destaque-fundo` | `#f7e4d8` | Fundo de item selecionado e resumo |
| `--cor-borda` | `#d8cdbf` | Borda decorativa |
| `--cor-borda-forte` | `#857970` | Borda de campos e botões secundários |
| `--cor-erro` / `-escura` / `-fundo` | `#8f1d2c` / `#6d1420` / `#fbe9ea` | Erro e ações destrutivas |
| `--cor-ok` / `-fundo` | `#1f6240` / `#e5f1e9` | Confirmado |
| `--cor-aviso` / `-borda` / `-fundo` | `#6b4700` / `#c39a2f` / `#fbf0d2` | Aguardando, avisos |
| `--cor-foco` | `#1a5fb4` | Anel de foco (no topo escuro: `--cor-sobre-primaria`) |

Situação nunca só por cor: toda situação tem texto e ícone (RNF, seção 11.3). A argila não é cor de situação.
`<meta name="theme-color">` repete `--cor-fundo` (público) e `--cor-primaria` (painel), porque a meta não lê variáveis.

Contraste calculado (WCAG): texto 13,3:1 no fundo e 15,1:1 no cartão; texto suave 6,1:1 / 6,9:1 / 5,5:1 (fundo,
cartão, área funda); botão principal 14,5:1; link 6,9:1 no fundo e 7,8:1 no cartão; horário escolhido 7,8:1;
erro 7,5:1; ok 6,3:1; aviso 7,3:1; borda de campo 4,2:1 no cartão e 3,7:1 no fundo; foco 5,5:1 (claro) e 14,5:1 (topo escuro).

## Tipografia

| Token | Valor |
|---|---|
| `--fonte-titulo` | `"Fraunces", "Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", "Noto Serif", Georgia, serif` |
| `--fonte-texto` | `system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` |
| `--fonte-codigo` | `ui-monospace, Menlo, Consolas, monospace` |
| `--texto-base` | 1rem (16 px): menor tamanho permitido (RNF-03) |
| `--texto-m` / `-g` / `-gg` | 1,125 / 1,375 / 1,75rem |
| `--texto-capa` | `clamp(2rem, 1.4rem + 3vw, 2.75rem)` |

Títulos: peso 600, altura 1,2. Hierarquia abaixo de 16 px não existe: use peso e `--cor-texto-suave`.
Horas e valores: `font-variant-numeric: tabular-nums`.

## Espaço, forma e sombra

- Espaço (base 4 px): `--esp-1` 4 · `-2` 8 · `-3` 12 · `-4` 16 · `-5` 24 · `-6` 32 · `-7` 48.
- Raio: `--raio-p` 8 px (campos, mensagens) · `--raio` 14 px (cartões) · `--raio-total` 999 px (botões, horários, situação).
- Toque: `--toque` 44 px (mínimo) · `--toque-g` 52 px (campos, horários, botão principal de formulário).
- Sombra: uma só, `--sombra`, para o que flutua sobre a página (cartão do próximo horário, formulário de venda).

## Movimento

| Token | Valor | Uso |
|---|---|---|
| `--t-rapido` | 140 ms | Hover, foco, toque |
| `--t-medio` | 240 ms | Trilha de etapas, entrada dos horários |
| `--t-lento` | 320 ms | Entrada de um passo ou formulário (opacidade + 8 px) |
| `--t-espera` | 2400 ms | Laço do ponto de "aguardando" |
| `--curva` | `cubic-bezier(.2, 0, 0, 1)` | Todas as transições |
| `--passo-cascata` | 14 ms | Atraso entre horários (no máximo 16 passos) |

Só `opacity` e `transform` são animados. `prefers-reduced-motion: reduce` desliga animações e laços. Saídas não são animadas: o que some, some na hora (os scripts usam o atributo `hidden`).

## Componentes base

- **Botão:** principal (basalto), secundário (contorno), perigo (vinho), link (`.link-botao`). Estados: normal,
  hover (tom), foco (anel de 3 px), ativo (escala 0,97), desabilitado (opacidade 0,55).
- **Campo:** 52 px de altura, borda `--cor-borda-forte`; hover escurece a borda; inválido: borda de 2 px em erro e
  mensagem com "✖".
- **Cartão:** superfície clara, borda fina, raio 14 px, sem sombra.
- **Situação (`.situacao`):** cápsula com texto e ícone; `aguardando` leva o ponto que respira.
- **Faixa de dias (`.dia-chip`):** 14 dias a um toque; ponto sob o número = há horário; borda tracejada = sem horário
  (o rótulo lido diz o mesmo).
- **Horário (`button.horario`):** seixo de 52 px; escolhido em argila forte.
- **Topo:** claro no site; escuro (`.topo.painel`) no painel da Ana; página atual com `aria-current="page"`.
  No painel abaixo de 720 px o menu fica numa linha só e rola de lado (o item seguinte aparece cortado, como pista).
  No site, a entrada da Ana (`.acesso`) é uma cápsula com contorno e ícone: só o ícone abaixo de 480 px (o nome
  "Área da Ana" continua para leitores de tela), ícone e texto acima.

## O que não pode mudar sem combinar

Nomes dos tokens, rotas, IDs e classes usados pelos scripts, nomes de campos de formulário e rótulos do menu.
