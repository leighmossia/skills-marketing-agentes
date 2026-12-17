# Direção de motion premium no HyperFrames

Use este guia em comerciais, promos, product spots, kinetic typography e overlays desenhados. Ele traduz para HyperFrames um sistema originalmente escrito para Remotion. Neste escopo, as Regras Universais e os parâmetros numéricos abaixo são obrigatórios; adapte apenas a implementação ao contrato técnico do HyperFrames.

## Regras universais

1. Todo texto entra palavra por palavra, nunca como linha ou bloco único.
2. Todo grupo entra e sai com stagger; nenhum conjunto aparece ou desaparece simultaneamente.
3. Toda saída combina posição, blur, opacidade e escala.
4. A próxima cena entra pela direção oposta à saída anterior; não repita a mesma direção em transições consecutivas.
5. Não pode existir frame vazio entre cenas. A entrada seguinte começa antes de a saída atual terminar.
6. Todo background contém cor base, gradiente radial e textura/noise, além de microanimação ambiente.
7. Toda cena usa layout diferente da anterior.
8. Use os números normativos deste documento; não os substitua por valores arbitrários.
9. O padrão de entrega é visualmente indistinguível de um trabalho sênior de After Effects com mais de dez anos de experiência.
10. Toda animação deve apresentar movimento suave e fluido. Movimento linear é proibido, incluindo `linear` e `ease: "none"`.

Essas regras definem a identidade desta skill. Só podem ser removidas quando o usuário pedir explicitamente uma exceção para um vídeo específico.

## O que preservar

Antes de animar cada beat, defina:

1. mensagem e função narrativa;
2. elemento principal, apoios e ordem de leitura;
3. estado inicial, estado de prova e estado final;
4. movimento que combina com o peso e a função do elemento;
5. relação espacial e temporal com o beat seguinte.

Motion premium nasce da relação entre conteúdo, hierarquia e continuidade. O efeito deve explicar, enfatizar ou conduzir. Se apenas enfeita, simplifique.

## Hierarquia e composição

- Dê um foco dominante por beat. Elementos secundários sustentam a leitura.
- Use no máximo três níveis tipográficos por cena.
- Respeite as margens normativas: horizontal 1920×1080 com 40 px no topo/base e 50 px nas laterais; vertical 1080×1920 com 80 px no topo/base e 40 px nas laterais.
- O elemento principal ocupa 60–85% da área útil.
- Mude a composição em toda cena: esquerda/direita, central, split horizontal, superior/inferior ou outro arranjo claramente distinto do anterior.
- Trate UI, cards e dashboards como superfícies de produto, com alinhamento, ritmo, profundidade e estados legíveis. Evite transformar todo conteúdo em grid de cards.
- Preserve a identidade real da marca. “Premium” não significa automaticamente fundo preto, glow, gradiente radial ou serifada editorial.

## Ritmo do beat

Pense em três fases, que podem se sobrepor:

1. **entrada:** apresenta o sujeito e estabelece direção;
2. **prova/leitura:** mostra a informação, transformação ou payoff;
3. **handoff:** prepara a próxima ideia por transição, continuidade de objeto, câmera ou corte.

Calcule o hold pela leitura real, narração, música e complexidade visual sem violar os mínimos normativos abaixo. Todos os valores em frames assumem 30 fps; em outro fps, escale proporcionalmente para preservar a mesma duração.

Não aceite frames vazios. Use overlap de 5–12 frames e posicione cada cena pela fórmula `start[n] = start[n-1] + duration[n-1] - overlap`.

## Parâmetros numéricos normativos

### Timing a 30 fps

| Movimento | Faixa obrigatória |
|---|---:|
| Entrada rápida | 15–22 frames |
| Entrada normal | 22–30 frames |
| Entrada com bounce | 20–28 frames |
| Saída rápida | 12–18 frames |
| Saída explosiva | 10–12 frames |
| Overlap entre cenas | 5–12 frames |
| Stagger entre palavras | 1–4 frames |
| Stagger entre elementos grandes | 3–6 frames |
| Stagger de saída | 2 frames |

### Leitura mínima

| Texto | Hold estável obrigatório |
|---|---:|
| 2–4 palavras | 45–60 frames |
| 5–8 palavras | 60–75 frames |
| 9–12 palavras | 75–105 frames |

### Motion blur e saída

- entrada normal: blur de 10–14 px até 0;
- saída rápida: blur de 0 até 15–20 px;
- saída explosiva: blur de 0 até 25–30 px;
- escala final de saída: 0,93–0,96;
- opacidade começa a cair entre 40–50% do progresso da saída;
- saída direcional percorre 1.200 px no horizontal ou distância equivalente suficiente para deixar o canvas.

### Tipografia

| Papel | Horizontal 1920×1080 | Vertical 1080×1920 |
|---|---:|---:|
| Hero | 96 px / 800 / tracking -3 | 128 px / 800 / tracking -4 |
| Headline | 72 px / 700 / tracking -2 | 96 px / 700 / tracking -3 |
| Subhead | 48 px / 300 / tracking 0 | 64 px / 300 / tracking -1 |
| Body | 32 px / 400 / tracking 0 | 40 px / 400 / tracking 0 |
| Caption | 20 px / 500 / tracking 2 | 24 px / 500 / tracking 2 |

## Vocabulário de movimento

- **Chegada:** `power2.out`, `power3.out` ou spring criticamente amortecida quando o pouso precisa de peso.
- **Partida:** `power2.in`, `power3.in` ou `expo.in` quando há aceleração clara.
- **Morph/continuidade:** `power2.inOut`, `power3.inOut` ou FLIP com identidade preservada.
- **Movimento contínuo:** `sine.inOut`, `power1.inOut` ou outra curva não linear suave; `linear` e `ease: "none"` são proibidos inclusive em caminhos, tickers e loops.
- **Bounce/overshoot:** use em elementos táteis ou lúdicos; mantenha raro em marcas sóbrias.

Blur, escala, opacidade e deslocamento formam o pacote obrigatório de toda saída. Fade puro não é permitido. Preserve legibilidade escolhendo direção e distância adequadas, sem remover nenhum dos quatro canais.

## Stagger e tipografia cinética

Use stagger em todo texto e grupo. Para texto, a unidade obrigatória é a palavra; para outros elementos, escolha a unidade correspondente:

- palavra: headline curta e enfática;
- item: listas, cards, métricas e passos;
- caractere: logo, palavra curta ou efeito explicitamente tipográfico.

Fragmente todo texto palavra por palavra, inclusive frases longas. Preserve espaços, quebras e caixas tipográficas; confirme frames legíveis com snapshots e mantenha os holds mínimos.

## Continuidade entre cenas

Escolha uma família primária de transição para a maior parte do vídeo e uma ou duas variações para mudanças de assunto ou clímax. Alterne os eixos/direções para nunca repetir a mesma direção em transições consecutivas.

Três modos úteis:

1. **continuidade/morph:** o mesmo objeto muda de forma, escala, posição ou contexto;
2. **direcional:** câmera ou cenas compartilham eixo e velocidade;
3. **acento:** glitch, light leak, iris, shader ou wipe reservado para uma virada narrativa.

Direções opostas são obrigatórias: esquerda sai e direita entra; direita sai e esquerda entra; cima sai e baixo entra; baixo sai e cima entra.

No HyperFrames, os exits internos e a transição formam um único handoff coordenado. Cada elemento executa a saída quádrupla com stagger enquanto a próxima cena entra simultaneamente pela direção oposta. Não rode uma segunda transição redundante depois desse handoff.

## Background e profundidade

O background sustenta contraste, atmosfera e continuidade. Todo background usa obrigatoriamente as três camadas e microanimação:

- cor ou imagem base;
- gradiente radial sutil;
- textura/noise com opacidade entre 0,02–0,04;
- pulse, breathe ou drift lento e finito.

O background entra por corte seco ou opacidade, nunca por deslocamento direcional. Profundidade adicional pode vir de escala, sobreposição, oclusão, foco e parallax.

## Tradução nativa para HyperFrames

- A timeline vem do DOM: posicione clips com `data-start`, `data-duration` e tracks; use `data-media-start` para source ranges.
- Registre uma timeline GSAP pausada e seekable em `window.__timelines[compositionId]`.
- Use `gsap.fromTo()` para estados explícitos e labels/position parameters para coordenar beats.
- Anime wrappers internos. Não use `autoAlpha`, `visibility` ou transforms de movimento na `.clip`; o framework controla seu ciclo de vida.
- Prefira `x`, `y`, `scale`, `rotation` e `opacity`; evite animar layout (`width`, `height`, `top`, `left`) quando transform ou FLIP resolve.
- Quando precisar de variação, gere valores determinísticos uma vez com o helper seeded aprovado pelo projeto e reutilize-os. Nunca use `Math.random()`, clocks, timers, hover ou scroll em motion render-critical.
- Preserve o último estado útil; não resete a pose por limpeza. O frame final faz parte da direção.
- Para source speed ramps e freezes no meio do clipe, gere mídia derivada antes. O playback rate nativo é constante por elemento.

## Roteamento HyperFrames

Entre por `/hyperframes` e carregue apenas o necessário:

- estrutura, clips, timing, mídia e determinismo: `/hyperframes-core`;
- conceito, marca, tipografia e beat planning: `/hyperframes-creative`;
- regras, blueprints e transições: `/hyperframes-animation`;
- câmera, zoom, crop, FLIP, masks e pose ladders: `/hyperframes-keyframes`;
- tratamentos visuais e mídia: `/media-use`;
- efeitos ou transições nomeadas: procure primeiro em `/hyperframes-registry`;
- validação, snapshots, preview e render: `/hyperframes-cli`.

Não recrie primitivas que já existem no registry ou nas rules de animation.

## Checklist de direção e prova

- [ ] Cada beat tem uma ideia principal e um estado de prova legível.
- [ ] Todo texto entra palavra por palavra com stagger de 1–4 frames.
- [ ] Todo grupo usa stagger; nenhum conjunto entra ou sai junto.
- [ ] Toda saída combina posição, blur, opacidade e escala.
- [ ] A direção de entrada é oposta à saída anterior e não repete a transição precedente.
- [ ] Há overlap de 5–12 frames e nenhum frame vazio.
- [ ] Cada cena tem layout diferente da anterior.
- [ ] Todo background contém base, radial, noise 0,02–0,04 e microanimação.
- [ ] A coreografia guia a ordem de leitura.
- [ ] Easing, stagger e distância combinam com peso, energia e duração.
- [ ] Toda animação está suave e fluida, sem `linear` ou `ease: "none"`.
- [ ] Texto permanece legível durante e depois do movimento.
- [ ] Transições formam uma linguagem consistente e não duplicam exits internos.
- [ ] Background e micro-motion têm função; nada existe só para “parecer premium”.
- [ ] Não há clocks, aleatoriedade não determinística, loops infinitos ou animação assíncrona tardia.
- [ ] `hyperframes lint` e `hyperframes check` passam.
- [ ] Snapshots cobrem entrada, prova, transição e frame final.
- [ ] O draft foi visto em velocidade normal, sem áudio e com áudio, antes do render final.

## Critério final de entrega

O vídeo só passa quando cumpre todas as Regras Universais, os parâmetros numéricos, o contrato técnico do HyperFrames e o checklist visual. O resultado renderizado deve ser visualmente indistinguível de um comercial criado por um motion designer sênior em After Effects com mais de dez anos de experiência.

Continue proibindo `Math.random()` não seedado para glitch ou qualquer outro efeito; a rigidez visual nunca revoga o determinismo.
