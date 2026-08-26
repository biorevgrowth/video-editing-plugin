#!/usr/bin/env python3

from __future__ import annotations

import json
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import video_project


def valid_edl() -> dict:
    return {
        "schemaVersion": "1.0",
        "project": {
            "id": "test-project",
            "title": "Test project",
            "client": "fixture-client",
            "purpose": "organic",
        },
        "sourceRoot": "source",
        "output": {
            "width": 320,
            "height": 240,
            "fps": 24,
            "roughCut": "renders/rough/rough-cut.mp4",
            "fit": "contain",
            "background": "#000000",
            "videoCodec": "libx264",
            "audioCodec": "aac",
            "pixelFormat": "yuv420p",
            "sampleRate": 48000,
            "channels": 2,
            "crf": 18,
            "preset": "medium",
        },
        "scenes": [
            {
                "id": "intro",
                "title": "Intro",
                "candidateTakes": ["take-a.mp4", "take-b.mp4"],
                "selectionRationale": "Take A is complete and has the cleanest delivery.",
                "clips": [
                    {
                        "source": "take-a.mp4",
                        "start": 0.2,
                        "end": 1.0,
                        "reason": "Cuts after room tone and preserves the complete sentence.",
                        "audioGainDb": 0,
                    }
                ],
            }
        ],
        "graphics": {
            "timing": {"revealFrames": 13},
            "cues": [
                {
                    "id": "lower-third",
                    "component": "LowerThird",
                    "at": 0.2,
                    "duration": 0.4,
                    "props": {"name": "Speaker"},
                }
            ],
        },
    }


class ValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.project = Path(self.temp.name)
        (self.project / "source").mkdir()
        (self.project / "edit").mkdir()
        (self.project / "source" / "take-a.mp4").write_bytes(b"fixture")
        (self.project / "source" / "take-b.mp4").write_bytes(b"fixture")
        self.edl_path = self.project / "edit" / "final-edit.json"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def validate(self, data: dict) -> dict:
        self.edl_path.write_text(json.dumps(data), encoding="utf-8")
        return video_project.validate_edl(
            data,
            self.edl_path,
            probe_sources=False,
            tools=None,
        )

    def test_valid_edl_without_probe(self) -> None:
        report = self.validate(valid_edl())
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["clipCount"], 1)
        self.assertAlmostEqual(report["expectedDurationSeconds"], 0.8)

    def test_source_path_cannot_escape_source_root(self) -> None:
        data = valid_edl()
        data["scenes"][0]["clips"][0]["source"] = "../private.mp4"
        report = self.validate(data)
        self.assertFalse(report["valid"])
        self.assertTrue(any("escapes sourceRoot" in error for error in report["errors"]))

    def test_duplicate_scene_ids_fail(self) -> None:
        data = valid_edl()
        data["scenes"].append(json.loads(json.dumps(data["scenes"][0])))
        report = self.validate(data)
        self.assertFalse(report["valid"])
        self.assertIn("Duplicate scene id: intro", report["errors"])

    def test_cue_cannot_exceed_picture_duration(self) -> None:
        data = valid_edl()
        data["graphics"]["cues"][0]["duration"] = 1.0
        report = self.validate(data)
        self.assertFalse(report["valid"])
        self.assertTrue(any("ends after" in error for error in report["errors"]))

    def test_rationale_is_required(self) -> None:
        data = valid_edl()
        data["scenes"][0]["selectionRationale"] = "best"
        report = self.validate(data)
        self.assertFalse(report["valid"])
        self.assertTrue(any("selectionRationale" in error for error in report["errors"]))


class VerifyFpsTests(unittest.TestCase):
    """Regression cover for the frame-rate check in command_verify.

    Measured from a real 5-clip concat: r_frame_rate stayed 30/1 while avg_frame_rate
    fell to 29.9388, which the previous average-based check rejected. Every multi-clip
    render the renderer produced failed its own verification.
    """

    def test_concat_output_passes_on_declared_rate(self) -> None:
        errors, warnings = video_project.evaluate_fps(30.0, 29.9388, 30, 22.921333)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_two_clip_concat_passes(self) -> None:
        errors, _ = video_project.evaluate_fps(30.0, 29.9165, 30, 9.62133)
        self.assertEqual(errors, [])

    def test_single_clip_still_passes(self) -> None:
        errors, warnings = video_project.evaluate_fps(30.0, 30.0, 30, 5.861333)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_wrong_declared_rate_still_errors(self) -> None:
        errors, _ = video_project.evaluate_fps(25.0, 25.0, 30, 22.9)
        self.assertEqual(len(errors), 1)
        self.assertIn("expected 30", errors[0])

    def test_tick_base_multiple_passes_on_average(self) -> None:
        # The skill's own smoke fixture probes as r_frame_rate 120 for 24 fps output.
        errors, warnings = video_project.evaluate_fps(120.0, 24.0, 24, 6.0)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_tick_base_multiple_with_concat_drift_passes(self) -> None:
        # Found in the plugin's first E2E dry-run: after a concat the muxer's
        # tail padding drags avg_frame_rate past tolerance on a short piece
        # (0.25/4.53 = 0.0552 < |29.9388 - 30|) while r_frame_rate probes as an
        # integer multiple of the declared rate. Neither measure matches alone;
        # the docstring's multiple rule must be honored.
        errors, warnings = video_project.evaluate_fps(60.0, 29.9388, 30, 4.53)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_variable_frame_rate_warns_without_failing(self) -> None:
        errors, warnings = video_project.evaluate_fps(30.0, 24.1, 30, 22.9)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("variable frame rate", warnings[0])

    def test_falls_back_to_average_when_nominal_missing(self) -> None:
        errors, _ = video_project.evaluate_fps(None, 30.0, 30, 22.9)
        self.assertEqual(errors, [])
        errors, _ = video_project.evaluate_fps(None, 24.0, 30, 22.9)
        self.assertEqual(len(errors), 1)

    def test_unmeasurable_rate_errors(self) -> None:
        errors, _ = video_project.evaluate_fps(None, None, 30, 22.9)
        self.assertEqual(len(errors), 1)


class UtilityTests(unittest.TestCase):
    def test_ffconcat_quote_escapes_single_quote(self) -> None:
        quoted = video_project.ffconcat_quote(Path("/tmp/client's cut.mp4"))
        self.assertEqual(quoted, "file '/tmp/client'\\''s cut.mp4'")

    def test_unique_timestamps_clamps_and_deduplicates(self) -> None:
        values = video_project.unique_timestamps([-1, 0, 0.0001, 5, 12], 10)
        self.assertEqual(values, [0.0, 5, 9.999])

    def test_tool_command_is_tokenized_without_a_shell(self) -> None:
        command = video_project.parse_command("ffmpeg; touch /tmp/should-not-run", "ffmpeg")
        self.assertEqual(command[0], "ffmpeg;")
        self.assertEqual(command[1:], ("touch", "/tmp/should-not-run"))

    def test_init_rejects_odd_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with redirect_stderr(io.StringIO()):
                result = video_project.main(
                    [
                        "init",
                        temporary,
                        "--client",
                        "fixture-client",
                        "--title",
                        "Odd dimensions",
                        "--width",
                        "321",
                        "--height",
                        "240",
                        "--fps",
                        "24",
                    ]
                )
            self.assertEqual(result, 2)


if __name__ == "__main__":
    unittest.main()
