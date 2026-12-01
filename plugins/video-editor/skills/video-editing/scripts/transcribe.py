"""Local Whisper transcription normalized to the skill's transcript contract.

Decodes audio to 16 kHz mono PCM with FFmpeg and hands Whisper a numpy array,
so Whisper never needs ffmpeg on PATH. Uses --ffmpeg when given, else system
ffmpeg, else a Remotion compositor directory (--compositor) whose binaries
need their own directory on the library search path.

Usage:
  python3 transcribe.py SOURCE_MEDIA PROJECT_DIR [--model medium] \
      [--language en] [--word-list PATH] [--ffmpeg /absolute/path/to/ffmpeg] \
      [--compositor /path/to/@remotion/compositor-*]

Writes, per the transcript contract (references/transcript-contract.md):
  PROJECT_DIR/work/transcripts/raw/<stem>.whisper.json    (unmodified provider output)
  PROJECT_DIR/work/transcripts/normalized/<stem>.json     (contract shape)

Nothing leaves the machine. Proven on a client founder video 2026-07-24
(206 words; caught 'sorcerer' vs 'sourcer' — flag domain-suspect words for a
human regardless of confidence; see quality-control-patterns.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path


def resolve_ffmpeg(compositor: str | None,
                   explicit: str | None = None) -> tuple[list[str], dict]:
    """Return (ffmpeg argv prefix, env): --ffmpeg, then PATH, then compositor.

    `--ffmpeg` is how the pipeline passes the configured absolute binary, which
    is what a host without ffmpeg on PATH needs; standalone runs keep resolving
    it from PATH exactly as before.
    """
    if explicit:
        binary = Path(explicit).expanduser()
        if not binary.is_file():
            raise SystemExit(f"--ffmpeg is not a file: {binary}")
        return [str(binary)], dict(os.environ)
    system = shutil.which("ffmpeg")
    if system:
        return [system], dict(os.environ)
    if compositor:
        comp = Path(compositor).expanduser().resolve()
        candidate = comp / ("ffmpeg.exe" if sys.platform.startswith("win") else "ffmpeg")
        if candidate.is_file():
            # The bundled binary loads its own libraries from beside itself:
            # DYLD_LIBRARY_PATH on macOS, the DLL search path (PATH) on Windows.
            if sys.platform.startswith("win"):
                env = dict(os.environ,
                           PATH=str(comp) + os.pathsep + os.environ.get("PATH", ""))
            else:
                env = dict(os.environ, DYLD_LIBRARY_PATH=str(comp))
            return [str(candidate)], env
    raise SystemExit(
        "No ffmpeg on PATH and no usable --compositor directory. "
        "Install ffmpeg, pass --ffmpeg with the absolute path of a binary, or "
        "pass --compositor pointing at a Remotion compositor package "
        "(contains ffmpeg + its libraries)."
    )


def decode_to_pcm(source: Path, wav_path: Path, compositor: str | None,
                  ffmpeg_binary: str | None = None) -> None:
    ffmpeg, env = resolve_ffmpeg(compositor, ffmpeg_binary)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [*ffmpeg, "-v", "error", "-y", "-i", str(source),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_path)],
        env=env, check=True,
    )


def load_audio(wav_path: Path):
    import numpy as np

    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        sr = wf.getframerate()
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    return audio, sr


def normalize(result: dict, source_name: str, duration: float,
              model_name: str, created_at: str | None = None) -> dict:
    """Whisper result -> transcript contract. Pure; unit-tested."""
    created = created_at or (
        dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        .isoformat().replace("+00:00", "Z")
    )
    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []):
            words.append({
                "text": w["word"].strip(),
                "start": round(float(w["start"]), 3),
                "end": round(float(w["end"]), 3),
                "confidence": round(float(w.get("probability", 0.0)), 4),
            })
    return {
        "schemaVersion": "1.0",
        "source": source_name,
        "language": result.get("language", "en"),
        "durationSeconds": round(duration, 3),
        "provider": {"name": "local-whisper", "model": model_name,
                     "createdAt": created},
        "text": result.get("text", "").strip(),
        "segments": [
            {"start": round(float(s["start"]), 3),
             "end": round(float(s["end"]), 3),
             "text": s["text"].strip()}
            for s in result.get("segments", [])
        ],
        "words": words,
        "corrections": [],
    }


def word_list_prompt(path: Path) -> str | None:
    """Keep the first terms within a short Whisper prompt."""
    terms = []
    characters = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        term = line.strip()
        if not term or term.startswith("#"):
            continue
        characters += len(term) + (2 if terms else 1)
        if characters > 700:
            break
        terms.append(term)
    return ", ".join(terms) + "." if terms else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source")
    ap.add_argument("project_dir")
    ap.add_argument("--model", default="medium")
    ap.add_argument("--language", default="en")
    ap.add_argument("--word-list", type=Path,
                    help="Local file with one brand or product term per line")
    ap.add_argument("--ffmpeg", default=None,
                    help="Absolute path to the ffmpeg binary to decode with "
                         "(default: the one on PATH)")
    ap.add_argument("--compositor", default=None,
                    help="Remotion compositor dir with bundled ffmpeg (fallback)")
    args = ap.parse_args(argv)
    try:
        prompt = word_list_prompt(args.word_list.expanduser()) if args.word_list else None
    except (OSError, UnicodeError) as exc:
        ap.error(f"cannot read --word-list: {exc}")

    source = Path(args.source).expanduser().resolve()
    project = Path(args.project_dir).expanduser().resolve()
    raw_dir = project / "work" / "transcripts" / "raw"
    norm_dir = project / "work" / "transcripts" / "normalized"
    for d in (raw_dir, norm_dir):
        d.mkdir(parents=True, exist_ok=True)

    wav_path = project / "work" / "transcripts" / "_audio-16k-mono.wav"
    decode_to_pcm(source, wav_path, args.compositor, args.ffmpeg)
    audio, sr = load_audio(wav_path)
    duration = len(audio) / sr
    print(f"audio: {duration:.2f}s @ {sr}Hz", flush=True)

    import whisper

    model = whisper.load_model(args.model, device="cpu")
    print(f"model {args.model} loaded, transcribing...", flush=True)
    result = model.transcribe(
        audio, language=args.language, word_timestamps=True, fp16=False,
        condition_on_previous_text=False, initial_prompt=prompt,
        carry_initial_prompt=bool(prompt),
    )

    stem = source.stem
    (raw_dir / f"{stem}.whisper.json").write_text(json.dumps(result, indent=2))
    normalized = normalize(result, source.name, duration, args.model)
    out = norm_dir / f"{stem}.json"
    out.write_text(json.dumps(normalized, indent=2))
    wav_path.unlink(missing_ok=True)

    low = [w for w in normalized["words"] if w["confidence"] < 0.5]
    print(json.dumps({
        "normalized": str(out),
        "segments": len(normalized["segments"]),
        "words": len(normalized["words"]),
        "lowConfidenceWords": len(low),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
