# Editor de vídeo completo

Onze skills para um agente que edita vídeo falado: corta pela fala, aplica ritmo, cor, texto em movimento e legenda, confere o resultado e renderiza. Cada pasta é uma skill. Copie a **pasta inteira**, porque várias trazem scripts e arquivos de apoio ao lado do `SKILL.md`.

Para planejar ou editar sem instalar nada, comece pelas skills mais simples em [editor-de-video](../editor-de-video).

## O que cada uma faz

| Skill | Para que serve | O que precisa |
| --- | --- | --- |
| [video-use](video-use/SKILL.md) | Base do conjunto: transcreve, escolhe tomadas, corta, legenda e confere | Python 3.10+, ffmpeg, chave da AssemblyAI |
| [ritmo-cortes-talking-head](ritmo-cortes-talking-head/SKILL.md) | Define ritmo, zoom seco e pausas, e mede cortes de qualquer vídeo | Python 3, numpy, ffmpeg |
| [conferencia-visual-antes-de-entregar](conferencia-visual-antes-de-entregar/SKILL.md) | Confere se cada imagem bate com a fala e se a gravação de tela está fluida | Python 3, ffmpeg, um leitor de texto em imagem (OCR) |
| [cor-com-cadeia-de-luts](cor-com-cadeia-de-luts/SKILL.md) | Aplica LUTs (tabelas de cor) numerados na ordem, com exposição medida no rosto | ffmpeg, OpenCV para achar rostos, os seus LUTs |
| [cor-sony-slog](cor-sony-slog/SKILL.md) | Receita de cor para bruto S-Log das Sony FX30 e a6500, sem DaVinci, com verificação antes do render | Python 3, numpy, OpenCV, ffmpeg |
| [motion-tipografia-video](motion-tipografia-video/SKILL.md) | Texto em movimento, cartelas e legenda palavra por palavra | Node.js 22+, Chrome, HyperFrames, Python 3, ffmpeg |
| [motion-designer](motion-designer/SKILL.md) | Faz a animação parecer feita à mão, não de modelo pronto | Um projeto com GSAP ou HyperFrames |
| [reanimate](reanimate/SKILL.md) | Recria uma animação de um site ou vídeo de referência e compara quadro a quadro | Bun; baixa Chromium e ffmpeg na primeira vez |
| [b-roll-com-higgsfield](b-roll-com-higgsfield/SKILL.md) | Gera cenas de apoio com IA, com controle de créditos | Conta no Higgsfield com créditos |
| [render-remoto-na-modal](render-remoto-na-modal/SKILL.md) | Manda o render pesado para um servidor alugado, com teto de gasto | Conta na Modal, Python 3.11+, Linux ou macOS |
| [whatsapp-evolution](whatsapp-evolution/SKILL.md) | Lê conversas e grupos do WhatsApp e envia com aprovação | Um servidor da Evolution API já funcionando, Python 3.9+ |

## Por onde começar

1. **video-use.** Siga o [install.md](video-use/install.md) e edite um vídeo curto de teste.
2. **ritmo-cortes-talking-head** e **conferencia-visual-antes-de-entregar.** Melhoram o corte sem conta nova.
3. **motion-tipografia-video** e **motion-designer.** Entre aqui quando o corte já sair bom.
4. **cor-sony-slog** (Sony FX30 ou a6500), **cor-com-cadeia-de-luts** (se você já tem LUTs), **b-roll-com-higgsfield** e **reanimate.** Só se o seu trabalho pedir.
5. **render-remoto-na-modal.** Quando o computador não der conta.
6. **whatsapp-evolution.** Se o agente também acompanha clientes.

## Instalar uma skill

1. Baixe o repositório: botão **Code → Download ZIP** no GitHub, ou `git clone`.
2. Copie a pasta da skill para a pasta de skills do seu agente. No OpenBot, peça ao agente para registrar a pasta como skill local e confira em **Settings → Skills → Local skills**.
3. Abra uma conversa nova e confirme que o agente reconhece a skill.
4. Faça o primeiro teste com material seu que possa ser usado e um arquivo curto.

## Chaves e contas que você cria

Nenhuma chave acompanha as skills. Guarde as suas no cofre do agente ou em variáveis de ambiente, nunca no chat nem no repositório.

| Nome | Onde criar | Usada por | Custo |
| --- | --- | --- | --- |
| `ASSEMBLYAI_API_KEY` | [AssemblyAI](https://www.assemblyai.com/dashboard/) | video-use | pago por uso |
| `OPENAI_API_KEY` (opcional) | [OpenAI](https://platform.openai.com/api-keys) | video-use, segunda transcrição | pago por uso |
| `MODAL_TOKEN_ID` e `MODAL_TOKEN_SECRET` | [Modal](https://modal.com) | render-remoto-na-modal | pago por uso; teto em `RENDER_TETO_USD` |
| Conta Higgsfield | [Higgsfield](https://higgsfield.ai) | b-roll-com-higgsfield | créditos |
| Chave da instância e endereço do servidor | painel da sua Evolution API | whatsapp-evolution | depende do seu servidor |

## Ajuste ao seu gosto

Regras de estilo, como não usar sombra no texto, terminar na última fala ou centralizar tudo, são pontos de partida. Troque pelo que você ou o seu cliente prefere e anote no arquivo de estilo do cliente. A skill `video-use` mostra como criar esse arquivo em [cliente-novo.md](video-use/references/cliente-novo.md).

## Cuidados

- Use só imagem, voz, música, fonte e LUT que você tem direito de usar.
- A transcrição envia o áudio para um serviço externo, e o render remoto envia o projeto. Confirme antes se o material pode sair do seu computador.
- As skills não publicam nem aprovam vídeo. Enviar mensagem e gastar crédito pedem a sua autorização.

## Origem e licença

| Skill | Origem | Licença |
| --- | --- | --- |
| video-use | Adaptada de [browser-use/video-use](https://github.com/browser-use/video-use). Inclui o modelo [Silero VAD](https://github.com/snakers4/silero-vad) e a skill manim-video, do [Hermes Agent](https://github.com/NousResearch/hermes-agent). Detalhes em [ORIGEM.txt](video-use/ORIGEM.txt) | MIT |
| motion-designer | [hughminhphan/motion-kit](https://github.com/hughminhphan/motion-kit), de Hugh Phan, sem mudança | MIT |
| reanimate | [NiazMorshed2007/reanimate](https://github.com/NiazMorshed2007/reanimate), de Niaz Morshed, sem mudança | MIT |
| b-roll-com-higgsfield | Textos e scripts deste repositório | [MIT](b-roll-com-higgsfield/LICENSE) |
| conferencia-visual-antes-de-entregar | Textos e scripts deste repositório | [MIT](conferencia-visual-antes-de-entregar/LICENSE) |
| cor-com-cadeia-de-luts | Textos e scripts deste repositório | [MIT](cor-com-cadeia-de-luts/LICENSE) |
| motion-tipografia-video | Textos e scripts deste repositório | [MIT](motion-tipografia-video/LICENSE) |
| render-remoto-na-modal | Textos e scripts deste repositório | [MIT](render-remoto-na-modal/LICENSE) |
| ritmo-cortes-talking-head | Textos e scripts deste repositório | [MIT](ritmo-cortes-talking-head/LICENSE) |
| whatsapp-evolution | Textos e scripts deste repositório | [MIT](whatsapp-evolution/LICENSE) |
| cor-sony-slog | Textos e scripts deste repositório. Inclui o modelo [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), do OpenCV Zoo | Licença ainda não definida. YuNet: [MIT](cor-sony-slog/assets/LICENSE-yunet.txt) |

Os avisos de direitos e os textos das licenças de terceiros estão dentro de cada pasta e precisam acompanhar qualquer cópia. Fontes, LUTs, GSAP, HyperFrames, Chrome e ffmpeg não acompanham as skills: cada um tem a sua própria licença.
