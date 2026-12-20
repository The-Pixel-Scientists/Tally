#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build the Python runtime that ships inside Tally's installers.

uv fetches a relocatable CPython from python-build-standalone, then installs
the engine's shipped packages into it, exactly as engine/uv.lock pins them
and checked against the lockfile's hashes, and the engine itself on top. The
result goes in src-tauri/pyembed/ (ignored by git), which the shell lists as
a bundle resource:

    src-tauri/pyembed/python/bin/python3     macOS and Linux
    src-tauri/pyembed/python/python.exe      Windows
    src-tauri/pyembed/runtime.json           what was installed, for the record

The commit being built is written to the installed tally_engine/BUILD, which
the engine stamps into the scripts it writes.

Development dependencies never reach it. The shell starts the engine with
`<interpreter> -I -m tally_engine`.

Usage:
    python3 scripts/bundle_runtime.py [--root DIR] [--python VERSION] [--out DIR]

Needs uv on the PATH. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(command: list[str], **kwargs) -> str:
    print("+", " ".join(command), flush=True)
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE, **kwargs).stdout


def interpreter(python_dir: Path) -> Path:
    if os.name == "nt":
        return python_dir / "python.exe"
    return python_dir / "bin" / "python3"


# Parts of the runtime that Tally never runs: package test suites, pip,
# Tcl/Tk and IDLE, C headers and static libraries. Removing them roughly
# halves the download; scripts/smoke_runtime.py checks the analysis still
# runs without them.
PRUNE_DIRS = {"tests", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "pip", "__phello__"}
PRUNE_TOP = ("include", "share")
PRUNE_SUFFIXES = (".a", ".lib", ".pdb")


def prune(python_dir: Path) -> None:
    for name in PRUNE_TOP:
        shutil.rmtree(python_dir / name, ignore_errors=True)
    lib = python_dir / ("Lib" if os.name == "nt" else "lib")
    for folder in [p for p in lib.iterdir() if p.is_dir() and p.name.startswith(("tcl", "tk", "itcl", "thread"))]:
        shutil.rmtree(folder, ignore_errors=True)
    if os.name == "nt":
        shutil.rmtree(python_dir / "tcl", ignore_errors=True)
    for path in sorted(python_dir.rglob("*"), key=lambda p: len(p.parts)):
        if not path.exists() or path.is_symlink():
            continue
        if path.is_dir() and path.name in PRUNE_DIRS:
            shutil.rmtree(path)
        elif path.is_dir() and path.name.endswith(".dist-info") and path.name.startswith("pip-"):
            shutil.rmtree(path)
        elif path.is_file() and (path.suffix in PRUNE_SUFFIXES or path.name.startswith("_tkinter")):
            path.unlink()


def strip_symbols(python_dir: Path) -> None:
    """Remove debug symbols from the shared libraries, on Linux only.

    About 55 MB of the Linux runtime is symbols nothing uses at run time.
    macOS is left alone: changing a library breaks its code signature on
    Apple silicon, so it would need signing again.
    """
    if not sys.platform.startswith("linux") or shutil.which("strip") is None:
        return
    libraries = [
        p for p in python_dir.rglob("*")
        if p.is_file() and not p.is_symlink() and (p.suffix == ".so" or ".so." in p.name)
    ]
    for start in range(0, len(libraries), 200):
        subprocess.run(["strip", "--strip-unneeded", *map(str, libraries[start:start + 200])], check=True)


def python_version(engine: Path, override: str | None) -> str:
    if override:
        return override
    pinned = engine / ".python-version"
    if pinned.exists():
        return pinned.read_text(encoding="utf-8").strip()
    return "3.12"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--python", help="CPython version; defaults to engine/.python-version, then 3.12")
    parser.add_argument("--out", type=Path, help="defaults to src-tauri/pyembed in the root")
    parser.add_argument("--commit", help="the commit to stamp into tally_engine/BUILD; defaults to git's HEAD")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    engine = root / "engine"
    out = (args.out or root / "src-tauri" / "pyembed").resolve()
    if not (engine / "uv.lock").exists():
        print("engine/uv.lock is missing: the runtime is built from the lockfile only", file=sys.stderr)
        return 1
    if shutil.which("uv") is None:
        print("uv is not on the PATH", file=sys.stderr)
        return 1

    version = python_version(engine, args.python)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    with tempfile.TemporaryDirectory() as scratch_name:
        scratch = Path(scratch_name)

        # A fresh copy of python-build-standalone, outside uv's own cache of
        # interpreters, so nothing on this machine leaks in.
        installs = scratch / "pythons"
        run(["uv", "python", "install", version, "--install-dir", str(installs), "--no-bin"])
        # uv also adds a minor-version alias: a symlink on macOS and Linux, a
        # junction on Windows (which is_symlink does not see). Both resolve to
        # the real folder, so count each folder once.
        candidates = sorted({p.resolve() for p in installs.iterdir() if p.is_dir() and interpreter(p).exists()})
        if len(candidates) != 1:
            print(f"expected one Python in {installs}, found {len(candidates)}", file=sys.stderr)
            return 1
        python_dir = out / "python"
        shutil.copytree(candidates[0], python_dir, symlinks=True)
        python = interpreter(python_dir)
        # uv marks its own interpreters as managed; this one is ours to fill.
        for marker in python_dir.rglob("EXTERNALLY-MANAGED"):
            marker.unlink()

        requirements = scratch / "requirements.txt"
        run(
            ["uv", "export", "--project", str(engine), "--frozen", "--no-dev", "--no-emit-project",
             "--format", "requirements.txt", "--output-file", str(requirements)],
        )
        # Copies, not links into uv's cache: the .rpm bundler mishandles files
        # that share an inode, and the runtime must stand alone in any case.
        common = ["uv", "pip", "install", "--python", str(python), "--no-config", "--compile-bytecode",
                  "--link-mode", "copy"]
        run([*common, "--require-hashes", "--no-deps", "--requirement", str(requirements)])

        wheels = scratch / "wheels"
        run(["uv", "build", "--project", str(engine), "--wheel", "--out-dir", str(wheels)])
        built = sorted(wheels.glob("*.whl"))
        if len(built) != 1:
            print(f"expected one engine wheel, found {len(built)}", file=sys.stderr)
            return 1
        run([*common, "--no-deps", str(built[0])])

    prune(python_dir)
    strip_symbols(python_dir)
    linked = [p for p in python_dir.rglob("*") if p.is_file() and not p.is_symlink() and p.stat().st_nlink > 1]
    if linked:
        print(f"{len(linked)} files in the runtime are hard links, e.g. {linked[0]}", file=sys.stderr)
        return 1

    # The engine stamps this commit into every script it writes, so a script
    # from a release can fetch that exact engine. It goes into the installed
    # package rather than the wheel, which leaves out git-ignored files.
    commit = args.commit or run(["git", "rev-parse", "HEAD"], cwd=root).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        print(f"not a full commit SHA: {commit!r}", file=sys.stderr)
        return 1
    package = Path(run([str(python), "-I", "-c", "import tally_engine, os; print(os.path.dirname(tally_engine.__file__))"]).strip())
    (package / "BUILD").write_text(commit + "\n", encoding="utf-8")

    installed = json.loads(
        run([str(python), "-I", "-c",
             "import json, importlib.metadata as m; "
             "print(json.dumps(sorted([d.metadata['Name'], d.version] for d in m.distributions())))"])
    )
    implementation = run([str(python), "-I", "-c", "import sys; print(sys.version.split()[0])"]).strip()
    size = sum(f.stat().st_size for f in python_dir.rglob("*") if f.is_file() and not f.is_symlink())
    record = {
        "commit": commit,
        "python": implementation,
        "platform": f"{platform.system()}-{platform.machine()}",
        "sizeBytes": size,
        "packages": [{"name": name, "version": version} for name, version in installed],
    }
    (out / "runtime.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Runtime ready: Python {implementation}, {len(installed)} packages, {size / 1e6:.0f} MB in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
