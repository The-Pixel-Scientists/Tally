"""An order that people put things in, all in one cell, as Microsoft Forms
gives a Ranking question: "Longer hours;Lower prices;More classes;"."""

from __future__ import annotations

import collections

import numpy as np
import pandas as pd

from .datasets import clean_name, safe_var_name, text_key

BETWEEN = (";", "\n", "|", ">", ",")
_MOST_THINGS = 30
_ENOUGH = 2000                  # different cells looked at


def _in_turn(cell: str, sep: str) -> list[str]:
    return [x for p in cell.split(sep) if (x := " ".join(p.split()))]


def in_an_order(cells: list[str], times: list[int]) -> tuple[str, dict[str, str]] | None:
    """What stands between the things, and what each is called, where nearly
    every cell holds all of the same three or more, in one order or another.
    Where people ticked as many as they liked, few have ticked them all, and
    those who have are given in the order of the question."""
    if not cells or len(cells) < 3 or sum(times) < 5:
        return None
    if len(cells) > _ENOUGH:
        cells, times = cells[:_ENOUGH], times[:_ENOUGH]
    for sep in BETWEEN:
        if sum(sep in c for c in cells[:50]) < 0.9 * len(cells[:50]):
            continue
        rows = [_in_turn(c, sep) for c in cells]
        keyed = [tuple(text_key(x) for x in r) for r in rows]
        sets = collections.Counter()
        orders = collections.Counter()
        for k, n in zip(keyed, times):
            sets[frozenset(k)] += n
        all_of_them, held = sets.most_common(1)[0]
        total = sum(times)
        for k, n in zip(keyed, times):
            if frozenset(k) == all_of_them and len(k) == len(all_of_them):
                orders[k] += n
        if not 3 <= len(all_of_them) <= _MOST_THINGS or held < 0.9 * total or sum(orders.values()) < 0.9 * total:
            continue
        if len(orders) < 3 or orders.most_common(1)[0][1] > 0.8 * total or all(k.isdigit() for k in all_of_them):
            continue
        called: dict[str, collections.Counter] = {k: collections.Counter() for k in all_of_them}
        for r, k, n in zip(rows, keyed, times):
            for x, y in zip(r, k):
                if y in called:
                    called[y][x] += n
        return sep, {k: c.most_common(1)[0][0] for k, c in called.items()}
    return None


def _asked(name: str, v: dict) -> str:
    return str(v.get("label") or name).rstrip(" :.")


def made_already(name: str, v: dict, variables: list[dict]) -> list[str]:
    """The places made from it before."""
    return [x["name"] for x in variables if x["name"] != name and x["type"] == "number" and str(x.get("label") or "").startswith(f"{_asked(name, v)}: ")]


def place_each(name: str, v: dict, text: pd.Series, found: tuple[str, dict[str, str]], short, taken: set[str], out: pd.DataFrame, known: dict) -> str:
    """The place each thing was given, 1 for first, in a variable of its own: those that came nearest the top on the whole go first."""
    sep, called = found
    asked = _asked(name, v)
    at: dict[str, dict[str, float]] = {k: {} for k in called}
    for cell in text.dropna().unique():
        row = [text_key(x) for x in _in_turn(cell, sep)]
        if len(set(row)) == len(row) and set(row) <= set(called):
            for i, k in enumerate(row):
                at[k][cell] = float(i + 1)
    placed = {k: text.map(where).astype("float64") for k, where in at.items()}
    order = sorted(placed, key=lambda k: float(np.nan_to_num(placed[k].mean(), nan=np.inf)))
    for k in order:
        new = safe_var_name(f"{short(name, 32)}_{short(called[k], 26)}", taken)
        out[new] = placed[k]
        known[new] = {"label": clean_name(f"{asked}: {called[k]}", 400), "measure": "ordinal"}
    blank = int(pd.concat(list(placed.values()), axis=1).isna().all(axis=1).sum())
    return (f"“{clean_name(asked, 80)}” now has the place that each of {len(order):,} things was given, 1 for first."
            + (f" {blank:,} {'case' if blank == 1 else 'cases'} with no order {'is' if blank == 1 else 'are'} missing in all of them." if blank else ""))
