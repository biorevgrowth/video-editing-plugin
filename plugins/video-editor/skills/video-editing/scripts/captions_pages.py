"""Normalized transcript -> caption pages JSON for the Remotion finishing pass.

Groups word-timestamped transcript words into short caption pages and attaches
per-word tokens so a renderer can highlight the currently spoken word. Output
feeds the `video-finish` composition's `pages` prop directly.

Usage:
  python3 captions_pages.py NORMALIZED_TRANSCRIPT.json OUT_PAGES.json \
      [--max-words 3] [--max-chars 18] [--gap-break 0.45] [--hold 0.12] \
      [--render-png DIR --width 576 --height 1024]   # PIL fallback, no Remotion

Grouping rules (proven on a client founder video, 85 pages / 206 words):
page breaks on sentence end (. ? !), speech gap > --gap-break, --max-words,
or --max-chars; each page shows from its first word onset to last word end
+ --hold, clamped to the next page's start.

Page grouping is pure arithmetic and runs anywhere. Only the optional
--render-png fallback touches the host, drawing with the system Arial Bold
(`caption_font`): macOS's `Arial Bold.ttf` or Windows' `arialbd.ttf`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

#: The bold face the PNG fallback draws with. Arial Bold ships with both macOS
#: and Windows, so the fallback needs no download on either host. Windows is
#: not always installed on C:, so %SystemRoot% is tried before the default.
MACOS_FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
WINDOWS_FONT = "C:/Windows/Fonts/arialbd.ttf"
CAPTION_FONT_SIZE = 42


def caption_font() -> str:
    """The system Arial Bold for the PNG fallback, or an actionable failure."""
    if sys.platform.startswith("win"):
        root = os.environ.get("SystemRoot")
        candidates = [WINDOWS_FONT]
        if root:
            windows_root = root.replace("\\", "/").rstrip("/")
            candidates.insert(0, f"{windows_root}/Fonts/arialbd.ttf")
    else:
        candidates = [MACOS_FONT]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    raise SystemExit(
        "The caption PNG fallback needs Arial Bold and found none at: "
        + ", ".join(candidates)
        + ". Install Arial (it ships with macOS and Windows), or render "
        "captions with Remotion instead of --render-png."
    )


def build_pages(words: list[dict], max_words: int = 3, max_chars: int = 18,
                gap_break: float = 0.45, hold: float = 0.12) -> list[dict]:
    """Pure grouping; unit-tested."""
    groups: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            text_len = len(" ".join(x["text"] for x in cur + [w]))
            sentence_end = cur[-1]["text"].rstrip().endswith((".", "?", "!"))
            if sentence_end or gap > gap_break or len(cur) >= max_words \
                    or text_len > max_chars:
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)

    pages = []
    for i, g in enumerate(groups):
        end = g[-1]["end"] + hold
        if i + 1 < len(groups):
            end = min(end, groups[i + 1][0]["start"] - 0.02)
        pages.append({
            "text": " ".join(w["text"] for w in g),
            "start": round(g[0]["start"], 3),
            "end": round(end, 3),
            "tokens": [{"text": w["text"], "start": w["start"], "end": w["end"]}
                       for w in g],
        })
    return pages


def render_png(pages: list[dict], out_dir: Path, width: int, height: int) -> None:
    """PIL fallback for toolchains without Remotion: one transparent PNG per page
    plus a manifest, overlay-able with ffmpeg enable=between(t,..)."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(caption_font(), CAPTION_FONT_SIZE)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    baseline_y = int(height * 0.78)
    for i, page in enumerate(pages):
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        bbox = d.textbbox((0, 0), page["text"], font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (width - tw) // 2 - bbox[0]
        y = baseline_y - th // 2 - bbox[1]
        d.text((x + 2, y + 3), page["text"], font=font, fill=(0, 0, 0, 160))
        d.text((x, y), page["text"], font=font, fill=(255, 255, 255, 255),
               stroke_width=4, stroke_fill=(20, 14, 8, 230))
        name = f"cap{i:03d}.png"
        img.save(out_dir / name)
        manifest.append({"file": name, "text": page["text"],
                         "start": page["start"], "end": page["end"]})
    (out_dir / "_captions-manifest.json").write_text(
        json.dumps(manifest, indent=2))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcript")
    ap.add_argument("out_pages")
    ap.add_argument("--max-words", type=int, default=3)
    ap.add_argument("--max-chars", type=int, default=18)
    ap.add_argument("--gap-break", type=float, default=0.45)
    ap.add_argument("--hold", type=float, default=0.12)
    ap.add_argument("--render-png", default=None,
                    help="Also render PIL caption PNGs into this directory")
    ap.add_argument("--width", type=int, default=576)
    ap.add_argument("--height", type=int, default=1024)
    args = ap.parse_args(argv)

    data = json.loads(Path(args.transcript).read_text())
    pages = build_pages(data["words"], args.max_words, args.max_chars,
                        args.gap_break, args.hold)
    Path(args.out_pages).write_text(json.dumps(pages, indent=1))
    token_total = sum(len(p["tokens"]) for p in pages)
    print(json.dumps({"pages": len(pages), "tokens": token_total,
                      "words": len(data["words"])}))
    if token_total != len(data["words"]):
        print("WARNING: token count != word count — investigate", flush=True)
        return 1
    if args.render_png:
        render_png(pages, Path(args.render_png), args.width, args.height)
        print(f"PNG fallback rendered to {args.render_png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
