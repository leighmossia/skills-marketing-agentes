---
name: motion-tipografia-video
description: "Cria motion de tipografia (texto em movimento, cartelas de tela cheia, marcas à mão, palavra grande passando atrás da pessoa, contadores) e legenda palavra por palavra sobre vídeo falado vertical, com HyperFrames e ffmpeg, usando a identidade visual do cliente. Use ao animar Reels depois do corte e da transcrição. Cor, fonte e arquivos de marca vêm de um identidade.json."
---

# Motion e tipografia em vídeo

Transforma um vídeo falado já cortado em um vídeo com texto composto em movimento e legenda
dinâmica. Cadeia: identidade do cliente + spec de cenas, build das composições, render das camadas
com alfa, legenda ASS e composição final com ffmpeg. Nada da marca fica no código: tudo vem do
`identidade.json`. Formato completo: [references/formato.md](references/formato.md). Exemplo com uma
marca fictícia: `assets/exemplo/`.

## Instalar

- Node.js 22 ou mais novo, Google Chrome ou Chromium, Python 3.9 ou mais novo, e `ffmpeg` com `libx264`,
  `libvpx-vp9` e `libass`.
- HyperFrames: `npm install -g hyperframes` (a cadeia foi testada com a 0.9.19; para repetir, use
  `hyperframes@0.9.19`). Se instalar em outro lugar, defina `HYPERFRAMES_DIR` com a pasta do pacote
  `hyperframes` e `HYPERFRAMES_BIN` com o executável.
- `python3 -m pip install numpy pillow`. O `numpy` é usado na conferência da área segura; o `pillow`, para
  medir a largura da legenda.
- Chrome fora do lugar padrão: defina `CHROME_BIN`.
- O GSAP (motor de animação) não acompanha a skill. `scripts/motion_build.py` usa a cópia que vem com o
  HyperFrames; a licença é a do próprio GSAP.

Confira a instalação com o exemplo:

```bash
bash scripts/assets_exemplo.sh teste
cp assets/exemplo/*.json teste/
python3 scripts/motion_build.py --spec teste/spec.json --identidade teste/identidade.json --saida teste/out --nome exemplo
python3 scripts/safezone_check.py teste/out/exemplo_front --destino instagram
```

O exemplo usa a fonte DejaVu no caminho do Linux. Em outro sistema, troque `file` e `font_file` no
`teste/identidade.json`.

## Antes de começar

- O vídeo base já está **cortado** e tem **transcrição com tempo de palavra no tempo do corte**. Sem
  isso, pare: os tempos do motion seguem a fala. A skill `video-use` faz as duas coisas.
- A identidade visual do cliente existe (cores, fontes, texturas, marcas). **Não invente nem herde a
  de outro cliente.** Faltou algo, pergunte.
- Pedido do usuário ou regra do cliente prevalece sobre os padrões abaixo.

## Fundamentos

São padrões testados em vídeo falado vertical. Os de estilo podem ser trocados pelo usuário; os de
leitura, centralização e área segura evitam defeito visível.

- **Explique, não só escreva.** Em vídeo explicativo, monte também animações que demonstram o que a fala
  explica: objetos, fluxos e antes/depois. A demonstração segue a fala, não acrescenta afirmação nem número
  que ela não diz, e fica na identidade do cliente.
- O vídeo não deve parecer uma página de site: sem botões, chips, cards de interface ou listas em
  caixinhas.
- **Evite painel de tela falso:** janela de programa, player, caixa com título e barras. Mostre a ideia com
  desenho de traço solto, texto composto ou imagem real. Print ou gravação de tela verdadeira, quando a
  fala trata dela, não é painel falso.
- Texto é composição, não uma linha escrita: contraste forte de escala (uma palavra gigante e outras
  pequenas encostadas), contraste de peso na mesma frase, linhas em degraus ou diagonal, entrelinha
  apertada, texto distribuído em volta da pessoa.
- **Centro horizontal por padrão.** Desenho, ícone, linha, número, título e cartela ficam com o centro do
  grupo em x = 540. Conta o grupo inteiro, não cada peça. Só fica de lado o que tem motivo (apontar algo da
  cena, desviar do rosto, dividir a tela); escreva o motivo ao planejar a cena.
- Profundidade: a palavra grande pode passar atrás da pessoa (recorte por cima), ainda legível. Um
  momento forte por Reel basta.
- **Padrão de estilo: sem sombra, véu ou faixa escura atrás do texto.** O contraste vem da posição e da cor.
  Meça em todos os quadros em que o texto aparece, não em um só. Quem preferir sombra liga
  `"text_shadow": true` na identidade.
- **Padrão de estilo: sem cartela final.** O vídeo termina na última fala. Logo ou card no fim só quando o
  usuário pedir.
- **Desenho que explica:** traço que se completa enquanto a frase é dita, um objeto que reaparece e se
  transforma na ideia seguinte, uma direção só, sem ir e voltar. Para o traço, o relógio linear é
  permitido. Alterne desenho, imagem real e cartela.
- **Palavra com menos de 0,5 s na tela** entra e sai em corte seco.
- **Conflito com outras skills:** para desfoque, tempo de leitura e fundo parado, esta skill e o estilo do
  cliente valem sobre `motion-designer` e sobre `references/premium-motion-direction.md` da `video-use`.
- **Número grande: confira o encosto entre caracteres.** Em corpo grande, o kerning (ajuste automático
  entre letras) de algumas fontes põe um dígito por cima do outro. Desligue com `font-kerning:none`, dê
  espaço próprio a cada caractere e confira no quadro ampliado (`hyperframes snapshot --zoom`).
- **Mostre a ação da frase, não um rótulo.** Barra de progresso genérica raramente explica. Para "trabalho
  no computador", por exemplo, desenhe o monitor e o trabalho se escrevendo em blocos.
- Anotação à mão (círculo, sublinhado, seta, marca-texto) sobre uma palavra, de forma pontual.
- Sem rótulo de categoria ou microtexto em caixa-alta antes do título. Texto pequeno acima do título é
  bom quando faz parte da frase.
- Varie as cenas: cartelas de tela cheia, composições sobre o vídeo e momentos de profundidade.
- Fundo de cartela com textura (papel, grão, fibra), não cor chapada. Contraste dentro da identidade.
- Motion blur (desfoque do movimento) em toda animação que se desloca. Sem ele, o movimento parece colado.
- Valor que deve ficar escondido por desfoque precisa ficar ilegível. Confira no quadro em tamanho real.
- **Tempo de leitura.** Nenhum lettering sai antes de o desfoque de entrada terminar: a última palavra fica
  nítida e parada pelo menos 0,5 s antes de a saída começar. O `motion_build.py` avisa (`aviso de leitura`)
  quando a cena é curta. Para caber no ritmo: `entrada_q` e `saida_q` no spec (quadros a 30 fps; padrão 24 e
  14), `"cut": true` no item, `"sai": "corte"` na cena e `--cauda 0` para manter o `end` escrito.
- Esconda a legenda quando a tela já mostra as mesmas palavras (`hide` do build).
- **Área segura.** Todo texto parado fica dentro da margem do destino. WhatsApp: 60 px nas laterais e 80 px
  em cima e embaixo, em 1080 x 1920. Instagram: área bem menor, porque a interface do Reels cobre topo,
  base e lateral direita (padrão do script: 60 esquerda, 140 direita, 250 topo, 420 base). A interface do
  aplicativo muda: ajuste com `--margens`. Palavra que não cabe: reduza o `size`, não empurre para fora. A
  saída das cenas pode atravessar a borda; o texto parado, não.
- **Nada de movimento abaixo de 1 px por quadro em fundo texturizado.** O zoom lento de uma cartela (1,0 a
  1,045 em 4 s) faz o Chrome encaixar a textura no pixel e a cartela inteira trepida. O fundo fica parado
  por padrão (`cards.zoom` liga o zoom; se ligar, confira a cadência).
- Fundos, texturas e marcas à mão: gere com a ferramenta de imagem do agente, PNG com transparência para
  as marcas. Não gere logo nem marca de terceiros; use o arquivo oficial do cliente.

## Fluxo

1. **Identidade.** Monte o `identidade.json` (campos em `references/formato.md`) a partir da identidade
   visual do cliente. Gere os arquivos de marca que faltarem. Use só fontes que o cliente tem licença para
   usar em vídeo.
2. **Spec do vídeo.** Escreva o `spec.json`: uma cena por ideia, cada palavra entrando no instante em
   que é falada (lista `at`). Decida as cenas de cartela, de profundidade e de anotação. Texto centralizado
   usa `"al": "c"` com `x: 0`, porque o padrão alinha à esquerda; imagem usa `x = (1080 - w) / 2`; num grupo,
   some larguras e vãos e calcule o `x` do conjunto. O build recusa spec inválido com mensagem clara.
3. **Build.** `python3 scripts/motion_build.py --spec spec.json --identidade identidade.json --saida <pasta> --nome <video>`
   Gera `<nome>_front/`, `<nome>_back/` (se houver palavra atrás), `<nome>_windows.json` e o spec ajustado.
4. **Recorte da pessoa** (só se houver cena `depth`): `hyperframes remove-background trecho.mp4 -o recorte.webm`
   sobre o trecho da cena. No processador, sem placa de vídeo, rende cerca de 1 quadro por segundo. Se parar
   de avançar, extraia os quadros em PNG, rode `remove-background` em cada um e monte o WebM com alfa
   (`libvpx-vp9`, `yuva420p`). Não aplique desfoque de movimento ao recorte: ele descola a pessoa do vídeo.
5. **Verificar antes de renderizar.** Rode a área segura na camada da frente e olhe a de trás no quadro:
   `python3 scripts/safezone_check.py <pasta>/<nome>_front --destino whatsapp|instagram`
   O script fotografa cada linha já assentada, mede a tinta e sai com código 1 listando a linha, a borda
   invadida e quantos px. Corrija o `size` e repita até zero invasões. No Instagram a margem direita é maior
   que a esquerda: reduza o grupo até 140 px de margem nos dois lados (800 px de largura), sem deslocar.
   Depois meça o grupo completo: a sobra da esquerda e a da direita têm de ser iguais (tolerância de 4 px).
   Se a cena tem valor escondido por desfoque, confira um quadro em tamanho real antes de renderizar.
6. **Render das camadas.** `python3 scripts/render_overlays.py <pasta>/<nome>_front <pasta>/<nome>_back`
   Gera `overlay.webm` (VP9 com alfa) em cada pasta. É o passo lento: conte com poucos quadros por segundo
   num servidor comum e renderize uma camada por vez. O WebM pesa cerca de 0,15 MB por segundo; o MOV ProRes
   4444 (`--formato mov`, sem perda), cerca de 55 MB por segundo. Se quiser desfoque entre quadros (`tmix` de três
   quadros com pesos 1-2-1), aplique só às camadas animadas, nunca ao vídeo da câmera, e suspenda nos
   cortes secos: senão um quadro do texto anterior vaza no seguinte.
7. **Legenda.** `python3 scripts/captions_ass.py --palavras palavras.json --identidade identidade.json --janelas <nome>_windows.json --saida captions.ass`
8. **Composição.** `python3 scripts/compose_overlays.py --base base.mp4 --front <nome>_front/overlay.webm [--back <nome>_back/overlay.webm] [--cutout recorte.webm@<inicio>] --janelas <nome>_windows.json --captions captions.ass --fontsdir <pasta da fonte> --saida final.mp4`
   Se montar o filtro à mão, use `overlay=format=yuv420` (não `yuv420p`): a forma com `p` quebra o filtro.

## Outro estilo de legenda: revelar com desfoque

`scripts/legenda_revelar.py` substitui o passo 7 quando o usuário quer uma legenda limpa, sem contorno, em
que cada palavra entra borrada e fica nítida.

- **Efeito:** opacidade e desfoque mudam juntos, com a mesma curva. O revelar começa 50 ms antes da palavra.
  Uma linha por bloco, sempre centrada, mesmo com palavras ainda invisíveis.
- **Uso:** `python3 scripts/legenda_revelar.py --palavras palavras.json --fonte MinhaFonte.ttf --familia "Minha Fonte" --saida captions.ass`.
  `--ocultar` recebe um JSON `[[de, ate], ...]` com as janelas em que a legenda some.
- **Padrões que você pode trocar:** corpo 84 (`--tamanho`), centro em 540 x 1360 (`--x`, `--y`), revelar de 230 ms
  (`--revelar`), desfoque 10 (`--blur`), até 3 palavras por bloco (`--max-palavras`), cor (`--cor`). Veja o resto em `--help`.
- **Fonte:** a skill não traz nenhuma. Use um arquivo que você tem licença para usar.
- **Prova:** extraia quadros do meio do revelar. A palavra aparece borrada e com opacidade parcial, depois
  nítida e opaca. Confira que a linha cheia está centrada e que um bloco não se sobrepõe ao seguinte.

## Verificar antes de entregar

- `hyperframes check` passou nas camadas (o `render_overlays.py` grava `check.log`).
- `safezone_check.py` com zero invasões no destino do vídeo.
- Cada grupo está centralizado na horizontal, medido completo, ou tem motivo escrito para estar de lado.
- **Cadência sem trepidação.** Em cada cartela com o texto parado, quadros seguidos do `overlay.webm` têm de
  ser iguais. Diferença pequena e constante é fundo andando aos saltos.
- Extraia quadros do `final.mp4` em pelo menos 4 instantes (cartela, palavra grande, profundidade, legenda)
  e **olhe**: texto legível, dentro da tela, sem colidir com a legenda, cores da identidade.
- Cada valor escondido segue ilegível no `final.mp4`.
- A duração do final é a da base; o áudio e a legenda seguem a fala.
- Nenhuma palavra do texto animado muda o sentido do que foi dito.

## Limites

- Só 1080 x 1920. Outros formatos pedem mudar o motor e o `compose_overlays.py`.
- A fonte precisa ser TTF ou OTF com o peso pedido; fonte estática só tem os pesos do arquivo.
- `safezone_check.py` mede a camada da frente; a de trás pede conferência no quadro.
- Os overlays e o recorte são intermediários pesados: apague depois de compor e aprovar.
- A skill não cria identidade, não publica e não decide o que animar.
