"""Tests for storyboard.validate and storyboard.from_edl."""
from __future__ import annotations

import unittest
from pathlib import Path

import storyboard


def beat(bid: str = "b1", src: str = "a.mp4", at: float = 1.0, **kw) -> dict:
    b = {"id": bid, "intent": "test", "pictureSource": src, "pictureAt": at}
    b.update(kw)
    return b


DUR = {"a.mp4": 10.0, "b.mp4": 5.0}
ROOT = Path("/nonexistent")


class ValidateTests(unittest.TestCase):
    def test_valid_board_passes(self) -> None:
        board = {"beats": [beat()]}
        self.assertEqual(storyboard.validate(board, ROOT, DUR), [])

    def test_empty_beats_fails(self) -> None:
        self.assertTrue(storyboard.validate({"beats": []}, ROOT, DUR))

    def test_missing_fields_reported(self) -> None:
        errors = storyboard.validate({"beats": [{"id": "x"}]}, ROOT, DUR)
        joined = " ".join(errors)
        self.assertIn("missing intent", joined)
        self.assertIn("missing pictureSource", joined)

    def test_duplicate_ids_fail(self) -> None:
        board = {"beats": [beat("dup"), beat("dup")]}
        errors = storyboard.validate(board, ROOT, DUR)
        self.assertTrue(any("duplicate id" in e for e in errors))

    def test_unknown_source_fails(self) -> None:
        board = {"beats": [beat(src="missing.mp4")]}
        errors = storyboard.validate(board, ROOT, DUR)
        self.assertTrue(any("unknown source" in e for e in errors))

    def test_picture_time_out_of_range_fails(self) -> None:
        board = {"beats": [beat(at=99.0)]}
        errors = storyboard.validate(board, ROOT, DUR)
        self.assertTrue(any("outside source duration" in e for e in errors))

    def test_anchor_range_validated(self) -> None:
        bad = beat(anchor={"source": "b.mp4", "start": 4.0, "end": 9.0})
        errors = storyboard.validate({"beats": [bad]}, ROOT, DUR)
        self.assertTrue(any("anchor range invalid" in e for e in errors))
        good = beat(anchor={"source": "b.mp4", "start": 1.0, "end": 4.5})
        self.assertEqual(storyboard.validate({"beats": [good]}, ROOT, DUR), [])


class FromEdlTests(unittest.TestCase):
    EDL = {
        "project": {"id": "proj-x"},
        "scenes": [
            {"id": "s1", "title": "Scene one",
             "clips": [{"source": "a.mp4", "start": 2.0, "end": 6.0,
                        "firstWords": "hello there", "reason": "clean take"}]},
            {"id": "s2", "title": "Scene two",
             "clips": [{"source": "b.mp4", "start": 0.0, "end": 4.0,
                        "firstWords": "second", "reason": "only take"}]},
        ],
    }

    def test_beats_mirror_scenes(self) -> None:
        board = storyboard.from_edl(self.EDL)
        self.assertEqual([b["id"] for b in board["beats"]], ["s1", "s2"])
        self.assertEqual(board["project"], "proj-x")

    def test_picture_at_is_clip_midpoint(self) -> None:
        board = storyboard.from_edl(self.EDL)
        self.assertEqual(board["beats"][0]["pictureAt"], 4.0)

    def test_anchor_carries_clip_span(self) -> None:
        board = storyboard.from_edl(self.EDL)
        a = board["beats"][1]["anchor"]
        self.assertEqual((a["source"], a["start"], a["end"]), ("b.mp4", 0.0, 4.0))

    def test_from_edl_output_validates(self) -> None:
        board = storyboard.from_edl(self.EDL)
        self.assertEqual(storyboard.validate(board, ROOT, DUR), [])


if __name__ == "__main__":
    unittest.main()
