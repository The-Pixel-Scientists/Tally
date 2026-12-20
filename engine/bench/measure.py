"""How far the engine goes before a file is too big: time and peak memory
for the steps a person takes on a file, at growing sizes.

    uv run python bench/measure.py [--rows 100000,500000,1000000] [--cols 40] [--format csv]

Each size runs in a fresh process, so its peak memory is its own: the
engine's alone, as the file is made by another. The data
is made up: a third of the columns numbers, a third codes from 1 to 5, a
third short text, and a weight. Results go to stdout as a Markdown table.
Not a test: it takes minutes and its figures depend on the machine.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def make(rows: int, cols: int, path: str) -> None:
    """The made-up file, written by a process of its own so that making it
    does not count in the engine's peak memory."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(1)
    third = max(1, (cols - 1) // 3)
    df = pd.DataFrame({f"n{i}": rng.normal(50, 10, rows) for i in range(third)})
    for i in range(third):
        df[f"c{i}"] = rng.integers(1, 6, rows).astype(float)
    words = np.array(["north", "south", "east", "west", "centre"])
    for i in range(cols - 1 - 2 * third):
        df[f"t{i}"] = words[rng.integers(0, 5, rows)]
    df["wt"] = rng.uniform(0.5, 2, rows)
    if path.endswith(".csv"):
        df.to_csv(path, index=False)
    else:
        df.to_parquet(path)


def one(rows: int, cols: int, path: str, folder: str) -> dict:
    import resource

    sys.path.insert(0, str(HERE.parent))
    from fastapi.testclient import TestClient

    from tally_engine.app import create_app
    from tally_engine.storage import LocalStore

    out: dict = {"rows": rows, "cols": cols, "file_mb": round(os.path.getsize(path) / 1e6, 1)}
    third = max(1, (cols - 1) // 3)

    def peak_mb():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024   # kilobytes on Linux

    base = peak_mb()
    c = TestClient(create_app(LocalStore(os.path.join(folder, "store"))))

    def step(name, fn):
        t = time.perf_counter()
        try:
            r = fn()
            ok = r.status_code == 200
            note = "" if ok else r.json().get("error", "")[:80]
        except MemoryError:
            ok, note = False, "MemoryError"
        out[name] = {"s": round(time.perf_counter() - t, 2), "ok": ok, "peak_mb": round(peak_mb()), **({"note": note} if note else {})}
        return r if ok else None

    opened = step("open", lambda: c.post("/files/open", json={"path": path, "anyway": True}))
    if opened is None:
        return out
    fid = opened.json()["file"]["id"]
    url = f"/files/{fid}"
    step("window", lambda: c.get(f"{url}/rows?offset={rows // 2}&limit=100&first=0&count=30"))
    step("check", lambda: c.get(f"{url}/check"))
    step("frequencies", lambda: c.post(f"{url}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["c0", "t0"]}}}))
    step("descriptives", lambda: c.post(f"{url}/run", json={"procedure": "descriptives", "spec": {"slots": {"vars": [f"n{i}" for i in range(min(5, third))]}}}))
    step("crosstabs", lambda: c.post(f"{url}/run", json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["c0"], "cols": ["t0"]}}}))
    step("compute", lambda: c.post(f"{url}/transform", json={"op": "compute", "target": "z", "expr": "n0 * 2 + c0"}))
    step("weight", lambda: c.post(f"{url}/transform", json={"op": "weight", "var": "wt"}))
    step("crosstabs_weighted", lambda: c.post(f"{url}/run", json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["c0"], "cols": ["t0"]}}}))
    step("regression", lambda: c.post(f"{url}/run", json={"procedure": "regression_linear", "spec": {"slots": {"dependent": ["n0"], "covariates": ["n1", "n2"], "factors": ["c1"]}}}))
    step("download_csv", lambda: c.get(f"{url}/download?format=csv"))
    out["base_mb"] = round(base)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", default="100000,500000,1000000,2000000")
    ap.add_argument("--cols", type=int, default=40)
    ap.add_argument("--format", default="parquet", choices=["parquet", "csv"], help="the kind of file opened")
    ap.add_argument("--one", help=argparse.SUPPRESS)
    ap.add_argument("--make", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.make:
        make(int(args.rows), args.cols, args.make)
        return
    if args.one:
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(one(int(args.rows), args.cols, args.one, folder)))
        return
    results = []
    for rows in [int(r) for r in args.rows.split(",")]:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, f"big.{args.format}")
            subprocess.run([sys.executable, __file__, "--make", path, "--rows", str(rows), "--cols", str(args.cols)], check=True)
            ran = subprocess.run([sys.executable, __file__, "--one", path, "--rows", str(rows), "--cols", str(args.cols)], capture_output=True, text=True)
            if ran.returncode != 0:
                results.append({"rows": rows, "cols": args.cols, "failed": (ran.stderr.strip().splitlines() or ["killed"])[-1][:120]})
            else:
                results.append(json.loads(ran.stdout.strip().splitlines()[-1]))
        print(json.dumps(results[-1]), file=sys.stderr, flush=True)
    steps = ["open", "window", "check", "frequencies", "descriptives", "crosstabs", "compute", "weight", "crosstabs_weighted", "regression", "download_csv"]
    print(f"Machine: {platform.platform()}, Python {platform.python_version()}, {os.cpu_count()} CPUs\n")
    print(f"| Cases | Vars | {args.format.title()} MB | " + " | ".join(steps) + " | Peak MB |")
    print("|" + "---|" * (len(steps) + 4))
    for r in results:
        if "failed" in r:
            print(f"| {r['rows']:,} | {r['cols']} | | failed: {r['failed']} |")
            continue
        cells = []
        for s in steps:
            v = r.get(s)
            cells.append("" if v is None else (f"{v['s']} s" if v["ok"] else f"refused: {v.get('note', '')}"))
        peak = max(v["peak_mb"] for k, v in r.items() if isinstance(v, dict))
        print(f"| {r['rows']:,} | {r['cols']} | {r['file_mb']} | " + " | ".join(cells) + f" | {peak:,} |")


if __name__ == "__main__":
    main()
