#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check a newer Tally installer upgrades an older one in place.

The Installers workflow installs the older build, runs this with `mark`,
installs the newer build over it, then runs it with `check`
(src-tauri/UPDATES.md says what each format should do):

    mark    write a marker file into Tally's config and data folders, as a
            person's settings, recent files and projects would be
    running wait until Tally's engine is running from the install folder,
            so the upgrade has a live engine to stop (Windows)
    check   the installed version is the newer one, only one copy is
            registered with the system, the markers survived, and no engine
            from the install folder is still running

Usage:
    python3 scripts/check_upgrade.py mark
    python3 scripts/check_upgrade.py running --install-dir DIR
    python3 scripts/check_upgrade.py check --format FORMAT --version VERSION [--install-dir DIR]

FORMAT is nsis, msi, dmg, deb or rpm. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

IDENTIFIER = "org.thepixelscientists.tally"
PRODUCT = "Fairfold Tally"
PACKAGE = "fairfold-tally"
# What version 0.1.1 and earlier were called: a copy left behind counts as a second one
FORMER = ("Tally", "tally")
MARKER = "upgrade-marker.txt"


def folders() -> list[Path]:
    """Tauri's app config and app data folders on this system."""
    home = Path.home()
    if sys.platform == "win32":
        return [Path(os.environ["APPDATA"]) / IDENTIFIER, Path(os.environ["LOCALAPPDATA"]) / IDENTIFIER]
    if sys.platform == "darwin":
        return [home / "Library" / "Application Support" / IDENTIFIER]
    config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    data = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    return [config / IDENTIFIER, data / IDENTIFIER]


def mark() -> int:
    for folder in folders():
        folder.mkdir(parents=True, exist_ok=True)
        (folder / MARKER).write_text("written before the upgrade\n", encoding="utf-8")
        print(f"Marked {folder}")
    return 0


def windows_entries(hives) -> list[dict[str, str]]:
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    found = []
    for hive, view in hives:
        try:
            root = winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for index in range(winreg.QueryInfoKey(root)[0]):
                name = winreg.EnumKey(root, index)
                with winreg.OpenKey(root, name) as entry:
                    try:
                        display = winreg.QueryValueEx(entry, "DisplayName")[0]
                    except OSError:
                        continue
                    if display not in (PRODUCT, FORMER[0]):
                        continue
                    try:
                        version = winreg.QueryValueEx(entry, "DisplayVersion")[0]
                    except OSError:
                        version = ""
                    found.append({"key": name, "version": version})
    return found


def registered(fmt: str) -> list[str]:
    """The versions of Tally the system has registered for this format."""
    if fmt in ("nsis", "msi"):
        import winreg

        if fmt == "nsis":
            hives = [(winreg.HKEY_CURRENT_USER, 0)]
        else:
            hives = [(winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY)]
        entries = windows_entries(hives)
        print(f"Uninstall entries: {json.dumps(entries)}")
        return [entry["version"] for entry in entries]
    if fmt == "dmg":
        apps = [p for p in Path("/Applications").glob("*.app") if PRODUCT in p.name]
        versions = []
        for app in apps:
            with open(app / "Contents" / "Info.plist", "rb") as handle:
                versions.append(plistlib.load(handle)["CFBundleShortVersionString"])
        return versions
    if fmt in ("deb", "rpm"):
        ask = ["dpkg-query", "-W", "-f", "${Version}\n"] if fmt == "deb" else ["rpm", "-q", "--qf", "%{VERSION}\n"]
        versions = []
        for package in (PACKAGE, FORMER[1]):
            out = subprocess.run([*ask, package], capture_output=True, text=True)
            if out.returncode == 0:
                versions += out.stdout.split()
        return versions
    raise SystemExit(f"unknown format {fmt}")


def engines_running(install_dir: Path) -> list[str]:
    """Bundled Python processes still running from the install folder."""
    if sys.platform == "win32":
        script = (
            "Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($env:TALLY_INSTALL_DIR, "
            "[System.StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { $_.Path }"
        )
        env = {**os.environ, "TALLY_INSTALL_DIR": str(install_dir)}
        out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, env=env)
        return [line for line in out.stdout.splitlines() if line.strip() and "python" in line.lower()]
    root = str(install_dir)
    proc = Path("/proc")
    if proc.is_dir():
        # Containers such as Fedora's have no ps. Only the program itself
        # counts, not an argument that happens to name the folder.
        programs = []
        for cmdline in proc.glob("[0-9]*/cmdline"):
            try:
                programs.append(cmdline.read_bytes().split(b"\0")[0].decode(errors="replace"))
            except OSError:
                continue
    else:
        out = subprocess.run(["ps", "-eo", "comm"], capture_output=True, text=True)
        programs = out.stdout.splitlines()
    return [program for program in programs if program.startswith(root) and "pyembed" in program]


def running(install_dir: Path, wait: float) -> int:
    deadline = time.monotonic() + wait
    while True:
        found = engines_running(install_dir)
        if found:
            print(f"Engine running: {found}")
            return 0
        if time.monotonic() > deadline:
            print(f"FAIL no engine started from {install_dir} within {wait:.0f} s", file=sys.stderr)
            return 1
        time.sleep(2)


def check(fmt: str, version: str, install_dir: Path | None) -> int:
    problems = []
    versions = registered(fmt)
    if versions != [version]:
        problems.append(f"expected one registered copy at {version}, found {versions or 'none'}")
    for folder in folders():
        if not (folder / MARKER).is_file():
            problems.append(f"the marker in {folder} did not survive the upgrade")
    if install_dir is not None:
        left = engines_running(install_dir)
        if left:
            problems.append(f"engines still running from the install folder: {left}")
    for problem in problems:
        print(f"FAIL {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"Upgraded in place to {version}: one copy registered, the person's files kept.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("mark")
    waiting = commands.add_parser("running")
    waiting.add_argument("--install-dir", type=Path, required=True)
    waiting.add_argument("--wait", type=float, default=90)
    checking = commands.add_parser("check")
    checking.add_argument("--format", required=True, choices=["nsis", "msi", "dmg", "deb", "rpm"])
    checking.add_argument("--version", required=True)
    checking.add_argument("--install-dir", type=Path)
    args = parser.parse_args(argv)
    if args.command == "mark":
        return mark()
    if args.command == "running":
        return running(args.install_dir, args.wait)
    return check(args.format, args.version, args.install_dir)


if __name__ == "__main__":
    sys.exit(main())
