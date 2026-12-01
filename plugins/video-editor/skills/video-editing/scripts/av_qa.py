#!/usr/bin/env python3
"""Audio continuity QA for a rendered file or a cut clip.

Frame checks sample a few frames; this checks all of the audio. It catches the
failure where an FFmpeg cut loses part of its audio track while the picture
still looks right at both ends.

Checks, each reported with numbers:
  1. Audio and video stream durations within 0.1 s of each other.
  2. A silence map (silencedetect at -45 dB). Every silence must fall inside a
     planned window (end card, dip to black, music-only bed). The part of a
     silence outside every planned window must be shorter than the minimum
     silence length, or the file fails. So a natural pause running into the
     end card is tolerated up to that length; a longer overhang fails.
  3. Optional: duration within 1 s of the plan.
  4. Optional: no gap of 2 s or more between consecutive words of the file's
     transcript, outside planned windows. For a cut clip (one continuous span
     of one source), also check that the transcript carries the words of that
     span in order; a run of 4 or more source words missing is lost audio (a
     run transcribed differently but still spoken, "120" for "one hundred and
     twenty", is not: its words cover at least half the run's time). A
     multi-clip render has no single source span: skip --source-transcript and
     --span for it, or every removed retake and reordered beat reads as lost.

A file with no audio stream fails (exit 1); it is not a tool error.

Minimum silence length: 1 s for clips, 2 s for files longer than 5 minutes
(natural pauses in long interviews run up to about 1.75 s).

Usage:
  av_qa.py FILE [--planned 54.6-57.7 ...] [--planned-tail 3.0]
           [--expected-duration 57.63] [--min-silence 1]
           [--transcript FILE.json --source-transcript SRC.json --span 882.78-937.41]
           [--report report.json] [--ffmpeg /abs/ffmpeg --ffprobe /abs/ffprobe]
Exit 0 when every check passes, 1 when any fails, 2 on a usage or tool error.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

NOISE_DB = -45
STREAM_DELTA_MAX = 0.1
DURATION_DELTA_MAX = 1.0
LONG_FORM_SECONDS = 300
WORD_HOLE_MAX = 2.0
MISSING_RUN_MAX = 3  # a run of 4+ missing source words fails
REWORD_TIME_MIN = 0.5  # reworded run whose render words cover under half its time = lost

_SILENCE_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*(-?[\d.]+)")


class QAError(Exception):
    """The check could not run; never read as a pass or a fail."""


def stream_seconds(stream: dict) -> float | None:
    """Stream duration from the field, else from a DURATION tag (Matroska, WebM)."""
    if stream.get("duration") not in (None, "N/A"):
        return float(stream["duration"])
    tag = (stream.get("tags") or {}).get("DURATION")
    if tag:
        h, m, s = tag.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    return None


def probe(path: Path, ffprobe: str = "ffprobe") -> dict:
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type,duration:stream_tags=DURATION",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    streams: dict[str, float | None] = {}
    for s in data.get("streams", []):
        kind = s.get("codec_type")
        if kind in ("audio", "video") and kind not in streams:
            streams[kind] = stream_seconds(s)
    return {"duration": float(data["format"]["duration"]), "streams": streams}


def default_min_silence(duration: float) -> float:
    return 2.0 if duration > LONG_FORM_SECONDS else 1.0


def silence_map(path: Path, min_silence: float, duration: float,
                ffmpeg: str = "ffmpeg") -> list[list[float]]:
    # silencedetect prints at info level; a quieter log level prints nothing and
    # a file with a 9 s gap would read as clean. A failed scan is an error, not "no silence".
    proc = subprocess.run(
        [ffmpeg, "-nostdin", "-loglevel", "info", "-i", str(path), "-vn",
         "-af", f"silencedetect=noise={NOISE_DB}dB:d={min_silence}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        tail = proc.stderr.strip().splitlines()[-1:] or ["no output"]
        raise QAError(f"silence scan failed (ffmpeg exit {proc.returncode}): {tail[0]}")
    return parse_silences(proc.stderr, duration)


def parse_silences(log: str, duration: float | None = None) -> list[list[float]]:
    spans: list[list[float]] = []
    start: float | None = None
    for line in log.splitlines():
        m = _SILENCE_START.search(line)
        if m:
            start = max(0.0, float(m.group(1)))
            continue
        m = _SILENCE_END.search(line)
        if m and start is not None:
            spans.append([round(start, 3), round(float(m.group(1)), 3)])
            start = None
    if start is not None:  # silence runs to the end of the file
        spans.append([round(start, 3), round(duration if duration is not None else start, 3)])
    return spans


def unplanned_seconds(span: list[float], planned: list[list[float]]) -> float:
    """Length of the part of `span` that lies outside every planned window."""
    a, b = span
    merged: list[list[float]] = []
    for pa, pb in sorted(planned):
        if merged and pa <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], pb)
        else:
            merged.append([pa, pb])
    covered = 0.0
    for pa, pb in merged:
        lo, hi = max(a, pa), min(b, pb)
        if hi > lo:
            covered += hi - lo
    return max(0.0, (b - a) - covered)


def _norm(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower())


def load_words(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    words = data.get("words") if isinstance(data, dict) else data
    if words is None:
        words = [w for seg in data.get("segments", []) for w in seg.get("words", [])]
    out = []
    for w in words:
        if not isinstance(w, dict) or "start" not in w or "end" not in w:
            raise ValueError(f"{path}: words must be objects with text, start and end")
        text = w.get("text", w.get("word", ""))
        if _norm(text):
            out.append({"text": text.strip(), "start": float(w["start"]), "end": float(w["end"])})
    return out


def missing_runs(source: list[dict], rendered: list[dict]) -> list[dict]:
    """Runs of source words absent from the rendered transcript, in order.

    A run the render transcribed differently ("one hundred and twenty" as "120")
    still has its speech: its render words cover at least half the source run's
    time. Lost audio leaves no speech there, so a reworded run counts as missing
    only when its render words cover less than that.
    """
    a = [_norm(w["text"]) for w in source]
    b = [_norm(w["text"]) for w in rendered]
    runs = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag not in ("delete", "replace") or (i2 - i1) <= MISSING_RUN_MAX:
            continue
        if tag == "replace":
            source_secs = source[i2 - 1]["end"] - source[i1]["start"]
            render_secs = rendered[j2 - 1]["end"] - rendered[j1]["start"]
            if render_secs >= REWORD_TIME_MIN * source_secs:
                continue
        runs.append({"fromWord": i1, "count": i2 - i1,
                     "text": " ".join(w["text"] for w in source[i1:i2])})
    return runs


def word_holes(words: list[dict], planned: list[list[float]]) -> list[list[float]]:
    holes = []
    for prev, nxt in zip(words, words[1:]):
        gap = [round(prev["end"], 3), round(nxt["start"], 3)]
        if gap[1] - gap[0] >= WORD_HOLE_MAX and unplanned_seconds(gap, planned) >= WORD_HOLE_MAX:
            holes.append(gap)
    return holes


def parse_window(text: str) -> list[float]:
    a, b = text.split("-", 1)
    a_f, b_f = float(a), float(b)
    if b_f <= a_f:
        raise argparse.ArgumentTypeError(f"window {text!r} must be START-END with END > START")
    return [a_f, b_f]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("file", help="rendered file or cut clip")
    p.add_argument("--planned", action="append", type=parse_window, default=[],
                   help="planned silent window START-END in file seconds (repeatable)")
    p.add_argument("--planned-tail", type=float, default=0.0,
                   help="seconds at the end of the file that are planned silent (end card)")
    p.add_argument("--expected-duration", type=float, help="planned duration in seconds")
    p.add_argument("--min-silence", type=float,
                   help="silence length to report (default 1 s, or 2 s above 5 minutes)")
    p.add_argument("--transcript", help="normalized transcript of FILE (words with start/end)")
    p.add_argument("--source-transcript", help="normalized transcript of the source")
    p.add_argument("--span", type=parse_window, help="source span START-END the file was cut from")
    p.add_argument("--report", help="write the JSON report here as well as to stdout")
    p.add_argument("--ffmpeg", default="ffmpeg",
                   help="absolute path to ffmpeg (default: the one on PATH)")
    p.add_argument("--ffprobe", default="ffprobe",
                   help="absolute path to ffprobe (default: the one on PATH)")
    return p


def run(args: argparse.Namespace) -> dict:
    path = Path(args.file)
    for flag, binary in (("--ffmpeg", args.ffmpeg), ("--ffprobe", args.ffprobe)):
        if binary not in ("ffmpeg", "ffprobe") and not Path(binary).is_file():
            raise QAError(f"{flag} is not a file: {binary}")
    info = probe(path, args.ffprobe)
    duration = info["duration"]
    min_silence = args.min_silence if args.min_silence is not None else default_min_silence(duration)
    if min_silence <= 0:
        raise QAError("--min-silence must be above 0")
    planned = [list(w) for w in args.planned]
    if args.planned_tail > 0:
        planned.append([round(duration - args.planned_tail, 3), round(duration, 3)])

    checks: dict[str, dict] = {}

    streams = info["streams"]
    if "audio" not in streams or "video" not in streams:
        checks["streams"] = {"passed": False, "found": sorted(streams), "why": "audio or video stream missing"}
    elif streams["audio"] is None or streams["video"] is None:
        raise QAError("a stream has no readable duration; remux to MP4 or MKV and re-run")
    else:
        delta = round(abs(streams["audio"] - streams["video"]), 3)
        checks["streams"] = {"passed": delta <= STREAM_DELTA_MAX, "audioSeconds": streams["audio"],
                             "videoSeconds": streams["video"], "deltaSeconds": delta, "max": STREAM_DELTA_MAX}

    if "audio" not in streams:
        # No audio track is the failure this gate exists for: a fail (exit 1), not a tool error.
        checks["silence"] = {"passed": False, "why": "no audio stream; the whole file is silent"}
    else:
        spans = silence_map(path, min_silence, duration, args.ffmpeg)
        rows = [{"start": a, "end": b, "seconds": round(b - a, 3),
                 "unplannedSeconds": round(unplanned_seconds([a, b], planned), 3)} for a, b in spans]
        unmapped = [r for r in rows if r["unplannedSeconds"] >= min_silence]
        checks["silence"] = {"passed": not unmapped, "noiseDb": NOISE_DB, "minSilence": min_silence,
                             "planned": planned, "silences": rows, "unmapped": unmapped}
        if planned and not rows:
            checks["silence"]["warning"] = "planned silences were given but none was detected; check the scan ran"

    if args.expected_duration is not None:
        delta = round(abs(duration - args.expected_duration), 3)
        checks["duration"] = {"passed": delta <= DURATION_DELTA_MAX, "seconds": duration,
                              "expected": args.expected_duration, "deltaSeconds": delta}

    if args.transcript:
        words = load_words(Path(args.transcript))
        holes = word_holes(words, planned)
        result = {"passed": bool(words) and not holes, "words": len(words), "holes": holes,
                  "holeMax": WORD_HOLE_MAX}
        if not words:
            result["why"] = "the transcript has no words; a render with no audio reads this way"
        if args.source_transcript and args.span:
            a, b = args.span
            source = [w for w in load_words(Path(args.source_transcript))
                      if w["start"] >= a and w["end"] <= b]
            runs = missing_runs(source, words)
            result.update({"sourceWords": len(source), "missingRuns": runs})
            result["passed"] = result["passed"] and not runs and bool(source)
            if not source:
                result["why"] = "no source words inside the span"
        checks["transcript"] = result

    return {"file": str(path), "durationSeconds": duration,
            "passed": all(c["passed"] for c in checks.values()), "checks": checks}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse usage error
        return 2 if exc.code else 0
    source_flags = [args.source_transcript is not None, args.span is not None]
    if any(source_flags) and not (all(source_flags) and args.transcript):
        print("av_qa: --source-transcript and --span go together, with --transcript", file=sys.stderr)
        return 2
    try:
        report = run(args)
        text = json.dumps(report, indent=2)
        if args.report:
            Path(args.report).write_text(text + "\n", encoding="utf-8")
    except (QAError, subprocess.CalledProcessError, OSError, KeyError, ValueError,
            TypeError, AttributeError, json.JSONDecodeError) as exc:
        print(f"av_qa: {exc}", file=sys.stderr)
        return 2
    print(text)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
