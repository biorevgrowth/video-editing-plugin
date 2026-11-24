"""Exercise Windows host detection and config paths from either platform."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import setup_platform

SCRIPTS = Path(__file__).resolve().parent
PLUGIN = SCRIPTS.parents[2]
HOST_CHECK = PLUGIN / "scripts" / "host-check.sh"
SETUP_DOC = PLUGIN / "commands" / "video-setup.md"

WINDOWS_ARGS = argparse.Namespace(
    plugin_version="1.1.0",
    home=r"C:\Users\Owner",
    remotion_dir=r"C:\Users\Owner\video-editor\runtime-1.1.0-20261124-101500",
    music_library_index=r"C:\Users\Owner\video-editor\music-library\library-index.json",
    ffmpeg=r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    ffprobe=r"C:\Program Files\ffmpeg\bin\ffprobe.exe",
    node=r"C:\Program Files\nodejs\node.exe",
    out="~/.video-editor.json",
    print_only=True,
)


def run_host_check(
    system: str, machine: str, *, native_arch: str = ""
) -> subprocess.CompletedProcess:
    """Run the gate with `uname` mocked on PATH, as a foreign host would answer."""
    with tempfile.TemporaryDirectory() as directory:
        fake = Path(directory) / "uname"
        fake.write_text(
            "#!/bin/sh\n"
            'case "$1" in\n'
            f'-s) echo "{system}" ;;\n'
            f'-m) echo "{machine}" ;;\n'
            "esac\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        return subprocess.run(
            ["/bin/sh", str(HOST_CHECK)],
            env={
                **os.environ,
                "PATH": f"{directory}:{os.environ['PATH']}",
                "PROCESSOR_ARCHITECTURE": "",
                "PROCESSOR_ARCHITEW6432": native_arch,
            },
            capture_output=True, text=True, check=False,
        )


class HostGateTests(unittest.TestCase):
    def test_macos_passes(self) -> None:
        result = run_host_check("Darwin", "arm64")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "macos"))

    def test_git_bash_on_windows_x64_passes(self) -> None:
        for system in ("MINGW64_NT-10.0-22631", "MSYS_NT-10.0-19045", "CYGWIN_NT-10.0"):
            with self.subTest(system=system):
                result = run_host_check(system, "x86_64")
                self.assertEqual((result.returncode, result.stdout.strip()), (0, "windows"))

    def test_windows_on_arm64_is_unsupported(self) -> None:
        result = run_host_check("MINGW64_NT-10.0-22631", "aarch64")
        self.assertEqual(result.returncode, 2)
        self.assertIn("x64", result.stdout)

    def test_emulated_x64_on_windows_arm64_is_unsupported(self) -> None:
        result = run_host_check("MINGW64_NT-10.0-22631", "x86_64", native_arch="ARM64")
        self.assertEqual(result.returncode, 2)
        self.assertIn("ARM64", result.stdout)

    def test_linux_keeps_its_unsupported_report(self) -> None:
        result = run_host_check("Linux", "x86_64")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Linux is not a supported host", result.stdout)
        self.assertIn("No Linux package commands were run", result.stdout)

    def test_unknown_host_is_unsupported(self) -> None:
        result = run_host_check("FreeBSD", "x86_64")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unsupported", result.stdout)


class WindowsPathTests(unittest.TestCase):
    def test_backslashes_and_drive_case_are_canonicalised(self) -> None:
        self.assertEqual(setup_platform.win_path(r"c:\Users\Owner\x"), "C:/Users/Owner/x")

    def test_already_canonical_paths_are_unchanged(self) -> None:
        self.assertEqual(setup_platform.win_path("C:/Users/Owner/x"), "C:/Users/Owner/x")

    def test_apostrophe_in_path_is_preserved(self) -> None:
        self.assertEqual(setup_platform.win_path("C:/Users/Owner'"), "C:/Users/Owner'")

    def test_drive_root(self) -> None:
        self.assertEqual(setup_platform.win_path("C:\\"), "C:/")

    def test_non_absolute_and_non_drive_paths_are_refused(self) -> None:
        for raw in (r"video-editor\venv", "C:relative", r"\\server\share\x", "/Users/owner"):
            with self.subTest(raw=raw), self.assertRaises(SystemExit):
                setup_platform.win_path(raw)


class WindowsConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = setup_platform.build_config(WINDOWS_ARGS)

    def test_config_matches_the_contract_exactly(self) -> None:
        runtime = "C:/Users/Owner/video-editor/runtime-1.1.0-20261124-101500"
        self.assertEqual(self.config, {
            "configVersion": 1,
            "pluginVersion": "1.1.0",
            "runtimeVersion": "1.1.0",
            "python": "C:/Users/Owner/video-editor/venv/Scripts/python.exe",
            "remotionDir": runtime,
            "remotionBin": f"{runtime}/node_modules/@remotion/cli/remotion-cli.js",
            "musicLibraryIndex": "C:/Users/Owner/video-editor/music-library/library-index.json",
            "ffmpeg": "C:/Program Files/ffmpeg/bin/ffmpeg.exe",
            "ffprobe": "C:/Program Files/ffmpeg/bin/ffprobe.exe",
            "node": "C:/Program Files/nodejs/node.exe",
        })

    def test_windows_venv_interpreter_lives_in_scripts(self) -> None:
        self.assertTrue(self.config["python"].endswith("/venv/Scripts/python.exe"))

    def test_launcher_is_node_plus_the_cli_js_entry(self) -> None:
        """The npm shim is an sh script on Windows; native Windows cannot run it."""
        self.assertIn("node", self.config)
        self.assertTrue(self.config["remotionBin"].endswith("/remotion-cli.js"))
        self.assertNotIn("node_modules/.bin/remotion", self.config["remotionBin"])

    def test_stored_paths_carry_no_escaping_for_the_producer_to_undo(self) -> None:
        text = json.dumps(self.config)
        self.assertNotIn("\\", text)
        for key, value in self.config.items():
            if isinstance(value, str):
                self.assertNotIn('"', value, key)
                self.assertNotIn("~", value, key)
                self.assertNotIn("$", value, key)

    def test_write_is_atomic_and_leaves_no_temporary_behind(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / ".video-editor.json"
            target.write_text('{"configVersion": 1, "stale": true}\n', encoding="utf-8")
            written = setup_platform.write_config(self.config, str(target))
            self.assertEqual(Path(written), target)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), self.config)
            self.assertEqual([p.name for p in Path(directory).iterdir()], [target.name])

    def test_unserialisable_config_leaves_the_old_config_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / ".video-editor.json"
            target.write_text('{"configVersion": 1, "live": true}\n', encoding="utf-8")
            with self.assertRaises(TypeError):
                setup_platform.write_config({"python": object()}, str(target))
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")),
                             {"configVersion": 1, "live": True})
            self.assertEqual([p.name for p in Path(directory).iterdir()], [target.name])


class SetupDocTests(unittest.TestCase):
    """Check that the setup command invokes the config writer correctly."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = SETUP_DOC.read_text(encoding="utf-8")

    def test_documented_flags_match_the_helper_parser(self) -> None:
        joined = self.doc.replace("\\\n", " ")
        calls = [line for line in joined.splitlines() if "setup_platform.py" in line
                 and not line.lstrip().startswith(("-", "#", "`--"))]
        self.assertTrue(calls, "video-setup.md never invokes setup_platform.py")
        parser = setup_platform.build_parser()
        known = {option for action in parser._actions for option in action.option_strings}
        required = {action.option_strings[0] for action in parser._actions
                    if action.option_strings and action.required}
        for call in calls:
            flags = {token.split("=")[0] for token in
                     call.split("setup_platform.py", 1)[1].split() if token.startswith("--")}
            self.assertLessEqual(flags, known, f"unknown flag in: {call.strip()}")
            self.assertLessEqual(required, flags, f"missing required flag in: {call.strip()}")


if __name__ == "__main__":
    unittest.main()
