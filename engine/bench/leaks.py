"""Does the engine give memory back? Opens a file, runs analyses on it,
changes it, undoes, downloads, saves a project and closes it, over and over
in one process, and prints the process's resident memory (RSS) after each
round. Memory that climbs round after round is a leak; memory that rises in
the first rounds and then holds is the libraries warming up.

    uv run python bench/leaks.py --rounds 200 --rows 50000

It is not a test: it takes minutes. Linux only (it reads /proc).
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rss_mb() -> float:
    with open("/proc/self/status", encoding="ascii") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    return 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=200)
    ap.add_argument("--rows", type=int, default=50_000)
    ap.add_argument("--traced", action="store_true", help="also list the Python objects that grew (slower)")
    ap.add_argument("--every", type=int, default=10, help="print every n rounds")
    a = ap.parse_args()

    import numpy as np
    import pandas as pd

    sys.path.insert(0, str(HERE.parent))
    from fastapi.testclient import TestClient

    from tally_engine.app import create_app
    from tally_engine.storage import LocalStore

    folder = tempfile.mkdtemp(prefix="tally-leaks-")
    rng = np.random.default_rng(1)
    n = a.rows
    df = pd.DataFrame({
        "age": rng.integers(18, 90, n).astype(float), "score": rng.normal(50, 10, n),
        "group": rng.integers(1, 4, n).astype(float), "region": rng.choice(["north", "south", "east", "west"], n),
        "passed": rng.integers(0, 2, n).astype(float), "wt": rng.uniform(0.5, 2, n),
    })
    src = os.path.join(folder, "study.csv")
    df.to_csv(src, index=False)
    del df

    c = TestClient(create_app(LocalStore(os.path.join(folder, "store"))))
    runs = [
        ("frequencies", {"slots": {"vars": ["region"]}}),
        ("descriptives", {"slots": {"vars": ["age", "score"]}}),
        ("crosstabs", {"slots": {"rows": ["region"], "cols": ["group"]}}),
        ("regression_linear", {"slots": {"dependent": ["score"], "covariates": ["age"], "factors": ["region"]}}),
        ("regression_logistic", {"slots": {"dependent": ["passed"], "covariates": ["age", "score"]}}),
        ("ttest_independent", {"slots": {"vars": ["score"], "by": ["passed"]}}),
    ]
    start = time.time()
    seen = []
    for i in range(1, a.rounds + 1):
        f = c.post("/files/open", json={"path": src, "anyway": True}).json()["file"]
        url = f"/files/{f['id']}"
        c.get(f"{url}/rows?limit=100")
        c.get(f"{url}/check")
        for pid, spec in runs:
            r = c.post(f"{url}/run", json={"procedure": pid, "spec": spec})
            assert r.status_code == 200, (pid, r.text[:300])
        c.post(f"{url}/transform", json={"op": "compute", "target": "twice", "expr": "age * 2"})
        c.post(f"{url}/undo")
        c.get(f"{url}/download?format=csv")
        c.post(f"{url}/save", json={"path": os.path.join(folder, "study.tally")})
        assert c.delete(url).status_code == 200
        gc.collect()
        seen.append(rss_mb())
        if i == 20 and a.traced:
            tracemalloc.start()
            before = tracemalloc.take_snapshot()
        if i % a.every == 0 or i == 1:
            print(json.dumps({"round": i, "rss_mb": round(seen[-1], 1), "seconds": round(time.time() - start, 1),
                              "open_files": len(os.listdir("/proc/self/fd")), "threads": threading.active_count(),
                              "files_kept": sum(1 for p in Path(folder, "store").rglob("*") if p.is_file())}), flush=True)
    if a.traced and a.rounds > 20:
        grown = tracemalloc.take_snapshot().compare_to(before, "lineno")
        print("Python objects still held since round 20, largest first:")
        for stat in grown[:8]:
            print(" ", stat)
    tenth = max(1, len(seen) // 10)
    early, late = sum(seen[tenth:2 * tenth]) / tenth, sum(seen[-tenth:]) / tenth
    print(json.dumps({"rounds": a.rounds, "rows": n, "first_mb": round(seen[0], 1), "after_warmup_mb": round(early, 1),
                      "last_mb": round(late, 1), "growth_per_100_rounds_mb": round((late - early) / max(1, len(seen) - 2 * tenth) * 100, 1)}))


if __name__ == "__main__":
    main()
