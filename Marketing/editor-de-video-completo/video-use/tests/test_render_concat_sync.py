"""A/V sync of render.concat_segments.

Synthetic source: a white video flash on the first frame of every second and a
20 ms 1 kHz audio burst at the same instant. Six segments are cut at
frame-aligned points, run through the real extract_all_segments +
concat_segments, and every flash must still line up with its burst.

Before the fix, concat_segments stream-copied the AAC audio of each segment, so
each AAC priming/padding stayed in the stream and the audio drifted later with
every join (about 20 ms per segment).
"""
import array
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "helpers" / "render.py"
sys.path.insert(0, str(MODULE_PATH.parent))
SPEC = importlib.util.spec_from_file_location("video_use_render_sync", MODULE_PATH)
assert SPEC and SPEC.loader
render = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render)

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
FPS = 30
SOURCE_SECONDS = 20
# (start, end) in source seconds. Every value is a multiple of 1/30 s so video
# frames land exactly; each range holds two flashes at least 0.3 s from its edges.
RANGES = [(0.5, 2.7), (3.6, 5.8), (7.3, 9.4), (10.5, 12.9), (14.2, 16.3), (17.4, 19.9)]
BURST_S = 0.02


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


def make_source(path: Path) -> None:
    flash = (
        f"color=c=black:s=540x960:r={FPS}:d={SOURCE_SECONDS},"
        f"drawbox=x=0:y=0:w=540:h=960:color=white:t=fill:enable='lt(mod(t,1),{BURST_S})'"
    )
    tone = "if(lt(mod(t,1),%s),0.8*sin(2*PI*1000*t),0)" % BURST_S
    run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", flash,
        "-f", "lavfi", "-i", f"aevalsrc=exprs='{tone}|{tone}':s=48000:d={SOURCE_SECONDS}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", str(FPS),
        "-c:a", "aac", "-b:a", "192k",
        str(path),
    ])


def flash_times(path: Path) -> list[float]:
    """Presentation time of every white frame."""
    frames = run([
        "ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
        "-vf", "scale=8:8,format=gray", "-f", "rawvideo", "-",
    ]).stdout
    means = [sum(frames[i:i + 64]) / 64 for i in range(0, len(frames) - 63, 64)]
    pts = [
        float(x) for x in run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "frame=pts_time", "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ]).stdout.decode().split()
    ]
    assert len(pts) == len(means), (len(pts), len(means))
    return [t for t, m in zip(pts, means) if m > 128]


def burst_centers(path: Path) -> list[float]:
    """Centroid time of every audio burst (robust to AAC onset smearing)."""
    raw = run([
        "ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
        "-ac", "1", "-ar", "48000", "-f", "s16le", "-",
    ]).stdout
    x = array.array("h")
    x.frombytes(raw[: len(raw) // 2 * 2])
    hot = [i for i, v in enumerate(x) if abs(v) > 8000]
    groups: list[list[int]] = []
    for i in hot:
        if groups and i - groups[-1][-1] < 14400:  # same burst: gap under 0.3 s
            groups[-1].append(i)
        else:
            groups.append([i])
    centers = []
    for g in groups:
        lo, hi = max(0, g[0] - 1440), min(len(x), g[-1] + 1440)
        weights = [abs(x[i]) for i in range(lo, hi)]
        centers.append(sum(w * (lo + k) for k, w in enumerate(weights)) / sum(weights) / 48000)
    return centers


def expected_flash_times() -> list[float]:
    out, offset = [], 0.0
    for start, end in RANGES:
        for n in range(int(start) + 1, int(end) + 1):
            if start < n < end:
                out.append(offset + (n - start))
        offset += end - start
    return out


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe not available")
class ConcatSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        source = tmp / "src.mp4"
        make_source(source)
        edit_dir = tmp / "edit"
        edit_dir.mkdir()
        edl = {
            "sources": {"src": str(source)},
            "ranges": [{"source": "src", "start": s, "end": e} for s, e in RANGES],
        }
        segments = render.extract_all_segments(edl, edit_dir, preview=False, draft=True, fps="30")
        cls.base = edit_dir / "base.mp4"
        render.concat_segments(segments, cls.base, edit_dir)
        cls.expected = expected_flash_times()
        cls.flashes = flash_times(cls.base)
        cls.bursts = burst_centers(cls.base)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_finds_every_marker(self):
        self.assertEqual(len(self.expected), 12)
        self.assertEqual(len(self.flashes), 12)
        self.assertEqual(len(self.bursts), 12)

    def test_video_timeline_is_the_sum_of_the_segments(self):
        for got, want in zip(self.flashes, self.expected):
            with self.subTest(want=round(want, 3)):
                self.assertAlmostEqual(got, want, delta=0.02)

    def test_audio_stays_in_sync_with_video_at_every_join(self):
        worst = max(abs((b - BURST_S / 2) - f) for b, f in zip(self.bursts, self.flashes))
        self.assertLess(worst, 0.012, f"worst A/V offset {worst * 1000:.1f} ms")

    def test_audio_is_not_longer_than_video(self):
        def dur(stream):
            return float(run([
                "ffprobe", "-v", "error", "-select_streams", stream,
                "-show_entries", "stream=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(self.base),
            ]).stdout.decode().split()[0])
        self.assertLess(abs(dur("a:0") - dur("v:0")), 0.03)


if __name__ == "__main__":
    unittest.main()
