"""Tables of pairs: the correlations at the back of a paper, or the miles
between towns, where the same names run down the side and along the top. No
row of one is a case. laid_out() makes a row for each pair in a new file,
the highest first, and finding() says when a file looks like one."""
from __future__ import annotations

import math
import re

import pandas as pd

from .counted import said_as
from .datasets import Problem, adopt_frame, clean_name, text_key

LEAST, MOST = 3, 80                # things in the table: with two there is one pair
BLANKS = {"", "-", "--", "\u2013", "\u2014", "."}                    # how a table shows that a thing is not set against itself
_STARS = re.compile(r"[*†‡§]+$|\s*\([^)]*\)$")                  # .42**, and .42 (.31) with its p below it
_FIGURE = re.compile(r"[-\u2212]?(?:\d+(?:\.\d+)?|\.\d+)")
_NUMBERED = re.compile(r"^(\d{1,2})[.)]?\s+(?=\S)")              # 1. Trust, down the side of a table whose columns are 1, 2 and 3


def _figure(value) -> float | None:
    if value is None or value != value or str(value).strip() in BLANKS:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    said = _STARS.sub("", str(value).strip().replace(",", ""))
    return float(said.replace("\u2212", "-")) if _FIGURE.fullmatch(said) else None


def _names(df, variables: list[dict]) -> tuple[list[str], dict[int, str]] | None:
    """What the rows are, and which of the columns is each of them."""
    said = [" ".join(str(v).split()) if isinstance(v, str) else "" for v in df[variables[0]["name"]]]
    if not LEAST <= len(said) <= MOST or not all(said):
        return None
    heads = {text_key(said_as(v)): v["name"] for v in variables[1:]}
    heads |= {v["name"][1:]: v["name"] for v in variables[1:] if re.fullmatch(r"v\d{1,2}", v["name"])}               # a column headed 1
    known = {i: heads[text_key(n)] for i, n in enumerate(said) if text_key(n) in heads}
    if not known and all(_NUMBERED.match(n) for n in said):
        known = {i: heads[k] for i, n in enumerate(said) if (k := _NUMBERED.match(n)[1]) in heads}
        said = [_NUMBERED.sub("", n) for n in said]
    if len({text_key(n) for n in said}) < len(said) or len(known) < max(LEAST - 1, len(said) - 1):              # the last column is often left out, as it would be empty
        return None
    return said, known


def _read(df, variables: list[dict]) -> tuple[list[tuple[str, str, float]], str] | None:
    """Each pair once with its figure, and what the figures are."""
    if not (named := _names(df, variables)):
        return None
    said, known = named
    cells = {(i, j): _figure(x) for j, name in known.items() for i, x in enumerate(df[name])}
    typed = sum(isinstance(x, str) and x.strip() not in BLANKS or not isinstance(x, str) and x == x and x is not None for name in known.values() for x in df[name])
    if sum(x is not None for x in cells.values()) < 0.9 * typed:                 # words in it: something else
        return None
    itself = {x for (i, j), x in cells.items() if i == j and x is not None}
    pairs = []
    for i in range(len(said)):
        for j in range(i):
            one, other = cells.get((i, j)), cells.get((j, i))
            if one is None and other is None:
                continue
            if one is not None and other is not None and not math.isclose(one, other, abs_tol=0.011):
                return None                     # so many from here to there, and not as many back
            pairs.append((said[j], said[i], one if one is not None else other))
    if len(pairs) < max(LEAST, 0.8 * len(said) * (len(said) - 1) / 2) or len(itself) > 1:
        return None
    figures = [x for _, _, x in pairs]
    if itself <= {1.0} and all(-1 <= x <= 1 for x in figures) and any(x != int(x) for x in figures):
        return pairs, "Correlation"
    if set(figures) <= {0.0, 1.0}:              # who knows whom
        return None
    return (pairs, "Distance") if itself <= {0.0} and all(x >= 0 for x in figures) and (itself or max(figures) > 1) else None


def finding(read, rows: int, variables: list[dict]) -> dict | None:
    """What to say of a table of pairs, or None. read(names) gives the frame of those variables."""
    if not LEAST <= len(variables) <= MOST + 10 or variables[0]["type"] != "text" or not LEAST <= rows <= MOST:
        return None
    if not _names(names := read([variables[0]["name"]]), variables):
        return None
    found = _read(read([v["name"] for v in variables]), variables)
    return {"what": found[1], "pairs": len(found[0]), "such": list(names.iloc[:3, 0]), "of": variables[0]["name"], "names": [v["name"] for v in variables[1:]]} if found else None


WHAT_FOR = "With a row for each pair in a new file, they can be ranked and drawn. This file is left as it is."


def said(found: dict) -> str:
    return (f"The same {'names' if found['what'] == 'Distance' else 'things'} run down the side and along the top ({', '.join(found['such'])}{' and so on' if len(found['such']) < found['pairs'] else ''}), and each figure is "
            f"{'how closely two of them go together' if found['what'] == 'Correlation' else 'how far one is from another'}. No row is a case, so an average or a test of the columns would mean nothing.")


def laid_out(meta, df, o):
    """A row for each pair, in a new file. {"id": the variable that names the rows}."""
    from .transforms import _need, _vars, apply_missing, made_with

    first, = _need(meta, o.get("id"))[:1] or [meta["variables"][0]["name"]]
    info = _vars(meta)
    order = [info[first], *(v for v in meta["variables"] if v["name"] != first)]
    found = _read(apply_missing(df, meta), order)
    if not found:
        raise Problem("This is no table with the same names down the side and along the top, and one figure for each pair of them.")
    pairs, what = found
    pairs.sort(key=lambda p: -p[2])
    made, told = adopt_frame(pd.DataFrame({"Pair": [f"{a} and {b}" for a, b, _ in pairs], "First": [a for a, _, _ in pairs], "Second": [b for _, b, _ in pairs], what: [x for *_, x in pairs]}),
                             {"Pair": {"measure": "nominal"}, "First": {"measure": "nominal"}, "Second": {"measure": "nominal"}, what: {"measure": "scale"}})
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (pairs)"), "df": made, "known": {v["name"]: v for v in told}}, "say": made_with(len(made), 0, [])}
