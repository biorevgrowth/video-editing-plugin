#!/usr/bin/env python3
"""Unit cover for the HLG to Rec.709 conversion helper."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import hlg_rec709


HLG_COLOR = {
    "primaries": "bt2020",
    "transfer": "arib-std-b67",
    "matrix": "bt2020nc",
    "range": "tv",
}


class CubeTests(unittest.TestCase):
    def test_cube_has_one_sample_per_lattice_point(self) -> None:
        lines = hlg_rec709.cube_text().strip().splitlines()
        samples = [line for line in lines if not line.startswith(("#", "LUT_3D", "DOMAIN"))]
        self.assertEqual(len(samples), hlg_rec709.CUBE_SIZE ** 3)
        self.assertIn(f"LUT_3D_SIZE {hlg_rec709.CUBE_SIZE}", lines)

    def test_cube_is_deterministic(self) -> None:
        self.assertEqual(hlg_rec709.cube_text(), hlg_rec709.cube_text())

    def test_black_stays_black_and_every_sample_is_in_gamut(self) -> None:
        samples = [
            [float(value) for value in line.split()]
            for line in hlg_rec709.cube_text().splitlines()
            if not line.startswith(("#", "LUT_3D", "DOMAIN"))
        ]
        self.assertEqual(samples[0], [0.0, 0.0, 0.0])
        for sample in samples:
            for channel in sample:
                self.assertGreaterEqual(channel, 0.0)
                self.assertLessEqual(channel, 1.0)

    def test_reference_white_lands_just_under_rec709_white(self) -> None:
        """The 0.75 HLG signal is reference white, and lands near the top.

        Not exactly 1.0: normalisation puts it at display-linear 1.0, which is
        above the knee, so the highlight shoulder pulls it to about 0.95 and
        leaves the rest of the range for what HLG carries above white. What
        matters is that it stays neutral and near the top, because that is what
        stops the conversion returning a washed or crushed picture.
        """
        size = hlg_rec709.CUBE_SIZE
        samples = [
            [float(value) for value in line.split()]
            for line in hlg_rec709.cube_text().splitlines()
            if not line.startswith(("#", "LUT_3D", "DOMAIN"))
        ]
        index = round(hlg_rec709.REF_WHITE_SIGNAL * (size - 1))
        neutral = samples[index * size * size + index * size + index]
        for channel in neutral:
            self.assertGreater(channel, 0.90)
            self.assertLess(channel, 1.0)
        self.assertAlmostEqual(neutral[0], neutral[1], delta=1e-6)
        self.assertAlmostEqual(neutral[1], neutral[2], delta=1e-6)

    def test_peak_signal_stays_above_reference_white(self) -> None:
        """HLG carries highlights above reference white, and they stay ordered."""
        size = hlg_rec709.CUBE_SIZE
        samples = [
            [float(value) for value in line.split()]
            for line in hlg_rec709.cube_text().splitlines()
            if not line.startswith(("#", "LUT_3D", "DOMAIN"))
        ]
        white_index = round(hlg_rec709.REF_WHITE_SIGNAL * (size - 1))
        white = samples[white_index * size * size + white_index * size + white_index][0]
        peak = samples[-1][0]
        self.assertGreater(peak, white)
        self.assertLessEqual(peak, 1.0)

    def test_write_cube_materialises_the_canonical_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "nested" / "cube.cube"
            hlg_rec709.write_cube(path)
            self.assertEqual(path.read_text(encoding="ascii"), hlg_rec709.cube_text())
            self.assertFalse(list(path.parent.glob("*.tmp")))


class SignallingTests(unittest.TestCase):
    def test_hlg_is_recognised_by_its_transfer(self) -> None:
        self.assertTrue(hlg_rec709.is_hlg(HLG_COLOR))
        self.assertTrue(hlg_rec709.is_hlg({"transfer": "ARIB-STD-B67"}))

    def test_sdr_and_absent_signalling_are_not_hlg(self) -> None:
        self.assertFalse(hlg_rec709.is_hlg({"transfer": "bt709"}))
        self.assertFalse(hlg_rec709.is_hlg({"transfer": "unknown"}))
        self.assertFalse(hlg_rec709.is_hlg({}))
        self.assertFalse(hlg_rec709.is_hlg(None))

    def test_absent_matrix_and_range_default_to_the_hlg_pair(self) -> None:
        signalling = hlg_rec709.source_signalling(
            {"primaries": "bt2020", "transfer": "arib-std-b67"}, "fixture"
        )
        self.assertEqual(signalling["matrix"], hlg_rec709.HLG_MATRIX)
        self.assertEqual(signalling["range"], hlg_rec709.DEFAULT_RANGE)

    def test_hlg_outside_the_computed_gamut_is_refused(self) -> None:
        with self.assertRaises(hlg_rec709.HlgConversionError) as caught:
            hlg_rec709.source_signalling({**HLG_COLOR, "primaries": "bt709"}, "fixture")
        self.assertIn("bt709", str(caught.exception))

    def test_hlg_on_an_unexpected_matrix_is_refused(self) -> None:
        with self.assertRaises(hlg_rec709.HlgConversionError):
            hlg_rec709.source_signalling({**HLG_COLOR, "matrix": "bt2020c"}, "fixture")

    def test_sdr_is_refused_rather_than_converted(self) -> None:
        with self.assertRaises(hlg_rec709.HlgConversionError):
            hlg_rec709.source_signalling({"transfer": "bt709"}, "fixture")


class FilterTests(unittest.TestCase):
    def test_chain_tags_in_converts_and_tags_out(self) -> None:
        filters = hlg_rec709.conversion_filters(HLG_COLOR, Path("/tmp/cube.cube"))
        joined = ",".join(filters)
        self.assertIn("setparams=color_primaries=bt2020", filters[0])
        self.assertIn("color_trc=arib-std-b67", filters[0])
        self.assertIn("lut3d=file=/tmp/cube.cube", joined)
        self.assertIn(f"format={hlg_rec709.WORKING_FORMAT}", joined)
        self.assertIn("setparams=color_primaries=bt709", filters[-1])
        # The cube is applied between the float boundary and the way back out.
        self.assertLess(
            joined.index(hlg_rec709.WORKING_FORMAT), joined.index("lut3d=")
        )

    def test_cube_path_is_escaped_for_the_filtergraph(self) -> None:
        """A comma or colon in a project path is a filename, not a new filter."""
        filters = hlg_rec709.conversion_filters(
            HLG_COLOR, Path("/tmp/a,b/look:1 2.cube")
        )
        lut = next(part for part in filters if part.startswith("lut3d="))
        # A comma and a space end a filter in the graph description, so one
        # backslash each; a colon also ends an option VALUE, so it is escaped
        # at both levels and the first level's backslash is escaped in turn.
        self.assertIn(r"a\,b", lut)
        self.assertIn(r"look\\:1", lut)
        self.assertIn(r"1\ 2", lut)
        self.assertTrue(lut.endswith(":interp=" + hlg_rec709.LUT_INTERPOLATION))

    def test_apostrophe_is_escaped_at_both_levels(self) -> None:
        """Escaped only once, FFmpeg 9.0.2 drops it and swallows ``:interp``."""
        filters = hlg_rec709.conversion_filters(
            HLG_COLOR, Path("/tmp/shaun's project/look.cube")
        )
        lut = next(part for part in filters if part.startswith("lut3d="))
        self.assertIn(r"shaun\\\'s", lut)
        self.assertTrue(lut.endswith(":interp=" + hlg_rec709.LUT_INTERPOLATION))

    def test_missing_filters_names_what_the_build_lacks(self) -> None:
        self.assertEqual(hlg_rec709.missing_filters(set()), sorted(hlg_rec709.REQUIRED_FILTERS))
        self.assertEqual(
            hlg_rec709.missing_filters({"scale", "format", "setparams"}), ["lut3d"]
        )
        self.assertEqual(
            hlg_rec709.missing_filters(set(hlg_rec709.REQUIRED_FILTERS)), []
        )


if __name__ == "__main__":
    unittest.main()
