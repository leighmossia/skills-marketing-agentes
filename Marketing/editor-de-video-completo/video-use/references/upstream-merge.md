# Updating video-use without losing the local adaptations

Use a reviewed three-way merge: **the accepted upstream base, this adapted version, and the new upstream version**. Never replace the folder with a fresh upstream install.

## Protected behaviour

- AssemblyAI word-level transcription, normalization and source-signature caching.
- Energy-based edges, Silero VAD, cached PCM, compact exception reports, encoded-boundary and semantic QC.
- Range gates, restart review, zoom support, motion rules and learning from the user's final edits.
- Audio rebuilt to each segment's exact video duration at concat.
- Premiere XML generation (`helpers/premiere_xml.py` and its reference).

## Procedure

1. Copy the current folder and its hashes before editing.
2. Fetch the accepted base and the target commit as data into an isolated folder. Read the changelog, scripts, dependencies and tests. Do not run installers as part of the merge.
3. Merge each changed file. A merge without text conflicts still needs semantic review. For each conflict, keep the local behaviour, port the compatible fix, or leave it pending with a reason. Provider replacements, cache keys, source-track changes and new dependencies need particular care.
4. Run the tests in the isolated copy with synthetic inputs. Do not spend API credits to test a merge.
5. Record accepted and pending changes by upstream commit in `ORIGEM.txt`. Do not advance the accepted base to a commit whose changes remain unmerged.
6. Apply only the reviewed files.

## State of this version

Accepted base: `92c2b34e44c205cbc2acae7f6ca7c1c219d5dd66`. Reviewed up to `43cfc566833548093455c9d4a46bd69913b7e552`.

Accepted from the reviewed commit: source-derived rational output FPS and `--fps`; phrase-aware caption chunks; an error instead of a silent export when the subtitle file is missing; more defensive orientation parsing.

Pending: upstream `--audio-track`, silence-before-upload checks and per-track transcript names. The AssemblyAI upload, VAD/PCM caches and EDL consumers are keyed by source name, so a partial port could mix the transcript of one track with the audio of another.
