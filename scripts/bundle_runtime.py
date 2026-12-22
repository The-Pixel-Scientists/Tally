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


# pyarrow parts the engine never loads (#49): Arrow Flight (RPC), the S3
# filesystem and its module (pyarrow.fs imports that only if present, and
# Tally reads only local files), C++ headers and sources, and its C++ test
# module. About 60 MB on Linux. The engine's whole test suite runs on the
# pruned runtime, and missing_libraries() checks nothing left needs them.
PYARROW_DROP = ("flight", "arrow_s3", "_s3fs", "_pyarrow_cpp_tests")
PYARROW_DROP_DIRS = ("include", "src")


def prune_pyarrow(python_dir: Path) -> None:
    for pyarrow in python_dir.rglob("site-packages/pyarrow"):
        for name in PYARROW_DROP_DIRS:
            shutil.rmtree(pyarrow / name, ignore_errors=True)
        for path in list(pyarrow.iterdir()):
            if path.is_file() and any(part in path.name for part in PYARROW_DROP):
                path.unlink()
        # Linux wheels hold three identical copies of some libraries
        # (libX.so, libX.so.N and libX.so.N.M.P); the extensions load the
        # middle one, by its soname.
        for path in list(pyarrow.glob("lib*.so*")):
            match = re.fullmatch(r"(lib.+?\.so)((?:\.\d+)*)", path.name)
            if not match or match.group(2).count(".") == 1:
                continue  # the soname itself, or not a library
            base = match.group(1)
            sonames = [p for p in pyarrow.glob(f"{base}.*") if re.fullmatch(re.escape(base) + r"\.\d+", p.name)]
            if len(sonames) == 1 and sonames[0].read_bytes() == path.read_bytes():
                path.unlink()


# Packages whose .py files stay. The "Python script with the engine" download
# copies tally_engine's own sources into its zip (replay.bundle), and a
# traceback in Tally's own code should show its lines.
KEEP_SOURCES = ("tally_engine",)


def drop_sources(python_dir: Path) -> int:
    """Leave only compiled files for everything but KEEP_SOURCES (#49).

    Each module's cached .pyc moves from __pycache__ to where its .py was,
    which Python imports as it would the source, and the .py goes: about
    64 MB on Linux. A module that has no .pyc (it did not compile) keeps its
    source. The engine's whole test suite passes on the result as it does
    with the sources. Returns the number of bytes saved."""
    saved = 0
    for source in sorted(python_dir.rglob("*.py")):
        if source.is_symlink() or any(part in KEEP_SOURCES for part in source.relative_to(python_dir).parts):
            continue
        cached = sorted((source.parent / "__pycache__").glob(f"{source.stem}.*.pyc"))
        if len(cached) != 1:
            continue
        saved += source.stat().st_size
        cached[0].replace(source.with_suffix(".pyc"))
        source.unlink()
    for cache in sorted(python_dir.rglob("__pycache__"), reverse=True):
        if cache.is_dir() and not any(cache.iterdir()):
            cache.rmdir()
    return saved


def missing_libraries(python_dir: Path) -> list[str]:
    """Libraries the runtime's own libraries need but cannot find (Linux).

    The AppImage bundler refuses a resource whose dependency is missing, so
    this says which one before it gets that far."""
    if not sys.platform.startswith("linux") or shutil.which("ldd") is None:
        return []
    missing = []
    for path in python_dir.rglob("*.so*"):
        if not path.is_file() or path.is_symlink():
            continue
        out = subprocess.run(["ldd", str(path)], capture_output=True, text=True).stdout
        missing += [f"{path.name}: {line.split('=>')[0].strip()}" for line in out.splitlines() if "not found" in line]
    return missing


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
    prune_pyarrow(python_dir)
    # Bytecode caches that do not depend on file times (#219). uv's caches
    # record each source's modification time, and an installer that gives
    # files new times makes them all stale; Python cannot write fresh ones
    # under Program Files, /usr or a signed app bundle, so every launch
    # would compile the engine again (1.4 s against 4.4 s to import it on a
    # fast machine). Hash-based caches stay valid wherever the files land.
    run([str(python), "-I", "-m", "compileall", "-f", "-q", "-j", "0",
         "--invalidation-mode", "unchecked-hash", str(python_dir)])
    print(f"Left out {drop_sources(python_dir) / 1e6:.0f} MB of library sources, keeping their compiled files")
    missing = missing_libraries(python_dir)
    if missing:
        print("The runtime's libraries need libraries it no longer has:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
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
