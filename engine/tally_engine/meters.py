# SPDX-License-Identifier: Apache-2.0
"""Readings that only go up: a meter's, a car's mileage, a total to date.
Added together, or averaged, they say nothing. What was used is from one
reading to the next of the same meter."""

from __future__ import annotations

import re

import pandas as pd

A_METER = re.compile(r"(?<![a-z])(readings?|meter|odometer|mileage|mileometer|cumulative|cum|running total|total (so far|to date)|to date|so far|m3|kwh|counter|clocked)(?![a-z])", re.I)
# Said of a reading alone: 300 kWh may well be what was used in March, and a month's mileage what was driven.
A_TOTAL = re.compile(r"(?<![a-z])totals?(?![a-z])", re.I)         # total_cases by day and country: known by its climbing alone, so it has to climb for longer
A_READING = re.compile(r"(?<![a-z])(meter|odometer|mileometer|counter|clock|gas|electric(ity)?|water|opening|closing|start|end|cumulative)[ _]readings?(?![a-z])|(?<![a-z])(start(ing)?|end(ing)?|opening|closing|finish(ing)?|previous|current)[ _](mileage|readings?|odometer|meter|counter|km|miles)(?![a-z])|(?<![a-z])(mileage|meter|km|miles)[ _](start|end|finish|out|in|opening|closing)(?![a-z])|(?<![a-z])(odometer|mileometer|cumulative|running total|total (so far|to date))(?![a-z])", re.I)
SINCE = "since the one before"


_AN_END = re.compile(r"(?<![a-z])(start(?:ing)?|begin(?:ning)?|first|opening|previous|prev|old|out|from|(end(?:ing)?|finish(?:ing)?|last|closing|current|present|new|in|to|return))(?![a-z])", re.I)
_READ = re.compile(r"(?<![a-z])(readings?|meter|odometer|mileage|mileometer|clock|counter|speedo(?:meter)?|kwh|km|miles)(?![a-z])", re.I)


def named_since(label: str) -> str:
    """What lies between one reading and the next, as a person would call it."""
    unit = m[0] if (m := re.search(r"\([^()]*\)\s*$", label)) else ""
    what = label[:len(label) - len(unit)].strip() if unit else label.strip()
    if A_TOTAL.search(what) or re.search(r"cumulative|to date|so far", what, re.I):
        said = f"{what} {SINCE}"
    elif re.search(r"odometer|mileage|mileometer|speedo", what, re.I):
        said = "Driven between readings"
    else:
        of = " ".join(re.sub(r"(?<![a-z])(meter|readings?|counter|index)(?![a-z])", " ", what, flags=re.I).split())
        said = f"{of} used between readings" if of else "Used between readings"
    return f"{said} {unit}".strip()


def two_ends(variables: list[dict]) -> list[tuple[dict, dict, str]]:
    """The readings at the two ends of something, such as the mileage a
    journey began and ended at: [(first, last, what was read)]."""
    held: dict[str, dict[bool, dict]] = {}
    for v in variables:
        said = (v.get("label") or v["name"]).replace("_", " ")
        if v["type"] != "number" or v.get("measure") != "scale" or not _READ.search(said) or " less " in said or not (m := _AN_END.search(said)):
            continue
        held.setdefault(" ".join((said[:m.start()] + said[m.end():]).split()).lower(), {}).setdefault(bool(m[2]), v)
    return [(ends[False], ends[True], what) for what, ends in held.items() if len(ends) == 2]


def named_between(what: str) -> str:
    """What lies between the readings at the two ends."""
    unit = m[0] if (m := re.search(r"\([^()]*\)\s*$", what)) else ""
    return f"{'Distance driven' if re.search(r'mile|km|odo|speedo', what, re.I) else 'Used between the readings'}{f' {unit}' if unit else ''}"

def said_of(v: dict) -> str:
    return f"{v.get('label') or ''} {v['name']}".replace("_", " ")


def is_a_reading(v: dict) -> bool:
    return bool(A_READING.search(said_of(v))) and not was_used(v)


def was_used(v: dict) -> bool:
    """Whether this is what lies between two readings, as Tally names it."""
    return SINCE in said_of(v) or bool(re.search(r"\b((used|driven) between readings|distance driven|used between the readings)\b", said_of(v), re.I))


def since_last(x: pd.Series, when: pd.Series, by: pd.Series | None = None) -> tuple[pd.Series, int]:
    """How far each reading is above the one before it in time, of the same
    meter: empty for the first of each. A reading below the one before is a
    new meter or a slip, and has none. And how many of those there were."""
    known = x.notna() & when.notna() & (by.notna() if by is not None else True)
    at = pd.DataFrame({"x": x[known].astype("float64"), "t": when[known]}).sort_values("t", kind="stable")
    went = at.groupby(by[at.index], observed=True)["x"].diff() if by is not None else at["x"].diff()
    back = went < 0
    return went.mask(back).reindex(x.index), int(back.sum())


def climbs(x: pd.Series, when: pd.Series, by: pd.Series | None = None, surely: bool = False, least: int = 4) -> bool:
    """Whether these go up from each to the next, for each meter by itself.
    surely: they are called a reading, so the odd one below may be a new
    meter. least: how many readings most of them must have. Two readings on a day of one meter cannot be put in order."""
    held = pd.DataFrame({"x": x, "t": when, "by": by if by is not None else 0}).dropna(subset=["x", "t", "by"])
    many = held["by"].value_counts()
    if len(held) < 8 or many.max() < least or (many >= least).mean() < 0.5 or held.duplicated(["by", "t"]).any():
        return False
    went = held.sort_values("t", kind="stable").groupby("by", observed=True)["x"].diff().dropna()
    return (went > 0).mean() >= 0.5 and (went < 0).sum() <= (0.05 * len(went) if surely else 0)
