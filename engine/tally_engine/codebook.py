"""The codebook: what each variable of a file is, its values, their labels,
the codes that stand for no answer, and how many cases have each.

It is made as results are (results.Result), so a download of it is laid out
by the same code as the Report's (export.py): Word, a PDF, a web page, or an
Excel workbook, which has a sheet of variables and a sheet of values in
place of a section for each variable.

The counts are of every case in the file, with no weight and no filter: a
codebook describes the data, not an analysis of it. What people typed is
never listed when most answers are one person's own.
"""

from __future__ import annotations

import pandas as pd

from .datasets import code_key, json_value, missing_mask
from .procedures import plain_code
from .results import Result, col, fmt_n, fmt_num

MOST_LISTED = 100                   # different values shown one by one
SHORT_SCALE = 25                    # a rating with some of its points labelled, such as 0 to 10, is listed whole
TYPED_REPEATS = 5                   # typed answers are listed where each has at least this many cases on average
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
    counts = {code_key(k): int(c) for k, c in valid.value_counts().items()} if v["type"] != "date" else {}
    set_aside = {code_key(k): int(c) for k, c in series[marked & ~blank].value_counts().items()}
    numbers, measured = v["type"] == "number", v["type"] == "number" and v["measure"] == "scale"
    # What people typed is listed only where answers repeat, as a region's name does and a comment does not.
    typed = 0 if numbers else sum(k not in labels for k in counts)
    few = len(counts) <= MOST_LISTED and TYPED_REPEATS * typed <= n
    # A code with a label is part of the codebook whether or not anyone has it.
    codes = {code_key(plain_code(c) if isinstance(c, (int, float)) else c) for c in v.get("missing") or []}
    lo, hi = v.get("missing_range") or (None, None)
    def aside(key):
        if key in codes or key in set_aside:
            return True
        try:
            return v.get("missing_range") is not None and (lo is None or float(key) >= lo) and (hi is None or float(key) <= hi)
        except ValueError:
            return False
    named = [k for k in labels if not aside(k)]
    listed = few and v["type"] != "date" and (not measured or (bool(named) and len(counts) <= SHORT_SCALE))
    rows = [{"value": k, "label": labels.get(k, ""), "n": counts.get(k, 0), "pct": 100 * counts.get(k, 0) / n if n else None}
            for k in _in_order({*named, *(counts if listed else ())}, numbers)]
    gone = _in_order({*set_aside, *codes, *(k for k in labels if aside(k))}, numbers)
    if len(gone) > MOST_LISTED:                     # a long range of codes: the ones with a label, and the rest by their count
        gone = [k for k in gone if k in labels]
    rows += [{"value": k, "label": labels.get(k, ""), "n": set_aside.get(k, 0), "pct": None, "missing": True} for k in gone]
    said = ""
    if n and numbers and (measured or not listed):
        whole = bool((valid % 1 == 0).all())
        ends = [fmt_n(x) if whole else fmt_num(x) for x in (float(valid.min()), float(valid.max()))]
        said = f"From {ends[0]} to {ends[1]}, mean {fmt_num(float(valid.mean()))}" + (f", standard deviation {fmt_num(float(valid.std()))}" if n > 1 else "") + "."
    elif n and v["type"] == "date":
        said = f"From {str(json_value(valid.min()))[:10]} to {str(json_value(valid.max()))[:10]}."
    elif n and not listed:
        said = f"{fmt_n(len(counts))} different {'answer' if len(counts) == 1 else 'answers'}, not listed here."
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
                              col("valid", "Cases with a value", "int"), col("marked", "Set as missing", "int"), col("blank", "Blank", "int"), col("codes", "Missing codes", "text")],
                [{"name": v["name"], "label": v.get("label") or "", "kind": KINDS[v["type"]], "measure": v["measure"].capitalize(),
                  "valid": e["valid"], "marked": e["marked"], "blank": e["blank"], "codes": missing_words(v)} for v, e in entries],
                ["Counts are of every case in the file, with no weight and no filter."])
    if sheets:
        values = Result("Values")
        values.table("Values", [col("name", "Variable", "text"), col("about", "Variable label", "text"), *VALUES[:2], col("missing", "Missing", "text"), *VALUES[2:]],
                     [{"name": v["name"], "about": v.get("label") or "", **row, "missing": "Yes" if row.get("missing") else ""} for v, e in entries for row in e["rows"]],
                     ["Valid % leaves out the codes set as missing and the blanks. Measures, dates and typed answers have no list of values."])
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
