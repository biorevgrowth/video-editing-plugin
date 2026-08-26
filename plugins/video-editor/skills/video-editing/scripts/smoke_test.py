#!/usr/bin/env python3
"""End-to-end smoke test using a local Remotion FFmpeg installation."""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

import video_project


def run(command: list[str], cwd: Path) -> None:
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(command)}\n{completed.stderr or completed.stdout}"
        )


def write_png(path: Path, red: int, green: int, blue: int) -> None:
    width, height = 320, 240
    row = bytes([0]) + bytes([red, green, blue]) * width
    raw = row * height

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def create_source(
    remotion: Path,
    cwd: Path,
    output: Path,
    frequency: int,
    color: tuple[int, int, int],
) -> None:
    frame = output.with_suffix(".png")
    write_png(frame, *color)
    run(
        [
            str(remotion),
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-framerate",
            "24",
            "-i",
            str(frame),
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={frequency}:sample_rate=48000:duration=2",
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(output),
        ],
        cwd,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--tool-root",
        required=True,
        help="Remotion project with node_modules/.bin/remotion",
    )
    args = parser.parse_args()
    tool_root = Path(args.tool_root).expanduser().resolve()
    remotion = tool_root / "node_modules" / ".bin" / "remotion"
    if not remotion.is_file():
        raise RuntimeError(f"Local Remotion CLI not found: {remotion}")

    with tempfile.TemporaryDirectory(prefix="video-editing-smoke-") as temporary:
        project = Path(temporary) / "project"
        result = video_project.main(
            [
                "init",
                str(project),
                "--client",
                "fixture-client",
                "--title",
                "Video editing smoke test",
                "--width",
                "320",
                "--height",
                "240",
                "--fps",
                "24",
            ]
        )
        if result != 0:
            raise RuntimeError("Project initialization failed")

        source_a = project / "source" / "take-a.mp4"
        source_b = project / "source" / "take-b.mp4"
        create_source(remotion, tool_root, source_a, 440, (32, 64, 160))
        create_source(remotion, tool_root, source_b, 660, (160, 64, 32))

        edl_path = project / "edit" / "final-edit.json"
        edl = json.loads(edl_path.read_text(encoding="utf-8"))
        edl["scenes"] = [
            {
                "id": "intro",
                "title": "Intro",
                "candidateTakes": ["take-a.mp4", "take-b.mp4"],
                "selectionRationale": "Take A supplies the first clean test segment.",
                "clips": [
                    {
                        "source": "take-a.mp4",
                        "start": 0.2,
                        "end": 1.0,
                        "reason": "Selects a stable section after the generated start.",
                    }
                ],
            },
            {
                "id": "close",
                "title": "Close",
                "candidateTakes": ["take-a.mp4", "take-b.mp4"],
                "selectionRationale": "Take B supplies a distinct second audio segment.",
                "clips": [
                    {
                        "source": "take-b.mp4",
                        "start": 0.1,
                        "end": 1.1,
                        "reason": "Selects a stable section with a different test tone.",
                    }
                ],
            },
        ]
        edl_path.write_text(json.dumps(edl, indent=2) + "\n", encoding="utf-8")

        common = ["--tool-root", str(tool_root)]
        commands = [
            ["inventory", str(project), *common],
            ["validate", str(edl_path), *common],
            ["render", str(edl_path), *common],
            ["verify", str(edl_path), *common],
            [
                "review-frames",
                str(edl_path),
                "--interval",
                "0.6",
                "--max-frames",
                "12",
                *common,
            ],
        ]
        for command in commands:
            result = video_project.main(command)
            if result != 0:
                raise RuntimeError(f"Smoke stage failed: {command[0]}")

        rough_cut = project / "renders" / "rough" / "rough-cut.mp4"
        report = project / "renders" / "reports" / "rough-cut-verification.json"
        frames = project / "renders" / "review" / "rough-cut-frames" / "review-frames.json"
        assert rough_cut.is_file() and rough_cut.stat().st_size > 0
        assert json.loads(report.read_text(encoding="utf-8"))["passed"] is True
        assert len(json.loads(frames.read_text(encoding="utf-8"))["frames"]) >= 4
        print(json.dumps({"passed": True, "roughCutBytes": rough_cut.stat().st_size}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
