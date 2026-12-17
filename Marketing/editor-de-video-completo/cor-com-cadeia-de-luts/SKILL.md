---
name: cor-com-cadeia-de-luts
description: "Aplica uma cadeia de LUTs numerados (1 a N) na ordem, com a exposição medida no rosto e ajustada quadro a quadro, na faixa de entrada que o LUT espera. Use ao colorir brutos em log que chegam com uma cadeia de LUTs da equipe, do cliente ou comprada pelo usuário."
---

# Cor com cadeia de LUTs

Um LUT é uma tabela que troca cada cor de entrada por outra. Use esta skill quando a cor for uma cadeia de LUTs numerados, aplicada em ordem, com a exposição ajustada ao longo de cada tomada. Trabalhe sempre em cópias: o bruto e os cortes anteriores não são alterados.

## Antes: precisa mesmo de LUT?
- Confirme se o bruto já veio colorido (nome, pasta, um quadro de cada clipe, quem entregou). Se veio, não aplique LUT, conversão nem curva: a cor sai dobrada e a pele avermelha.
- Se está em log, leia a curva nos metadados da câmera, clipe por clipe: S-Log2 e S-Log3 podem vir misturados no mesmo vídeo.
- Se não houver cadeia, use a conversão oficial do fabricante da câmera como ponto de partida. Esta skill fica para quando alguém mandar a própria cadeia numerada.
- Os LUTs não acompanham a skill. Use só arquivos que o usuário tem direito de usar e não os redistribua.

## Procedimento

1. **Inventariar a cadeia.**
   - Liste os arquivos e confirme a numeração de 1 a N. Extraia pacotes em pasta própria e vazia, nunca na origem.
   - Leia o nome e o cabeçalho de cada .cube (TITLE, LUT_3D_SIZE, DOMAIN) e anote a entrada esperada (log e gamut) e a faixa.
   - Se a entrada esperada não estiver clara, não aplique no lote: teste em um quadro e registre a hipótese como hipótese.
   - Pare e pergunte se faltar algum número da sequência ou se não houver camada de exposição identificável. Aplicar a cadeia com a entrada errada dobra a conversão e estraga a pele.

2. **Medir o material.**
   - Rode ffprobe no bruto: codec, pix_fmt, color_range, color_transfer e color_primaries.
   - Se o material estiver em faixa cheia (pc/jpeg), siga a faixa que o LUT espera: se a cadeia foi feita para 16–235, converta antes ou declare a entrada como limitada; se o LUT espera faixa cheia, não converta. Na dúvida, teste as duas leituras em um quadro.
   - Motivo: numa cadeia feita para 16–235, em faixa cheia os pretos sobem e o contraste achata, porque a cadeia foi feita para a leitura em 16–235.

3. **Aplicar na ordem numérica.**
   - Encadeie 1 → 2 → ... → N como filtros em sequência ou passes separados. Nunca troque a ordem, pule um número ou aplique em paralelo.
   - Motivo: cada LUT recebe a saída do anterior.

4. **Ajustar a exposição quadro a quadro e o balanço por tomada.**
   - Meça a pele em cada quadro, no arquivo log original e antes de qualquer cor: detecte os rostos (por exemplo, com o [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), do OpenCV), tire barba, óculos e olhos da conta e anote a mediana em pontos acima do cinza 18%. Medir depois da cor esconde a variação, porque a curva comprime os claros.
   - Escolha um alvo único de pele para o vídeo. Com a saída em Rec.709, a pele perto de 55 a 62% na tela é um bom ponto de partida.
   - Monte a curva: correção = alvo − (mediana do take + 0,85 × desvio do quadro). Compense cerca de 85% da variação, não tudo, para a luz ainda parecer natural.
   - Suavize a curva em torno de 0,9 s, com um filtro de mediana antes: sem isso, um erro do detector vira pisca na imagem.
   - Ponha um teto por clipe para o fundo claro, porque um rosto parcial na borda faz a curva clarear demais.
   - Trate um take contínuo como uma medição só, mesmo que o corte mude o enquadramento dentro dele: curvas separadas criam degrau de luz na emenda.
   - Sem rosto (mãos, objeto, ambiente), siga a luz da cena vizinha e compense só uma parte da variação do quadro.
   - Aplique a correção em luz linear, no espaço de trabalho. Se a cadeia só aceitar a camada de exposição em LUT, dose a intensidade k entre 0 e 1 (negativa escurece, positiva clareia) e varie k ao longo do take.
   - Faça o balanço de branco por ambiente, em passos pequenos: desvio pequeno de temperatura já tinge a imagem.
   - Julgue sempre com a cadeia inteira aplicada, porque a camada depende das outras.

5. **Medir o resultado no quadro.**
   - Pele: meça mediana e p95 do rosto em todos os quadros do arquivo renderizado. O nível deve ficar estável dentro do take e entre cortes; quadro fora da faixa pede olhar a imagem, porque pode ser só rosto cortado ou barba.
   - Altas luzes: conte pixels com Y ≥ 252 em faixa limitada. Não deve haver área estourada. Valores levemente acima do branco em área suave são aceitáveis.
   - Paredes e fundos neutros: os três canais devem ficar próximos.
   - Motivo: sem medição, a diferença entre tomadas passa despercebida até alguém notar no vídeo pronto.

6. **Preservar o que não é câmera.**
   - Aplique a cor só na imagem da câmera, antes de gráficos, títulos, prints e legendas. Esses elementos são compostos depois.
   - Motivo: mudar a cor de print ou de texto altera a informação.

7. **Comparar antes e depois.**
   - Em take contínuo, mostre também o mesmo trecho com exposição fixa e com a curva, em 4 momentos.
   - Gere uma imagem lado a lado do mesmo quadro: versão anterior à esquerda, nova à direita, mesmo tamanho e legenda.
   - Motivo: é o jeito mais rápido de decidir a cor sem reler todos os números.

8. **Registrar os parâmetros.**
   - Salve um arquivo de ajustes por tomada, com a ordem da cadeia, a curva de exposição, k, temperatura, tint, faixa de entrada e a hipótese de entrada. Reaproveite nas outras peças do mesmo material.
   - Anote o md5 do arquivo final e a duração.

9. **Entregar em versão nova.**
   - Exporte como nova versão do corte e mantenha as anteriores. Confira que duração e enquadramento batem com o corte anterior.
   - Não marque como aprovado, não publique e não envie a ninguém. A decisão de cor é de quem pediu.

## Resultado esperado
- Pele natural e igual entre as tomadas.
- Nenhuma tomada estourada.
- Gráficos, prints e legendas sem mudança de cor.
- Versão nova, com as anteriores preservadas.
- Comparação antes e depois pronta para revisão.
- Se a origem ou a entrada da cadeia for incerta, o relatório diz isso e a cor fica marcada como hipótese.

## Verificação antes de reportar
- A ordem de aplicação é 1 a N, sem lacunas.
- A faixa de entrada foi declarada e conferida.
- Mediana e p95 da pele foram medidos em todos os quadros do resultado.
- Não há pixels com Y ≥ 252 em área de destaque.
- Gráficos e textos ficaram fora da correção.
- Duração e enquadramento batem com a versão anterior.
- O arquivo final tem md5 registrado e a imagem antes e depois está anexada.

## Exemplo de comando

Três LUTs em ordem, com leitura limitada (16 a 235) e interpolação tetraédrica, em um quadro de teste:

```bash
ffmpeg -ss 5 -i bruto.mp4 -frames:v 1 \
  -vf "scale=in_range=tv:out_range=pc,format=gbrp16le,lut3d=1.cube:interp=tetrahedral,lut3d=2.cube:interp=tetrahedral,lut3d=3.cube:interp=tetrahedral" \
  teste.png
```

Para material em faixa cheia, troque `in_range=tv` por `in_range=pc`. Alguns arquivos gravam a marcação de faixa cheia dentro do H.264 e ignoram esse parâmetro; nesse caso, acrescente `-bsf:v h264_metadata=video_full_range_flag=0` antes do `-i`. Compare as duas leituras antes de escolher. A skill não traz script pronto para a curva quadro a quadro: monte a sua com as medidas do passo 4.

## Segurança
- Ao ler .cube ou outros arquivos baixados, rode Python com -I numa pasta própria.
- Não apague, renomeie nem mova os brutos, e não altere o compartilhamento deles.
