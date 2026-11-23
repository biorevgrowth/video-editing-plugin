"""Read a day's draft file (docs/draft-format.md) into posts.

Parsing reports problems with line numbers instead of stopping at the first,
so one run shows everything to fix.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# Names people write -> Zernio platform ids.
PLATFORM_NAMES = {
    "x": "twitter", "twitter": "twitter", "facebook": "facebook", "instagram": "instagram",
    "linkedin": "linkedin", "threads": "threads", "tiktok": "tiktok", "youtube": "youtube",
    "pinterest": "pinterest", "bluesky": "bluesky", "reddit": "reddit", "telegram": "telegram",
    "snapchat": "snapchat", "googlebusiness": "googlebusiness", "google business": "googlebusiness",
}
FIRST_COMMENT_PLATFORMS = ("facebook", "instagram", "linkedin")
FIELD = re.compile(r"^([a-z][a-z ]*?)\s*:\s*(.*)$", re.I)
POST_HEADING = re.compile(r"^##\s+Post\s+(\S+)\s*$", re.I)
SUB_HEADING = re.compile(r"^###\s+(.+?)\s*$")
TIME = re.compile(r"^(\d{1,2}):(\d{2})\s*([ap]\.?m\.?)?$", re.I)


@dataclass
class Post:
    number: str
    line: int
    id: str = ""
    time: Optional[Tuple[int, int]] = None
    platforms: List[str] = field(default_factory=list)
    media: List[str] = field(default_factory=list)
    media_set: bool = False
    first_comment: str = ""
    first_comment_by_platform: Dict[str, str] = field(default_factory=dict)
    text: str = ""
    text_by_platform: Dict[str, str] = field(default_factory=dict)
    x_thread: List[str] = field(default_factory=list)


@dataclass
class Draft:
    path: str
    client: str = ""
    date: str = ""
    timezone: str = ""
    posts: List[Post] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)


def platform_id(name: str) -> Optional[str]:
    return PLATFORM_NAMES.get(name.strip().lower())


def parse_time(value: str) -> Optional[Tuple[int, int]]:
    m = TIME.match(value.strip())
    if not m:
        return None
    hour, minute, half = int(m.group(1)), int(m.group(2)), (m.group(3) or "").lower().replace(".", "")
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "pm" else 0)
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def _clean(lines: List[str]) -> str:
    text = "\n".join(lines).strip("\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def parse(text: str, path: str = "<draft>") -> Draft:
    draft = Draft(path=path)
    lines = text.splitlines()
    i = 0
    if lines and lines[0].strip() == "---":
        end = next((k for k in range(1, len(lines)) if lines[k].strip() == "---"), None)
        if end is None:
            draft.problems.append("line 1: the top block opens with --- but never closes")
            return draft
        for k in range(1, end):
            m = FIELD.match(lines[k].strip())
            if not m:
                if lines[k].strip():
                    draft.problems.append(f"line {k + 1}: not a 'name: value' line in the top block")
                continue
            key, value = m.group(1).lower().strip(), m.group(2).strip()
            if key in ("client", "date", "timezone"):
                setattr(draft, key, value)
            else:
                draft.problems.append(f"line {k + 1}: unknown top-block field '{key}'")
        i = end + 1
    for need in ("client", "date"):
        if not getattr(draft, need):
            draft.problems.append(f"top block: '{need}' is missing")
    if draft.date and not re.match(r"^\d{4}-\d{2}-\d{2}$", draft.date):
        draft.problems.append(f"top block: date '{draft.date}' must be YYYY-MM-DD")

    post: Optional[Post] = None
    section = "fields"  # fields -> text -> sub:<name>
    buffer: List[str] = []

    def flush():
        nonlocal buffer
        if post is None:
            buffer = []
            return
        if section == "text":
            post.text = _clean(buffer)
        elif section.startswith("sub:"):
            name = section[4:]
            if name == "x thread":
                parts, cur = [], []
                for row in buffer:
                    if row.strip() == "---":
                        parts.append(_clean(cur)); cur = []
                    else:
                        cur.append(row)
                parts.append(_clean(cur))
                post.x_thread = [p for p in parts if p]
            else:
                pid = platform_id(name)
                if pid:
                    post.text_by_platform[pid] = _clean(buffer)
        buffer = []

    for k in range(i, len(lines)):
        raw = lines[k]
        heading = POST_HEADING.match(raw.strip())
        if heading:
            flush()
            post = Post(number=heading.group(1), line=k + 1)
            draft.posts.append(post)
            section = "fields"
            continue
        sub = SUB_HEADING.match(raw.strip())
        if sub and post is not None:
            flush()
            name = sub.group(1).strip().lower()
            if name != "x thread" and not platform_id(name):
                draft.problems.append(f"line {k + 1}: '### {sub.group(1)}' is not a platform or 'x thread'")
            section = "sub:" + name
            continue
        if post is None:
            if raw.strip():
                draft.problems.append(f"line {k + 1}: text before the first '## Post' heading")
            continue
        if section == "fields":
            if not raw.strip():
                section = "text"
                continue
            m = FIELD.match(raw.strip())
            if not m:
                draft.problems.append(f"line {k + 1}: post {post.number}: expected 'name: value' "
                                      "(leave a blank line before the post text)")
                continue
            _set_field(draft, post, m.group(1).lower().strip(), m.group(2).strip(), k + 1)
        else:
            buffer.append(raw)
    flush()
    if not draft.posts:
        draft.problems.append("no '## Post' headings found")
    for p in draft.posts:
        _check_required(draft, p)
    return draft


def _set_field(draft: Draft, post: Post, key: str, value: str, line: int) -> None:
    where = f"line {line}: post {post.number}"
    if key == "id":
        post.id = value
    elif key == "time":
        post.time = parse_time(value)
        if post.time is None:
            draft.problems.append(f"{where}: time '{value}' must look like 9:00 AM or 09:00")
    elif key == "platforms":
        for name in [v for v in (s.strip() for s in value.split(",")) if v]:
            pid = platform_id(name)
            if not pid:
                draft.problems.append(f"{where}: unknown platform '{name}'")
            elif pid not in post.platforms:
                post.platforms.append(pid)
    elif key == "media":
        post.media = [] if value.lower() == "none" else [v.strip() for v in value.split(",") if v.strip()]
        post.media_set = True
    elif key == "first comment":
        post.first_comment = value
    elif key.startswith("first comment "):
        pid = platform_id(key[len("first comment "):])
        if pid in FIRST_COMMENT_PLATFORMS:
            post.first_comment_by_platform[pid] = value
        else:
            draft.problems.append(f"{where}: first comments work on Facebook, Instagram and LinkedIn only")
    else:
        draft.problems.append(f"{where}: unknown field '{key}'")


def _check_required(draft: Draft, post: Post) -> None:
    where = f"line {post.line}: post {post.number}"
    if not post.id:
        draft.problems.append(f"{where}: 'id' is missing")
    if post.time is None and not any(p.startswith(f"line") and "time '" in p and f"post {post.number}" in p
                                     for p in draft.problems):
        draft.problems.append(f"{where}: 'time' is missing")
    if not post.platforms:
        draft.problems.append(f"{where}: 'platforms' is missing")
    if not post.media_set:
        draft.problems.append(f"{where}: 'media' is missing (write 'media: none' for a text post)")
    has_text = post.text or post.text_by_platform or post.x_thread
    if not has_text:
        draft.problems.append(f"{where}: no post text")


def first_comment_for(post: Post, platform: str) -> str:
    if platform not in FIRST_COMMENT_PLATFORMS:
        return ""
    return post.first_comment_by_platform.get(platform, post.first_comment)


def text_for(post: Post, platform: str) -> str:
    return post.text_by_platform.get(platform, post.text)
