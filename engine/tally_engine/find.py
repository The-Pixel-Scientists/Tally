# SPDX-License-Identifier: Apache-2.0
"""Find in the data (#403): the cells that hold a value, a part of a text or
a part of a value's label, in the order the Data view shows them, and the
next one from a place in it. Columns are read one at a time, and what was
found is kept until something else is looked for, so going on to the next is
at once in a file of any size."""

from __future__ import annotations

import re
import threading

import numpy as np
import pandas as pd

from .chosen import order as order_of
from .datasets import Problem, json_value

MOST = 5_000_000            # places kept for one search
_kept: dict = {}            # the last search and its places
_lock = threading.Lock()


def _number(text: str) -> float | None:
    try:
        n = float(text.replace("\N{MINUS SIGN}", "-"))
    except ValueError:
        return None
    return n if np.isfinite(n) else None


def _sought(var: dict, text: str, number: float | None):
    """What to look for in this variable: the codes whose labels hold the
    text, with the number or the words themselves; or None when nothing in
    it could match."""
    low = text.casefold()
    codes = tuple(k for k, label in (var.get("values") or {}).items() if low in str(label).casefold())
    itself = low if var["type"] == "text" else low if var["type"] == "date" and re.search(r"[\d-]", low) else number if var["type"] == "number" else None
    return None if itself is None and not codes else (codes, itself)


def _matches(s: pd.Series, var: dict, codes: tuple, itself) -> np.ndarray:
    if var["type"] == "number":
        v = pd.to_numeric(s, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        hit = np.isin(v, [float(c) for c in codes if _number(c) is not None])
        if itself is not None:      # the number itself, or as the grid shows it, to so many decimals
            hit |= (v == itself) | np.isclose(np.round(v, int(var.get("decimals") or 0)), itself, rtol=1e-12, atol=1e-12)
        return hit
    seen = pd.Series(pd.unique(s))
    words = seen.map(json_value)
    held = words.map(lambda w: w is not None and (str(w) in codes or (itself is not None and itself in str(w).casefold()))).astype(bool)
    return s.isin(seen[held.to_numpy()].tolist()).to_numpy() if held.any() else np.zeros(len(s), dtype=bool)


def places(files, meta: dict, text: str, columns: list[int], sort: int | None, desc: bool) -> np.ndarray:
    """Every place it is found, as row * variables + column, in order."""
    known, wide = meta["variables"], len(meta["variables"])
    number = _number(text)
    look = [(c, what) for c in columns if (what := _sought(known[c], text, number)) is not None]
    key = (meta["id"], meta.get("tag"), meta["rows"], wide, tuple((known[c]["name"], c, known[c].get("decimals"), what) for c, what in look), sort, desc, sort == wide and meta["filter"]["expr"])
    with _lock:
        if key in _kept:
            return _kept[key]
    order = None if sort is None else order_of(files, meta, sort, desc)
    found, n = [], 0
    for (c, (codes, itself)), (_, s) in zip(look, files.each_column(meta, [known[c]["name"] for c, _ in look])):
        hit = _matches(s, known[c], codes, itself)
        at = np.flatnonzero(hit if order is None else hit[order])
        n += len(at)
        if n > MOST:
            raise Problem(f"That is in more than {MOST:,} places. Type more of it, or look in one variable.", 400)
        found.append(at.astype(np.int64) * wide + c)
    out = np.sort(np.concatenate(found)) if found else np.zeros(0, dtype=np.int64)
    with _lock:
        _kept.clear()
        _kept[key] = out
    return out


def find(files, meta: dict, o: dict) -> dict:
    """text; from: {"row", "column"}, a place in the view, both 0-based; go:
    next, back or here (that place counts too); column: look in that one
    only; sort and desc: the order the cases are shown in. #412 is case 412.
    The answer has the place found, its case number, how many there are in
    all, which of them this is, and round when it went past an end."""
    text = str(o.get("text") or "").strip()
    rows, wide = int(meta["rows"]), len(meta["variables"])

    def position(raw, ask, past=False) -> int | None:
        if raw is None:
            return None
        if not isinstance(raw, int) or isinstance(raw, bool) or not 0 <= raw < wide + past:
            raise Problem(ask, 400)
        return raw

    sort = position(o.get("sort"), "There is no variable at that position to sort by.", bool(meta.get("filter")))
    only = position(o.get("column"), "There is no variable at that position to look in.")
    desc = bool(o.get("desc"))
    start = o.get("from") if isinstance(o.get("from"), dict) else {}
    row, column = (max(0, v) if isinstance(v := start.get(k), int) else 0 for k in ("row", "column"))
    if not text or text == "#":
        raise Problem("Type what to look for.", 400)

    if case := re.fullmatch(r"#\s*(\d{1,15})", text):
        n = int(case[1])
        if not 1 <= n <= rows:
            raise Problem(f"There is no case {n}: the last is {rows:,}.", 404)
        at = n - 1 if sort is None else int(np.flatnonzero(order_of(files, meta, sort, desc) == n - 1)[0])
        return {"row": at, "column": min(column, wide - 1), "case": n}

    all_ = places(files, meta, text, [only] if only is not None else list(range(wide)), sort, desc)
    if not len(all_):
        return {"total": 0}
    here = row * wide + min(column, wide - 1)
    go = o.get("go")
    i = int(np.searchsorted(all_, here, side="left" if go in ("here", "back") else "right")) - (go == "back")
    past = not 0 <= i < len(all_)
    i %= len(all_)
    at, c = divmod(int(all_[i]), wide)
    case_ = at if sort is None else int(order_of(files, meta, sort, desc)[at])
    return {"row": at, "column": c, "case": case_ + 1, "total": len(all_), "nth": i + 1, "round": past}
