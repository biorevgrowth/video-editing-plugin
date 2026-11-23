"""Find a client's Zernio key at the moment it is needed, without storing it.

A client file holds a reference, never the key:
- `op://<vault>/<item>/<field>`: read with the 1Password CLI (`op read`),
  under the signed-in person's own 1Password account;
- `env:<NAME>`: read from an environment variable (fallback for a machine
  without 1Password).
The key is returned to the caller only. It is never printed or written.
"""
from __future__ import annotations

import os
import shutil
import subprocess

INSTALL_HINT = ("The 1Password CLI is not installed. Install it with `brew install 1password-cli`, "
                "then turn on 'Integrate with 1Password CLI' in the 1Password app (Settings > Developer).")


class KeyError_(Exception):
    """The key could not be read. The message says what to fix and never holds a secret."""


def describe(ref: str) -> str:
    """A safe one-line description of where a key comes from."""
    if ref.startswith("op://"):
        return f"1Password ({ref})"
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
    if ref.startswith("env:"):
        name = ref[4:]
        value = environ.get(name, "").strip()
        if not value:
            raise KeyError_(f"environment variable {name} is not set")
        return value
    raise KeyError_("keyRef must start with op:// or env:")
