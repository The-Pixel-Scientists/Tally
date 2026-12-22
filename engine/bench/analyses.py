# SPDX-License-Identifier: AGPL-3.0-or-later
"""How long every analysis takes on a big file, and what memory it needs.

    uv run python bench/analyses.py [--rows 100000] [--only cfa,manova] [--every] [--limit 60]

The analyses and their choices are the ones the interface's end-to-end test
runs (app/e2e/cases.json), on the same made-up data drawn again and again
until there are enough cases, with a little noise on the measures so that
their values differ as real ones do. Each runs in a process of its own, so
its peak memory is its own, and is stopped after --limit seconds. Results go
to stdout as a Markdown table, slowest first. Not a test: its figures depend
on the machine.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = HERE.parent.parent / "app" / "e2e" / "cases.json"


def grown(name: str, rows: int):
    """The made-up file with this many cases. A series and a table of studies keep their own size: each case is a month or a study."""
    import numpy as np
    import pandas as pd

    df = pd.read_csv(HERE.parent / "tests" / "data" / name)
    if name in ("series.csv", "studies.csv"):
        return df
    rng = np.random.default_rng(1)
    out = df.iloc[rng.integers(0, len(df), rows)].reset_index(drop=True)
    for col in df.select_dtypes("number"):
        if (df[col].dropna() % 1 != 0).any() and col != "wt":
            out[col] = (out[col] + rng.normal(0, df[col].std() / 50, rows)).clip(df[col].min(), df[col].max())
    return out


def every_case() -> list[dict]:
    """Every plain run of an analysis in the engine's tests, as the script that writes CASES finds them."""
    import runpy

    return runpy.run_path(str(CASES.parent.parent / "scripts" / "e2e-cases.py"))["cases"](every=True)


def one(case: dict, rows: int) -> None:
    """Run one analysis in this process and print how long it took."""
    import resource

    sys.path.insert(0, str(HERE.parent / "tests"))
    from test_compare import KNOWN

    from tally_engine.datasets import Files, Problem
    from tally_engine.procedures import run as run_procedure
    from tally_engine.storage import LocalStore

    with tempfile.TemporaryDirectory() as folder:
        files = Files(LocalStore(Path(folder) / "store"))
        meta = files.create("Bench", grown(case["file"] or "study.csv", rows), dict(KNOWN) if case["known"] else None)
        meta["weight"] = case["weight"]
        files.write_meta(meta)
        run = lambda: run_procedure(case["procedure"], {"slots": case["slots"], "options": case["options"]}, files, meta)
        before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        start = time.perf_counter()
        try:
            out, said = run(), ""
        except Problem as e:
            out, said = None, str(e)
        took = time.perf_counter() - start
        size = len(json.dumps(out)) if out else 0
        grew = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before
    print(json.dumps({"seconds": took, "memory": grew / 1024, "size": size / 1024, "said": said}))


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--rows", type=int, default=100_000)
    ask.add_argument("--only", default="")
    ask.add_argument("--limit", type=float, default=60)
    ask.add_argument("--every", action="store_true", help="every way the engine's tests run each analysis, not only the first")
    ask.add_argument("--one", help=argparse.SUPPRESS)
    a = ask.parse_args()
    if a.one:
        one(json.loads(a.one), a.rows)
        return
    only = set(filter(None, a.only.split(",")))
    found = []
    for case in every_case() if a.every else json.loads(CASES.read_text()):
        if only and case["procedure"] not in only:
            continue
        command = [sys.executable, __file__, "--rows", str(a.rows), "--one", json.dumps(case)]
        try:
            p = subprocess.run(command, capture_output=True, text=True, timeout=a.limit)
            got = json.loads(p.stdout.splitlines()[-1]) if p.returncode == 0 else {"seconds": 0, "memory": 0, "size": 0, "said": "It failed: " + (p.stderr.strip().splitlines() or ["no message"])[-1]}
        except subprocess.TimeoutExpired:
            got = {"seconds": a.limit, "memory": 0, "size": 0, "said": f"Stopped after {a.limit:g} seconds"}
        found.append((case["procedure"] + (" " + json.dumps(case["options"], ensure_ascii=False).replace("|", " ") if a.every else ""), got))
    print(f"| Analysis, {a.rows:,} cases | Seconds | Memory it added, MB | Result, KB | Said |\n|---|---|---|---|---|")
    for name, got in sorted(found, key=lambda x: -x[1]["seconds"]):
        print(f"| {name} | {got['seconds']:.2f} | {got['memory']:.0f} | {got['size']:.0f} | {got['said']} |")


if __name__ == "__main__":
    main()
