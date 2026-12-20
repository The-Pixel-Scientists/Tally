#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run a test analysis with the Python runtime inside an installed Tally.

Finds the bundled interpreter under a folder (an install location, a mounted
disk image or an extracted AppImage), then runs a Welch t-test and a linear
regression with it, on fixed data, through SciPy and statsmodels, and checks
both against the same figures worked out by hand in plain Python. It also
imports the engine. Nothing here needs the interface or the shell.

Usage:
    python3 scripts/smoke_runtime.py --search FOLDER [FOLDER ...]
    python3 scripts/smoke_runtime.py --python PATH

Standard library only.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

NAMES = ("python.exe",) if os.name == "nt" else ("python3",)

# Runs inside the bundled interpreter, with -I so nothing outside it is read.
ANALYSIS = r"""
import math, statistics, sys
import numpy as np
from scipy import stats
import statsmodels.api as sm
import tally_engine

a = [5.1, 4.9, 6.2, 5.8, 6.0, 5.5, 5.3, 6.1]
b = [6.3, 6.6, 5.9, 7.0, 6.8, 6.4, 7.2, 6.1, 6.9]

# Welch's t-test by hand.
va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
t_hand = (statistics.mean(a) - statistics.mean(b)) / math.sqrt(va + vb)
df_hand = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
result = stats.ttest_ind(a, b, equal_var=False)
assert math.isclose(result.statistic, t_hand, rel_tol=1e-12), (result.statistic, t_hand)
assert math.isclose(result.df, df_hand, rel_tol=1e-12), (result.df, df_hand)
assert 0 < result.pvalue < 0.01, result.pvalue

# Least squares slope and intercept by hand.
x = list(range(1, 11))
y = [2.0, 4.1, 6.2, 7.9, 10.1, 12.2, 13.8, 16.1, 18.0, 20.2]
mx, my = statistics.mean(x), statistics.mean(y)
slope = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / sum((xi - mx) ** 2 for xi in x)
intercept = my - slope * mx
fit = sm.OLS(np.array(y), sm.add_constant(np.array(x, dtype=float))).fit()
assert math.isclose(fit.params[1], slope, rel_tol=1e-10), (fit.params[1], slope)
assert math.isclose(fit.params[0], intercept, rel_tol=1e-9, abs_tol=1e-12), (fit.params[0], intercept)

print(f"Python {sys.version.split()[0]} at {sys.executable}")
print(f"Welch t = {result.statistic:.4f}, df = {result.df:.2f}, p = {result.pvalue:.5f}")
print(f"OLS slope = {fit.params[1]:.4f}, intercept = {fit.params[0]:.4f}")
"""


def find(folders: list[Path]) -> Path:
    found: list[Path] = []
    for folder in folders:
        if not folder.exists():
            continue
        for pyembed in folder.rglob("pyembed"):
            for name in NAMES:
                for candidate in (pyembed / "python" / name, pyembed / "python" / "bin" / name):
                    if candidate.is_file():
                        found.append(candidate)
    if len(found) != 1:
        listing = "\n  ".join(str(path) for path in found) or "none"
        raise SystemExit(f"expected one bundled interpreter under {', '.join(map(str, folders))}, found:\n  {listing}")
    return found[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--search", type=Path, nargs="+")
    group.add_argument("--python", type=Path)
    args = parser.parse_args(argv)
    # Absolute, because the run below starts in the interpreter's own folder.
    python = (args.python or find(args.search)).resolve()
    # Run from an empty folder, with a clean environment, so the analysis can
    # only use what was installed.
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    result = subprocess.run([str(python), "-I", "-c", ANALYSIS], cwd=python.parent, env=env)
    if result.returncode != 0:
        print("The test analysis failed in the bundled runtime.", file=sys.stderr)
        return 1
    print("The test analysis passed in the bundled runtime.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
