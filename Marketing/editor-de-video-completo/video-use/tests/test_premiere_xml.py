from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))
from premiere_xml import build_xml, profile_hash, validate_xml


class PremiereXMLTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "Aula à primeira vista"
        self.directory.mkdir()
        source = self.directory / "lição 01.MP4"
        source.write_bytes(b"synthetic inventory fixture; no media decoding")
        self.source = {"source": "lesson", "path": str(source), "fps": "25", "source_frames": 1000,
                       "coded_width": 3840, "coded_height": 2160, "audio_channels": 2,
                       "sample_rate": 48000, "audio_depth": 16, "orientation_verified": True}
        self.edl = {"ranges": [{"source": "lesson", "start": 1.04, "end": 3.96,
            "context_review": {"status": "passed", "method": "asr_vad_pcm"},
            "cut_safety": {"start": {"status": "safe", "non_speech_interval": [1.0, 1.2]},
                           "end": {"status": "safe", "non_speech_interval": [3.8, 4.0]}}}]}

    def build(self, **kwargs):
        return build_xml(self.edl, self.source, width=1920, height=1080, **kwargs)

    def test_serialized_stereo_links_offsets_and_unicode_path(self):
        other = copy.deepcopy(self.edl["ranges"][0])
        other.update(start=5.04, end=6.96)
        other["cut_safety"]["start"]["non_speech_interval"] = [5.0, 5.2]
        other["cut_safety"]["end"]["non_speech_interval"] = [6.8, 7.0]
        self.edl["ranges"].append(other)
        root, contract = self.build()
        root = ET.fromstring(ET.tostring(root, encoding="utf-8"))
        report = validate_xml(root)
        self.assertEqual(report["duration_frames"], 121)
        self.assertEqual(len(root.findall(".//audio/track/clipitem")), 4)
        video = root.findall(".//video/track/clipitem")
        self.assertEqual(video[1].findtext("start"), "73")
        for clip in root.findall(".//audio/track/clipitem")[1::2]:
            frames = [(k.findtext("when"), k.findtext("value")) for k in clip.findall("filter/effect/parameter/keyframe")]
            self.assertEqual(frames, [("126", "0"), ("127", "1"), ("173", "1"), ("174", "0")])
            self.assertEqual([l.findtext("clipindex") for l in clip.findall("link")], ["2"] * 3)
        self.assertEqual(root.findtext(".//file/pathurl"), Path(self.source["path"]).resolve().as_uri())
        self.assertEqual(contract["sequence"], [1920, 1080])
        self.assertEqual(video[0].findtext("filter/effect/parameter[parameterid='scale']/value"), "50")

    def test_missing_audio_and_wrong_links_are_rejected(self):
        root, _ = self.build()
        track = root.find(".//audio/track")
        track.remove(track.find("clipitem"))
        with self.assertRaisesRegex(ValueError, "Missing video/stereo"):
            validate_xml(root)
        root, _ = self.build()
        root.find(".//video/track/clipitem/link/clipindex").text = "2"
        with self.assertRaisesRegex(ValueError, "reciprocal"):
            validate_xml(root)

    def test_clip_local_fades_are_rejected(self):
        root, _ = self.build()
        root.find(".//audio/track/clipitem/filter/effect/parameter/keyframe/when").text = "0"
        with self.assertRaisesRegex(ValueError, "source-frame"):
            validate_xml(root)

    def test_quantization_requires_entire_frame_inside_non_speech(self):
        self.edl["ranges"][0]["start"] = 1.059
        self.edl["ranges"][0]["cut_safety"]["start"]["non_speech_interval"] = [1.05, 1.2]
        with self.assertRaisesRegex(ValueError, "fade lacks non-speech"):
            self.build()
        self.edl["ranges"][0]["xml_frames"] = {"in": 27, "out": 99}
        root, _ = self.build()
        self.assertEqual(root.findtext(".//video/track/clipitem/in"), "27")

    def test_room_estimate_and_pending_context_are_insufficient(self):
        edge = self.edl["ranges"][0]["cut_safety"]["start"]
        edge.pop("non_speech_interval")
        edge["room_ms"] = 150
        with self.assertRaisesRegex(ValueError, "fade lacks non-speech"):
            self.build()
        self.edl["ranges"][0]["context_review"]["status"] = "pending"
        with self.assertRaisesRegex(ValueError, "context must be reviewed"):
            self.build()

    def test_absolute_endpoints_preserve_speech_without_fades(self):
        selected = self.edl["ranges"][0]
        selected.update(start=0, end=40)
        selected["cut_safety"] = {edge: {"status": "safe"} for edge in ("start", "end")}
        root, _ = self.build()
        self.assertEqual(root.findall(".//audio/track/clipitem/filter/effect/parameter/keyframe"), [])
        self.assertEqual(validate_xml(root)["duration_frames"], 1000)

    def test_exact_ntsc_and_calculated_vertical_framing(self):
        self.source["fps"] = "24000/1001"
        root, _ = build_xml(self.edl, self.source, 1080, 1920, "fit")
        self.assertEqual(root.findtext(".//sequence/rate/timebase"), "24")
        self.assertEqual(root.findtext(".//sequence/rate/ntsc"), "TRUE")
        self.assertEqual(root.findtext(".//video/track/clipitem/filter/effect/parameter[parameterid='scale']/value"), "28.125")
        self.assertEqual(validate_xml(root)["duration_frames"], 71)

    def test_decimal_ntsc_endpoint_preserves_exact_source_frames(self):
        self.source["fps"] = "24000/1001"
        selected = self.edl["ranges"][0]
        selected.update(start=0, end=1000 * 1001 / 24000)
        selected["cut_safety"] = {edge: {"status": "safe"} for edge in ("start", "end")}
        root, _ = self.build()
        self.assertEqual(validate_xml(root)["duration_frames"], 1000)
        selected["end"] += 0.01
        with self.assertRaisesRegex(ValueError, "exceeds source duration"):
            self.build()

    def test_stale_frame_override_cannot_replace_an_edl_range(self):
        self.edl["ranges"][0]["xml_frames"] = {"in": 300, "out": 400}
        with self.assertRaisesRegex(ValueError, "update and review the EDL"):
            self.build()

    def test_source_format_is_default_and_unknown_rotation_rejected(self):
        root, _ = build_xml(self.edl, self.source)
        self.assertEqual(root.findtext(".//sequence/media/video/format/samplecharacteristics/width"), "3840")
        self.source["rotation"] = 90
        with self.assertRaisesRegex(ValueError, "Rotated media"):
            self.build()

    def test_version_changes_identity_and_framing_changes_profile(self):
        first, profile = self.build(version="v1")
        second, _ = self.build(version="v2")
        self.assertNotEqual(first.find(".//sequence").get("id"), second.find(".//sequence").get("id"))
        _, vertical = build_xml(self.edl, self.source, 1080, 1920)
        self.assertNotEqual(profile_hash(profile), profile_hash(vertical))

    def test_cli_generation_and_batch_record_bind_to_initial_xml(self):
        def save(name, data):
            path = self.directory / name
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return path
        edl = save("edição.json", self.edl)
        inventory = save("inventory.json", {"sources": [self.source]})
        hygiene = save("hygiene.json", {"status": "ok", "ranges": 1, "checks": [{"status": "clean"}]})
        output = self.directory / "primeira.xml"
        cmd = [sys.executable, str(HELPERS / "premiere_xml.py"), "--edl", str(edl), "--inventory", str(inventory),
               "--hygiene", str(hygiene), "--width", "1920", "--height", "1080", "-o", str(output)]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
        report = json.loads(result.stdout)
        qc = save("import-qc.json", {"status": "passed", "checked_by": "synthetic_test_fixture",
            "profile_sha256": report["profile_sha256"], "xml_path": str(output), "xml_sha256": report["xml_sha256"]})
        cmd[-1] = str(self.directory / "segunda.xml")
        subprocess.run(cmd + ["--batch", "--first-import-qc", str(qc)], capture_output=True, check=True)
        output.write_bytes(output.read_bytes() + b"\n")
        result = subprocess.run(cmd + ["--batch", "--first-import-qc", str(qc)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Initial imported XML changed", result.stderr)
        self.assertEqual(Path(self.source["path"]).read_bytes(), b"synthetic inventory fixture; no media decoding")


if __name__ == "__main__":
    unittest.main()
