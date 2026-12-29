# SPDX-License-Identifier: Apache-2.0
"""A date kept in parts: the year in one column, the month in the next and
often the day in a third, as weather stations and many exports write it. No
column says by itself when anything was, so nothing can be put in order."""

from __future__ import annotations

import re

import pandas as pd

from . import amounts
from .amounts import time_of_day

_A_YEAR = re.compile(r"\W*(calendar )?(year|yyyy|yr)s?\W*(of (birth|death|survey|visit|interview|sale))?\W*", re.I)
_A_MONTH = re.compile(r"\W*(month|mm|mon|mnth)s?( ?(no|num|number|name))?\W*(of (birth|death|survey|visit|interview|sale))?\W*", re.I)
_A_DAY = re.compile(r"\W*(day|dd|dom|day ?of ?(the ?)?month|date)\W*(of (birth|death|survey|visit|interview|sale))?\W*", re.I)


_A_QUARTER = re.compile(r"\W*(?:(?:financial|fiscal|calendar) )?(?:quarter|qtr|q)s?( ?(no|num|number))?\W*", re.I)
_A_YEAR_OF_QUARTERS = re.compile(rf"{_A_YEAR.pattern}|\W*(?:(?:financial|fiscal|fin|tax) ?(?:year|yr)|fy)s?( ?(ending|end))?\W*", re.I)
_SAID_YEAR = re.compile(r"(?:FY ?)?((?:1[89]|20)\d\d(?: ?[/–-] ?(?:\d\d)?\d\d)?)", re.I)          # 2024, 2024/25 and 2024-2025
_SAID_QUARTER = re.compile(r"(?:q|qtr|quarter)? ?([1-4])", re.I)
_BOTH = re.compile(rf"{_SAID_YEAR.pattern}[ _-]*q[1-4]|q[1-4][ _-]*{_SAID_YEAR.pattern}", re.I)


_A_TARGET = re.compile(r"(?<![a-z])(due|deadline|targets?|planned|expected|estimated|scheduled|promised)(?![a-z])", re.I)


def against_a_target(start: str, end: str) -> bool:
    """Whether what lies between the two dates is how late something was: from
    the day it was due to the day it came. Early is then as real as late."""
    return bool(_A_TARGET.search(start.replace("_", " ")) and not _A_TARGET.search(end.replace("_", " ")))


_TIME_OFF = re.compile(r"(?<![a-z])(days? off|off (work|sick|school)|absen(t|ces?)|sick(ness)?|(annual |sick |parental |maternity |paternity |study )?leave|holidays?|vacation)(?![a-z])", re.I)


_VOLUNTEERS = re.compile(r"\W*(volunteers?|helpers?)( ?(name|id|no|number|code))?\W*", re.I)
_WORKERS = re.compile(r"\W*((name of )?(employee|staff( member)?|member of staff|worker|colleague|carer|tutor|driver|cleaner|contractor|freelancer|consultant|engineer|technician|trainer|guard|temp|fee earner))s?( ?(name|id|no|number|code))?\W*", re.I)
_A_SHIFT = [re.compile(rf"\W*((shift|work|time|clock(ed)?|sign(ed)?)[ -]?)?({ends})( (work|shift|time|at))?\W*", re.I) for ends in (r"start(ed)?|in|from|began|arrived?", r"finish(ed)?|end(ed)?|out|to|until|left")]


def who_worked(headings: list[str]) -> str:
    """What the hours in a log of who was there are: "volunteered" or "worked", and "" in any other file."""
    said = [h.replace("_", " ") for h in headings]
    return "volunteered" if any(_VOLUNTEERS.fullmatch(h) for h in said) else "worked" if any(_WORKERS.fullmatch(h) for h in said) else ""


def a_shift(start: str, end: str) -> bool:
    """Whether two headings are when somebody began and stopped work: Start and Finish, Clock in and Clock out."""
    return all(way.fullmatch(x.replace("_", " ")) for way, x in zip(_A_SHIFT, (start, end)))


def time_off(start: str, end: str) -> bool:
    """Whether two dates are the first and the last day of time off, by their headings: Absence start, Last day off."""
    return all(_TIME_OFF.search(x.replace("_", " ")) for x in (start, end))


def days_of_time_off(start: str, end: str, first: pd.Series, last: pd.Series) -> str:
    """How days off are counted: "weekdays" where hardly any begins or ends on
    a Saturday or a Sunday, "all" where they do, and "" for any other two dates.
    Both ends count either way: somebody off on Monday alone was off for a day."""
    if not time_off(start, end):
        return ""
    days = pd.concat([first, last]).dropna()
    return "weekdays" if len(days) and (days.dt.dayofweek < 5).mean() >= 0.95 else "all"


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
    if not months:
        return _quarters(variables, column, heading)
    if len(years) != 1 or len(months) != 1:
        return None
    days = [v["name"] for v in variables if v["type"] == "number" and _A_DAY.fullmatch(heading(v)) and _whole(column(v["name"]), 1, 31) and column(v["name"]).max() > 7]          # up to 7 it may be the day of the week
    found = {"year": years[0], "month": months[0], **({"day": days[0]} if len(days) == 1 else {})}
    return found if joined({k: column(n) for k, n in found.items()}).notna().sum() >= 0.95 * column(years[0]).notna().sum() else {k: found[k] for k in ("year", "month")}


def _quarters(variables: list[dict], column, heading) -> dict[str, str] | None:
    """2024/25 in one column and Q1 in the next: {"year": name, "quarter": name}."""
    held = {"year": [v["name"] for v in variables if v["type"] in ("number", "text") and _A_YEAR_OF_QUARTERS.fullmatch(heading(v))],
            "quarter": [v["name"] for v in variables if v["type"] in ("number", "text") and _A_QUARTER.fullmatch(heading(v))]}
    if any(len(names) != 1 for names in held.values()):
        return None
    found = {k: names[0] for k, names in held.items()}
    year, quarter = (column(n) for n in found.values())
    both = year.notna() & quarter.notna()
    if not both.any() or quarter[both].nunique() < 2 or in_quarters(year, quarter)[both].isna().any():
        return None
    there = lambda n: bool(said := [str(a).strip() for a in column(n).dropna().unique()[:200]]) and all(map(_BOTH.fullmatch, said))          # they are together already
    return None if any(there(v["name"]) for v in variables if v["type"] == "text" and v["name"] not in found.values()) else found


def in_quarters(year: pd.Series, quarter: pd.Series) -> pd.Series:
    """2024/25 Q1 of the two. It stays in words, as a financial year begins in April in one place and in July or October in another."""
    said = lambda s, shape: s.map({a: m[1] for a in s.dropna().unique() if (m := shape.fullmatch(f"{a:g}" if isinstance(a, (int, float)) else str(a).strip()))}).astype("string")
    return (said(year, _SAID_YEAR) + " Q" + said(quarter, _SAID_QUARTER)).astype("str").where(year.notna() & quarter.notna())


_A_TIME = re.compile(r"(^|[^a-z])(time|hours?|hrs?|clock|hh ?:? ?mm|started|start|taken)($|[^a-z])", re.I)


def _hours(name: str, s: pd.Series) -> pd.Series | None:
    """The hours after midnight of 09:05 and 5.30 pm, or of 0 to 24 under
    Hour. 24:00 is the end of the day it is given with. None where some are neither."""
    have = s.dropna()
    if pd.api.types.is_numeric_dtype(s):
        return s.astype("float64") if re.search(r"(^|[^a-z])(hour|hr)($|[^a-z])", name, re.I) and _whole(s, 0, 24) and have.nunique() > 3 else None
    table = {a: 24.0 if str(a).strip().startswith("24") else time_of_day(a) for a in have.unique()}
    return s.map(table).astype("float64") if len(table) > 2 and not any(v is None for v in table.values()) else None


def _took(name: str, s: pd.Series) -> bool:
    """0:33:08, 0:48:52 and 1:41:20 beside a run's date: how long it took, and no time of day."""
    said = [] if amounts._A_MOMENT.search(name.replace("_", " ")) else [a for a in s.dropna().unique()[:200] if isinstance(a, str)]
    read = amounts.read(said, name.replace("_", " ")) if said else None
    return read is not None and read[1] in ("seconds", "minutes", "hours") or bool(said) and amounts.how_long(said, name)


def moment(variables: list[dict], column) -> dict[str, str] | None:
    """The one date with no time of day in it and the one time of day beside
    it: {"date": name, "time": name}. None where either is missing or there
    are two of it, or they tell no more together than the date does."""
    dates = [v["name"] for v in variables if v["type"] == "date"]
    if len(dates) != 1 or len(variables) < 3:
        return None
    heading = lambda v: re.sub(r"[_.]+", " ", str(v.get("label") or v["name"]))
    times = [v["name"] for v in variables if v["type"] in ("text", "number") and _A_TIME.search(heading(v))]
    times = [n for n in times if _hours(n.replace("_", " "), column(n)) is not None and not _took(n, column(n))] if 0 < len(times) <= 20 else []
    if len(times) != 1:
        return None
    day = pd.to_datetime(column(dates[0]))
    if not day.notna().any() or (day.dropna() != day.dropna().dt.normalize()).any():
        return None
    found = {"date": dates[0], "time": times[0]}
    return found if with_time(day, column(times[0]), times[0]).nunique() > day.nunique() else None


def with_time(day: pd.Series, time: pd.Series, name: str = "hour") -> pd.Series:
    """The moment each day and time of day make."""
    hours = _hours(name.replace("_", " "), time)
    if hours is None:
        return pd.Series(pd.NaT, index=day.index, dtype="datetime64[ns]")
    return pd.to_datetime(day).dt.normalize() + pd.to_timedelta((hours * 3600).round(), unit="s")


def joined(held: dict[str, pd.Series]) -> pd.Series:
    """The dates those make, the first of the month where no day is given. There is none for 31 June."""
    year = pd.to_numeric(held["year"], errors="coerce").astype("float64")
    day = pd.to_numeric(held["day"], errors="coerce").astype("float64") if "day" in held else pd.Series(1.0, index=year.index)
    at = pd.DataFrame({"year": year, "month": held["month"].map(month_number).astype("float64"), "day": day})
    whole = at.notna().all(axis=1) & (at == at.round()).all(axis=1) & year.between(1600, 2199)
    return pd.to_datetime(at[whole], errors="coerce").reindex(year.index)


def label(found: dict[str, str]) -> str:
    return "Date" if "day" in found else "Year_and_quarter" if "quarter" in found else "Month"
