"""DuckDB, for steps on files too big to hold whole (issue #137).

DuckDB is an optional add-on (addons.py): Tally works without it, and
pandas stays the way every step is done on an ordinary file. This module is
imported only when a step might use DuckDB, and DuckDB itself only when it
does, so an engine without the add-on starts and runs as before.

A step goes to DuckDB when three things hold: the add-on is installed, the
file is too big to read whole comfortably (more cells than the data check
holds at once, memory.whole_cells), and the step is one DuckDB does here
exactly as pandas does. When the file is that big but the add-on is
missing, the step still runs in pandas, and its answer carries
suggest: "duckdb" for the interface to offer the add-on.

DuckDB reads only the columns a step needs, straight from the file's
Parquet, so the whole file is never in memory. Every step here is tested
against the pandas way, figure for figure (tests/test_duck.py).

TALLY_DUCKDB=never keeps every step in pandas; TALLY_DUCKDB=always sends
every step it can take, whatever the file's size (for the tests).
"""

from __future__ import annotations

import importlib.util
import os
import re

import pandas as pd

from . import memory
from .datasets import Problem, clean_name

# Aggregate's summaries, as DuckDB works them out: the same figures as
# transforms.AGG. "first" and "last" are the first and last valid values in
# file order; a median is the midpoint of the two middle values, as pandas
# takes it.
AGG_SQL = {
    "mean": "avg({c})",
    "median": "quantile_cont({c}, 0.5)",
    "sum": "sum({c})",
    "sd": "stddev_samp({c})",
    "min": "min({c})",
    "max": "max({c})",
    "n": "CAST(count({c}) AS DOUBLE)",
    "first": "arg_min({c}, __row) FILTER (WHERE {c} IS NOT NULL)",
    "last": "arg_max({c}, __row) FILTER (WHERE {c} IS NOT NULL)",
    "pct_gt0": "100 * avg(CASE WHEN {c} > 0 THEN 1.0 ELSE 0.0 END) FILTER (WHERE {c} IS NOT NULL)",
}


def installed() -> bool:
    """Whether the add-on is there, without importing it."""
    return importlib.util.find_spec("duckdb") is not None


def mode() -> str:
    return (os.environ.get("TALLY_DUCKDB") or "auto").strip().lower()


def big(meta: dict) -> bool:
    """Too big to read whole comfortably: more cells than the data check
    holds as one table on this computer."""
    if mode() == "always":
        return True
    return int(meta.get("rows") or 0) * len(meta.get("variables") or []) > memory.whole_cells()


def takes(op: str, meta: dict, o: dict) -> bool:
    """Whether DuckDB can do this step here exactly as pandas does."""
    if op != "aggregate":
        return False
    from .procedures import design_of_file

    if (meta.get("filter") or {}).get("expr"):       # filters are written in Tally's own formula language
        return False
    if design_of_file(meta).get("weight"):           # weighted summaries are survey.py's
        return False
    return all(isinstance(m, dict) and m.get("fn") in AGG_SQL for m in (o.get("measures") or []))


def choose(op: str, meta: dict, o: dict) -> str:
    """"duckdb" to do the step in DuckDB, "suggest" to do it in pandas and
    offer the add-on, or "pandas"."""
    if mode() == "never" or not takes(op, meta, o) or not big(meta):
        return "pandas"
    return "duckdb" if installed() else "suggest"


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def cleaned(var: dict, params: list) -> str:
    """A variable with its own missing codes set aside, as apply_missing
    sets them aside (datasets.missing_mask)."""
    c = quote(var["name"])
    tests = []
    codes = var.get("missing") or []
    if codes:
        if var["type"] == "number":
            vals = [float(code) for code in codes if isinstance(code, (int, float)) or re.fullmatch(r"-?\d+(\.\d+)?", str(code))]
        else:
            vals = [str(code) for code in codes]
        if vals:
            tests.append(f"{c} IN ({', '.join('?' for _ in vals)})")
            params.extend(vals)
    span = var.get("missing_range")
    if span and var["type"] == "number":
        tests.append(f"({c} >= ? AND {c} <= ?)")
        params += [float("-inf") if span[0] is None else float(span[0]), float("inf") if span[1] is None else float(span[1])]
    return f"CASE WHEN {' OR '.join(tests)} THEN NULL ELSE {c} END" if tests else c


def connect():
    import duckdb

    free = memory.available() or 2 * memory.GB
    return duckdb.connect(":memory:", config={"memory_limit": f"{max(256, int(free * 0.5 / memory.MB))}MB"})


def aggregate(files, meta: dict, o: dict) -> dict:
    """Aggregate (transforms.aggregate) for an unweighted, unfiltered file:
    one row per group, read by DuckDB from the file's Parquet a column at a
    time. Gives what transforms.aggregate gives."""
    from .transforms import AGG, _need, _vars, aggregate_measure

    by = _need(meta, o.get("by"))
    if not by:
        raise Problem("Choose at least one variable to group by.")
    info = _vars(meta)
    taken = set(by) | {"N_cases"}
    plan = []
    for m in o.get("measures") or []:
        n, fn, name = aggregate_measure(meta, info, m, taken)
        taken.add(name)
        plan.append((n, fn, name))
    need = list(dict.fromkeys(by + [n for n, _, _ in plan]))
    params: list = []
    inner = ", ".join(f"{cleaned(info[v], params)} AS {quote(v)}" for v in need)
    sums = ", ".join(["CAST(count(*) AS DOUBLE) AS N_cases"] + [f"{AGG_SQL[fn].format(c=quote(n))} AS {quote(name)}" for n, fn, name in plan])
    keys = ", ".join(quote(b) for b in by)
    sql = (f"SELECT {keys}, {sums} FROM (SELECT {inner}, file_row_number AS __row FROM read_parquet(?, file_row_number = true)) "
           f"WHERE {' AND '.join(f'{quote(b)} IS NOT NULL' for b in by)} GROUP BY {keys} ORDER BY {keys}")
    with connect() as con:
        out = con.execute(sql, params + [str(files.local_parquet(meta))]).df()      # the codes come first in the query, then the file
    if not len(out):
        raise Problem("No case has a value for the grouping variables.")
    for b in by:
        if info[b]["type"] == "number":
            out[b] = out[b].astype("float64")
    known = {b: info[b] for b in by}
    known["N_cases"] = {"label": "Number of cases", "measure": "scale", "decimals": 0}
    for n, fn, name in plan:
        known[name] = {"label": f"{AGG[fn][0]} of {info[n].get('label') or n}", "measure": "scale"}
        if info[n]["type"] == "number" or fn not in ("first", "last"):
            out[name] = pd.to_numeric(out[name], errors="coerce").astype("float64")
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (aggregated)"), "df": out.reset_index(drop=True), "known": known},
            "say": f"A new file with {len(out):,} rows was made."}

