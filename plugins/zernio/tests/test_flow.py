"""Offline tests for the draft parser, the checks and the upload flow."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import zernio_cli  # noqa: E402
from zernio import check as zcheck  # noqa: E402
from zernio import draft as zdraft  # noqa: E402
from zernio import limits, run  # noqa: E402

BEFORE = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
CLIENT = {
    "schemaVersion": 1, "client": "acme-clinic", "profileId": "pf1", "keyRef": "env:ZK",
    "timezone": "America/Chicago", "xPremium": False, "requiresApproval": False,
    "accounts": {"facebook": {"accountId": "fb1", "username": "acme"},
                 "instagram": {"accountId": "ig1", "username": "acme"},
                 "linkedin": {"accountId": "li1", "username": "acme"},
                 "twitter": {"accountId": "x1", "username": "acme"},
                 "tiktok": {"accountId": "tt1", "username": "acme"}},
}


def example_from_doc() -> str:
    with open(os.path.join(ROOT, "docs", "draft-format.md"), encoding="utf-8") as handle:
        doc = handle.read()
    return re.search(r"```markdown\n(.*?)```", doc, re.S).group(1)


class Workspace:
    """A temp folder with the doc's example draft and its media files."""

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        os.makedirs(os.path.join(root, "images")); os.makedirs(os.path.join(root, "video"))
        with open(os.path.join(root, "images", "winter-hours.jpg"), "wb") as h:
            h.write(b"\xff\xd8" + b"0" * 1000)
        with open(os.path.join(root, "video", "tour.mp4"), "wb") as h:
            h.write(b"0" * 5000)
        self.path = os.path.join(root, "2026-12-01.md")
        with open(self.path, "w", encoding="utf-8") as h:
            h.write(example_from_doc())
        return self

    def __exit__(self, *exc):
        self.tmp.cleanup()


class ParserTests(unittest.TestCase):
    def test_the_documented_example_parses_cleanly(self):
        d = zdraft.parse(example_from_doc())
        self.assertEqual(d.problems, [])
        self.assertEqual([p.id for p in d.posts], ["d1-p1", "d1-p2", "d1-p3"])
        p1, p2, p3 = d.posts
        self.assertEqual(p1.time, (9, 0))
        self.assertEqual(p1.platforms, ["facebook", "instagram", "linkedin"])
        self.assertIn("linkedin", p1.text_by_platform)
        self.assertNotIn("Book online", p1.text)
        self.assertEqual(p2.platforms, ["twitter"])
        self.assertEqual(len(p2.x_thread), 4)
        self.assertEqual(p2.time, (12, 30))
        self.assertEqual(p3.media, ["video/tour.mp4"])

    def test_every_problem_is_listed_at_once(self):
        d = zdraft.parse("---\nclient: acme\n---\n\n## Post 1\ntime: 25:00\nplatforms: myspace\n\nHi\n")
        joined = " | ".join(d.problems)
        for needle in ("'date' is missing", "time '25:00'", "unknown platform 'myspace'", "'id' is missing",
                       "'media' is missing"):
            self.assertIn(needle, joined)


class XCountTests(unittest.TestCase):
    def test_links_count_23_and_emoji_2(self):
        self.assertEqual(limits.x_length("hi https://example.com/a/very/long/path?with=query"), 3 + 23)
        self.assertEqual(limits.x_length("ok 👍"), 3 + 2)
        self.assertEqual(limits.x_length("👍🏽"), 2)            # skin tone joins
        self.assertEqual(limits.x_length("👨‍👩‍👧"), 2)        # joined family counts once
        self.assertEqual(limits.x_length("日本"), 4)


class CheckTests(unittest.TestCase):
    def test_example_passes_local_checks(self):
        with Workspace() as w:
            d = run.load_draft(w.path)
            problems, _ = zcheck.check_local(d, CLIENT, now=BEFORE)
        self.assertEqual(problems, [])

    def test_too_soon_is_stopped(self):
        with Workspace() as w:
            d = run.load_draft(w.path)
            problems, _ = zcheck.check_local(d, CLIENT, now=datetime(2026, 12, 1, 14, 50, tzinfo=timezone.utc))
        self.assertTrue(any("d1-p1" in p and "15 minutes" in p for p in problems))

    def test_first_comment_leak_is_stopped(self):
        text = example_from_doc().replace("Walk-ins are welcome before noon.",
                                          "Walk-ins are welcome before noon. Book online: https://acme.example/book")
        with Workspace() as w:
            with open(w.path, "w", encoding="utf-8") as h:
                h.write(text)
            problems, _ = zcheck.check_local(run.load_draft(w.path), CLIENT, now=BEFORE)
        self.assertTrue(any("first comment for facebook also appears" in p for p in problems))

    def test_x_over_280_and_premium(self):
        long = "word " * 70  # 350 characters
        text = example_from_doc().replace("Three things to bring to your first visit.", long.strip())
        with Workspace() as w:
            with open(w.path, "w", encoding="utf-8") as h:
                h.write(text)
            d = run.load_draft(w.path)
            free, _ = zcheck.check_local(d, CLIENT, now=BEFORE)
            premium, _ = zcheck.check_local(d, dict(CLIENT, xPremium=True), now=BEFORE)
        self.assertTrue(any("thread part 1" in p and "limit 280" in p for p in free))
        self.assertFalse(any("limit" in p for p in premium))

    def test_platform_not_connected_and_instagram_needs_media(self):
        client = dict(CLIENT, accounts={k: v for k, v in CLIENT["accounts"].items() if k != "linkedin"})
        text = example_from_doc().replace("media: images/winter-hours.jpg", "media: none")
        with Workspace() as w:
            with open(w.path, "w", encoding="utf-8") as h:
                h.write(text)
            problems, _ = zcheck.check_local(run.load_draft(w.path), client, now=BEFORE)
        self.assertTrue(any("linkedin is not connected" in p for p in problems))
        self.assertTrue(any("instagram needs an image or video" in p for p in problems))

    def test_queue_duplicates(self):
        with Workspace() as w:
            d = run.load_draft(w.path)
        existing = [{"_id": "old1", "status": "scheduled", "tags": [zcheck.post_tag("acme-clinic", "d1-p1")],
                     "content": "x", "platforms": []},
                    {"_id": "old2", "status": "published", "tags": [],
                     "content": "Three things to bring to your first visit.",
                     "platforms": [{"platform": "twitter", "accountId": "x1"}]}]
        problems, skipped = zcheck.check_queue(d, CLIENT, existing)
        self.assertTrue(any("d1-p1" in p and "already in Zernio" in p for p in problems))
        self.assertTrue(any("d1-p2" in p and "same X text" in p for p in problems))
        problems2, skipped2 = zcheck.check_queue(d, CLIENT, existing[:1], skip_existing=True)
        self.assertEqual((problems2, skipped2), ([], ["d1-p1"]))

    def test_body_uses_configured_accounts_and_never_publishes_now(self):
        with Workspace() as w:
            d = run.load_draft(w.path)
        body = zcheck.build_body(d, d.posts[0], CLIENT, [{"url": "https://m/x.jpg", "type": "image"}])
        self.assertEqual({t["platform"]: t["accountId"] for t in body["platforms"]},
                         {"facebook": "fb1", "instagram": "ig1", "linkedin": "li1"})
        self.assertNotIn("publishNow", body)
        self.assertEqual(body["scheduledFor"], "2026-12-01T09:00:00")
        self.assertEqual(body["timezone"], "America/Chicago")
        li = next(t for t in body["platforms"] if t["platform"] == "linkedin")
        self.assertIn("customContent", li)
        self.assertEqual(li["platformSpecificData"]["firstComment"], "Book online: https://acme.example/book")
        x_body = zcheck.build_body(d, d.posts[1], CLIENT, [])
        self.assertEqual(len(x_body["platforms"][0]["platformSpecificData"]["threadItems"]), 4)


class FakeApi:
    def __init__(self, validate_errors=None, wrong_account=False, shift_time=False):
        self.validate_errors = validate_errors or []
        self.wrong_account = wrong_account
        self.shift_time = shift_time
        self.created, self.presigned, self.keys = [], [], []

    def presign(self, filename, ctype, size):
        self.presigned.append(filename)
        return {"uploadUrl": "unused", "publicUrl": f"https://media.zernio.com/temp/{filename}"}

    def validate_post(self, body, allow_draft=False):
        return {"valid": not self.validate_errors, "errors": self.validate_errors}

    def create_post(self, body, idempotency_key=None, allow_draft=False):
        self.created.append(body); self.keys.append(idempotency_key)
        return {"_id": f"post{len(self.created)}", "status": "scheduled", "scheduledFor": "x"}

    def get_post(self, post_id):
        body = self.created[int(post_id[4:]) - 1]
        # Shaped like the real reply seen in the 2026-11-24 live test: accountId is the account object.
        plats = [{"platform": t["platform"],
                  "accountId": {"_id": "zzz" if self.wrong_account else t["accountId"], "platform": t["platform"]},
                  "platformSpecificData": t.get("platformSpecificData", {}), "status": "pending"}
                 for t in body["platforms"]]
        from zernio import api as zapi
        at = zapi.scheduled_instant(body["scheduledFor"], body["timezone"])
        if self.shift_time:
            at = at.replace(hour=(at.hour + 1) % 24)
        return {"_id": post_id, "status": "scheduled", "content": body["content"], "platforms": plats,
                "scheduledFor": at.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "mediaItems": [{"_id": "m", **m} for m in body.get("mediaItems", [])]}


class FlowTests(unittest.TestCase):
    def setUp(self):
        self._put = run.media.put_file
        run.media.put_file = lambda *a, **k: None

    def tearDown(self):
        run.media.put_file = self._put

    def test_validation_failure_creates_nothing(self):
        api = FakeApi(validate_errors=[{"platform": "instagram", "error": "bad aspect"}])
        with Workspace() as w:
            d = run.load_draft(w.path)
            result = run.upload(api, d, CLIENT, say=lambda m: None)
        self.assertEqual(api.created, [])
        self.assertEqual(result["stage"], "stopped: validation")
        self.assertEqual(len(api.presigned), 2)  # media went first

    def test_upload_then_read_back(self):
        api = FakeApi()
        with Workspace() as w:
            d = run.load_draft(w.path)
            result = run.upload(api, d, CLIENT, say=lambda m: None)
            with open(run.result_path(w.path), encoding="utf-8") as h:
                saved = json.load(h)
        self.assertEqual(len(api.created), 3)
        self.assertEqual(len(set(api.keys)), 3)
        self.assertEqual(saved["stage"], "created")
        self.assertEqual([p["postId"] for p in saved["posts"]], ["post1", "post2", "post3"])
        self.assertEqual(api.created[2]["mediaItems"][0]["type"], "video")
        self.assertTrue(all(not r["problems"] for r in run.verify(api, result)))

    def test_read_back_catches_a_wrong_time(self):
        api = FakeApi()
        with Workspace() as w:
            result = run.upload(api, run.load_draft(w.path), CLIENT, say=lambda m: None)
        self.assertTrue(all(not r["problems"] for r in run.verify(api, result)))
        api.shift_time = True
        self.assertTrue(all(any("Zernio holds" in p for p in r["problems"]) for r in run.verify(api, result)))

    def test_as_draft_marks_every_post(self):
        api = FakeApi()
        with Workspace() as w:
            run.upload(api, run.load_draft(w.path), CLIENT, say=lambda m: None, as_draft=True)
        self.assertTrue(all(b.get("isDraft") is True for b in api.created))
        self.assertTrue(all("requiresApproval" not in b for b in api.created))

    def test_read_back_catches_a_wrong_account(self):
        api = FakeApi()
        with Workspace() as w:
            result = run.upload(api, run.load_draft(w.path), CLIENT, say=lambda m: None)
        api.wrong_account = True
        report = run.verify(api, result)
        self.assertTrue(all(any("different account" in p for p in r["problems"]) for r in report))


class SetupTests(unittest.TestCase):
    """The old uploader kept the last account per platform. Setup must refuse an
    account that is not in the chosen profile, and flag platforms with several."""

    def test_account_from_another_profile_is_refused(self):
        class Z:
            def profiles(self):
                return [{"_id": "pfA", "name": "Personal"}, {"_id": "pfB", "name": "Clinic"}]

            def accounts(self, profile_id):
                return {"pfA": [{"_id": "xA", "platform": "twitter", "username": "clinic"}],
                        "pfB": [{"_id": "xB", "platform": "twitter", "username": "clinic"},
                                {"_id": "xB2", "platform": "twitter", "username": "clinic"}]}[profile_id]

        original = zernio_cli.client_for
        zernio_cli.client_for = lambda ref: Z()
        try:
            with self.assertRaises(SystemExit) as caught:
                zernio_cli.main(["write-client", "--client", "acme", "--key-ref", "env:ZK", "--profile", "pfB",
                                 "--timezone", "UTC", "--account", "twitter=xA", "--path", os.devnull])
            self.assertIn("not in profile pfB", str(caught.exception))
            import contextlib, io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                zernio_cli.main(["accounts", "--key-ref", "env:ZK", "--profile", "pfB"])
            self.assertEqual(json.loads(buf.getvalue())["platformsWithSeveralAccounts"], ["twitter"])
        finally:
            zernio_cli.client_for = original


if __name__ == "__main__":
    unittest.main()
