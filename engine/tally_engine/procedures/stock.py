# SPDX-License-Identifier: Apache-2.0
"""How many there were at a time: members who joined and left, cases opened
and closed, staff, tenancies, patients on a ward. Each row has the day it
began and the day it ended, if it has, and no row says how many there were."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..datasets import Problem
from ..results import Result, col, fmt_num, line_chart, listed, told
from . import Opt, Slot, procedure
from .describe import CAT

EVERY = {"day": "D", "week": "W-SUN", "month": "M", "quarter": "Q", "year": "Y"}
MOST_PERIODS = 400              # lines in one table
MOST_GROUPS = 8
FEWEST_FOR_RATE = 10            # one leaver of three is no rate
SPANS = (("day", 45), ("week", 200), ("month", 5 * 366), ("quarter", 10 * 366))      # days, up to which it is told in each


def day(d) -> str:
    return f"{d.day} {d:%b %Y}"


def called(p: pd.Period, every: str) -> str:
    """What a period is called: 5 Jan 2026, Week to 11 Jan 2026, Jan 2026, Jan to Mar 2026, 2026."""
    first, last = p.start_time, p.end_time
    return {"day": day(first), "week": f"Week to {day(last)}", "month": f"{first:%b %Y}", "quarter": f"{first:%b} to {last:%b %Y}", "year": f"{first:%Y}"}[every]


def count_up(began: pd.Series, ended: pd.Series, periods: pd.PeriodIndex, freq: str) -> pd.DataFrame:
    """How many there were at the start and the end of each period, and how many began and ended in it.
    What ended on a day is over by the end of that day."""
    came = began.dt.to_period(freq).value_counts().reindex(periods, fill_value=0)
    went = ended.dropna().dt.to_period(freq).value_counts().reindex(periods, fill_value=0)
    end = (came - went).cumsum()
    return pd.DataFrame({"start": end - came + went, "came": came, "went": went, "end": end})


def dates_of(ctx, start: str, stop: str | None, by: str | None = None) -> tuple:
    """The cases, the day each began and ended, and which have no beginning or an end before it."""
    df = ctx.frame([n for n in (start, stop, by) if n], drop=False)
    began = pd.to_datetime(df[start]).dt.normalize()
    ended = pd.to_datetime(df[stop]).dt.normalize() if stop else pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    return df, began, ended, began.isna(), (ended < began).fillna(False)


def spaced(began: pd.Series, ended: pd.Series, asked: str) -> tuple[str, pd.Timestamp]:
    """What it is counted at the end of each of, and the last day counted to:
    the last date there is, but not one still to come, as leases have."""
    today = pd.Timestamp.now().normalize()
    dates = pd.concat([began.dropna(), ended.dropna()])
    last = dates[dates <= today].max() if (dates <= today).any() else dates.max()
    return asked if asked != "auto" else next((k for k, days in SPANS if (last - began.min()).days <= days), "year"), last


@procedure(
    "how_many_at_a_time", "series", "How many at a time", "How many were there at the end of each month or year, and how many came and went?",
    slots=[Slot("start", "The day each began", types=("date",), max=1, hint="Such as the day a member joined, a case was opened or a tenancy started"),
           Slot("end", "The day each ended", types=("date",), min=0, max=1, hint="Such as the day they left or it was closed. Empty for the ones that have not ended"),
           Slot("by", "Side by side for each", measures=CAT, types=("number", "text"), min=0, max=1)],
    options=[
        Opt("every", "Count at the end of each", "select", "auto", (("auto", "What suits the dates"), ("day", "Day"), ("week", "Week"), ("month", "Month"), ("quarter", "Quarter"), ("year", "Year"))),
        Opt("chart", "Chart", "check", True),
    ],
    weights="ignored",
    about="Counts how many there were at the end of each month, quarter or year from the day each began and the day it ended: members, staff, open cases, tenancies. One table has how many there were at the start, how many began, how many ended and how many there were at the end. Over a year it gives the turnover too: those that ended as a share of the average number.",
)
def how_many_at_a_time(ctx, slots, o):
    start, stop, by = slots["start"][0], (slots["end"] or [None])[0], (slots["by"] or [None])[0]
    if start == stop:
        raise Problem(f"{ctx.short(start)} is both the beginning and the end. Choose another date for one of them.")
    res = Result("How many at a time")
    df, began, ended, never, back = dates_of(ctx, start, stop, by)
    keep = ~never & ~back
    if not keep.any():
        raise Problem(f"No case has {'a date in ' + ctx.short(start) if never.all() else ctx.short(stop) + ' on or after ' + ctx.short(start)}, so there is nothing to count.")
    if n := int(never.sum()):
        res.notice(f"{n:,} {'case has' if n == 1 else 'cases have'} no {ctx.short(start)}, and {'is' if n == 1 else 'are'} left out.", "warn")
    if n := int(back.sum()):
        res.notice(f"{n:,} {'case ends' if n == 1 else 'cases end'} before {'it begins' if n == 1 else 'they begin'}, and {'is' if n == 1 else 'are'} left out. Check {'its dates' if n == 1 else 'their dates'}.", "warn")
    df, began, ended = df[keep], began[keep], ended[keep]
    every, last = spaced(began, ended, o["every"])
    first = began.min()
    freq = EVERY[every]
    periods = pd.period_range(first.to_period(freq), last.to_period(freq), freq=freq)
    if len(periods) > MOST_PERIODS:
        raise Problem(f"From {day(first)} to {day(last)} there are {len(periods):,} {every}s, and one table holds up to {MOST_PERIODS}. Count at the end of longer periods.")
    ended = ended.where(ended <= last)           # not over yet
    ahead = int((began > last).sum())
    df, ended, began = df[began <= last], ended[began <= last], began[began <= last]
    got = count_up(began, ended, periods, freq)
    heads = [called(p, every) for p in periods]
    cut = last < periods[-1].end_time.normalize()
    here = int(got["end"].iloc[-1])
    most = int(np.argmax(got["end"].to_numpy()))

    then = f"on {day(last)}" if cut else f"at the end of {heads[-1]}" if every != "day" else f"on {heads[-1]}"
    res.plain(f"There {'was 1' if here == 1 else f'were {here:,}' if here else 'were none'} {then}, the last date in the file. "
              + (f"The most at the end of any {every} was {int(got['end'].iloc[most]):,}, in {heads[most]}. " if len(got) > 2 and got["end"].iloc[most] > here else f"That is the most at the end of any {every}. " if len(got) > 2 else "")
              + (f"In all, {len(began):,} began and {int(ended.notna().sum()):,} ended." if stop else f"Nothing here says when any of them ended, so this only goes up: {len(began):,} began in all."))
    year_ago = last - pd.DateOffset(years=1)
    if stop and first <= year_ago and ended.notna().any():
        held = lambda at: int((began <= at).sum() - (ended <= at).sum())
        went, average = int((ended > year_ago).sum()), (held(year_ago) + held(last)) / 2
        if average >= FEWEST_FOR_RATE:
            res.sentence(f"In the year to {day(last)}, {went:,} ended, against an average of {fmt_num(average, 0 if average % 1 == 0 else 1)} at the start and the end of it: a turnover of {fmt_num(100 * went / average, 0)}%.")
    if ahead:
        res.notice(f"{ahead:,} {'begins' if ahead == 1 else 'begin'} after {day(last)}, and {'is' if ahead == 1 else 'are'} not counted yet.")
    rate = every == "year" and stop and int(ended.notna().sum()) > 0
    average = (got["start"] + got["end"]) / 2
    columns = [col("when", every.capitalize(), "text"), col("start", "At the start", "int"), col("came", "Began", "int")]
    columns += [col("went", "Ended", "int")] if stop else []
    columns += [col("end", "At the end", "int")] + ([col("rate", "Turnover", "pct")] if rate else [])
    res.table(f"How many at the end of each {every}", columns,
              [{"when": h, "start": int(r.start), "came": int(r.came), "went": int(r.went), "end": int(r.end), "rate": 100 * r.went / a if a >= FEWEST_FOR_RATE and not (cut and h == heads[-1]) else None} if rate else
               {k: v for k, v in {"when": h, "start": int(r.start), "came": int(r.came), "went": int(r.went), "end": int(r.end)}.items() if stop or k != "went"}
               for h, r, a in zip(heads, got.itertuples(), average)],
              [f"Began goes by {ctx.label(start)}" + (f" and ended by {ctx.label(stop)}. What ended on a day is not counted at the end of that day." if stop else "."),
               f"{heads[-1]} is counted to {day(last)} only, the last date in the file." if cut and every != "day" else "",
               f"Turnover is how many ended as a share of the average of the start and the end. It is given for whole years with {FEWEST_FOR_RATE} or more on average." if rate else ""])
    series = [{"name": "All", "values": [int(v) for v in got["end"]]}]
    if by:
        series = in_groups(ctx, res, by, df, began, ended, periods, freq, heads, every, stop) or series
    if o["chart"] and len(periods) > 1:
        res.chart(told(line_chart(f"How many at the end of each {every}", heads, series, x_label=every.capitalize(), decimals=0, y_min=0),
                       f"{here:,} {then}, from {int(got['end'].iloc[0]):,} {'on' if every == 'day' else 'at the end of'} {heads[0]}",
                       f"A line of how many there were at the end of each {every}: " + listed([(h, int(v)) for h, v in zip(heads, got["end"])], most=8, decimals=0), n=len(began)))
    res.code = script(ctx, start, stop, by, freq, last)
    return res


def in_groups(ctx, res, by, df, began, ended, periods, freq, heads, every, stop) -> list[dict]:
    """How many there were of each group, a column each."""
    x = df[by]
    groups = ctx.levels(by, x.dropna())
    if len(groups) < 2:
        res.notice(f"{ctx.short(by)} has {'one group' if groups else 'no group'} here, so there is nothing to set side by side.")
        return []
    if len(groups) > MOST_GROUPS:
        raise Problem(f"{ctx.short(by)} has {len(groups)} groups, and this sets up to {MOST_GROUPS} side by side. Merge some of them first (Data, Change, Recode values).")
    names = ctx.level_labels(by, groups)
    each = [count_up(began[x == g], ended[x == g], periods, freq)["end"].to_numpy() for g in groups]
    if n := int(x.isna().sum()):
        res.notice(f"{n:,} {'case has' if n == 1 else 'cases have'} no {ctx.short(by)}. {'It is' if n == 1 else 'They are'} in the first table and in none of the groups.")
    res.table(f"At the end of each {every}, for each group of {ctx.short(by)}", [col("when", every.capitalize(), "text"), *(col(f"g{i}", h, "int") for i, h in enumerate(names))],
              [{"when": h, **{f"g{i}": int(v[k]) for i, v in enumerate(each)}} for k, h in enumerate(heads)])
    was, now = [int(v[0]) for v in each], [int(v[-1]) for v in each]
    top = int(np.argmax(now))
    res.sentence(f"At the last count the most were in “{names[top]}” ({now[top]:,}), and the fewest in “{names[int(np.argmin(now))]}” ({min(now):,}).")
    return [{"name": h, "values": [int(k) for k in v]} for h, v in zip(names, each)]


def script(ctx, start: str, stop: str | None, by: str | None, freq: str, last) -> str:
    """The same counts in pandas."""
    out = [f"began = pd.to_datetime(df[{start!r}]).dt.normalize()",
           f"ended = pd.to_datetime(df[{stop!r}]).dt.normalize()" if stop else "ended = pd.Series(pd.NaT, index=df.index)",
           "keep = began.notna() & ~(ended < began)", "began, ended = began[keep], ended[keep]", f"last = pd.Timestamp({last.date().isoformat()!r})",
           f"ends = pd.period_range(began.min().to_period({freq!r}), last.to_period({freq!r}), freq={freq!r}).end_time.normalize()",
           "at = lambda day, who: int((who & (began <= day) & ~(ended <= day)).sum())",
           "for day in ends:", "    day = min(day, last)", "    print(day.date(), at(day, began.notna()))"]
    if by:
        out += [f"for g in df[{by!r}].dropna().unique():", f"    print(g, [at(min(day, last), df.loc[keep, {by!r}] == g) for day in ends])"]
    return ctx.code_intro([n for n in (start, stop, by) if n]) + "\n".join(out) + "\n"
