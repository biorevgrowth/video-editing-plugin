"""Send a media file straight to Zernio's storage, before any post exists.

Large videos timed out in the old chain because the upload happened while
the post was being scheduled. Here the file goes first, through a presigned
URL (up to 5 GB, valid 1 hour), streamed in chunks with progress; the post is
created later with the returned public URL.
"""
from __future__ import annotations

import http.client
import mimetypes
import os
import urllib.parse
from typing import Callable, Optional

MAX_BYTES = 5 * 1024 ** 3
CHUNK = 1024 * 1024
PUT_TIMEOUT = 300  # seconds of silence allowed per chunk, not for the whole file

EXTRA_TYPES = {".mov": "video/quicktime", ".mp4": "video/mp4", ".webm": "video/webm",
               ".webp": "image/webp", ".gif": "image/gif", ".pdf": "application/pdf"}


class UploadError(Exception):
    pass


def content_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in EXTRA_TYPES:
        return EXTRA_TYPES[ext]
    guess, _ = mimetypes.guess_type(path)
    if not guess:
        raise UploadError(f"unknown file type for {os.path.basename(path)}")
    return guess


def media_type(path: str) -> str:
    """The `type` value for mediaItems: image, video, gif or document."""
    ctype = content_type(path)
    if ctype == "image/gif":
        return "gif"
    if ctype.startswith("image/"):
        return "image"
    if ctype.startswith("video/"):
        return "video"
    return "document"


def put_file(upload_url: str, path: str, ctype: str,
             progress: Optional[Callable[[int, int], None]] = None,
             connection_factory=None) -> None:
    """Stream a file to a presigned PUT URL."""
    size = os.path.getsize(path)
    parts = urllib.parse.urlsplit(upload_url)
    target = parts.path + ("?" + parts.query if parts.query else "")
    if connection_factory is None:
        factory = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        conn = factory(parts.netloc, timeout=PUT_TIMEOUT)
    else:
        conn = connection_factory(parts)
    try:
        conn.putrequest("PUT", target, skip_accept_encoding=True)
        conn.putheader("Content-Type", ctype)
        conn.putheader("Content-Length", str(size))
        conn.endheaders()
        sent = 0
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(CHUNK)
                if not chunk:
                    break
                conn.send(chunk)
                sent += len(chunk)
                if progress:
                    progress(sent, size)
        reply = conn.getresponse()
        body = reply.read()
        if reply.status not in (200, 201, 204):
            raise UploadError(f"storage refused the upload: HTTP {reply.status} {body[:200]!r}")
    finally:
        conn.close()


def upload(api, path: str, progress: Optional[Callable[[int, int], None]] = None,
           connection_factory=None) -> dict:
    """Presign, stream the file, return {'url': publicUrl, 'type': ...}."""
    if not os.path.isfile(path):
        raise UploadError(f"file not found: {path}")
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise UploadError(f"{os.path.basename(path)} is {size / 1024 ** 3:.1f} GB; Zernio's limit is 5 GB")
    ctype = content_type(path)
    signed = api.presign(os.path.basename(path), ctype, size)
    if not signed.get("uploadUrl") or not signed.get("publicUrl"):
        raise UploadError("Zernio's presign reply had no uploadUrl or publicUrl")
    put_file(signed["uploadUrl"], path, ctype, progress=progress, connection_factory=connection_factory)
    return {"url": signed["publicUrl"], "type": media_type(path)}
