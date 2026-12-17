# Edge-placement benchmark

One real case, used to choose the default edge method. Re-run it (or build a
new truth set) before changing `edge_energy.py` defaults.

## Material
- 12-minute Portuguese talking-head recording, phone, one take per line.
- An off-camera prompter reads each line first at a much lower level
  (word peaks about -40 dBFS vs -10 to -25 dBFS for the speaker); speaker and
  prompter sometimes overlap or follow each other within 20-50 ms.

## Truth
68 cut edges of a real edit, each labelled on a spectrogram (broadband +
high band, 5 ms resolution): where the speaker's voice really starts/ends and
where the nearest other sound is. Tolerance 20 ms. Errors: **clip** (cut inside
the kept word) and **leak** (cut includes the next/previous sound).

## Results (best variant of each method, tested blind)

- ASR word time + fixed padding (50/80 ms): clip 18, leak 6, correct 41
- ASR word time, no padding: clip 39, leak 5, correct 23
- Forced alignment (torchaudio MMS_FA) + padding: clip 18, leak 5, correct 45
- Local Whisper / stable-ts word times + padding: clip 8, leak 26, correct 27
- ffmpeg `silencedetect` (-35 dB, 0.25 s min) + margins: clip 0, leak 22, correct 18 (9 undecided)
- auto-editor (audio threshold + margin): clip 0, leak 20, correct 48
- Silero VAD + `cut_safety.py`: clip 1, leak 17, correct 48
- Energy envelope + band, symmetric thresholds: clip 2, leak 10, correct 56
- `edge_energy.py` (speaker level + hiss tails + glued-voice dip): clip 3, leak 1, correct 64

One of the three `edge_energy.py` clips came from content, not acoustics: the
full-file transcript had merged a phrase said twice into one sentence, so the
anchor word pointed at the wrong take. That is what `range_gates.py` catches.
The other two are acoustic limits the helper does not flag: a nasal ending
after an internal pause longer than 160 ms (clipped 78 ms) and an onset 30 ms
after a removed false start (clipped 38 ms). Listen to phrase-final nasals.

## Content gate on the same edit (82 kept ranges)
`range_gates.py --asr --second-asr openai` blocked every real problem in the
edit: a prompter-only range, a phrase repeated inside a range, a dubious range
heard as a different phrase by both models, and five joins that repeated or
restarted words. It also blocked two deliberate rhetorical repetitions, which
need a `keep_reason`. Each ASR alone missed one of the repetitions.

## Lessons
- Silence detectors and VAD cannot tell a quiet second voice from the speaker;
  they either abstain or keep it.
- ASR and alignment timings are word-level guesses; never cut at them.
- A transcript of the whole file is not evidence that a range is clean; a
  transcript of the range alone, from two models, is.

## Second video (4 min raw, prompter, 29 kept ranges)
Cuts inside running speech (dropping an aside said without a pause) broke the
first version: the edge followed the voice island to its end and kept the
dropped words (a two-word range came back with six extra words). Fixed by
cutting at the energy dip between the kept and the dropped word when both
share the island. Three more problems came from wrong full-file ASR times
(a kept word marked 0.3 s late, an inflated neighbour token, a 20 ms token):
- the neighbour must really share the island (its middle inside it);
- a kept token under 60 ms makes the cut unsafe until a short piece is probed;
- the isolated range transcript must start and end with the expected words.
That last check caught all three clipped onsets with no false alarm. The dip
also needs the 2.5-9 kHz band: a word-final s/z shared with the next word
("três sinais") sits after the broadband dip; it now stays with the kept word.
On the first video's edit the new rules moved two edges; one word end landed
12 ms from the spectrogram mark.

- Compare cut methods only on a content-corrected edit list; otherwise every
  variant repeats the same content error.
