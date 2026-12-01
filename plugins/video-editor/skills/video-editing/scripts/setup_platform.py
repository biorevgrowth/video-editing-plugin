#!/usr/bin/env python3
"""Write the Windows runtime config with paths usable by Git Bash and native tools."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import PureWindowsPath

REMOTION_CLI = "node_modules/@remotion/cli/remotion-cli.js"


def win_path(raw: str) -> str:
    """Canonical ``C:/...`` spelling of an absolute Windows path."""
    path = PureWindowsPath(raw)
    if len(path.drive) != 2 or path.drive[1] != ":" or not path.is_absolute():
        raise SystemExit(f"setup_platform: not an absolute drive-letter path: {raw!r}")
    return path.drive.upper() + path.as_posix()[2:]


def build_config(args: argparse.Namespace) -> dict:
    """The exact object setup writes on Windows."""
    home = win_path(args.home)
    runtime = win_path(args.remotion_dir)
    return {
        "configVersion": 1,
        "pluginVersion": args.plugin_version,
        "runtimeVersion": args.plugin_version,
        "python": f"{home}/video-editor/venv/Scripts/python.exe",
        "remotionDir": runtime,
        "remotionBin": f"{runtime}/{REMOTION_CLI}",
        "musicLibraryIndex": win_path(args.music_library_index),
        "ffmpeg": win_path(args.ffmpeg),
        "ffprobe": win_path(args.ffprobe),
        "node": win_path(args.node),
    }


def write_config(config: dict, out: str) -> str:
    """Write beside the target, re-read it, then rename. The rename is the cutover."""
    target = os.path.abspath(os.path.expanduser(out))
    handle, temporary = tempfile.mkstemp(
        dir=os.path.dirname(target) or ".", prefix=".video-editor.", suffix=".json.tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(config, stream, indent=2)
            stream.write("\n")
        with open(temporary, encoding="utf-8") as stream:
            json.load(stream)
        os.replace(temporary, target)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("plugin-version", "home", "remotion-dir", "music-library-index",
                 "ffmpeg", "ffprobe", "node"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--out", default="~/.video-editor.json")
    parser.add_argument("--print-only", action="store_true",
                        help="print the config and write nothing")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = build_config(args)
    if args.print_only:
        print(json.dumps(config, indent=2))
        return 0
    for key in ("node", "remotionBin", "python", "ffmpeg", "ffprobe"):
        if not os.path.isfile(config[key]):
            raise SystemExit(f"setup_platform: {key} is not a file: {config[key]}")
    print(write_config(config, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
