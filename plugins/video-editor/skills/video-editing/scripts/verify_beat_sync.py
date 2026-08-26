"""Verify beat sync on the DELIVERED file, not the plan.

Scene-detects a rendered video, matches each expected cut boundary to the
nearest detection, and asserts:
  1. every expected boundary exists on its planned frame (tolerance 1/2 frame)
  2. every cut lands 0-33ms BEFORE its boom attack (never after; +5ms grace)
  3. both streams start at 0.000 (the staged concat renderer leaves video
     start_time at ~+0.021s; a stream-copy finish ships that offset and every
     cut plays ~2/3 frame late - re-encode the picture with setpts=PTS-STARTPTS)

Plan-side math cannot see these pipeline defects; only measuring the
deliverable can (a client pods recut, 2026-08).

Usage:
  python3 verify_beat_sync.py rendered.mp4 boom-map.json 9.9667 11.7333 ...
      [--scene-threshold 0.1] [--ffmpeg ffmpeg]

Each positional time is an expected cut boundary (seconds on the delivered
timeline). Exit code 0 = PASS, 1 = FAIL.
"""
import argparse
import json
import re
import subprocess
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("boom_map")
    ap.add_argument("cuts", nargs="+", type=float)
    ap.add_argument("--scene-threshold", type=float, default=0.1)
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--ffprobe", default="ffprobe")
    args = ap.parse_args()

    ok = True

    # stream start times
    pr = subprocess.run([args.ffprobe, "-v", "error", "-show_entries", "stream=index,start_time",
                         "-of", "json", args.video], capture_output=True, text=True)
    for st in json.loads(pr.stdout)["streams"]:
        start = float(st.get("start_time") or 0)
        if abs(start) > 0.001:
            ok = False
            print(f"FAIL stream {st['index']} start_time={start:+.4f}s (must be 0; "
                  f"re-encode picture with setpts=PTS-STARTPTS in the finish step)")
    if ok:
        print("stream start times: OK (both 0.000)")

    # detected cuts
    r = subprocess.run([args.ffmpeg, "-v", "info", "-i", args.video,
                        "-vf", f"select='gt(scene,{args.scene_threshold})',showinfo",
                        "-f", "null", "-"], capture_output=True, text=True)
    detected = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]

    booms = json.load(open(args.boom_map))["booms"]
    attacks = [b["attack"] for b in booms]

    print(f"{'expected':>9}  {'detected':>9}  {'attack':>8}  {'cut-vs-attack':>13}")
    for c in args.cuts:
        near = [d for d in detected if abs(d - c) < 0.017]
        if not near:
            ok = False
            print(f"{c:9.4f}  {'MISSING':>9}  boundary not detected on its frame")
            continue
        d = near[0]
        atk = min(attacks, key=lambda a: abs(a - d))
        delta = (d - atk) * 1000
        status = "OK" if -33.4 <= delta <= 5.0 else "FAIL"
        if status == "FAIL":
            ok = False
        print(f"{c:9.4f}  {d:9.4f}  {atk:8.3f}  {delta:+9.1f}ms  {status}")

    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
