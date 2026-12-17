---
name: conferencia-visual-antes-de-entregar
description: Conferência visual de um corte antes de subir para revisão. Cada imagem, produto, site ou gravação de tela mostrado precisa bater com o que a fala diz naquele instante, e a captura de tela e a rolagem precisam estar fluidas, sem quadros repetidos. Use depois da revisão de fala e antes do upload de qualquer corte com inserção visual ou gravação de tela.
---

# Conferência visual antes de entregar

Resultado: nenhum corte sobe com imagem errada para o trecho ou com gravação de tela travada. A fala (bastidor, recomeço, repetição, pausa) fica na seção "Padrões de edição para vídeo falado" da skill `video-use`; esta skill cobre só o que se vê.

Precisa de `ffmpeg`, `ffprobe` e Python 3. `scripts/repetidos.sh` só lê o vídeo. Para procurar dados pessoais em tela, use um leitor de texto em imagem (OCR), como o Tesseract.

## Quando usar
- O corte tem imagem, foto de produto, print, site ou gravação de tela/rolagem além do rosto falando.
- Depois da revisão de fala e do render, antes do upload.

## Passos
1. **Inventário.** Liste cada inserção do render: início, fim, arquivo de origem e a frase que a fala diz nesse intervalo (pela transcrição do render). Grave em `conferencia_visual.md` na pasta do vídeo.
2. **Inserção contra fala.** Para cada inserção, extraia um quadro do meio e outro perto do fim e olhe os dois: `ffmpeg -ss <segundos> -i corte.mp4 -frames:v 1 -y q_<segundos>.jpg`. Pergunta: o que está no quadro é o que a frase cita naquele instante (produto, nome, número, tela, lugar)? Marque `OK`, `TROCAR` ou `DUVIDA`. Arquivo que não é do item citado (outro produto, outro cliente, outro vídeo) é `TROCAR`.
3. **Gravação de tela e rolagem.** Para cada trecho:
   - `ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate,avg_frame_rate -of csv=p=0 trecho.mp4`: os dois valores devem coincidir. Diferença indica taxa de quadros variável.
   - `scripts/repetidos.sh trecho.mp4 [inicio fim]`: mostra a porcentagem de quadros repetidos. Medido em vídeo sintético: movimento contínuo a 30 fps deu 0%; o mesmo movimento capturado a 8 fps e esticado para 30 deu 73%.
   - Em rolagem ou movimento contínuo, mais de 10% repetido é captura travada. Esse limite é um ponto de partida, medido só em vídeo sintético: ajuste com o seu material e anote o valor que funcionou. Página parada de propósito repete quadro; meça só enquanto há movimento.
   - Olhe também 3 quadros seguidos do trecho: rolagem a saltos aparece ali.
4. **Decida cada achado.**
   - `TROCAR`: troque pela imagem certa ou remova a inserção.
   - `DUVIDA`: pergunte a quem pediu o vídeo antes de subir.
   - Captura travada: refaça a captura (taxa de quadros acima da do render, sem pausa de carregamento) ou simplifique o movimento. Não suba um trecho que você mesmo achou ruim.
   - No máximo 3 rodadas por entrega; depois disso, pare e pergunte a quem pediu.
5. **Passada no vídeo inteiro.** Monte folhas de quadros do MP4 final, do primeiro ao último segundo, e confira:
   - trecho longo só com a pessoa falando, havendo material de apoio;
   - texto com contraste em todos os quadros em que aparece, no estilo combinado com o usuário;
   - legenda repetindo o que a tela já escreve;
   - imagem ou desenho que vai e volta, treme ou some antes de ser entendido;
   - último quadro: termina como combinado (padrão destas skills: na última fala, sem cartela nem logo);
   - dado pessoal em tela: OCR em todos os quadros, não por amostra, e cobertura só do dado;
   - leitura em 360 x 640.
6. **Registre.** Em `conferencia_visual.md`: por inserção, veredito e decisão; por captura, taxa de quadros e porcentagem repetida. No relatório da entrega: inserções conferidas, trocas feitas, capturas refeitas.

## Como saber que deu certo
- `conferencia_visual.md` tem uma linha por inserção, todas `OK` ou com decisão anotada.
- Nenhuma captura acima do limite sem decisão anotada.
- A skill só lê e confere. Não publica, não envia, não marca nada como aprovado.
