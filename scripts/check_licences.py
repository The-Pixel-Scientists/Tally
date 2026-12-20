#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check every dependency's licence against licence-policy.json.

Reads the three dependency trees Tally has, each only once its lockfile is in
the repository:

- Python: the engine's environment (engine/uv.lock), from each installed
  distribution's metadata. `uv export --no-dev` says which packages ship.
- Rust: the shell (src-tauri/Cargo.lock), from `cargo metadata --locked`.
  Crates reached through normal dependencies ship; build-only and dev-only
  crates do not.
- JavaScript: the interface (app/pnpm-lock.yaml), from `pnpm licenses list`.
  `--prod` says which packages ship.

The rules follow Fairfold's (scripts/licence-policy.ts there):

- the licence must parse as an SPDX expression; nothing else passes, not even
  with an exception;
- deprecated SPDX ids are read as their current ones, so "GPL-2.0" is
  "GPL-2.0-only", and Cargo's old "MIT/Apache-2.0" is "MIT OR Apache-2.0";
- `OR` passes if any branch passes; `AND` needs every part;
- a licence WITH an exception passes only if that exact combination is listed,
  and is denied if either half is denied;
- an expression with no branch free of denied licences fails outright;
- otherwise an exception for that exact package version may pass it, but only
  if a branch uses nothing outside `allowed` and `allowedPerPackage`; a
  development-only exception fails if the package ships;
- the engine is stricter: a shipped Python package must pass on `allowed`
  alone, with no exception.

Python metadata is often not SPDX. A `clarifications` entry in the policy
records the SPDX licence for one package version, with where it was read
from, and is used in place of the declared licence.

Usage:
    python3 scripts/check_licences.py [--root DIR] [--summary FILE]
        [--python-env PYTHON] [--require python,rust,js]

Exit status 0 when every package passes, 1 when any fails, 2 on a usage or
tool error. Standard library only, Python 3.11 or later.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

# --------------------------------------------------------------------------
# SPDX expressions


@dataclass(frozen=True)
class Term:
    licence: str
    exception: str | None = None

    def key(self) -> str:
        return f"{self.licence} WITH {self.exception}" if self.exception else self.licence


@dataclass(frozen=True)
class Node:
    left: "Tree"
    conjunction: str  # "and" or "or"
    right: "Tree"


Tree = Term | Node

# Deprecated SPDX licence ids and what they mean in current ids.
DEPRECATED: dict[str, Term] = {
    "AGPL-1.0": Term("AGPL-1.0-only"),
    "AGPL-3.0": Term("AGPL-3.0-only"),
    "BSD-2-Clause-FreeBSD": Term("BSD-2-Clause-Views"),
    "BSD-2-Clause-NetBSD": Term("BSD-2-Clause"),
    "GFDL-1.1": Term("GFDL-1.1-only"),
    "GFDL-1.2": Term("GFDL-1.2-only"),
    "GFDL-1.3": Term("GFDL-1.3-only"),
    "GPL-1.0": Term("GPL-1.0-only"),
    "GPL-2.0": Term("GPL-2.0-only"),
    "GPL-2.0-with-GCC-exception": Term("GPL-2.0-only", "GCC-exception-2.0"),
    "GPL-2.0-with-autoconf-exception": Term("GPL-2.0-only", "Autoconf-exception-2.0"),
    "GPL-2.0-with-bison-exception": Term("GPL-2.0-only", "Bison-exception-2.2"),
    "GPL-2.0-with-classpath-exception": Term("GPL-2.0-only", "Classpath-exception-2.0"),
    "GPL-2.0-with-font-exception": Term("GPL-2.0-only", "Font-exception-2.0"),
    "GPL-3.0": Term("GPL-3.0-only"),
    "GPL-3.0-with-GCC-exception": Term("GPL-3.0-only", "GCC-exception-3.1"),
    "GPL-3.0-with-autoconf-exception": Term("GPL-3.0-only", "Autoconf-exception-3.0"),
    "LGPL-2.0": Term("LGPL-2.0-only"),
    "LGPL-2.1": Term("LGPL-2.1-only"),
    "LGPL-3.0": Term("LGPL-3.0-only"),
    "Nunit": Term("zlib-acknowledgement"),
    "StandardML-NJ": Term("SMLNJ"),
    "bzip2-1.0.5": Term("bzip2-1.0.6"),
    "eCos-2.0": Term("GPL-2.0-or-later", "eCos-exception-2.0"),
    "wxWindows": Term("LGPL-2.0-or-later", "WxWindows-exception-3.1"),
}

_ID = re.compile(r"^(?:DocumentRef-[A-Za-z0-9.\-]+:)?[A-Za-z0-9][A-Za-z0-9.\-]*\+?$")
_TOKEN = re.compile(r"\s*(\(|\)|[^\s()]+)")


class SpdxError(ValueError):
    pass


def _tokens(expression: str) -> list[str]:
    text = expression.strip()
    tokens: list[str] = []
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            break
        tokens.append(match.group(1))
        position = match.end()
    return tokens


def _term(identifier: str, exception: str | None) -> Term:
    plus = identifier.endswith("+")
    base = identifier[:-1] if plus else identifier
    current = DEPRECATED.get(base, Term(base))
    licence = current.licence
    if plus:
        # "X+" means X or any later version.
        if licence.endswith("-only"):
            licence = licence[: -len("-only")] + "-or-later"
        elif not licence.endswith("-or-later"):
            licence = licence + "+"
    return Term(licence, exception or current.exception)


def parse(expression: str) -> Tree:
    """Parse an SPDX expression. Raises SpdxError if it is not one."""
    tokens = _tokens(expression)
    if not tokens:
        raise SpdxError("empty")
    position = 0

    def peek() -> str | None:
        return tokens[position] if position < len(tokens) else None

    def take() -> str:
        nonlocal position
        if position >= len(tokens):
            raise SpdxError("unexpected end")
        token = tokens[position]
        position += 1
        return token

    def operator(token: str | None, name: str) -> bool:
        # SPDX operators are upper case; lower case is accepted, as npm does.
        return token is not None and token.upper() == name and token in (name, name.lower())

    def atom() -> Tree:
        token = take()
        if token == "(":
            inner = disjunction()
            if take() != ")":
                raise SpdxError("unbalanced parentheses")
            return inner
        if token == ")" or operator(token, "AND") or operator(token, "OR") or operator(token, "WITH"):
            raise SpdxError(f"unexpected {token!r}")
        if not _ID.match(token):
            raise SpdxError(f"not a licence id: {token!r}")
        exception = None
        if operator(peek(), "WITH"):
            take()
            exception = take()
            if not _ID.match(exception) or exception.endswith("+"):
                raise SpdxError(f"not an exception id: {exception!r}")
        return _term(token, exception)

    def conjunction() -> Tree:
        left = atom()
        while operator(peek(), "AND"):
            take()
            left = Node(left, "and", atom())
        return left

    def disjunction() -> Tree:
        left = conjunction()
        while operator(peek(), "OR"):
            take()
            left = Node(left, "or", conjunction())
        return left

    tree = disjunction()
    if position != len(tokens):
        raise SpdxError(f"unexpected {tokens[position]!r}")
    return tree


def satisfies(tree: Tree, accept: Callable[[Term], bool]) -> bool:
    if isinstance(tree, Term):
        return accept(tree)
    if tree.conjunction == "or":
        return satisfies(tree.left, accept) or satisfies(tree.right, accept)
    return satisfies(tree.left, accept) and satisfies(tree.right, accept)


def terms(tree: Tree) -> list[Term]:
    if isinstance(tree, Term):
        return [tree]
    return terms(tree.left) + terms(tree.right)


# --------------------------------------------------------------------------
# Policy


@dataclass
class Package:
    ecosystem: str  # "python", "rust" or "js"
    name: str
    version: str
    licence: str
    production: bool
    source: str = "declared"

    @property
    def id(self) -> str:
        return f"{self.ecosystem}:{self.name}@{self.version}"


@dataclass
class Verdict:
    ok: bool
    reason: str = ""
    exception: dict | None = None


@dataclass
class Policy:
    allowed: list[str]
    allowed_per_package: list[str]
    denied: list[str]
    exceptions: list[dict] = field(default_factory=list)
    clarifications: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "Policy":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            allowed=list(data.get("allowed", [])),
            allowed_per_package=list(data.get("allowedPerPackage", [])),
            denied=list(data.get("denied", [])),
            exceptions=list(data.get("exceptions", [])),
            clarifications=list(data.get("clarifications", [])),
        )


def _matches(entry: dict, pkg: Package) -> bool:
    ecosystem = entry.get("ecosystem")
    return (
        entry.get("package") == pkg.name
        and entry.get("version") == pkg.version
        and (ecosystem is None or ecosystem == pkg.ecosystem)
    )


def clarify(pkg: Package, policy: Policy) -> Package:
    for entry in policy.clarifications:
        if _matches(entry, pkg):
            pkg.licence = entry.get("licence", "")
            pkg.source = "clarified"
    return pkg


def evaluate(pkg: Package, policy: Policy) -> Verdict:
    try:
        tree = parse(pkg.licence)
    except SpdxError:
        return Verdict(
            False,
            f'{pkg.id} has no valid SPDX licence ("{pkg.licence}"); '
            "add a clarification to licence-policy.json once you have read its licence",
        )

    def in_list(items: Iterable[str]) -> Callable[[Term], bool]:
        names = set(items)
        return lambda item: item.key() in names

    def is_denied(item: Term) -> bool:
        return (
            item.key() in policy.denied
            or item.licence in policy.denied
            or (item.exception is not None and item.exception in policy.denied)
        )

    if satisfies(tree, in_list(policy.allowed)):
        return Verdict(True)

    if not satisfies(tree, lambda item: not is_denied(item)):
        denied = ", ".join(item.key() for item in terms(tree) if is_denied(item))
        return Verdict(False, f"{pkg.id} is under a denied licence ({denied})")

    if pkg.ecosystem == "python" and pkg.production:
        return Verdict(
            False,
            f"{pkg.id} is under {pkg.licence}; the engine ships only libraries "
            "under a licence in allowed, with no exceptions",
        )

    exception = next((entry for entry in policy.exceptions if _matches(entry, pkg)), None)
    if exception is None or exception.get("licence") != pkg.licence:
        return Verdict(
            False,
            f"{pkg.id} is under {pkg.licence}, which needs a recorded exception in licence-policy.json",
        )
    if not satisfies(tree, in_list(policy.allowed + policy.allowed_per_package)):
        return Verdict(
            False, f"{pkg.id} is under {pkg.licence}, which the policy does not allow even with an exception"
        )
    if not all(str(exception.get(key, "")).strip() for key in ("reason", "approver", "date")):
        return Verdict(False, f"the exception for {pkg.id} needs a reason, an approver and a date")
    if exception.get("scope") == "development" and pkg.production:
        return Verdict(False, f"{pkg.id} has a development-only exception but ships with the app")
    return Verdict(True, exception=exception)


def policy_problems(policy: Policy) -> list[str]:
    """Problems with the policy file itself."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for name, items in (
        ("allowed", policy.allowed),
        ("allowedPerPackage", policy.allowed_per_package),
        ("denied", policy.denied),
    ):
        for licence in items:
            if licence in seen:
                problems.append(f"{licence} is in both {seen[licence]} and {name}")
            seen[licence] = name
    for kind, entries, required in (
        ("exception", policy.exceptions, ("package", "version", "licence", "scope", "reason", "approver", "date")),
        ("clarification", policy.clarifications, ("package", "version", "licence", "source")),
    ):
        for entry in entries:
            missing = [key for key in required if not str(entry.get(key, "")).strip()]
            if missing:
                label = f"{entry.get('package', '?')}@{entry.get('version', '?')}"
                problems.append(f"the {kind} for {label} is missing {', '.join(missing)}")
    for entry in policy.exceptions:
        if entry.get("scope") not in ("development", "all"):
            problems.append(f"the exception for {entry.get('package')} needs scope development or all")
    return problems


# --------------------------------------------------------------------------
# Python


def normalise_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# Unambiguous non-SPDX values found in Python metadata, and what they mean.
# Anything not here, such as the bare "BSD License" classifier, needs a
# clarification, because it does not say which BSD licence.
PYTHON_LICENCE_NAMES: dict[str, str] = {
    "mit": "MIT",
    "mit license": "MIT",
    "the mit license": "MIT",
    "mit-0": "MIT-0",
    "isc": "ISC",
    "isc license": "ISC",
    "isc license (iscl)": "ISC",
    "apache 2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "apache software license 2.0": "Apache-2.0",
    "apache 2": "Apache-2.0",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd 2-clause": "BSD-2-Clause",
    "bsd 2-clause license": "BSD-2-Clause",
    "2-clause bsd": "BSD-2-Clause",
    "2-clause bsd license": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "bsd 3-clause": "BSD-3-Clause",
    "bsd 3-clause license": "BSD-3-Clause",
    "new bsd": "BSD-3-Clause",
    "new bsd license": "BSD-3-Clause",
    "modified bsd": "BSD-3-Clause",
    "modified bsd license": "BSD-3-Clause",
    "3-clause bsd": "BSD-3-Clause",
    "3-clause bsd license": "BSD-3-Clause",
    "mpl-2.0": "MPL-2.0",
    "mpl 2.0": "MPL-2.0",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "cc0-1.0": "CC0-1.0",
    "0bsd": "0BSD",
}

PYTHON_CLASSIFIERS: dict[str, str] = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: MIT No Attribution License (MIT-0)": "MIT-0",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Zero-Clause BSD (0BSD)": "0BSD",
    "License :: CC0 1.0 Universal (CC0 1.0) Public Domain Dedication": "CC0-1.0",
    "License :: OSI Approved :: Python Software Foundation License": "Python-2.0",
    "License :: OSI Approved :: GNU Affero General Public License v3 or later (AGPLv3+)": "AGPL-3.0-or-later",
    "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)": "GPL-3.0-or-later",
    "License :: OSI Approved :: GNU General Public License v2 (GPLv2)": "GPL-2.0-only",
    "License :: OSI Approved :: GNU Lesser General Public License v3 or later (LGPLv3+)": "LGPL-3.0-or-later",
}

_PYTHON_DUMP = r"""
import json, importlib.metadata as md
out = []
for dist in md.distributions():
    meta = dist.metadata
    out.append({
        "name": meta.get("Name") or "",
        "version": meta.get("Version") or "",
        "expression": meta.get("License-Expression") or "",
        "license": meta.get("License") or "",
        "classifiers": [c for c in (meta.get_all("Classifier") or []) if c.startswith("License ::")],
    })
print(json.dumps(out))
"""


def python_licence(record: dict) -> tuple[str, str]:
    """The SPDX licence a distribution's metadata states, and where it came from."""
    expression = record.get("expression", "").strip()
    if expression:
        return expression, "License-Expression"
    declared = record.get("license", "").strip()
    if declared and "\n" not in declared:
        try:
            parse(declared)
            return declared, "License"
        except SpdxError:
            mapped = PYTHON_LICENCE_NAMES.get(declared.lower())
            if mapped:
                return mapped, "License"
    classifiers = record.get("classifiers", [])
    mapped = [PYTHON_CLASSIFIERS[c] for c in classifiers if c in PYTHON_CLASSIFIERS]
    if mapped and len(mapped) == len(classifiers):
        return " OR ".join(dict.fromkeys(mapped)), "classifiers"
    summary = declared.splitlines()[0][:80] if declared else "; ".join(classifiers) or "none"
    return summary, "unreadable"


def python_packages(root: Path, python: str | None) -> list[Package]:
    engine = root / "engine"
    if python is None:
        candidates = [engine / ".venv" / "bin" / "python", engine / ".venv" / "Scripts" / "python.exe"]
        found = next((c for c in candidates if c.exists()), None)
        if found is None:
            raise ToolError("no engine environment: run `uv sync --project engine --frozen --all-groups` first")
        python = str(found)
    dump = run([python, "-I", "-c", _PYTHON_DUMP], cwd=root)
    shipped_text = run(
        # Every group but dev ships: the base runtime, and the optional
        # add-ons such as duckdb (#137) that the shell can fetch.
        ["uv", "export", "--project", str(engine), "--frozen", "--all-groups", "--no-dev", "--no-hashes",
         "--no-emit-project", "--no-header", "--no-annotate", "--format", "requirements.txt"],
        cwd=root,
    )
    shipped = set()
    for line in shipped_text.splitlines():
        line = line.split(";")[0].strip()
        if line and not line.startswith(("#", "-")):
            shipped.add(normalise_name(re.split(r"[=<>!~\[ ]", line, maxsplit=1)[0]))
    project = project_name(engine / "pyproject.toml")
    packages = []
    for record in json.loads(dump):
        name = normalise_name(record["name"])
        if not name or name == project:
            continue
        licence, source = python_licence(record)
        packages.append(Package("python", name, record["version"], licence, name in shipped, source))
    return packages


def project_name(pyproject: Path) -> str | None:
    import tomllib

    try:
        return normalise_name(tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["name"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return None


# --------------------------------------------------------------------------
# Rust


def rust_licence(value: str | None) -> str:
    if not value:
        return "none"
    # Cargo once allowed "/" for OR.
    return " OR ".join(part.strip() for part in value.split("/")) if "/" in value else value


def rust_packages(root: Path) -> list[Package]:
    manifest = root / "src-tauri" / "Cargo.toml"
    data = json.loads(
        run(["cargo", "metadata", "--format-version", "1", "--locked", "--manifest-path", str(manifest)], cwd=root)
    )
    members = set(data["workspace_members"])
    nodes = {node["id"]: node for node in data["resolve"]["nodes"]}
    shipped: set[str] = set()
    queue = list(members)
    while queue:
        current = queue.pop()
        if current in shipped:
            continue
        shipped.add(current)
        for dep in nodes[current].get("deps", []):
            if any(kind.get("kind") is None for kind in dep.get("dep_kinds", [])):
                queue.append(dep["pkg"])
    packages = []
    for pkg in data["packages"]:
        if pkg["id"] in members or pkg["id"] not in nodes:
            continue
        packages.append(
            Package("rust", pkg["name"], pkg["version"], rust_licence(pkg.get("license")), pkg["id"] in shipped)
        )
    return packages


# --------------------------------------------------------------------------
# JavaScript


def js_packages(root: Path) -> list[Package]:
    directory = root / "app"

    def listing(*extra: str) -> dict[tuple[str, str], str]:
        # Run inside app/, so Corepack picks the pnpm that app/package.json names.
        data = json.loads(run(["pnpm", "licenses", "list", "--json", *extra], cwd=directory))
        found: dict[tuple[str, str], str] = {}
        for group, entries in data.items():
            for entry in entries:
                for version in entry.get("versions") or [entry.get("version", "")]:
                    found[(entry["name"], version)] = entry.get("license") or group
        return found

    everything = listing()
    shipped = listing("--prod")
    return [
        Package("js", name, version, licence, (name, version) in shipped)
        for (name, version), licence in sorted(everything.items())
    ]


# --------------------------------------------------------------------------


class ToolError(RuntimeError):
    pass


def run(command: list[str], cwd: Path) -> str:
    if shutil.which(command[0]) is None and not os.path.exists(command[0]):
        raise ToolError(f"{command[0]} is not installed")
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise ToolError(f"`{' '.join(command[:4])} …` failed:\n{result.stderr.strip()}")
    return result.stdout


ECOSYSTEMS = {
    "python": ("engine/uv.lock", "the engine"),
    "rust": ("src-tauri/Cargo.lock", "the shell"),
    "js": ("app/pnpm-lock.yaml", "the interface"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--policy", type=Path, help="defaults to licence-policy.json in the root")
    parser.add_argument("--python-env", help="the engine environment's interpreter")
    parser.add_argument("--summary", type=Path, help="write a JSON inventory of every package here")
    parser.add_argument(
        "--require", default="", help="comma-separated ecosystems that must be present (python, rust, js)"
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    policy = Policy.load(args.policy or root / "licence-policy.json")

    problems = policy_problems(policy)
    for problem in problems:
        print(f"licence-policy.json: {problem}", file=sys.stderr)
    if problems:
        return 1

    required = {item.strip() for item in args.require.split(",") if item.strip()}
    unknown = required - ECOSYSTEMS.keys()
    if unknown:
        parser.error(f"unknown ecosystem: {', '.join(sorted(unknown))}")

    packages: list[Package] = []
    try:
        for ecosystem, (lockfile, part) in ECOSYSTEMS.items():
            if not (root / lockfile).exists():
                if ecosystem in required:
                    print(f"{lockfile} is required but missing", file=sys.stderr)
                    return 1
                print(f"{part}: no {lockfile} yet, skipped")
                continue
            if ecosystem == "python":
                found = python_packages(root, args.python_env)
            elif ecosystem == "rust":
                found = rust_packages(root)
            else:
                found = js_packages(root)
            if not found:
                print(f"{part}: {lockfile} exists but no packages were found", file=sys.stderr)
                return 1
            shipped = sum(pkg.production for pkg in found)
            print(f"{part}: {len(found)} packages, {shipped} shipped")
            packages.extend(found)
    except ToolError as error:
        print(error, file=sys.stderr)
        return 2

    failures: list[str] = []
    inventory = []
    for pkg in packages:
        verdict = evaluate(clarify(pkg, policy), policy)
        if not verdict.ok:
            failures.append(verdict.reason)
        inventory.append(
            {
                "ecosystem": pkg.ecosystem,
                "name": pkg.name,
                "version": pkg.version,
                "licence": pkg.licence,
                "licenceSource": pkg.source,
                "shipped": pkg.production,
                "ok": verdict.ok,
                **({"exception": verdict.exception["reason"]} if verdict.exception else {}),
            }
        )

    unused = [
        f"{kind} for {entry.get('package')}@{entry.get('version')}"
        for kind, entries in (("exception", policy.exceptions), ("clarification", policy.clarifications))
        for entry in entries
        if not any(_matches(entry, pkg) for pkg in packages)
    ]

    if args.summary:
        args.summary.write_text(
            json.dumps({"packages": inventory, "failures": failures}, indent=2) + "\n", encoding="utf-8"
        )

    for failure in sorted(failures):
        print(f"FAIL {failure}", file=sys.stderr)
    for entry in unused:
        print(f"FAIL the {entry} matches no installed package; remove it", file=sys.stderr)
    if failures or unused:
        return 1
    if not packages:
        print("No dependency lockfiles yet, so nothing to check.")
    else:
        print(f"All {len(packages)} packages pass licence-policy.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
