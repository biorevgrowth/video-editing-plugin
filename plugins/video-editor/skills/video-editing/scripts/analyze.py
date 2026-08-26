#!/usr/bin/env python3
"""Produce sb.video-analysis.v1 sidecars from local media using ffprobe/ffmpeg.

The measurement half of the analysis contract captured in ../schemas/
(CHANGELOG 3.16.0; this script authorized by 3.17.0): technical, loudness,
scenes, shot_table, plus an optional transcript import from the skill's
normalized transcript contract. The judgment half (visual layer) is a
separate, future vision pass.

Cut detection is dual-channel because luma-only scene scores miss chroma-only
cuts (a red-to-green hard cut scored under the 0.10 floor in 3.16.0
verification):
  A. ffmpeg scene score        (lavfi.scene_score        >= --scene-threshold)
  B. chroma-aware plane diff   (signalstats YDIF+UDIF+VDIF >= --diff-threshold)
Both channels come from ONE decode pass. Thresholds are provisional defaults
recorded in params; calibration on real client footage is future work.

Usage:
  python3 analyze.py SOURCE [--out PATH] [--transcript normalized.json]
      [--force] [--scene-threshold 0.30] [--scene-floor 0.10]
      [--diff-threshold 30.0] [--no-validate]

Cache rule (SCHEMAS.md invariant 2): if the sidecar exists, is newer than the
source, and carries the same schema id, the run is a no-op. --force overrides.
Nothing ever writes to the source file (invariant 1).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCHEMA_ID = "sb.video-analysis.v1"
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "video-analysis.v1.schema.json"
MIN_SHOT_SECONDS = 0.05


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def utc_iso(ts: float | None = None) -> str:
    d = (dt.datetime.fromtimestamp(ts, dt.timezone.utc) if ts is not None
         else dt.datetime.now(dt.timezone.utc))
    return d.replace(microsecond=0).isoformat()


# ── technical (ffprobe) ─────────────────────────────────────────────────────

def rational_fps(s: str) -> float:
    num, den = s.split("/")
    return round(int(num) / int(den), 3) if int(den) else 0.0


def probe_technical(src: Path) -> tuple[dict, list, dict, list, float]:
    """Return (video, audio, container, warnings, duration_seconds)."""
    p = run(["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(src)])
    if p.returncode != 0 or not p.stdout.strip():
        raise SystemExit(f"ffprobe failed on {src}: {p.stderr.strip()[:200]}")
    probe = json.loads(p.stdout)
    vst = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    if vst is None:
        raise SystemExit(f"no video stream in {src}")
    asts = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    fmt = probe["format"]
    dur = float(fmt["duration"])
    rrate = vst.get("r_frame_rate", "0/1")
    avg = vst.get("avg_frame_rate")
    fps = rational_fps(rrate)
    video = {
        "codec": vst.get("codec_name", "unknown"),
        "pixel_format": vst.get("pix_fmt", "unknown"),
        "bit_depth": int(vst.get("bits_per_raw_sample") or 8),
        "width": vst["width"],
        "height": vst["height"],
        "frame_rate": fps,
        "frame_rate_exact": rrate,
        "is_vfr": bool(avg and avg not in ("0/0", rrate)),
        "scan_type": ("progressive" if vst.get("field_order") in (None, "progressive")
                      else "interlaced"),
        "color_primaries": vst.get("color_primaries", "unknown"),
        "transfer_characteristics": vst.get("color_transfer", "unknown"),
        "matrix_coefficients": vst.get("color_space", "unknown"),
        "duration_seconds": dur,
        "frame_count": int(vst.get("nb_frames") or round(dur * fps)),
    }
    audio = [{
        "stream_index": s["index"],
        "codec": s.get("codec_name", "unknown"),
        "sample_rate": int(s.get("sample_rate", 0)),
        "channels": s.get("channels", 0),
        "channel_layout": s.get("channel_layout", "unknown"),
        "duration_seconds": float(s.get("duration") or dur),
    } for s in asts]
    container = {
        "format": fmt.get("format_name", "unknown"),
        "duration_seconds": dur,
        "overall_bitrate_mbps": round(int(fmt.get("bit_rate", 0)) / 1e6, 3),
        "timecode_start": (fmt.get("tags") or {}).get("timecode"),
    }
    warnings = []
    if not asts:
        warnings.append({"code": "no_audio", "message": "no audio streams detected"})
    for a in audio:
        if a["sample_rate"] not in (0, 48000):
            warnings.append({"code": "sample_rate_mismatch",
                             "message": f"stream {a['stream_index']} is {a['sample_rate']} Hz; "
                                        "48000 expected, drift risk in a 48k timeline"})
    if video["is_vfr"]:
        warnings.append({"code": "vfr", "message": "variable frame rate; sync risk"})
    if video["scan_type"] == "interlaced":
        warnings.append({"code": "interlaced", "message": "interlaced content; set deinterlacing before edit"})
    return video, audio, container, warnings, dur


# ── loudness (ffmpeg ebur128) ───────────────────────────────────────────────

def measure_loudness(src: Path) -> dict | None:
    p = run(["ffmpeg", "-nostats", "-i", str(src), "-vn",
             "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = p.stderr

    def grab(pat: str) -> float | None:
        m = re.findall(pat, txt)
        return float(m[-1]) if m else None

    integrated = grab(r"I:\s+(-?[\d.]+) LUFS")
    if integrated is None:
        return None
    return {
        "integrated_lufs": integrated,
        "loudness_range_lu": grab(r"LRA:\s+(-?[\d.]+) LU"),
        # ffmpeg labels true peak dBFS or dBTP depending on build; same measurement
        "true_peak_dbtp": grab(r"Peak:\s+(-?[\d.]+) dB(?:TP|FS)"),
        "measured_by": "ffmpeg ebur128 peak=true",
    }


# ── scenes + shot_table (single decode pass, dual channel) ──────────────────

FRAME_RE = re.compile(r"frame:\d+\s+pts:\s*-?\d+\s+pts_time:\s*([\d.]+)")
KEY_RE = re.compile(r"lavfi\.(scene_score|signalstats\.[YUV]DIF)=(-?[\d.]+)")


def frame_metrics(src: Path) -> list[dict]:
    """Per-frame {t, scene, diff} from one ffmpeg pass.

    scene = lavfi scene score (0..1, luma-weighted).
    diff  = signalstats YDIF+UDIF+VDIF (mean abs plane diff vs previous frame),
            the chroma-aware channel that catches what scene misses.
    """
    fd, meta = tempfile.mkstemp(suffix=".txt")
    os.close(fd)
    try:
        p = run(["ffmpeg", "-nostats", "-i", str(src),
                 "-vf", f"select='gte(scene,0)',signalstats,metadata=print:file={meta}",
                 "-an", "-f", "null", "-"])
        if p.returncode != 0:
            raise SystemExit(f"ffmpeg metrics pass failed: {p.stderr.strip()[:200]}")
        frames: list[dict] = []
        cur: dict | None = None
        for line in open(meta):
            m = FRAME_RE.match(line)
            if m:
                if cur is not None:
                    frames.append(cur)
                cur = {"t": float(m.group(1)), "scene": 0.0, "diff": 0.0}
                continue
            if cur is None:
                continue
            for key, val in KEY_RE.findall(line):
                if key == "scene_score":
                    cur["scene"] = float(val)
                else:
                    cur["diff"] += float(val)
        if cur is not None:
            frames.append(cur)
        return frames
    finally:
        os.unlink(meta)


def detect_boundaries(frames: list[dict], scene_threshold: float,
                      diff_threshold: float, fps: float) -> list[float]:
    """Cut candidates from either channel, merged within ~1.5 frame periods.

    Frame 0 is never a boundary. The first frame's diff is vs nothing and
    reads 0; a diff spike on frame 1+ is a real transition.
    """
    merge_window = 1.5 / fps if fps else 0.06
    out: list[float] = []
    for f in frames:
        if f["t"] <= 0:
            continue
        if f["scene"] >= scene_threshold or f["diff"] >= diff_threshold:
            if out and f["t"] - out[-1] < merge_window:
                continue
            out.append(round(f["t"], 3))
    return out


def build_shot_table(boundaries: list[float], duration: float,
                     scene_by_t: dict) -> list[dict]:
    edges = [0.0] + [b for b in boundaries if 0.0 < b < duration] + [round(duration, 3)]
    table = []
    idx = 1
    for a, b in zip(edges, edges[1:]):
        if b - a < MIN_SHOT_SECONDS:
            continue
        table.append({
            "shot_index": idx,
            "start_seconds": round(a, 3),
            "end_seconds": round(b, 3),
            "duration_seconds": round(b - a, 3),
            "boundary_score": scene_by_t.get(round(a, 3)) if a > 0 else None,
        })
        idx += 1
    return table


# ── transcript import (normalized transcript contract → sidecar layer) ──────

def bucket_words(segments: list[dict], words: list[dict]) -> list[list[dict]]:
    """Assign contract words (ordered) to segments (ordered) by start time."""
    out: list[list[dict]] = [[] for _ in segments]
    if not segments:
        return out
    si = 0
    for w in words:
        while si < len(segments) - 1 and w["start"] >= segments[si]["end"]:
            si += 1
        out[si].append({"word": w["text"], "start": w["start"], "end": w["end"]})
    return out


def map_transcript(contract: dict) -> dict:
    """Normalized transcript contract (transcribe.py output) → sidecar layer.

    Word confidence stays in the contract file; the sidecar keeps word timing
    only (schema fields word/start/end).
    """
    prov = contract.get("provider") or {}
    segs_in = contract.get("segments") or []
    words = contract.get("words") or []
    buckets = bucket_words(segs_in, words)
    segments = []
    for seg, bucket in zip(segs_in, buckets):
        entry = {"start": seg["start"], "end": seg["end"], "text": seg["text"]}
        if bucket:
            entry["words"] = bucket
        segments.append(entry)
    layer = {
        "language": contract.get("language", "unknown"),
        "provider": prov.get("name", "unknown"),
        "text": contract.get("text", ""),
        "word_timestamps": bool(words),
        "segments": segments,
    }
    if prov.get("model"):
        layer["model"] = prov["model"]
    return layer


# ── assembly ────────────────────────────────────────────────────────────────

def analyze(src: Path, transcript_path: Path | None, scene_threshold: float,
            scene_floor: float, diff_threshold: float) -> dict:
    video, audio, container, warnings, dur = probe_technical(src)
    layers = {"technical": "ok"}

    loudness = None
    if audio:
        loudness = measure_loudness(src)
        layers["loudness"] = "ok" if loudness else "error: ebur128 summary not parseable"
    else:
        layers["loudness"] = "skipped: no audio stream"

    metrics = frame_metrics(src)
    scene_by_t = {round(f["t"], 3): round(f["scene"], 4) for f in metrics}
    boundaries = detect_boundaries(metrics, scene_threshold, diff_threshold,
                                   video["frame_rate"])
    scenes = [{"time_seconds": round(f["t"], 3), "score": round(f["scene"], 4)}
              for f in metrics if f["scene"] >= scene_floor]
    shot_table = build_shot_table(boundaries, dur, scene_by_t)
    layers["scenes"] = "ok"

    transcript = None
    if transcript_path is not None:
        try:
            transcript = map_transcript(json.loads(transcript_path.read_text()))
            layers["transcript"] = "ok"
        except (OSError, ValueError, KeyError) as e:
            layers["transcript"] = f"error: transcript contract unreadable ({e})"
    else:
        layers["transcript"] = "skipped: no --transcript provided"
    layers["visual"] = "skipped: vision pass not run"

    doc = {
        "schema": SCHEMA_ID,
        "analyzed_at": utc_iso(),
        "params": {
            "scene_threshold": scene_threshold,
            "scene_floor": scene_floor,
            "diff_threshold": diff_threshold,
            "detection_channels": ["scene_score", "signalstats_yuv_diff"],
        },
        "source": {
            "path": str(src),
            "size_bytes": src.stat().st_size,
            "modified": utc_iso(src.stat().st_mtime),
        },
        "layers": layers,
        "video": video,
        "audio": audio,
        "container": container,
        "scenes": scenes,
        "shot_table": shot_table,
        "warnings": warnings,
    }
    if loudness:
        doc["loudness"] = loudness
    if transcript:
        doc["transcript"] = transcript
    return doc


def validate_doc(doc: dict) -> str | None:
    """Return None when valid (or validator unavailable), else the error."""
    try:
        import jsonschema
    except ImportError:
        print("note: jsonschema not importable in this python; skipping self-validation",
              file=sys.stderr)
        return None
    schema = json.loads(SCHEMA_PATH.read_text())
    try:
        jsonschema.validate(doc, schema)
        return None
    except jsonschema.ValidationError as e:
        return str(e).splitlines()[0]


def cache_valid(out: Path, src: Path) -> bool:
    if not out.exists() or out.stat().st_mtime <= src.stat().st_mtime:
        return False
    try:
        return json.loads(out.read_text()).get("schema") == SCHEMA_ID
    except (OSError, ValueError):
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source")
    ap.add_argument("--out", default=None,
                    help="sidecar path (default: SOURCE + .analysis.json)")
    ap.add_argument("--transcript", default=None,
                    help="normalized transcript contract JSON to fold in")
    ap.add_argument("--force", action="store_true", help="ignore the cache rule")
    ap.add_argument("--scene-threshold", type=float, default=0.30)
    ap.add_argument("--scene-floor", type=float, default=0.10)
    ap.add_argument("--diff-threshold", type=float, default=30.0,
                    help="signalstats YDIF+UDIF+VDIF sum for the chroma channel")
    ap.add_argument("--no-validate", action="store_true")
    args = ap.parse_args(argv)

    src = Path(args.source).expanduser().resolve()
    if not src.is_file():
        raise SystemExit(f"not a file: {src}")
    out = Path(args.out).expanduser().resolve() if args.out \
        else src.with_name(src.name + ".analysis.json")

    if not args.force and cache_valid(out, src):
        print(json.dumps({"sidecar": str(out), "cached": True}, indent=1))
        return 0

    doc = analyze(src, Path(args.transcript).expanduser().resolve() if args.transcript else None,
                  args.scene_threshold, args.scene_floor, args.diff_threshold)

    if not args.no_validate:
        err = validate_doc(doc)
        if err:
            bad = out.with_name(out.name + ".invalid")
            bad.write_text(json.dumps(doc, indent=1))
            print(f"SCHEMA VALIDATION FAILED: {err}\nwrote {bad} (cache not poisoned)",
                  file=sys.stderr)
            return 1

    out.write_text(json.dumps(doc, indent=1))
    print(json.dumps({
        "sidecar": str(out),
        "cached": False,
        "shots": len(doc["shot_table"]),
        "boundaries": [s["start_seconds"] for s in doc["shot_table"][1:]],
        "loudness": doc.get("loudness"),
        "layers": doc["layers"],
        "warnings": [w["code"] for w in doc["warnings"]],
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
