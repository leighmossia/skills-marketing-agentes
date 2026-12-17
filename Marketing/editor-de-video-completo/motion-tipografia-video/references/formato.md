# Formato do spec, da identidade e das janelas

Exemplo completo e pronto para rodar: `assets/exemplo/` (`identidade.json`, `spec.json`, `palavras.json`;
os arquivos de marca de exemplo saem de `scripts/assets_exemplo.sh`).

Tela: 1080 x 1920 px (vertical). Origem no canto superior esquerdo. Tempos em segundos, no **tempo do
corte final**, não do bruto.

## spec.json

```json
{ "duration": 26.5, "entrada_q": 24, "saida_q": 14, "scenes": [ { "start": 0, "end": 2.3, "card": "dark", "items": [ ... ] } ] }
```

`entrada_q` e `saida_q` são opcionais: quadros (a 30 fps) da entrada e da saída. Padrão 24 e 14.

### Cena

| campo | tipo | efeito |
|---|---|---|
| `start`, `end` | segundos | janela da cena; `end` é só uma base (ver "Tempos" abaixo) |
| `card` | `"dark"` / `"light"` / ausente | cartela de tela cheia: a imagem some e o motion entra sobre o fundo da identidade (`cards.dark` ou `cards.light`) |
| `depth` | bool | a pessoa recortada passa por cima da camada `back` da cena (palavra grande atrás da pessoa) |
| `nocap` | bool | marca cena em que a legenda deve sumir; a legenda só some de fato com `--janelas` |
| `sai` | `"corte"` / ausente | `"corte"`: sem animação de saída |
| `hold` | bool | a cena não sai: fica até o fim do vídeo (use na cena final) |
| `items` | lista | textos (`t: "w"`) e marcas desenhadas (`t: "img"`) |

### Item de texto (`t: "w"`)

| campo | padrão | efeito |
|---|---|---|
| `text` | obrigatório | as palavras entram uma a uma. Prefixos por palavra: `*` cor de acento, `~` marca-texto (precisa de `marks.marker`), `_` sublinhado (`marks.underline_*`), `°` círculo (`marks.circle_*`) |
| `x`, `y` | obrigatório | com `al: "l"`, `x` é a borda esquerda; com `"r"`, a borda direita; com `"c"`, centraliza na tela (use `x: 0`). `y` é o topo da linha |
| `size` | obrigatório | corpo em px. Contraste de escala é a regra: 60 a 100 contra 300 a 520 |
| `wt` | 800 | peso da fonte (100 a 900; depende de a fonte ser variável) |
| `col` | `"w"` | `w` texto claro, `l` acento, `o` tinta (sobre cartela clara), `s` secundária (palavras da paleta da identidade) |
| `al` | `"l"` | alinhamento: `l`, `r` ou `c` |
| `at` | obrigatório | instante de entrada: um número (as palavras entram a cada 0,1 s) ou uma lista com um instante por palavra (use os tempos reais da fala) |
| `layer` | `"front"` | `"back"` põe o texto atrás da pessoa recortada (só aparece com `depth` e um recorte) |
| `pop` | false | entra com escala e desfoque, em vez de deslizar |
| `cut` | false | a palavra aparece em corte seco, sem desfoque |
| `mono` | false | usa a fonte mono da identidade |
| `track` | automático | espaçamento entre letras em em (negativo aperta). Padrão -0,045 acima de 150 px e -0,025 abaixo |
| `z` | 5 | ordem de empilhamento |

### Item de marca (`t: "img"`)

`src` (arquivo na pasta de assets), `x`, `y`, `w` (largura em px), `at`, `rot` (graus), `dur` (s do
traço, padrão 0,55), `z`, `layer`. Entra como um traço da esquerda para a direita.

### Tempos

O build estende cada cena até a última palavra aparecer mais `--cauda` (1,3 s), limitado a 0,5 s dentro
da cena seguinte, e empurra o início da próxima se preciso. Por isso `end` é uma base, e o spec ajustado
fica em `<nome>_spec.json`. As cenas saem em sequência, sem sobreposição. Cena `hold` vai até `duration`.
Cada palavra sai em direção alternada (cima, esquerda, baixo, direita) e a entrada tem direção oposta.

## identidade.json (o que vem da página de identidade visual do cliente)

| campo | obrigatório | conteúdo |
|---|---|---|
| `palette.w`, `.l`, `.o`, `.s` | sim | `#RRGGBB`: texto claro, acento, tinta (sobre cartela clara e sobre o marca-texto), secundária |
| `fonts.main` | sim | `family` (nome CSS), `file` (TTF; caminho absoluto ou relativo à pasta da identidade), `weight` (ex. `"100 900"` se variável) |
| `fonts.mono` | só se algum texto usa `mono` | igual a `main` |
| `cards.dark`, `cards.light` | só se alguma cena usa `card` | PNG de fundo com textura (papel, grão, fibra), nunca cor chapada |
| `cards.zoom` | opcional | escala final do zoom lento do fundo da cartela (ex.: 1.045). Ausente: fundo parado. Zoom lento trepida no render; confira a cadência se ligar |
| `marks.marker`, `underline_dark`, `underline_light`, `circle_dark`, `circle_light` | só os que o spec usa | PNG com transparência, traço à mão. `dark` é a marca para fundo escuro e vídeo; `light` para cartela clara |
| `text_shadow` | opcional | `true` liga uma sombra leve no texto sobre o vídeo. Ausente: sem sombra |
| `caption` | só para legenda | `font_name`, `font_file`, `size` (74), `weight` (800), `x` (540), `y` (1540), e opcionalmente `color`, `accent`, `outline` |

Os arquivos de marca e as cartelas ficam na pasta de assets (padrão: a pasta da identidade). Nada de
cor, fonte ou arquivo da marca fica fixo no código da skill: tudo vem deste arquivo. **Não invente a
identidade**: se faltar cor, fonte ou arquivo, pergunte; não copie a de outro cliente.

## windows.json (saída do build)

```json
{ "duration": 26.5, "hide": [[0, 3.2]], "depth": [[5.8, 8.0]] }
```

`hide`: onde a legenda some (cenas com cartela ou profundidade, e a partir do primeiro texto grande
na parte de baixo da tela). `depth`: onde o recorte da pessoa passa por cima da camada `back`.
