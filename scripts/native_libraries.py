#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""List the native libraries that the engine's wheels bring with them (#51).

scripts/check_licences.py reads each Python package's own licence. Some
wheels also carry shared libraries from other projects that their metadata
does not mention: auditwheel puts them in `<package>.libs/` on Linux,
delocate in `.dylibs/` on macOS and delvewheel in `<package>.libs/` or
`.libs/` on Windows. This reads the bundled runtime and writes, for this
system, each such library with its licence:

    {"platform": ..., "libraries": [{"package", "file", "library", "licence"}]}

A library whose licence it does not know is listed as "unknown" and named
as a warning, so a new wheel cannot add one silently; --strict makes that
an error. Libraries in a package's own folder (pyarrow's libarrow, say)
are the package's own code, under its own licence, and are left out.

Usage:
    python3 scripts/native_libraries.py [--runtime src-tauri/pyembed] [--out FILE] [--strict]

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import platform as host
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Library name (without lib, version and auditwheel's hash) to licence.
KNOWN: list[tuple[str, str]] = [
    (r"(scipy_)?openblas(64_?)?", "BSD-3-Clause"),
    (r"gfortran|gcc_s|gomp|stdc\+\+|winpthread", "GPL-3.0-or-later WITH GCC-exception-3.1"),
    (r"quadmath", "LGPL-2.1-or-later"),
    (r"omp", "Apache-2.0 WITH LLVM-exception"),
    (r"z|zlib1?", "Zlib"),
    (r"vcomp\d*|msvcp\d*(_\w+)?|vcruntime\d*(_\d+)?|concrt\d*",
     "LicenseRef-Microsoft-Visual-C-Redistributable"),
]

SHARED = re.compile(r"\.(so(\.\d+)*|dylib|dll)$", re.IGNORECASE)


def library_name(file: str) -> str:
    """libgfortran-83c28eba.so.5.0.0 -> gfortran; vcomp140.dll -> vcomp140."""
    stem = SHARED.sub("", file)
    stem = re.sub(r"\.\d+(\.\d+)*$", "", stem)            # libfoo.5.dylib
    stem = re.sub(r"(-[0-9a-f]{8,32})+$", "", stem)          # auditwheel, delocate and delvewheel hashes
    stem = re.sub(r"^lib", "", stem)
    return stem.lower()


def licence_for(name: str) -> str:
    for pattern, licence in KNOWN:
        if re.fullmatch(pattern, name):
            return licence
    return "unknown"


def vendored(site: Path) -> list[dict[str, str]]:
    found = []
    for path in sorted(site.rglob("*")):
        if not path.is_file() or not SHARED.search(path.name):
            continue
        folder = path.parent
        if folder.name.endswith(".libs") and folder.parent == site:
            package = folder.name[: -len(".libs")]
        elif folder.name in (".libs", ".dylibs"):
            package = folder.relative_to(site).parts[0]
        else:
            continue
        name = library_name(path.name)
        found.append({"package": package, "file": path.relative_to(site).as_posix(),
                      "library": name, "licence": licence_for(name)})
    return found


def site_packages(runtime: Path) -> Path:
    candidates = [p for p in runtime.rglob("site-packages") if p.is_dir()]
    if len(candidates) != 1:
        raise SystemExit(f"expected one site-packages under {runtime}, found {candidates or 'none'}")
    return candidates[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--runtime", type=Path, default=ROOT / "src-tauri" / "pyembed")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--strict", action="store_true", help="fail on a library of unknown licence")
    args = parser.parse_args(argv)
    libraries = vendored(site_packages(args.runtime))
    data = {"platform": f"{sys.platform}-{host.machine().lower()}", "libraries": libraries}
    for row in libraries:
        print(f"{row['package']:<16} {row['library']:<24} {row['licence']}")
    unknown = [row for row in libraries if row["licence"] == "unknown"]
    for row in unknown:
        print(f"::warning::{row['file']} is a bundled library of unknown licence (scripts/native_libraries.py)")
    if args.out:
        args.out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return 1 if unknown and args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
