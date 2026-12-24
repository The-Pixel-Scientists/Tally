#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build the add-on that holds the Python plugins run in (#38).

A plugin runs in a sealed room, under Python compiled to WebAssembly
(Pyodide; docs/PLUGINS.md). The files are the same on every system, so there
is one archive, not one for each:

    tally-addon-plugin-room_<tally version>_any.tar.gz

    addon.json      what the shell checks before it unpacks the rest
    LICENCES.txt    every part, its version, its licence and where it is from
    pyodide/        Pyodide's own files, and the wheels of the libraries a
                    plugin may ask for with all they depend on

Pyodide comes from the npm package app/pnpm-lock.yaml pins by hash. Its
pyodide-lock.json gives each wheel's name and SHA-256, and the wheels come
from Pyodide's release folder on jsDelivr; one that does not match stops the
build. A CycloneDX list of the parts is written beside the archive.

Usage:
    (cd app && pnpm install --frozen-lockfile)
    python3 scripts/build_plugin_room.py [--out DIR]

The unpacked add-on is left in DIR/plugin-room, which TALLY_ADDONS_PATH can
name for a development run. Standard library only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_addon import ROOT, pack  # noqa: E402

NAME = "plugin-room"
SOURCE = "https://cdn.jsdelivr.net/pyodide/v{version}/full/{file}"
# As engine/tally_engine/room/__init__.py lists them (CORE), and plugins.py (LIBRARIES).
CORE = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
LIBRARIES = ("numpy", "pandas", "scipy", "scikit-learn", "statsmodels")

# Each part's licence, read from its page on PyPI on 22 Dec 2026 and tested
# against licence-policy.json. A new version of any stops the build until its
# licence has been read again and its line here changed.
LICENCES = {
    "joblib": ("1.5.3", "BSD-3-Clause"),
    "numpy": ("2.4.6", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"),
    "packaging": ("26.1", "Apache-2.0 OR BSD-2-Clause"),
    "pandas": ("3.0.2", "BSD-3-Clause"),
    "patsy": ("1.0.2", "BSD-2-Clause"),
    "python-dateutil": ("2.9.0.post0", "Apache-2.0 OR BSD-3-Clause"),
    "pytz": ("2026.1.post1", "MIT"),
    "scikit-learn": ("1.8.0", "BSD-3-Clause"),
    "scipy": ("1.18.0", "BSD-3-Clause"),
    "six": ("1.17.0", "MIT"),
    "statsmodels": ("0.14.6", "BSD-3-Clause"),
    "threadpoolctl": ("3.6.0", "BSD-3-Clause"),
}


def plain(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def wheels(lock: dict) -> dict[str, dict]:
    """The libraries and all they depend on, by name, as the lock lists them."""
    packages = {plain(name): package for name, package in lock["packages"].items()}
    found: dict[str, dict] = {}
    waiting = list(LIBRARIES)
    while waiting:
        name = plain(waiting.pop())
        if name not in found:
            found[name] = packages[name]
            waiting += packages[name].get("depends") or []
    return dict(sorted(found.items()))


def check_licences(found: dict[str, dict]) -> None:
    now = {name: package["version"] for name, package in found.items()}
    read = {name: version for name, (version, _) in LICENCES.items()}
    if now != read:
        changed = sorted(set(now.items()) ^ set(read.items()))
        raise SystemExit(f"read these licences again and change LICENCES in {Path(__file__).name}: {changed}")


def fetch(version: str, package: dict, folder: Path) -> None:
    name = package["file_name"]
    if Path(name).name != name or not name.endswith(".whl"):
        raise SystemExit(f"pyodide-lock.json names something other than a wheel: {name}")
    # SOURCE begins with a fixed https address, and the name was checked above.
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    with urllib.request.urlopen(SOURCE.format(version=version, file=name), timeout=120) as answer:
        data = answer.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != package["sha256"]:
        raise SystemExit(f"{name} is not the file pyodide-lock.json lists: its SHA-256 is {digest}")
    (folder / name).write_bytes(data)


def licences_text(version: str, found: dict[str, dict]) -> str:
    lines = [
        "The Python that Tally's plugins run in, and the libraries they may use.",
        "",
        f"Pyodide {version}, MPL-2.0, with CPython's standard library, PSF-2.0.",
        f"Source: https://github.com/pyodide/pyodide/tree/{version}",
        "",
        "Each library is a wheel, unchanged, with its licence text inside:",
        "",
    ]
    lines += [f"{name} {package['version']}, {LICENCES[name][1]}. https://pypi.org/project/{name}/{package['version']}/" for name, package in found.items()]
    return "\n".join(lines) + "\n"


def sbom(version: str, found: dict[str, dict]) -> dict:
    parts = [{"type": "library", "name": "pyodide", "version": version, "purl": f"pkg:npm/pyodide@{version}", "licenses": [{"expression": "MPL-2.0"}]}]
    parts += [
        {"type": "library", "name": name, "version": package["version"], "purl": f"pkg:pypi/{name}@{package['version']}",
         "licenses": [{"expression": LICENCES[name][1]}], "hashes": [{"alg": "SHA-256", "content": package["sha256"]}]}
        for name, package in found.items()
    ]
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1, "metadata": {"component": {"type": "library", "name": NAME, "version": version}}, "components": parts}


def build(out: Path) -> Path:
    package = ROOT / "app" / "node_modules" / "pyodide"
    if not (package / "package.json").is_file():
        raise SystemExit("no Pyodide in app/node_modules: run `pnpm install --frozen-lockfile` in app/ first")
    version = json.loads((package / "package.json").read_text(encoding="utf-8"))["version"]
    tally = json.loads((ROOT / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))["version"]
    lock = json.loads((package / "pyodide-lock.json").read_text(encoding="utf-8"))
    found = wheels(lock)
    check_licences(found)

    folder = out / NAME
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "pyodide").mkdir(parents=True)
    for name in CORE:
        shutil.copyfile(package / name, folder / "pyodide" / name)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda p: fetch(version, p, folder / "pyodide"), found.values()))

    meta = {"name": NAME, "version": version, "tally": tally, "python": lock["info"]["python"], "platform": "any"}
    (folder / "addon.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (folder / "LICENCES.txt").write_text(licences_text(version, found), encoding="utf-8")
    (out / f"sbom-addon-{NAME}.cdx.json").write_text(json.dumps(sbom(version, found), indent=2) + "\n", encoding="utf-8")
    return pack(folder, out / f"tally-addon-{NAME}_{tally}_any.tar.gz")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "addon")
    build(parser.parse_args(argv).out.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
