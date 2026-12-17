---
name: b-roll-com-higgsfield
description: "Gera b-rolls no Higgsfield para cortes de vídeo: escolhe o modelo por cena (Kling 3.0 para cenas simples sem o apresentador, Seedance com personagem de referência para cenas com ele), controla créditos e integra os clipes na edição. Use quando o pedido incluir b-roll, cenas geradas ou imagens de apoio feitas com IA."
---

# B-roll com Higgsfield

Use quando um corte precisar de imagem de apoio gerada por IA. Precisa de uma conta no [Higgsfield](https://higgsfield.ai) com créditos, conectada ao agente ou aberta no navegador dele. A geração gasta créditos: combine o limite com o usuário antes de começar.

## 1. Escolher o modelo por cena
- Liste as cenas antes de gerar qualquer coisa, com tempo, tela (cheia ou dividida) e descrição.
- Antes de gerar, veja se uma imagem real, uma cena já pronta ou um desenho resolve.
- Cena simples, sem o apresentador (objeto, ambiente, símbolo): use **Kling 3.0**. Fazer isso no modelo com personagem gasta créditos sem ganho.
- Cena em que o apresentador aparece: use **Seedance** com o personagem dele como referência.
- Se o usuário nomear um modelo para uma cena, siga o pedido.
- Motion graphics não usam Higgsfield: faça na edição, com a skill `motion-tipografia-video`.

Modelos mudam de nome e de versão. Confira o que existe na conta antes de prometer um resultado.

## 2. Personagem de referência
- Só crie ou use um personagem com a imagem de uma pessoa que autorizou esse uso.
- Localize na conta o personagem do apresentador e use-o nas cenas em que ele aparece.
- Essas cenas são ilustrativas: o apresentador não fala nelas, então a fala gravada não muda.

## 3. Parâmetros de partida
- Seedance: 720p, vertical, sem som, 4 s.
- Kling 3.0: vertical, de 3 a 5 s.
- De 4 a 6 b-rolls por corte e no máximo 2 refações por cena. Passou disso, peça o OK do usuário.
- Gere uma cena por vez, confira e só então passe à próxima. Anote os créditos do primeiro clipe e use esse número para estimar o resto.

## 4. Montar na edição
- Tela cheia: o b-roll ocupa o quadro inteiro.
- Tela dividida: o apresentador fica em cima e a legenda vai para a altura do peito, para não cobrir o rosto.
- O b-roll não deve entrar muito antes da palavra que ele ilustra. Se entrar, ajuste o ponto ou registre o motivo.
- Use uma direção de movimento por cena, sem ir e voltar.

## 5. Legendas e letterings
- Escreva nomes próprios na grafia que o usuário confirmou.
- Cada lettering termina de entrar e fica parado tempo suficiente para ler.
- Confira a legenda inteira contra a transcrição, não só a palavra corrigida.
- Padrão sugerido: sem sombra, véu ou faixa escura atrás do texto. É uma escolha de estilo; troque se o usuário preferir outra.

## 6. Conferência antes de entregar
- Transcreva o vídeo final e compare com a fala planejada: nenhuma palavra faltando, repetida ou fora de ordem.
- Confira o áudio: pico de até -1 dB.
- Confira por quadros: lettering legível, b-roll sem cortar palavra, legenda fora do rosto.
- Procure defeito de geração: mãos, texto inventado, objeto que muda de forma.
- Use a skill `conferencia-visual-antes-de-entregar`.
- Diga na entrega o que não foi conferido.

## 7. Entrega
- Salve como arquivo novo, separado do material bruto. Nunca sobrescreva o original nem versões anteriores.
- Informe o link ou caminho, o que foi feito, os créditos gastos e as dúvidas.
- Não publique, não envie a cliente e não marque como aprovado sem autorização explícita.

## 8. Confirmar com o usuário
- Vídeo com avatar ou voz gerados por IA: peça o OK ao texto falado exato **antes** de gerar, porque a fala passa a ser atribuída a uma pessoa real.
- Roteiro com frase que não foi gravada: use só o gravado e avise a diferença.
- Logo ou arquivo que ainda vai chegar: adiante o restante, deixe o espaço reservado e espere o arquivo para renderizar.
