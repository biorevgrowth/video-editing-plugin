"""Tests for captions_pages.build_pages and transcribe.normalize."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import captions_pages
import transcribe


def w(text: str, start: float, end: float) -> dict:
    return {"text": text, "start": start, "end": end, "confidence": 0.9}


class BuildPagesTests(unittest.TestCase):
    def test_breaks_on_sentence_end(self) -> None:
        words = [w("Hello.", 0.0, 0.4), w("World", 0.5, 0.9)]
        pages = captions_pages.build_pages(words)
        self.assertEqual([p["text"] for p in pages], ["Hello.", "World"])

    def test_breaks_on_gap(self) -> None:
        words = [w("one", 0.0, 0.3), w("two", 1.2, 1.5)]  # 0.9s gap
        pages = captions_pages.build_pages(words, gap_break=0.45)
        self.assertEqual(len(pages), 2)

    def test_breaks_on_max_words(self) -> None:
        words = [w(t, i * 0.3, i * 0.3 + 0.2) for i, t in
                 enumerate(["a", "b", "c", "d"])]
        pages = captions_pages.build_pages(words, max_words=3, max_chars=99)
        self.assertEqual([len(p["tokens"]) for p in pages], [3, 1])

    def test_breaks_on_max_chars(self) -> None:
        words = [w("supercalifragilistic", 0.0, 0.5), w("ex", 0.6, 0.8)]
        pages = captions_pages.build_pages(words, max_chars=18)
        self.assertEqual(len(pages), 2)

    def test_token_completeness(self) -> None:
        words = [w(f"w{i}", i * 0.5, i * 0.5 + 0.4) for i in range(23)]
        pages = captions_pages.build_pages(words)
        self.assertEqual(sum(len(p["tokens"]) for p in pages), 23)

    def test_page_end_clamped_to_next_start(self) -> None:
        words = [w("quick", 0.0, 0.4), w("next.", 0.45, 0.9),
                 w("Later", 0.95, 1.4)]
        pages = captions_pages.build_pages(words, max_words=2, hold=0.5)
        for a, b in zip(pages, pages[1:]):
            self.assertLessEqual(a["end"], b["start"])

    def test_timing_monotonic(self) -> None:
        words = [w(f"t{i}", i * 0.4, i * 0.4 + 0.3) for i in range(30)]
        pages = captions_pages.build_pages(words)
        starts = [p["start"] for p in pages]
        self.assertEqual(starts, sorted(starts))


class NormalizeTests(unittest.TestCase):
    FAKE = {
        "language": "en",
        "text": " Hello there. ",
        "segments": [
            {"start": 0.0, "end": 1.2, "text": " Hello there.",
             "words": [
                 {"word": " Hello", "start": 0.0, "end": 0.5, "probability": 0.97},
                 {"word": " there.", "start": 0.55, "end": 1.2, "probability": 0.91},
             ]},
        ],
    }

    def test_contract_shape(self) -> None:
        out = transcribe.normalize(self.FAKE, "clip.mp4", 1.25, "medium",
                                   created_at="2026-07-24T00:00:00Z")
        self.assertEqual(out["schemaVersion"], "1.0")
        self.assertEqual(out["source"], "clip.mp4")
        self.assertEqual(out["provider"]["name"], "local-whisper")
        self.assertEqual(out["text"], "Hello there.")
        self.assertEqual(len(out["words"]), 2)
        self.assertEqual(out["words"][0],
                         {"text": "Hello", "start": 0.0, "end": 0.5,
                          "confidence": 0.97})
        self.assertEqual(out["corrections"], [])

    def test_words_chronological_nonoverlapping(self) -> None:
        out = transcribe.normalize(self.FAKE, "clip.mp4", 1.25, "medium",
                                   created_at="2026-07-24T00:00:00Z")
        ws = out["words"]
        for a, b in zip(ws, ws[1:]):
            self.assertLessEqual(a["end"], b["start"])


class CaptionFontTests(unittest.TestCase):
    """The caption face per host. Windows is mocked, so this runs on macOS."""

    def test_macos_keeps_the_installed_arial_bold(self) -> None:
        with patch.object(sys, "platform", "darwin"), \
                patch.object(Path, "is_file", lambda self: True):
            self.assertEqual(captions_pages.caption_font(),
                             captions_pages.MACOS_FONT)

    def test_windows_prefers_the_real_windows_directory(self) -> None:
        """An install on D: has its fonts on D:, not on the documented C:."""
        want = "D:/WINDOWS/Fonts/arialbd.ttf"
        with patch.object(sys, "platform", "win32"), \
                patch.dict(os.environ, {"SystemRoot": "D:\\WINDOWS"}, clear=True), \
                patch.object(Path, "is_file", lambda self: True):
            self.assertEqual(captions_pages.caption_font(), want)

    def test_windows_falls_back_to_the_documented_c_windows_path(self) -> None:
        for environ in ({}, {"SystemRoot": "D:\\WINDOWS"}):
            with self.subTest(environ=environ):
                with patch.object(sys, "platform", "win32"), \
                        patch.dict(os.environ, environ, clear=True), \
                        patch.object(
                            Path, "is_file",
                            lambda self: self.as_posix() == captions_pages.WINDOWS_FONT):
                    self.assertEqual(captions_pages.caption_font(),
                                     captions_pages.WINDOWS_FONT)

    def test_no_font_anywhere_names_every_path_tried_and_the_fix(self) -> None:
        with patch.object(sys, "platform", "win32"), \
                patch.dict(os.environ, {"SystemRoot": "C:\\WINDOWS"}, clear=True), \
                patch.object(Path, "is_file", lambda self: False):
            with self.assertRaises(SystemExit) as caught:
                captions_pages.caption_font()
        message = str(caught.exception)
        self.assertIn(captions_pages.WINDOWS_FONT, message)
        self.assertIn("Install Arial", message)


@unittest.skipUnless(sys.platform == "darwin", "PNG fallback uses the macOS system font")
class PngFallbackTests(unittest.TestCase):
    def test_windows_lookup_renders_from_a_mocked_fonts_directory(self) -> None:
        """End to end as Windows: only sys.platform and SystemRoot are faked,
        and the font is a real file in a real (temporary) Fonts directory."""
        from PIL import Image

        with tempfile.TemporaryDirectory() as root:
            windows = Path(root) / "WINDOWS"
            (windows / "Fonts").mkdir(parents=True)
            shutil.copyfile(captions_pages.MACOS_FONT,
                            windows / "Fonts" / "arialbd.ttf")
            out = Path(root) / "captions"
            pages = captions_pages.build_pages([w("Caption", 0.25, 0.75)])
            with patch.object(sys, "platform", "win32"), \
                    patch.dict(os.environ, {"SystemRoot": str(windows)}, clear=True):
                self.assertEqual(captions_pages.caption_font(),
                                 f"{windows.as_posix()}/Fonts/arialbd.ttf")
                captions_pages.render_png(pages, out, 576, 1024)
            manifest = json.loads((out / "_captions-manifest.json").read_text())
            self.assertEqual([page["file"] for page in manifest], ["cap000.png"])
            with Image.open(out / "cap000.png") as image:
                self.assertEqual(image.size, (576, 1024))
                self.assertEqual(image.getchannel("A").getextrema(), (0, 255))

    def test_writes_transparent_caption_with_timing(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            pages = captions_pages.build_pages([w("Caption", 0.25, 0.75)], 3, 18, 0.45, 0.12)
            captions_pages.render_png(pages, out, 576, 1024)
            manifest = json.loads((out / "_captions-manifest.json").read_text())
            self.assertEqual(manifest, [{
                "file": "cap000.png", "text": "Caption", "start": 0.25, "end": 0.87,
            }])
            with Image.open(out / "cap000.png") as image:
                self.assertEqual(image.size, (576, 1024))
                self.assertEqual(image.getchannel("A").getextrema(), (0, 255))


if __name__ == "__main__":
    unittest.main()
