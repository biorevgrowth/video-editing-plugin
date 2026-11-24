"""Render a storyboard.json to reviewable markdown with one frame per beat.

The storyboard is the plan-stage owner gate (references/storyboard-contract.md):
authored after transcription/shot-mapping, approved before any EDL exists.

Usage:
  python3 storyboard.py PROJECT_DIR                     # render work/storyboard/storyboard.json
  python3 storyboard.py PROJECT_DIR --from-edl          # bootstrap beats from edit/final-edit.json
  python3 storyboard.py PROJECT_DIR --validate-only     # check without extracting frames

Frames extract to work/storyboard/frames/ at 300px wide; markdown to
work/storyboard/storyboard.md. FFmpeg and FFprobe come from PATH unless
--ffmpeg / --ffprobe name absolute binaries, which is how the pipeline passes
the configured ones on a host without them on PATH.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def ffprobe_duration(path: Path, ffprobe: str | None = None) -> float:
    """Probe one source. `ffprobe` is the configured absolute binary when the
    pipeline passes one; standalone runs keep using the one on PATH."""
    out = subprocess.run(
        [ffprobe or "ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def validate(board: dict, source_root: Path,
             durations: dict[str, float] | None = None) -> list[str]:
    """Pure validation; unit-tested. `durations` maps source name -> seconds
    (injected in tests; probed live otherwise)."""
    errors: list[str] = []
    beats = board.get("beats", [])
    if not beats:
        errors.append("storyboard has no beats")
    seen: set[str] = set()
    for i, b in enumerate(beats):
        label = b.get("id") or f"beat[{i}]"
        for field in ("id", "intent", "pictureSource", "pictureAt"):
            if field not in b:
                errors.append(f"{label}: missing {field}")
        bid = b.get("id")
        if bid in seen:
            errors.append(f"{label}: duplicate id")
        seen.add(bid)
        for src_field, t_field in (("pictureSource", "pictureAt"),):
            src = b.get(src_field)
            t = b.get(t_field)
            if src is None or t is None:
                continue
            if durations is not None:
                dur = durations.get(src)
                if dur is None:
                    errors.append(f"{label}: unknown source {src}")
                elif not 0 <= float(t) <= dur:
                    errors.append(
                        f"{label}: {t_field}={t} outside source duration {dur}")
        anchor = b.get("anchor")
        if anchor and durations is not None:
            dur = durations.get(anchor.get("source"))
            if dur is None:
                errors.append(f"{label}: unknown anchor source")
            elif not (0 <= anchor.get("start", -1) < anchor.get("end", 0) <= dur):
                errors.append(f"{label}: anchor range invalid")
    return errors


def from_edl(edl: dict) -> dict:
    """Bootstrap a storyboard from an existing final-edit.json (retrofit mode)."""
    beats = []
    for scene in edl.get("scenes", []):
        clip = scene["clips"][0]
        mid = round((clip["start"] + clip["end"]) / 2, 2)
        beats.append({
            "id": scene["id"],
            "intent": scene.get("title", scene["id"]),
            "voText": clip.get("firstWords", ""),
            "anchor": {"source": clip["source"], "start": clip["start"],
                       "end": clip["end"]},
            "pictureSource": clip["source"],
            "pictureAt": mid,
            "overlay": "as rendered",
            "candidates": [],
            "notes": clip.get("reason", "")[:200],
        })
    return {
        "schemaVersion": "1.0",
        "project": edl.get("project", {}).get("id", "unknown"),
        "direction": "(retrofitted from EDL — plan-stage direction not recorded)",
        "beats": beats,
    }


def extract_frame(source: Path, at: float, out: Path,
                  ffmpeg_binary: str | None = None) -> None:
    ffmpeg = ffmpeg_binary or shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit(
            "ffmpeg not on PATH — install it, pass --ffmpeg with an absolute "
            "path, or render elsewhere"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [ffmpeg, "-v", "error", "-ss", str(at), "-i", str(source),
         "-frames:v", "1", "-vf", "scale=300:-1", "-y", str(out)],
        check=True,
    )


def render_markdown(board: dict, frames_rel: dict[str, str]) -> str:
    lines = [f"# Storyboard — {board.get('project', 'untitled')}", ""]
    lines += [f"**Direction:** {board.get('direction', '(none)')}", "",
              f"{len(board['beats'])} beats. Review protocol: redline HERE, "
              "not on a render (references/storyboard-contract.md).", ""]
    for i, b in enumerate(board["beats"], 1):
        lines.append(f"## {i}. {b['id']} — {b['intent']}")
        lines.append("")
        frame = frames_rel.get(b["id"])
        if frame:
            lines.append(f"![{b['id']}]({frame})")
            lines.append("")
        vo = b.get("voText") or "*(picture only)*"
        lines.append(f"**VO:** {vo}")
        anchor = b.get("anchor")
        if anchor:
            lines.append(
                f"**Anchor:** `{anchor['source']}` "
                f"{anchor['start']:.2f}–{anchor['end']:.2f}s")
        lines.append(
            f"**Picture:** `{b['pictureSource']}` @ {b['pictureAt']}s"
            f" | **Overlay:** {b.get('overlay', 'none')}")
        for c in b.get("candidates", []):
            lines.append(
                f"- rejected `{c.get('source', '?')}`: {c.get('why_rejected', '?')}")
        if b.get("notes"):
            lines.append(f"> {b['notes']}")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("project_dir")
    ap.add_argument("--from-edl", action="store_true",
                    help="Bootstrap storyboard.json from edit/final-edit.json")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--ffmpeg", default=None,
                    help="Absolute path to ffmpeg (default: the one on PATH)")
    ap.add_argument("--ffprobe", default=None,
                    help="Absolute path to ffprobe (default: the one on PATH)")
    args = ap.parse_args(argv)
    for label, binary in (("--ffmpeg", args.ffmpeg), ("--ffprobe", args.ffprobe)):
        if binary and not Path(binary).expanduser().is_file():
            ap.error(f"{label} is not a file: {binary}")

    project = Path(args.project_dir).expanduser().resolve()
    sb_dir = project / "work" / "storyboard"
    sb_path = sb_dir / "storyboard.json"
    source_root = project / "source"

    if args.from_edl:
        edl = json.loads((project / "edit" / "final-edit.json").read_text())
        board = from_edl(edl)
        sb_dir.mkdir(parents=True, exist_ok=True)
        sb_path.write_text(json.dumps(board, indent=1))
        print(f"bootstrapped {len(board['beats'])} beats from EDL")
    else:
        board = json.loads(sb_path.read_text())

    durations = {}
    for b in board["beats"]:
        for name in {b.get("pictureSource"),
                     (b.get("anchor") or {}).get("source")} - {None}:
            if name not in durations:
                durations[name] = ffprobe_duration(source_root / name, args.ffprobe)

    errors = validate(board, source_root, durations)
    if errors:
        print("STORYBOARD INVALID:")
        for e in errors:
            print(f"  - {e}")
        return 2
    if args.validate_only:
        print(f"valid: {len(board['beats'])} beats")
        return 0

    frames_rel = {}
    for b in board["beats"]:
        rel = f"frames/{b['id']}.jpg"
        extract_frame(source_root / b["pictureSource"], float(b["pictureAt"]),
                      sb_dir / rel, args.ffmpeg)
        frames_rel[b["id"]] = rel
    md = render_markdown(board, frames_rel)
    (sb_dir / "storyboard.md").write_text(md)
    print(json.dumps({"storyboard": str(sb_dir / "storyboard.md"),
                      "beats": len(board["beats"]),
                      "frames": len(frames_rel)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
