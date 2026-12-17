#!/usr/bin/env python3
"""Flag internal pauses, anomalous ASR timing and production cues inside EDL ranges."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
from restart_checks import restart_candidates, review_signature, restart_gate

CUE_PATTERNS = (
    r"\b(?:risos?|risada|laughs?|laughter)\b",
    r"\b(?:corta|cut|câmera|camera|gravando|rolling|valendo|ação|action)\b",
    r"\b(?:de novo|again|repete|repeat|recomeça|restart)\b",
    r"\b(?:um|one)[, ]+(?:dois|two)[, ]+(?:três|three)\b",
)


def finite(value: object, label: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite {label}: {value}")
    return number


def load_words(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    words = payload.get("words") or []
    return [row for row in words if isinstance(row, dict)]


def load_speech(path: Path) -> list[tuple[float, float]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("speech") or payload.get("segments") or payload.get("intervals") or []
    intervals = []
    for row in rows:
        if isinstance(row, dict):
            start, end = finite(row.get("start"), "VAD start"), finite(row.get("end"), "VAD end")
        else:
            start, end = finite(row[0], "VAD start"), finite(row[1], "VAD end")
        if end > start:
            intervals.append((start, end))
    return intervals


def clipped_intervals(intervals: list[tuple[float, float]], start: float, end: float) -> list[tuple[float, float]]:
    return [(max(start, left), min(end, right)) for left, right in intervals if right > start and left < end]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("edl", type=Path)
    parser.add_argument("--edit-dir", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--internal-gap-ms", type=int, default=750)
    parser.add_argument("--blocking-gap-ms", type=int, default=1200)
    parser.add_argument("--short-token-max-chars", type=int, default=3)
    parser.add_argument("--anomalous-token-ms", type=int, default=1000)
    args = parser.parse_args()

    edit_dir = (args.edit_dir or args.edl.resolve().parent).resolve()
    edl = json.loads(args.edl.read_text(encoding="utf-8"))
    ranges = edl.get("ranges") or []
    cache: dict[str, tuple[list[dict], list[tuple[float, float]]]] = {}
    checks = []
    blocking = 0

    for index, item in enumerate(ranges, 1):
        source = str(item.get("source") or "")
        start, end = finite(item.get("start"), "range start"), finite(item.get("end"), "range end")
        if source not in cache:
            transcript = edit_dir / "transcripts" / f"{source}.json"
            vad = edit_dir / "vad" / f"{source}.json"
            if not transcript.exists() or not vad.exists():
                raise FileNotFoundError(f"missing transcript or VAD for {source}")
            cache[source] = (load_words(transcript), load_speech(vad))
        words, speech = cache[source]
        # Hygiene is about the selected semantic take, not the acoustic room
        # added around it by cut_safety.  A following word can legitimately
        # begin inside the room while remaining outside the chosen take.
        semantic_start = finite(item.get("semantic_start", start), "semantic start")
        semantic_end = finite(item.get("semantic_end", end), "semantic end")
        selected_words = [row for row in words if finite(row.get("end"), "word end") > semantic_start and finite(row.get("start"), "word start") < semantic_end]
        selected_speech = clipped_intervals(speech, semantic_start, semantic_end)
        flags = []

        for left, right in zip(selected_speech, selected_speech[1:]):
            gap_ms = round((right[0] - left[1]) * 1000)
            if gap_ms >= args.internal_gap_ms:
                severity = "blocker" if gap_ms >= args.blocking_gap_ms else "review"
                flags.append({"type": "internal_silence", "severity": severity, "start": left[1], "end": right[0], "duration_ms": gap_ms})

        for word in selected_words:
            token = str(word.get("text") or "").strip()
            duration_ms = round((finite(word.get("end"), "word end") - finite(word.get("start"), "word start")) * 1000)
            compact = re.sub(r"\W+", "", token, flags=re.UNICODE)
            if compact and len(compact) <= args.short_token_max_chars and duration_ms >= args.anomalous_token_ms:
                flags.append({"type": "anomalous_word_duration", "severity": "blocker", "word": token, "start": word.get("start"), "end": word.get("end"), "duration_ms": duration_ms})
            if token.endswith(("—", "-")):
                flags.append({"type": "abandoned_word_or_phrase", "severity": "review", "word": token, "start": word.get("start"), "end": word.get("end")})

        text = " ".join(str(row.get("text") or "") for row in selected_words)
        for pattern in CUE_PATTERNS:
            if re.search(pattern, text, flags=re.IGNORECASE):
                flags.append({"type": "production_cue", "severity": "blocker", "pattern": pattern})

        restart_flags = restart_candidates(selected_words, selected_speech)
        signature = review_signature(source, start, end, selected_words, selected_speech)
        restart_passed = restart_gate(item.get("restart_review"), signature, start, end, restart_flags)
        flags.extend(restart_flags)
        if not restart_passed:
            flags.append({"type": "restart_review_required", "severity": "blocker", "signature": signature,
                          "reason": "Review the entire range; generic approval and whole-file ASR cannot clear restarts."})
        review = item.get("interior_hygiene_review") or {}
        reviewed = review.get("status") == "approved" and bool(str(review.get("notes") or "").strip())
        unresolved = [flag for flag in flags if flag["severity"] == "blocker" and not (restart_passed and flag in restart_flags)]
        blocked = not restart_passed or bool(unresolved and not reviewed)
        if blocked:
            blocking += 1
        checks.append({
            "range": index,
            "source": source,
            "beat": item.get("beat"),
            "start": start,
            "end": end,
            "speech_islands": len(selected_speech),
            "flags": flags,
            "review": review or None,
            "restart_review_signature": signature,
            "status": "blocked" if blocked else ("approved_after_review" if reviewed or restart_flags else ("review" if flags else "clean")),
        })

    result = {
        "version": 1,
        "status": "blocked" if blocking else "ok",
        "ranges": len(ranges),
        "blocking_ranges": blocking,
        "thresholds": {
            "internal_gap_ms": args.internal_gap_ms,
            "blocking_gap_ms": args.blocking_gap_ms,
            "anomalous_token_ms": args.anomalous_token_ms,
        },
        "checks": checks,
    }
    report = args.report or edit_dir / "verify" / "range_hygiene.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
