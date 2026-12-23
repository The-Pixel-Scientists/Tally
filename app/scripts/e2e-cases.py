# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write app/e2e/cases.json: one way to run each analysis, taken from the
engine's own tests.

Each engine test runs an analysis on the made-up data and compares its
figures with R's (engine/tests/reference). This reads those tests and keeps,
for each analysis, the first run whose file, slots and options are plain
values: the data file, whether the file's variables are described as the
tests describe them (KNOWN), its weight, the slots and the options. The
interface's end-to-end test (e2e/analyses.spec.ts) runs each one from the
dialog and checks the page shows the figures the engine gives for that same
request, which the named engine test holds to R.

Run from app/: python3 scripts/e2e-cases.py
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent.parent / "engine" / "tests"
OUT = HERE.parent / "e2e" / "cases.json"
FILES = {"study", "binary", "series", "gaps", "studies"}


def study_spec(call: ast.AST) -> dict | None:
    """study(data("study"), known=KNOWN, weight="wt") as a plain description, or None."""
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "study" and call.args):
        return None
    first = call.args[0]
    if not (isinstance(first, ast.Call) and isinstance(first.func, ast.Name) and first.func.id == "data" and first.args and isinstance(first.args[0], ast.Constant)):
        return None
    name = first.args[0].value
    if name not in FILES:
        return None
    spec = {"file": f"{name}.csv", "known": False, "weight": None}
    for kw in call.keywords:
        if kw.arg == "known" and isinstance(kw.value, ast.Name) and kw.value.id == "KNOWN":
            spec["known"] = True
        elif kw.arg == "weight" and isinstance(kw.value, ast.Constant):
            spec["weight"] = kw.value.value
        else:
            return None                     # a filter, a split or other described variables: not a plain case
    return spec


def fixtures(tree: ast.Module) -> dict[str, dict]:
    out = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and any("fixture" in ast.unparse(d) for d in node.decorator_list):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Return) and (spec := study_spec(inner.value)):
                    out[node.name] = spec
    return out


def constants(tree: ast.Module) -> dict[str, object]:
    """The module's plain constants, such as ITEMS = ["q1", ...]."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


def plain(node: ast.AST, known: dict[str, object]):
    if isinstance(node, ast.Name) and node.id in known:
        return known[node.id]
    return ast.literal_eval(node)


# Analyses whose engine test runs them on a frame built in the test, or with no file:
# the same request, written out, with the test that holds it to R.
EXTRA = [
    # R's figures are for the first 200 complete cases; the engine test cuts the file to those.
    {"procedure": "hierarchical", "file": "study.csv", "known": True, "weight": None, "slots": {"vars": ["score1", "score2", "age"]}, "options": {"k": 3},
     "checked_by": "engine/tests/test_other_families.py::test_clusters"},
    {"procedure": "power", "file": None, "known": False, "weight": None, "slots": {}, "options": {"test": "ttest_ind", "solve": "n", "effect": 0.5, "power": 0.8},
     "checked_by": "engine/tests/test_other_families.py::test_power_needs_no_file"},
]


# Read last: this file holds charts to their tables, and a case should name a test that holds the figures to R.
NOT_R = {"test_every_chart.py"}


def raises(expr: ast.expr) -> bool:
    """Whether a with item is pytest.raises(...)."""
    return isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute) and expr.func.attr == "raises"


def cases(every: bool = False) -> list[dict]:
    """The first plain run of each analysis, or every different one (engine/bench/analyses.py times those)."""
    found: dict[str, dict] = {}
    for path in sorted(TESTS.glob("test_*.py"), key=lambda p: (p.name in NOT_R, p.name)):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        shared = fixtures(tree)
        known = constants(tree)
        for fn in tree.body:
            if not (isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")):
                continue
            local = {a.arg: shared[a.arg] for a in fn.args.args if a.arg in shared}
            for node in ast.walk(fn):
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and (spec := study_spec(node.value)):
                    local[node.targets[0].id] = spec
            failing = {id(n) for w in ast.walk(fn) if isinstance(w, ast.With) and any(raises(i.context_expr) for i in w.items) for n in ast.walk(w)}
            calls = sorted((n for n in ast.walk(fn) if isinstance(n, ast.Call) and id(n) not in failing), key=lambda n: (n.lineno, n.col_offset))
            for node in calls:  # in the order the test makes them, leaving out runs it expects to fail
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("run", "run_keeping") and node.args and isinstance(node.args[0], ast.Constant)):
                    continue
                proc = node.args[0].value
                if proc in found and not every:
                    continue
                recv = node.func.value
                spec = local.get(recv.id) if isinstance(recv, ast.Name) else study_spec(recv)
                if not spec:
                    continue
                try:
                    options = plain(node.args[1], known) if len(node.args) > 1 else {}
                    slots = {kw.arg: plain(kw.value, known) for kw in node.keywords}
                except ValueError:
                    continue
                if not isinstance(options, dict) or None in slots:
                    continue
                options.pop("save", None)            # the page saves new variables only when asked; the figures are the same
                key = json.dumps([proc, slots, options, spec["weight"]]) if every and proc in found else proc
                found[key] = {"procedure": proc, **spec, "slots": slots, "options": options, "checked_by": f"engine/tests/{path.name}::{fn.name}"}
    for extra in EXTRA:
        found.setdefault(extra["procedure"], extra)
    return sorted(found.values(), key=lambda c: c["procedure"])


if __name__ == "__main__":
    got = cases()
    OUT.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(got)} analyses written to {OUT.relative_to(HERE.parent.parent)}")
