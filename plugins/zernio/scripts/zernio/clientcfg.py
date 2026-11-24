"""A client's Zernio settings: one JSON file per client, written by /zernio:setup.

The file holds ids and a key *reference*, never a key, so it can be shared
with the team in the company repository. Where it lives, first match wins:
1. `$ZERNIO_CLIENTS_DIR/<slug>.json`
2. `config/clients/<slug>/zernio.json`, when `config/clients/<slug>/` exists
   (the BioRevGrowth brain layout)
3. `zernio/clients/<slug>.json` in the current folder
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = 1
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


class ConfigError(Exception):
    pass


def candidates(slug: str, cwd: str = ".", environ=None) -> List[str]:
    environ = os.environ if environ is None else environ
    out = []
    if environ.get("ZERNIO_CLIENTS_DIR"):
        out.append(os.path.join(environ["ZERNIO_CLIENTS_DIR"], f"{slug}.json"))
    out.append(os.path.join(cwd, "config", "clients", slug, "zernio.json"))
    out.append(os.path.join(cwd, "zernio", "clients", f"{slug}.json"))
    return out


def find(slug: str, cwd: str = ".", environ=None) -> Optional[str]:
    for path in candidates(slug, cwd, environ):
        if os.path.isfile(path):
            return path
    return None


def default_write_path(slug: str, cwd: str = ".", environ=None) -> str:
    environ = os.environ if environ is None else environ
    if environ.get("ZERNIO_CLIENTS_DIR"):
        return os.path.join(environ["ZERNIO_CLIENTS_DIR"], f"{slug}.json")
    if os.path.isdir(os.path.join(cwd, "config", "clients", slug)):
        return os.path.join(cwd, "config", "clients", slug, "zernio.json")
    return os.path.join(cwd, "zernio", "clients", f"{slug}.json")


def validate(data: Dict[str, Any]) -> List[str]:
    problems = []
    if data.get("schemaVersion") != SCHEMA_VERSION:
        problems.append(f"schemaVersion must be {SCHEMA_VERSION}")
    if not SLUG.match(str(data.get("client", ""))):
        problems.append("client must be a lower-case slug")
    if not data.get("profileId"):
        problems.append("profileId is missing")
    ref = str(data.get("keyRef", ""))
    if not (ref.startswith("op://") or ref.startswith("keychain:") or ref.startswith("env:")):
        problems.append("keyRef must start with op://, keychain: or env: (never the key itself)")
    if not data.get("timezone"):
        problems.append("timezone is missing")
    accounts = data.get("accounts")
    if not isinstance(accounts, dict) or not accounts:
        problems.append("accounts must map at least one platform to an account")
    else:
        for platform, acc in accounts.items():
            if not isinstance(acc, dict) or not acc.get("accountId"):
                problems.append(f"accounts.{platform} has no accountId")
    for flag in ("xPremium", "requiresApproval"):
        if flag in data and not isinstance(data[flag], bool):
            problems.append(f"{flag} must be true or false")
    for key, value in data.items():
        if isinstance(value, str) and re.match(r"^(sk_|zrk_|Bearer\s)", value):
            problems.append(f"{key} looks like a secret; store a keyRef instead")
    return problems


def load(slug: str, cwd: str = ".", environ=None) -> Dict[str, Any]:
    path = find(slug, cwd, environ)
    if not path:
        raise ConfigError(f"client '{slug}' is not set up; run /zernio:setup {slug}")
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    problems = validate(data)
    if problems:
        raise ConfigError(f"{path}: " + "; ".join(problems))
    data["_path"] = path
    return data


def build(slug: str, profile: Dict[str, Any], key_ref: str, tz: str,
          accounts: Dict[str, Dict[str, Any]], x_premium: bool = False,
          requires_approval: bool = False) -> Dict[str, Any]:
    data = {
        "schemaVersion": SCHEMA_VERSION,
        "client": slug,
        "profileId": profile.get("_id") or profile.get("id"),
        "profileName": profile.get("name", ""),
        "keyRef": key_ref,
        "timezone": tz,
        "accounts": {p: {"accountId": a.get("_id") or a.get("accountId"), "username": a.get("username", "")}
                     for p, a in sorted(accounts.items())},
        "xPremium": bool(x_premium),
        "requiresApproval": bool(requires_approval),
    }
    problems = validate(data)
    if problems:
        raise ConfigError("; ".join(problems))
    return data


def write(data: Dict[str, Any], path: str) -> str:
    clean = {k: v for k, v in data.items() if not k.startswith("_")}
    problems = validate(clean)
    if problems:
        raise ConfigError("; ".join(problems))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(clean, handle, indent=2)
        handle.write("\n")
    os.replace(tmp, path)
    return path
