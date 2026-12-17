"""Content gates for every kept speech range, before rendering.

A full-file transcript hides exactly the mistakes that reach the viewer:
it merges a repeated phrase into one sentence with stretched words, and it
skips a quiet second voice (prompter, director). This gate checks each kept
range on its own:

* level: the range never reaches the main speaker's level (prompter/room
  only) -> blocker; a quieter voice island of >= 120 ms inside it -> blocker;
* long ASR token (> 1.0 s) of the full-file transcript inside the range ->
  probe (hidden repetition or second voice);
* with ``--asr``: the exact range audio is transcribed on its own (AssemblyAI,
  cached per range). A repeated 2+ word run inside the range, or the same
  word(s) at the end of one range and the start of the next (a join that
  repeats speech) -> blocker. ``--second-asr openai`` adds an independent
  OpenAI transcription (needs OPENAI_API_KEY); repetition seen by either one
  counts, and disagreement between them -> probe.

Resolve every blocker before rendering: trim or drop the range, or record a
deliberate keep in the range as ``"keep_reason": "..."`` (rhetorical
repetition, scripted pause). For a probe, transcribe short pieces of the
range separately (1-3 s each) to locate the repetition, then re-cut.

Usage:
    python helpers/range_gates.py edit/edl.safe.json
    python helpers/range_gates.py edit/edl.safe.json --asr --language pt --second-asr openai
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_energy as ee  # noqa: E402

TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def tokens(text: str) -> list[str]:
    return [t.lower() for t in TOKEN.findall(text or "")]


def _fold(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def _same(a: str, b: str) -> bool:
    a, b = _fold(a), _fold(b)
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.75


def edge_words(expected: list[str], heard: list[str]) -> list[tuple[str, str, str]]:
    """Missing first/last expected word in the isolated transcript.

    A range whose edge clipped a word comes back without it ("economiza mais"
    for "vai economizar mais"). Returns (side, expected word, kind): blocker
    for words of 3+ letters, probe for 1-2 letter words that ASR may drop.
    """
    out = []
    if not expected or not heard:
        return out
    for side, exp, got, edge in (("start", expected[0], heard[:2], heard[0]), ("end", expected[-1], heard[-2:], heard[-1])):
        if not any(_same(exp, g) for g in got):
            out.append((side, exp, "blocker" if len(exp) >= 3 else "probe"))
        elif not _same(exp, edge):
            # expected word heard, but one more word sits beyond it: the edge may
            # carry the start of a dropped word
            out.append((side, f"{exp}' (extra '{edge}' beyond it)", "probe"))
    return out


def repeated_run(words: list[str], min_n: int = 2) -> str | None:
    for n in range(min(6, len(words) // 2), min_n - 1, -1):
        for i in range(len(words) - 2 * n + 1):
            if words[i:i + n] == words[i + n:i + 2 * n]:
                return " ".join(words[i:i + n])
    return None


def join_repeat(prev: list[str], nxt: list[str]) -> str | None:
    """Same word(s) on both sides of a join, or the next range restarting words
    already said at the end of the previous one ("onde eu vou estar | onde eu vou...")."""
    for n in (3, 2, 1):
        if len(prev) >= n and len(nxt) >= n and prev[-n:] == nxt[:n] and (n > 1 or len(prev[-1]) > 3):
            return " ".join(prev[-n:])
    tail = prev[-6:]
    for n in (3, 2):
        head = nxt[:n]
        if len(head) == n and any(tail[i:i + n] == head for i in range(len(tail) - n + 1)):
            return "restart: " + " ".join(head)
    return None


def cut_clip(source: Path, start: float, end: float, out: Path) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(source),
                    "-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac", str(out)], check=True)


def openai_text(clip: Path, cache: Path, language: str | None) -> str | None:
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8")).get("text")
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    import requests
    data = {"model": "gpt-transcribe", "temperature": "0"}
    if language:
        data["languages[]"] = language
    with clip.open("rb") as fh:
        r = requests.post("https://api.openai.com/v1/audio/transcriptions", headers={"Authorization": f"Bearer {key}"},
                          files={"file": (clip.name, fh, "audio/flac")}, data=data, timeout=300)
    if not r.ok:
        raise RuntimeError(f"OpenAI transcription returned {r.status_code}")
    cache.write_text(json.dumps(r.json(), ensure_ascii=False), encoding="utf-8")
    return r.json().get("text")


def main() -> None:
    ap = argparse.ArgumentParser(description="Per-range content gates (level, hidden repetition, repeated joins)")
    ap.add_argument("edl", type=Path)
    ap.add_argument("--edit-dir", type=Path)
    ap.add_argument("--asr", action="store_true", help="transcribe each range on its own (AssemblyAI, cached)")
    ap.add_argument("--second-asr", choices=["openai"], default=None)
    ap.add_argument("--language", default=None)
    ap.add_argument("--speaker-drop", type=float, default=13.0)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    edit_dir = (a.edit_dir or a.edl.parent).resolve()
    edl = json.loads(a.edl.read_text(encoding="utf-8"))
    ranges = edl.get("ranges", [])
    sources = edl.get("sources", {})
    tracks, fullwords = {}, {}
    for name in {r["source"] for r in ranges}:
        path = ee.resolve_path(sources[name], edit_dir)
        words = ee.load_words(edit_dir / "transcripts" / f"{name}.json")
        env = ee.energy_cache(path, edit_dir)
        tracks[name] = ee.Track(env["broad"], env["hf"], words, 12.0, a.speaker_drop, 0.07)
        fullwords[name] = words
    flags = []
    texts: list[list[str]] = []
    vdir = edit_dir / "verify" / "ranges"
    asr_text: dict[int, tuple[str, str | None]] = {}
    if a.asr:
        from concurrent.futures import ThreadPoolExecutor
        from transcribe import load_api_key, transcribe_one
        api_key = load_api_key()
        vdir.mkdir(parents=True, exist_ok=True)

        def job(i: int) -> tuple[int, tuple[str, str | None]]:
            r = ranges[i]
            src = ee.resolve_path(sources[r["source"]], edit_dir)
            s, e = float(r["start"]), float(r["end"])
            tag = hashlib.sha1(f"{src}:{s:.3f}:{e:.3f}".encode()).hexdigest()[:12]
            clip = vdir / f"r{i:03d}_{tag}.flac"
            if not clip.exists():
                cut_clip(src, s, e, clip)
            tp = transcribe_one(clip, vdir, api_key, language=a.language, verbose=False)
            t1 = json.loads(tp.read_text(encoding="utf-8")).get("text", "")
            t2 = openai_text(clip, vdir / f"{clip.stem}.openai.json", a.language) if a.second_asr == "openai" else None
            return i, (t1, t2)

        with ThreadPoolExecutor(6) as pool:
            asr_text = dict(pool.map(job, range(len(ranges))))
    for i, r in enumerate(ranges):
        name, s, e = r["source"], float(r["start"]), float(r["end"])
        tr = tracks[name]
        a0, a1 = tr.fr(s), min(len(tr.eb) - 1, tr.fr(e))
        if tr.eb[a0:a1 + 1].max() < tr.speaker_level:
            flags.append({"range": i, "kind": "blocker", "check": "level", "detail": "never reaches the main speaker level (prompter/room only)"})
        for k in range(len(tr.S)):
            if tr.S[k] >= a0 and tr.E[k] <= a1 and not tr.is_speaker(k) and not tr.is_tail(k) and (tr.E[k] - tr.S[k]) * ee.HOP >= 0.12:
                flags.append({"range": i, "kind": "blocker", "check": "quiet_voice", "t": round(tr.t(tr.S[k]), 3),
                              "detail": f"quieter voice {round((tr.E[k]-tr.S[k])*ee.HOP,2)} s inside the range"})
        for w in fullwords[name]:
            if float(w["end"]) > s and float(w["start"]) < e and float(w["end"]) - float(w["start"]) > 1.0:
                flags.append({"range": i, "kind": "probe", "check": "long_token", "t": float(w["start"]),
                              "detail": f"'{w.get('text','')}' lasts {float(w['end'])-float(w['start']):.2f} s"})
        if a.asr:
            t1, t2 = asr_text[i]
            w1 = tokens(t1)
            alt = []
            if a.second_asr == "openai":
                if t2 is not None:
                    alt = tokens(t2)
                    if difflib.SequenceMatcher(None, w1, alt).ratio() < 0.8:
                        flags.append({"range": i, "kind": "probe", "check": "asr_disagree", "detail": f"{t1!r} vs {t2!r}"})
            if r.get("text"):
                expected = tokens(r["text"])
            else:
                s0 = float(r.get("semantic_start", s)); e0 = float(r.get("semantic_end", e))
                expected = tokens(" ".join(w.get("text", "") for w in fullwords[name]
                                           if s0 - 0.02 <= (float(w["start"]) + float(w["end"])) / 2 <= e0 + 0.02))
            if not r.get("edge_checked"):
                for side, exp, kind in edge_words(expected, w1):
                    flags.append({"range": i, "kind": kind, "check": f"edge_word_{side}",
                                  "detail": f"expected '{exp}' at the {side}, the range alone sounds like {t1!r}"})
            for label, ws in (("asr", w1), ("asr2", alt)):
                rep = repeated_run(ws)
                if rep and not r.get("keep_reason"):
                    flags.append({"range": i, "kind": "blocker", "check": f"repeat_{label}", "detail": f"'{rep}' said twice inside the range"})
            texts.append(w1 if not alt else (w1, alt))
    if a.asr:
        for i in range(len(texts) - 1):
            p, n = texts[i], texts[i + 1]
            pairs = [(p, n)] if not isinstance(p, tuple) and not isinstance(n, tuple) else \
                [(x, y) for x in (p if isinstance(p, tuple) else (p,)) for y in (n if isinstance(n, tuple) else (n,))]
            for x, y in pairs:
                rep = join_repeat(x, y)
                if rep and not ranges[i + 1].get("keep_reason"):
                    flags.append({"range": i + 1, "kind": "blocker", "check": "join_repeat", "detail": f"'{rep}' ends range {i} and starts range {i+1}"})
                    break
    blockers = [f for f in flags if f["kind"] == "blocker"]
    report = {"status": "blocked" if blockers else ("probe" if flags else "clean"), "ranges": len(ranges), "flags": flags}
    out = a.report or edit_dir / "verify" / "range_gates.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"range gates: {report['status']} | {len(ranges)} ranges | {len(blockers)} blockers | {len(flags)-len(blockers)} probes")
    for f in flags:
        print(f"  range {f['range']} {f['kind']} {f['check']}: {f['detail']}")
    sys.exit(2 if blockers else 0)


if __name__ == "__main__":
    main()
