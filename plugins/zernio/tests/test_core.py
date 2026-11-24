"""Offline tests for the zernio plugin core. No network, no real key.

Run: python3 -m unittest discover -s plugins/zernio/tests
"""
from __future__ import annotations

import http.server
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

from zernio import api as zapi  # noqa: E402
from zernio import clientcfg, keys, media  # noqa: E402

KEY = "sk_test_SECRET_123"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(status, payload, headers=None):
    import email.message
    msg = email.message.Message()
    for k, v in (headers or {}).items():
        msg[k] = v
    return urllib.error.HTTPError("https://zernio.com/api/v1/x", status, "err", msg,
                                  io.BytesIO(json.dumps(payload).encode()))


class Recorder:
    """A transport that returns queued replies and records requests."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return FakeResponse(json.dumps(reply).encode())


def body(when="2026-12-01T09:00:00", tz="America/Chicago", **extra):
    data = {"content": "Hello", "scheduledFor": when, "timezone": tz,
            "platforms": [{"platform": "facebook", "accountId": "a1"}]}
    data.update(extra)
    return data


class SafetyTests(unittest.TestCase):
    def test_publish_now_is_refused(self):
        with self.assertRaises(zapi.UnsafePost):
            zapi.check_post_is_safe(body(publishNow=True), now=NOW)

    def test_missing_time_is_refused(self):
        b = body(); b.pop("scheduledFor")
        with self.assertRaises(zapi.UnsafePost):
            zapi.check_post_is_safe(b, now=NOW)

    def test_past_time_is_refused(self):
        # 09:00 Chicago on Dec 1 is 15:00 UTC; "now" is 16:00 UTC.
        with self.assertRaises(zapi.UnsafePost):
            zapi.check_post_is_safe(body(), now=NOW + timedelta(hours=4))

    def test_less_than_fifteen_minutes_is_refused(self):
        with self.assertRaises(zapi.UnsafePost):
            zapi.check_post_is_safe(body(), now=datetime(2026, 12, 1, 14, 50, tzinfo=timezone.utc))

    def test_future_time_passes_and_timezone_is_applied(self):
        zapi.check_post_is_safe(body(), now=datetime(2026, 12, 1, 14, 40, tzinfo=timezone.utc))
        self.assertEqual(zapi.scheduled_instant("2026-12-01T09:00:00", "America/Chicago"),
                         datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc))

    def test_draft_only_when_asked(self):
        with self.assertRaises(zapi.UnsafePost):
            zapi.check_post_is_safe(body(isDraft=True), now=NOW - timedelta(days=1))
        zapi.check_post_is_safe(body(isDraft=True), now=NOW - timedelta(days=1), allow_draft=True)
        with self.assertRaises(zapi.UnsafePost):  # draft mode never sends a non-draft
            zapi.check_post_is_safe(body(), now=NOW - timedelta(days=1), allow_draft=True)
        with self.assertRaises(zapi.UnsafePost):  # the 15-minute rule still applies to drafts
            zapi.check_post_is_safe(body(isDraft=True), now=NOW + timedelta(hours=4), allow_draft=True)

    def test_missing_account_is_refused(self):
        with self.assertRaises(zapi.UnsafePost):
            zapi.check_post_is_safe(body(platforms=[{"platform": "x"}]), now=NOW)


class ClientTests(unittest.TestCase):
    def test_retry_reuses_the_same_idempotency_key(self):
        t = Recorder([http_error(503, {"error": "busy"}),
                      {"post": {"_id": "p1", "status": "scheduled"}}])
        z = zapi.Zernio(KEY, transport=t, sleep=lambda s: None)
        post = z.create_post(body(), now=NOW - timedelta(days=1))
        self.assertEqual(post["_id"], "p1")
        keys_sent = {r.headers["Idempotency-key"] for r in t.requests}
        self.assertEqual(len(t.requests), 2)
        self.assertEqual(len(keys_sent), 1)

    def test_client_error_is_not_retried_and_hides_the_key(self):
        t = Recorder([http_error(400, {"error": {"code": "invalid", "message": f"bad key {KEY}"}})])
        z = zapi.Zernio(KEY, transport=t, sleep=lambda s: None)
        with self.assertRaises(zapi.ZernioError) as caught:
            z.profiles()
        self.assertEqual(len(t.requests), 1)
        self.assertNotIn(KEY, str(caught.exception))
        self.assertEqual(caught.exception.code, "invalid")

    def test_unsafe_post_never_reaches_the_network(self):
        t = Recorder([])
        z = zapi.Zernio(KEY, transport=t)
        with self.assertRaises(zapi.UnsafePost):
            z.create_post(body(publishNow=True), now=NOW)
        self.assertEqual(t.requests, [])

    def test_list_posts_follows_cursors(self):
        t = Recorder([{"posts": [{"_id": 1}], "pagination": {"nextCursor": "c2"}},
                      {"posts": [{"_id": 2}], "pagination": {}}])
        z = zapi.Zernio(KEY, transport=t)
        self.assertEqual([p["_id"] for p in z.list_posts(profileId="pf")], [1, 2])
        self.assertIn("cursor=c2", t.requests[1].full_url)


class KeyTests(unittest.TestCase):
    def test_op_reference_uses_op_read(self):
        calls = []

        class Proc:
            returncode, stdout, stderr = 0, KEY + "\n", ""

        def run(cmd, **kw):
            calls.append(cmd)
            return Proc()

        self.assertEqual(keys.resolve("op://Vault/Zernio/credential", run=run, which=lambda n: "/opt/op"), KEY)
        self.assertEqual(calls[0][:3], ["op", "read", "--no-newline"])

    def test_missing_op_says_how_to_install(self):
        with self.assertRaises(keys.KeyError_) as caught:
            keys.resolve("op://V/I/F", which=lambda n: None)
        self.assertIn("brew install 1password-cli", str(caught.exception))

    def test_keychain_reads_the_zernio_entry(self):
        calls = []

        class Proc:
            returncode, stdout, stderr = 0, KEY + "\n", ""

        def run(cmd, **kw):
            calls.append(cmd)
            return Proc()

        self.assertEqual(keys.resolve("keychain:zernio-acme", run=run, which=lambda n: "/usr/bin/security"), KEY)
        self.assertEqual(calls[0], ["security", "find-generic-password", "-s", "zernio-acme", "-a", "zernio", "-w"])

    def test_missing_keychain_entry_says_how_to_add_it(self):
        class Proc:
            returncode, stdout, stderr = 44, "", "could not be found"

        with self.assertRaises(keys.KeyError_) as caught:
            keys.resolve("keychain:zernio-acme", run=lambda cmd, **kw: Proc(), which=lambda n: "/usr/bin/security")
        self.assertIn("security add-generic-password -s zernio-acme -a zernio -w", str(caught.exception))

    def test_keychain_off_a_mac(self):
        with self.assertRaises(keys.KeyError_):
            keys.resolve("keychain:zernio-acme", which=lambda n: None)

    def test_env_fallback(self):
        self.assertEqual(keys.resolve("env:ZK", environ={"ZK": KEY}), KEY)
        with self.assertRaises(keys.KeyError_):
            keys.resolve("env:ZK", environ={})

    def test_a_raw_key_is_refused(self):
        with self.assertRaises(keys.KeyError_):
            keys.resolve(KEY)


class _PutHandler(http.server.BaseHTTPRequestHandler):
    received = {}

    def do_PUT(self):
        length = int(self.headers["Content-Length"])
        data = b""
        while len(data) < length:
            data += self.rfile.read(min(65536, length - len(data)))
        _PutHandler.received = {"bytes": data, "type": self.headers["Content-Type"]}
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class MediaTests(unittest.TestCase):
    def test_file_streams_to_presigned_url_then_returns_public_url(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), _PutHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "clip.mp4")
                payload = os.urandom(3 * media.CHUNK + 17)
                with open(path, "wb") as handle:
                    handle.write(payload)

                class FakeApi:
                    def presign(self, filename, ctype, size):
                        self.args = (filename, ctype, size)
                        return {"uploadUrl": f"http://127.0.0.1:{server.server_port}/temp/clip.mp4?sig=1",
                                "publicUrl": "https://media.zernio.com/temp/clip.mp4"}

                seen = []
                fake = FakeApi()
                result = media.upload(fake, path, progress=lambda s, t: seen.append(s))
            self.assertEqual(result, {"url": "https://media.zernio.com/temp/clip.mp4", "type": "video"})
            self.assertEqual(fake.args, ("clip.mp4", "video/mp4", len(payload)))
            self.assertEqual(_PutHandler.received["bytes"], payload)
            self.assertEqual(_PutHandler.received["type"], "video/mp4")
            self.assertEqual(seen[-1], len(payload))
            self.assertGreaterEqual(len(seen), 4)
        finally:
            server.shutdown()
            server.server_close()

    def test_media_types(self):
        self.assertEqual(media.media_type("a.MOV"), "video")
        self.assertEqual(media.media_type("a.jpg"), "image")
        self.assertEqual(media.media_type("a.gif"), "gif")


class ClientConfigTests(unittest.TestCase):
    def test_build_write_load_round_trip_in_brain_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "config", "clients", "acme"))
            data = clientcfg.build("acme", {"_id": "pf1", "name": "Acme"}, "op://V/I/F", "America/Chicago",
                                   {"facebook": {"_id": "fb1", "username": "acme"}})
            path = clientcfg.write(data, clientcfg.default_write_path("acme", cwd=tmp, environ={}))
            self.assertTrue(path.endswith(os.path.join("config", "clients", "acme", "zernio.json")))
            loaded = clientcfg.load("acme", cwd=tmp, environ={})
            self.assertEqual(loaded["accounts"]["facebook"]["accountId"], "fb1")

    def test_a_pasted_key_is_refused(self):
        bad = {"schemaVersion": 1, "client": "acme", "profileId": "p", "keyRef": KEY, "timezone": "UTC",
               "accounts": {"x": {"accountId": "a"}}}
        self.assertTrue(any("keyRef" in p for p in clientcfg.validate(bad)))

    def test_unset_client_says_run_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(clientcfg.ConfigError) as caught:
                clientcfg.load("nobody", cwd=tmp, environ={})
            self.assertIn("/zernio:setup", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
