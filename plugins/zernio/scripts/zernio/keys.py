"""Find a client's Zernio key at the moment it is needed, without storing it.

A client file holds a reference, never the key:
- `op://<vault>/<item>/<field>`: read with the 1Password CLI (`op read`),
  under the signed-in person's own 1Password account;
- `keychain:<name>`: read from the macOS Keychain entry with service <name>
  and account "zernio" (`security find-generic-password`), no install needed;
- `env:<NAME>`: read from an environment variable.
The key is returned to the caller only. It is never printed or written.
"""
from __future__ import annotations

import os
import shutil
import subprocess

KEYCHAIN_ACCOUNT = "zernio"
KEYCHAIN_HINT = ("Add it once in Terminal with: security add-generic-password -s {name} -a zernio -w "
                 "(macOS then asks you to paste the key). See the plugin README, 'Keys: macOS Keychain'.")
INSTALL_HINT = ("The 1Password CLI is not installed. Install it with `brew install 1password-cli`, "
                "then turn on 'Integrate with 1Password CLI' in the 1Password app (Settings > Developer).")


class KeyError_(Exception):
    """The key could not be read. The message says what to fix and never holds a secret."""


def describe(ref: str) -> str:
    """A safe one-line description of where a key comes from."""
    if ref.startswith("op://"):
        return f"1Password ({ref})"
    if ref.startswith("keychain:"):
        return f"macOS Keychain entry {ref[9:]}"
    if ref.startswith("env:"):
        return f"environment variable {ref[4:]}"
    return "an unrecognised reference"


def resolve(ref: str, run=subprocess.run, which=shutil.which, environ=None) -> str:
    environ = os.environ if environ is None else environ
    if not ref:
        raise KeyError_("the client file has no keyRef; run /zernio:setup for this client")
    if ref.startswith("op://"):
        if not which("op"):
            raise KeyError_(INSTALL_HINT)
        try:
            proc = run(["op", "read", "--no-newline", ref], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise KeyError_("1Password did not answer within 60 seconds; unlock the 1Password app and retry") from None
        if proc.returncode != 0:
            detail = (proc.stderr or "").strip().splitlines()
            hint = detail[-1] if detail else "unknown error"
            raise KeyError_(f"1Password could not read {ref}: {hint}. "
                            "Check you are signed in and the vault, item and field names are right.")
        value = proc.stdout.strip()
        if not value:
            raise KeyError_(f"1Password returned an empty value for {ref}")
        return value
    if ref.startswith("keychain:"):
        name = ref[9:].strip()
        if not name:
            raise KeyError_("keychain: needs an entry name, for example keychain:zernio-acme")
        if not which("security"):
            raise KeyError_("the macOS Keychain is only available on a Mac; use op:// or env: instead")
        try:
            proc = run(["security", "find-generic-password", "-s", name, "-a", KEYCHAIN_ACCOUNT, "-w"],
                       capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise KeyError_("the Keychain did not answer within 60 seconds; unlock your Mac and retry") from None
        if proc.returncode == 44:
            raise KeyError_(f"no Keychain entry named {name}. " + KEYCHAIN_HINT.format(name=name))
        if proc.returncode != 0:
            raise KeyError_(f"the Keychain refused to read {name} (exit {proc.returncode}); "
                            "if macOS asked for permission, choose Always Allow and retry")
        value = proc.stdout.strip()
        if not value:
            raise KeyError_(f"the Keychain entry {name} is empty")
        return value
    if ref.startswith("env:"):
        name = ref[4:]
        value = environ.get(name, "").strip()
        if not value:
            raise KeyError_(f"environment variable {name} is not set")
        return value
    raise KeyError_("keyRef must start with op://, keychain: or env:")
