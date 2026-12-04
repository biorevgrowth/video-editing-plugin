"""Which pinned requirements file a host's Python interpreter installs.

torch and numba stopped publishing Intel Mac wheels, so an Intel Mac cannot
install the main pins. These tests cover the choice, the Intel file's shape,
and the setup command's use of it.
"""
from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pin_set

SCRIPTS = Path(__file__).resolve().parent
PLUGIN = SCRIPTS.parents[2]
SETUP_DOC = PLUGIN / "commands" / "video-setup.md"

MAIN = "requirements.txt"
INTEL = "requirements-macos-intel.txt"
BASH = shutil.which("bash")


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

    def test_a_refusal_never_tells_the_user_to_empty_the_venv(self) -> None:
        # The host Python is refused on every rerun of an Intel Mac whose
        # default Python is too new, including when a good 3.12 venv exists.
        # A message that says "--clear" there would wipe that working venv.
        with self.assertRaises(pin_set.UnsupportedInterpreter) as caught:
            pin_set.choose("Darwin", "x86_64", (3, 13))
        self.assertNotIn("--clear", str(caught.exception))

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



@unittest.skipIf(sys.platform == "win32" or not BASH, "runs the macOS shell block; needs bash")
class MacosVenvBlockTests(unittest.TestCase):
    """Run the setup command's macOS venv block itself, with stand-in interpreters.

    The block is what an agent pastes into a shell, so it is executed as
    written. `python3` is a stand-in that builds nothing, and the venv's python
    is a stand-in that answers the pin_set.py call and records any pip call.
    """

    def run_block(self, answer: str | None) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
        """Run the block; answer is the pin file the venv's interpreter names, or None to refuse.

        Returns the finished process and what each stand-in was called with.
        The environment holds only HOME, PATH and CLAUDE_PLUGIN_ROOT, and PATH
        holds only the stand-ins and the system directories, so a command the
        block gains later fails here instead of running on the developer's Mac.
        """
        doc = SETUP_DOC.read_text(encoding="utf-8")
        blocks = [b for b in re.findall(r"```bash\n(.*?)```", doc, flags=re.S) if "REQ=$(" in b]
        self.assertEqual(len(blocks), 1, "expected one macOS venv block that sets REQ")
        reply = f'echo "{answer}"' if answer else 'echo "pin_set: refused" >&2; exit 2'
        with tempfile.TemporaryDirectory() as home:
            tools = Path(home) / "tools"
            venv_bin = Path(home) / "video-editor" / "venv" / "bin"
            tools.mkdir()
            venv_bin.mkdir(parents=True)
            # `python3 -m venv ...` builds nothing: the stand-in venv is already there.
            (tools / "python3").write_text(
                '#!/bin/sh\necho "$@" >> "$HOME/host-calls.txt"\n', encoding="utf-8")
            # The venv's python answers only the pin_set.py call and a pip call.
            (venv_bin / "python").write_text(
                "#!/bin/sh\n"
                'case "$1" in\n'
                '-m) echo "$@" >> "$HOME/pip-calls.txt" ;;\n'
                f"/plugin/skills/video-editing/scripts/pin_set.py) {reply} ;;\n"
                '*) echo "unexpected call: $*" >&2; exit 99 ;;\n'
                "esac\n",
                encoding="utf-8",
            )
            (tools / "python3").chmod(0o755)
            (venv_bin / "python").chmod(0o755)
            result = subprocess.run(
                [BASH, "-c", blocks[0]],
                env={"HOME": home, "CLAUDE_PLUGIN_ROOT": "/plugin", "PATH": f"{tools}:/usr/bin:/bin"},
                capture_output=True, text=True, check=False,
            )
            calls = {}
            for name in ("host-calls.txt", "pip-calls.txt"):
                log = Path(home) / name
                calls[name] = log.read_text(encoding="utf-8").strip() if log.exists() else ""
            return result, calls

    def test_a_refused_interpreter_stops_before_pip(self) -> None:
        # Without the stop, a refusal leaves $REQ empty and pip is handed the
        # plugin directory as its requirements file.
        result, calls = self.run_block(None)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(calls["pip-calls.txt"], "")
        self.assertNotIn("pins:", result.stdout)

    def test_the_chosen_file_is_named_and_installed(self) -> None:
        # The regression this guards: the macOS venv installing requirements.txt
        # whatever the chip, which is what fails on an Intel Mac. The file is
        # also printed, because shell variables do not outlive a tool call and
        # the report has to name it.
        for name in (MAIN, INTEL):
            with self.subTest(name=name):
                result, calls = self.run_block(name)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"pins: {name}", result.stdout.splitlines())
                pip = calls["pip-calls.txt"].split()
                self.assertEqual(pip[:3], ["-m", "pip", "install"], pip)
                self.assertEqual(pip[pip.index("-r") + 1], f"/plugin/{name}")

    def test_the_block_never_empties_the_venv_on_its_own(self) -> None:
        # The block runs on every setup, including reruns over a working venv.
        # `--clear` belongs only to the rebuild a refusal asks for.
        _, calls = self.run_block(MAIN)
        self.assertIn("-m venv", calls["host-calls.txt"])
        self.assertNotIn("--clear", calls["host-calls.txt"])


if __name__ == "__main__":
    unittest.main()
