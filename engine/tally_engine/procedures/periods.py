# SPDX-License-Identifier: Apache-2.0
"""Months, weeks, quarters and years made from a date (Group by month): how
far into the first and the last of them the dates go. Three days of July
beside the whole of June look like a fall, and are none."""

from __future__ import annotations

import pandas as pd

_CODES = {"year": lambda d: d.dt.year, "quarter": lambda d: d.dt.year * 10 + d.dt.quarter, "month": lambda d: d.dt.year * 100 + d.dt.month,
          "week": lambda d: (s := d.dt.normalize() - pd.to_timedelta(d.dt.day_of_week, unit="D")).dt.year * 10_000 + s.dt.month * 100 + s.dt.day}
# Those that come round again have no first and no last that the dates may stop short of.
_CODES |= {"month of the year": lambda d: d.dt.month, "day of the week": lambda d: d.dt.day_of_week + 1, "hour of the day": lambda d: d.dt.hour}
_FREQ = {"year": "Y", "quarter": "Q", "month": "M", "week": "W-SUN"}


def made_from(ctx, name: str) -> tuple[str, str] | None:
    """The date that these months were made from, and that they are months.
    Known by its name, "Opened (month)" beside the date Opened, and only
    where every case still has the month of its date."""
    label = ctx.label(name)
    if ctx.var(name)["type"] != "number" or not label.endswith(")"):
        return None
    for v in ctx.vars.values():
        if v["type"] != "date":
            continue
        for by, code in _CODES.items():
            if label == f"{v.get('label') or v['name']} ({by})":
                df = ctx.frame([name, v["name"]])
                when = pd.to_datetime(df[v["name"]], errors="coerce")
                return (v["name"], by) if len(df) and when.notna().all() and (code(when) == df[name]).all() else None
    return None


def of_every(ctx, name: str, there) -> list[float]:
    """The periods from the first with a case to the last, those with none between them included."""
    there = sorted(float(v) for v in there)
    named = [float(k) for k in ctx.var(name).get("values") or {} if str(k).lstrip("-").isdigit()] or [float(y) for y in range(int(there[0]), int(there[-1]) + 1)]
    between = [v for v in sorted(named) if there[0] <= v <= there[-1]]
    return between if set(there) <= set(between) else there


def not_whole(ctx, name: str) -> str:
    """Said where the dates begin well into the first period or stop well
    short of the end of the last. Days without a case are ordinary: a gap no
    longer than the file often has is no sign of an end."""
    if not (found := made_from(ctx, name)):
        return ""
    source, by = found
    if by not in _FREQ:
        return ""
    return cut_short(ctx.frame([source])[source], by, lambda d: ctx.vlabel(name, float(_CODES[by](pd.Series([d])).iloc[0])))[0]


def cut_short(when: pd.Series, by: str, called) -> tuple[str, bool, bool]:
    """What is said of dates that begin or stop inside a period, and whether
    it is the first that is no whole one, and the last. called: what the
    period of a day goes by."""
    days = pd.to_datetime(when).dt.normalize().drop_duplicates().sort_values()
    if len(days) < 3:
        return "", False, False
    first, last, usual = days.iloc[0], days.iloc[-1], max(2, int(days.diff().dt.days.quantile(0.95, interpolation="lower")))
    whole = {end: at.to_period(_FREQ[by]) for end, at in (("first", first), ("last", last))}
    if whole["first"] == whole["last"]:
        return "", False, False
    long = lambda p: (p.end_time.normalize() - p.start_time.normalize()).days + 1
    short = lambda gone, p: gone > usual and (gone >= 14 or gone >= 0.15 * long(p))
    day = lambda d: f"{d.day} {d:%b} {d.year}"
    said = []
    ends = short((first - whole["first"].start_time).days, whole["first"]), short((whole["last"].end_time.normalize() - last).days, whole["last"])
    if ends[0]:
        said.append(f"begin on {day(first)}, so “{called(first)}” is only part of a {by}")
    if ends[1]:
        said.append(f"{'end' if not said else 'they end'} on {day(last)}, so “{called(last)}” is only part of {'one too' if said else f'a {by}'}")
    return (f"The dates {', and '.join(said)}." if said else "", *ends)
