#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path, PureWindowsPath
from unittest import mock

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


class CutawayValidationTests(unittest.TestCase):
    """The cutaway plan is validated on technical grounds only."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.project = Path(self.temp.name)
        (self.project / "source").mkdir()
        (self.project / "edit").mkdir()
        for name in ("take-a.mp4", "take-b.mp4", "broll.mp4"):
            (self.project / "source" / name).write_bytes(b"fixture")
        self.edl_path = self.project / "edit" / "final-edit.json"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def validate(self, cutaways: object) -> dict:
        data = valid_edl()
        data["cutaways"] = cutaways
        self.edl_path.write_text(json.dumps(data), encoding="utf-8")
        return video_project.validate_edl(
            data, self.edl_path, probe_sources=False, tools=None
        )

    def test_edl_without_cutaways_is_unchanged(self) -> None:
        data = valid_edl()
        self.edl_path.write_text(json.dumps(data), encoding="utf-8")
        report = video_project.validate_edl(
            data, self.edl_path, probe_sources=False, tools=None
        )
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["cutawayCount"], 0)

    def test_minimal_cutaway_is_valid(self) -> None:
        # The whole required contract: source, at, duration. The clip runs
        # 0.2-1.0, so the assembled picture is 0.8s long.
        report = self.validate([{"source": "broll.mp4", "at": 0.1, "duration": 0.4}])
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["cutawayCount"], 1)
        self.assertAlmostEqual(report["expectedDurationSeconds"], 0.8)

    def test_optional_fields_are_accepted(self) -> None:
        report = self.validate(
            [
                {
                    "source": "broll.mp4",
                    "at": 0.0,
                    "duration": 0.4,
                    "sourceStart": 1.5,
                    "fit": "cover",
                }
            ]
        )
        self.assertTrue(report["valid"], report["errors"])

    def test_cutaway_past_the_assembled_picture_fails(self) -> None:
        report = self.validate([{"source": "broll.mp4", "at": 0.6, "duration": 0.5}])
        self.assertFalse(report["valid"])
        self.assertTrue(any("past the" in error for error in report["errors"]))

    def test_cutaway_ending_exactly_on_the_end_is_valid(self) -> None:
        report = self.validate([{"source": "broll.mp4", "at": 0.4, "duration": 0.4}])
        self.assertTrue(report["valid"], report["errors"])

    def test_overlapping_cutaways_fail(self) -> None:
        report = self.validate(
            [
                {"source": "broll.mp4", "at": 0.0, "duration": 0.4},
                {"source": "broll.mp4", "at": 0.3, "duration": 0.3},
            ]
        )
        self.assertFalse(report["valid"])
        self.assertTrue(any("overlaps" in error for error in report["errors"]))

    def test_touching_cutaways_are_valid(self) -> None:
        """Half-open windows: one ending where the next starts is one cut."""
        report = self.validate(
            [
                {"source": "broll.mp4", "at": 0.0, "duration": 0.4},
                {"source": "broll.mp4", "at": 0.4, "duration": 0.4},
            ]
        )
        self.assertTrue(report["valid"], report["errors"])

    def test_a_single_frame_of_overlap_still_fails(self) -> None:
        """At 24fps a frame is 0.0417s; a frame-sized tolerance would pass this."""
        report = self.validate(
            [
                {"source": "broll.mp4", "at": 0.0, "duration": 0.4},
                {"source": "broll.mp4", "at": 0.36, "duration": 0.4},
            ]
        )
        self.assertFalse(report["valid"])
        self.assertTrue(any("overlaps" in error for error in report["errors"]))

    def test_non_positive_duration_fails(self) -> None:
        for duration in (0, -1, "2", None):
            with self.subTest(duration=duration):
                report = self.validate(
                    [{"source": "broll.mp4", "at": 0.1, "duration": duration}]
                )
                self.assertFalse(report["valid"])
                self.assertTrue(any("duration" in error for error in report["errors"]))

    def test_negative_at_and_source_start_fail(self) -> None:
        report = self.validate([{"source": "broll.mp4", "at": -0.1, "duration": 0.2}])
        self.assertFalse(report["valid"])
        report = self.validate(
            [{"source": "broll.mp4", "at": 0.1, "duration": 0.2, "sourceStart": -1}]
        )
        self.assertFalse(report["valid"])

    def test_source_cannot_escape_source_root(self) -> None:
        report = self.validate(
            [{"source": "../private.mp4", "at": 0.1, "duration": 0.2}]
        )
        self.assertFalse(report["valid"])
        self.assertTrue(any("escapes sourceRoot" in error for error in report["errors"]))

    def test_missing_source_fails(self) -> None:
        report = self.validate([{"source": "absent.mp4", "at": 0.1, "duration": 0.2}])
        self.assertFalse(report["valid"])
        self.assertTrue(any("does not exist" in error for error in report["errors"]))

    def test_malformed_fit_is_reported_not_raised(self) -> None:
        """An unhashable fit must not raise TypeError out of the validator."""
        for fit in ([], {}, 7, "fill"):
            with self.subTest(fit=fit):
                report = self.validate(
                    [{"source": "broll.mp4", "at": 0.1, "duration": 0.2, "fit": fit}]
                )
                self.assertFalse(report["valid"])
                self.assertTrue(any(".fit" in error for error in report["errors"]))

    def test_cutaways_must_be_an_array(self) -> None:
        report = self.validate({"source": "broll.mp4"})
        self.assertFalse(report["valid"])
        self.assertTrue(any("must be an array" in error for error in report["errors"]))

    def test_cutaway_entry_must_be_an_object(self) -> None:
        report = self.validate(["broll.mp4"])
        self.assertFalse(report["valid"])
        self.assertTrue(any("must be an object" in error for error in report["errors"]))


class CutawayCommandTests(unittest.TestCase):
    """The shape of the replacement pass, without running FFmpeg."""

    def setUp(self) -> None:
        self.tools = video_project.ToolCommands(
            ffmpeg=("ffmpeg",), ffprobe=("ffprobe",), cwd=Path("/tmp")
        )
        self.output = valid_edl()["output"]
        self.supported = {
            "overlay", "fps", "setpts", "setsar", "format", "scale", "pad", "crop",
            "lut3d", "setparams",
        }
        self.plan = [
            {
                "source": "broll.mp4",
                "path": Path("/project/source/broll.mp4"),
                "at": 1.0,
                "duration": 2.0,
                "end": 3.0,
                "sourceStart": 0.5,
                "fit": "cover",
            }
        ]

    def build(self, **kwargs) -> list[str]:
        return video_project.build_cutaway_command(
            self.tools,
            Path("/project/work/cuts/assembled.mp4"),
            Path("/project/renders/rough/rough-cut.mp4"),
            self.plan,
            self.output,
            kwargs.pop("probes", {}),
            kwargs.pop("supported", self.supported),
            **kwargs,
        )

    def test_base_audio_is_copied_not_re_encoded(self) -> None:
        command = self.build()
        self.assertIn("0:a:0", command)
        self.assertEqual(command[command.index("-c:a") + 1], "copy")
        # No audio filter and no audio re-encode means the heard track is the
        # cut's own, byte for byte.
        self.assertNotIn("-af", command)
        self.assertNotIn("-ar", command)

    def test_duration_is_not_retimed(self) -> None:
        command = self.build()
        self.assertEqual(command[command.index("-fps_mode") + 1], "passthrough")
        # Passthrough alone is not enough: the encoder's own time base rounds
        # the assembled cut's sub-frame start up to a whole frame.
        self.assertEqual(command[command.index("-enc_time_base") + 1], "filter")
        # The only -t belongs to an input trim, never to the output.
        self.assertLess(command.index("-t"), command.index("-filter_complex"))

    def test_asset_is_trimmed_to_the_window_on_the_way_in(self) -> None:
        command = self.build()
        self.assertEqual(command[command.index("-ss") + 1], "0.500000")
        self.assertEqual(command[command.index("-t") + 1], "2.000000")

    def test_window_is_half_open_on_the_assembled_clock(self) -> None:
        graph = self.build()[self.build().index("-filter_complex") + 1]
        self.assertIn("setpts=PTS-STARTPTS+1.000000/TB", graph)
        self.assertIn(r"gte(t\,1.000000)*lt(t\,3.000000)", graph)
        self.assertIn("overlay=0:0:enable=", graph)

    def test_missing_overlay_filter_is_refused_by_name(self) -> None:
        with self.assertRaises(video_project.VideoProjectError) as caught:
            self.build(supported=self.supported - {"overlay"})
        self.assertIn("overlay", str(caught.exception))

    def test_hlg_cutaway_is_converted_before_the_fit(self) -> None:
        probes = {
            "broll.mp4": {
                "video": {
                    "color": {
                        "primaries": "bt2020",
                        "transfer": "arib-std-b67",
                        "matrix": "bt2020nc",
                        "range": "tv",
                    }
                }
            }
        }
        command = self.build(probes=probes, cube_path=Path("/project/work/color/c.cube"))
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("lut3d=file=/project/work/color/c.cube", graph)
        self.assertLess(graph.index("lut3d="), graph.index("force_original_aspect_ratio"))

    def test_hlg_cutaway_without_lut3d_is_refused(self) -> None:
        probes = {"broll.mp4": {"video": {"color": {"transfer": "arib-std-b67"}}}}
        with self.assertRaises(video_project.VideoProjectError) as caught:
            self.build(probes=probes, supported=self.supported - {"lut3d"})
        self.assertIn("lut3d", str(caught.exception))

    def test_rec709_is_declared_only_when_asked(self) -> None:
        self.assertNotIn("-color_primaries", self.build())
        command = self.build(declare_rec709=True)
        self.assertEqual(command[command.index("-color_primaries") + 1], "bt709")
        self.assertEqual(command[command.index("-colorspace") + 1], "bt709")
        self.assertEqual(command[command.index("-movflags") + 1], "+faststart+write_colr")


class Rec709DeclarationTests(unittest.TestCase):
    """Which edits may declare Rec.709 on their output."""

    @staticmethod
    def probe(**color) -> dict:
        return {"video": {"color": color}}

    def test_untagged_sdr_may_be_declared(self) -> None:
        self.assertTrue(video_project.delivers_rec709({"a.mp4": self.probe()}))

    def test_tagged_rec709_may_be_declared(self) -> None:
        self.assertTrue(
            video_project.delivers_rec709(
                {
                    "a.mp4": self.probe(
                        primaries="bt709", transfer="bt709", matrix="bt709", range="tv"
                    )
                }
            )
        )

    def test_hlg_mixed_with_untagged_sdr_may_be_declared(self) -> None:
        """The coordinator's case: the composite probed as entirely unknown."""
        self.assertTrue(
            video_project.delivers_rec709(
                {
                    "base.mp4": self.probe(),
                    "broll.mp4": self.probe(
                        primaries="bt2020", transfer="arib-std-b67", matrix="bt2020nc"
                    ),
                }
            )
        )

    def test_explicitly_tagged_non_709_is_never_relabelled(self) -> None:
        for color in (
            {"primaries": "smpte170m"},
            {"transfer": "iec61966-2-1"},
            {"matrix": "bt470bg"},
            {"range": "pc"},
        ):
            with self.subTest(color=color):
                self.assertFalse(
                    video_project.delivers_rec709({"a.mp4": self.probe(**color)})
                )

    def test_a_source_with_no_video_stream_does_not_block_the_declaration(self) -> None:
        self.assertTrue(video_project.delivers_rec709({"a.mp4": {"video": None}}))


class FfmpegToolingTests(unittest.TestCase):
    """The FFmpeg 9 filter table, and the explicit tool-command overrides."""

    FFMPEG_9 = (
        "Filters:\n"
        "  T.. = Timeline support\n"
        "  .S. = Slice threading\n"
        "  A = Audio input/output\n"
        "  ------\n"
        " TS lut3d              V->V       Adjust colors using a 3D LUT.\n"
        " .. scale              V->V       Scale the input video size.\n"
        " .. pad                V->V       Pad the input video.\n"
        " TS overlay            VV->V      Overlay a video source on top.\n"
        " .. anullsrc           |->A       Null audio source.\n"
    )
    FFMPEG_8 = (
        "Filters:\n"
        "  T.. = Timeline support\n"
        "  ...C = Command support\n"
        "  ------\n"
        " TSC lut3d             V->V       Adjust colors using a 3D LUT.\n"
        " ... scale             V->V       Scale the input video size.\n"
        " ... pad               V->V       Pad the input video.\n"
        " TSC overlay           VV->V      Overlay a video source on top.\n"
    )

    def filters(self, listing: str) -> set[str]:
        tools = video_project.ToolCommands(
            ffmpeg=("ffmpeg",), ffprobe=("ffprobe",), cwd=Path("/tmp")
        )
        completed = subprocess.CompletedProcess(["ffmpeg"], 0, listing, "")
        with mock.patch.object(video_project, "run_command", return_value=completed):
            return video_project.available_ffmpeg_filters(tools)

    def test_ffmpeg_9_two_character_flags_are_read(self) -> None:
        """The release defect: a fixed width of three matched nothing on FFmpeg 9,
        so every render needing a resize refused for unavailable filters."""
        found = self.filters(self.FFMPEG_9)
        self.assertEqual(found, {"lut3d", "scale", "pad", "overlay", "anullsrc"})

    def test_ffmpeg_8_three_character_flags_still_work(self) -> None:
        found = self.filters(self.FFMPEG_8)
        self.assertEqual(found, {"lut3d", "scale", "pad", "overlay"})

    def test_the_legend_is_not_read_as_filters(self) -> None:
        for listing in (self.FFMPEG_9, self.FFMPEG_8):
            with self.subTest(listing=listing.splitlines()[1]):
                found = self.filters(listing)
                self.assertNotIn("=", found)
                self.assertNotIn("Timeline", found)
                self.assertNotIn("------", found)

    def test_explicit_ffmpeg_command_is_tokenized_and_used(self) -> None:
        args = argparse.Namespace(
            ffmpeg_cmd="npx remotion ffmpeg", ffprobe_cmd="npx remotion ffprobe",
            tool_root=None,
        )
        tools = video_project.load_tools(args, need_ffmpeg=True)
        self.assertEqual(tools.ffmpeg, ("npx", "remotion", "ffmpeg"))
        self.assertEqual(tools.ffprobe, ("npx", "remotion", "ffprobe"))
        command = video_project.build_segment_command(
            tools,
            Path("/project/source/take-a.mp4"),
            Path("/project/work/cuts/001-intro.mp4"),
            {"source": "take-a.mp4", "start": 0.0, "end": 1.0},
            valid_edl()["output"],
            {"video": {"width": 320, "height": 240}, "audio": {"codec": "aac"}},
            {"scale", "pad", "crop"},
        )
        self.assertEqual(command[:3], ["npx", "remotion", "ffmpeg"])

    def test_a_missing_tool_binary_is_an_error_not_a_traceback(self) -> None:
        """--ffmpeg-cmd naming an absent binary raised FileNotFoundError before."""
        tools = video_project.ToolCommands(
            ffmpeg=("/nonexistent/ffmpeg",), ffprobe=("ffprobe",), cwd=Path("/tmp")
        )
        with self.assertRaises(video_project.VideoProjectError) as caught:
            video_project.available_ffmpeg_filters(tools)
        self.assertIn("/nonexistent/ffmpeg", str(caught.exception))

    def test_every_subcommand_accepts_the_same_tool_overrides(self) -> None:
        """A run passes one set of overrides to each stage; verify rejected them."""
        parser = video_project.build_parser()
        for subcommand in ("render", "verify", "review-frames"):
            with self.subTest(subcommand=subcommand):
                args = parser.parse_args(
                    [subcommand, "edit/final-edit.json", "--ffmpeg-cmd", "npx remotion ffmpeg"]
                )
                self.assertEqual(args.ffmpeg_cmd, "npx remotion ffmpeg")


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
    def test_ffconcat_quote_preserves_windows_drive_and_spaces(self) -> None:
        path = PureWindowsPath("D:/A folder/part.mp4")
        self.assertEqual(video_project.ffconcat_quote(path), "file 'D:/A folder/part.mp4'")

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

    def test_existing_executable_with_a_space_stays_one_token(self) -> None:
        """`C:/Program Files/...` and `/Volumes/Client's Drive/...` split into
        nonsense under POSIX rules; an existing file is passed through whole."""
        with tempfile.TemporaryDirectory() as temporary:
            binary = Path(temporary) / "Program Files" / "ffmpeg's build" / "ffmpeg"
            binary.parent.mkdir(parents=True)
            binary.write_text("#!/bin/sh\n", encoding="utf-8")
            self.assertEqual(
                video_project.parse_command(f"  {binary}  ", "ffmpeg"), (str(binary),)
            )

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
