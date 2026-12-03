"""Which pinned requirements file a host's Python interpreter installs.

torch and numba stopped publishing Intel Mac wheels, so an Intel Mac cannot
install the main pins. These tests cover the choice, the Intel file's shape,
and the setup command's use of it.
"""
from __future__ import annotations

import contextlib
import io
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import pin_set

SCRIPTS = Path(__file__).resolve().parent
PLUGIN = SCRIPTS.parents[2]
SETUP_DOC = PLUGIN / "commands" / "video-setup.md"

MAIN = "requirements.txt"
INTEL = "requirements-macos-intel.txt"


def pinned(name: str) -> dict[str, str]:
    """package -> version for every requirement line in a pin file."""
    pins: dict[str, str] = {}
    for line in (PLUGIN / name).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        package, _, version = line.partition("==")
        pins[package.strip().lower()] = version.strip()
    return pins


def run_main(system: str, machine: str, version: tuple[int, int]) -> tuple[int, str, str]:
    """Run the command line as a host with this system, chip and Python would."""
    out, err = io.StringIO(), io.StringIO()
    info = (version[0], version[1], 0, "final", 0)
    with mock.patch.object(pin_set.platform, "system", return_value=system), \
            mock.patch.object(pin_set.platform, "machine", return_value=machine), \
            mock.patch.object(pin_set.sys, "version_info", info), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pin_set.main()
    return code, out.getvalue().strip(), err.getvalue().strip()


class ChoiceTests(unittest.TestCase):
    def test_apple_silicon_mac_installs_the_main_pins(self) -> None:
        self.assertEqual(pin_set.choose("Darwin", "arm64", (3, 13)), MAIN)

    def test_intel_mac_installs_the_intel_pins(self) -> None:
        for version in ((3, 10), (3, 11), (3, 12)):
            with self.subTest(version=version):
                self.assertEqual(pin_set.choose("Darwin", "x86_64", version), INTEL)

    def test_intel_mac_python_newer_than_the_torch_wheels_is_refused(self) -> None:
        # torch 2.2.2 is the last Intel Mac build and has no wheel past 3.12:
        # handing 3.13 the Intel file would fail inside pip with no clear reason.
        with self.assertRaises(pin_set.UnsupportedInterpreter) as caught:
            pin_set.choose("Darwin", "x86_64", (3, 13))
        self.assertIn("3.13", str(caught.exception))
        self.assertIn("3.12", str(caught.exception))

    def test_intel_mac_python_older_than_the_pins_is_refused(self) -> None:
        with self.assertRaises(pin_set.UnsupportedInterpreter):
            pin_set.choose("Darwin", "x86_64", (3, 9))

    def test_windows_x64_keeps_the_main_pins(self) -> None:
        # Windows x64 reports AMD64 and its wheels exist: it must not be
        # mistaken for an Intel Mac.
        self.assertEqual(pin_set.choose("Windows", "AMD64", (3, 13)), MAIN)
        self.assertEqual(pin_set.choose("Windows", "x86_64", (3, 13)), MAIN)


class CommandLineTests(unittest.TestCase):
    def test_prints_the_intel_file_for_an_intel_interpreter(self) -> None:
        self.assertEqual(run_main("Darwin", "x86_64", (3, 12)), (0, INTEL, ""))

    def test_prints_the_main_file_for_apple_silicon(self) -> None:
        self.assertEqual(run_main("Darwin", "arm64", (3, 13)), (0, MAIN, ""))

    def test_refusal_exits_2_and_leaves_stdout_empty(self) -> None:
        # Setup captures stdout as the file to install. A refusal must not put
        # its message there, or pip would be handed the message as a path.
        code, out, err = run_main("Darwin", "x86_64", (3, 13))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("3.13", err)

    def test_runs_as_a_script_under_this_interpreter(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "pin_set.py")],
            capture_output=True, text=True, check=False,
        )
        self.assertIn(result.returncode, (0, 2), result.stderr)
        if result.returncode == 0:
            self.assertTrue((PLUGIN / result.stdout.strip()).is_file(), result.stdout)


class PinFileTests(unittest.TestCase):
    def test_both_files_pin_the_same_packages(self) -> None:
        # A dependency added to one file only would install on one chip and be
        # missing on the other.
        self.assertEqual(sorted(pinned(INTEL)), sorted(pinned(MAIN)))

    def test_only_the_held_back_packages_differ(self) -> None:
        # torch, numba and numpy are held at older releases for Intel. Every
        # other pin is shared: bumping it in one file only would leave the two
        # chips on different, untested versions.
        main, intel = pinned(MAIN), pinned(INTEL)
        differing = sorted(name for name in main if intel.get(name) != main[name])
        self.assertEqual(differing, ["numba", "numpy", "torch"])

    def test_intel_numpy_stays_on_1_x(self) -> None:
        # The last Intel Mac torch (2.2.2) was compiled against numpy 1 and
        # cannot hand arrays to numpy 2, which is how Whisper receives audio.
        self.assertEqual(pinned(INTEL)["numpy"].split(".")[0], "1")

    def test_every_intel_requirement_is_an_exact_pin(self) -> None:
        for package, version in pinned(INTEL).items():
            with self.subTest(package=package):
                self.assertRegex(version, r"^\d+(\.\d+)*$")


class SetupDocContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = SETUP_DOC.read_text(encoding="utf-8")

    def test_every_pin_file_the_doc_names_exists(self) -> None:
        names = set(re.findall(r"requirements[\w.-]*\.txt", self.doc))
        self.assertIn(INTEL, names)
        for name in names:
            with self.subTest(name=name):
                self.assertTrue((PLUGIN / name).is_file())

    def test_documented_pin_set_path_exists(self) -> None:
        paths = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w/.-]*pin_set\.py)", self.doc)
        self.assertTrue(paths, "video-setup.md never calls pin_set.py")
        for path in paths:
            self.assertTrue((PLUGIN / path).is_file(), path)

    def test_macos_install_takes_the_chosen_file_not_a_fixed_one(self) -> None:
        # The regression this guards: the macOS venv installing requirements.txt
        # whatever the chip, which is what fails on an Intel Mac.
        self.assertNotRegex(
            self.doc, r'venv/bin/python -m pip install -r "\$\{CLAUDE_PLUGIN_ROOT\}/requirements\.txt"'
        )
        self.assertRegex(
            self.doc, r'venv/bin/python -m pip install -r "\$\{CLAUDE_PLUGIN_ROOT\}/\$REQ"'
        )

    def test_a_refused_interpreter_stops_before_pip(self) -> None:
        # Without the stop, a refusal leaves $REQ empty and pip is handed the
        # plugin directory as its requirements file.
        line = next(l for l in self.doc.splitlines() if l.startswith("REQ=$("))
        self.assertIn("pin_set.py", line)
        self.assertTrue(line.rstrip().endswith("|| exit 2"), line)

    def test_the_installed_pin_file_is_printed_for_the_report(self) -> None:
        # Shell variables do not outlive a tool call: the report can only name
        # the pin file if the block prints it.
        self.assertIn('echo "pins: $REQ"', self.doc)


if __name__ == "__main__":
    unittest.main()
