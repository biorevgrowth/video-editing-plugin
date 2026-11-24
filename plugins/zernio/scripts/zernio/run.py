"""The upload flow: prepare, plan, upload, verify.

Order matters:
1. local checks and the queue check (nothing sent);
2. media files go to storage first (large video included);
3. Zernio validates every post body; one failure stops the run with no post created;
4. posts are created one by one, each with its own Idempotency-Key, and the
   result file is rewritten after each, so a stopped run shows exactly what exists;
5. read-back compares what Zernio holds with what was sent.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

from . import check as zcheck
from . import clientcfg
from . import draft as zdraft
from . import media


def load_draft(path: str) -> zdraft.Draft:
    with open(path, encoding="utf-8") as handle:
        return zdraft.parse(handle.read(), path=path)


def prepare(path: str, cwd: str = ".", now=None):
    """(draft, client or None, problems, warnings)."""
    d = load_draft(path)
    if not d.client:
        return d, None, list(d.problems), []
    try:
        client = clientcfg.load(d.client, cwd=cwd)
    except clientcfg.ConfigError as err:
        return d, None, list(d.problems) + [str(err)], []
    problems, warnings = zcheck.check_local(d, client, now=now)
    return d, client, problems, warnings


def queue_window(d: zdraft.Draft):
    day = date.fromisoformat(d.date)
    return (day - timedelta(days=1)).isoformat(), (day + timedelta(days=2)).isoformat()


def fetch_queue(api, d: zdraft.Draft, client: Dict) -> List[Dict]:
    start, end = queue_window(d)
    return api.list_posts(profileId=client["profileId"], fromDate=start, toDate=end)


def plan(d: zdraft.Draft, client: Dict, skip=()) -> List[Dict]:
    rows = []
    for p in d.posts:
        if p.id in skip:
            continue
        rows.append({
            "id": p.id,
            "when": f"{zcheck.local_when(d, p)} {d.timezone or client['timezone']}",
            "platforms": [f"{pl} @{client['accounts'][pl].get('username') or client['accounts'][pl]['accountId']}"
                          for pl in p.platforms if pl in client["accounts"]],
            "media": p.media,
            "firstComments": {pl: zdraft.first_comment_for(p, pl) for pl in p.platforms
                              if zdraft.first_comment_for(p, pl)},
            "xThreadParts": len(p.x_thread),
            "text": (p.text or (p.x_thread[0] if p.x_thread else ""))[:120],
        })
    return rows


def result_path(draft_path: str) -> str:
    root, _ = os.path.splitext(draft_path)
    return root + ".zernio-result.json"


def _write(path: str, data: Dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)


def upload(api, d: zdraft.Draft, client: Dict, skip=(), say: Callable[[str], None] = print,
           progress: Optional[Callable[[str, int, int], None]] = None, out_path: Optional[str] = None,
           as_draft: bool = False) -> Dict:
    out_path = out_path or result_path(d.path)
    posts = [p for p in d.posts if p.id not in skip]
    result = {"draft": os.path.abspath(d.path), "client": client["client"], "profileId": client["profileId"],
              "stage": "media", "posts": [], "skipped": list(skip), "validationErrors": [],
              "asDraft": as_draft}
    _write(out_path, result)

    # 2. media first
    uploaded: Dict[str, Dict] = {}
    for p in posts:
        for item in p.media:
            target, is_url = zcheck.resolve_media(d, item)
            if target in uploaded:
                continue
            if is_url:
                uploaded[target] = {"url": target, "type": media.media_type(target.split("?")[0])}
                continue
            size = os.path.getsize(target)
            say(f"uploading {item} ({size / 1024 / 1024:.1f} MB)")
            cb = (lambda sent, total, name=item: progress(name, sent, total)) if progress else None
            uploaded[target] = media.upload(api, target, progress=cb)

    bodies = []
    for p in posts:
        items = [uploaded[zcheck.resolve_media(d, m)[0]] for m in p.media]
        bodies.append((p, zcheck.build_body(d, p, client, items, as_draft=as_draft)))

    # 3. Zernio validates everything before anything is created
    result["stage"] = "validate"
    for p, body in bodies:
        verdict = api.validate_post(body, allow_draft=as_draft)
        for err in verdict.get("errors") or []:
            result["validationErrors"].append(f"{p.id} {err.get('platform', '')}: {err.get('error', err)}")
        for warn in verdict.get("warnings") or []:
            say(f"Zernio warning, {p.id} {warn.get('platform', '')}: {warn.get('warning', warn)}")
    if result["validationErrors"]:
        result["stage"] = "stopped: validation"
        _write(out_path, result)
        return result

    # 4. create, recording each post as it lands
    result["stage"] = "create"
    for p, body in bodies:
        key = str(uuid.uuid4())
        entry = {"id": p.id, "idempotencyKey": key, "sent": body}
        result["posts"].append(entry)
        _write(out_path, result)
        post = api.create_post(body, idempotency_key=key, allow_draft=as_draft)
        entry["postId"] = post.get("_id") or post.get("postId")
        entry["status"] = post.get("status")
        entry["scheduledForUtc"] = post.get("scheduledFor")
        _write(out_path, result)
        say(f"{'saved draft' if as_draft else 'scheduled'} {p.id} as {entry['postId']} ({entry['status']})")
    result["stage"] = "created"
    _write(out_path, result)
    return result


def _account_id(target: Dict):
    """Zernio returns accountId as an id string or as the full account object."""
    acc = target.get("accountId")
    if isinstance(acc, dict):
        return acc.get("_id") or acc.get("id")
    return acc or (target.get("account") or {}).get("_id")


def verify(api, result: Dict) -> List[Dict]:
    """Read every created post back and compare with what was sent."""
    report = []
    for entry in result.get("posts", []):
        row = {"id": entry["id"], "postId": entry.get("postId"), "problems": []}
        if not entry.get("postId"):
            row["problems"].append("no post id recorded: creation did not finish")
            report.append(row)
            continue
        live = api.get_post(entry["postId"])
        sent = entry["sent"]
        row["status"] = live.get("status")
        if (live.get("content") or "").strip() != (sent.get("content") or "").strip() and live.get("content") is not None:
            row["problems"].append("text in Zernio differs from the text sent")
        want = {(t["platform"], t["accountId"]) for t in sent["platforms"]}
        live_platforms = live.get("platforms") or []
        got = {(t.get("platform"), _account_id(t)) for t in live_platforms}
        missing = sorted(pl for pl, acc in want if (pl, acc) not in got)
        if missing:
            row["problems"].append("missing or on a different account: " + ", ".join(missing))
        sent_comments = {t["platform"]: (t.get("platformSpecificData") or {}).get("firstComment")
                         for t in sent["platforms"]}
        for t in live_platforms:
            expected = sent_comments.get(t.get("platform"))
            stored = (t.get("platformSpecificData") or {}).get("firstComment")
            if expected and stored != expected:
                row["problems"].append(f"{t.get('platform')} first comment in Zernio differs from the one sent")
        if live.get("scheduledFor") and sent.get("scheduledFor"):
            from . import api as zapi
            want_at = zapi.scheduled_instant(sent["scheduledFor"], sent.get("timezone"))
            got_at = zapi.scheduled_instant(live["scheduledFor"], live.get("timezone") or "UTC")
            row["scheduledForUtc"] = got_at.isoformat()
            if want_at != got_at:
                row["problems"].append(f"Zernio holds {got_at.isoformat()}, but {sent['scheduledFor']} "
                                       f"{sent.get('timezone')} is {want_at.isoformat()}")
        if live.get("mediaItems") is not None and len(live["mediaItems"]) != len(sent.get("mediaItems") or []):
            row["problems"].append(f"{len(live['mediaItems'])} media items in Zernio, {len(sent.get('mediaItems') or [])} sent")
        row["platforms"] = [{"platform": t.get("platform"), "status": t.get("status"),
                             "error": t.get("errorMessage")} for t in live.get("platforms") or []]
        for t in row["platforms"]:
            if t["status"] in ("failed", "error"):
                row["problems"].append(f"{t['platform']} failed: {t['error']}")
        report.append(row)
    return report
