"""Run the final AssemblyAI semantic regression and print differences only.

Silero/RMS prove acoustic edges. This helper separately catches missing,
duplicated or reordered words in the rendered preview. The verification
transcript is cached under edit/verify/asr/ and invalidates when the render
changes.

Usage:
    python helpers/verify_transcript.py preview.mp4 edl.safe.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from transcribe import load_api_key, transcribe_one


TOKEN_RE = re.compile(r"[\wÀ-ÖØ-öø-ÿ]+", re.UNICODE)


def tokens(text: str) -> list[str]:
    return [match.group(0).casefold() for match in TOKEN_RE.finditer(text)]


def intended_tokens(edl: dict, edit_dir: Path) -> list[str]:
    transcript_cache: dict[str, dict] = {}
    intended: list[str] = []
    for item in edl.get("ranges", []):
        source = item["source"]
        if source not in transcript_cache:
            path = edit_dir / "transcripts" / f"{source}.json"
            if not path.exists():
                raise FileNotFoundError(f"source transcript missing: {path}")
            transcript_cache[source] = json.loads(path.read_text(encoding="utf-8"))
        start = float(item.get("semantic_start", item["start"]))
        end = float(item.get("semantic_end", item["end"]))
        for word in transcript_cache[source].get("words", []):
            if word.get("type", "word") != "word":
                continue
            word_start, word_end = word.get("start"), word.get("end")
            if word_start is None or word_end is None:
                continue
            if float(word_start) + 0.001 >= start and float(word_end) - 0.001 <= end:
                intended.extend(tokens(str(word.get("text", ""))))
    return intended


def compare_tokens(expected: list[str], actual: list[str]) -> dict:
    matcher = SequenceMatcher(a=expected, b=actual, autojunk=False)
    differences: list[dict] = []
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            continue
        expected_chunk = expected[a0:a1]
        actual_chunk = actual[b0:b1]
        differences.append({
            "type": tag,
            "expected": compact_tokens(expected_chunk),
            "actual": compact_tokens(actual_chunk),
            "expected_count": len(expected_chunk),
            "actual_count": len(actual_chunk),
            "expected_index": a0,
            "actual_index": b0,
        })
    ratio = matcher.ratio()
    return {
        "status": "safe" if not differences else "review",
        "similarity": round(ratio, 4),
        "expected_words": len(expected),
        "actual_words": len(actual),
        "differences": differences,
    }


def compact_tokens(values: list[str], limit: int = 12) -> list[str]:
    if len(values) <= limit:
        return values
    half = limit // 2
    return values[:half] + ["…"] + values[-half:]


def print_report(report: dict) -> None:
    print(
        f"semantic QC: {report['status']} | similarity {report['similarity']:.1%} | "
        f"{report['expected_words']} expected / {report['actual_words']} actual words"
    )
    for item in report["differences"][:8]:
        expected = " ".join(item["expected"]) or "∅"
        actual = " ".join(item["actual"]) or "∅"
        print(f"  {item['type']} at word {item['expected_index']}: [{expected}] -> [{actual}]")
    if len(report["differences"]) > 8:
        print(f"  ... {len(report['differences']) - 8} additional difference block(s) in report")


def verify_rendered_transcript(
    video: Path,
    edl_path: Path,
    language: str | None = None,
    report_path: Path | None = None,
) -> dict:
    edit_dir = edl_path.parent
    asr_dir = edit_dir / "verify" / "asr"
    transcript_path = transcribe_one(
        video,
        asr_dir,
        load_api_key(),
        language=language,
    )
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    actual_data = json.loads(transcript_path.read_text(encoding="utf-8"))
    expected = intended_tokens(edl, edit_dir)
    if not expected:
        raise ValueError("no intended words found in the EDL source ranges")
    actual = [
        token
        for word in actual_data.get("words", [])
        for token in tokens(str(word.get("text", "")))
        if word.get("type", "word") == "word"
    ]
    report = compare_tokens(expected, actual)
    destination = report_path or edit_dir / "verify" / "semantic.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="AssemblyAI regression check for a rendered preview")
    parser.add_argument("video", type=Path)
    parser.add_argument("edl", type=Path)
    parser.add_argument("--language", type=str, default=None)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    video = args.video.resolve()
    edl_path = args.edl.resolve()
    if not video.exists() or not edl_path.exists():
        sys.exit("video or EDL not found")
    report_path = (args.report or edl_path.parent / "verify" / "semantic.json").resolve()
    report = verify_rendered_transcript(
        video,
        edl_path,
        language=args.language,
        report_path=report_path,
    )
    print_report(report)
    print(f"compact report: {report_path}")
    if report["status"] != "safe":
        sys.exit(2)


if __name__ == "__main__":
    main()
