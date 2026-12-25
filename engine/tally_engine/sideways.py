"""Tables that lie on their side: a person in each column, and a row for
Age, one for Town, one for Score. Read as it stands, each column holds a
number, a word and a date together, and nothing can be worked out from it.
flip() stands such a table up in a new file, and finding() says when a file
looks like one."""
from __future__ import annotations

import csv
import io

import pandas as pd

from . import textfiles
from .counted import said_as
from .datasets import Problem, adopt_frame, clean_name, maybe_dates

MOST_CASES = 2000           # each becomes a variable
MOST_ROWS = 60              # of a table somebody would lay out that way


def _written(value) -> str:
    """A value as it would be typed."""
    if value is None or value is pd.NaT or value != value:
        return ""
    if isinstance(value, pd.Timestamp):
        return value.isoformat(sep=" ") if value != value.normalize() else f"{value:%Y-%m-%d}"
    if isinstance(value, float) and value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def _kind(values: list[str]) -> str:
    if all(textfiles._number(v) is not None for v in values):
        return "number"
    return "date" if all(textfiles.DATE.match(v) for v in values) else "text"


def finding(df, variables: list[dict]) -> dict | None:
    """What to say of a table on its side, or None. It is one when most of
    its columns hold numbers and words together, but each row holds one kind
    only: two rows or more of numbers, and one at least of words or dates."""
    n = len(df)
    if not 3 <= n <= MOST_ROWS or not 4 <= len(variables) <= 200 or variables[0]["type"] != "text" or sum(v["type"] == "text" for v in variables[1:]) < 0.8 * (len(variables) - 1):
        return None
    names = [_written(v).strip() for v in df.one(variables[0]["name"])]
    if not all(names) or len({x.casefold() for x in names}) < n or _kind(names) != "text":
        return None
    across = [[_written(v).strip() for v in df.one(v["name"])] for v in variables[1:]]
    rows = [[c[i] for c in across if c[i] and c[i] not in textfiles.BLANKS] for i in range(n)]
    if any(len(r) < 0.5 * len(across) for r in rows):
        return None
    kinds = [_kind(r) for r in rows]
    figures = sum(k == "number" for k in kinds)
    if figures < 2 or figures == n or any(k == "text" and any(textfiles._number(v) is not None for v in r) for k, r in zip(kinds, rows)):
        return None
    return {"names": [v["name"] for v in variables[1:]], "of": variables[0]["name"], "such": names[:3]}


def flip(meta, df, o):
    """Rows become columns and columns rows, in a new file. {"id": the
    variable whose values name the new columns, or none}."""
    from .transforms import _need, _vars, apply_missing, made_with

    info = _vars(meta)
    by = _need(meta, o.get("id") or [])[:1]
    names = [v["name"] for v in meta["variables"] if v["name"] not in by]
    if not names:
        raise Problem("There is no variable left to turn into rows.")
    if len(df) > MOST_CASES:
        raise Problem(f"Each case becomes a variable, and this file has {len(df):,}. Up to {MOST_CASES:,} can be turned round.")
    if not len(df):
        raise Problem("There are no cases to turn into variables.")
    df = apply_missing(df[[*by, *names]], meta)
    first = said_as(info[by[0]]) if by else "Variable"
    heads, used = [first], {first.casefold()}
    for i, v in enumerate(df[by[0]] if by else range(1, len(df) + 1), 1):
        words = " ".join(_written(v).split()) if by else f"Case {v}"
        if by and (labels := info[by[0]].get("values")):
            words = labels.get(words) or words
        head, k = words or f"Case {i}", 2
        while head.casefold() in used:
            head, k = f"{words or f'Case {i}'} {k}", k + 1
        used.add(head.casefold())
        heads.append(head)
    text = io.StringIO(newline="")
    write = csv.writer(text, lineterminator="\n")
    write.writerow(heads)
    write.writerows([said_as(info[n]), *map(_written, df[n])] for n in names)
    made = textfiles.Table(lambda: io.StringIO(text.getvalue(), newline=""), ",", heads, list(heads)).read()
    labels = info[names[0]].get("values") or None
    same = labels if all(info[n].get("values") == labels for n in names) else None          # one scale for them all
    made, told = adopt_frame(maybe_dates(made), {h: {"values": same, "measure": info[names[0]]["measure"]} for h in heads[1:]} if same else None)
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (turned round)"), "df": made, "known": {v["name"]: v for v in told}},
            "say": made_with(len(made), 0, [])}
