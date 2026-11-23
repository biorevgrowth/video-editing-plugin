#!/usr/bin/env python3
"""Command line for the zernio plugin. Every sub-command prints JSON.

Setup:
  zernio_cli.py key-check --key-ref REF
  zernio_cli.py profiles  --key-ref REF
  zernio_cli.py accounts  --key-ref REF --profile ID
  zernio_cli.py write-client --client SLUG --key-ref REF --profile ID --timezone TZ
                             --account PLATFORM=ACCOUNT_ID [--account ...] [--x-premium] [--requires-approval]
  zernio_cli.py show-client --client SLUG

The key is read from 1Password or the environment for each call and is never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from zernio import api as zapi  # noqa: E402
from zernio import clientcfg, keys  # noqa: E402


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
    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except (keys.KeyError_, zapi.ZernioError, clientcfg.ConfigError) as err:
        out({"ok": False, "error": str(err)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
