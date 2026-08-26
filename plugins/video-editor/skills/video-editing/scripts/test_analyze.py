#!/usr/bin/env python3

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import analyze

try:
    import jsonschema  # noqa: F401
    HAVE_JSONSCHEMA = True
except ImportError:
    HAVE_JSONSCHEMA = False

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


class TestDetectBoundaries(unittest.TestCase):
    FPS = 25.0

    def test_scene_channel_finds_cut(self):
        frames = [{"t": 0.0, "scene": 0.0, "diff": 0.0},
                  {"t": 1.0, "scene": 0.6, "diff": 5.0},
                  {"t": 2.0, "scene": 0.05, "diff": 2.0}]
        self.assertEqual(analyze.detect_boundaries(frames, 0.30, 30.0, self.FPS), [1.0])

    def test_chroma_trap_caught_by_diff_channel(self):
        # The 3.16.0 failure: red->green scores ~0 on the luma channel but
        # spikes on the chroma planes. The diff channel must catch it.
        frames = [{"t": 0.0, "scene": 0.0, "diff": 0.0},
                  {"t": 2.0, "scene": 0.04, "diff": 310.0}]
        self.assertEqual(analyze.detect_boundaries(frames, 0.30, 30.0, self.FPS), [2.0])

    def test_frame_zero_never_a_boundary(self):
        frames = [{"t": 0.0, "scene": 1.0, "diff": 500.0}]
        self.assertEqual(analyze.detect_boundaries(frames, 0.30, 30.0, self.FPS), [])

    def test_adjacent_candidates_merge(self):
        frames = [{"t": 1.00, "scene": 0.5, "diff": 100.0},
                  {"t": 1.04, "scene": 0.4, "diff": 90.0},
                  {"t": 3.00, "scene": 0.5, "diff": 100.0}]
        self.assertEqual(analyze.detect_boundaries(frames, 0.30, 30.0, self.FPS),
                         [1.0, 3.0])


class TestBuildShotTable(unittest.TestCase):
    def test_durations_and_boundary_scores(self):
        table = analyze.build_shot_table([2.0, 4.0], 8.0, {2.0: 0.5, 4.0: 0.9})
        self.assertEqual([s["duration_seconds"] for s in table], [2.0, 2.0, 4.0])
        self.assertIsNone(table[0]["boundary_score"])
        self.assertEqual(table[1]["boundary_score"], 0.5)
        self.assertEqual([s["shot_index"] for s in table], [1, 2, 3])

    def test_sub_minimum_shots_dropped(self):
        table = analyze.build_shot_table([0.01], 5.0, {})
        self.assertEqual(len(table), 1)
        self.assertEqual(table[0]["duration_seconds"], 4.99)


class TestMapTranscript(unittest.TestCase):
    CONTRACT = {
        "schemaVersion": "1.0",
        "language": "en",
        "text": "hello world again",
        "provider": {"name": "local-whisper", "model": "medium"},
        "segments": [{"start": 0.0, "end": 1.0, "text": "hello world"},
                     {"start": 1.0, "end": 2.0, "text": "again"}],
        "words": [{"text": "hello", "start": 0.1, "end": 0.4, "confidence": 0.99},
                  {"text": "world", "start": 0.5, "end": 0.9, "confidence": 0.98},
                  {"text": "again", "start": 1.2, "end": 1.6, "confidence": 0.97}],
    }

    def test_mapping_shape(self):
        layer = analyze.map_transcript(self.CONTRACT)
        self.assertEqual(layer["provider"], "local-whisper")
        self.assertEqual(layer["model"], "medium")
        self.assertTrue(layer["word_timestamps"])
        self.assertEqual(len(layer["segments"]), 2)
        self.assertEqual([w["word"] for w in layer["segments"][0]["words"]],
                         ["hello", "world"])
        self.assertEqual(layer["segments"][1]["words"][0]["word"], "again")

    def test_no_words(self):
        contract = dict(self.CONTRACT, words=[])
        layer = analyze.map_transcript(contract)
        self.assertFalse(layer["word_timestamps"])
        self.assertNotIn("words", layer["segments"][0])


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe not on PATH")
class TestIntegration(unittest.TestCase):
    """Synthetic 4-color clip with 1s shots; the red->green cut at 1.0s is the
    chroma trap the single-channel 3.16.0 probe missed."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="analyze-test-"))
        segs = []
        for color in ("red", "green", "blue", "yellow"):
            seg = cls.dir / f"seg-{color}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                            "-i", f"color=c={color}:s=160x90:d=1:r=12",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(seg)],
                           check=True)
            segs.append(seg)
        lst = cls.dir / "concat.txt"
        lst.write_text("".join(f"file '{s}'\n" for s in segs))
        silent = cls.dir / "video.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat",
                        "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)],
                       check=True)
        cls.clip = cls.dir / "clip.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent),
                        "-f", "lavfi", "-t", "4",
                        "-i", "sine=frequency=330:sample_rate=48000",
                        "-c:v", "copy", "-c:a", "aac", "-shortest", str(cls.clip)],
                       check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def sidecar_path(self) -> Path:
        return self.clip.with_name(self.clip.name + ".analysis.json")

    def test_1_all_boundaries_found_including_chroma_trap(self):
        rc = analyze.main([str(self.clip), "--force"])
        self.assertEqual(rc, 0)
        doc = json.loads(self.sidecar_path().read_text())
        starts = [s["start_seconds"] for s in doc["shot_table"][1:]]
        for expected in (1.0, 2.0, 3.0):
            self.assertTrue(any(abs(b - expected) < 0.2 for b in starts),
                            f"boundary near {expected}s missing from {starts}")
        self.assertEqual(len(doc["shot_table"]), 4)
        self.assertEqual(doc["layers"]["loudness"], "ok")
        self.assertIn("integrated_lufs", doc["loudness"])
        self.assertEqual(doc["layers"]["transcript"], "skipped: no --transcript provided")

    def test_2_cache_rule(self):
        analyze.main([str(self.clip), "--force"])
        before = self.sidecar_path().stat().st_mtime_ns
        rc = analyze.main([str(self.clip)])
        self.assertEqual(rc, 0)
        self.assertEqual(self.sidecar_path().stat().st_mtime_ns, before,
                         "cache hit must not rewrite the sidecar")
        analyze.main([str(self.clip), "--force"])
        self.assertNotEqual(self.sidecar_path().stat().st_mtime_ns, before,
                            "--force must re-analyze")

    @unittest.skipUnless(HAVE_JSONSCHEMA, "jsonschema not importable")
    def test_3_sidecar_validates_against_schema(self):
        analyze.main([str(self.clip), "--force"])
        doc = json.loads(self.sidecar_path().read_text())
        schema = json.loads(analyze.SCHEMA_PATH.read_text())
        jsonschema.validate(doc, schema)


if __name__ == "__main__":
    unittest.main()
