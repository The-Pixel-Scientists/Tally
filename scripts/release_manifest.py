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
        --repo The-Pixel-Scientists/Tally [--notes TEXT] [--out latest.json] \\
        [--addons-out addons.json]

With --addons-out it also writes addons.json for the optional add-ons
(tally-addon-<name>_<version>_<platform>.tar.gz, #137, #38): each one's URL, its
signature and its SHA-256, which the shell checks before unpacking it.
Installers named -full are left out of latest.json.

Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import sys
import tarfile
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
    # The "full" installers carry the add-ons for offline and managed
    # installs; in-app updates always use the plain ones.
    files = sorted(path.name for path in folder.iterdir() if path.is_file() and "-full" not in path.name)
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


ADDON_PLATFORMS = ("windows-x86_64", "darwin-aarch64", "darwin-x86_64", "linux-x86_64")
ADDONS = ("duckdb", "plugin-room")
# WebAssembly, not a system's own code: one archive, named "any", serves every platform.
EVERYWHERE = ("plugin-room",)


def addons(folder: Path, tag: str, repo: str) -> dict:
    """addons.json: where each optional add-on is, its signature and SHA-256."""
    version = tag[1:]
    result: dict[str, dict] = {}
    for name in ADDONS:
        platforms: dict[str, dict[str, str]] = {}
        addon_version = None
        for platform in ADDON_PLATFORMS:
            built_for = "any" if name in EVERYWHERE else platform
            archive = folder / f"tally-addon-{name}_{version}_{built_for}.tar.gz"
            if not archive.is_file():
                raise ManifestError(f"no {name} add-on for {platform} ({archive.name})")
            signature_file = folder / f"{archive.name}.sig"
            signature = signature_file.read_text(encoding="utf-8").strip() if signature_file.is_file() else ""
            if not signature:
                raise ManifestError(f"{archive.name} has no signature ({archive.name}.sig)")
            with tarfile.open(archive) as tar:
                member = tar.extractfile("addon.json")
                meta = json.load(member) if member else {}
            if meta.get("name") != name or meta.get("tally") != version or meta.get("platform") != built_for:
                raise ManifestError(f"{archive.name}'s addon.json does not match it: {meta}")
            if addon_version not in (None, meta.get("version")):
                raise ManifestError(f"{name} add-ons differ in version: {addon_version} and {meta.get('version')}")
            addon_version = meta.get("version")
            platforms[platform] = {
                "url": f"https://github.com/{repo}/releases/download/{quote(tag)}/{quote(archive.name)}",
                "signature": signature,
                "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            }
        result[name] = {"version": addon_version, "platforms": platforms}
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dir", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--notes", default="")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--addons-out", type=Path, help="also write addons.json here")
    args = parser.parse_args(argv)
    try:
        data = manifest(args.dir, args.tag, args.repo, args.notes, dt.datetime.now(dt.timezone.utc))
    except ManifestError as error:
        print(error, file=sys.stderr)
        return 1
    if args.addons_out:
        try:
            extra = addons(args.dir, args.tag, args.repo)
        except ManifestError as error:
            print(error, file=sys.stderr)
            return 1
        args.addons_out.write_text(json.dumps(extra, indent=2) + "\n", encoding="utf-8")
    text = json.dumps(data, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
