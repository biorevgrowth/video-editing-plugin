#!/usr/bin/env python3
"""Deterministic helpers for transcript-first Claude video editing.

The script keeps editorial decisions in final-edit.json and uses subprocess
argument arrays (never a shell) for ffmpeg and ffprobe.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable, Sequence


SCHEMA_VERSION = "1.0"
MEDIA_EXTENSIONS = {
    ".3gp",
    ".avi",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".mts",
    ".mxf",
    ".webm",
}
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
HEX_COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
FIT_MODES = {"contain", "cover", "stretch"}
VIDEO_CODECS = {"libx264"}
AUDIO_CODECS = {"aac", "libfdk_aac"}
PRESETS = {
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
}


class VideoProjectError(RuntimeError):
    """Raised for actionable project, validation, or media-tool failures."""


@dataclass(frozen=True)
class ToolCommands:
    ffmpeg: tuple[str, ...]
    ffprobe: tuple[str, ...]
    cwd: Path


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise VideoProjectError(f"JSON file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise VideoProjectError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise VideoProjectError(f"Top-level JSON value must be an object: {path}")
    return value


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "video-project"


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def is_even_positive_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0 and value % 2 == 0


def path_is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def project_root_for_edl(edl_path: Path) -> Path:
    parent = edl_path.resolve().parent
    return parent.parent if parent.name == "edit" else parent


def resolve_project_path(project_root: Path, relative: Any, label: str) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise VideoProjectError(f"{label} must be a non-empty relative path")
    candidate = Path(relative)
    if candidate.is_absolute():
        raise VideoProjectError(f"{label} must be relative: {relative}")
    resolved = (project_root / candidate).resolve()
    if not path_is_within(resolved, project_root.resolve()):
        raise VideoProjectError(f"{label} escapes the project root: {relative}")
    return resolved


def resolve_source_path(source_root: Path, relative: Any, label: str) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise VideoProjectError(f"{label} must be a non-empty relative path")
    candidate = Path(relative)
    if candidate.is_absolute():
        raise VideoProjectError(f"{label} must be relative: {relative}")
    resolved = (source_root / candidate).resolve()
    if not path_is_within(resolved, source_root.resolve()):
        raise VideoProjectError(f"{label} escapes sourceRoot: {relative}")
    return resolved


def parse_command(value: str, label: str) -> tuple[str, ...]:
    parts = tuple(shlex.split(value))
    if not parts:
        raise VideoProjectError(f"{label} command cannot be empty")
    return parts


def find_local_remotion(tool_root: Path) -> Path | None:
    candidate = tool_root / "node_modules" / ".bin" / "remotion"
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return candidate.resolve()
    return None


def resolve_tool_command(
    explicit: str | None,
    tool_name: str,
    tool_root: Path,
) -> tuple[str, ...]:
    if explicit:
        return parse_command(explicit, tool_name)

    binary = shutil.which(tool_name)
    if binary:
        return (binary,)

    remotion = find_local_remotion(tool_root)
    if remotion:
        return (str(remotion), tool_name)

    raise VideoProjectError(
        f"Could not find {tool_name}. Install FFmpeg or pass --tool-root pointing to "
        "a project with a local Remotion installation."
    )


def load_tools(args: argparse.Namespace, need_ffmpeg: bool = True) -> ToolCommands:
    tool_root = Path(args.tool_root or os.getcwd()).expanduser().resolve()
    if not tool_root.is_dir():
        raise VideoProjectError(f"Tool root is not a directory: {tool_root}")

    ffprobe = resolve_tool_command(args.ffprobe_cmd, "ffprobe", tool_root)
    ffmpeg = (
        resolve_tool_command(args.ffmpeg_cmd, "ffmpeg", tool_root)
        if need_ffmpeg
        else tuple()
    )
    return ToolCommands(ffmpeg=ffmpeg, ffprobe=ffprobe, cwd=tool_root)


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    capture: bool = True,
    dry_run: bool = False,
) -> subprocess.CompletedProcess[str] | None:
    printable = shlex.join(str(part) for part in command)
    if dry_run:
        print(printable)
        return None
    completed = subprocess.run(
        [str(part) for part in command],
        cwd=str(cwd),
        check=False,
        text=True,
        capture_output=capture,
    )
    if completed.returncode != 0:
        stderr = (completed.stderr or "").strip()
        stdout = (completed.stdout or "").strip()
        detail = stderr or stdout or "no diagnostic output"
        raise VideoProjectError(f"Command failed ({completed.returncode}): {printable}\n{detail}")
    return completed


def parse_rate(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None


def probe_media(path: Path, tools: ToolCommands) -> dict[str, Any]:
    command = [
        *tools.ffprobe,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(path),
    ]
    completed = run_command(command, cwd=tools.cwd)
    assert completed is not None
    try:
        raw = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise VideoProjectError(f"ffprobe returned invalid JSON for {path}") from exc

    streams = raw.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    duration_value = raw.get("format", {}).get("duration")
    try:
        duration = float(duration_value) if duration_value is not None else None
    except (TypeError, ValueError):
        duration = None

    if duration is None and video is not None:
        try:
            duration = float(video.get("duration"))
        except (TypeError, ValueError):
            duration = None

    rotation = 0
    if video:
        tags = video.get("tags", {}) or {}
        side_data = video.get("side_data_list", []) or []
        try:
            rotation = int(tags.get("rotate", 0))
        except (TypeError, ValueError):
            rotation = 0
        for entry in side_data:
            if "rotation" in entry:
                try:
                    rotation = int(entry["rotation"])
                except (TypeError, ValueError):
                    pass

    return {
        "path": str(path),
        "sizeBytes": path.stat().st_size,
        "durationSeconds": duration,
        "formatName": raw.get("format", {}).get("format_name"),
        "video": None
        if video is None
        else {
            "codec": video.get("codec_name"),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": parse_rate(video.get("avg_frame_rate"))
            or parse_rate(video.get("r_frame_rate")),
            "nominalFps": parse_rate(video.get("r_frame_rate")),
            "pixelFormat": video.get("pix_fmt"),
            "sampleAspectRatio": video.get("sample_aspect_ratio"),
            "rotation": rotation,
        },
        "audio": None
        if audio is None
        else {
            "codec": audio.get("codec_name"),
            "sampleRate": int(audio["sample_rate"]) if str(audio.get("sample_rate", "")).isdigit() else None,
            "channels": audio.get("channels"),
            "channelLayout": audio.get("channel_layout"),
        },
    }


def available_ffmpeg_filters(tools: ToolCommands) -> set[str]:
    completed = run_command([*tools.ffmpeg, "-hide_banner", "-filters"], cwd=tools.cwd)
    assert completed is not None
    filters: set[str] = set()
    for line in f"{completed.stdout}\n{completed.stderr}".splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"[.A-Z]{3}", parts[0]):
            filters.add(parts[1])
    return filters


def add_error(report: dict[str, Any], message: str) -> None:
    report["errors"].append(message)


def add_warning(report: dict[str, Any], message: str) -> None:
    report["warnings"].append(message)


def validate_edl(
    data: dict[str, Any],
    edl_path: Path,
    *,
    probe_sources: bool,
    tools: ToolCommands | None,
) -> dict[str, Any]:
    project_root = project_root_for_edl(edl_path)
    report: dict[str, Any] = {
        "valid": False,
        "edl": str(edl_path.resolve()),
        "projectRoot": str(project_root),
        "errors": [],
        "warnings": [],
        "expectedDurationSeconds": 0.0,
        "clipCount": 0,
        "sourceProbes": {},
    }

    if data.get("schemaVersion") != SCHEMA_VERSION:
        add_error(report, f"schemaVersion must be {SCHEMA_VERSION!r}")

    project = data.get("project")
    if not isinstance(project, dict):
        add_error(report, "project must be an object")
    else:
        for key in ("id", "title", "client", "purpose"):
            if not isinstance(project.get(key), str) or not project[key].strip():
                add_error(report, f"project.{key} must be a non-empty string")
        project_id = project.get("id")
        if isinstance(project_id, str) and not ID_PATTERN.fullmatch(project_id):
            add_error(report, "project.id must use lowercase letters, numbers, and hyphens")

    try:
        source_root = resolve_project_path(project_root, data.get("sourceRoot"), "sourceRoot")
    except VideoProjectError as exc:
        add_error(report, str(exc))
        source_root = project_root / "source"

    output = data.get("output")
    if not isinstance(output, dict):
        add_error(report, "output must be an object")
        output = {}

    width = output.get("width")
    height = output.get("height")
    fps = output.get("fps")
    if not is_even_positive_integer(width):
        add_error(report, "output.width must be a positive even integer")
    if not is_even_positive_integer(height):
        add_error(report, "output.height must be a positive even integer")
    if not is_number(fps) or float(fps) <= 0:
        add_error(report, "output.fps must be a positive number")
    if output.get("fit") not in FIT_MODES:
        add_error(report, f"output.fit must be one of {sorted(FIT_MODES)}")
    if not isinstance(output.get("background"), str) or not HEX_COLOR_PATTERN.fullmatch(output["background"]):
        add_error(report, "output.background must be a six-digit hex color")
    if output.get("videoCodec") not in VIDEO_CODECS:
        add_error(report, f"output.videoCodec must be one of {sorted(VIDEO_CODECS)} for rough cuts")
    if output.get("audioCodec") not in AUDIO_CODECS:
        add_error(report, f"output.audioCodec must be one of {sorted(AUDIO_CODECS)}")
    if output.get("pixelFormat") != "yuv420p":
        add_error(report, "output.pixelFormat must be 'yuv420p' for the rough-cut contract")
    if not isinstance(output.get("sampleRate"), int) or output["sampleRate"] <= 0:
        add_error(report, "output.sampleRate must be a positive integer")
    if output.get("channels") not in {1, 2}:
        add_error(report, "output.channels must be 1 or 2")
    if not isinstance(output.get("crf"), int) or not 0 <= output["crf"] <= 51:
        add_error(report, "output.crf must be an integer from 0 to 51")
    if output.get("preset") not in PRESETS:
        add_error(report, f"output.preset must be one of {sorted(PRESETS)}")
    try:
        rough_cut = resolve_project_path(project_root, output.get("roughCut"), "output.roughCut")
        if path_is_within(rough_cut, source_root):
            add_error(report, "output.roughCut cannot be inside sourceRoot")
    except VideoProjectError as exc:
        add_error(report, str(exc))

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        add_error(report, "scenes must be a non-empty array")
        scenes = []

    scene_ids: set[str] = set()
    probed: dict[str, dict[str, Any]] = {}
    expected_duration = 0.0
    clip_count = 0

    for scene_index, scene in enumerate(scenes):
        scene_label = f"scenes[{scene_index}]"
        if not isinstance(scene, dict):
            add_error(report, f"{scene_label} must be an object")
            continue
        scene_id = scene.get("id")
        if not isinstance(scene_id, str) or not ID_PATTERN.fullmatch(scene_id):
            add_error(report, f"{scene_label}.id must use lowercase letters, numbers, and hyphens")
        elif scene_id in scene_ids:
            add_error(report, f"Duplicate scene id: {scene_id}")
        else:
            scene_ids.add(scene_id)
        if not isinstance(scene.get("title"), str) or not scene["title"].strip():
            add_error(report, f"{scene_label}.title must be a non-empty string")
        candidates = scene.get("candidateTakes")
        if not isinstance(candidates, list) or not candidates:
            add_error(report, f"{scene_label}.candidateTakes must be a non-empty array")
        elif not all(isinstance(candidate, str) and candidate.strip() for candidate in candidates):
            add_error(report, f"{scene_label}.candidateTakes entries must be non-empty strings")
        rationale = scene.get("selectionRationale")
        if not isinstance(rationale, str) or len(rationale.strip()) < 12:
            add_error(report, f"{scene_label}.selectionRationale must explain the selection")

        clips = scene.get("clips")
        if not isinstance(clips, list) or not clips:
            add_error(report, f"{scene_label}.clips must be a non-empty array")
            continue

        for clip_index, clip in enumerate(clips):
            clip_label = f"{scene_label}.clips[{clip_index}]"
            if not isinstance(clip, dict):
                add_error(report, f"{clip_label} must be an object")
                continue
            source = clip.get("source")
            try:
                source_path = resolve_source_path(source_root, source, f"{clip_label}.source")
            except VideoProjectError as exc:
                add_error(report, str(exc))
                continue
            if not source_path.is_file():
                add_error(report, f"{clip_label}.source does not exist: {source_path}")
            reason = clip.get("reason")
            if not isinstance(reason, str) or len(reason.strip()) < 12:
                add_error(report, f"{clip_label}.reason must explain the cut")
            start = clip.get("start")
            end = clip.get("end")
            if not is_number(start) or float(start) < 0:
                add_error(report, f"{clip_label}.start must be a non-negative number")
                continue
            if not is_number(end) or float(end) <= float(start):
                add_error(report, f"{clip_label}.end must be greater than start")
                continue
            gain = clip.get("audioGainDb", 0)
            if not is_number(gain) or not -30 <= float(gain) <= 30:
                add_error(report, f"{clip_label}.audioGainDb must be between -30 and 30")

            duration = float(end) - float(start)
            expected_duration += duration
            clip_count += 1

            source_key = str(source)
            if probe_sources and source_path.is_file():
                if tools is None:
                    add_error(report, "Source probing requested without ffprobe tools")
                elif source_key not in probed:
                    try:
                        probed[source_key] = probe_media(source_path, tools)
                    except VideoProjectError as exc:
                        add_error(report, f"Could not probe {source_key}: {exc}")
                media = probed.get(source_key)
                if media:
                    if media.get("video") is None:
                        add_error(report, f"Source has no video stream: {source_key}")
                    media_duration = media.get("durationSeconds")
                    if is_number(media_duration) and float(end) > float(media_duration) + 0.05:
                        add_error(
                            report,
                            f"{clip_label}.end ({float(end):.3f}) exceeds source duration "
                            f"({float(media_duration):.3f})",
                        )
                    if media.get("audio") is None:
                        add_warning(report, f"Source has no audio; silence will be inserted: {source_key}")

    graphics = data.get("graphics", {})
    if not isinstance(graphics, dict):
        add_error(report, "graphics must be an object when provided")
        graphics = {}
    timing = graphics.get("timing", {})
    if timing and not isinstance(timing, dict):
        add_error(report, "graphics.timing must be an object")
    elif isinstance(timing, dict):
        for key, value in timing.items():
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                add_error(report, f"graphics.timing.{key} must be a non-negative integer")

    cues = graphics.get("cues", [])
    if not isinstance(cues, list):
        add_error(report, "graphics.cues must be an array")
        cues = []
    cue_ids: set[str] = set()
    for cue_index, cue in enumerate(cues):
        cue_label = f"graphics.cues[{cue_index}]"
        if not isinstance(cue, dict):
            add_error(report, f"{cue_label} must be an object")
            continue
        cue_id = cue.get("id")
        if not isinstance(cue_id, str) or not ID_PATTERN.fullmatch(cue_id):
            add_error(report, f"{cue_label}.id must use lowercase letters, numbers, and hyphens")
        elif cue_id in cue_ids:
            add_error(report, f"Duplicate cue id: {cue_id}")
        else:
            cue_ids.add(cue_id)
        if not isinstance(cue.get("component"), str) or not cue["component"].strip():
            add_error(report, f"{cue_label}.component must be a non-empty string")
        at = cue.get("at")
        duration = cue.get("duration")
        if not is_number(at) or float(at) < 0:
            add_error(report, f"{cue_label}.at must be a non-negative number")
            continue
        if not is_number(duration) or float(duration) <= 0:
            add_error(report, f"{cue_label}.duration must be positive")
            continue
        if float(at) + float(duration) > expected_duration + 0.05:
            add_error(report, f"{cue_label} ends after the expected picture duration")
        if "props" in cue and not isinstance(cue["props"], dict):
            add_error(report, f"{cue_label}.props must be an object")

    report["expectedDurationSeconds"] = round(expected_duration, 6)
    report["clipCount"] = clip_count
    report["sourceProbes"] = probed
    report["valid"] = not report["errors"]
    return report


def print_report(report: dict[str, Any]) -> None:
    print(json.dumps(report, indent=2, ensure_ascii=False))


def add_tool_arguments(parser: argparse.ArgumentParser, *, include_ffmpeg: bool) -> None:
    if include_ffmpeg:
        parser.add_argument(
            "--ffmpeg-cmd",
            help="Explicit FFmpeg command, parsed without a shell (example: 'npx remotion ffmpeg')",
        )
    else:
        parser.set_defaults(ffmpeg_cmd=None)
    parser.add_argument(
        "--ffprobe-cmd",
        help="Explicit FFprobe command, parsed without a shell (example: 'npx remotion ffprobe')",
    )
    parser.add_argument(
        "--tool-root",
        help="Directory containing node_modules/.bin/remotion when system FFmpeg is unavailable",
    )


def command_init(args: argparse.Namespace) -> int:
    if not args.client.strip():
        raise VideoProjectError("--client cannot be empty")
    if not args.title.strip():
        raise VideoProjectError("--title cannot be empty")
    if not is_even_positive_integer(args.width) or not is_even_positive_integer(args.height):
        raise VideoProjectError("--width and --height must be positive even integers")
    if not is_number(args.fps) or args.fps <= 0:
        raise VideoProjectError("--fps must be positive")
    project_root = Path(args.project_dir).expanduser().resolve()
    project_root.mkdir(parents=True, exist_ok=True)
    directories = [
        "source",
        "script",
        "work/transcripts/raw",
        "work/transcripts/normalized",
        "work/cuts",
        "work/grade-previews",
        "work/analysis",
        "edit",
        "grade/luts",
        "graphics/brand",
        "graphics/assets",
        "graphics/remotion",
        "renders/rough",
        "renders/review",
        "renders/final",
        "renders/reports",
    ]
    for directory in directories:
        (project_root / directory).mkdir(parents=True, exist_ok=True)

    project_path = project_root / "project.json"
    edl_path = project_root / "edit" / "final-edit.json"
    if not args.force and (project_path.exists() or edl_path.exists()):
        raise VideoProjectError(
            "Project artifacts already exist. Use --force only when replacing the generated scaffold is intentional."
        )

    project_id = args.project_id or slugify(args.title)
    if not ID_PATTERN.fullmatch(project_id):
        raise VideoProjectError("--project-id must use lowercase letters, numbers, and hyphens")
    project = {
        "schemaVersion": SCHEMA_VERSION,
        "id": project_id,
        "title": args.title,
        "client": args.client,
        "purpose": args.purpose,
        "privacy": {
            "classification": args.privacy,
            "externalTranscriptionAuthorized": False,
        },
        "placements": [],
        "createdAt": utc_now(),
    }
    edl = {
        "schemaVersion": SCHEMA_VERSION,
        "project": {
            "id": project_id,
            "title": args.title,
            "client": args.client,
            "purpose": args.purpose,
        },
        "sourceRoot": "source",
        "output": {
            "width": args.width,
            "height": args.height,
            "fps": args.fps,
            "roughCut": "renders/rough/rough-cut.mp4",
            "fit": args.fit,
            "background": "#000000",
            "videoCodec": "libx264",
            "audioCodec": "aac",
            "pixelFormat": "yuv420p",
            "sampleRate": 48000,
            "channels": 2,
            "crf": 18,
            "preset": "medium",
        },
        "scenes": [],
        "graphics": {
            "timing": {
                "revealFrames": 13,
                "staggerFrames": 4,
                "overlayInFrames": 10,
                "overlayOutFrames": 8,
                "emphasisDelayFrames": 3,
            },
            "cues": [],
        },
    }
    write_json(project_path, project)
    write_json(edl_path, edl)
    print(json.dumps({"project": str(project_path), "edl": str(edl_path)}, indent=2))
    return 0


def command_inventory(args: argparse.Namespace) -> int:
    project_root = Path(args.project_dir).expanduser().resolve()
    source_root = (project_root / "source").resolve()
    if not source_root.is_dir():
        raise VideoProjectError(f"Source directory does not exist: {source_root}")
    tools = load_tools(args, need_ffmpeg=False)
    media_files = sorted(
        path
        for path in source_root.rglob("*")
        if path.is_file() and path.suffix.lower() in MEDIA_EXTENSIONS
    )
    entries: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for path in media_files:
        relative = path.relative_to(source_root).as_posix()
        try:
            metadata = probe_media(path, tools)
            metadata["source"] = relative
            metadata.pop("path", None)
            entries.append(metadata)
        except VideoProjectError as exc:
            failures.append({"source": relative, "error": str(exc)})
    result = {
        "schemaVersion": SCHEMA_VERSION,
        "createdAt": utc_now(),
        "sourceRoot": "source",
        "count": len(entries),
        "sources": entries,
        "failures": failures,
    }
    output_path = (
        resolve_project_path(project_root, args.output, "inventory output")
        if args.output
        else project_root / "work" / "inventory.json"
    )
    write_json(output_path, result)
    print(json.dumps({"inventory": str(output_path), "count": len(entries), "failures": len(failures)}, indent=2))
    return 2 if failures else 0


def command_validate(args: argparse.Namespace) -> int:
    edl_path = Path(args.edl).expanduser().resolve()
    data = read_json(edl_path)
    tools = None if args.no_probe else load_tools(args, need_ffmpeg=False)
    report = validate_edl(data, edl_path, probe_sources=not args.no_probe, tools=tools)
    print_report(report)
    return 0 if report["valid"] else 2


def flatten_clips(data: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    flattened: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for scene in data["scenes"]:
        for clip in scene["clips"]:
            flattened.append((scene, clip))
    return flattened


def ffconcat_quote(path: Path) -> str:
    escaped = str(path).replace("'", "'\\''")
    return f"file '{escaped}'"


def video_filter_for(
    source_probe: dict[str, Any],
    width: int,
    height: int,
    fit: str,
    background: str,
) -> str | None:
    video = source_probe.get("video") or {}
    source_width = video.get("width")
    source_height = video.get("height")
    rotation = abs(int(video.get("rotation") or 0)) % 180
    if rotation == 90:
        source_width, source_height = source_height, source_width
    if source_width == width and source_height == height:
        return None
    if fit == "stretch":
        return f"scale={width}:{height}"
    if fit == "cover":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}"
        )
    color = background.removeprefix("#")
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x{color}"
    )


def required_video_filters(video_filter: str | None) -> set[str]:
    if not video_filter:
        return set()
    required = {"scale"}
    if "pad=" in video_filter:
        required.add("pad")
    if "crop=" in video_filter:
        required.add("crop")
    return required


def build_segment_command(
    tools: ToolCommands,
    source_path: Path,
    segment_path: Path,
    clip: dict[str, Any],
    output: dict[str, Any],
    source_probe: dict[str, Any],
    supported_filters: set[str],
) -> list[str]:
    start = float(clip["start"])
    duration = float(clip["end"]) - start
    command = [
        *tools.ffmpeg,
        "-y",
        "-ss",
        f"{start:.6f}",
        "-i",
        str(source_path),
    ]
    has_audio = source_probe.get("audio") is not None
    if not has_audio:
        layout = "mono" if output["channels"] == 1 else "stereo"
        command.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"anullsrc=channel_layout={layout}:sample_rate={output['sampleRate']}",
            ]
        )
    command.extend(["-t", f"{duration:.6f}", "-map", "0:v:0"])
    command.extend(["-map", "0:a:0" if has_audio else "1:a:0"])
    video_filter = video_filter_for(
        source_probe,
        output["width"],
        output["height"],
        output["fit"],
        output["background"],
    )
    if video_filter:
        missing_filters = required_video_filters(video_filter) - supported_filters
        if missing_filters:
            raise VideoProjectError(
                "FFmpeg cannot perform the requested resize because these filters are unavailable: "
                f"{', '.join(sorted(missing_filters))}. Use a full FFmpeg build, keep the rough cut "
                "at source dimensions, or perform placement resizing in Remotion after picture lock."
            )
        command.extend(["-vf", video_filter])
    gain = float(clip.get("audioGainDb", 0))
    command.extend(
        [
            "-af",
            f"volume={gain:.3f}dB,aresample=async=1:first_pts=0",
            "-c:v",
            output["videoCodec"],
            "-preset",
            output["preset"],
            "-crf",
            str(output["crf"]),
            "-pix_fmt",
            output["pixelFormat"],
            "-r",
            str(output["fps"]),
            "-c:a",
            output["audioCodec"],
            "-ar",
            str(output["sampleRate"]),
            "-ac",
            str(output["channels"]),
            "-sn",
            "-dn",
            "-shortest",
            "-movflags",
            "+faststart",
            str(segment_path),
        ]
    )
    return command


def command_render(args: argparse.Namespace) -> int:
    edl_path = Path(args.edl).expanduser().resolve()
    project_root = project_root_for_edl(edl_path)
    data = read_json(edl_path)
    tools = load_tools(args, need_ffmpeg=True)
    report = validate_edl(data, edl_path, probe_sources=True, tools=tools)
    if not report["valid"]:
        print_report(report)
        return 2

    source_root = resolve_project_path(project_root, data["sourceRoot"], "sourceRoot")
    output = data["output"]
    rough_cut = (
        resolve_project_path(project_root, args.output, "render output")
        if args.output
        else resolve_project_path(project_root, output["roughCut"], "output.roughCut")
    )
    segment_dir = project_root / "work" / "cuts"
    concat_path = project_root / "work" / "concat.txt"
    rough_cut.parent.mkdir(parents=True, exist_ok=True)
    segment_dir.mkdir(parents=True, exist_ok=True)

    segment_paths: list[Path] = []
    supported_filters = available_ffmpeg_filters(tools)
    for index, (scene, clip) in enumerate(flatten_clips(data), start=1):
        segment_path = segment_dir / f"{index:03d}-{scene['id']}.mp4"
        segment_paths.append(segment_path)
        source_path = resolve_source_path(source_root, clip["source"], "clip.source")
        command = build_segment_command(
            tools,
            source_path,
            segment_path,
            clip,
            output,
            report["sourceProbes"][clip["source"]],
            supported_filters,
        )
        run_command(command, cwd=tools.cwd, capture=True, dry_run=args.dry_run)

    concat_text = "\n".join(ffconcat_quote(path) for path in segment_paths) + "\n"
    if args.dry_run:
        print(f"# concat list: {concat_path}")
        print(concat_text, end="")
    else:
        concat_path.write_text(concat_text, encoding="utf-8")

    concat_command = [
        *tools.ffmpeg,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_path),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(rough_cut),
    ]
    run_command(concat_command, cwd=tools.cwd, capture=True, dry_run=args.dry_run)
    result = {
        "roughCut": str(rough_cut),
        "segments": [str(path) for path in segment_paths],
        "expectedDurationSeconds": report["expectedDurationSeconds"],
        "dryRun": args.dry_run,
    }
    print(json.dumps(result, indent=2))
    return 0


def resolve_render_path(
    project_root: Path,
    data: dict[str, Any],
    override: str | None,
) -> Path:
    return (
        Path(override).expanduser().resolve()
        if override
        else resolve_project_path(project_root, data["output"]["roughCut"], "output.roughCut")
    )


VFR_WARNING_THRESHOLD = 0.5


def evaluate_fps(
    nominal_fps: object,
    average_fps: object,
    expected_fps: object,
    duration_seconds: object,
) -> tuple[list[str], list[str]]:
    """Compare a render's frame rate against the EDL.

    Neither FFprobe measure is trustworthy alone, so the check passes when *either* one
    matches the expected rate (``r_frame_rate`` also matches as an exact integer
    multiple of it, since it is a tick rate):

    - ``avg_frame_rate`` is frames divided by duration. Concatenating segments leaves it
      slightly under nominal even when the output is genuinely constant frame rate,
      because the muxer pads the tail by one audio frame (1024 samples at 48 kHz is
      0.021333s). Measured on a real 5-clip concat: 29.9388 against a declared 30.
    - ``r_frame_rate`` is a base tick rate, not a declaration of intent. It is exact for
      ordinary encodes but can come back as an integer multiple: the skill's own smoke
      fixture reports 120 for 24 fps output.

    A divergent ``avg_frame_rate`` only warns, so real variable-frame-rate output surfaces
    without failing ordinary concat padding.
    """
    errors: list[str] = []
    warnings: list[str] = []
    tolerance = max(0.02, 0.25 / max(float(duration_seconds or 1), 1))
    expected = float(expected_fps)

    measured = [
        float(value) for value in (nominal_fps, average_fps) if is_number(value)
    ]
    if not measured:
        errors.append(f"fps could not be measured, expected {expected_fps}")
        return errors, warnings

    nominal_ok = False
    if is_number(nominal_fps) and expected > 0:
        nominal = float(nominal_fps)
        multiple = round(nominal / expected)
        nominal_ok = abs(nominal - expected) <= tolerance or (
            multiple >= 2 and abs(nominal - multiple * expected) <= tolerance * multiple
        )
    average_ok = is_number(average_fps) and abs(float(average_fps) - expected) <= tolerance

    if not (nominal_ok or average_ok):
        reported = " / ".join(f"{value:g}" for value in measured)
        errors.append(f"fps is {reported}, expected {expected_fps}")
        return errors, warnings

    if is_number(average_fps) and abs(float(average_fps) - expected) > VFR_WARNING_THRESHOLD:
        warnings.append(
            f"average frame rate is {average_fps} against an expected {expected_fps}; "
            "output may be variable frame rate"
        )
    return errors, warnings


def command_verify(args: argparse.Namespace) -> int:
    edl_path = Path(args.edl).expanduser().resolve()
    project_root = project_root_for_edl(edl_path)
    data = read_json(edl_path)
    tools = load_tools(args, need_ffmpeg=False)
    validation = validate_edl(data, edl_path, probe_sources=True, tools=tools)
    if not validation["valid"]:
        print_report(validation)
        return 2
    video_path = resolve_render_path(project_root, data, args.video)
    if not video_path.is_file():
        raise VideoProjectError(f"Render does not exist: {video_path}")
    media = probe_media(video_path, tools)
    expected = data["output"]
    errors: list[str] = []
    warnings: list[str] = []
    video = media.get("video") or {}
    if video.get("width") != expected["width"]:
        errors.append(f"width is {video.get('width')}, expected {expected['width']}")
    if video.get("height") != expected["height"]:
        errors.append(f"height is {video.get('height')}, expected {expected['height']}")
    fps_errors, fps_warnings = evaluate_fps(
        video.get("nominalFps"),
        video.get("fps"),
        expected["fps"],
        media.get("durationSeconds"),
    )
    errors.extend(fps_errors)
    warnings.extend(fps_warnings)
    if media.get("audio") is None:
        errors.append("output has no audio stream")
    actual_duration = media.get("durationSeconds")
    expected_duration = float(validation["expectedDurationSeconds"])
    tolerance = max(0.25, 2 / float(expected["fps"]))
    if not is_number(actual_duration):
        errors.append("output duration could not be measured")
    elif abs(float(actual_duration) - expected_duration) > tolerance:
        errors.append(
            f"duration is {float(actual_duration):.3f}s, expected {expected_duration:.3f}s "
            f"within {tolerance:.3f}s"
        )
    if media["sizeBytes"] == 0:
        errors.append("output file is empty")
    if video.get("sampleAspectRatio") not in {None, "1:1"}:
        warnings.append(f"sample aspect ratio is {video.get('sampleAspectRatio')}, expected 1:1")

    report = {
        "schemaVersion": SCHEMA_VERSION,
        "createdAt": utc_now(),
        "passed": not errors,
        "render": str(video_path),
        "expected": {
            "width": expected["width"],
            "height": expected["height"],
            "fps": expected["fps"],
            "durationSeconds": expected_duration,
            "audio": True,
        },
        "observed": media,
        "errors": errors,
        "warnings": warnings,
        "note": "Technical verification does not replace editorial, motion, grade, or caption review.",
    }
    output_path = (
        resolve_project_path(project_root, args.output, "verification output")
        if args.output
        else project_root / "renders" / "reports" / "rough-cut-verification.json"
    )
    write_json(output_path, report)
    print_report(report)
    return 0 if report["passed"] else 2


def unique_timestamps(values: Iterable[float], duration: float) -> list[float]:
    bounded = [min(max(value, 0.0), max(duration - 0.001, 0.0)) for value in values]
    return sorted({round(value, 3) for value in bounded})


def command_review_frames(args: argparse.Namespace) -> int:
    if args.boundary_offset < 0:
        raise VideoProjectError("--boundary-offset cannot be negative")
    if args.interval < 0:
        raise VideoProjectError("--interval cannot be negative")
    if args.max_frames < 1:
        raise VideoProjectError("--max-frames must be at least 1")
    edl_path = Path(args.edl).expanduser().resolve()
    project_root = project_root_for_edl(edl_path)
    data = read_json(edl_path)
    tools = load_tools(args, need_ffmpeg=True)
    validation = validate_edl(data, edl_path, probe_sources=True, tools=tools)
    if not validation["valid"]:
        print_report(validation)
        return 2
    video_path = resolve_render_path(project_root, data, args.video)
    if not video_path.is_file():
        raise VideoProjectError(f"Render does not exist: {video_path}")
    duration = float(validation["expectedDurationSeconds"])
    timestamps = [0.25, max(duration - 0.25, 0.0)]
    cursor = 0.0
    clips = flatten_clips(data)
    for _, clip in clips[:-1]:
        cursor += float(clip["end"]) - float(clip["start"])
        timestamps.extend([cursor - args.boundary_offset, cursor + args.boundary_offset])
    if args.interval > 0:
        marker = args.interval
        while marker < duration and len(timestamps) < args.max_frames:
            timestamps.append(marker)
            marker += args.interval
    timestamps = unique_timestamps(timestamps, duration)[: args.max_frames]

    output_dir = (
        resolve_project_path(project_root, args.output_dir, "review frame output")
        if args.output_dir
        else project_root / "renders" / "review" / "rough-cut-frames"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    frames: list[dict[str, Any]] = []
    for index, timestamp in enumerate(timestamps, start=1):
        frame_path = output_dir / f"{index:03d}-{timestamp:010.3f}s.png"
        command = [
            *tools.ffmpeg,
            "-y",
            "-ss",
            f"{timestamp:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-c:v",
            "png",
            str(frame_path),
        ]
        run_command(command, cwd=tools.cwd, capture=True)
        frames.append({"timestamp": timestamp, "path": str(frame_path)})
    index_path = output_dir / "review-frames.json"
    write_json(
        index_path,
        {
            "schemaVersion": SCHEMA_VERSION,
            "createdAt": utc_now(),
            "video": str(video_path),
            "frames": frames,
        },
    )
    print(json.dumps({"outputDir": str(output_dir), "index": str(index_path), "count": len(frames)}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create, validate, render, and verify transcript-first video projects."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create a portable video-project workspace")
    init_parser.add_argument("project_dir")
    init_parser.add_argument("--client", required=True)
    init_parser.add_argument("--title", required=True)
    init_parser.add_argument("--project-id")
    init_parser.add_argument("--purpose", default="organic", choices=["organic", "paid", "internal", "other"])
    init_parser.add_argument("--privacy", default="confidential", choices=["public", "internal", "confidential", "restricted"])
    init_parser.add_argument("--width", type=int, required=True)
    init_parser.add_argument("--height", type=int, required=True)
    init_parser.add_argument("--fps", type=float, required=True)
    init_parser.add_argument("--fit", default="contain", choices=sorted(FIT_MODES))
    init_parser.add_argument("--force", action="store_true")
    init_parser.set_defaults(handler=command_init)

    inventory_parser = subparsers.add_parser("inventory", help="Probe all media in project/source")
    inventory_parser.add_argument("project_dir")
    inventory_parser.add_argument("--output", help="Project-relative inventory JSON path")
    add_tool_arguments(inventory_parser, include_ffmpeg=False)
    inventory_parser.set_defaults(handler=command_inventory)

    validate_parser = subparsers.add_parser("validate", help="Validate final-edit.json")
    validate_parser.add_argument("edl")
    validate_parser.add_argument("--no-probe", action="store_true", help="Skip source duration and stream checks")
    add_tool_arguments(validate_parser, include_ffmpeg=False)
    validate_parser.set_defaults(handler=command_validate)

    render_parser = subparsers.add_parser("render", help="Render the FFmpeg rough cut")
    render_parser.add_argument("edl")
    render_parser.add_argument("--output", help="Project-relative rough-cut output path")
    render_parser.add_argument("--dry-run", action="store_true", help="Print commands without writing media")
    add_tool_arguments(render_parser, include_ffmpeg=True)
    render_parser.set_defaults(handler=command_render)

    verify_parser = subparsers.add_parser("verify", help="Verify the rough cut against the EDL")
    verify_parser.add_argument("edl")
    verify_parser.add_argument("--video", help="Explicit render path; defaults to output.roughCut")
    verify_parser.add_argument("--output", help="Project-relative verification report path")
    add_tool_arguments(verify_parser, include_ffmpeg=False)
    verify_parser.set_defaults(handler=command_verify)

    frames_parser = subparsers.add_parser("review-frames", help="Extract cut-boundary and interval review frames")
    frames_parser.add_argument("edl")
    frames_parser.add_argument("--video", help="Explicit render path; defaults to output.roughCut")
    frames_parser.add_argument("--output-dir", help="Project-relative review-frame directory")
    frames_parser.add_argument("--boundary-offset", type=float, default=0.08)
    frames_parser.add_argument("--interval", type=float, default=15.0)
    frames_parser.add_argument("--max-frames", type=int, default=80)
    add_tool_arguments(frames_parser, include_ffmpeg=True)
    frames_parser.set_defaults(handler=command_review_frames)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except VideoProjectError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
