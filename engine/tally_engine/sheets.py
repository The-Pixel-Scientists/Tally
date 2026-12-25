# SPDX-License-Identifier: Apache-2.0
"""Sheets of a workbook that are one table in parts: a sheet for each month,
school or year, all with the same headings. They can be opened together, one
under another, with a variable that says which sheet each row is from."""

from __future__ import annotations

import re

import pandas as pd

TOGETHER = "*"          # what a person chooses for all of them; no sheet can be called this
ALIKE = 0.75            # of the headings of two sheets, how many must be on both
_MONTH = re.compile(r"(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sept?(ember)?|oct(ober)?|nov(ember)?|dec(ember)?)[ '_-]*((19|20)?\d\d)?", re.I)
_YEAR = re.compile(r"(19|20)\d\d([-/_ ](19|20)?\d\d)?")
_WEEK = re.compile(r"(week|wk|w)[ _-]*\d{1,2}", re.I)


# A sheet that holds the rest over again, or one to fill in: with these among them every case would count twice
_NOT_A_PART = re.compile(r"\W*(the )?(all|total|totals|summary|combined|overall|annual|full year|whole year|year to date|ytd|master|everything|consolidated|template|blank|example|copy of .*|.* \(\d+\))( (data|sheets?|months|years|sales|figures|table))?\W*", re.I)


def _plain(heading) -> str:
    return " ".join(str(heading).split()).casefold()


def alike(sheets: list[tuple[str, list]]) -> list[str]:
    """The names of the sheets with the same headings, given as (name, its
    headings): the most there are of a kind, or none. A sheet with a column
    more than the rest is one of them; a summary at the front is not."""
    heads = {name: {_plain(h) for h in said if h is not None and _plain(h)} for name, said in sheets if not _NOT_A_PART.fullmatch(name)}
    best: list[str] = []
    for name, own in heads.items():
        if len(own) < 2 or all(re.fullmatch(r"[\d.,/ :-]*", h) for h in own):
            continue
        same = [n for n, other in heads.items() if other and len(own & other) >= max(2, ALIKE * len(own | other))]
        if len(same) > len(best):
            best = same
    return best if len(best) > 1 else []


def called(names: list[str], taken) -> str:
    """What the variable that says which sheet is called: Month where every
    sheet is named after one, and so on."""
    said = [" ".join(n.split()) for n in names]
    kind = next((word for word, shape in (("Month", _MONTH), ("Year", _YEAR), ("Week", _WEEK)) if all(shape.fullmatch(n) for n in said)), "Sheet")
    have = {_plain(t) for t in taken}
    return next(n for n in (kind, "Sheet", "From sheet", *(f"Sheet {i}" for i in range(2, 10_000))) if _plain(n) not in have)


def together(parts: list[tuple[str, pd.DataFrame, dict[str, dict], list[str]]], left: list[str]) -> tuple[pd.DataFrame, dict[str, dict], list[str]]:
    """Sheets one under another, each given as (name, its table, what is known
    of its variables, its notes). left: sheets of the workbook that are not
    among them."""
    parts = [p for p in parts if len(p[1])]
    first: dict[str, str] = {}                      # each heading, as the first sheet to have it writes it
    where: dict[str, list[str]] = {}
    for name, df, _, _ in parts:
        for c in df.columns:
            first.setdefault(_plain(c), c)
            where.setdefault(_plain(c), []).append(name)
    says = called([p[0] for p in parts], first.values())
    stacked, known, notes = [], {}, []
    for name, df, about, _ in parts:
        df = df.rename(columns={c: first[_plain(c)] for c in df.columns})
        for c, v in about.items():
            known.setdefault(first.get(_plain(c), c), v)
        df.insert(0, says, name)
        stacked.append(df.astype({c: object for c in df.columns if df[c].isna().all()}))         # an empty column has no kind of its own to hold the rest to
    out = pd.concat(stacked, ignore_index=True)
    if says == "Year" and out[says].str.fullmatch(r"\d{4}").all():
        out[says] = out[says].astype("float64")
    known[says] = {"label": says, "measure": "ordinal" if says == "Year" else "nominal"}
    notes.append(f"{len(parts):,} sheets with the same headings are put one under another. {says} says which sheet each case is from." + (f" Not among them: {_some(left)}." if left else ""))
    odd = [(first[k], on) for k, on in where.items() if len(on) < len(parts)]
    for heading, on in odd[:3]:
        lacking = [p[0] for p in parts if p[0] not in on]
        notes.append(f"“{heading}” is only on {_some(on)}, so it is empty for the rest." if len(on) <= len(lacking) else f"“{heading}” is not on {_some(lacking)}, so it is empty there.")
    if len(odd) > 3:
        notes.append(f"{len(odd) - 3:,} more headings are not on every sheet.")
    seen: dict[str, list[str]] = {}
    for name, _, _, said in parts:
        for note in said:
            seen.setdefault(note, []).append(name)
    every = [note for note, on in seen.items() if len(on) == len(parts)]
    some = [f"{_some(on)}: {note}" for note, on in seen.items() if len(on) < len(parts)]
    return out, known, [*notes, *every, *some[:5], *([f"{len(some) - 5:,} more notes like these are about single sheets."] if len(some) > 5 else [])]


def _some(names: list[str]) -> str:
    said = [f"“{n}”" for n in names[:3]]
    more = len(names) - len(said)
    return f"{', '.join(said)} and {more:,} more" if more else said[0] if len(said) == 1 else f"{', '.join(said[:-1])} and {said[-1]}"
