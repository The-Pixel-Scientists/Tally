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

import pandas as pd

from . import memory
from .datasets import Problem, clean_name, missing_codes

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


def cells(meta: dict | None) -> int:
    return int((meta or {}).get("rows") or 0) * len((meta or {}).get("variables") or [])


def big(meta: dict, other: dict | None = None) -> bool:
    """Too big to read whole comfortably: more cells (with Merge, in the
    two files together) than the data check holds as one table on this
    computer."""
    if mode() == "always":
        return True
    return cells(meta) + cells(other) > memory.whole_cells()


def takes(op: str, meta: dict, o: dict, other: dict | None = None) -> bool:
    """Whether DuckDB can do this step here exactly as pandas does."""
    if op == "merge":
        # Dates come back from DuckDB at another precision; such files stay in pandas.
        return other is not None and not any(v["type"] == "date" for m in (meta, other) for v in m["variables"])
    if op != "aggregate":
        return False
    from .procedures import design_of_file

    if o.get("every"):                               # periods are cut from dates by pandas
        return False
    if (meta.get("filter") or {}).get("expr"):       # filters are written in Tally's own formula language
        return False
    if design_of_file(meta).get("weight"):           # weighted summaries are survey.py's
        return False
    return all(isinstance(m, dict) and m.get("fn") in AGG_SQL for m in (o.get("measures") or []))


def choose(op: str, meta: dict, o: dict, other: dict | None = None) -> str:
    """"duckdb" to do the step in DuckDB, "suggest" to do it in pandas and
    offer the add-on, or "pandas". other: the file Merge brings in."""
    if mode() == "never" or not takes(op, meta, o, other) or not big(meta, other):
        return "pandas"
    return "duckdb" if installed() else "suggest"


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def cleaned(var: dict, params: list) -> str:
    """A variable with its own missing codes set aside, as apply_missing
    sets them aside (datasets.missing_mask)."""
    c = quote(var["name"])
    tests = []
    codes = missing_codes(var)
    if codes:
        tests.append(f"{c} IN ({', '.join('?' for _ in codes)})")
        params.extend(codes)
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
    from .transforms import AGG, _need, _vars, aggregate_measure, count_name, made_with

    by = _need(meta, o.get("by"))
    if not by:
        raise Problem("Choose at least one variable to group by.")
    info = _vars(meta)
    count = count_name(by)
    taken = set(by) | {count}
    plan = []
    for m in o.get("measures") or []:
        n, fn, name = aggregate_measure(meta, info, m, taken)
        taken.add(name)
        plan.append((n, fn, name))
    need = list(dict.fromkeys(by + [n for n, _, _ in plan]))
    params: list = []
    inner = ", ".join(f"{cleaned(info[v], params)} AS {quote(v)}" for v in need)
    sums = ", ".join([f"CAST(count(*) AS DOUBLE) AS {quote(count)}"] + [f"{AGG_SQL[fn].format(c=quote(n))} AS {quote(name)}" for n, fn, name in plan])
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
    known[count] = {"label": "Number of cases", "measure": "scale", "decimals": 0}
    for n, fn, name in plan:
        known[name] = {"label": f"{AGG[fn][0]} of {info[n].get('label') or n}", "measure": "scale"}
        if info[n]["type"] == "number" or fn not in ("first", "last"):
            out[name] = pd.to_numeric(out[name], errors="coerce").astype("float64")
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (aggregated)"), "df": out.reset_index(drop=True), "known": known},
            "say": made_with(len(out), int(meta["rows"] - out[count].sum()), by)}



def moved(column, params: list) -> str:
    """One of the other file's variables with its codes changed to this
    file's, as waves.shaped changes them."""
    c = quote(column.there)
    rest = f"TRY_CAST({c} AS DOUBLE)" if column.numbers else c
    if not column.change:
        return rest
    for a, b in column.change.items():
        params += [a, b]
    if not column.numbers and any(isinstance(b, str) for b in column.change.values()):
        rest = f"CAST({c} AS VARCHAR)"
    return f"CASE {c} {'WHEN ? THEN ? ' * len(column.change)}ELSE {rest} END"


def merge(files, meta: dict, other_meta: dict, o: dict) -> dict:
    """Merge (transforms.merge) done in DuckDB: the two files joined or
    stacked from their Parquet into a file on disk, then saved a batch of
    columns at a time (Files.save_pieces), so neither file is ever whole in
    pandas. Cases keep the order pandas gives them: this file's in file
    order, each followed by its matches in the other file's order, or the
    other file's cases after this one's. What goes where is worked out in
    waves.py, for both. Gives what transforms.merge gives, with "pieces" in
    place of "df"."""
    import shutil
    import tempfile

    import pyarrow.parquet as pq

    from . import waves
    from .transforms import cases_plan, cases_said, merged_columns
    from .transforms import merge as pandas_merge

    here = [v["name"] for v in meta["variables"]]
    stack = (o.get("how") or "add_cases") == "add_cases"
    plan = cases_plan(meta, other_meta, o, files.read_frame) if stack else waves.beside(meta, other_meta, o, files.read_frame)
    if not stack and (plan["loose"] or o.get("same")):             # keys matched however they are written are matched in Python
        return pandas_merge(meta, files.read_frame(meta), o, other_meta, files.read_frame(other_meta), files.read_frame)
    mine, theirs = str(files.local_parquet(meta)), str(files.local_parquet(other_meta))
    folder = tempfile.mkdtemp(prefix="tally-merge-")
    out = f"{folder}/merged.parquet"
    try:
        with connect() as con:
            if stack:
                columns = merged_columns(meta, plan)
                params: list = []
                left = {**{c: quote(c) for c in here}}
                right = {c.name: moved(c, params) for c in [*plan.shared, *plan.new]}
                if plan.mark:
                    if plan.mark["here"] is not None:
                        left[plan.mark["name"]] = "?"
                    right[plan.mark["name"]] = "?"
                    params.append(plan.mark["there"])
                order = [*([plan.mark["here"]] if plan.mark and plan.mark["here"] is not None else []), mine, *params, theirs]
                sql = (f"SELECT {', '.join(quote(c) for c in columns)} FROM ("
                       f"SELECT {', '.join(f'{left.get(c, "NULL")} AS {quote(c)}' for c in columns)}, 0 AS __part, file_row_number AS __row FROM read_parquet(?, file_row_number = true) UNION ALL BY NAME "
                       f"SELECT {', '.join(f'{right[c]} AS {quote(c)}' for c in [*right])}{''.join(f', NULL AS {quote(c)}' for c in columns if c not in right)}, 1 AS __part, file_row_number AS __row FROM read_parquet(?, file_row_number = true)) ORDER BY __part, __row")
                # The names are quoted, the values are parameters, and the place is a folder made above.
                # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                con.execute(f"COPY ({sql}) TO '{out.replace("'", "''")}' (FORMAT parquet)", order)
                known = plan.known
                say = cases_said(meta, other_meta, int(other_meta.get("rows") or 0), plan)
            else:
                keys, add = plan["keys"], plan["add"]
                there = plan["there"]
                twice = lambda names: (f"SELECT 1 FROM read_parquet(?) WHERE {' AND '.join(f'{quote(k)} IS NOT NULL' for k in names)} "
                                       f"GROUP BY {', '.join(quote(k) for k in names)} HAVING count(*) > 1 LIMIT 1")
                # The names are quoted and the files are parameters.
                # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                if con.execute(twice(there), [theirs]).fetchone() and con.execute(twice(keys), [mine]).fetchone():
                    raise Problem("Both files have more than one case with the same key, so cases cannot be matched one to one or one to many.")
                on = " AND ".join(f"l.{quote(k)} = r.{quote(r)}" for k, r in zip(keys, there))
                columns = here + [c.name for c in add]
                sql = (f"SELECT {', '.join('l.' + quote(c) for c in here)}, {', '.join(f'r.{quote(c.there)} AS {quote(c.name)}' for c in add)} "
                       f"FROM read_parquet(?, file_row_number = true) l LEFT JOIN "
                       f"(SELECT {', '.join(quote(c) for c in there + [c.there for c in add])}, file_row_number AS __rrow FROM read_parquet(?, file_row_number = true)) r "
                       f"ON {on} ORDER BY l.file_row_number, r.__rrow")
                # The names are quoted, the files are parameters, and the place is a folder made above.
                # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                con.execute(f"COPY ({sql}) TO '{out.replace("'", "''")}' (FORMAT parquet)", [mine, theirs])
                # The names are quoted and the files are parameters.
                # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                matched = con.execute(f"SELECT count(*) FROM read_parquet(?) l WHERE EXISTS (SELECT 1 FROM read_parquet(?) r WHERE {on})", [mine, theirs]).fetchone()[0]
                known = plan["known"]
                say = waves.beside_said(plan, other_meta["name"], int(meta.get("rows") or 0), int(matched), pq.ParquetFile(out).metadata.num_rows)
        rows = pq.ParquetFile(out).metadata.num_rows
        return {"pieces": (columns, lambda names: pq.read_table(out, columns=list(names)).to_pandas(), rows), "known": known, "say": say,
                "cleanup": lambda: shutil.rmtree(folder, ignore_errors=True)}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
