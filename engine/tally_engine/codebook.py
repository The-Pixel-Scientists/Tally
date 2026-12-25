"""The codebook: what each variable of a file is, its values, their labels,
the codes that stand for no answer, and how many cases have each.

It is made as results are (results.Result), so a download of it is laid out
by the same code as the Report's (export.py): Word, a PDF, a web page, or an
Excel workbook, which has a sheet of variables and a sheet of values in
place of a section for each variable.

The counts are of every case in the file, with no weight and no filter: a
codebook describes the data, not an analysis of it. An answer somebody
typed is listed only when enough others typed the same.
"""

from __future__ import annotations

import math

import pandas as pd

from .datasets import code_key, json_value, missing_mask
from .procedures import plain_code
from .results import Result, col, fmt_n, fmt_num

MOST_LISTED = 100                   # different values with no label shown one by one
SHORT_SCALE = 25                    # a rating with some of its points labelled, such as 0 to 10, is listed whole
TYPED_REPEATS = 5                   # a typed answer fewer cases gave than this may be about one person, so it is only counted
BATCH = 50                          # columns read at a time
KINDS = {"number": "Number", "text": "Text", "date": "Date"}


def missing_words(v: dict) -> str:
    """The codes a variable sets as missing, as a person would write them: "8, 9 and 90 to 99"."""
    parts = [str(plain_code(c) if isinstance(c, (int, float)) else c) for c in v.get("missing") or []]
    if v.get("missing_range"):
        lo, hi = v["missing_range"]
        ends = [None if x is None else str(plain_code(x)) for x in (lo, hi)]
        parts.append(f"{ends[1]} and below" if ends[0] is None else f"{ends[0]} and above" if ends[1] is None else f"{ends[0]} to {ends[1]}")
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}" if parts else ""


def _in_order(keys, numbers: bool) -> list[str]:
    def place(key):
        try:
            return (0, float(key), key) if numbers else (1, 0.0, key)
        except ValueError:
            return (1, 0.0, key)
    return sorted(keys, key=place)


def one(v: dict, series: pd.Series) -> dict:
    """A variable's own entry: its counts, the values worth listing, and a summary where they are not."""
    marked = missing_mask(series, v)
    blank = series.isna()
    valid = series[~marked & ~blank]
    n, labels = len(valid), v.get("values") or {}
    dates = v["type"] == "date"
    def tally(cases):
        return {json_value(k) if dates else code_key(k): int(c) for k, c in cases.value_counts().items()}
    counts = tally(valid) if labels or not dates else {}
    set_aside = tally(series[marked & ~blank]) if marked.any() else {}
    numbers, measured = v["type"] == "number", v["type"] == "number" and v["measure"] == "scale"
    # A code with a label is part of the codebook whether or not anyone has it.
    codes = {code_key(plain_code(c) if isinstance(c, (int, float)) else c) for c in v.get("missing") or []}
    least, most = v.get("missing_range") or (None, None)
    def aside(key):
        if key in codes or key in set_aside:
            return True
        try:
            return v.get("missing_range") is not None and (least is None or float(key) >= least) and (most is None or float(key) <= most)
        except ValueError:
            return False
    named = [k for k in labels if not aside(k)]
    unnamed = [k for k in counts if k not in labels]
    # What people typed is listed only where answers repeat, as a region's name does and a comment does not.
    shown = unnamed if numbers else [k for k in unnamed if counts[k] >= TYPED_REPEATS]
    most_typed = len(shown) > MOST_LISTED
    if dates or most_typed or (measured and not (named and len(counts) <= SHORT_SCALE)):
        shown = []
    hidden = len(unnamed) - len(shown)
    rows = [{"value": k, "label": labels.get(k, ""), "n": counts.get(k, 0), "pct": 100 * counts.get(k, 0) / n if n else None}
            for k in _in_order({*named, *shown}, numbers)]
    gone = _in_order({*set_aside, *codes, *(k for k in labels if aside(k))}, numbers)
    if len(gone) > MOST_LISTED:                     # a long range of codes: the ones with a label, and the rest by their count
        gone = [k for k in gone if k in labels]
    rows += [{"value": k, "label": labels.get(k, ""), "n": set_aside.get(k, 0), "pct": None, "missing": True} for k in gone]
    said = ""
    if n and measured:
        whole = bool((valid % 1 == 0).all())
        lo, hi, mean, sd = (float(x) for x in (valid.min(), valid.max(), valid.mean(), valid.std() if n > 1 else 0))
        size = sd or max(abs(lo), abs(hi))
        places = min(10, max(2, 2 - math.floor(math.log10(size)))) if size else 2      # a measure of small amounts keeps its figures
        ends = [fmt_n(x) if whole else fmt_num(x, places) for x in (lo, hi)]
        said = f"From {ends[0]} to {ends[1]}, mean {fmt_num(mean, places)}" + (f", standard deviation {fmt_num(sd, places)}" if n > 1 else "") + "."
    elif n and dates:
        said = f"From {str(json_value(valid.min()))[:10]} to {str(json_value(valid.max()))[:10]}."
    elif hidden:
        what = ("value" if numbers else "answer") + ("" if hidden == 1 else "s") + (" with no label" if numbers else "")
        why = f"there are more than {MOST_LISTED} of them" if hidden > MOST_LISTED and not shown and (numbers or most_typed) else f"fewer than {TYPED_REPEATS} cases gave {'it' if hidden == 1 else 'each'}"
        said = f"{fmt_n(hidden)} {'other ' if shown else ''}{what} {'is' if hidden == 1 else 'are'} not listed, as {why}."
    return {"rows": rows, "said": said, "valid": n, "marked": int((marked & ~blank).sum()), "blank": int(blank.sum()), "different": int(valid.nunique())}


def read(files, meta: dict) -> list[tuple[dict, dict]]:
    out, variables = [], meta["variables"]
    for i in range(0, len(variables), BATCH):
        part = variables[i: i + BATCH]
        df = files.read_frame(meta, [v["name"] for v in part])
        out += [(v, one(v, df[v["name"]])) for v in part]
    return out


VALUES = [col("value", "Value", "text"), col("label", "Label", "text"), col("n", "Cases", "int"), col("pct", "Valid %", "pct")]


def results(files, meta: dict, sheets: bool = False) -> list[dict]:
    """The codebook as results: the variables in one table, then each on its
    own; or with sheets, every value of every variable in a second table."""
    entries = read(files, meta)
    every = Result("Variables")
    every.table("Every variable in the file", [col("name", "Name", "text"), col("label", "Label", "text"), col("kind", "Type", "text"), col("measure", "Measure", "text"),
                              col("valid", "Cases with a value", "int"), col("marked", "Set as missing", "int"), col("blank", "Blank", "int"), col("codes", "Missing codes", "text"), *([col("said", "In short", "text")] if sheets else [])],
                [{"name": v["name"], "label": v.get("label") or "", "kind": KINDS[v["type"]], "measure": v["measure"].capitalize(),
                  "valid": e["valid"], "marked": e["marked"], "blank": e["blank"], "codes": missing_words(v), **({"said": e["said"]} if sheets else {})} for v, e in entries],
                ["Counts are of every case in the file, with no weight and no filter. Nominal means groups, ordinal means groups in order, and scale means numbers."])
    if sheets:
        values = Result("Values")
        values.table("Values", [col("name", "Variable", "text"), col("about", "Variable label", "text"), *VALUES[:2], col("missing", "Missing", "text"), *VALUES[2:]],
                     [{"name": v["name"], "about": v.get("label") or "", **row, "missing": "Yes" if row.get("missing") else ""} for v, e in entries for row in e["rows"]],
                     ["Valid % leaves out the codes set as missing and the blanks. What is not listed is described on the sheet of variables."])
        return [every.to_dict(), values.to_dict()]
    each = Result("Each variable")
    for v, e in entries:
        each.heading(f"{v['name']}: {v['label']}" if v.get("label") and v["label"] != v["name"] else v["name"])
        away = " and ".join(x for x in (f"{fmt_n(e['marked'])} set as missing" if e["marked"] else "", f"{fmt_n(e['blank'])} blank" if e["blank"] else "") if x)
        each.text(" ".join(x for x in (f"{KINDS[v['type']]}, {v['measure']}.", f"{fmt_n(e['valid'])} {'case' if e['valid'] == 1 else 'cases'} with a value" + (f", {away}." if away else "."),
                                       f"Missing codes: {missing_words(v)}." if missing_words(v) else "", e["said"]) if x))
        if e["rows"]:
            each.table(f"Values of {v['name']}", VALUES, [{**row, "label": (f"{row['label']} (missing)" if row["label"] else "(missing)") if row.get("missing") else row["label"]} for row in e["rows"]])
    return [every.to_dict(), each.to_dict()]


def about(meta: dict) -> dict:
    """The file's description as the title of its codebook has it."""
    rows, n = int(meta.get("rows", 0)), len(meta["variables"])
    return {**meta, "titled": "Codebook", "about": f"File: {meta.get('name', '')}. {fmt_n(rows)} {'case' if rows == 1 else 'cases'}, {fmt_n(n)} {'variable' if n == 1 else 'variables'}."}
