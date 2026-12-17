from __future__ import annotations

import sys
import unittest
from pathlib import Path


HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))

from cut_safety import protect_range


class CutSafetyTest(unittest.TestCase):
    def test_safe_edge_is_expanded_to_vad_room(self) -> None:
        item = {"source": "take", "start": 1.05, "end": 1.45}
        words = [{"type": "word", "text": "Olá", "start": 1.05, "end": 1.45}]
        vad = {"speech": [{"start": 1.0, "end": 1.5}]}
        protected, exceptions = protect_range(item, words, vad, 3.0, 0, 1)
        self.assertAlmostEqual(protected["start"], 0.82, places=3)
        self.assertAlmostEqual(protected["end"], 1.62, places=3)
        self.assertEqual(exceptions, [])

    def test_continuous_previous_word_is_unsafe(self) -> None:
        item = {"source": "take", "start": 1.1, "end": 1.4}
        words = [
            {"type": "word", "text": "antes", "start": 0.8, "end": 1.05},
            {"type": "word", "text": "agora", "start": 1.1, "end": 1.4},
        ]
        vad = {"speech": [{"start": 0.75, "end": 1.5}]}
        _, exceptions = protect_range(item, words, vad, 3.0, 0, 1)
        self.assertTrue(any(item["edge"] == "start" and item["status"] == "unsafe" for item in exceptions))


if __name__ == "__main__":
    unittest.main()
