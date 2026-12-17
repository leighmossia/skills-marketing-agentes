---
name: cor-sony-slog
description: Receita de cor para vídeo S-Log das Sony FX30 (S-Log3) e a6500 (S-Log2), sem DaVinci, com um ajuste único em câmera parada ou curva de luz em câmera andando, limpeza de ruído, verificação obrigatória antes do render e efeito de borda. Use ao colorir, gradear, "passar a cor" ou refazer a cor de bruto dessas câmeras, mesmo que ninguém cite a câmera ou a skill.
---

# Cor S-Log fora do DaVinci: Sony FX30 e a6500

Receita de cor para essas câmeras: rosto em 46,5 IRE, sem estourar a parede nem levantar o preto; câmera parada recebe um ajuste só; câmera andando ou luz mudando recebe curva; o ruído é limpo no log, antes da cor; nada é renderizado sem passar na verificação. Saída em Rec.709-A. O efeito de borda vem ligado.

Erros que a verificação existe para evitar: rosto em 54 IRE (lavado), parede encostada no teto da curva sem textura, camiseta preta acinzentada com pontos coloridos, e curva por quadro em câmera parada, que só fazia a parede oscilar.

Aplica a mesma árvore de nós e a mesma calibração nas duas câmeras. Só a entrada muda:

| Câmera | Gravação | Curva de entrada | Modelo |
|---|---|---|---|
| Sony FX30 | S-Gamut3.Cine / S-Log3, 10 bits 4:2:2 | `slog3` | `assets/cor_fx30.json` |
| Sony a6500 | S-Gamut3.Cine / S-Log2, 8 bits 4:2:0 | `slog2` | `assets/cor_a6500.json` |

## O que vem junto

- `scripts/cor.py`: Python (numpy + ffmpeg, ponto flutuante de 32 bits), uma função por nó da árvore de cor. Conversões pelas fórmulas oficiais (Sony, ARRI, Blackmagic), sem LUT pronto.
- `scripts/rostos.swift` (macOS) e `assets/yunet.onnx` (OpenCV, no Linux): detectores de rosto da exposição, do balanço e da curva de luz. O YuNet vem do OpenCV Zoo, com licença MIT em `assets/LICENSE-yunet.txt`.
- `assets/cor_fx30.json` e `assets/cor_a6500.json`: um modelo por câmera, com todos os valores dos nós. Os dois são iguais, exceto pela entrada (curva S-Log3 ou S-Log2). Os parâmetros sem fórmula pública (mapeamento de tom "DaVinci", Film Look Creator, aberração cromática, desfoque radial) já estão calibrados por uma referência do DaVinci (um clipe da FX30, diferença média de 3 a 4 em 255 no centro). Não recalibre sem um novo par de referência.

Precisa de numpy e de `ffmpeg`/`ffprobe` no PATH. `auto`, `luz` e `conferir` precisam também do OpenCV (`pip install numpy opencv-python-headless`), de preferência num ambiente virtual fora da pasta da skill. `quadro`, `folha` e `video` rodam em qualquer Python com numpy depois que o json está medido. Não abra nem controle o DaVinci Resolve.

## Regra principal: espaço de trabalho

Toda a correção acontece dentro de DaVinci Wide Gamut / DaVinci Intermediate, na ordem da árvore:

1. Conversões de entrada puras (sem mapeamento de tom nem de gama): S-Gamut3.Cine / S-Log3 (FX30) ou S-Log2 (a6500) -> ARRI Wide Gamut 3 / LogC3 -> DaVinci Wide Gamut / DaVinci Intermediate.
2. Só então, em DWG / DaVinci Intermediate: exposição, balanço de branco, contraste (curvas), saturação, mixer paralelo (altas luzes e pele), detalhe de meios-tons, Film Look (contraste, joelho das altas luzes, saturação subtrativa), aberração cromática, desfoque radial e qualquer outro ajuste pedido.
   - Ajustes de luz (exposição em stops no nó B1; temperatura e tint no nó B2 Balance) são ganhos em luz linear (gama linear) nas primárias do DaVinci Wide Gamut: decodificar o DaVinci Intermediate, multiplicar e codificar de volta.
   - Curvas, contraste, saturação, saturação subtrativa, qualificadores e máscaras de luminância trabalham sobre o sinal codificado em DaVinci Intermediate (0 a 1; cinza médio = 0,336).
3. Por último a saída: DWG / DaVinci Intermediate -> Rec.709-A (`D1_odt.gama`: `rec709a`; `srgb` só para ver um quadro na tela), com o mapeamento de tom calibrado.

Só duas coisas acontecem antes da árvore, no log como a câmera gravou, e as duas consertam defeito da câmera, não criam look: a limpeza de ruído (`A0_limpeza`) e o tom do preto (`A0_tom_do_preto`).

Nunca aplique ajuste de cor no S-Log original, no LogC3, nem depois da saída em sRGB/Rec.709. Um ajuste novo vira uma função nova entre as etapas B e C do script, operando em DWG / DaVinci Intermediate, com os valores no json.

## Passo a passo

1. **Identifique a câmera e copie o modelo dela.** A FX30 grava curva e gamut nos metadados; a a6500 só o modelo:
   `tail -c 3000000 CLIPE | strings | grep -iE "modelName|CaptureGamma|ColorPrimaries"`. Sem metadado, 10 bits 4:2:2 é FX30 e 8 bits 4:2:0 é a6500. Se o clipe já veio colorido, pare: a cor sairia dobrada.
   Copie `assets/cor_fx30.json` ou `assets/cor_a6500.json` para a pasta do vídeo como `cor_<clipe>.json` e preencha:
   - `entrada.arquivo` e `saida.arquivo`.
   - `entrada.trechos`: `[[quadro_inicial, quadro_final], ...]` com o que o corte usa. Sem isso, a medida inclui claquete, preparo e saída de cena.
   - `entrada.girar`: `transpose=2` (ou `1`) só se o clipe vertical veio deitado e sem marcação de rotação.
   Nunca edite o modelo da skill. Todos os comandos usam `--config <esse json>`; as saídas ficam ao lado dele.
2. **Confira a entrada** com ffprobe: resolução, taxa de quadros, rotação, bits, matriz e faixa marcadas.
   Para a FX30: decodifique com matriz BT.709 e faixa completa (`entrada.faixa: "pc"`), como o modelo já vem. Vídeos verticais trazem rotação de 90 graus no arquivo; o script aplica a rotação e grava já em pé, sem a marcação.

   Para a a6500:
   - **Faixa.** A câmera costuma marcar faixa limitada, mas grava o S-Log2 usando os códigos acima de 235. A fórmula do S-Log2 espera o valor de código inteiro (0 a 255 = 0 a 1), então o modelo decodifica com `entrada.faixa: "pc"` (sem expandir) e matriz BT.709. Se o clipe tiver sido exportado em faixa de vídeo (nada acima de 235), use `"tv"`.
   - **Conferência da curva.** `cor.slog2_para_linear` deve dar 0%, 18% e 90% de refletância para os códigos de 10 bits 90, 347 e 582.
   - **Pouca luz.** Na a6500, a roupa preta mostra granulado colorido quando o B1 sobe; a limpeza e a verificação cuidam disso. Se mesmo assim reprovar, relate: não suba o rosto à custa do preto.
   - **8 bits.** O material tem menos gradação: olhe céus e paredes lisas na folha de prova e avise se aparecer faixa de cor (banding); se aparecer, proponha pontilhamento (dither) na gravação. A saída continua em 10 bits para não perder mais gradação.
3. **`cor.py auto --config cor_<clipe>.json` mede e decide tudo**, lendo o próprio vídeo. Não existe valor padrão: nenhum valor de outro clipe deve ser reaproveitado. A ordem é: câmera, exposição, limpeza, tom do preto, balanço, curva (só se precisar) e luzes.

   **Câmera: ajuste único ou curva.** O script compara o fundo em poucas amostras e grava `modo` e `motivo` em `exposicao_por_quadro`:
   - `fixo`: câmera e luz paradas. Um ajuste para o take inteiro, sem medir quadro a quadro. O rosto varia um pouco porque a pessoa se mexe; isso é natural e não se corrige.
   - `curva`: câmera andando ou luz mudando. A exposição acompanha o take (passo 4).
   - `modo_manual: true` mantém o modo escrito à mão; use só se o fundo enganar o script (tela ligada, janela, rua) e escreva o motivo.

   **Exposição (nó B1).** Pele dos rostos em **46,5 IRE**, cada rosto entre **42 e 52**, medidos na imagem final sem os efeitos de borda. É o alvo da receita.
   - Só a pele mede o rosto: nada de mediana da imagem, histograma ou pico do waveform. Luzes, reflexos e áreas estouradas na gravação ficam de fora (`corte_clipping`, `percentis`).
   - **O rosto não decide sozinho.** No fim do `auto`, rosto, claros e pretos são resolvidos juntos no nó `B7_luz`: claros (p98) até 84 IRE, por um fator que só age acima do meio-tom, e preto assentado perto de 6 IRE. Se não couber tudo, o rosto desce dentro da faixa antes de a parede achatar.
   - Vários rostos: vale a média. Se houver rosto fora da faixa, siga o de quem fala e relate os números.

   **Limpeza de ruído (`A0_limpeza`).** Duas partes: média leve de luma com os quadros vizinhos, só onde a diferença é de cerca de 2 códigos (mão em movimento não deixa rastro); e, só em áreas escuras grandes (roupa preta), o croma é alisado e preso perto do tom da própria roupa.
   - O que é "escuro" sai da exposição medida, não de um código fixo, e muda por câmera.
   - Roupas escuras de cores diferentes no mesmo quadro: o croma não é preso, para não trocar a cor delas.
   - **Nunca faça média temporal no croma**: arrasta a cor da mão para a roupa. Testado e reprovado.

   **Tom do preto (`A0_tom_do_preto`, também `cor.py tom`).** A a6500 às vezes troca o tom dos escuros no meio da fala, de azulado para arroxeado, em poucos quadros; já vem da gravação. O script mede a roupa preta em **todos** os quadros usados, porque 7 amostras não pegam uma troca de 3 quadros.
   - Salto até 0,35 código: não mexe em nada. Acima disso, com câmera parada, traz cada quadro de volta ao tom mais comum do take. Com câmera andando, só reprova: o que muda pode ser a cena.
   - A câmera desloca todos os escuros juntos, cada vez menos até os claros. A correção segue esse mesmo peso (`peso_luma`), sem máscara de roupa: cabelo, barba e sombra do rosto voltam junto, sem mancha nem contorno. Não troque por máscara na camisa.

   **Balanço de branco: temperatura e tint (nó B2 "Balance").** O ajuste é feito dentro do nó Balance, em gama linear: ganhos por canal em luz linear nas primárias do DaVinci Wide Gamut (`B2_balance.ganho_rgb`), nunca na saída nem sobre o sinal em log. Não existe ganho de tint fixo em lugar nenhum; o `ganho_rgb` da saída (`D1_odt.tom`) fica em 1/1/1. Critério em `balanco_automatico`, nesta ordem de prioridade:
   1. **A pele manda.** A pele dos rostos precisa ficar natural: matiz dentro da faixa de **113 a 125 graus** (alvo 119, o valor da pele na referência do DaVinci), medido na imagem final. Se os brancos pedirem uma correção que tire a pele dessa faixa, a pele vence.
   2. **Depois, os brancos do local.** Paredes, teto e objetos brancos devem ficar neutros. Só contam áreas claras, quase sem croma, não estouradas e sem matiz de pele (mãos, madeira e tecidos bege ficam de fora). Dentro da faixa natural da pele, são os brancos que decidem a temperatura e o tint.
   - Luzes e áreas estouradas não servem de referência de branco.
   - Sem rosto: o balanço usa só os brancos. Sem brancos: usa só a pele. Sem nenhum dos dois: use o balanço da cena vizinha no mesmo ambiente.
   - Depois do balanço o script mede a exposição de novo, porque os ganhos mudam a luminância.

   **Confira sempre a seleção.** Abra `cor_prova/selecao_pele_e_brancos.png`: verde é a pele medida, azul são os brancos medidos. Se o verde pegou algo que não é pele de rosto, ou se nenhum rosto foi achado, rode `auto` de novo com `--rostos "x0,x1,y0,y1;x0,x1,y0,y1"` (frações do quadro, de 0 a 1, olhando um dos `cor_prova/exposicao_*.png`). Se o azul pegou algo que não é branco de verdade (parede colorida, roupa), reduza `brancos_croma_max`.

   Não mude os alvos nem as faixas por conta própria. Clipe sem rosto e sem branco (mãos, porta, objeto): ponha `"automatica": false` / `"automatico": false` e copie exposição e balanço da cena vizinha no mesmo ambiente, conferindo num quadro lado a lado com ela.
4. **Curva de luz, só no modo `curva`.** O `auto` já roda; `cor.py luz --config cor_<clipe>.json` refaz, e recusa clipe em modo `fixo`. Mede a pele no log original, porque depois da cor a curva de tom esconde a variação, e grava em `exposicao_por_quadro` quanto somar ao B1 em cada quadro. Corrige 85% da variação, suavizada em 0,9 s, para a luz ainda parecer natural e não piscar.
   - Um take contínuo é uma medição só, mesmo que o corte mude o enquadramento dentro dele: curvas separadas criam degrau de luz na emenda. Takes do mesmo vídeo têm cada um o seu json e o mesmo alvo.
   - Sem rosto em pelo menos 40% das leituras, a curva segue a luz da cena e corrige só 35%.
   - Take com mais de 1 minuto usado: ponha `passo_s` em 0,25 para medir na metade do tempo.
   - Leia a linha "a medida varia X -> Y". Se `desvio_stops` encostar em 1,2, veja o quadro: costuma ser detecção errada ou alguém saindo da luz.
5. **Verificação obrigatória: `cor.py conferir --config cor_<clipe>.json`.** Mede a imagem final, com as bordas, em resolução cheia e em 7 amostras espalhadas pelos trechos usados. Limites em `verificacao`:

   | Medida | Limite | Exemplo reprovado | Exemplo aprovado |
   |---|---|---|---|
   | Rosto (IRE) | 42 a 52 | 53,6 a 54,6 | 45,3 a 47,6 |
   | Claros, p98 (IRE) | até 86 | 88,3 a 88,8 | 84,0 |
   | Distância dos claros ao teto (IRE) | mínimo 5 | 4,3 a 4,7 | 6,1 a 6,2 |
   | Área encostada no teto | até 1% | 0 | 0 |
   | Preto, mediana (IRE) | 1,5 a 8 | 8,1 a 10,5 | 3,7 a 5,5 |
   | Preto, 5% mais escuro (IRE) | até 3 | 1,3 a 2,4 | 0,7 a 1,2 |
   | Granulado do preto, luz | até 1,45 | 1,5 a 1,9 | 0,6 a 0,8 |
   | Granulado do preto, vermelho | até 1,2 | 3,8 a 4,8 | 0,1 a 0,2 |
   | Granulado do preto, azul | até 1,05 | 2,2 a 2,6 | 0,1 a 0,2 |
   | Tom do preto, maior salto em todos os quadros (código) | até 0,35 | não medido | 0,23 |
   | Tom do preto entre amostras (vermelho menos verde, modo `fixo`) | até 1 | não medido | 0,3 |
   | Fundo entre amostras (IRE, modo `fixo`) | até 1 | não medido | 0,2 |

   - **Reprovou, não renderiza.** O `video` para se a verificação não existir, tiver reprovado ou for de outra cor (qualquer valor alterado exige conferir de novo). Corrija a cor; não afrouxe o limite para passar.
   - O granulado é medido no quarto mais liso da roupa preta, porque dobra, cinto e rodapé são desenho, não ruído.
   - "Sem medida" não é aprovação: sem roupa preta grande no quadro, o preto não é medido, e a olhada decide.
   - **Depois, olhe os quadros `conferir_*.png` a 100%**: roupa preta, parede, testa e borda do braço. Número bom com imagem feia é reprovado. Veja também 3 a 5 s em movimento (pontos piscando no preto, rastro na mão).
6. **Folha de prova.** `cor.py folha --config cor_<clipe>.json` monta `cor_prova/folha.jpg` com original | resultado no começo, meio e fim dos trechos. Confira pele, branco da parede e bordas. Grade, persiana e linha clara fina perto do canto podem ganhar franja colorida do efeito de borda: mostre o quadro ao usuário antes de desligar.
7. **Vídeo.** Cor nova naquele cenário: mostre a folha, recortes a 100% da roupa preta, parede e rosto e um trecho em movimento, e espere o OK, a menos que o usuário já tenha mandado seguir. Cenário já aprovado segue direto. `cor.py video --config cor_<clipe>.json` processa o clipe; `--inicio N --quadros N` processa um trecho; `--prova` libera um trecho curto antes da verificação.
   - Em montagem própria, importe `cor`, chame `cor.exigir_conferencia(cfg)` antes de tudo, leia o bruto com `cor.filtro_limpeza(cfg, cor.sondar_entrada(cfg))` no começo do filtro do ffmpeg (com 8 quadros de sobra antes do trecho) e use `cor.processar(img, cfg, n=quadro_no_clipe)`. Sem `n`, a curva de luz não entra.
   - Aplique a cor depois do recorte ou do zoom e antes de legenda, desenho e print: as bordas precisam cair na borda do quadro final, e gráfico não leva cor de câmera.
   - Render longo pode ir para uma máquina remota, com `scripts/cor.py` e o json já medido (ver a skill `render-remoto-na-modal`, se instalada).
8. **Confira o resultado.** Meça a pele em quadros do arquivo renderizado: estável dentro do take e entre cortes, dentro da faixa. Compare duração e número de quadros com o corte anterior.

## Chaves úteis do json

- `C3_chromatic_aberration.ligado` e `C4_radial_blur.ligado`: efeito de borda. Ficam `true`; desligue só no vídeo em que o usuário pedir.
- `D1_odt.gama`: `rec709a` (padrão) ou `srgb`.
- `A0_limpeza`: limpeza de ruído no log. `B7_luz`: claros, pretos e saturação das sombras, decididos pelo `auto`.
- `A0_tom_do_preto`: salto medido, quadro em que ele cai e a correção por quadro, quando houver.
- `verificacao`: limites do `conferir`. `conferencia`: o resultado gravado por ele; não edite à mão.
- `exposicao_automatica`: alvo e faixa da pele do rosto em IRE, corte de clipping e número de quadros amostrados.
- `exposicao_por_quadro`: modo `fixo` ou `curva`, com o motivo, e a curva de luz quando houver.
- `balanco_automatico`: alvo e tolerância do matiz da pele, critério dos brancos e pesos.
- `enquadramento`: zoom 1,0 por padrão (enquadramento não é cor); `aplicar_no_video` liga o recorte.
- `saida`: codec, formato de pixel e número de processos. A saída é HEVC de 10 bits em faixa limitada, com as marcações de cor certas e o áudio copiado sem recodificar (em `.mov`, porque o áudio da câmera é PCM).

## Com um par de referência do DaVinci

Opcional. Se você tiver o mesmo quadro em dois PNGs (original decodificado e com a cor do DaVinci), preencha `referencia` na cópia do json e rode, nesta ordem: `cor.py zoom`, `cor.py calibrar` (centro: tom e Film Look) e `cor.py calibrar --bordas` (C3, C4 e suavidade da máscara). Informe a diferença média por canal antes e depois. Confira primeiro que o quadro extraído do vídeo bate com o PNG original: o índice do quadro pode diferir em um.

## Onde foi testada, e onde não

- a6500, câmera parada, 15 trechos: modo `fixo`, aprovada nas medidas.
- FX30 (câmera andando, duas pessoas): modo `curva`, a variação do rosto caiu de 1,35 para 0,28 ponto, aprovada nas medidas.
- a6500, câmera parada, só para o tom do preto: salto de 0,71 código caiu para 0,11; entre amostras, de 1,8 para 0,3.
- Não testada: rosto em contraluz forte, pele escura, cena sem rosto e comparação nova com o DaVinci. Nesses casos, olhe mais e confie menos nos limites.
