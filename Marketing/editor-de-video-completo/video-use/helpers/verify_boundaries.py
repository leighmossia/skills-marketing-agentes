"""Verify encoded joins with Silero VAD plus a lightweight PCM click check.

Join times must come from the actual rendered segment durations, not EDL math.
The saved JSON is compact and stdout prints only exceptions.

Usage:
    python helpers/verify_boundaries.py preview.mp4 --segments-dir clips_preview
    python helpers/verify_boundaries.py preview.mp4 --boundaries 4.133 8.267
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from vad import DEFAULT_MODEL, SAMPLE_RATE, ensure_vad_cache, read_pcm


PROTECTED_ROOM = 0.030
NEAR_ROOM = 0.080
MAX_COMBINED_ROOM = 0.300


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


def boundaries_from_segments(paths: list[Path]) -> tuple[list[float], list[float]]:
    durations = [ffprobe_duration(path) for path in paths]
    boundaries: list[float] = []
    elapsed = 0.0
    for duration in durations[:-1]:
        elapsed += duration
        boundaries.append(elapsed)
    return boundaries, durations


def overlap_seconds(speech: list[dict], start: float, end: float) -> float:
    return sum(
        max(0.0, min(end, float(item["end"])) - max(start, float(item["start"])))
        for item in speech
    )


def nearest_room(speech: list[dict], boundary: float, duration: float) -> tuple[float, float]:
    previous_end = 0.0
    next_start = duration
    for interval in speech:
        start, end = float(interval["start"]), float(interval["end"])
        if end <= boundary:
            previous_end = max(previous_end, end)
        elif start >= boundary:
            next_start = min(next_start, start)
            break
        else:
            return 0.0, 0.0
    return max(0.0, boundary - previous_end), max(0.0, next_start - boundary)


def energy_speech(video: Path) -> tuple[list[dict], np.ndarray]:
    """Voice-active intervals from the same envelope edge_energy.py cuts with.

    Silero's 32 ms frames and padding mark the 30 ms fade beside a tight,
    correct energy edge as speech; measure the render with the cutting method.
    """
    import edge_energy as ee

    x48 = ee.decode_mono(video)
    broad, hf = ee.envelopes(x48)
    active = (broad > ee.local_floor(broad) + 12.0) | (hf > ee.local_floor(hf) + 12.0)
    idx = np.flatnonzero(active)
    speech: list[dict] = []
    if len(idx):
        brk = np.flatnonzero(np.diff(idx) > int(0.07 / ee.HOP))
        for s, e in zip(np.r_[idx[0], idx[brk + 1]], np.r_[idx[brk], idx[-1]]):
            if (e - s + 1) * ee.HOP >= 0.025:
                speech.append({"start": s * ee.HOP + ee.WIN / 2 - ee.HOP / 2, "end": e * ee.HOP + ee.WIN / 2 + ee.HOP / 2})
    step = SR48 // SAMPLE_RATE
    pcm = x48[: len(x48) // step * step].reshape(-1, step).mean(axis=1).astype(np.float32)
    return speech, pcm


SR48 = 48000


def click_metrics(pcm: np.ndarray, boundary: float) -> tuple[float, float]:
    index = min(max(1, int(round(boundary * SAMPLE_RATE))), max(1, pcm.size - 1))
    step = float(abs(pcm[index] - pcm[index - 1]))
    radius = max(1, int(0.010 * SAMPLE_RATE))
    local = pcm[max(0, index - radius) : min(pcm.size, index + radius)]
    local_rms = float(np.sqrt(np.mean(local * local))) if local.size else 0.0
    ratio = step / max(local_rms, 1e-4)
    return step, ratio


def verify_rendered_boundaries(
    video: Path,
    edit_dir: Path,
    boundaries: list[float],
    segment_durations: list[float] | None = None,
    model_path: Path = DEFAULT_MODEL,
    report_path: Path | None = None,
    max_combined_room: float = MAX_COMBINED_ROOM,
    detector: str = "silero",
) -> dict:
    duration = ffprobe_duration(video)
    if detector == "energy":
        speech, pcm = energy_speech(video)
    else:
        vad_path, _ = ensure_vad_cache(video, edit_dir, model_path=model_path)
        vad_data = json.loads(vad_path.read_text(encoding="utf-8"))
        speech = vad_data.get("speech", [])
        pcm = read_pcm(Path(vad_data["audio_cache"]))
    checks: list[dict] = []
    exceptions: list[dict] = []

    for index, boundary in enumerate(boundaries, start=1):
        protected_overlap = overlap_seconds(
            speech,
            boundary - PROTECTED_ROOM,
            boundary + PROTECTED_ROOM,
        )
        room_before, room_after = nearest_room(speech, boundary, duration)
        step, click_ratio = click_metrics(pcm, boundary)
        speech_touches_fade = protected_overlap > 0.001
        click_suspect = step > 0.08 and click_ratio > 4.0
        tight = min(room_before, room_after) < NEAR_ROOM
        combined_room = room_before + room_after
        loose = combined_room > max_combined_room
        status = (
            "unsafe"
            if speech_touches_fade or click_suspect
            else ("loose" if loose else ("tight" if tight else "safe"))
        )
        check = {
            "join": index,
            "time": round(boundary, 6),
            "status": status,
            "speech_in_fade_ms": round(protected_overlap * 1000, 2),
            "room_before_ms": round(room_before * 1000, 2),
            "room_after_ms": round(room_after * 1000, 2),
            "combined_room_ms": round(combined_room * 1000, 2),
            "sample_step": round(step, 6),
            "click_ratio": round(click_ratio, 2),
        }
        checks.append(check)
        if status != "safe":
            exceptions.append(check)

    opening_room = float(speech[0]["start"]) if speech else duration
    closing_room = duration - float(speech[-1]["end"]) if speech else duration
    for edge, room in (("opening", opening_room), ("closing", closing_room)):
        if room < PROTECTED_ROOM:
            exceptions.append({
                "edge": edge,
                "status": "unsafe",
                "room_ms": round(room * 1000, 2),
            })

    unsafe = sum(1 for item in exceptions if item["status"] == "unsafe")
    loose = sum(1 for item in exceptions if item["status"] == "loose")
    tight = sum(1 for item in exceptions if item["status"] == "tight")
    report = {
        "status": "unsafe" if unsafe else ("loose" if loose else ("tight" if tight else "safe")),
        "video": str(video.resolve()),
        "duration": round(duration, 6),
        "segment_durations": [round(value, 6) for value in (segment_durations or [])],
        "joins": len(boundaries),
        "unsafe": unsafe,
        "loose": loose,
        "tight": tight,
        "max_combined_room_ms": round(max_combined_room * 1000, 2),
        "exceptions": exceptions,
        "checks": checks,
    }
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def print_report(report: dict) -> None:
    print(
        f"rendered boundary QC: {report['status']} | {report['joins']} joins | "
        f"{report['tight']} tight | {report.get('loose', 0)} loose | {report['unsafe']} unsafe"
    )
    for item in report.get("exceptions", []):
        if item.get("join"):
            print(
                f"  join {item['join']:02d} at {item['time']:.3f}s: {item['status']} | "
                f"speech={item['speech_in_fade_ms']:.1f}ms | "
                f"room={item['room_before_ms']:.1f}/{item['room_after_ms']:.1f}ms | "
                f"combined={item['combined_room_ms']:.1f}ms | "
                f"click={item['click_ratio']:.1f}x"
            )
        else:
            print(f"  {item['edge']}: unsafe | room={item['room_ms']:.1f}ms")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify encoded audio boundaries")
    parser.add_argument("video", type=Path)
    parser.add_argument("--segments-dir", type=Path, default=None)
    parser.add_argument("--boundaries", type=float, nargs="*", default=None)
    parser.add_argument("--edit-dir", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument(
        "--max-combined-room-ms",
        type=float,
        default=MAX_COMBINED_ROOM * 1000,
        help="flag joins whose measured post-encode room exceeds this total (default: 300)",
    )
    args = parser.parse_args()

    video = args.video.resolve()
    if not video.exists():
        sys.exit(f"video not found: {video}")
    edit_dir = (args.edit_dir or video.parent).resolve()
    segment_durations: list[float] = []
    if args.segments_dir:
        segments = sorted(args.segments_dir.resolve().glob("seg_*.mp4"))
        if not segments:
            sys.exit(f"no seg_*.mp4 files found in {args.segments_dir}")
        boundaries, segment_durations = boundaries_from_segments(segments)
    else:
        boundaries = args.boundaries or []
    report_path = (args.report or edit_dir / "verify" / "boundaries.json").resolve()
    report = verify_rendered_boundaries(
        video,
        edit_dir,
        boundaries,
        segment_durations=segment_durations,
        model_path=args.model,
        report_path=report_path,
        max_combined_room=args.max_combined_room_ms / 1000,
    )
    print_report(report)
    print(f"compact report: {report_path}")
    if report["unsafe"] or report.get("loose", 0):
        sys.exit(2)


if __name__ == "__main__":
    main()
