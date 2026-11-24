"""The only module that talks to Zernio.

Every endpoint and field used here is listed, with its source page, in
docs/zernio-api-notes.md. Python 3.9 standard library only.

Safety rules enforced here, whatever the caller sends:
- a post is always scheduled, or saved as a draft only when asked for
  (allow_draft); never publishNow, never a draft by omission;
- the scheduled time must be at least MIN_LEAD_MINUTES ahead, because
  Zernio publishes a past time immediately;
- a create is retried only with the same Idempotency-Key, so a timeout
  never produces a second copy of the post;
- the API key never appears in an error, a log line or a return value.
"""
from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Optional

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

BASE_URL = "https://zernio.com/api/v1"
MIN_LEAD_MINUTES = 15
TIMEOUT_SECONDS = 60
RETRY_STATUSES = (429, 500, 502, 503, 504)


class ZernioError(Exception):
    """A Zernio call that failed. Carries status, code and message, never the key."""

    def __init__(self, status: int, code: str, message: str, retry_after: Optional[float] = None):
        super().__init__(f"Zernio {status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after


class UnsafePost(ValueError):
    """A post body the plugin refuses to send."""


def scheduled_instant(scheduled_for: str, tz_name: Optional[str]) -> datetime:
    """The UTC instant Zernio will read from scheduledFor plus timezone."""
    text = scheduled_for.strip().replace(" ", "T", 1)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        if not tz_name:
            raise UnsafePost("scheduledFor has no offset and no timezone was given")
        if ZoneInfo is None:  # pragma: no cover
            raise UnsafePost("this Python has no zoneinfo; use Python 3.9 or newer")
        moment = moment.replace(tzinfo=ZoneInfo(tz_name))
    return moment.astimezone(timezone.utc)


def check_post_is_safe(body: Dict[str, Any], now: Optional[datetime] = None, allow_draft: bool = False) -> None:
    """Raise UnsafePost unless the body schedules a post (or, when asked, a draft) safely in the future."""
    if body.get("publishNow"):
        raise UnsafePost("publishNow is never sent: posts are always scheduled")
    if body.get("isDraft") and not allow_draft:
        raise UnsafePost("a draft was not asked for; use the draft option to save drafts")
    if allow_draft and body.get("isDraft") is not True:
        raise UnsafePost("draft mode needs isDraft true in the body")
    if not body.get("scheduledFor"):
        raise UnsafePost("scheduledFor is required (without it Zernio saves a draft)")
    if not body.get("platforms"):
        raise UnsafePost("platforms is required")
    for target in body["platforms"]:
        if not target.get("accountId"):
            raise UnsafePost(f"no accountId for {target.get('platform', '?')}")
        if target.get("scheduledFor"):
            raise UnsafePost("per-platform scheduledFor is not used by this plugin")
    when = scheduled_instant(body["scheduledFor"], body.get("timezone"))
    now = now or datetime.now(timezone.utc)
    if when < now + timedelta(minutes=MIN_LEAD_MINUTES):
        raise UnsafePost(
            f"scheduled for {when.isoformat()}, less than {MIN_LEAD_MINUTES} minutes from now; "
            "Zernio would publish it immediately or too soon. Pick a later time.")


Transport = Callable[[urllib.request.Request, float], Any]


def _default_transport(request: urllib.request.Request, timeout: float):
    return urllib.request.urlopen(request, timeout=timeout)


class Zernio:
    """A thin client. Pass `transport` in tests to avoid the network."""

    def __init__(self, api_key: str, base_url: str = BASE_URL, transport: Optional[Transport] = None,
                 sleep: Callable[[float], None] = time.sleep, max_attempts: int = 3):
        if not api_key:
            raise ValueError("no Zernio API key")
        self._key = api_key
        self._base = base_url.rstrip("/")
        self._transport = transport or _default_transport
        self._sleep = sleep
        self._attempts = max_attempts

    # ---- low level -------------------------------------------------------
    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None,
                 body: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None,
                 retry: bool = True) -> Any:
        url = self._base + path
        if params:
            clean = {k: v for k, v in params.items() if v is not None and v != ""}
            url += "?" + urllib.parse.urlencode(clean)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        all_headers = {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}
        if data is not None:
            all_headers["Content-Type"] = "application/json"
        all_headers.update(headers or {})
        attempts = self._attempts if retry else 1
        last: Optional[ZernioError] = None
        for attempt in range(1, attempts + 1):
            request = urllib.request.Request(url, data=data, method=method, headers=all_headers)
            try:
                with self._transport(request, TIMEOUT_SECONDS) as response:
                    raw = response.read()
                    return json.loads(raw.decode("utf-8")) if raw else {}
            except urllib.error.HTTPError as err:
                last = self._error_from_http(err)
                if err.code not in RETRY_STATUSES and not (err.code == 409 and last.code == "idempotency_conflict"):
                    raise last from None
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as err:
                reason = getattr(err, "reason", err)
                last = ZernioError(0, "network", str(reason))
            if attempt < attempts:
                wait = last.retry_after if last and last.retry_after else 2 ** attempt
                self._sleep(min(wait, 60))
        assert last is not None
        raise last

    def _error_from_http(self, err: urllib.error.HTTPError) -> ZernioError:
        code, message = "http_error", err.reason or ""
        try:
            payload = json.loads(err.read().decode("utf-8") or "{}")
            inner = payload.get("error", payload)
            if isinstance(inner, dict):
                code = str(inner.get("code") or inner.get("type") or code)
                message = str(inner.get("message") or inner.get("error") or message)
            elif isinstance(inner, str):
                message = inner
                code = str(payload.get("code") or payload.get("type") or code)
        except (ValueError, AttributeError):
            pass
        retry_after = None
        header = err.headers.get("Retry-After") if err.headers else None
        if header:
            try:
                retry_after = float(header)
            except ValueError:
                retry_after = None
        message = message.replace(self._key, "[key]") if self._key else message
        return ZernioError(err.code, code, message, retry_after)

    # ---- reads -----------------------------------------------------------
    def profiles(self) -> list:
        return self._request("GET", "/profiles").get("profiles", [])

    def accounts(self, profile_id: str) -> list:
        return self._request("GET", "/accounts", params={"profileId": profile_id}).get("accounts", [])

    def list_posts(self, **params: Any) -> list:
        """All pages of GET /posts for the given filters (profileId, fromDate, toDate, status, tags)."""
        params = dict(params)
        params.setdefault("view", "summary")
        params.setdefault("limit", 100)
        posts, cursor = [], None
        while True:
            page = self._request("GET", "/posts", params=dict(params, cursor=cursor))
            posts.extend(page.get("posts", []))
            cursor = (page.get("pagination") or {}).get("nextCursor")
            if not cursor:
                return posts

    def get_post(self, post_id: str) -> dict:
        reply = self._request("GET", f"/posts/{urllib.parse.quote(post_id)}")
        return reply.get("post", reply)

    # ---- writes ----------------------------------------------------------
    def validate_post(self, body: Dict[str, Any], allow_draft: bool = False) -> dict:
        """Zernio's own check of a post body. Creates nothing."""
        check_post_is_safe(body, allow_draft=allow_draft)
        return self._request("POST", "/tools/validate/post", body=body)

    def create_post(self, body: Dict[str, Any], idempotency_key: Optional[str] = None,
                    now: Optional[datetime] = None, allow_draft: bool = False) -> dict:
        """Schedule one post (or save it as a draft when allow_draft). The same Idempotency-Key
        is reused on every retry."""
        check_post_is_safe(body, now=now, allow_draft=allow_draft)
        key = idempotency_key or str(uuid.uuid4())
        reply = self._request("POST", "/posts", body=body, headers={"Idempotency-Key": key})
        post = reply.get("post", reply)
        post.setdefault("_idempotencyKey", key)
        return post

    def delete_post(self, post_id: str) -> dict:
        """Delete an unpublished post. Only the live test's clean-up calls this."""
        return self._request("DELETE", f"/posts/{urllib.parse.quote(post_id)}", retry=False)

    def presign(self, filename: str, content_type: str, size: Optional[int] = None) -> dict:
        body: Dict[str, Any] = {"filename": filename, "contentType": content_type}
        if size is not None:
            body["size"] = size
        return self._request("POST", "/media/presign", body=body)
