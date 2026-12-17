from __future__ import annotations

import sys
import unittest
from pathlib import Path


HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))

from vad import SAMPLE_RATE, WINDOW_SAMPLES, probabilities_to_intervals


class VadPostProcessingTest(unittest.TestCase):
    def test_short_speech_is_kept_and_silence_is_trimmed(self) -> None:
        probabilities = [0.05, 0.05, 0.9, 0.9, 0.9, 0.05, 0.05, 0.05, 0.05, 0.05]
        intervals = probabilities_to_intervals(
            probabilities,
            audio_samples=len(probabilities) * WINDOW_SAMPLES,
            min_speech_ms=80,
            min_silence_ms=100,
        )
        self.assertEqual(intervals, [(2 * WINDOW_SAMPLES, 5 * WINDOW_SAMPLES)])

    def test_noise_burst_below_minimum_is_removed(self) -> None:
        probabilities = [0.05, 0.9, 0.05, 0.05, 0.05, 0.05, 0.05]
        intervals = probabilities_to_intervals(
            probabilities,
            audio_samples=len(probabilities) * WINDOW_SAMPLES,
            min_speech_ms=80,
            min_silence_ms=100,
        )
        self.assertEqual(intervals, [])

    def test_sample_rate_is_fixed_for_model_contract(self) -> None:
        self.assertEqual(SAMPLE_RATE, 16_000)


if __name__ == "__main__":
    unittest.main()
