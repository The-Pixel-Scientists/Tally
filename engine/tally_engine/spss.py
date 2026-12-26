"""A data file written as SPSS (.sav), with its labels, measures and missing
codes, and what SPSS has no room for said in words.

SPSS is stricter than Tally: a name has no spaces and starts with a letter,
a variable has three missing codes at most, or a range and one more, and
long words are cut. A file is written all the same, as near as SPSS comes,
and whatever changed is told (notes), so nobody finds out later in SPSS."""

from __future__ import annotations

import math
import os
import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from .datasets import SPSS_WORDS, code_key, missing_codes, missing_mask

NAME, LABEL, VALUE_LABEL, TEXT, TEXT_CODE = 64, 256, 120, 32767, 8        # the most bytes SPSS holds of each
NAMED = 5           # variables named in a note before the rest are counted


def cut(text: str, most: int) -> str:
    """As much of the text as fits in that many bytes, never half a letter."""
    return text.encode("utf-8")[:most].decode("utf-8", "ignore")


def names(wanted: list[str]) -> dict[str, str]:
    """A name SPSS takes for each variable, its own where that will do. SPSS
    reads Q1 and q1 as one name, so no two differ only by capitals."""
    def fits(name):
        return bool(re.fullmatch(r"[^\W\d_][\w.@#$]*", name)) and not name.endswith(".") and name.upper() not in SPSS_WORDS and len(name.encode("utf-8")) <= NAME

    out: dict[str, str] = {}
    taken: set[str] = set()
    # The names that will do are given out first, so that none of them changes to make way.
    for name in sorted(wanted, key=lambda n: not fits(n)):
        new = name
        if not fits(name):
            new = re.sub(r"[^\w.@#$]+", "_", name).strip("_.") or "v"
            new = new if re.match(r"[^\W\d_]", new) else f"v{new}"
            new = cut(new, NAME).rstrip(".")
            new = f"{new}_" if new.upper() in SPSS_WORDS else new
        base, n = new, 1
        while new.lower() in taken:
            n += 1
            new = f"{cut(base, NAME - len(str(n)) - 1)}_{n}"
        taken.add(new.lower())
        out[name] = new
    return {name: out[name] for name in wanted}


def missing(v: dict, series: pd.Series) -> tuple[list, list[str]]:
    """A variable's missing codes as SPSS holds them, and those it has no
    room for. More codes than it takes become a range when nothing that is
    an answer, or has a label, lies between them."""
    codes = list(dict.fromkeys(missing_codes(v)))
    if v["type"] == "date":
        return [], [str(c)[:10] for c in codes]
    if v["type"] == "text":
        # missing_codes looks for a number as "99" and as "99.0": only what the column holds, or the plain form, is a code.
        held = set(series.dropna().unique())
        codes = list(dict.fromkeys(t for c in v.get("missing") or [] for t in ([x for x in (code_key(c), str(c)) if x in held] or [code_key(c)])))
        short = [c for c in codes if len(c.encode("utf-8")) <= TEXT_CODE]
        return short[:3], [c for c in codes if c not in short[:3]]
    span = v.get("missing_range")
    lo, hi = (-math.inf if span[0] is None else span[0], math.inf if span[1] is None else span[1]) if span else (None, None)
    codes = sorted(c for c in codes if not (span and lo <= c <= hi))
    if len(codes) <= (1 if span else 3):
        return ([{"lo": lo, "hi": hi}] if span else []) + codes, []
    answers = [float(x) for x in series[~missing_mask(series, v)].dropna().unique()]
    answers += [float(k) for k in v.get("values") or {} if re.fullmatch(r"-?\d+(\.\d+)?", k) and float(k) not in codes and not (span and lo <= float(k) <= hi)]
    answers = np.array(answers, dtype="float64")
    for alone in [None, *codes]:                # all in one range, or all but one
        ends = [c for c in codes if c != alone] + ([lo, hi] if span else [])
        if not ((answers >= min(ends)) & (answers <= max(ends))).any():
            return [{"lo": min(ends), "hi": max(ends)}] + ([] if alone is None else [alone]), []
    room = 1 if span else 3
    return ([{"lo": lo, "hi": hi}] if span else []) + codes[:room], [code_key(c) for c in codes[room:]]


def number_format(v: dict, series: pd.Series) -> str:
    """How SPSS shows a number: its decimals, and room for the longest, which it would show as ***** otherwise."""
    places = max(0, min(16, int(v.get("decimals") or 0)))
    held = series.to_numpy(dtype="float64", na_value=np.nan)
    held = held[np.isfinite(held)]
    longest = max((len(f"{x:.{places}f}") for x in (held.min(), held.max())), default=1) if len(held) else 1
    return f"F{min(40, max(8, longest + 1))}.{places}"


def listed(things: list[str]) -> str:
    more = len(things) - NAMED
    shown = things if more <= 0 else things[:NAMED]
    if more > 0:
        return f"{', '.join(shown)} and {more:,} more"
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"


def to_sav(df: pd.DataFrame, meta: dict) -> tuple[bytes, list[str]]:
    """The file as SPSS holds it, and what is different there, in words."""
    import pyreadstat

    called = names([v["name"] for v in meta["variables"]])
    out = {}
    labels, value_labels, ranges, measures, formats = {}, {}, {}, {}, {}
    unmarked, shortened, dates = [], [], []
    for v in meta["variables"]:
        name, s = called[v["name"]], df[v["name"]]
        label = v.get("label") or (v["name"] if name != v["name"] else "")
        labels[name] = cut(label, LABEL)
        was_cut = labels[name] != label
        words = {}
        for k, b in (v.get("values") or {}).items():
            if v["type"] == "number" and re.fullmatch(r"-?\d+(\.\d+)?", k):
                words[float(k)] = cut(b, VALUE_LABEL)
            elif v["type"] == "text":
                words[k] = cut(b, VALUE_LABEL)
            was_cut = was_cut or len(b.encode("utf-8")) > VALUE_LABEL
        if v["type"] == "date" and v.get("values"):
            dates.append(v["name"])
        if words:
            value_labels[name] = words
        kept, left = missing(v, s)
        if kept:
            ranges[name] = kept
        if left:
            unmarked.append(f"{v['name']} ({listed(left)})")
        measures[name] = v["measure"]
        if v["type"] == "text":
            s = s.fillna("")
            long = s.str.len() > TEXT // 4              # a letter is up to four bytes
            if long.any():
                fits = s.where(~long, s[long].map(lambda x: cut(x, TEXT)))
                was_cut = was_cut or bool((fits != s).any())
                s = fits
            s = s.astype("object")                      # written an answer at a time, which is most of the wait where Arrow holds them
        elif v["type"] == "number":
            formats[name] = number_format(v, s)
        elif (s.dropna() == s.dropna().dt.normalize()).all():
            formats[name] = "DATE11"                    # a day, with no time of day after it
        if was_cut:
            shortened.append(v["name"])
        out[name] = s
    notes = []
    renamed = [f"“{a}” is now “{b}”" for a, b in called.items() if a != b]
    if renamed:
        notes.append(f"SPSS does not take some of the names, so {listed(renamed)}.")
    if unmarked:
        notes.append(f"SPSS has no room for some missing codes, which are ordinary values there: {listed(unmarked)}.")
    if dates:
        notes.append(f"The labels on dates are left out: {listed(dates)}.")
    if shortened:
        notes.append(f"Words longer than SPSS holds were cut in {listed(shortened)}.")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "data.sav")
        pyreadstat.write_sav(pd.DataFrame(out, index=df.index), path, column_labels=labels, variable_value_labels=value_labels,
                             missing_ranges=ranges, variable_measure=measures, variable_format=formats)
        return Path(path).read_bytes(), notes
