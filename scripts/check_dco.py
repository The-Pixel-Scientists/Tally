#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check every commit in a range carries a Developer Certificate of Origin sign-off.

Each commit needs a `Signed-off-by:` trailer whose email matches the commit's
author, as `git commit -s` writes it (CONTRIBUTING.md). Merge commits are
skipped, as they carry no change of their own.

Usage:
    python3 scripts/check_dco.py BASE HEAD

Checks the commits reachable from HEAD and not from BASE. Standard library
only.
"""

from __future__ import annotations

import re
import subprocess
import sys

SEPARATOR = "\x1e"
FIELD = "\x1f"
SIGN_OFF = re.compile(r"^Signed-off-by:\s*(?P<name>.+?)\s*<(?P<email>[^>]+)>\s*$", re.MULTILINE)


def commits(base: str, head: str) -> list[dict[str, str]]:
    output = subprocess.run(
        ["git", "log", "--no-merges", f"--format=%H{FIELD}%an{FIELD}%ae{FIELD}%B{SEPARATOR}", f"{base}..{head}"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    found = []
    for record in output.split(SEPARATOR):
        record = record.strip("\n")
        if not record:
            continue
        sha, name, email, body = record.split(FIELD, 3)
        found.append({"sha": sha, "name": name, "email": email, "body": body})
    return found


def problem(commit: dict[str, str]) -> str | None:
    """Why a commit fails the check, or None if it passes."""
    sign_offs = [match.group("email").strip().lower() for match in SIGN_OFF.finditer(commit["body"])]
    if not sign_offs:
        return "has no Signed-off-by line"
    if commit["email"].strip().lower() not in sign_offs:
        return f"is signed off, but not by its author <{commit['email']}>"
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    base, head = argv
    found = commits(base, head)
    failures = [(commit, reason) for commit in found if (reason := problem(commit))]
    for commit, reason in failures:
        subject = commit["body"].splitlines()[0] if commit["body"] else ""
        print(f"FAIL {commit['sha'][:12]} {subject!r} {reason}", file=sys.stderr)
    if failures:
        print(
            "\nSign each commit with `git commit -s`. To sign off commits already made, run "
            "`git rebase --signoff <base>` and push again.",
            file=sys.stderr,
        )
        return 1
    print(f"All {len(found)} commits are signed off by their authors.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
