"""Per-platform limits the check enforces before anything is uploaded.

Sources (checked 2026-11-23): X from docs.zernio.com/platforms/twitter;
Instagram carousel size from docs.zernio.com/platforms/instagram/posts; the
rest from Zernio's media limits table (docs.zernio.com media page, mirrored in
the BioRevGrowth brain at .claude/skills/late-api/rules/media.md). Text limits
are enforced here only where Zernio's docs state them (X); Zernio's own
validation, run before each post is created, catches the rest.
"""
from __future__ import annotations

import re

MB = 1024 * 1024
GB = 1024 * MB
STORAGE_MAX = 5 * GB  # presign limit; also caps platforms that allow more

# image_max, video_max (None = no video), max_items (None = not stated by Zernio; left to its
# validation), needs_media
PLATFORMS = {
    "twitter":        {"image_max": 5 * MB,  "video_max": 512 * MB, "max_items": 20, "needs_media": False},
    "instagram":      {"image_max": 8 * MB,  "video_max": 300 * MB, "max_items": 20, "needs_media": True},
    "facebook":       {"image_max": 10 * MB, "video_max": 4 * GB,   "max_items": 10, "needs_media": False},
    "linkedin":       {"image_max": 8 * MB,  "video_max": 5 * GB,   "max_items": 20, "needs_media": False},
    "tiktok":         {"image_max": 20 * MB, "video_max": 4 * GB,   "max_items": None, "needs_media": True},
    "youtube":        {"image_max": 2 * MB,  "video_max": STORAGE_MAX, "max_items": None, "needs_media": True},
    "threads":        {"image_max": 8 * MB,  "video_max": 1 * GB,   "max_items": 10, "needs_media": False},
    "pinterest":      {"image_max": 32 * MB, "video_max": 2 * GB,   "max_items": None, "needs_media": True},
    "bluesky":        {"image_max": 1 * MB,  "video_max": 50 * MB,  "max_items": 4,  "needs_media": False},
    "googlebusiness": {"image_max": 5 * MB,  "video_max": None,     "max_items": None, "needs_media": False},
    "reddit":         {"image_max": 20 * MB, "video_max": None,     "max_items": None, "needs_media": False},
    "telegram":       {"image_max": 10 * MB, "video_max": 50 * MB,  "max_items": None, "needs_media": False},
    "snapchat":       {"image_max": 20 * MB, "video_max": 500 * MB, "max_items": None, "needs_media": False},
}
X_LIMIT_FREE = 280
X_LIMIT_PREMIUM = 25000
X_GIF_MAX = 15 * MB
POSTS_PER_HOUR_PER_ACCOUNT = 25

URL = re.compile(r"https?://\S+", re.I)
# twitter-text v3: these code point ranges weigh 1; everything else weighs 2.
LIGHT = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
JOINERS = {0x200D, 0xFE0E, 0xFE0F}


def x_length(text: str) -> int:
    """Close to X's own count: a link is 23, an emoji or CJK character 2, Latin 1."""
    total = 0
    stripped = URL.sub("", text)
    total += 23 * len(URL.findall(text))
    prev_joined = False
    for ch in stripped:
        cp = ord(ch)
        if cp in JOINERS:
            prev_joined = cp == 0x200D
            continue
        if 0x1F3FB <= cp <= 0x1F3FF:  # skin tone joins the emoji before it
            continue
        if prev_joined:  # the second half of a joined emoji counts with the first
            prev_joined = False
            continue
        total += 1 if any(lo <= cp <= hi for lo, hi in LIGHT) else 2
    return total
