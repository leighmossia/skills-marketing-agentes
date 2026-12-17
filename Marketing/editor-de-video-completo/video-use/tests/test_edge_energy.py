"""Synthetic checks for helpers/edge_energy.py.

The audio has a loud word whose real decay outlasts its ASR end time, a quiet
"prompter" voice after it, and a quiet voice glued to the onset of the next
loud word. The refined edges must keep the decay, stop before the quiet voice
and never start inside the glued quiet voice.
"""

import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
import edge_energy  # noqa: E402

SR = 48000


def tone(t0, t1, db, total, decay=0.0, f=220.0, seed=0):
    rng = np.random.default_rng(seed)
    n0, n1 = int(t0 * SR), int((t1 + decay) * SR)
    t = np.arange(n1 - n0) / SR
    sig = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 3 * f * t) + 0.2 * rng.standard_normal(len(t))
    env = np.ones(len(t))
    core = int((t1 - t0) * SR)
    if decay:
        env[core:] = np.exp(-np.arange(len(t) - core) / (SR * decay / 4))
    out = np.zeros(total)
    amp = 10 ** (db / 20)
    out[n0:n1] = amp * sig * env / np.sqrt(np.mean(sig[:core] ** 2))
    return out


class EdgeEnergyTest(unittest.TestCase):
    def setUp(self):
        dur = 5.0
        total = int(dur * SR)
        rng = np.random.default_rng(1)
        x = 10 ** (-62 / 20) * rng.standard_normal(total)
        x += tone(0.50, 1.00, -14, total, decay=0.15, seed=2)      # word A, real decay to ~1.15 s
        x += tone(1.30, 1.65, -44, total, f=180, seed=3)            # quiet prompter after A
        x += tone(2.60, 2.97, -43, total, f=180, seed=4)            # quiet voice glued to C
        x += tone(3.00, 3.50, -12, total, seed=5)                   # word C
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(d / "src.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
        (d / "transcripts").mkdir()
        words = [
            {"type": "word", "text": "alfa", "start": 0.52, "end": 0.86},   # ASR end 0.29 s early
            {"type": "word", "text": "eco", "start": 1.32, "end": 1.62},    # prompter
            {"type": "word", "text": "eco", "start": 2.62, "end": 2.95},    # glued quiet voice
            {"type": "word", "text": "charlie", "start": 3.02, "end": 3.48},
        ]
        (d / "transcripts" / "src.json").write_text(json.dumps({"words": words}))
        self.dir = d

    def tearDown(self):
        self.tmp.cleanup()

    def run_edl(self, ranges):
        edl = {"sources": {"src": "src.wav"}, "ranges": ranges}
        return edge_energy.protect_ranges(edl, self.dir)

    def test_end_keeps_decay_and_stops_before_prompter(self):
        out, report = self.run_edl([{"source": "src", "start": 0.52, "end": 0.86}])
        end = out["ranges"][0]["end"]
        self.assertGreater(end, 1.12, "cut must keep the real decay after the ASR end")
        self.assertLess(end, 1.30, "cut must stop before the quiet prompter voice")

    def test_start_never_inside_glued_quiet_voice(self):
        out, report = self.run_edl([{"source": "src", "start": 3.02, "end": 3.48}])
        start = out["ranges"][0]["start"]
        self.assertGreaterEqual(start, 2.95, "start must not include the quiet voice glued to the word")
        self.assertLessEqual(start, 3.01, "start must not clip the loud onset")
        self.assertIn(report["status"], ("tight", "safe"))

    def test_quiet_only_range_is_unsafe(self):
        out, report = self.run_edl([{"source": "src", "start": 1.32, "end": 1.62}])
        self.assertEqual(report["status"], "unsafe")


class RunningSpeechTest(unittest.TestCase):
    """Kept and dropped words in one breath: cut at the dip between them."""

    def setUp(self):
        total = int(4.0 * SR)
        rng = np.random.default_rng(7)
        x = 10 ** (-62 / 20) * rng.standard_normal(total)
        x += tone(0.50, 1.00, -14, total, seed=8)     # kept word "hoje"
        x += 10 ** (-34 / 20) * rng.standard_normal(total) * (np.arange(total) >= int(1.00 * SR)) * (np.arange(total) < int(1.04 * SR))
        x += tone(1.04, 1.60, -13, total, seed=9)     # dropped word "só", no pause before it
        x += tone(2.60, 3.00, -14, total, seed=10)    # word after a real pause
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(d / "src.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
        (d / "transcripts").mkdir()
        self.words = [
            {"type": "word", "text": "hoje", "start": 0.52, "end": 0.98},
            {"type": "word", "text": "só", "start": 1.06, "end": 1.58},
            {"type": "word", "text": "tá", "start": 1.70, "end": 2.62},   # inflated ASR token reaching into the next island
            {"type": "word", "text": "às", "start": 2.62, "end": 2.98},
        ]
        (d / "transcripts" / "src.json").write_text(json.dumps({"words": self.words}))
        self.dir = d

    def tearDown(self):
        self.tmp.cleanup()

    def run_edl(self, ranges):
        return edge_energy.protect_ranges({"sources": {"src": "src.wav"}, "ranges": ranges}, self.dir)

    def test_end_cut_at_dip_not_island_end(self):
        out, report = self.run_edl([{"source": "src", "start": 0.52, "end": 0.98}])
        end = out["ranges"][0]["end"]
        self.assertGreater(end, 0.97, "keep the whole kept word")
        self.assertLess(end, 1.07, "never run into the dropped word spoken without a pause")
        self.assertEqual(out["ranges"][0]["edge_energy"]["end"]["status"], "tight")

    def test_inflated_neighbour_does_not_trigger_dip(self):
        out, report = self.run_edl([{"source": "src", "start": 2.62, "end": 2.98}])
        start = out["ranges"][0]["start"]
        self.assertLess(start, 2.61, "onset after a real pause keeps its room")

    def test_squashed_kept_word_is_unsafe(self):
        self.words[0]["end"] = self.words[0]["start"] + 0.03
        (self.dir / "transcripts" / "src.json").write_text(json.dumps({"words": self.words}))
        out, report = self.run_edl([{"source": "src", "start": 0.52, "end": 0.55}])
        self.assertEqual(report["status"], "unsafe")


class EdgeWordsTest(unittest.TestCase):
    def test_missing_and_extra_edge_words(self):
        import range_gates
        tok = range_gates.tokens
        self.assertEqual(range_gates.edge_words(tok("vamos caminhar cedo"), tok("caminha cedo"))[0][2], "blocker")
        self.assertEqual(range_gates.edge_words(tok("as quinze cadeiras"), tok("quinze cadeiras"))[0][2], "probe")
        extra = range_gates.edge_words(tok("ter janela"), tok("ter janela aberta"))
        self.assertEqual([(s, k) for s, _, k in extra], [("end", "probe")])
        self.assertEqual(range_gates.edge_words(tok("Mar e céu azul"), tok("mar e céu azul")), [])


if __name__ == "__main__":
    unittest.main()
