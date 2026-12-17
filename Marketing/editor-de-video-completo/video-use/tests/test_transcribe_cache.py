from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))

from transcribe import is_assemblyai_cache, source_signature


class TranscribeCacheTest(unittest.TestCase):
    def test_changed_source_invalidates_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.mp4"
            cache = root / "cache.json"
            source.write_bytes(b"one")
            cache.write_text(json.dumps({
                "provider": "assemblyai",
                "source": source_signature(source),
            }))
            self.assertTrue(is_assemblyai_cache(cache, source))
            source.write_bytes(b"changed")
            self.assertFalse(is_assemblyai_cache(cache, source))


if __name__ == "__main__":
    unittest.main()
