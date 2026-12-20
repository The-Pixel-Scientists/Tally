#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write the updater manifest (latest.json) for a release.

Tally's updater fetches
https://github.com/The-Pixel-Scientists/Tally/releases/latest/download/latest.json
and installs an update only if its signature matches the public key built in
(src-tauri/UPDATES.md). This script reads the signed updater files that the
Installers workflow gathered and writes the manifest Tauri 2 expects:

    windows-x86_64          the NSIS installer (per user, as Tally installs)
    windows-x86_64-nsis     the same
    windows-x86_64-msi      the MSI, for copies installed from it
    darwin-aarch64          the Apple silicon .app.tar.gz
    darwin-x86_64           the Intel .app.tar.gz
    linux-x86_64            the AppImage (.deb and .rpm update through
    linux-x86_64-appimage   the system's package manager, not the app)

It fails unless every platform has exactly one file and its signature.

Usage:
    python3 scripts/release_manifest.py --dir FILES --tag v0.1.0 \\
        --repo The-Pixel-Scientists/Tally [--notes TEXT] [--out latest.json]

Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import sys
from pathlib import Path
from urllib.parse import quote

# Manifest keys, and the pattern of the file each one points at.
PLATFORMS: list[tuple[list[str], str]] = [
    (["windows-x86_64", "windows-x86_64-nsis"], "*-setup.exe"),
    (["windows-x86_64-msi"], "*.msi"),
    (["darwin-aarch64"], "*_macos-arm64.app.tar.gz"),
    (["darwin-x86_64"], "*_macos-x64.app.tar.gz"),
    (["linux-x86_64", "linux-x86_64-appimage"], "*.AppImage"),
]


class ManifestError(ValueError):
    pass


def manifest(folder: Path, tag: str, repo: str, notes: str, now: dt.datetime) -> dict:
    if not tag.startswith("v") or len(tag) < 2:
        raise ManifestError(f"a release tag starts with v, such as v0.1.0, not {tag!r}")
    files = sorted(path.name for path in folder.iterdir() if path.is_file())
    platforms: dict[str, dict[str, str]] = {}
    for keys, pattern in PLATFORMS:
        matches = [name for name in files if fnmatch.fnmatch(name, pattern)]
        if len(matches) != 1:
            raise ManifestError(f"expected one file matching {pattern} for {keys[0]}, found {matches or 'none'}")
        name = matches[0]
        signature = folder / f"{name}.sig"
        if not signature.is_file():
            raise ManifestError(f"{name} has no signature ({name}.sig)")
        entry = {
            "signature": signature.read_text(encoding="utf-8").strip(),
            "url": f"https://github.com/{repo}/releases/download/{quote(tag)}/{quote(name)}",
        }
        if not entry["signature"]:
            raise ManifestError(f"{name}.sig is empty")
        for key in keys:
            platforms[key] = entry
    return {
        "version": tag[1:],
        "notes": notes,
        "pub_date": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": platforms,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dir", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--notes", default="")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        data = manifest(args.dir, args.tag, args.repo, args.notes, dt.datetime.now(dt.timezone.utc))
    except ManifestError as error:
        print(error, file=sys.stderr)
        return 1
    text = json.dumps(data, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
