"""Snap semantic EDL ranges to safe acoustic edges using Silero VAD.

AssemblyAI word timestamps choose the intended first/last word. Silero VAD
finds the surrounding acoustic onset/decay. Only deterministic edge metadata
and compact exceptions are emitted; raw VAD data stays in edit/vad/.

Usage:
    python helpers/cut_safety.py edit/edl.json -o edit/edl.safe.json
    python helpers/cut_safety.py edit/edl.json --check-only
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from vad import DEFAULT_MODEL, SileroOnnx, ensure_vad_cache


MIN_ROOM = 0.030
DEFAULT_ROOM = 0.080
OPENING_ROOM = 0.180
CLOSING_ROOM = 0.120
ANCHOR_TOLERANCE = 0.600


def resolve_path(value: str, base: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base / path).resolve()


def load_words(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        word for word in data.get("words", [])
        if word.get("type", "word") == "word"
        and word.get("start") is not None
        and word.get("end") is not None
    ]


def find_anchor_word(words: list[dict], value: float, edge: str) -> tuple[int, dict] | None:
    key = "start" if edge == "start" else "end"
    ranked = sorted(
        enumerate(words),
        key=lambda item: abs(float(item[1][key]) - value),
    )
    if not ranked:
        return None
    index, word = ranked[0]
    if abs(float(word[key]) - value) > ANCHOR_TOLERANCE:
        return None
    return index, word


def speech_interval_for_word(
    speech: list[dict],
    word: dict,
    tolerance: float = 0.150,
) -> tuple[int, dict] | None:
    start = float(word["start"])
    end = float(word["end"])
    midpoint = (start + end) / 2
    candidates: list[tuple[float, int, dict]] = []
    for index, interval in enumerate(speech):
        a, b = float(interval["start"]), float(interval["end"])
        if a - tolerance <= midpoint <= b + tolerance:
            distance = 0.0 if a <= midpoint <= b else min(abs(midpoint - a), abs(midpoint - b))
            candidates.append((distance, index, interval))
    if not candidates:
        return None
    _, index, interval = min(candidates, key=lambda item: item[0])
    return index, interval


def ffprobe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def _edge_status(room: float, blockers: list[str]) -> str:
    if blockers or room < MIN_ROOM:
        return "unsafe"
    if room < DEFAULT_ROOM:
        return "tight"
    return "safe"


def protect_range(
    item: dict,
    words: list[dict],
    vad_data: dict,
    source_duration: float,
    range_index: int,
    range_count: int,
) -> tuple[dict, list[dict]]:
    original_start = float(item["start"])
    original_end = float(item["end"])
    start_anchor = find_anchor_word(words, float(item.get("word_start", original_start)), "start")
    end_anchor = find_anchor_word(words, float(item.get("word_end", original_end)), "end")
    exceptions: list[dict] = []

    if start_anchor is None or end_anchor is None:
        missing = "start" if start_anchor is None else "end"
        issue = {
            "range": range_index,
            "source": item["source"],
            "edge": missing,
            "status": "unsafe",
            "reason": "no AssemblyAI word anchor within 600ms",
        }
        return dict(item), [issue]

    start_word_index, first_word = start_anchor
    end_word_index, last_word = end_anchor
    if start_word_index > end_word_index:
        return dict(item), [{
            "range": range_index,
            "source": item["source"],
            "edge": "range",
            "status": "unsafe",
            "reason": "semantic start occurs after semantic end",
        }]

    speech = vad_data.get("speech", [])
    start_interval = speech_interval_for_word(speech, first_word)
    end_interval = speech_interval_for_word(speech, last_word)
    if start_interval is None or end_interval is None:
        missing = "start" if start_interval is None else "end"
        return dict(item), [{
            "range": range_index,
            "source": item["source"],
            "edge": missing,
            "status": "unsafe",
            "reason": "Silero found no speech around the selected word",
        }]

    start_vad_index, start_vad = start_interval
    end_vad_index, end_vad = end_interval

    acoustic_start = min(float(first_word["start"]), float(start_vad["start"]))
    acoustic_end = max(float(last_word["end"]), float(end_vad["end"]))
    previous_speech_end = (
        float(speech[start_vad_index - 1]["end"]) if start_vad_index > 0 else 0.0
    )
    next_speech_start = (
        float(speech[end_vad_index + 1]["start"])
        if end_vad_index + 1 < len(speech)
        else source_duration
    )

    start_blockers: list[str] = []
    end_blockers: list[str] = []
    if start_word_index > 0:
        previous_word = words[start_word_index - 1]
        if float(previous_word["end"]) > acoustic_start + 0.010:
            start_blockers.append(f"previous word overlaps VAD onset: {previous_word.get('text', '')}")
    if end_word_index + 1 < len(words):
        next_word = words[end_word_index + 1]
        if float(next_word["start"]) < acoustic_end - 0.010:
            end_blockers.append(f"next word overlaps VAD decay: {next_word.get('text', '')}")

    available_before = max(0.0, acoustic_start - previous_speech_end)
    available_after = max(0.0, next_speech_start - acoustic_end)
    start_target = OPENING_ROOM if range_index == 0 else DEFAULT_ROOM
    end_target = CLOSING_ROOM if range_index == range_count - 1 else DEFAULT_ROOM
    start_room = min(start_target, available_before)
    end_room = min(end_target, available_after)
    safe_start = max(0.0, acoustic_start - start_room)
    safe_end = min(source_duration, acoustic_end + end_room)

    start_status = _edge_status(start_room, start_blockers)
    end_status = _edge_status(end_room, end_blockers)
    edge_details = [
        {
            "edge": "start",
            "status": start_status,
            "word": first_word.get("text", ""),
            "word_time": round(float(first_word["start"]), 3),
            "acoustic_time": round(acoustic_start, 3),
            "room_ms": round(start_room * 1000),
            "blockers": start_blockers,
        },
        {
            "edge": "end",
            "status": end_status,
            "word": last_word.get("text", ""),
            "word_time": round(float(last_word["end"]), 3),
            "acoustic_time": round(acoustic_end, 3),
            "room_ms": round(end_room * 1000),
            "blockers": end_blockers,
        },
    ]
    for detail in edge_details:
        if detail["status"] != "safe":
            exceptions.append({"range": range_index, "source": item["source"], **detail})

    protected = dict(item)
    protected["semantic_start"] = round(float(first_word["start"]), 6)
    protected["semantic_end"] = round(float(last_word["end"]), 6)
    protected["start"] = round(safe_start, 6)
    protected["end"] = round(safe_end, 6)
    protected["cut_safety"] = {
        "start": {key: value for key, value in edge_details[0].items() if key != "edge"},
        "end": {key: value for key, value in edge_details[1].items() if key != "edge"},
    }
    if safe_end <= safe_start:
        exceptions.append({
            "range": range_index,
            "source": item["source"],
            "edge": "range",
            "status": "unsafe",
            "reason": "protected range has zero or negative duration",
        })
    return protected, exceptions


def prepare_safe_edl(
    edl: dict,
    edit_dir: Path,
    model_path: Path = DEFAULT_MODEL,
    report_path: Path | None = None,
) -> tuple[dict, dict]:
    protected_edl = dict(edl)
    protected_ranges: list[dict] = []
    exceptions: list[dict] = []
    runtime: SileroOnnx | None = None
    sources = edl.get("sources", {})

    source_context: dict[str, tuple[list[dict], dict, float]] = {}
    for source_name in {item["source"] for item in edl.get("ranges", [])}:
        if source_name not in sources:
            raise ValueError(f"EDL source is not declared: {source_name}")
        source_path = resolve_path(sources[source_name], edit_dir)
        transcript_path = edit_dir / "transcripts" / f"{source_name}.json"
        if not transcript_path.exists():
            raise FileNotFoundError(f"AssemblyAI transcript missing: {transcript_path}")
        vad_path, runtime = ensure_vad_cache(
            source_path,
            edit_dir,
            model=runtime,
            model_path=model_path,
        )
        source_context[source_name] = (
            load_words(transcript_path),
            json.loads(vad_path.read_text(encoding="utf-8")),
            ffprobe_duration(source_path),
        )

    ranges = edl.get("ranges", [])
    for index, item in enumerate(ranges):
        words, vad_data, duration = source_context[item["source"]]
        protected, range_exceptions = protect_range(
            item,
            words,
            vad_data,
            duration,
            range_index=index,
            range_count=len(ranges),
        )
        protected_ranges.append(protected)
        exceptions.extend(range_exceptions)

    protected_edl["ranges"] = protected_ranges
    protected_edl["cut_safety_version"] = 1
    unsafe = [item for item in exceptions if item.get("status") == "unsafe"]
    tight = [item for item in exceptions if item.get("status") == "tight"]
    report = {
        "status": "unsafe" if unsafe else ("tight" if tight else "safe"),
        "ranges": len(ranges),
        "edges": len(ranges) * 2,
        "unsafe": len(unsafe),
        "tight": len(tight),
        "exceptions": exceptions,
    }
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return protected_edl, report


def print_report(report: dict) -> None:
    print(
        f"cut safety: {report['status']} | {report['edges']} edges | "
        f"{report['tight']} tight | {report['unsafe']} unsafe"
    )
    for issue in report.get("exceptions", []):
        reason = "; ".join(issue.get("blockers", [])) or issue.get("reason", "limited room")
        room = f" ({issue['room_ms']}ms)" if issue.get("room_ms") is not None else ""
        print(
            f"  range {issue['range']:02d} {issue['source']} {issue['edge']}: "
            f"{issue['status']}{room} - {reason}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Protect EDL cut edges with AssemblyAI + Silero VAD")
    parser.add_argument("edl", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    edl_path = args.edl.resolve()
    if not edl_path.exists():
        sys.exit(f"EDL not found: {edl_path}")
    edit_dir = edl_path.parent
    output = (args.output or edit_dir / "edl.safe.json").resolve()
    report_path = (args.report or edit_dir / "verify" / "cut_safety.json").resolve()
    try:
        protected, report = prepare_safe_edl(
            json.loads(edl_path.read_text(encoding="utf-8")),
            edit_dir,
            model_path=args.model,
            report_path=report_path,
        )
    except (FileNotFoundError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))

    print_report(report)
    if not args.check_only:
        output.write_text(json.dumps(protected, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"protected EDL: {output}")
    print(f"compact report: {report_path}")
    if report["unsafe"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
