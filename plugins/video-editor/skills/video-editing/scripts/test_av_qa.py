#!/usr/bin/env python3
"""Tests for av_qa.py: synthetic clips with known audio faults."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import av_qa

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def make_clip(path: Path, seconds: float = 6.0, audio_filter: str = "", audio_seconds: float | None = None) -> None:
    """Video test pattern plus a steady tone; `audio_filter` carves out faults."""
    tone = f"sine=frequency=440:sample_rate=48000:duration={audio_seconds or seconds}"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y",
           "-f", "lavfi", "-i", f"testsrc=size=160x120:rate=30:duration={seconds}",
           "-f", "lavfi", "-i", tone]
    if audio_filter:
        cmd += ["-af", audio_filter]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", str(path)]
    subprocess.run(cmd, check=True)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class FileChecks(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def qa(self, *argv: str) -> dict:
        return av_qa.run(av_qa.build_parser().parse_args(list(argv)))

    def test_clean_clip_passes(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        report = self.qa(str(clip), "--expected-duration", "6")
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["checks"]["silence"]["silences"], [])

    def test_mid_clip_dropout_fails_and_is_listed(self) -> None:
        clip = self.tmp / "dropout.mp4"
        make_clip(clip, audio_filter="volume=enable='between(t,2,4)':volume=0")
        report = self.qa(str(clip))
        self.assertFalse(report["passed"])
        unmapped = report["checks"]["silence"]["unmapped"]
        self.assertEqual(len(unmapped), 1)
        self.assertAlmostEqual(unmapped[0]["start"], 2.0, delta=0.1)
        self.assertAlmostEqual(unmapped[0]["end"], 4.0, delta=0.1)

    def test_planned_end_card_silence_passes(self) -> None:
        clip = self.tmp / "endcard.mp4"
        make_clip(clip, audio_filter="volume=enable='gte(t,4.5)':volume=0")
        self.assertFalse(self.qa(str(clip))["passed"], "unplanned tail silence must fail")
        self.assertTrue(self.qa(str(clip), "--planned-tail", "1.5")["passed"])

    def test_trimmed_audio_fails_stream_check(self) -> None:
        clip = self.tmp / "short-audio.mp4"
        make_clip(clip, audio_seconds=4.0)
        streams = self.qa(str(clip))["checks"]["streams"]
        self.assertFalse(streams["passed"])
        self.assertGreater(streams["deltaSeconds"], 1.5)

    def test_missing_audio_stream_is_a_fail_not_a_tool_error(self) -> None:
        clip = self.tmp / "noaudio.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc=size=160x120:rate=30:duration=6",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
        report = self.qa(str(clip))
        self.assertFalse(report["checks"]["streams"]["passed"])
        self.assertFalse(report["checks"]["silence"]["passed"])
        self.assertEqual(av_qa.main([str(clip)]), 1)

    def test_configured_binaries_work_without_ffmpeg_on_path(self) -> None:
        # Windows keeps ffmpeg off PATH; the pipeline passes the configured absolute binaries.
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        saved = os.environ["PATH"]
        os.environ["PATH"] = str(self.tmp)
        try:
            self.assertEqual(av_qa.main([str(clip), "--ffmpeg", ffmpeg, "--ffprobe", ffprobe]), 0)
            self.assertEqual(av_qa.main([str(clip)]), 2)  # bare names no longer resolve
        finally:
            os.environ["PATH"] = saved

    def test_configured_binary_must_be_a_file(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        self.assertEqual(av_qa.main([str(clip), "--ffmpeg", str(self.tmp / "nope")]), 2)

    def test_duration_off_plan_fails(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        self.assertFalse(self.qa(str(clip), "--expected-duration", "8")["checks"]["duration"]["passed"])

    def test_short_clip_uses_one_second_floor(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        self.assertEqual(self.qa(str(clip))["checks"]["silence"]["minSilence"], 1.0)

    def test_duplicate_planned_windows_do_not_hide_a_dropout(self) -> None:
        clip = self.tmp / "dropout.mp4"
        make_clip(clip, seconds=10, audio_filter="volume=enable='between(t,2,6)':volume=0")
        report = self.qa(str(clip), "--planned", "2-4", "--planned", "2-4")
        self.assertFalse(report["passed"])

    def test_report_to_missing_directory_is_a_tool_error(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        self.assertEqual(av_qa.main([str(clip), "--report", str(self.tmp / "no" / "dir" / "r.json")]), 2)

    def test_exit_codes(self) -> None:
        clean, bad = self.tmp / "clean.mp4", self.tmp / "dropout.mp4"
        make_clip(clean)
        make_clip(bad, audio_filter="volume=enable='between(t,2,4)':volume=0")
        self.assertEqual(av_qa.main([str(clean)]), 0)
        self.assertEqual(av_qa.main([str(bad)]), 1)
        self.assertEqual(av_qa.main([str(self.tmp / "missing.mp4")]), 2)

    def test_empty_transcript_fails(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        empty = self.tmp / "empty.json"
        empty.write_text('{"words": []}')
        self.assertFalse(self.qa(str(clip), "--transcript", str(empty))["passed"])

    def test_source_transcript_needs_span_and_transcript(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        src = self.tmp / "src.json"
        src.write_text('{"words": [{"text": "a", "start": 0, "end": 1}]}')
        self.assertEqual(av_qa.main([str(clip), "--source-transcript", str(src)]), 2)
        self.assertEqual(av_qa.main([str(clip), "--span", "0-1"]), 2)

    def test_failed_silence_scan_is_a_tool_error(self) -> None:
        clip = self.tmp / "clean.mp4"
        make_clip(clip)
        real_run = av_qa.subprocess.run

        def failing_ffmpeg(cmd, *a, **kw):
            if cmd[0] == "ffmpeg":
                return subprocess.CompletedProcess(cmd, 1, "", "decode error")
            return real_run(cmd, *a, **kw)

        av_qa.subprocess.run = failing_ffmpeg
        try:
            self.assertEqual(av_qa.main([str(clip)]), 2)
        finally:
            av_qa.subprocess.run = real_run


def timed(text: str, step: float = 0.3) -> list[dict]:
    """Words with back-to-back timings, `step` seconds each."""
    return [{"text": w, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
            for i, w in enumerate(text.split())]


def documented_av_qa_calls() -> list[list[str]]:
    """Each av_qa.py call in the command docs, joined across `\\` line breaks, as tokens."""
    commands = Path(__file__).resolve().parents[3] / "commands"
    calls = []
    for md in sorted(commands.glob("*.md")):
        text = md.read_text(encoding="utf-8").replace("\\\n", " ")
        for line in text.splitlines():
            if "$S/av_qa.py" in line:
                # Shell quotes go: the docs quote every path (Step 0a shell contract).
                tokens = [t.strip("\"'") for t in line.split("$S/av_qa.py", 1)[1].split()]
                calls.append([t for t in tokens if t])
    return calls


class DocContract(unittest.TestCase):
    def test_docs_document_both_calls(self) -> None:
        calls = documented_av_qa_calls()
        self.assertTrue(any("--span" in c for c in calls), "per-clip source-span call missing")
        self.assertTrue(any("--span" not in c for c in calls), "delivered-file call missing")

    def test_source_span_only_on_single_clips(self) -> None:
        # A delivered render joins clips, drops retakes and reorders beats: no single source span.
        for call in documented_av_qa_calls():
            if "--span" in call or "--source-transcript" in call:
                self.assertNotIn("{render}", call[0], call)

    def test_documented_flags_parse(self) -> None:
        for call in documented_av_qa_calls():
            argv = [t.replace("{", "").replace("}", "") for t in call]
            argv = ["1-2" if t.endswith("-clip-end") else t for t in argv]
            argv = ["1" if t.endswith("-seconds") else t for t in argv]
            av_qa.build_parser().parse_args(argv)


class PureChecks(unittest.TestCase):
    def test_parse_silences_closes_open_tail(self) -> None:
        log = ("[silencedetect @ 0x1] silence_start: 2.01\n"
               "[silencedetect @ 0x1] silence_end: 4.02 | silence_duration: 2.01\n"
               "[silencedetect @ 0x1] silence_start: 54.6\n")
        self.assertEqual(av_qa.parse_silences(log, 57.63), [[2.01, 4.02], [54.6, 57.63]])

    def test_unplanned_seconds_counts_only_the_outside_part(self) -> None:
        self.assertAlmostEqual(av_qa.unplanned_seconds([54.0, 57.6], [[54.6, 57.6]]), 0.6)
        self.assertAlmostEqual(av_qa.unplanned_seconds([2.0, 4.0], [[54.6, 57.6]]), 2.0)

    def test_unplanned_seconds_merges_overlapping_windows(self) -> None:
        self.assertAlmostEqual(av_qa.unplanned_seconds([0, 10], [[0, 5], [0, 5]]), 5.0)
        self.assertAlmostEqual(av_qa.unplanned_seconds([0, 10], [[0, 5], [3, 7]]), 3.0)

    def test_min_silence_floor_by_length(self) -> None:
        self.assertEqual(av_qa.default_min_silence(57.6), 1.0)
        self.assertEqual(av_qa.default_min_silence(1492.4), 2.0)

    def test_load_words_rejects_bare_strings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text('{"words": ["a", "b"]}')
            with self.assertRaises(ValueError):
                av_qa.load_words(path)

    def test_stream_duration_falls_back_to_tag(self) -> None:
        self.assertAlmostEqual(av_qa.stream_seconds({"tags": {"DURATION": "00:00:57.633000000"}}), 57.633)
        self.assertIsNone(av_qa.stream_seconds({}))

    def test_missing_sentence_is_found_but_whisper_wobble_is_not(self) -> None:
        source = timed("so number one is obviously go and get checked regularly with your local dentist")
        wobble = timed("so number one is obviously go and get checked regularly with the local dentist")
        lost = timed("so number one is with your local dentist")
        self.assertEqual(av_qa.missing_runs(source, wobble), [])
        runs = av_qa.missing_runs(source, lost)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["text"], "obviously go and get checked regularly")

    def test_reworded_number_is_not_missing(self) -> None:
        # Same speech, transcribed as digits: the render word covers the same time.
        source = timed("it costs one hundred and twenty dollars")
        render = [{"text": "it", "start": 0.0, "end": 0.3}, {"text": "costs", "start": 0.3, "end": 0.6},
                  {"text": "120", "start": 0.6, "end": 1.8}, {"text": "dollars", "start": 1.8, "end": 2.1}]
        self.assertEqual(av_qa.missing_runs(source, render), [])

    def test_lost_audio_with_a_stray_word_is_still_missing(self) -> None:
        # Four source words (1.2 s) replaced by one 0.2 s word: the speech is gone.
        source = timed("it costs one hundred and twenty dollars")
        render = [{"text": "it", "start": 0.0, "end": 0.3}, {"text": "costs", "start": 0.3, "end": 0.6},
                  {"text": "um", "start": 0.6, "end": 0.8}, {"text": "dollars", "start": 0.8, "end": 1.1}]
        runs = av_qa.missing_runs(source, render)
        self.assertEqual([r["text"] for r in runs], ["one hundred and twenty"])

    def test_word_holes_respect_planned_windows(self) -> None:
        words = [{"text": "a", "start": 0.0, "end": 1.0}, {"text": "b", "start": 3.5, "end": 4.0},
                 {"text": "c", "start": 4.1, "end": 4.5}]
        self.assertEqual(av_qa.word_holes(words, []), [[1.0, 3.5]])
        self.assertEqual(av_qa.word_holes(words, [[1.0, 3.5]]), [])


if __name__ == "__main__":
    unittest.main()
