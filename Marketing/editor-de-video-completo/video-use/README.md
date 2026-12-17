# video-use

Edit videos by talking to your agent. Drop raw footage in a folder, describe what you want, get `edit/final.mp4` back.

This is an adapted version of [browser-use/video-use](https://github.com/browser-use/video-use) (MIT, Copyright (c) 2026 Browser Use). What changed and where each component comes from: [ORIGEM.txt](ORIGEM.txt).

## What it does

- **Cuts out filler words** (`umm`, `uh`, false starts) and dead space between takes
- **Auto color grades** every segment (warm cinematic, neutral punch, or any custom ffmpeg chain)
- **30ms audio fades** at every cut so you never hear a pop
- **Places every cut from the speaker's own voice energy**, with a local Silero VAD check; no PyTorch
- **Burns subtitles** in your style — 2-word UPPERCASE chunks by default, fully customizable
- **Generates animation overlays** via [HyperFrames](https://github.com/heygen-com/hyperframes), [Remotion](https://www.remotion.dev/), [Manim](https://www.manim.community/), or PIL — spawned in parallel sub-agents, one per animation
- **Self-evaluates the rendered output** at every cut boundary before showing you anything
- **Persists session memory** in `project.md` so next week's session picks up where you left off

## Setup

Follow [install.md](install.md). Then open your agent in a folder of raw takes and say:

> edit these into a launch video

It inventories the sources, proposes a strategy, waits for your OK, then produces `edit/final.mp4` next to your sources. The skill directory stays clean.

## How it works

The LLM reads compact editorial evidence. Acoustic safety stays in a local machine layer and only reports exceptions.

**Layer 1 — Audio transcript (always loaded).** One AssemblyAI call per source gives word-level timestamps, speaker diarization, punctuation, and filler preservation. All takes pack into a single ~12KB `takes_packed.md` — the LLM's primary reading view.

```
## C0103  (duration: 43.0s, 8 phrases)
  [002.52-005.36] S0 Ninety percent of what a web agent does is completely wasted.
  [006.08-006.74] S0 We fixed this.
```

**Layer 2 — Visual composite (on demand).** `timeline_view` produces a filmstrip + waveform + word labels PNG for any time range. Called only at decision points — ambiguous pauses, retake comparisons, cut-point sanity checks.

**Machine safety layer — local Silero VAD.** A pinned ~2MB ONNX model maps speech/non-speech on cached 16 kHz PCM. AssemblyAI chooses the words; `edge_energy.py` finds where the voice really starts and ends; Silero checks the encoded joins. Raw intervals never enter the prompt.

> Naive approach: 30,000 frames × 1,500 tokens = **45M tokens of noise**.
> Video Use: **12KB text + a handful of PNGs**.

Same idea as browser-use giving an LLM a structured DOM instead of a screenshot — but for video.

## Pipeline

```
Transcribe + local VAD -> Pack -> LLM -> EDL -> Safe edges -> Render -> Join QC
                                                                        |
                                                         exception? inspect/fix
```

The self-eval computes joins from actual rendered segment durations, checks all of them with VAD + PCM, and opens `timeline_view` only for exceptions. `verify_transcript.py` performs one cache-aware AssemblyAI semantic regression per changed preview.

## Design principles

1. **Text + on-demand visuals.** No frame-dumping. The transcript is the surface.
2. **Audio is primary, visuals follow.** Cuts come from speech boundaries and silence gaps.
3. **Ask → confirm → execute → self-eval → persist.** Never touch the cut without strategy approval.
4. **Zero assumptions about content type.** Look, ask, then edit.
5. **Hard rules for correctness, artistic freedom elsewhere.** Production-correctness is non-negotiable. Taste isn't.

See [`SKILL.md`](./SKILL.md) for the full production rules and editing craft.
