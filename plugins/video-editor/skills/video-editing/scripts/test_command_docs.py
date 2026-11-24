"""Contract tests: the documented helper invocations must match real CLI signatures.

The 1.0.3 release shipped `video_project.py validate {project-dir}` in
commands/video-produce.md while the subcommand takes an EDL path, so every
documented call raised IsADirectoryError. The helper unit tests all passed,
because nothing asserted that the docs and the parsers agree. These tests close
that gap: they parse the invocations out of the command markdown and check each
positional argument name against the argparse definition.
"""
from __future__ import annotations

import json
import re
import unittest
from importlib.util import find_spec
from pathlib import Path

import video_project

SCRIPTS = Path(__file__).resolve().parent
COMMANDS = SCRIPTS.parents[2] / "commands"
REFERENCES = SCRIPTS.parent / "references"

# Positional argparse dest -> the token shape the docs must use for it.
EXPECTED_SHAPE = {
    "project_dir": "{project-dir}",
    "edl": "{project-dir}/edit/final-edit.json",
}


def documented_calls(name: str) -> list[tuple[str, str, list[str]]]:
    """Yield (command_file, subcommand, positional_args) for video_project.py calls.

    Shell quotes are stripped before anything is compared: the documented
    invocations quote every path so that a directory with a space in it (the
    normal case on Windows, `C:/Users/Owner Name/...`) reaches the helper as
    one argument, and a quoted `"$S/video_project.py"` leaves its closing quote
    at the head of the tail.
    """
    out: list[tuple[str, str, list[str]]] = []
    for md in sorted(COMMANDS.glob("*.md")):
        for line in md.read_text(encoding="utf-8").splitlines():
            if f"$S/{name}" not in line:
                continue
            tail = line.split(f"$S/{name}", 1)[1].split("#", 1)[0].strip()
            tokens: list[str] = []
            for raw in tail.split():
                token = raw.strip("\"'")
                if not token or token.startswith("-") or token == "\\":
                    continue
                tokens.append(token)
            if not tokens:
                continue
            out.append((md.name, tokens[0], tokens[1:]))
    return out


class VideoProjectDocContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = video_project.build_parser()
        # subcommand -> ordered positional dests
        self.positionals: dict[str, list[str]] = {}
        for action in self.parser._actions:
            if not hasattr(action, "choices") or not isinstance(action.choices, dict):
                continue
            for sub, subparser in action.choices.items():
                self.positionals[sub] = [
                    a.dest for a in subparser._actions
                    if not a.option_strings and a.dest != "help"
                ]

    def test_documented_subcommands_exist(self) -> None:
        for md, sub, _ in documented_calls("video_project.py"):
            self.assertIn(sub, self.positionals, f"{md} documents unknown subcommand {sub!r}")

    def test_documented_positional_shapes_match_parser(self) -> None:
        calls = documented_calls("video_project.py")
        self.assertTrue(calls, "no documented video_project.py calls found")
        for md, sub, args in calls:
            dests = self.positionals.get(sub, [])
            self.assertGreaterEqual(
                len(args), len(dests),
                f"{md}: `{sub}` documented with {len(args)} positionals, parser needs {len(dests)} {dests}",
            )
            for dest, token in zip(dests, args):
                want = EXPECTED_SHAPE.get(dest)
                if want is None:
                    continue
                self.assertEqual(
                    token, want,
                    f"{md}: `{sub}` positional {dest!r} documented as {token!r}, expected {want!r}",
                )

    def test_edl_subcommands_never_take_a_bare_project_dir(self) -> None:
        """The exact 1.0.3 regression: an EDL positional given a directory."""
        for md, sub, args in documented_calls("video_project.py"):
            if self.positionals.get(sub, [None])[:1] != ["edl"]:
                continue
            self.assertTrue(
                args and args[0].endswith("final-edit.json"),
                f"{md}: `{sub}` takes an EDL path but is documented as {args[0]!r}; "
                "passing a directory raises IsADirectoryError",
            )


@unittest.skipUnless(find_spec("jsonschema"), "jsonschema not importable")
class EditSchemaDocTests(unittest.TestCase):
    def test_edit_and_cutaway_examples_match_schema(self) -> None:
        from jsonschema import Draft202012Validator

        contract = (REFERENCES / "edl-contract.md").read_text(encoding="utf-8")
        edit, cutaways = [
            json.loads(example)
            for example in re.findall(r"```json\s+(.*?)```", contract, flags=re.DOTALL)
        ]
        schema = json.loads((REFERENCES / "final-edit.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        validator.validate(edit)
        validator.validate({**edit, **cutaways})


if __name__ == "__main__":
    unittest.main()
