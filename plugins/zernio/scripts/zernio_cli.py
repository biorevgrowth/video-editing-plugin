#!/usr/bin/env python3
"""Command line for the zernio plugin. Every sub-command prints JSON.

Setup:
  zernio_cli.py key-check --key-ref REF
  zernio_cli.py profiles  --key-ref REF
  zernio_cli.py accounts  --key-ref REF --profile ID
  zernio_cli.py write-client --client SLUG --key-ref REF --profile ID --timezone TZ
                             --account PLATFORM=ACCOUNT_ID [--account ...] [--x-premium] [--requires-approval]
  zernio_cli.py show-client --client SLUG

Posting:
  zernio_cli.py check   --draft FILE [--skip-existing]     local checks + live queue; nothing sent
  zernio_cli.py upload  --draft FILE --yes [--skip-existing] [--as-draft]  media, Zernio validation, create, result file
                        (--as-draft saves Zernio drafts that never publish, for review in the dashboard)
  zernio_cli.py verify  --result FILE                        read back what was created
  zernio_cli.py delete-test --client SLUG --post-id ID       live-test clean-up only

The key is read from 1Password or the environment for each call and is never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from zernio import api as zapi  # noqa: E402
from zernio import clientcfg, keys, run  # noqa: E402


def out(payload) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def client_for(ref: str) -> zapi.Zernio:
    return zapi.Zernio(keys.resolve(ref))


def cmd_key_check(args) -> int:
    profiles = client_for(args.key_ref).profiles()
    out({"ok": True, "keyFrom": keys.describe(args.key_ref), "profiles": len(profiles)})
    return 0


def cmd_profiles(args) -> int:
    rows = [{"id": p.get("_id"), "name": p.get("name"), "isDefault": bool(p.get("isDefault")),
             "timezone": p.get("timezone")} for p in client_for(args.key_ref).profiles()]
    out({"profiles": rows})
    return 0


def cmd_accounts(args) -> int:
    rows = [{"id": a.get("_id"), "platform": a.get("platform"), "username": a.get("username"),
             "isActive": a.get("isActive", True)} for a in client_for(args.key_ref).accounts(args.profile)]
    by_platform = {}
    for row in rows:
        by_platform.setdefault(row["platform"], []).append(row)
    out({"accounts": rows,
         "platformsWithSeveralAccounts": sorted(p for p, r in by_platform.items() if len(r) > 1),
         "inactive": [r for r in rows if not r["isActive"]]})
    return 0


def cmd_write_client(args) -> int:
    zc = client_for(args.key_ref)
    profile = next((p for p in zc.profiles() if p.get("_id") == args.profile), None)
    if not profile:
        raise SystemExit(f"profile {args.profile} is not on this Zernio account")
    live = {a.get("_id"): a for a in zc.accounts(args.profile)}
    chosen = {}
    for item in args.account:
        platform, _, account_id = item.partition("=")
        acc = live.get(account_id)
        if not acc:
            raise SystemExit(f"account {account_id} is not in profile {args.profile}")
        if acc.get("platform") != platform:
            raise SystemExit(f"account {account_id} is {acc.get('platform')}, not {platform}")
        chosen[platform] = acc
    data = clientcfg.build(args.client, profile, args.key_ref, args.timezone, chosen,
                           x_premium=args.x_premium, requires_approval=args.requires_approval)
    path = clientcfg.write(data, args.path or clientcfg.default_write_path(args.client))
    out({"written": path, "client": data})
    return 0


def cmd_show_client(args) -> int:
    data = clientcfg.load(args.client)
    data["keyFrom"] = keys.describe(data["keyRef"])
    out(data)
    return 0


def _queue_and_plan(args):
    d, client, problems, warnings = run.prepare(args.draft)
    if client is None or problems:
        return d, client, problems, warnings, [], None
    api = client_for(client["keyRef"])
    q_problems, skipped = run.zcheck.check_queue(d, client, run.fetch_queue(api, d, client),
                                                 skip_existing=args.skip_existing)
    return d, client, problems + q_problems, warnings, skipped, api


def cmd_check(args) -> int:
    d, client, problems, warnings, skipped, _ = _queue_and_plan(args)
    payload = {"ok": not problems, "problems": problems, "warnings": warnings, "skipped": skipped}
    if client and not problems:
        payload["plan"] = run.plan(d, client, skip=skipped)
        payload["keyFrom"] = keys.describe(client["keyRef"])
    out(payload)
    return 0 if not problems else 1


def cmd_upload(args) -> int:
    if not args.yes:
        out({"ok": False, "error": "upload needs --yes, given only after the person approved the plan"})
        return 1
    d, client, problems, warnings, skipped, api = _queue_and_plan(args)
    if problems:
        out({"ok": False, "problems": problems, "warnings": warnings})
        return 1
    last = {}

    def progress(name, sent, total):
        pct = int(sent * 100 / total) if total else 100
        if last.get(name) is None or pct >= last[name] + 10 or sent == total:
            last[name] = pct
            print(f"  {name}: {pct}%", file=sys.stderr)

    result = run.upload(api, d, client, skip=skipped, say=lambda m: print(m, file=sys.stderr), progress=progress,
                        as_draft=args.as_draft)
    path = run.result_path(d.path)
    if result["validationErrors"]:
        out({"ok": False, "stage": result["stage"], "validationErrors": result["validationErrors"],
             "result": path, "note": "nothing was created"})
        return 1
    report = run.verify(api, result)
    out({"ok": all(not r["problems"] for r in report), "result": path, "readBack": report, "skipped": skipped})
    return 0 if all(not r["problems"] for r in report) else 1


def cmd_verify(args) -> int:
    with open(args.result, encoding="utf-8") as handle:
        result = json.load(handle)
    client = clientcfg.load(result["client"])
    report = run.verify(client_for(client["keyRef"]), result)
    out({"ok": all(not r["problems"] for r in report), "readBack": report})
    return 0 if all(not r["problems"] for r in report) else 1


def cmd_delete_test(args) -> int:
    client = clientcfg.load(args.client)
    api = client_for(client["keyRef"])
    post = api.get_post(args.post_id)
    if "zernio-plugin" not in (post.get("tags") or []):
        out({"ok": False, "error": "refused: that post was not created by this plugin"})
        return 1
    if post.get("status") not in ("scheduled", "pending_approval", "draft"):
        out({"ok": False, "error": f"refused: status is {post.get('status')}; only unpublished posts can be deleted"})
        return 1
    api.delete_post(args.post_id)
    try:
        api.get_post(args.post_id)
        gone = False
    except zapi.ZernioError as err:
        gone = err.status == 404
    out({"ok": gone, "deleted": args.post_id, "confirmedGone": gone})
    return 0 if gone else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="zernio_cli.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("key-check"); p.add_argument("--key-ref", required=True); p.set_defaults(fn=cmd_key_check)
    p = sub.add_parser("profiles"); p.add_argument("--key-ref", required=True); p.set_defaults(fn=cmd_profiles)
    p = sub.add_parser("accounts"); p.add_argument("--key-ref", required=True); p.add_argument("--profile", required=True)
    p.set_defaults(fn=cmd_accounts)
    p = sub.add_parser("write-client")
    p.add_argument("--client", required=True); p.add_argument("--key-ref", required=True)
    p.add_argument("--profile", required=True); p.add_argument("--timezone", required=True)
    p.add_argument("--account", action="append", default=[], required=True)
    p.add_argument("--x-premium", action="store_true"); p.add_argument("--requires-approval", action="store_true")
    p.add_argument("--path")
    p.set_defaults(fn=cmd_write_client)
    p = sub.add_parser("show-client"); p.add_argument("--client", required=True); p.set_defaults(fn=cmd_show_client)
    for name, fn in (("check", cmd_check), ("upload", cmd_upload)):
        p = sub.add_parser(name); p.add_argument("--draft", required=True)
        p.add_argument("--skip-existing", action="store_true")
        if name == "upload":
            p.add_argument("--yes", action="store_true")
            p.add_argument("--as-draft", action="store_true")
        p.set_defaults(fn=fn)
    p = sub.add_parser("verify"); p.add_argument("--result", required=True); p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("delete-test"); p.add_argument("--client", required=True); p.add_argument("--post-id", required=True)
    p.set_defaults(fn=cmd_delete_test)
    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except (keys.KeyError_, zapi.ZernioError, zapi.UnsafePost, clientcfg.ConfigError, run.media.UploadError) as err:
        out({"ok": False, "error": str(err)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
