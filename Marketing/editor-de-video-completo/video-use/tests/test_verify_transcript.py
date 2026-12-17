from __future__ import annotations

import sys
import unittest
from pathlib import Path


HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))

from verify_transcript import compare_tokens, tokens


class VerifyTranscriptTest(unittest.TestCase):
    def test_accented_pt_br_tokens_are_preserved(self) -> None:
        self.assertEqual(tokens("Atenção: música!"), ["atenção", "música"])

    def test_missing_word_is_a_compact_exception(self) -> None:
        report = compare_tokens(["um", "dois", "três"], ["um", "três"])
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["differences"][0]["type"], "delete")
        self.assertEqual(report["differences"][0]["expected"], ["dois"])


if __name__ == "__main__":
    unittest.main()
