#!/usr/bin/env python3
"""Print the pinned requirements file this Python interpreter installs.

Run it with the interpreter that owns (or will own) the venv: pip picks wheels
for the interpreter's chip, not the machine's, so an x86_64 Python needs the
Intel pins even when it runs under translation on Apple Silicon.

torch and numba no longer publish Intel Mac wheels. An x86_64 interpreter on
macOS therefore installs requirements-macos-intel.txt, whose torch build has
wheels for Python 3.10 to 3.12 only. Every other supported host installs
requirements.txt.

Prints the file name (relative to the plugin root) and exits 0, or prints the
reason on stderr and exits 2. Standard library only, and no syntax newer than
Python 3.8, so an old system Python gets the reason and not a SyntaxError.
"""

from __future__ import annotations

import platform
import sys

MAIN = "requirements.txt"
INTEL_MAC = "requirements-macos-intel.txt"
INTEL_MAC_PYTHONS = ((3, 10), (3, 11), (3, 12))


class UnsupportedInterpreter(Exception):
    """This interpreter cannot install the pin set its chip needs."""


def choose(system: str, machine: str, version: tuple) -> str:
    """The requirements file for an interpreter on this system and chip."""
    if system != "Darwin" or machine != "x86_64":
        return MAIN
    if tuple(version) not in INTEL_MAC_PYTHONS:
        found = ".".join(str(part) for part in version)
        raise UnsupportedInterpreter(
            f"pin_set: this is an Intel (x86_64) Python {found}. The Intel Mac pins "
            "need Python 3.10, 3.11 or 3.12, because their torch build has no wheel "
            "for any other version. Install one (brew install python@3.12) and build "
            "the venv with it: python3.12 -m venv --clear ~/video-editor/venv"
        )
    return INTEL_MAC


def main() -> int:
    try:
        name = choose(platform.system(), platform.machine(), tuple(sys.version_info[:2]))
    except UnsupportedInterpreter as reason:
        print(reason, file=sys.stderr)
        return 2
    print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
