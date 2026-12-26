"""A plate reader's page: rows A to H down the side, 1 to 12 along the top,
and a reading in each well. laid_out() makes a row for each well in a new
file, and finding() says when a file looks like one."""
from __future__ import annotations

import re

import pandas as pd

from .counted import said_as
from .datasets import Problem, adopt_frame, clean_name
from .pairs import _figure

SIZES = {4: 6, 8: 12, 16: 24}
WHAT_FOR = "With a row for each well in a new file, the readings can be averaged, drawn and set beside what was in each. This file is left as it is."


def _along(variables: list[dict]) -> list[str] | None:
    """The columns 1 to 6, 12 or 24, whose names begin with a letter only because a name has to."""
    if len(variables) not in {n + 1 for n in SIZES.values()}:
        return None
    heads = [v["name"][1:] if re.fullmatch(r"v\d{1,2}", v["name"]) else said_as(v).strip() for v in variables[1:]]
    return [v["name"] for v in variables[1:]] if [h.lstrip("0") for h in heads] == [str(i + 1) for i in range(len(heads))] else None


def finding(read, rows: int, variables: list[dict]) -> dict | None:
    """The size of the plate, or None. read(names) gives the frame of those variables."""
    if rows not in SIZES or variables[0]["type"] != "text" or not (along := _along(variables)) or len(along) != SIZES[rows]:
        return None
    if [str(x).strip().upper() for x in read([variables[0]["name"]]).iloc[:, 0]] != [chr(65 + i) for i in range(rows)]:
        return None
    df = read(along)
    typed = int(df.notna().sum().sum())
    held = sum(_figure(x) is not None for n in along for x in df[n])
    return {"rows": rows, "wells": rows * len(along), "of": variables[0]["name"]} if held >= max(6, 0.9 * typed) else None


def said(found: dict) -> str:
    return f"Rows A to {chr(64 + found['rows'])} and columns 1 to {SIZES[found['rows']]} are the {found['wells']} wells of a plate, so each figure is a reading of its own."


def laid_out(meta, df, o):
    """A row for each well, in a new file: which it is, its row and column, and its reading."""
    from .transforms import apply_missing, made_with

    variables = meta["variables"]
    held = apply_missing(df, meta)
    if not finding(lambda names: held[names], len(held), variables):
        raise Problem("This is no plate: that has rows A to D, H or P down the side and columns 1 to 6, 12 or 24 along the top, with a reading in each well.")
    along = _along(variables)
    wells = [(chr(65 + r), c + 1, _figure(held[n].iloc[r])) for r in range(len(held)) for c, n in enumerate(along)]
    made, told = adopt_frame(pd.DataFrame({"Well": [f"{r}{c}" for r, c, _ in wells], "Row": [r for r, _, _ in wells], "Column": [c for _, c, _ in wells], "Reading": [x for *_, x in wells]}),
                             {"Well": {"measure": "nominal"}, "Row": {"measure": "nominal"}, "Column": {"measure": "ordinal"}, "Reading": {"measure": "scale"}})
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (wells)"), "df": made, "known": {v["name"]: v for v in told}}, "say": made_with(len(made), 0, [])}
