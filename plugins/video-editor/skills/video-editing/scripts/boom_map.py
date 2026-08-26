"""Loudness-based hit map for beat-locked editing.

Builds the map of audible hits ("booms") in a music track: 1ms RMS
envelope -> local maxima with a minimum separation -> prominence over
the local floor -> per-hit ATTACK start (last millisecond below
floor + 20% of the rise before the peak).

Cut placement rule (see references/beat-locked-recuts.md): every visible
cut lands 0-30ms BEFORE an attack, never after. Do NOT anchor cuts to
spectral-flux/novelty "strength" - novelty ranks quiet clicks above the
stomps a viewer hears (proven on a client pods recut, 2026-08).

Usage:
  python3 boom_map.py track.wav boom-map.json [--min-peak 0.25]
      [--min-prominence 0.12] [--min-sep-ms 200] [--print-until SECONDS]

Accepts 16-bit PCM WAV (mono or stereo). Extract from other formats first:
  ffmpeg -i track.mp3 -c:a pcm_s16le track.wav
"""
import argparse
import json
import wave

import numpy as np


def load_wav(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        width = w.getsampwidth()
        if width != 2:
            raise SystemExit(f"expected 16-bit PCM, got sample width {width}")
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x / 32768.0, sr


def boom_map(x, sr, min_peak=0.25, min_prominence=0.12, min_sep_ms=200):
    hop = sr // 1000  # 1ms
    win = 4 * hop
    n = (len(x) - win) // hop
    env = np.array([np.sqrt(np.mean(x[i * hop:i * hop + win] ** 2)) for i in range(n)])

    booms = []
    i = 0
    while i < n:
        lo = max(0, i - 100)
        floor = env[lo:i + 1].min() if i > lo else env[i]
        window = env[max(0, i - 100):i + 101]
        if env[i] == window.max() and env[i] - floor > min_prominence and env[i] > min_peak:
            thresh = floor + 0.2 * (env[i] - floor)
            j = i
            while j > i - 60 and j > 0 and env[j] > thresh:
                j -= 1
            booms.append({
                "attack": round((j + 1) / 1000.0, 3),
                "peak_t": round(i / 1000.0, 3),
                "peak": round(float(env[i]), 3),
            })
            i += min_sep_ms
        else:
            i += 1
    return booms, n / 1000.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav")
    ap.add_argument("out_json")
    ap.add_argument("--min-peak", type=float, default=0.25)
    ap.add_argument("--min-prominence", type=float, default=0.12)
    ap.add_argument("--min-sep-ms", type=int, default=200)
    ap.add_argument("--print-until", type=float, default=None,
                    help="print booms up to this many seconds")
    args = ap.parse_args()

    x, sr = load_wav(args.wav)
    booms, dur = boom_map(x, sr, args.min_peak, args.min_prominence, args.min_sep_ms)
    json.dump({"source": args.wav, "duration": round(dur, 3),
               "params": {"min_peak": args.min_peak, "min_prominence": args.min_prominence,
                          "min_sep_ms": args.min_sep_ms},
               "booms": booms}, open(args.out_json, "w"), indent=1)
    print(f"{len(booms)} booms in {dur:.1f}s -> {args.out_json}")
    until = args.print_until if args.print_until is not None else dur
    for b in booms:
        if b["attack"] <= until:
            print(f"  attack {b['attack']:8.3f}  peak {b['peak']:.2f}")


if __name__ == "__main__":
    main()
