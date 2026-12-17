# Aprender com edições finalizadas

Usar quando o usuário devolve uma montagem manual e pede que a skill aprenda com ela. O objetivo é extrair decisões transferíveis, mantendo rastreável o que foi observado e o que é interpretação. A preferência demonstrada em uma peça é uma referência contextual, não um novo padrão obrigatório para toda marca ou formato.

## 1. Evidência e comparação

Guardar no projeto os hashes do render, XML e log de tradução; resolução, fps, áudio, duração declarada da sequência, último quadro de conteúdo e fim efetivo do arquivo. Conferir correspondência por eventos reconhecíveis no começo, meio e fim. Um nome `v1` pode designar uma edição posterior; versões se distinguem pelo conteúdo e assinatura.

Cruzar quatro camadas:

| Camada | O que comprova | Limite |
|---|---|---|
| Render | Composição e resultado exportado | Não revela toda a implementação editável |
| XML | Cortes, fontes, trilhas, transformações e parâmetros exportados | Plugins, templates, máscaras e efeitos podem se perder |
| Log de tradução | Perdas conhecidas do intercâmbio | Ausência de aviso não garante equivalência visual/sonora |
| Montagem anterior + transcrições | O que foi retirado, mantido, substituído ou deslocado | ASR pode normalizar erros e ter timestamps imprecisos |

Resolver IDs completos de arquivos e sequências. Dois arquivos com o mesmo basename podem ser imagens diferentes; identificar por path/ID/hash. Em sequências aninhadas, intersectar a janela usada pelo pai e mapear para a fonte com a taxa correta. Separar cortes editoriais de divisões contínuas da mesma fonte e componentes L/R de faixas lógicas. Não contar três itens A/V como três decisões editoriais.

No FCP XML, `start/end = -1` pode remeter às transições adjacentes; não converter automaticamente para tempo negativo, zero ou mídia ausente. Resolver alinhamento e handles antes de medir ocupação. Retiming e time remap exigem mapa próprio; não tratar `in/out` de um clipe acelerado como tempo bruto linear. Se o perfil não estiver implementado, marcar a medição como não resolvida.

Fazer uma visão compacta de toda a estrutura e depois inspecionar temporalmente os eventos relevantes: entrada, desenvolvimento, pico, troca e saída. Para análise profunda, usar filmstrips que cubram a ação, com resolução temporal compatível; flashes e transições curtas podem exigir todos os quadros da janela. Um frame isolado não comprova easing, fluidez ou sincronismo. Registrar cobertura real, sem chamar amostragem de inspeção de cada quadro.

## 2. Compressão editorial antes da compressão de pausas

Separar a limpeza de erro/recomeço da redução de conteúdo correto. Só reduzir conteúdo válido quando o escopo permitir síntese editorial. Um pedido de correção pontual não autoriza resumir a peça.

Comparar por fonte e intervalo e classificar cada remoção: erro, pausa, exemplo repetido, explicação secundária, interação dispensável ou ideia essencial. Registrar o que continua sustentando o argumento final. Uma estrutura possível é **objeção concreta → resposta → condição/limite → mecanismo suficiente → fechamento**; adaptar ao conteúdo.

Critérios de decisão:

- Um exemplo que repete a mesma objeção pode sair antes de se acelerar a fala.
- Se a resposta já está clara, uma introdução conversacional pode atrasar a apresentação do tema.
- Uma explicação lateral pode ser omitida quando não é necessária à compreensão da ideia mantida. Preservar condições, exceções, sujeito e alcance da afirmação.
- `Isso`, `esse`, `porque`, `mas`, `então` e perguntas precisam continuar tendo referente e resposta depois das remoções.
- Não confundir remoção editorial com palavra amputada. Comparar ASR original e final e conferir a borda acústica quantizada; atribuição de palavra por timestamp aproximado não prova corte de fonema.
- Reaplicar os gates de recomeço e de bordas em cada encontro novo. Música ou apoio visual não corrigem uma fala quebrada.

Medir duração anterior/final, intervalos significativos, mediana e maiores permanências para descrever a peça, nunca para impor uma redução percentual ou corte a cada N segundos. Distinguir duração de fala, duração do plano visível e tempo de leitura do apoio. Um trecho falado longo pode ter composição em evolução sem precisar de novo corte na voz.

## 3. Escolher a forma do apoio pela função

Planejar cada apoio com: ideia/palavra de ancoragem, função, modo de composição, intervalo, foco visual protegido, transição e papel do áudio. A decisão não começa por preencher intervalos vazios.

| Necessidade | Composição possível | Verificação |
|---|---|---|
| Tornar a objeção concreta no primeiro instante | Antecipar uma demonstração como abertura, com a voz original | A antecipação não pode sugerir um fato ou resultado inexistente |
| Mostrar um detalhe pequeno sem perder a expressão | Lupa acompanhando a região, contorno discreto e ligação única | Alvo estável, sem tapar olhos, boca, mão relevante ou rosto |
| Explicar um objeto/processo mantendo a conversa | Tela dividida: detalhe acima, pessoas abaixo | Reenquadrar ambas as regiões; preservar gesto, olhar e legibilidade |
| Exibir foto de referência | Card recortado, bordas consistentes, fundo atenuado | Atenuação só durante a leitura; reservar uma região que não esconda o gesto essencial |
| Localizar vários pontos | Marcadores/setas associados aos pontos | Quantidade e direção derivam do que é mostrado, não de decoração |
| Tornar um mecanismo abstrato compreensível | Ilustração ou animação em tela inteira ou dividida | Separar ilustração de registro real e de comprovação de resultado |
| Dar ênfase a uma frase ou cobrir uma emenda | Punch-in ou mudança de enquadramento | Escala relativa, resolução disponível, eixo e tamanho do rosto coerentes |

Imagens de antes/depois e simulações não viram evidência real por aparecerem no render. Preservar proveniência e função ilustrativa no projeto; não transportar contexto de um cliente para a skill.

Não copiar percentuais de escala entre resoluções: 50% de uma fonte 4K, 100% de uma sequência 1080p e 150% de outra fonte não representam o mesmo enquadramento. Em nest, considerar transformações internas e externas. Medir o resultado visível.

Uma foto nítida pode ser mais útil que um motion. Uma animação de fonte pequena pode comunicar o mecanismo, mas o crop e a ampliação precisam ser avaliados no tamanho final. Se houver aceleração, verificar se a ação ainda pode ser compreendida a 1×. Não acrescentar texto, legenda, zoom ou animação por obrigação quando a imagem e a fala já resolvem a informação.

## 4. Transições como pontuação

Usar corte seco para continuidade e microcortes; transição mais expressiva quando muda a representação, o bloco ou o ponto de vista. Uma família consistente pode unificar foto, demonstração, ilustração e fala. Isso não obriga a aplicar efeito em toda emenda.

Para film burn, flash ou light leak, conferir **ataque → pico de cobertura → troca → liberação**. O pico pode encobrir a troca entre planos; alinhar pelo render, não só pelo início do arquivo. Duração total do asset é diferente da duração do branco quase total. Registrar qual imagem ou palavra fica escondida durante o pico.

Medir antecipação do efeito em relação ao corte e saída após ele. Conferir eventuais diferenças entre áudio e imagem da transição: podem ser deliberadas, não são erro automaticamente. Evitar aumentar o número de flashes só para cumprir cadência. Ler o log: um light leak em MOGRT pode aparecer corretamente no MP4 e não sobreviver ao XML.

## 5. Som em camadas

Separar voz, música e eventos pontuais. Identificar a função de cada som: sinalizar entrada de card, mudança de bloco, saída/retorno ou ação interna. Um clique curto pode marcar a entrada de setas; um pop pode marcar o retorno à cena; a trilha contínua sustenta a peça enquanto a imagem muda. São possibilidades contextuais, não presets obrigatórios.

Registrar arquivo, intervalo, ganho e envelopes exportados, faixa lógica e se há EQ/dinâmica disponível. Ganho de clipe em dB não equivale a LUFS nem mede sozinho a relação música/voz. Nome de faixa não prova gênero, instrumentação, BPM, caráter emocional ou sincronização com batida. Só afirmar características percebidas quando houve audição real.

Conferir no áudio final:

- voz em todas as emendas, inclusive sob B-roll; áudio dos assets gerados não deve somar fala duplicada sem intenção;
- música e SFX em relação à voz nas passagens mais densas, não apenas no começo;
- loudness integrado, variação e pico verdadeiro com método/ferramenta registrados; não aprovar apenas por atingir um valor integrado;
- transientes, clipping e headroom após AAC; picos positivos exigem revisão do master, mesmo com loudness integrado plausível;
- início e fim da trilha, crossfades, cortes internos e relação com o último quadro útil.

Depois de recortes manuais, keyframes herdados podem continuar no tempo da fonte antiga, fora das novas bordas. A presença de um filtro `Audio Levels` não comprova fade em cada emenda atual. Conferir a posição de cada envelope contra o `in/out` efetivo e a forma de onda final; não declarar click somente porque não há fade explícito.

Sem audição disponível, produzir análise estrutural/quantitativa e explicitar a limitação. Não afirmar mix agradável, ausência de distorção, inteligibilidade perfeita ou batida sincronizada a partir de metadados/ASR. Não inventar avaliações auditivas para fechar checklist.

## 6. Cor e compatibilidade

Comparar luminosidade, balanço, contraste de pele e enquadramento entre take original, derivado e apoio. Um derivado pode precisar de correção diferente em cada ocorrência para se integrar à montagem. O aprendizado é harmonizar a transição, não copiar a exposição ou LUT de outro vídeo.

Presets com vários filtros ou blobs proprietários não autorizam inferir o efeito total somando parâmetros. Registrar os valores legíveis como implementação declarada e usar o render como evidência de aparência. Presença de um filtro não garante que ele teve efeito perceptível.

Listar perdas de exportação por clipe e intervalo. Não declarar reconstrução fiel se máscaras, bordas, blend mode, MOGRT ou EQ estiverem ausentes. Em futura entrega que exija fidelidade, preservar o projeto nativo ou usar derivados verificados para esses elementos, conforme o contrato; não converter tudo em vídeo achatado por padrão.

## 7. Validação e promoção do aprendizado

Antes de consolidar:

1. Conferir correspondência render/XML por marcos visuais e sonoros disponíveis; documentar divergências e tempos não resolvidos.
2. Revisar narrativa após remoções, incluindo conectivos e condições preservadas; recomeços e segurança acústica continuam com seus gates próprios.
3. Conferir entrada, leitura e saída de cada apoio, proteção de rostos/gestos, crop e escala relativa.
4. Conferir transições pelo resultado, incluindo pico, frame da troca e efeito sobre a informação.
5. Medir áudio final; separar implementação no XML de observação auditiva. Se não ouviu, declarar revisão auditiva não realizada.
6. Comparar último quadro útil, fim da voz, fim da música e fim do contêiner. Identificar cauda preta ou silêncio excedente; distinguir encerramento intencional de sobra de exportação antes de corrigir. Um fade musical pode ultrapassar o fim nominal da sequência.
7. Conferir log de tradução e identificar diferenças que impedem reproduzir o visual/som pelo XML isolado.
8. Separar **padrão reutilizável**, **escolha contextual**, **problema técnico a revisar** e **hipótese não confirmada**. Só o primeiro entra como procedimento geral; os demais ficam contextualizados no projeto.

O relatório do projeto deve incluir tabela temporal, comparação antes/depois, evidências de áudio/visual, limites e um mapa `observação → decisão → quando aplicar → como verificar`. Atualizar a referência existente quando o mesmo princípio já estiver documentado. Não guardar nomes, mídia, transcrições ou estado do cliente na skill. A atualização da documentação não significa que um novo detector automático foi implementado.
