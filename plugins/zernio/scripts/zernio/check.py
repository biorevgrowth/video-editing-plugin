"""Check a parsed draft against the client's setup, the platforms' rules and the live queue.

`check_local` needs no network. `check_queue` compares with the client's
Zernio queue. `build_body` turns one post into the POST /posts body.
"""
from __future__ import annotations

import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from . import api as zapi
from . import draft as zdraft
from . import limits, media

TAG_PREFIX = "zp"


def post_tag(client: str, post_id: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", f"{TAG_PREFIX}-{client}-{post_id}".lower()).strip("-")


def local_when(d: zdraft.Draft, post: zdraft.Post) -> str:
    hour, minute = post.time or (0, 0)
    return f"{d.date}T{hour:02d}:{minute:02d}:00"


def resolve_media(d: zdraft.Draft, item: str) -> Tuple[str, bool]:
    """(path or url, is_url)."""
    if item.lower().startswith("https://"):
        return item, True
    base = os.path.dirname(os.path.abspath(d.path))
    return os.path.normpath(os.path.join(base, item)), False


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def check_local(d: zdraft.Draft, client: Dict, now: Optional[datetime] = None) -> Tuple[List[str], List[str]]:
    """(problems, warnings). Problems stop the upload; warnings are shown."""
    problems = list(d.problems)
    warnings: List[str] = []
    now = now or datetime.now(timezone.utc)
    tz = d.timezone or client.get("timezone")
    if d.client and d.client != client.get("client"):
        problems.append(f"top block: client '{d.client}' does not match the client file '{client.get('client')}'")
    accounts = client.get("accounts", {})
    ids = Counter(p.id for p in d.posts if p.id)
    for pid, n in ids.items():
        if n > 1:
            problems.append(f"id '{pid}' is used {n} times in this file")
    per_account_hour: Counter = Counter()
    for p in d.posts:
        where = f"post {p.number} ({p.id or 'no id'})"
        for platform in p.platforms:
            if platform not in accounts:
                problems.append(f"{where}: {platform} is not connected for this client; run /zernio:setup")
        if p.time and d.date and tz:
            try:
                when = zapi.scheduled_instant(local_when(d, p), tz)
                if when < now + timedelta(minutes=zapi.MIN_LEAD_MINUTES):
                    problems.append(f"{where}: {local_when(d, p)} {tz} is in the past or under "
                                    f"{zapi.MIN_LEAD_MINUTES} minutes away; Zernio would publish it at once")
                for platform in p.platforms:
                    acc = accounts.get(platform, {}).get("accountId")
                    if acc:
                        per_account_hour[(acc, when.replace(minute=0, second=0))] += 1
            except (ValueError, zapi.UnsafePost) as err:
                problems.append(f"{where}: time could not be read ({err})")
        # first comment must not leak into any text
        for platform in p.platforms:
            comment = zdraft.first_comment_for(p, platform)
            texts = [zdraft.text_for(p, platform)] + (p.x_thread if platform == "twitter" else [])
            if comment and any(_norm(comment) in _norm(t) for t in texts if t):
                problems.append(f"{where}: the first comment for {platform} also appears in the post text")
        if (p.first_comment or p.first_comment_by_platform) and not any(
                pl in zdraft.FIRST_COMMENT_PLATFORMS for pl in p.platforms):
            warnings.append(f"{where}: has a first comment but no Facebook, Instagram or LinkedIn; it will not be posted")
        _check_media(d, p, where, problems)
        if "twitter" in p.platforms:
            _check_x(p, client, where, problems)
        for platform in p.platforms:
            if not zdraft.text_for(p, platform) and not (platform == "twitter" and p.x_thread):
                problems.append(f"{where}: no text for {platform}")
    for (acc, hour), n in per_account_hour.items():
        if n > limits.POSTS_PER_HOUR_PER_ACCOUNT:
            warnings.append(f"{n} posts in one hour on account {acc}; Zernio holds any over "
                            f"{limits.POSTS_PER_HOUR_PER_ACCOUNT} until the next hour")
    return problems, warnings


def _check_media(d, p, where, problems) -> None:
    kinds = []
    for item in p.media:
        target, is_url = resolve_media(d, item)
        if is_url:
            kinds.append(("url", 0, target))
            continue
        if not os.path.isfile(target):
            problems.append(f"{where}: media file not found: {item}")
            continue
        try:
            kind = media.media_type(target)
        except media.UploadError as err:
            problems.append(f"{where}: {err}")
            continue
        kinds.append((kind, os.path.getsize(target), item))
    for platform in p.platforms:
        rules = limits.PLATFORMS.get(platform)
        if not rules:
            continue
        if rules["needs_media"] and not p.media:
            problems.append(f"{where}: {platform} needs an image or video")
        if rules["max_items"] and len(p.media) > rules["max_items"]:
            problems.append(f"{where}: {platform} takes at most {rules['max_items']} media items, not {len(p.media)}")
        for kind, size, name in kinds:
            if kind == "video":
                cap = rules["video_max"]
                if cap is None:
                    problems.append(f"{where}: {platform} does not take video ({name})")
                elif size > min(cap, limits.STORAGE_MAX):
                    problems.append(f"{where}: {name} is {size / limits.MB:.0f} MB, over {platform}'s "
                                    f"{min(cap, limits.STORAGE_MAX) / limits.MB:.0f} MB")
            elif kind in ("image", "gif") and size > (limits.X_GIF_MAX if (kind == "gif" and platform == "twitter")
                                                    else rules["image_max"]):
                problems.append(f"{where}: {name} is {size / limits.MB:.1f} MB, over {platform}'s image limit")


def _check_x(p, client, where, problems) -> None:
    cap = limits.X_LIMIT_PREMIUM if client.get("xPremium") else limits.X_LIMIT_FREE
    parts = p.x_thread or [zdraft.text_for(p, "twitter")]
    for n, part in enumerate(parts, 1):
        length = limits.x_length(part)
        if length > cap:
            label = f"thread part {n}" if p.x_thread else "X text"
            problems.append(f"{where}: {label} is {length} characters by X's count (limit {cap}); "
                            "shorten it, add a '### x' version, or split it into an '### x thread'")
    if len(p.media) > 1:
        kinds = []
        for item in p.media:
            try:
                kinds.append(media.media_type(item.split("?")[0]))
            except media.UploadError:
                kinds.append("unknown")
        if "video" in kinds or "gif" in kinds:
            problems.append(f"{where}: X takes up to 20 images, or 1 video, or 1 GIF, not a mix")


def check_queue(d: zdraft.Draft, client: Dict, existing: List[Dict], skip_existing: bool = False) -> Tuple[List[str], List[str]]:
    """Compare with posts already in the client's Zernio queue (GET /posts, view=summary)."""
    problems, skipped = [], []
    tags = {}
    for post in existing:
        for tag in post.get("tags") or []:
            tags[tag] = post
    x_account = client.get("accounts", {}).get("twitter", {}).get("accountId")
    x_texts = []
    for post in existing:
        for pl in post.get("platforms") or []:
            if pl.get("platform") == "twitter" and (not x_account or pl.get("accountId") in (x_account, None)):
                x_texts.append(_norm(post.get("content", "")))
    for p in d.posts:
        found = tags.get(post_tag(client["client"], p.id))
        if found:
            if skip_existing:
                skipped.append(p.id)
            else:
                problems.append(f"post {p.number} ({p.id}): already in Zernio as {found.get('_id')} "
                                f"({found.get('status')}); remove it from the file or rerun with skip-existing")
            continue
        if "twitter" in p.platforms:
            first = _norm(p.x_thread[0] if p.x_thread else zdraft.text_for(p, "twitter"))
            if first and first in x_texts:
                problems.append(f"post {p.number} ({p.id}): the same X text is already queued or posted; "
                                "X rejects repeats within 24 hours")
    return problems, skipped


def build_body(d: zdraft.Draft, p: zdraft.Post, client: Dict, media_items: List[Dict],
               as_draft: bool = False) -> Dict:
    tz = d.timezone or client["timezone"]
    targets = []
    for platform in p.platforms:
        entry: Dict = {"platform": platform, "accountId": client["accounts"][platform]["accountId"]}
        custom = p.text_by_platform.get(platform)
        if custom:
            entry["customContent"] = custom
        data: Dict = {}
        comment = zdraft.first_comment_for(p, platform)
        if comment:
            data["firstComment"] = comment
        if platform == "twitter" and p.x_thread:
            data["threadItems"] = [{"content": part} for part in p.x_thread]
        if data:
            entry["platformSpecificData"] = data
        targets.append(entry)
    body: Dict = {
        "content": p.text or (p.x_thread[0] if p.x_thread else next(iter(p.text_by_platform.values()), "")),
        "platforms": targets,
        "scheduledFor": local_when(d, p),
        "timezone": tz,
        "tags": ["zernio-plugin", post_tag(client["client"], p.id)],
    }
    if media_items:
        body["mediaItems"] = media_items
    if as_draft:
        body["isDraft"] = True
    elif client.get("requiresApproval"):
        body["requiresApproval"] = True
    return body
