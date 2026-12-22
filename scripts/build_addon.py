#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build Tally's optional DuckDB add-on for this system (#137).
The other add-on, the Python plugins run in, is build_plugin_room.py's.

DuckDB is pinned in engine/uv.lock as the `duckdb` dependency group, outside
the base runtime. This installs that group, by hash and as copies, for the
bundled Python that scripts/bundle_runtime.py made, checks the bundled Python
can import it, and packs it as

    tally-addon-duckdb_<tally version>_<platform>.tar.gz

whose top level is everything the wheel installs (duckdb/, the compiled
_duckdb module and the rest) plus addon.json. The shell fetches it from the
release, checks its signature and SHA-256 from addons.json, and unpacks it
into a folder it lists in TALLY_ADDONS_PATH. The "full" installers carry
the same folder as pyembed/addons/duckdb/.

Usage:
    python3 scripts/build_addon.py --platform PLATFORM [--out DIR]

PLATFORM is windows-x86_64, darwin-aarch64, darwin-x86_64 or linux-x86_64.
The unpacked add-on is left in DIR/duckdb for the full installers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLATFORMS = ("windows-x86_64", "darwin-aarch64", "darwin-x86_64", "linux-x86_64")
NAME = "duckdb"


def run(command: list[str], **kwargs) -> str:
    print("+", " ".join(str(part) for part in command), flush=True)
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE, **kwargs).stdout


def bundled_python() -> Path:
    python_dir = ROOT / "src-tauri" / "pyembed" / "python"
    python = python_dir / ("python.exe" if os.name == "nt" else "bin/python3")
    if not python.is_file():
        raise SystemExit(f"no bundled Python at {python}: run scripts/bundle_runtime.py first")
    return python


def archive_name(version: str, platform: str) -> str:
    return f"tally-addon-{NAME}_{version}_{platform}.tar.gz"


def pinned_version(requirements: str) -> str:
    for line in requirements.splitlines():
        line = line.split(";")[0].strip()
        if line.lower().startswith(f"{NAME}=="):
            return line.split("==", 1)[1].split()[0].rstrip("\\").strip()
    raise SystemExit(f"engine/uv.lock has no {NAME} pin in the {NAME} group")


def check_imports(python: Path, folder: Path) -> None:
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1]); import duckdb; "
        "assert duckdb.sql('select 21 * 2').fetchall() == [(42,)]; print('duckdb', duckdb.__version__)"
    )
    print(run([str(python), "-I", "-c", probe, str(folder)]).strip())


def build(platform: str, out: Path) -> Path:
    python = bundled_python()
    tally = json.loads((ROOT / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))["version"]
    requirements = run(["uv", "export", "--project", str(ROOT / "engine"), "--frozen", "--only-group", NAME,
                        "--no-emit-project", "--format", "requirements.txt"])
    version = pinned_version(requirements)
    out.mkdir(parents=True, exist_ok=True)
    folder = out / NAME
    shutil.rmtree(folder, ignore_errors=True)
    reqs = out / f"{NAME}-requirements.txt"
    reqs.write_text(requirements, encoding="utf-8")
    run(["uv", "pip", "install", "--no-config", "--require-hashes", "--no-deps", "--link-mode", "copy",
         "--python", str(python), "--target", str(folder), "--requirement", str(reqs)])
    (folder / ".lock").unlink(missing_ok=True)  # uv's, for --target
    for cache in folder.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    linked = [p for p in folder.rglob("*") if p.is_file() and not p.is_symlink() and p.stat().st_nlink > 1]
    if linked:
        raise SystemExit(f"{len(linked)} files are hard links, not copies, such as {linked[0]}")
    py = run([str(python), "-I", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"]).strip()
    meta = {"name": NAME, "version": version, "tally": tally, "python": py, "platform": platform}
    (folder / "addon.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    check_imports(python, folder)

    return pack(folder, out / archive_name(tally, platform))


def pack(folder: Path, archive: Path) -> Path:
    """An add-on's folder as the archive the shell fetches, with what is in the folder at its top."""
    with tarfile.open(archive, "w:gz") as tar:
        for entry in sorted(folder.iterdir()):
            tar.add(entry, arcname=entry.name, filter=_plain)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    size = archive.stat().st_size
    print(f"{archive.name}: {size / 1e6:.1f} MB, sha256 {digest}")
    return archive


def _plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
    """Regular files and folders only, owned by nobody in particular."""
    if not (info.isfile() or info.isdir()):
        raise SystemExit(f"{info.name} is neither a file nor a folder")
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--platform", required=True, choices=PLATFORMS)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "addon")
    args = parser.parse_args(argv)
    build(args.platform, args.out.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
