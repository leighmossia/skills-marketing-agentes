---
name: ritmo-cortes-talking-head
description: Base de corte e enquadramento para vídeo falado (talking head, Reels, celular fixo). Define ritmo de jump cuts, punch-ins secos e pausas, a partir de referências medidas, e mede cortes e zooms de qualquer vídeo. Use quando o pedido for editar no estilo das referências, cortar mais dinâmico ou justo, aplicar zoom in e zoom out, ou estudar o ritmo de um vídeo de referência.
---

# Ritmo de cortes para talking head

Resultado: um corte com ritmo de Reel. Plano base estável, jump cuts que tiram respiração e erro, punch-in seco só na ênfase, e pausas curtas. A skill decide o ritmo. A mecânica de corte (EDL, VAD, render) continua na skill `video-use`, e o texto em tela na `motion-tipografia-video`.

## Quando usar
- O usuário pede uma edição "nesse estilo", "mais dinâmica", "corta mais justo" ou "com zoom in e zoom out".
- O usuário manda um vídeo de referência para aprender ritmo e enquadramento: meça com o script e grave um novo arquivo em `references/`.

## Referências
Leia antes de decidir o ritmo. Cada arquivo traz números medidos e a forma de aplicar.
- [references/ref1_talking_head_carro.md](references/ref1_talking_head_carro.md): 44,5 s, celular fixo no carro. Plano base médio, 2 punch-ins de cerca de 1,4x por menos de 1 s, jump cuts no mesmo enquadramento, gancho picado, vãos de fala de 80 a 190 ms, sem zoom lento.

Se o pedido citar uma referência, siga essa. Sem referência citada, use a mais próxima do material (mesmo tipo de cena e duração) e diga qual usou.

## Regras de base (ponto de partida; ajuste pelo material e anote)
1. **Plano base:** médio e estável, do peito para cima, cabeça no terço superior, com ar dos lados. Não mexa na câmera: sem zoom lento, sem movimento simulado.
2. **Jump cut no mesmo enquadramento:** a maioria dos cortes. Eles tiram respiração, erro e recomeço, e o salto da cabeça e do gesto já dá energia.
3. **Punch-in seco:** de 1,3x a 1,45x, com o rosto no quadro (o `zoom` do `render.py` corta pelo centro: se o rosto estiver fora do centro, faça o crop com deslocamento no ffmpeg), de 0,6 a 1 s, numa palavra de ênfase (número, virada, palavra-chave do gancho), e volta seca ao plano base. De 1 a 3 a cada 45 s. Nunca alterne zoom em todo corte.
4. **Distribuição:** gancho picado (2 a 3 cortes nos primeiros 5 s); miolo com planos de 3 a 6 s e até um plano longo enquanto a explicação flui; fecho com 1 ou 2 cortes curtos.
5. **Pausa depois do corte:** vão de fala de 80 a 190 ms entre frases. Corte sempre num vão de respiração, nunca no meio de palavra (segurança de corte da `video-use`).
6. **Ação física** (mostrar, abrir, servir): corte direto do gesto para o resultado.
7. **Escala do punch-in:** o crop tem de manter o rosto dentro da área segura, longe da legenda e do texto do topo. Com fonte 1080p, um punch-in de 1,4x perde nitidez: prefira bruto 4K ou limite a 1,3x.

## Fluxo
1. Leia a referência que se aplica e a transcrição. Marque as palavras de ênfase candidatas a punch-in (no máximo 1 a cada 15 s) e os pontos do gancho.
2. Monte o EDL na `video-use`. Para o punch-in, corte o trecho em três faixas (antes, ênfase, depois) e dê `zoom` de 1.3 a 1.45 só à faixa da ênfase; as demais ficam em `zoom` 1.0.
3. Renderize, faça a revisão de fala do corte e confira as pausas.
4. Meça o próprio corte com o script (abaixo) e compare com a referência: número de cortes, duração média e mediana dos planos, punch-ins e vão mediano.
5. No relatório, diga a referência usada, os números do corte e onde houve desvio de propósito.

## Script de medição
`scripts/medir_cortes.py video.mp4 --saida medida.json [--ignorar-topo 0.25] [--nitidez-min 2.5]`
- Precisa de `ffmpeg` e `numpy` (`python3 -m pip install numpy`, de preferência num ambiente virtual). Só lê o vídeo e grava o JSON.
- Devolve os cortes (tempo, nitidez do pico, escala do salto), os planos (duração, `escala_vs_base` em relação ao plano mais longo, zoom dentro do plano) e os vãos de fala.
- As escalas são estimativas por casamento de imagem. A pessoa se mexe, então as variações de ±0,03 são ruído. Gesto rápido de mão perto da câmera pode virar um falso corte, e um jump cut parado pode passar sem ser detectado. Confira cada corte com o quadro antes e o depois (folha de pares) antes de gravar números numa referência.
- Título fixo no topo atrapalha a medição: ajuste `--ignorar-topo`.

## Nova referência
1. Guarde o vídeo numa pasta do projeto, fora da skill, e anote de onde veio. Use a referência para aprender ritmo, não para copiar imagem, música ou texto.
2. Rode o script. Faça uma folha com o quadro antes e o depois de cada corte e confirme-os visualmente.
3. Grave `references/<nome>.md` no mesmo formato da ref1 (fonte, números, enquadramento, fala, texto, como aplicar), separando o que foi medido do que é hipótese. Revise a skill para incluir a nova referência.
