from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))
from transcribe import create_transcript, load_api_key, normalize_payload, resolve_speech_models, source_signature, transcribe_one


class TranscribeConfigTest(unittest.TestCase):
    def test_explicit_models_override_environment_and_reach_request(self):
        response = Mock(ok=True)
        response.json.return_value = {"id": "test-id"}
        with patch.dict(os.environ, {"VIDEO_USE_SPEECH_MODELS": "universal-2"}), patch("transcribe.requests.post", return_value=response) as post:
            self.assertEqual(resolve_speech_models(), ["universal-2"])
            create_transcript("fixture-url", "fixture-key", speech_models=["future-model", "universal-2"])
            self.assertEqual(post.call_args.kwargs["json"]["speech_models"], ["future-model", "universal-2"])
            self.assertFalse(post.call_args.kwargs["json"]["format_text"])

    def test_actual_model_survives_normalization(self):
        normalized = normalize_payload({"speech_model_used": "universal-3-5-pro", "words": [{"text": "Olá", "start": 100, "end": 200}]})
        self.assertEqual(normalized["provider_metadata"]["speech_model_used"], "universal-3-5-pro")
        self.assertEqual(normalized["words"][0]["start"], 0.1)

    def test_environment_key_takes_precedence_without_reading_files(self):
        with patch.dict(os.environ, {"ASSEMBLYAI_API_KEY": "synthetic-test-key"}), patch("pathlib.Path.read_text", side_effect=AssertionError("Must not read credential files")):
            self.assertEqual(load_api_key(), "synthetic-test-key")

    def test_changed_model_reuses_unicode_cache_without_api_call(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video = root / "lição.mp4"
            video.write_bytes(b"fixture")
            transcripts = root / "transcripts"
            transcripts.mkdir()
            cache = transcripts / "lição.json"
            cache.write_text(json.dumps({"provider": "assemblyai", "text": "É uma lição", "source": source_signature(video)}, ensure_ascii=False), encoding="utf-8")
            with patch("transcribe.extract_audio", side_effect=AssertionError("Cache must avoid extraction/upload")):
                self.assertEqual(transcribe_one(video, root, "unused-fixture-key", verbose=False, speech_models=["future-model"]), cache)


if __name__ == "__main__":
    unittest.main()
