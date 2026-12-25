# SPDX-License-Identifier: Apache-2.0
"""A date kept in parts: the year in one column, the month in the next and
often the day in a third, as weather stations and many exports write it. No
column says by itself when anything was, so nothing can be put in order."""

from __future__ import annotations

import re

import pandas as pd

_A_YEAR = re.compile(r"\W*(calendar )?(year|yyyy|yr)s?\W*(of (birth|death|survey|visit|interview|sale))?\W*", re.I)
_A_MONTH = re.compile(r"\W*(month|mm|mon|mnth)s?( ?(no|num|number|name))?\W*(of (birth|death|survey|visit|interview|sale))?\W*", re.I)
_A_DAY = re.compile(r"\W*(day|dd|dom|day ?of ?(the ?)?month|date)\W*(of (birth|death|survey|visit|interview|sale))?\W*", re.I)


def month_number(said) -> float:
    """1 to 12 of 3, 3.0, Mar or March."""
    if isinstance(said, str):
        word = said.strip().rstrip(".").casefold()
        full = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
        at = next((i for i, m in enumerate(full) if word == m or word == m[:3] or word == "sept" and m == "september"), None)
        return float(at + 1) if at is not None else float(word) if re.fullmatch(r"0?[1-9]|1[0-2]", word) else float("nan")
    return float(said) if said is not None and said == said and 1 <= said <= 12 and float(said).is_integer() else float("nan")


def _whole(s: pd.Series, low: int, high: int) -> bool:
    x = pd.to_numeric(s.dropna(), errors="coerce")
    return len(x) > 0 and bool(x.notna().all() and (x == x.round()).all() and x.between(low, high).all())


def parts(variables: list[dict], column) -> dict[str, str] | None:
    """Which variables hold the year, the month and, if one does, the day of
    the same date: {"year": name, "month": name, "day": name or no such key}.
    None without a year and a month, with two of either, or where a date is
    there already. column: gives a variable's values by its name."""
    heading = lambda v: " ".join(re.sub(r"[_.]+", " ", str(v.get("label") or v["name"])).split())
    if any(v["type"] == "date" for v in variables):
        return None
    years = [v["name"] for v in variables if v["type"] == "number" and _A_YEAR.fullmatch(heading(v)) and _whole(column(v["name"]), 1600, 2199)]
    months = [v["name"] for v in variables if v["type"] in ("number", "text") and _A_MONTH.fullmatch(heading(v)) and column(v["name"]).notna().any() and column(v["name"]).dropna().map(month_number).notna().all()]
    if len(years) != 1 or len(months) != 1:
        return None
    days = [v["name"] for v in variables if v["type"] == "number" and _A_DAY.fullmatch(heading(v)) and _whole(column(v["name"]), 1, 31) and column(v["name"]).max() > 7]          # up to 7 it may be the day of the week
    found = {"year": years[0], "month": months[0], **({"day": days[0]} if len(days) == 1 else {})}
    return found if joined({k: column(n) for k, n in found.items()}).notna().sum() >= 0.95 * column(years[0]).notna().sum() else {k: found[k] for k in ("year", "month")}


def joined(held: dict[str, pd.Series]) -> pd.Series:
    """The dates those make, the first of the month where no day is given. There is none for 31 June."""
    year = pd.to_numeric(held["year"], errors="coerce").astype("float64")
    day = pd.to_numeric(held["day"], errors="coerce").astype("float64") if "day" in held else pd.Series(1.0, index=year.index)
    at = pd.DataFrame({"year": year, "month": held["month"].map(month_number).astype("float64"), "day": day})
    whole = at.notna().all(axis=1) & (at == at.round()).all(axis=1) & year.between(1600, 2199)
    return pd.to_datetime(at[whole], errors="coerce").reindex(year.index)


def label(found: dict[str, str]) -> str:
    return "Date" if "day" in found else "Month"
