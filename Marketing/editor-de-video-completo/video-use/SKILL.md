---
name: video-use
description: Edit any video by conversation. Transcribe, cut, color grade, generate overlay animations, burn subtitles, and render previews — for talking heads, montages, tutorials, travel, interviews. Ask questions, confirm the plan, execute, iterate, persist. Production-correctness rules are hard; everything else is artistic freedom.
---

# Video Use

## Principle

1. **LLM reasons from packed transcript + on-demand visuals.** `takes_packed.md` is the primary reading artifact. AssemblyAI JSON, local Silero VAD intervals and PCM caches stay machine-side; only compact exceptions enter the prompt.
2. **Audio is primary, visuals follow.** Cut candidates come from speech boundaries and silence gaps. Drill into visuals only at decision points.
3. **Ask → confirm → execute → iterate → persist.** Never touch the cut until the user has confirmed the strategy in plain English. Exception: the piece is in a queue or batch the user already released and the client has a defined style (see "Padrões de edição para vídeo falado"): edit directly and report the choices.
4. **Generalize.** Do not assume what kind of video this is. Look at the material, ask the user, then edit.
5. **Artistic freedom is the default outside explicit contracts.** The production Hard Rules below are mandatory for every edit. When `references/premium-motion-direction.md` applies, its Universal Motion Rules and fixed numeric system are also mandatory. Other examples, presets, fonts, colors and techniques remain adaptable.
6. **Invent freely.** If the material calls for a technique not described here — split-screen, picture-in-picture, lower-third identity cards, reaction cuts, speed ramps, freeze frames, crossfades, match cuts, L-cuts, J-cuts, speed ramps over breath, whatever — build it. Use ffmpeg/PIL for media processing and HyperFrames for authored motion. Do not wait for permission.
7. **Verify your own output before showing it to the user.** If you wouldn't ship it, don't present it.

## Hard Rules (production correctness — non-negotiable)

These are the things where deviation produces silent failures or broken output. They are not taste, they are correctness. Memorize them.

1. **Subtitles are applied LAST in the filter chain**, after every overlay. Otherwise overlays hide captions. Silent failure.
2. **Per-segment extract → concat**, not single-pass filtergraph. Otherwise you double-encode every segment when overlays are added. The concat copies the video stream; the audio is rebuilt to each segment's exact video duration (a plain `-c copy` of AAC segments keeps each segment's encoder priming and drifts the audio about 30 ms later per join). Guarded by `tests/test_render_concat_sync.py`.
3. **30ms rendered audio fades at every internal segment boundary**, entirely inside measured non-speech room (`afade=t=in:st=0:d=0.03,afade=t=out:st={dur-0.03}:d=0.03`). XML uses verified source-frame fades instead (Rule 15). At the absolute start/end of the source, apply a fade only when confirmed non-speech exists. If speech reaches the media endpoint, preserve the complete source audio packet range without a fade.
4. **Overlays use `setpts=PTS-STARTPTS+T/TB`** to shift the overlay's frame 0 to its window start. Otherwise you see the middle of the animation during the overlay window.
5. **Master SRT uses output-timeline offsets**: `output_time = word.start - segment_start + segment_offset`. Otherwise captions misalign after segment concat.
6. **Never cut inside a word or restore discarded speech.** ASR words are semantic anchors, not exact phoneme boundaries. Review the first/last retained words, adjacent excluded words and sentence meaning again after acoustic adjustments and frame quantization. A quiet point alone does not prove the correct editorial boundary.
7. **Place every speech cut from the speaker's own energy, anchored by ASR words.** ASR word times choose WHICH word; they end 0.1–0.4 s early on phrase-final words (nasal decays, s/z/x hiss), so a cut at the word time clips the word. `edge_energy.py` (the `render.py` default) reads a 20 ms broadband + 2.5–9 kHz envelope, keeps the real decay, crosses short pauses inside a word, and treats islands quieter than the main speaker as another voice (prompter, director, room) that never extends a kept word. Room: 30 ms before the onset, 80 ms after the decay, clamped before the next sound. Silero VAD (`--edge-method silero`) counts a quiet prompter as speech and leaks it; use it only for comparison. Fixed padding around ASR times is forbidden. **Running speech:** when the dropped neighbour word is said in the same breath (no pause, one voice island), the edge goes to the energy dip between the two words, never to the island end, and is reported `tight`; a word-final s/z/x hiss shared with the dropped word stays with the kept word when the kept word ends in s/z/x, otherwise it leaves with the dropped word. A kept word whose ASR token is shorter than 60 ms makes that cut `unsafe`: its real extent is unknown, so transcribe a 1–3 s piece before placing it. See `references/edge-benchmark.md`.
8. **Word-level verbatim ASR only.** Never SRT/phrase mode (loses sub-second gap data). Never normalized fillers (loses editorial signal). A full-file transcript still hides repeated phrases: it writes a duplicated sentence once and stretches its words (a token above ~1 s is the symptom). Content decisions inside a kept range come from transcribing that range on its own (Rule 15).
9. **Cache transcripts per source.** Never re-transcribe unless the source file itself changed.
10. **Parallel sub-agents for multiple animations.** Never sequential. Spawn N at once via the `Agent` tool; total wall time ≈ slowest one.
11. **Strategy confirmation before execution.** Never touch the cut until the user has approved the plain-English plan. A released queue plus a defined client style counts as that approval; ask only when the style is missing or the request changes it.
12. **Keep session outputs with the user's project.** Default to `<videos_dir>/edit/`; honor an existing or requested layout through explicit helper paths. Record the mapping for originals, assets/caches, project decisions and exports in `project.md`. Preserve original media; never write session artifacts inside the skill directory.
13. **Verify encoded boundaries at their actual output times.** `render.py` sums `ffprobe` durations of the rendered segments, then runs Silero VAD + a PCM click check on those joins. Never validate only at cumulative EDL durations.
14. **Rendered ASR is a regression check, not acoustic proof.** Re-transcribe the rendered preview to catch missing/duplicated words and broken sequence, but inspect the rendered waveform at every join. ASR can return a complete word even when its first or last phoneme is audibly clipped.
15. **Audit the interior of every selected range.** Run `range_gates.py <edl> --asr` before rendering: it transcribes each kept range alone and blocks a range that never reaches the speaker's level (prompter only), a quieter voice inside it, a 2+ word run said twice inside it, a join where the next range repeats or restarts words that end the previous one, and a range whose isolated transcript lacks its expected first or last word (a clipped edge: "cedo" for "muito cedo"; an extra word beyond it is a probe). Clear a checked false alarm with `edge_checked` in the range. `--second-asr openai` adds an independent transcript, because each model misses different repetitions; use it on doubtful ranges, not by default. To locate a flagged repetition, transcribe 1–3 s pieces of the range separately and cut at the dip between the two takes. Mark a deliberate repetition with `keep_reason` in the range. Edge placement proves only that the start and end edges are acoustically protected. Before approving an EDL, scan the words and VAD intervals inside every range. Flag an internal non-speech gap of at least 750 ms inside an intended continuous sentence, any unexplained gap of at least 1.2 s, a short ASR token spanning more than 1 s, multiple speech islands where one fluent take is expected, or production cues such as laughter, countdowns, crew comments, resets and false starts. Listen to or inspect every flagged source window and reject unresolved contamination.
16. **XML-only delivery still requires source-range QC.** Normally audition the first, middle and last range plus every hygiene flag. If the user explicitly authorizes transcript + VAD + PCM review, use that mode, preserve its limitations and do not claim to have listened. Record editorial review, actual audition and Premiere import separately, with the checker and evidence. Map timeline feedback to the exact source range. Unresolved speech boundaries or editorial contamination remain blockers in either mode; unavailable audition alone does not revoke an already authorized analytical workflow.
17. **Judge the combined pause, not only each edge.** Post-encode room before and after a join adds together perceptually. `verify_boundaries.py` must flag a join as `loose` when measured combined room exceeds 300ms, even if both phonemes are technically safe. A `safe` acoustic edge is not automatically a good editorial rhythm. For fast talking-head edits, use roughly 160–260ms combined as a starting window, then decide by listening; speaker handoffs and intentional dramatic beats may justify more only when documented.
18. **Diarization labels are local clues, never identities.** AssemblyAI `A/B` or `S0/S1` labels can swap between takes and inside a take. Classify the primary speaker, interviewer/director, reset and production cue from semantic function, voice, timing and cross-take context. If identity affects inclusion, audition the source; never keep or remove a line from the label alone.
19. **Second-ASR corrections require independent evidence.** Triage ambiguity locally, merge overlapping review windows and cache by source signature, window, model and request settings. Transcribe only unresolved windows; a fallback model list does not provide two independent transcripts. Compare the second ASR with VAD/PCM; audition when that is part of the agreed review mode. Preserve original transcripts and record corrected anchors, evidence and review method. Never rewrite timestamps merely to satisfy a validator.
20. **Check the final quantized edges and complete fade intervals.** Starts rounded down and ends rounded up can include an excluded neighbor. At the exact source rate, recheck retained/excluded words, VAD/PCM and the whole one-frame XML fade after quantization. Distinguish room tone from speech; calibrate against the local noise floor instead of requiring one universal dB threshold. For rendered delivery, measure the AAC result and compensate in representable frame increments (about 33.3 ms at 30 fps).

Everything else in this document is a worked example. Deviate whenever the material calls for it, except for the Universal Motion Rules loaded through `references/premium-motion-direction.md`.

## Restart approval gate

Review every selected interval, including its interior, for short restarts, abandoned phrases and zero-pause repetitions. `range_hygiene.py` now blocks generic approvals: provide `restart_review` with the current report signature, checked_by, method (`audition` or `overlapping_window_asr`), evidence references, full interval coverage and per-candidate resolutions. Remaining intentional repetitions require `keep_intentional` with reason/evidence; real errors require a changed cut and fresh review. Never auto-delete a repetition. Whole-file ASR may suppress restarts. Inspect overlapping local windows across the full interval and isolate suspect speech islands; retain original transcripts. The exact schema is in [references/revisao-de-recomecos.md](references/revisao-de-recomecos.md); the detector is `helpers/restart_checks.py`.

## Padrões de edição para vídeo falado

Padrões em português para talking head e Reels, testados em uso real. Somam-se às Hard Rules. Quando um padrão daqui contrariar outra parte desta skill ou de `references/`, vale o daqui. Marcação: **[correção]** evita defeito ou risco; **[estilo]** é gosto, e o usuário pode trocar. Anote a troca no arquivo de estilo do cliente, não nesta skill.

**Antes de começar:** leia o estilo do cliente em `presets/INDICE.md`, na pasta de trabalho do projeto. Cliente sem estilo: siga [references/cliente-novo.md](references/cliente-novo.md), que também mostra como criar esse índice.

### Imagem e apoio visual
- **Fim:** o vídeo termina na última fala, sem cartela, logo ou segundo extra. [estilo]
- **Sem sombra, véu ou faixa escura atrás de texto.** Faltou contraste: mude a posição ou a cor da letra. [estilo]
- **Contraste medido em todos os quadros** em que o texto aparece, não em um só. [correção]
- **Rosto parado sem apoio:** com material disponível, evite passar de uns 3,5 s só de pessoa falando. Alterne imagem real, cartela e desenho. [estilo]
- **Cada apoio explica a frase daquele instante.** Antes de animar, monte a tabela tempo, frase, apoio. Prefira um objeto que reaparece e se transforma a peças soltas. Desenho e imagem andam numa direção só, sem ir e voltar. [estilo]
- **Centralizado na horizontal por padrão:** desenho, ícone, cartela, título, número ou grupo fica com o centro no meio do quadro (x = 540 em 1080). Só vai para o lado o que tem motivo, como apontar algo da cena, desviar do rosto ou dividir a tela; anote o motivo. Meça o grupo inteiro no quadro em que ele está completo: as sobras dos dois lados têm de ser iguais. Para fugir dos botões do Instagram, diminua o grupo em vez de deslocar. [estilo]
- **Sem painel de tela falso:** janela de programa, player, caixa com título e barras. Use desenho, texto ou imagem real. Print ou gravação de tela verdadeira, quando a fala trata dela, pode. [estilo]
- **Cena gerada por IA sem desperdício:** antes de gerar, veja se uma cena existente ou um desenho resolve. Gere uma por vez, confira e só então passe à próxima. Nova rodada reaproveita as cenas prontas. Anote os créditos. A skill `b-roll-com-higgsfield` detalha.
- **Variedade:** imagens diferentes entre si, sem repetir a mesma cena. [estilo]
- **Só o que foi dito:** texto na tela, número, print, empresa ou resultado que a fala não traz não entra. Tela fictícia leva rótulo ("Busca ilustrativa"). Logo só quando o nome é dito. [correção]
- **Pessoas geradas por IA** seguem o público da fala, variam em corpo, lugar e câmera, e levam "Imagem ilustrativa" quando puderem ser confundidas com registro real. [correção]
- **Legenda sai** quando a tela já mostra a mesma frase. Palavra que fica menos de 0,5 s entra e sai em corte seco. [estilo]

### Privacidade em tela
- **Cubra o mínimo:** só o dado sensível (e-mail, endereço, conversa, nome de terceiros, documento, senha), nunca a tela inteira. [correção]
- **Imagem de outra pessoa** só entra com autorização. Na dúvida, pergunte antes de editar. [correção]
- **Reenquadre ou apague antes de trocar a imagem:** rosto que não pode aparecer, corte do nariz para baixo; nome bordado, apague só o nome.
- **Cobertura presa ao movimento da tela**, e leitura de texto (OCR) em todos os quadros do MP4 final. Conferir por amostra deixa passar vazamento de poucos quadros. [correção]
- **Demonstração de tela:** preserve o contexto do que está acontecendo e corte só a espera.

### Cor e som
- **Confirme se o bruto já veio colorido.** Se veio, nenhum LUT nem curva: a cor sai dobrada e a pele avermelha. Se está em log, veja a curva nos metadados da câmera, tomada por tomada. Cor só na imagem da câmera, antes de texto e desenho. Com uma cadeia de LUTs numerada, use a skill `cor-com-cadeia-de-luts`. [correção]
- **Apoio na mesma luz da fala:** compare a claridade com a do quadro vizinho e ajuste.
- **Volume final:** de -14 a -16 LUFS, pico de até -1 dB. Voz só de um lado: duplique o canal bom. [correção]
- **Música:** nunca cobre palavra. Ponto de partida, uns 12 dB abaixo da voz, mais alta só na abertura. Anote a licença ou diga que não foi conferida.

### Fala e corte
- **Velocidade:** não acelere nem desacelere a fala para atingir uma duração. Encurte cortando. Se o usuário quiser velocidade diferente, aplique uma vez só, sobre o original, com o tom da voz preservado. [estilo]
- **Conteúdo:** siga o texto do roteiro; não reescreva. Repetição, recomeço, gagueira e aparte de bastidor saem; repetição retórica intencional fica, com `keep_reason`. Dúvida que muda o sentido vai para quem pediu.
- **Fala não sai por interpretação.** Bordão ou comentário dito para a câmera é conteúdo, fica. Só sai o que é claramente para quem sopra o texto, recomeço, repetição e o que o roteiro manda tirar. Cortar uma frase inteira por decisão editorial vai listado na entrega, com o minuto. Tirar o meio de uma frase não pode deixar a fala truncada; na dúvida, mantenha e pergunte. [correção]
- **Pergunta feita para quem sopra sai, a resposta fica.** "...neste curso você vai o quê? Vai aprender" vira "...neste curso você vai aprender": corte depois da última palavra antes da pergunta e entre na resposta, sem repetir palavra.
- **Gravação com alguém soprando o texto:** a transcrição do arquivo inteiro mistura o sopro e a fala, erra tempos e esconde repetições. Separe as vozes pelo nível (quem fala para a câmera fica perto do microfone; quem sopra costuma ficar 15 a 25 dB abaixo). Em cada trecho duvidoso (fala sem palavra transcrita, palavra com mais de 1 s ou com menos de 60 ms, rótulo de falante estranho), transcreva pedaços de 1 a 3 s isolados. Grave os tempos corrigidos numa transcrição de trabalho (`transcripts/<nome>.json`, original guardada em `<nome>.full.json`) antes de calcular as bordas. [correção]
- **Ordem antes do render:** lista de trechos → `edge_energy.py` → bordas em dúvida conferidas à mão → `range_gates.py --asr` sem bloqueio → render. Segunda transcrição só quando houver dúvida. [correção]
- **Pausas** (ao seguir uma referência de ritmo, valem os números da skill `ritmo-cortes-talking-head`): pausa interna acima de 0,35 s se aperta, dividindo o trecho, salvo pausa dramática marcada no roteiro. Meça o silêncio real no áudio (`silencedetect`), não pelos tempos da transcrição. [estilo]
- **Depois do render:** transcreva o corte montado e leia a fala inteira; confira repetição, recomeço, palavra cortada e pausa. No máximo 3 rodadas por entrega; depois, mude o método ou pergunte. [correção]
- **Registro:** `revisao_fala.md` na pasta do vídeo, com cada achado, a decisão e os minutos de áudio enviados a cada serviço de transcrição.
- **Comparar métodos de corte:** parta sempre da lista de trechos já corrigida no conteúdo; senão todos os testes repetem o mesmo erro.

### B-roll gravado
- **Escolha do momento:** veja o bruto inteiro em sequência de quadros antes de marcar a entrada. Quem grava liga a câmera, ajusta e só depois faz o movimento planejado: use esse movimento, não um trecho qualquer em que o objeto está enquadrado.
- **Movimento:** uma direção só, fluido, sem tremor. Se a direção inverte ou treme, troque o trecho ou a tomada. Estabilização leve só quando não deformar a imagem.
- **Câmera lenta:** confira a taxa do arquivo original com `ffprobe`. Com 50, 60 ou 120 quadros por segundo, interprete os quadros reais na taxa da montagem (60 em 30 = 50%). Com 24 ou 30, mantenha a velocidade: não invente nem repita quadros. [correção]
- **Duração:** imagem sozinha fica tempo de ser entendida (partida: 2 a 3 s, ou a frase que ela ilustra). Corte rápido só em sequência de várias imagens. [estilo]
- **Cor:** confirme se está em log antes de tratar, e compare lado a lado com o quadro vizinho.

### Conferir e entregar
- **Camadas por número de quadro**, não por segundo quebrado, para o desenho não escorregar da palavra. [correção]
- **Versão que só muda a imagem:** copie o áudio sem recodificar e prove que o resto é igual. Várias aberturas: prove que o corpo é idêntico (`framemd5`).
- **Comentários da revisão:** resolva um a um, com o minuto e o que mudou.
- **Olhe também em 360 x 640**, o tamanho do celular.
- **Legenda centralizada:** meça a linha já toda visível sobre fundo preto, não no quadro do vídeo.
- **Visual:** com imagem, produto, site ou gravação de tela, use a skill `conferencia-visual-antes-de-entregar`.
- **Saída de revisão:** MP4 1080x1920, na taxa da gravação (não converta 23,976 ou 24 para 30, para não repetir quadro), H.264 (`libx264`, CRF 20, `yuv420p`), AAC 128k, `+faststart`. iPhone em HDR (`arib-std-b67`/`smpte2084`) precisa de conversão para SDR sem estourar a cor. [correção]
- **Versão para WhatsApp (depois da aprovação):** arquivo novo a partir do master aprovado, nunca no lugar dele. x264 em 2 passes, `-preset slow`, bitrate calculado pelo tamanho-alvo com uns 5% de folga (`kbps_vídeo ≈ MB × 8000 / segundos − kbps_áudio`), `-profile:v high -level 4.1`, AAC, `+faststart`. Abaixo de uns 2 Mbps de vídeo, reduza para 720x1280 (lanczos) em vez de espremer 1080p. Se o seu ffmpeg tiver `libvmaf`, meça contra o master.
- **Entrega:** nome novo a cada versão, separado do material bruto, com tamanho e md5 conferidos depois do envio. Diga onde está, o que mudou e o que não foi conferido, inclusive se ninguém ouviu o vídeo inteiro. Não publique nem marque como aprovado: quem decide é o usuário. [correção]

## Aprender com uma edição final do usuário

Quando o usuário fornecer o render final e/ou XML editado manualmente para análise e aprendizado, ler [references/learning-from-final-edits.md](references/learning-from-final-edits.md). Cruzar render, timeline, relatório de tradução e montagem anterior; separar observação, medição e hipótese. A análise deve explicar por que cada corte, apoio, transição e evento sonoro existe, além de inventariá-lo. Atualizar os critérios reutilizáveis sem transformar os parâmetros de um vídeo em presets universais. Evidências, transcrições e decisões específicas ficam no projeto do usuário; analisar não autoriza reedição ou publicação.

## Directory layout

The skill lives in `video-use/`. User footage lives wherever they put it. The layout below is the default; use explicit paths to follow the user's existing project layout without moving originals.

```
<videos_dir>/
├── <source files, untouched>
└── edit/
    ├── project.md               ← memory; appended every session
    ├── takes_packed.md          ← phrase-level transcripts, the LLM's primary reading view
    ├── edl.json                 ← cut decisions
    ├── edl.safe.json            ← deterministic acoustic edge adjustments
    ├── transcripts/<name>.json  ← cached AssemblyAI JSON normalized to seconds
    ├── audio_cache/<name>.wav   ← reusable mono 16 kHz PCM
    ├── vad/<name>.json          ← local Silero intervals; never prompt input
    ├── animations/slot_<id>/    ← per-animation source + render + reasoning
    ├── clips_graded/            ← per-segment extracts with grade + fades
    ├── master.srt               ← output-timeline subtitles
    ├── downloads/               ← yt-dlp outputs
    ├── verify/                  ← compact QC reports + on-demand timeline PNGs
    ├── preview.mp4
    └── final.mp4
```

## Setup

First-time install lives in `install.md` (deps, ffmpeg, skill registration, API key). Don't re-run it every session; on cold start just verify:

- Resolve `ASSEMBLYAI_API_KEY` from the process environment, then the skill folder `.env`, then the CWD `.env`. Never print the value. If absent, add only the empty line `ASSEMBLYAI_API_KEY=` to the existing ignored credential file, preserving its other entries, and ask the user to fill it locally. Never ask for a key in chat or store it in footage, logs, examples or skill instructions.
- Transcription models are configurable with `--speech-models` or `VIDEO_USE_SPEECH_MODELS` (ordered comma-separated fallback list). The helper defaults to `assemblyai-stt-3-7` with `universal-2` fallback, `disfluencies` on and `temperature` 0: only STT-3.7 keeps repetitions, stutters and false starts with `disfluencies` (older models keep fillers only). Pass names and products with `--keyterms` and describe the content with `--prompt` (STT-3.7); behavioral instructions inside a prompt are ignored. Consult [official model selection](https://www.assemblyai.com/docs/pre-recorded-audio/select-the-speech-model) before changing the default. Record requested models and `speech_model_used`. Existing valid caches stay valid when a model default changes. Disable text normalization; language-dependent filler support still needs source review.
- When the user explicitly asks to transcribe or analyze videos with this skill, that request authorizes sending only the necessary audio to AssemblyAI. Do not ask for redundant confirmation. Stop if the audio contains sensitive personal data about identifiable people, or if the transfer exceeds the requested scope.
- `ffmpeg` + `ffprobe` on PATH.
- Python 3.10+ deps installed, outside the skill folder: `UV_PROJECT_ENVIRONMENT="$HOME/.local/share/video-use/venv" uv sync --frozen --no-dev --no-install-project --python 3.12 --project "$skill_dir"`. This includes CPU-only `onnxruntime`; PyTorch is not used.
- The pinned ~2MB `models/silero_vad.onnx` exists. It is local and makes no network call at runtime.
- Node.js + npm available if the session needs HyperFrames slots. HyperFrames currently requires Node.js 22+.
- `yt-dlp`, HyperFrames and Manim are installed only on first use.
- First-use animation setup happens inside the slot directory, never at the video-use repo root. HyperFrames is the default authoring framework. Use Remotion only when the user explicitly asks for it or the source project already depends on it.
- This skill vendors `skills/manim-video/`. Read its SKILL.md when building a Manim slot.

Helpers (`helpers/transcribe.py`, `helpers/render.py`, etc.) live alongside this SKILL.md. Resolve their paths relative to the directory containing this file — the skill is typically symlinked at `~/.claude/skills/video-use/` or `~/.codex/skills/video-use/`.

On Unix, invoke helpers through `bash "$skill_dir/run-python.sh" helpers/vad.py <source>`. On Windows, use `& "$skillDir/run-python.ps1" helpers/vad.py <source>`. Both use the runtime above; `VIDEO_USE_PYTHON` selects another interpreter. They enable UTF-8 and suppress bytecode in the skill folder. Keep JSON/text I/O explicitly UTF-8, preserve accented paths and pass arguments as arrays. Do not reuse a `.venv` copied from another OS. Helper subprocesses inherit the interpreter through `sys.executable`.

## Helpers

- **`transcribe.py <video>`** — single-file AssemblyAI call. `--num-speakers N` and `--speech-models MODEL[,FALLBACK]` optional. Cached.
- **`transcribe_batch.py <videos_dir>`** — 4-worker parallel transcription with the same model override. Use for multi-take.
- **`pack_transcripts.py --edit-dir <dir>`** — `transcripts/*.json` → `takes_packed.md` (phrase-level, break on silence ≥ 0.5s).
- **`vad.py <videos...> --edit-dir <edit>`** — one single-threaded Silero ONNX session for all sources; caches PCM + speech intervals.
- **`edge_energy.py <edl.json>`** — word anchors + the speaker's energy → `edl.safe.json`; marks `unsafe` when only a quieter voice is near the anchor and `tight` when another voice is glued to the edge. Default edge method of `render.py`.
- **`range_gates.py <edl.json> [--asr --language pt --second-asr openai]`** — per-range content gate (prompter-only range, quiet voice inside, repetition inside, repeated or restarted words across a join, long ASR tokens); writes `verify/range_gates.json` and exits 2 while blockers remain. Range transcripts are cached in `verify/ranges/`.
- **`cut_safety.py <edl.json>`** — legacy Silero edge room (`render.py --edge-method silero`).
- **`range_hygiene.py <edl.json> --edit-dir <edit>`** — scans every selected range for internal VAD gaps, anomalous ASR word durations, abandoned phrases and production cues; writes `verify/range_hygiene.json` and exits 2 while unresolved blocker flags remain.
- **`timeline_view.py <video> <start> <end>`** — on-demand filmstrip + cached waveform + VAD shading. **Not a scan tool.**
- **`verify_boundaries.py <preview> --segments-dir <clips>`** — checks actual encoded joins with VAD + PCM, reports room on both sides plus combined room, and flags `loose` joins above 300ms. Override only for a documented pacing choice with `--max-combined-room-ms`.
- **`verify_transcript.py <preview> <edl.safe.json>`** — one cached AssemblyAI semantic regression; prints only missing/extra/replaced words.
- **`render.py <edl.json> -o <out>`** — places speech cuts with `edge_energy.py` (`--edge-method silero` for the legacy path), renders, then verifies actual joins. Add `--semantic-qc` once per changed final preview; `--no-cut-safety` is only for non-speech edits.
- **`grade.py <in> -o <out>`** — ffmpeg filter chain grade. Presets + `--filter '<raw>'` for custom.
- **`premiere_xml.py --edl <safe.json> --inventory <json> --hygiene <json> -o <xml>`** — one original stereo source per sequence, calculated fit/fill framing, exact source rate and tested exploded-stereo representation. Requires reviewed context and frame-safe fade evidence. `--validate <xml>` independently checks the serialized profile. Read the XML reference for the input contract and supported limits.

For animations, create `<edit>/animations/slot_<id>/` with `Bash` and spawn a sub-agent via the `Agent` tool.

## The process

1. **Inventory.** `ffprobe` every source. Run `transcribe_batch.py`, then one batched `vad.py` invocation, then `pack_transcripts.py`. The model reads `takes_packed.md`, not VAD JSON. Sample one or two `timeline_view`s for a visual first impression.
2. **Pre-scan for problems.** One pass over `takes_packed.md` to note verbal slips, obvious mis-speaks, production cues, laughter, resets, false starts or phrasings to avoid. Then scan each proposed range for abnormal word durations and internal VAD gaps. Treat this as editorial hygiene, separate from edge safety. Feed the exceptions into the editor brief.
3. **Converse.** Describe what you see in plain English. Ask questions *shaped by the material*. Collect: content type, target length/aspect, aesthetic/brand direction, pacing feel, must-preserve moments, must-cut moments, animation and grade preferences, subtitle needs. Do not use a fixed checklist — the right questions are different every time.
4. **Propose strategy.** Explain shape, take choices, cut direction and the relevant delivery details. Wait for confirmation only when the strategy has not already been approved; reuse existing authorization within its scope.
5. **Execute.** Produce `edl.json` with AssemblyAI word anchors. Run `edge_energy.py`, then `range_gates.py edl.safe.json --asr` on the result; a range with unresolved backstage speech, a repeated phrase, a restarted join, laughter, a false start or an abnormal internal pause must not proceed. `render.py` repeats the edge step, writes `edl.safe.json`, and stops on unsafe edges. Drill into `timeline_view` for edge exceptions and every interior-hygiene flag. Build animations in parallel sub-agents, apply grade per-segment, compose.
6. **Preview.** `render.py --preview`.
7. **Self-eval (before showing the user).** Read `verify/edge_energy.json`, `verify/range_gates.json` and `verify/boundaries.json`. They contain compact exceptions, not raw probabilities. Generate `timeline_view` on the **rendered output** only for tight/unsafe joins (±0.6–1.5s), then check:
   - Visual discontinuity / flash / jump at the cut
   - Waveform spike at the boundary (audio pop that slipped past the 30ms fade)
   - Subtitle hidden behind an overlay (Rule 1 violation)
   - Overlay misaligned or showing wrong frames (Rule 4 violation)
   - Combined room above 300ms (`loose`), even when neither edge is tight or unsafe
   - Abrupt room-tone change perceived as a pop/estalo even when the one-sample click metric is below threshold

   Also sample the first 2s, last 2s and 2–3 mid-points for grade, subtitles and coherence. Run `ffprobe`. Then run `verify_transcript.py preview.mp4 edl.safe.json` once per changed preview to catch missing/duplicated words. It caches by render signature. Do not run VAD or AssemblyAI twice while their caches are current.

   Listen to every changed join after AAC. The click metric catches a discontinuous sample but can miss a perceptual estalo caused by a sudden room-tone/noise-floor change between takes; use a 20–30ms fade wholly inside confirmed room and audition it. If anything fails: fix → re-render → re-eval. After three unsuccessful self-eval passes, stop repeating the same approach and reassess the method; this is not an automatic human-block threshold. Continue bounded, materially different corrections within the authorized scope when a viable approach remains. Escalate only a concrete missing access, cost approval, source material or decision, with the failed tests and exact dependency. Never approve unresolved defects. A user-requested diagnostic or rejected-version review may be delivered with explicit defect labels; do not withhold the files merely because they failed QA.
8. **Iterate + persist.** Apply feedback within the approved scope; re-plan when it changes materially. Reuse current caches. Confirm the final render with the user. Append decisions and the verification methods actually performed to `project.md`.

## Cut craft (techniques)

- **Audio-first.** Candidate cuts from word boundaries and silence gaps.
- **Preserve peaks.** Laughs, punchlines, emphasis beats. Extend past punchlines to include reactions — the laugh IS the beat.
- **Speaker handoffs** benefit from air between utterances. Common values: 400–600ms. Less for fast-paced, more for cinematic. Taste call.
- **Same-speaker jump cuts need a combined-pause budget.** Room at the outgoing tail and incoming head is additive: 180ms per edge can become 360ms before source silence and timestamp error, and a real failed edit measured 1.024s despite passing the old acoustic gate. Start around 80ms effective room per edge (roughly 160ms combined), inspect the encoded result, and keep most fast talking-head joins within roughly 160–260ms total. Do not mechanically force symmetry; preserve the phonetic tail and trim excess from whichever side actually contains it.
- **Audio events as signals, when present.** Laughter, sighs, and applause mark beats; confirm them in the waveform/visual timeline when ASR does not label them.
- **Silence gaps are cut candidates.** Silences ≥400ms are usually the cleanest. 150–400ms phrase boundaries are usable with a visual check. <150ms is unsafe (mid-phrase).
- **Cut padding is measured, not copied.** A previous talking-head edit failed with a mechanical 50ms pre-roll/100ms post-roll: a 30ms fade consumed the opening phoneme and several word decays extended past the ASR end timestamp. Use the acoustic procedure below. Stay in the 30–200ms working window only after locating actual speech energy.
- **Never reason audio and video independently.** Every cut must work on both tracks.
- **VAD is not a content classifier.** Laughter, a crew voice, a prompter reading the line first, a reset and the intended line may all register as speech; Silero merges a prompter glued to the speaker into one speech interval. Use VAD to find energy and silence; use transcript context plus listening/visual inspection to decide whether the material belongs in the edit.
- **Treat impossible ASR timing as contamination, not permission.** A short word stretched across a long pause often means the recognizer absorbed laughter, room noise or an aborted delivery. Compare the token duration with neighboring words and VAD islands; re-anchor only after inspecting the source.
- **Do not hide a broken take inside padding.** Acoustic room protects phonemes at an edge. It must never pull a laugh, direction, slate, reset or previous attempt into the selected range.

### Acoustic cut-safety procedure

Use this for every talking-head cut and whenever the user cares about complete pronunciation.

1. **Locate semantically.** Use AssemblyAI `word.start` and `word.end` to choose the intended first and last words.
2. **Measure the speaker locally once.** `edge_energy.py` caches a 5 ms broadband + 2.5–9 kHz envelope per source (`edit/energy/`) and derives the main speaker's level from the transcript words (75th percentile of word peaks minus 13 dB). Anything quieter is another voice.
3. **Find the real onset/decay.** From the island under the anchor word, follow the speaker's voice: cross pauses up to 160 ms only into the speaker's voice or a short s/z/x hiss and only before the excluded neighbor word starts; keep the decaying tail until the level rises again (a quieter voice glued to the decay is cut off at that dip).
4. **Add protected room.** 30 ms before the onset and 80 ms after the decay, clamped 20 ms before the next or after the previous sound, so the 30 ms fade stays outside the voice.
5. **Refuse unsafe microcuts.** If another word, filler, or retake begins before stable silence, do not force a cut between them. Keep the natural phrase, choose a different take, or drop/merge the surrounding clause.
6. **Render, then recompute joins.** `ffprobe` every rendered segment and cumulatively sum those durations. Container/frame quantization makes these the only valid output boundary times.
7. **Check every rendered join automatically.** `verify_boundaries.py` checks VAD overlap in the fade and abrupt PCM sample steps. Generate a visual/listening window only for exceptions.
   It also checks pacing: add `room_before_ms + room_after_ms`, flag totals above 300ms as `loose`, and treat that as a failed preview unless the longer beat is intentional and documented. A report with zero `unsafe` can still be editorially bad.
8. **Check both ends and semantics.** Inspect the first and last 1–2 seconds. Then re-transcribe the rendered preview in a separate `verify/` directory to detect missing/duplicated words. Treat this ASR comparison as a second signal, never a replacement for listening/waveform inspection.
9. **Protect a spoken source ending.** When the last word reaches the source endpoint, do not treat the container duration as disposable room. Preserve the complete audio stream, compare source and render tails, and prefer bitstream-copying the audio when the edit adds only visual overlays. Never use an end fade over an unfinished final phoneme.

If VAD/RMS disagree or the edge is tight, extract or play a short cached PCM window and listen at normal speed and slowed down. Do not approve it until the acoustic evidence and intended sentence agree.

## The packed transcript (primary reading view)

`pack_transcripts.py` reads all `transcripts/*.json` and produces one markdown file where each take is a list of phrase-level lines, each prefixed with its `[start-end]` time range. Phrases break on any silence ≥ 0.5s OR speaker change. This is the artifact the editor sub-agent reads to pick cuts — it gives word-boundary precision from text alone at 1/10 the tokens of raw JSON.

Example line:
```
## C0103  (duration: 43.0s, 8 phrases)
  [002.52-005.36] S0 Ninety percent of what a web agent does is completely wasted.
  [006.08-006.74] S0 We fixed this.
```

## Editor sub-agent brief (for multi-take selection)

When the task is "pick the best take of each beat across many clips," spawn a dedicated sub-agent with a brief shaped like this. The structure is load-bearing; the pitch-shape example is not.

```
You are editing a <type> video. Pick the best take of each beat and 
assemble them chronologically by beat, not by source clip order.

INPUTS:
  - takes_packed.md (time-annotated phrase-level transcripts of all takes)
  - Product/narrative context: <2 sentences from the user>
  - Speaker(s): <name, role, delivery style note>
  - Expected structure: <pick an archetype or invent one>
  - Verbal slips to avoid: <list from the pre-scan pass>
  - Target runtime: <seconds>

Common structural archetypes (pick, adapt, or invent):
  - Tech launch / demo:   HOOK → PROBLEM → SOLUTION → BENEFIT → EXAMPLE → CTA
  - Tutorial:             INTRO → SETUP → STEPS → GOTCHAS → RECAP
  - Interview:            (QUESTION → ANSWER → FOLLOWUP) repeat
  - Travel / event:       ARRIVAL → HIGHLIGHTS → QUIET MOMENTS → DEPARTURE
  - Documentary:          THESIS → EVIDENCE → COUNTERPOINT → CONCLUSION
  - Music / performance:  INTRO → VERSE → CHORUS → BRIDGE → OUTRO
  - Or invent your own.

RULES:
  - Start/end times must fall on word boundaries from the transcript.
  - Treat transcript boundaries as semantic anchors, not acoustic edges.
  - Keep the JSON start/end at AssemblyAI word anchors; `cut_safety.py` measures and adds acoustic room deterministically.
  - Keep each 30ms audio fade entirely inside confirmed silence.
  - Prefer silences ≥ 400ms as cut targets.
  - If stable silence does not exist, keep/merge the phrase or choose another take; never force a microcut.
  - Unavoidable slips are kept if no better take exists. Note them in "reason".
  - If over budget, revise: drop a beat or trim tails. Report total and self-correct.

OUTPUT (JSON array, no prose):
  [{"source": "C0103", "start": 2.42, "end": 6.85, "beat": "HOOK",
    "quote": "...", "reason": "..."}, ...]

Return the final EDL and a one-line total runtime check.
```

## Color grade (when requested)

Your job is to **reason about the image**, not apply a preset. Look at a frame (via `timeline_view`), decide what's wrong, adjust one thing, look again.

Mental model is ASC CDL. Per channel: `out = (in * slope + offset) ** power`, then global saturation. `slope` → highlights, `offset` → shadows, `power` → midtones.

**Example filter chains** (`grade.py` has `--list-presets`; use them as starting points or mix your own):

- **`warm_cinematic`** — retro/technical, subtle teal/orange split, desaturated. Shipped in a real launch video. Safe for talking heads.
- **`neutral_punch`** — minimal corrective: contrast bump + gentle S-curve. No hue shifts.
- **`none`** — straight copy. Default when the user hasn't asked.

For anything else — portraiture, nature, product, music video, documentary — invent your own chain. `grade.py --filter '<raw ffmpeg>'` accepts any filter string.

Hard rules: apply **per-segment during extraction** (not post-concat, which re-encodes twice). Never go aggressive without testing skin tones.

## Subtitles (when requested)

Subtitles have three dimensions worth reasoning about: **chunking** (1/2/3/sentence per line), **case** (UPPER/Title/Natural), and **placement** (margin from bottom). The right combo depends on content.

**Worked styles** — pick, adapt, or invent:

**`bold-overlay`** — short-form tech launch, fast-paced social. ~2-word chunks, UPPERCASE, break on punctuation and pauses ≥ 0.3s, grow to 3 words rather than flash a cue < 0.35s (`chunk_words` in `render.py`), Helvetica 18 Bold, white-on-outline, `MarginV=35`. `render.py` ships with this as `SUB_FORCE_STYLE`.

```
FontName=Helvetica,FontSize=18,Bold=1,
PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H00000000,
BorderStyle=1,Outline=2,Shadow=0,
Alignment=2,MarginV=35
```

**`natural-sentence`** (if you invent this mode) — narrative, documentary, education. 4–7 word chunks, sentence case, break on natural pauses, `MarginV=60–80`, larger font for readability, slightly wider max-width. No shipped force_style — design one if you need it.

Invent a third style if neither fits. Hard rules: subtitles LAST (Rule 1), output-timeline offsets (Rule 5).

### Preset: Clássica do Instagram

Sempre que o usuário pedir a fonte `clássica do Instagram`, `Clássica do Stories` ou equivalente, usar esta combinação:

- fonte: `SF Pro Display Bold`;
- arquivo preferido no macOS: `/Library/Fonts/SF-Pro-Display-Bold.otf`;
- texto branco;
- contorno preto sólido;
- sem caixa, tarja, fundo ou sombra;
- preservar maiúsculas, minúsculas, pontuação e quebras solicitadas.

Para letter em vídeo vertical 1080 × 1920, partir de 62–64 px e contorno de 4 px, ajustando apenas para legibilidade e safe area. Se SF Pro Display Bold já estiver instalada, reutilizá-la; não baixar uma cópia de terceiros.

### Fonte pedida pelo nome

Quando o usuário pedir uma fonte específica, como a `Advercase` do app Edits, do Instagram:

- use a família exata e o arquivo que o usuário tem licença para usar em vídeo; esta skill não traz fontes;
- em ASS/libass, `Fontname=<família>` com `fontsdir` apontando para a pasta do arquivo; em PIL, o caminho exato;
- use o peso regular por padrão; outro peso só quando pedido ou visível na referência;
- amarelo, contorno, fundo e curvatura são tratamento, não fonte: não os acrescente por conta própria;
- se o arquivo não estiver disponível, não substitua em silêncio nem baixe de repositório não oficial. Proponha uma aproximação e diga que é aproximação;
- antes de comprar licença, peça aprovação.

## Animations (when requested)

Animations match the content and the brand. **Get the palette, font, and visual language from the conversation** — never assume a default. If the user hasn't told you, propose a palette in the strategy phase and wait for confirmation before building anything.

For motion-heavy promos, commercials, product spots, kinetic typography or designed overlays, read [`references/premium-motion-direction.md`](references/premium-motion-direction.md). It adapts the direction system from a Remotion-oriented source to the native HyperFrames contract. Its Universal Motion Rules are mandatory: word-by-word text, stagger, quadruple exits, opposite transition directions, zero empty frames, three-layer living backgrounds, a different layout in every scene, smooth and fluid motion without linear movement, fixed numeric parameters and the senior After Effects quality bar. This skill's production Hard Rules and the HyperFrames domain contracts still own technical correctness.

**Tool options:**

- **HyperFrames (default)** — browser-native HTML/CSS/GSAP compositions for product UI motion, website-to-video or mockup-to-video captures, kinetic typography, landing-page/storyboard promos, data-driven states, transparent WebM overlays and deterministic frame capture. Enter through `/hyperframes`, then load `/hyperframes-core` and only the domain skills the slot needs.
- **Remotion (exception)** — use only when the user explicitly requests React/Remotion or an existing Remotion project must be preserved/ported later. Do not choose it merely because the animation is web-adjacent.
- **Manim** — formal diagrams, state machines, equation derivations, graph morphs. Read `skills/manim-video/SKILL.md` and its references for depth.
- **PIL + PNG sequence + ffmpeg** — simple overlay cards: counters, typewriter text, single bar reveals, progressive draws. Fast to iterate, any aesthetic you want. The launch video used this.

For HyperFrames slots, scaffold inside `edit/animations/slot_<id>/` with the current project-pinned CLI, build the composition there, and run `lint`, `check`, focused snapshots/keyframe diagnostics and a draft render in proportion to the slot. Produce `render.mp4`, or transparent WebM when alpha is required, then point the EDL overlay `file` at the verified artifact.

Invent hybrids when useful, such as a PIL background with a HyperFrames layer. HyperFrames owns authored motion unless the explicit exception above applies.

**Duration rules of thumb, context-dependent:**

- **Sync-to-narration explanations.** A viewer needs to parse the content at 1×. Rough floor 3s, typical 5–7s for simple cards, 8–14s for complex diagrams. The launch video shipped at 5–7s per simple card.
- **Beat-synced accents** (music video, fast montage). 0.5–2s is fine — they're visual accents, not information. The "readable at 1×" rule becomes *"recognizable at 1×"*, not *"fully parseable."*
- **Hold the final frame ≥ 1s** before the cut: only for an animation inside the video. It never lengthens the end of a talking-head cut that should end on the last word.
- **Over voiceover:** total duration ≥ `narration_length + 1s`: only for a standalone narrated animation, never for a talking-head cut.
- **Never parallel-reveal independent elements** — the eye can't track two new things at once. One thing, pause, next thing.

**Animation payoff timing (rule for sync-to-narration):** get the payoff word's timestamp. Start the overlay `reveal_duration` seconds earlier so the landing frame coincides with the spoken payoff word. Without this sync the animation feels disconnected.

**Easing:** every animation must feel smooth and fluid. Ease out for arrivals, ease in for departures, and ease in-out for morphs and continuous state changes. Linear movement is prohibited, including `linear` and `ease: "none"`.

```python
def ease_out_cubic(t):    return 1 - (1 - t) ** 3
def ease_in_out_cubic(t):
    if t < 0.5: return 4 * t ** 3
    return 1 - (-2 * t + 2) ** 3 / 2
```

`ease_out_cubic` for single reveals (slow landing). `ease_in_out_cubic` for continuous draws.

**Typing text anchor trick:** center on the FULL string's width, not the partial-string width — otherwise text slides left during reveal.

**Example palette** (the launch video — one aesthetic among infinite):
- Background `(10, 10, 10)` near-black
- Accent `#FF5A00` / `(255, 90, 0)` orange
- Labels `(110, 110, 110)` dim gray
- Font: Menlo Bold at `/System/Library/Fonts/Menlo.ttc` (index 1)
- ≤ 2 accent colors, ~40% empty space, minimal chrome
- Result: terminal / retro tech feel

This is one style. If the brand is warm and serif, use that. If it's colorful and playful, use that. If the user handed you a style guide, follow it. If they didn't, propose one and confirm.

**Fonts fail silently.** A web font that didn't load renders in a fallback face with no error — the video ships in "almost Arial". In HyperFrames/Remotion, await the font load and then assert it: `if (!document.fonts.check('700 76px "Inter"')) throw new Error(...)`. In PIL, pass an explicit font path; never rely on the default.

**Worked example — "show the edit" hook** (a launch video for this tool). Instead of a title card, the first 3s visualize the editing itself: each transcript word pops in on its ASR timestamp, with bars under it drawn from the real audio envelope; a filler ("ummm") grows letter by letter while it is spoken, turns orange and is cut out on screen at the same frame the audio cuts, and the next line lands immediately. It works because the picture is *driven by the same data as the sound* — one composition (Remotion) reads frame-exact word/envelope JSON produced in Python, so nothing can drift. Use the idea whenever the story is "we removed something": make the removal visible.

**Parallel sub-agent brief** — each animation is one sub-agent spawned via the `Agent` tool. Each prompt is self-contained (sub-agents have no parent context). Include:

1. One-sentence goal: *"Build ONE animation: [spec]. Nothing else."*
2. Absolute output path (`<edit>/animations/slot_<id>/render.mp4`)
3. Exact technical spec: resolution, fps, codec, pix_fmt, CRF, duration
4. Style palette as concrete values (RGB tuples, hex, or reference to a design system)
5. Font path with index
6. Frame-by-frame timeline (what happens when, with easing)
7. Anti-list ("no chrome, no extras, no titles unless specified")
8. Code pattern reference (copy helpers inline, don't import across slots)
9. Deliverable checklist (script, render, verify duration via ffprobe, report)
10. **"Do not ask questions. If anything is ambiguous, pick the most obvious interpretation and proceed."**

One sub-agent = one file (unique filenames, parallel agents don't overwrite each other).

## Human review of reusable inserts and batches

1. Separate asset approval from edit approval. Record the exact approved master/version and hash; reuse it unchanged rather than redoing its matte. Approval of a cutout does not approve its placement, entry timing, the surrounding montage or the whole batch.
2. Label a short junction test as **technical excerpt**, with its original source time range. Never present one second before/after an insertion as the complete edit or the original hook; starting mid-source makes the hook appear changed even when those excerpts remain chronological.
3. When the user asks to judge the montage before a batch, deliver one complete pilot from the original beginning through the original ending, with the approved insert. Preserve original hook, order and content unless changes were explicitly authorized. For a like-for-like comparison, retain the demonstrated insertion point and clearly distinguish any proposed alternative. Include the unedited reference when authorized. Keep downstream batch cards gated until the pilot decision, without re-opening the already-approved cutout.
4. Make review delivery immediately navigable: lead with one exact **watch this first** MP4 path, not a directory dump. Keep human-viewable full pilots/previews apart from alpha masters, silent masks and partial technical tests. If all versions are requested, include rejected completed renders with concise defect/status labels, preserve originals, and put detailed checksums/inventory beneath the technical material rather than making a long report the primary entry point.
5. Treat copying to a synchronized folder and arrival on the user's computer as separate verification steps. Check source/destination hashes and streams, then state whether synchronization was actually confirmed.

## Output spec

Match the source unless the user asked for something specific. Common targets: `1920×1080@24` cinematic, `1920×1080@30` screen content, `1080×1920@30` vertical social, `3840×2160@24` 4K cinema, `1080×1080@30` square. `render.py` defaults the scale to 1080p from any source; pass `--filter` or edit the extract command for other targets. Worth asking the user which delivery format matters.

**iPhone rotation metadata:** portrait `.MOV` files may report coded dimensions as `3840×2160` plus `rotation: 90`. Determine orientation from display rotation, not width/height alone, before choosing the scale. Otherwise a vertical clip can be rendered at the wrong dimensions.

**Telegram native-video delivery:** a valid `1080×1920` file can still appear square/letterboxed if the sender omits explicit video metadata. For Telegram Bot API delivery, pass `width=1080`, `height=1920`, `duration`, and `supports_streaming=True`, then verify the returned `Message.video.width/height`. Do not rely only on local `ffprobe` or a generic `MEDIA:` attachment path.

### Premiere XML

For editable Premiere delivery, read [references/fcp7-premiere-xml.md](references/fcp7-premiere-xml.md) completely, then use `helpers/premiere_xml.py`. It covers source/timeline clocks, audio-channel mapping, A/V links, orientation, fades and import validation. Freeze the approved EDL and the original-media inventory first. Keep originals unchanged, version the XML filename, and report it as structurally checked until someone imports it in Premiere. An XML request does not require a final MP4 render.

## EDL format

```json
{
  "version": 1,
  "sources": {"C0103": "/abs/path/C0103.MP4", "C0108": "/abs/path/C0108.MP4"},
  "ranges": [
    {"source": "C0103", "start": 2.42, "end": 6.85,
     "beat": "HOOK", "quote": "...", "reason": "Cleanest delivery, stops before slip at 38.46."},
    {"source": "C0108", "start": 14.30, "end": 28.90,
     "beat": "SOLUTION", "quote": "...", "reason": "Only take without the false start."}
  ],
  "grade": "warm_cinematic",
  "overlays": [
    {"file": "edit/animations/slot_1/render.mp4", "start_in_output": 0.0, "duration": 5.0}
  ],
  "subtitles": "edit/master.srt",
  "total_duration_s": 87.4
}
```

`grade` is a preset name or raw ffmpeg filter. `overlays` are rendered animation clips. `subtitles` is optional and applied LAST.

## Memory — `project.md`

Append one section per session at `<edit>/project.md`:

```markdown
## Session N — YYYY-MM-DD

**Strategy:** one paragraph describing the approach
**Decisions:** take choices, cuts, grades, animations + why
**Reasoning log:** one-line rationale for non-obvious decisions
**Outstanding:** deferred items
```

On startup, read `project.md` if it exists, reuse prior decisions and continue when the user's request already authorizes it. Ask only about missing information that materially changes the edit.

## Anti-patterns

Things that consistently fail regardless of style:

- **Hierarchical pre-computed codec formats** with USABILITY / tone tags / shot layers. Over-engineering. Derive from the transcript at decision time.
- **Hand-tuned moment-scoring functions.** The LLM picks better than any heuristic you'll write.
- **Whisper SRT / phrase-level output.** Loses sub-second gap data. Always word-level verbatim.
- **Running Whisper locally on CPU.** Slow and it normalizes fillers. Use hosted AssemblyAI.
- **Burning subtitles into base before compositing overlays.** Overlays hide them. (Hard Rule 1.)
- **Single-pass filtergraph when you have overlays.** Double re-encodes. Use per-segment extract → concat.
- **Linear animation easing**, including `linear` and `ease: "none"`. Motion must always use a smooth non-linear curve.
- **Hard audio cuts at segment boundaries.** Audible pops. (Hard Rule 3.)
- **Typing text centered on the partial string.** Text slides left as it grows.
- **Sequential sub-agents for multiple animations.** Always parallel.
- **Editing before confirming the strategy.** Never, except in a released queue with a defined client style (Hard Rule 11).
- **Re-transcribing cached sources.** Immutable outputs of immutable inputs.
- **Assuming what kind of video it is.** Look first, ask second, edit last.

## Upstream maintenance

This is an adapted version of [browser-use/video-use](https://github.com/browser-use/video-use); see [ORIGEM.txt](ORIGEM.txt). Reconcile upstream changes with a three-way merge, not a reinstall. Read [references/upstream-merge.md](references/upstream-merge.md) before updating.
