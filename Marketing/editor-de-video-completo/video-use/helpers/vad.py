"""Fast local speech detection with the vendored Silero VAD ONNX model.

AssemblyAI remains the semantic authority. This helper only maps acoustic
speech/non-speech intervals so cut edges can be protected deterministically.

The ONNX session is CPU-only, single-threaded and loaded once per invocation.
Extracted 16 kHz PCM and VAD results are cached under <edit_dir>/.

Usage:
    python helpers/vad.py clip1.mp4 clip2.mp4 --edit-dir ./edit
    python helpers/vad.py /path/to/videos --edit-dir /path/to/videos/edit
    python helpers/vad.py clip.mp4 --force
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np


SAMPLE_RATE = 16_000
WINDOW_SAMPLES = 512
CONTEXT_SAMPLES = 64
MODEL_VERSION = "v6.2"
DEFAULT_MODEL = Path(__file__).resolve().parent.parent / "models" / "silero_vad.onnx"
MEDIA_EXTS = {
    ".aac", ".aiff", ".flac", ".m4a", ".m4v", ".mkv", ".mov", ".mp3",
    ".mp4", ".ogg", ".wav", ".webm",
}


def source_signature(path: Path) -> dict[str, object]:
    stat = path.stat()
    return {
        "path": str(path.resolve()),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


@lru_cache(maxsize=4)
def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, AttributeError):
        return {}


def _same_signature(actual: dict, expected: dict) -> bool:
    return all(actual.get(key) == expected.get(key) for key in ("path", "size", "mtime_ns"))


def ensure_pcm_cache(source: Path, edit_dir: Path, force: bool = False) -> Path:
    """Return a mono 16 kHz PCM WAV, extracting it once when needed."""
    cache_dir = edit_dir / "audio_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    wav_path = cache_dir / f"{source.stem}.wav"
    meta_path = cache_dir / f"{source.stem}.json"
    signature = source_signature(source)
    meta = _json(meta_path)

    if (
        not force
        and wav_path.exists()
        and wav_path.stat().st_size > 44
        and _same_signature(meta.get("source", {}), signature)
        and meta.get("sample_rate") == SAMPLE_RATE
    ):
        return wav_path

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(source), "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le", str(wav_path),
    ]
    subprocess.run(cmd, check=True)
    meta_path.write_text(
        json.dumps(
            {"source": signature, "sample_rate": SAMPLE_RATE, "format": "pcm_s16le"},
            indent=2,
        ),
        encoding="utf-8",
    )
    return wav_path


def read_pcm(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as handle:
        if handle.getnchannels() != 1 or handle.getsampwidth() != 2:
            raise ValueError(f"expected mono 16-bit PCM WAV: {wav_path}")
        if handle.getframerate() != SAMPLE_RATE:
            raise ValueError(f"expected {SAMPLE_RATE} Hz WAV: {wav_path}")
        raw = handle.readframes(handle.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


class SileroOnnx:
    """Minimal NumPy wrapper for the official Silero VAD v6 ONNX graph."""

    def __init__(self, model_path: Path):
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError("onnxruntime is missing; run `uv sync` in video-use") from exc

        if not model_path.exists():
            raise FileNotFoundError(
                f"Silero model not found: {model_path}. See models/README.md."
            )
        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(
            str(model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.reset()

    def reset(self) -> None:
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros((1, CONTEXT_SAMPLES), dtype=np.float32)

    def probability(self, chunk: np.ndarray) -> float:
        if chunk.size < WINDOW_SAMPLES:
            chunk = np.pad(chunk, (0, WINDOW_SAMPLES - chunk.size))
        chunk = chunk[:WINDOW_SAMPLES].astype(np.float32, copy=False)[None, :]
        model_input = np.concatenate((self.context, chunk), axis=1)
        outputs = self.session.run(
            None,
            {
                "input": model_input,
                "state": self.state,
                "sr": np.array(SAMPLE_RATE, dtype=np.int64),
            },
        )
        probability, self.state = outputs[0], outputs[1]
        self.context = chunk[:, -CONTEXT_SAMPLES:]
        return float(np.asarray(probability).reshape(-1)[0])


@lru_cache(maxsize=2)
def shared_runtime(model_path: str) -> SileroOnnx:
    """Reuse one state-resettable ONNX session within the current process."""
    return SileroOnnx(Path(model_path))


def probabilities_to_intervals(
    probabilities: list[float],
    audio_samples: int,
    threshold: float = 0.5,
    min_speech_ms: int = 80,
    min_silence_ms: int = 100,
) -> list[tuple[int, int]]:
    """Turn frame probabilities into speech intervals using hysteresis."""
    negative_threshold = max(0.01, threshold - 0.15)
    min_speech = int(SAMPLE_RATE * min_speech_ms / 1000)
    min_silence = int(SAMPLE_RATE * min_silence_ms / 1000)
    intervals: list[tuple[int, int]] = []
    active_start: int | None = None
    possible_end: int | None = None

    for index, probability in enumerate(probabilities):
        frame_start = index * WINDOW_SAMPLES
        if probability >= threshold:
            if active_start is None:
                active_start = frame_start
            possible_end = None
            continue
        if active_start is None or probability >= negative_threshold:
            continue
        if possible_end is None:
            possible_end = frame_start
        if frame_start - possible_end >= min_silence:
            if possible_end - active_start >= min_speech:
                intervals.append((active_start, min(possible_end, audio_samples)))
            active_start = None
            possible_end = None

    if active_start is not None:
        end = possible_end if possible_end is not None else audio_samples
        if end - active_start >= min_speech:
            intervals.append((active_start, min(end, audio_samples)))
    return intervals


def detect_speech(
    pcm: np.ndarray,
    model: SileroOnnx,
    threshold: float = 0.5,
    min_speech_ms: int = 80,
    min_silence_ms: int = 100,
) -> list[tuple[int, int]]:
    model.reset()
    probabilities = [
        model.probability(pcm[start : start + WINDOW_SAMPLES])
        for start in range(0, pcm.size, WINDOW_SAMPLES)
    ]
    return probabilities_to_intervals(
        probabilities,
        audio_samples=pcm.size,
        threshold=threshold,
        min_speech_ms=min_speech_ms,
        min_silence_ms=min_silence_ms,
    )


def ensure_vad_cache(
    source: Path,
    edit_dir: Path,
    model: SileroOnnx | None = None,
    model_path: Path = DEFAULT_MODEL,
    threshold: float = 0.5,
    min_speech_ms: int = 80,
    min_silence_ms: int = 100,
    force: bool = False,
) -> tuple[Path, SileroOnnx | None]:
    source = source.resolve()
    edit_dir = edit_dir.resolve()
    model_path = model_path.resolve()
    vad_dir = edit_dir / "vad"
    vad_dir.mkdir(parents=True, exist_ok=True)
    out_path = vad_dir / f"{source.stem}.json"
    signature = source_signature(source)
    model_hash = sha256_file(str(model_path))
    parameters = {
        "threshold": threshold,
        "min_speech_ms": min_speech_ms,
        "min_silence_ms": min_silence_ms,
        "speech_pad_ms": 0,
    }
    cached = _json(out_path)
    if (
        not force
        and cached.get("provider") == "silero-vad-onnx"
        and _same_signature(cached.get("source", {}), signature)
        and cached.get("model", {}).get("sha256") == model_hash
        and cached.get("parameters") == parameters
    ):
        return out_path, model

    wav_path = ensure_pcm_cache(source, edit_dir, force=force)
    pcm = read_pcm(wav_path)
    runtime = model or shared_runtime(str(model_path))
    started = time.perf_counter()
    intervals = detect_speech(
        pcm,
        runtime,
        threshold=threshold,
        min_speech_ms=min_speech_ms,
        min_silence_ms=min_silence_ms,
    )
    payload = {
        "provider": "silero-vad-onnx",
        "source": signature,
        "sample_rate": SAMPLE_RATE,
        "num_samples": int(pcm.size),
        "duration": round(pcm.size / SAMPLE_RATE, 6),
        "audio_cache": str(wav_path),
        "model": {"version": MODEL_VERSION, "sha256": model_hash},
        "parameters": parameters,
        "speech": [
            {
                "start_sample": start,
                "end_sample": end,
                "start": round(start / SAMPLE_RATE, 6),
                "end": round(end / SAMPLE_RATE, 6),
            }
            for start, end in intervals
        ],
        "runtime_seconds": round(time.perf_counter() - started, 4),
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path, runtime


def expand_sources(items: list[Path]) -> list[Path]:
    sources: list[Path] = []
    for item in items:
        item = item.resolve()
        if item.is_dir():
            sources.extend(
                path for path in sorted(item.iterdir())
                if path.is_file() and path.suffix.lower() in MEDIA_EXTS
            )
        elif item.is_file():
            sources.append(item)
        else:
            raise FileNotFoundError(item)
    return sources


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Silero VAD cache builder")
    parser.add_argument("sources", type=Path, nargs="+", help="Media files or a directory")
    parser.add_argument("--edit-dir", type=Path, default=None)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--min-speech-ms", type=int, default=80)
    parser.add_argument("--min-silence-ms", type=int, default=100)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    try:
        sources = expand_sources(args.sources)
    except FileNotFoundError as exc:
        sys.exit(f"source not found: {exc}")
    if not sources:
        sys.exit("no supported media files found")

    edit_dir = (args.edit_dir or (sources[0].parent / "edit")).resolve()
    model: SileroOnnx | None = None
    for source in sources:
        expected_path = edit_dir / "vad" / f"{source.stem}.json"
        previous_mtime = expected_path.stat().st_mtime_ns if expected_path.exists() else None
        path, model = ensure_vad_cache(
            source,
            edit_dir,
            model=model,
            model_path=args.model,
            threshold=args.threshold,
            min_speech_ms=args.min_speech_ms,
            min_silence_ms=args.min_silence_ms,
            force=args.force,
        )
        data = _json(path)
        cache_hit = (
            not args.force
            and previous_mtime is not None
            and path.stat().st_mtime_ns == previous_mtime
        )
        result = "cached" if cache_hit else f"{data.get('runtime_seconds', 0):.3f}s inference"
        print(
            f"{source.name}: {len(data.get('speech', []))} speech interval(s), "
            f"{result} -> {path.name}"
        )
    print(f"done: {len(sources)} source(s), shared CPU session, cache at {edit_dir / 'vad'}")


if __name__ == "__main__":
    main()
