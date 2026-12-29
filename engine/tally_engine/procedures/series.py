"""Time series: values in time order. Autocorrelation, decomposition into
trend and season, exponential smoothing and ARIMA forecasts."""

from __future__ import annotations

import calendar
import math
import re
import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd
from scipy import stats

from ..datasets import Problem
from ..textfiles import whole_year
from ..ratings import MOST_IN_TURN
from ..ratings import in_order as in_turn
from ..results import (
    Result,
    as_said,
    bar_chart,
    col,
    date_in_words,
    fmt_n,
    fmt_num,
    fmt_p,
    in_a_line,
    in_step,
    line_chart,
    significant,
    told,
)
from . import Opt, Slot, procedure

SERIES = Slot("series", "The series (one value for each period)", measures=("scale", "ordinal"))
TIME = Slot("time", "Time order (a date or a period number)", measures=("scale", "ordinal", "nominal"), types=("number", "date", "text"), min=0, hint="Left empty, the file's current order is used")
LONGEST_SEASONS = 350         # periods a seasonal ARIMA may look back over. Every state of the model is one of them, and the time goes up with their cube
PERIOD = Opt("period", "Periods in a season", "number", None, min=0, max=366,
             hint="Such as 12 for months, 7 for days, 24 for hours, or 0 for none. Left empty, it goes by the time order")
USUAL_SEASON = 12
MOST_DRAWN = 3_000            # periods in a chart, past which it has the highest and lowest of each stretch: no screen is as many dots across


def ordered(ctx, slots, extra=()):
    """The series in time order, and a label for each period."""
    name = slots["series"][0]
    tname = slots["time"][0] if slots["time"] else None
    df = ctx.frame([name] + ([tname] if tname else []) + list(extra), numeric=[name])
    if tname:
        # Months in words (Jan-20) go by the calendar, and not by the alphabet.
        turn = {v: i for i, v in enumerate(ctx.levels(tname, df[tname], MOST_IN_TURN))} if ctx.var(tname)["type"] == "text" else None
        df = df.sort_values(tname, kind="stable", key=turn and (lambda t: t.map(turn)))
        tv = df[tname]
        months = turn is None and hasattr(tv.dtype, "kind") and tv.dtype.kind == "M" and bool((tv.dt.is_month_start & (tv == tv.dt.normalize())).all())
        timed = turn is None and hasattr(tv.dtype, "kind") and tv.dtype.kind == "M" and bool((tv != tv.dt.normalize()).any())
        labels = [t.strftime("%b %Y" if months else "%Y-%m-%d %H:%M" if timed else "%Y-%m-%d") if hasattr(t, "strftime") else ctx.vlabel(tname, t) for t in tv]
        if tv.duplicated().any():
            raise Problem(f"{ctx.short(tname)} has the same value for more than one case; a series needs one case for each period. Aggregate the file first, under Data.")
    else:
        labels = [str(i + 1) for i in range(len(df))]
    y = df[name].to_numpy(dtype="float64")
    if len(y) < 8:
        raise Problem("A series needs at least eight periods.")
    return name, y, labels


def in_order(slots) -> str:
    """The series in time order, as the sketch of the method writes it."""
    name, by = slots["series"][0], slots["time"]
    return f"df.sort_values({by[0]!r}).dropna(subset={[name] + by!r})[{name!r}]" if by else f"df[{name!r}].dropna()"


def file_order(res, ctx, slots, evenly: bool = True) -> None:
    """Say so when no variable gave the time order: the cases were taken
    as periods in the order they stand in the file (#193), which on a
    survey of people is no time order at all. evenly: whether the method
    takes the periods to be as far apart as one another."""
    by_the_file(res, ctx, slots)
    gaps_in_time(res, ctx, slots, evenly)
    if not slots["time"]:
        res.notice(f"Taken in the order of the cases in the file, as no variable gave the time order: case 1 is period 1, and so on. "
                   f"If {ctx.short(slots['series'][0])} is not one value a period in that order, choose the variable that dates each case under Time order.", "warn")


def by_the_file(res, ctx, slots) -> None:
    """Say so when the periods are words that nothing puts in order."""
    for name in slots["time"]:
        words = [w for w in pd.unique(ctx.frame([name])[name]) if isinstance(w, str)]
        if words and in_turn(tuple(words)) is None and not all(re.match(r"\s*\d{4}\b", w) for w in words):
            res.notice(f"{ctx.short(name)} is words that do not say which comes first, so its periods were taken in the order of the alphabet. "
                       "If that is not the order they came in, choose a date or a period number under Time order.", "warn")


# How far apart the periods of a dated series are, in days, and how many make a season.
SPACING = {"day": (1, 1, 7, "D"), "week": (7, 7, 52, "W"), "fortnight": (14, 14, 26, "2W"), "month": (28, 31, 12, "M"), "quarter": (89, 92, 4, "Q"), "year": (365, 366, 0, "Y")}
# The same for readings taken through the day: how long apart in seconds, and how many make a day.
THROUGH_THE_DAY = {"hour": (3600, 24), "half hour": (1800, 48), "quarter of an hour": (900, 96), "ten minutes": (600, 144), "five minutes": (300, 288)}


APART = {"hour": "an hour", "half hour": "half an hour", "ten minutes": "ten minutes", "five minutes": "five minutes"}


def night_and_morning(when: pd.Series) -> bool:
    """A reading each morning and each evening, whatever the minute, as
    blood pressure is taken at home. One missed would put the mornings that
    come after it among the evenings, so there can be none."""
    at = pd.to_datetime(when).sort_values()
    late = (at.dt.hour >= 12).to_numpy()
    days = at.dt.normalize().to_numpy()
    first = int(late[0]) if len(late) else 0
    whole = len(late) >= 10 and (late[1:] != late[:-1]).all() and (days[first:][::2][: (len(days) - first) // 2] == days[first:][1::2]).all()
    return bool(whole and not (np.diff(days[first::2]) != np.timedelta64(1, "D")).any() and at.diff().dt.total_seconds().median() > 5 * 3600)


def a_day(when: pd.Series) -> int:
    """How many readings a day has, where nearly every day has as many: nine
    for an office read on the hour. Nought where a day has one, or they differ."""
    if night_and_morning(when):
        return 2
    many = pd.to_datetime(when).dt.normalize().value_counts()
    usual = many.mode()
    return int(usual.iloc[0]) if len(many) >= 5 and usual.iloc[0] > 2 and (many == usual.iloc[0]).mean() >= 0.8 else 0


def open_on(when: pd.Series) -> list[int]:
    """The days of the week that have figures, Monday as 0: a working week
    has five, and a shop that shuts on Mondays six. A bank holiday or two
    that it opened for does not make it open."""
    days = pd.Series(pd.to_datetime(when).dropna().dt.normalize().unique())
    if not len(days):
        return list(range(7))
    if (days.dt.day_of_week < 5).all():
        return list(range(5))
    if (days.max() - days.min()).days < 28:                 # too few weeks to tell a day it shuts from one with no figure
        return list(range(7))
    many = days.dt.day_of_week.value_counts().reindex(range(7), fill_value=0)
    found = [int(day) for day, n in many.items() if n >= 0.1 * many.max()]
    return found if len(found) >= 3 else list(range(7))


def shut_on(when: pd.Series) -> str:
    """The days of the week with no figures, in words: weekends, or Mondays."""
    shut = [calendar.day_name[day] for day in range(7) if day not in open_on(when)]
    return "weekends" if shut == ["Saturday", "Sunday"] else in_a_line([f"{day}s" for day in shut]) if shut else ""


def season(unit: str, when: pd.Series) -> int:
    """How many periods make a season. A week of days is as many of them as
    have figures."""
    if unit in THROUGH_THE_DAY:
        return THROUGH_THE_DAY[unit][1]
    if unit == "reading":
        return a_day(when)
    return len(open_on(when)) if unit == "day" else SPACING[unit][2]


# A count of weeks from 1 says what it is by its name alone.
_NAMED = {"hour": 24, "day": 7, "week": 52, "fortnight": 26, "month": 12, "quarter": 4, "year": 0}


def season_by(col: pd.Series, kind: str, called: str = "") -> tuple[str, int] | None:
    """What the periods of a time variable are and how many make a season:
    ("hour", 24), or ("uneven", 0) for dates that are not evenly apart. None
    where neither its dates, its words nor its name say."""
    if kind == "date":
        unit = (spacing(col) or ("",))[0] or ("reading" if a_day(col) else "")
        if not unit:
            return "uneven", 0
    elif kind == "text" and len(col) and col.map(lambda x: bool(QUARTER.match(str(x).strip()))).mean() > 0.9:
        unit = "quarter"
    elif kind == "text" and len(col) and (read := written(col)):         # Jan-20, and the like
        return season_by(read[0], "date")
    else:
        by_name = re.fullmatch(rf"(?:{'|'.join(_NAMED)})(?=(?:s| ?(?:no|number|num|of study|of year)\.?)?$).*", called.replace("_", " ").strip(), re.I)
        unit = next((u for u in _NAMED if by_name and called.lower().startswith(u)), "")
        return (unit, _NAMED[unit]) if unit else None
    return unit, season(unit, col)


def in_a_season(ctx, slots, o) -> tuple[int, str]:
    """The number of periods in a season: the one asked for, or, with none,
    what the time order says, and then what to say of it. The R beside the
    result takes the same."""
    ctx.season, why = _in_a_season(ctx, slots, o)
    return ctx.season, why


def no_season(ctx, slots, o, wanted: str) -> Problem:
    """What to say to somebody who asked for a season, of dates that have none."""
    unit, _ = (o.get("period") is None and slots["time"] and season_by(ctx.frame(slots["time"])[slots["time"][0]].dropna(), ctx.var(slots["time"][0])["type"], ctx.short(slots["time"][0]))) or ("", 0)
    why = {"uneven": "The dates are not evenly apart, so they do not say how long a season is. ", "year": "The periods are years, and a year has no season within it. "}.get(unit, "")
    return Problem(f"{why}{wanted}")


def _in_a_season(ctx, slots, o) -> tuple[int, str]:
    if o.get("period") is not None:
        return int(o["period"]), ""
    found = None
    if slots["time"]:
        time = slots["time"][0]
        found = season_by(ctx.frame([time])[time].dropna(), ctx.var(time)["type"], ctx.short(time))
    if found is None:
        return USUAL_SEASON, (f"{f'{ctx.short(time)} does not say' if slots['time'] else 'There is no time order to say'} how many periods make a season, so it was taken as {USUAL_SEASON}, as for months. If that is not right, set it under Options.")
    unit, periods = found
    if periods < 2:
        return 0, ""
    if unit in ("month", "quarter"):            # what anybody would take it to be
        return periods, ""
    shut = shut_on(ctx.frame([time])[time] if ctx.var(time)["type"] == "date" else written(ctx.frame([time])[time].dropna())[0]) if unit == "day" and periods < 7 else ""
    whole = "a day" if unit in (*THROUGH_THE_DAY, "reading") else "a week" if unit == "day" and periods == 7 else "a working week" if unit == "day" and shut == "weekends" else f"a week without {shut}" if unit == "day" else "a year"
    why = "each has a reading in the morning and one in the evening" if unit == "reading" and periods == 2 else f"nearly every day has {periods} readings" if unit == "reading" else f"they are {APART.get(unit, f'a {unit}')} apart"
    return periods, (f"A season was taken as {periods} periods, which is {whole}, as {why}. For another length, set it under Options.")


def to_draw(n: int, lines, ahead: int = 0) -> list[int] | None:
    """The periods a chart of a very long series draws: the highest and the
    lowest of each line in every stretch, the first and the last, and all of
    those ahead. None where it can draw them all."""
    if n <= MOST_DRAWN:
        return None
    keep, size = {0, n - 1}, int(np.ceil(n / (MOST_DRAWN // (2 * len(lines)))))
    for line in lines:
        v = np.asarray(line, dtype="float64")
        for start in range(0, n, size):
            part = v[start:start + size]
            if not np.isnan(part).all():
                keep |= {start + int(np.nanargmax(part)), start + int(np.nanargmin(part))}
    return [*sorted(keep), *range(n, n + ahead)]


MOST_SEASONS = 60             # in a chart, past which the pattern is a solid block and one season is drawn by itself


def names_in_season(labels: list[str], period: int) -> list[str]:
    """What the positions in a season are called: 00:00 to 23:00, Monday to
    Sunday, or 1 to 52 where nothing says."""
    read, word = written(labels), {12: "%b", 7: "%A", 6: "%A", 5: "%A"}.get(period)
    if word == "%A" and read and read[0][:period].diff().max() > pd.Timedelta(days=4):            # six months are no week
        word = None
    elif read and word is None:
        word = "%H:%M"
    if read and period == 2 and night_and_morning(read[0]):
        return ["Evening", "Morning"][:: -1 if read[0].iloc[0].hour < 12 else 1]
    names = list(read[0][:period].dt.strftime(word)) if read and word else []
    return names if len(set(names)) == period else [str(i + 1) for i in range(period)]


def drawn_so(n: int, kept: list[int] | None) -> str:
    return "" if kept is None else f" There are too many periods to draw each one, so the highest and the lowest of every stretch are drawn. The figures use all {fmt_n(n)}."


def spacing(when: pd.Series) -> tuple[str, int] | None:
    """What the periods of these dates are, by the commonest gap from one to
    the next, and how many of them have no row between the first and the last."""
    found = absent(when)
    return found and (found[0], len(found[1]))


def left_out(when: pd.Series) -> tuple[str, list[pd.Timestamp]] | None:
    """As absent, of dates or of months and quarters in words (March 2024, 2024 Q1)."""
    if not pd.api.types.is_datetime64_any_dtype(when):
        if pd.api.types.is_numeric_dtype(when) or not (read := written(when.dropna())):
            return None
        when = read[0]
    return absent(when)


def absent(when: pd.Series) -> tuple[str, list[pd.Timestamp]] | None:
    """What the periods of these dates are (a day, a week, an hour), and the
    ones between the first and the last that no date falls in, written as
    the others are: by the 1st, or the month's last day, or on the hour."""
    times = pd.Series(pd.to_datetime(when).dropna().unique()).sort_values(ignore_index=True)
    if len(times) >= 8 and (apart := times.diff().median().total_seconds()) < 86400:
        unit = next((u for u, (seconds, _) in THROUGH_THE_DAY.items() if abs(apart - seconds) < 0.02 * seconds), None)
        if unit is None or not ((times.dt.hour < 6) | (times.dt.hour > 20)).any():      # by day alone: the nights are no gaps, and a day is as many as it has
            return None
        return unit, _between(times, pd.Timedelta(seconds=THROUGH_THE_DAY[unit][0]))
    days = pd.Series(times.dt.normalize().unique())
    if len(days) < 8:
        return None
    gap = days.diff().dt.days.dropna()
    unit = next((u for u, (low, high, _, _) in SPACING.items() if low <= gap.median() <= high), None)
    if unit is None:
        return None
    if unit in ("week", "fortnight"):              # one date a week, whichever day it falls on
        return unit, _between(days, pd.Timedelta(days=SPACING[unit][0]))
    have = days.dt.to_period(SPACING[unit][3])
    whole = pd.period_range(have.iloc[0], have.iloc[-1], freq=SPACING[unit][3])
    if unit == "day":                                           # a working week leaves out its weekends
        whole = whole[whole.weekday.isin(open_on(days))]
    ends = days.dt.is_month_end.all()
    into = days - have.dt.start_time                             # how far into its period a date falls: nothing for the 1st
    usual = into.mode().iloc[0]
    return unit, [p.end_time.normalize() if ends else min(p.start_time + usual, p.end_time.normalize()) for p in whole.difference(pd.PeriodIndex(have))]


def _between(times: pd.Series, step: pd.Timedelta) -> list[pd.Timestamp]:
    """The times a step apart that fall in the gaps between these."""
    return [a + step * k for a, b in zip(times, times[1:]) for k in range(1, round((b - a) / step))]


def unevenly_apart(when: pd.Series) -> str | None:
    """What to say of readings that keep no step, or of numbers such as years
    where a few are left out. None where they are as far apart as one another."""
    dated = pd.api.types.is_datetime64_any_dtype(when)
    if not dated and not pd.api.types.is_numeric_dtype(when):
        return None
    at = pd.Series(when.dropna().unique()).sort_values(ignore_index=True)
    apart = at.diff().dropna().dt.total_seconds() / 86400 if dated else at.astype("float64").diff().dropna()
    if len(apart) < 8:
        return None
    usual, near, far = apart.quantile([0.5, 0.1, 0.9])
    if far >= 3 * near:
        unit, size = ("days", 1) if usual >= 1 else ("hours", 1 / 24) if usual >= 1 / 24 else ("minutes", 1 / 1440)
        said = lambda x: (n := f"{x / size:,.0f}" if x >= size else f"{x / size:.1g}") + f" {unit.removesuffix('s') if n == '1' else unit}"
        span = f": a tenth of them came within {said(near)} of the last, and a tenth after {said(far)} or more" if dated else ""
        return (f"The readings are not evenly apart{span}. Each is taken as one step after the last, so a long gap counts as a short one."
                + (" For one figure a week or a month, make groups of the dates and aggregate, both under Data." if dated else ""))
    times = apart / usual
    if not dated and (n := int((times.round() - 1).clip(lower=0).sum())) and (times - times.round()).abs().max() < 0.01:
        return f"{n:,} step{'s' if n != 1 else ''} between the first and the last {'have' if n != 1 else 'has'} no figure in the file. Those either side of a gap are taken as next to one another, so a season may slip."
    return None


def gaps_in_time(res, ctx, slots, evenly: bool = True) -> None:
    """Say so when periods are left out: the ones either side are read as
    next to one another, and every season after them slips."""
    for name in slots["time"]:
        when = ctx.frame([name, slots["series"][0]])[name]
        found = left_out(when)
        if evenly and not found and (said := unevenly_apart(when)):
            res.notice(said, "warn")
        if found and found[1]:
            unit, n = found[0], len(found[1])
            if unit in THROUGH_THE_DAY:
                res.notice(f"{n:,} reading{'s' if n != 1 else ''} between the first and the last {'are' if n != 1 else 'is'} missing: there is one for each {unit} otherwise. Those either side of a gap are taken as next to one another, so a season may slip. Fill in the periods a series leaves out, under Data, makes a copy without gaps.", "warn")
                continue
            res.notice(f"{n:,} {unit}{'s' if n != 1 else ''} between the first and the last {'have' if n != 1 else 'has'} no figure in the file. The {unit}s either side of a gap are taken as next to one another, so a season may slip. "
                       "Fill in the periods a series leaves out, under Data, makes a copy without gaps.", "warn")


PERIODS = ("%Y-%m-%d", "%Y-%m-%d %H:%M", "%b %Y", "%b-%y", "%b-%Y", "%b %y", "%B %Y", "%Y-%m", "%m/%Y", "%d/%m/%Y")
# 2024 Q1, Q1 2024, Q1 24 and Q1 2024/25, a quarter of a year that starts in April or September. The calendar serves to count them, whatever month they start in.
_Y = r"\d{4}|\d{2}"
QUARTER = re.compile(rf"^(?:(?P<y>{_Y})(?P<g>[/-](?:{_Y}))?(?P<a>\D*q)(?P<q>[1-4])|(?P<b>q)(?P<r>[1-4])(?P<c>[^\d]+)(?P<z>{_Y})(?P<f>[/-](?:{_Y}))?)$", re.I)


def usual_step(dates: pd.Series):
    """How far apart most of these dates are: months by the calendar, working
    days over the weekend, or a stretch of time. None where they keep no step."""
    def most(steps):
        usual = steps.mode()
        return usual.iloc[0] if len(usual) and (steps == usual.iloc[0]).mean() >= 0.8 else None

    months = most((dates.dt.year * 12 + dates.dt.month).diff().dropna())
    if months and dates.dt.is_month_end.all():
        return pd.offsets.MonthEnd(int(months))
    if months and dates.dt.day.nunique() == 1:
        return pd.DateOffset(months=int(months))
    apart = dates.diff().dropna()
    if len(week := open_on(dates)) < 7 and (apart == pd.Timedelta(days=1)).mean() > 0.6:
        return pd.offsets.CustomBusinessDay(weekmask=[int(day in week) for day in range(7)])
    return most(apart)


def written(labels) -> tuple[pd.Series, Callable[[pd.Timestamp], str]] | None:
    """The dates that labels such as 2024-03-01, Mar 2024 and 2024 Q1 stand
    for, and how to write another the same way. None where they are not dates."""
    labels = pd.Series(labels).reset_index(drop=True)
    for said in PERIODS:
        try:
            return pd.to_datetime(labels, format=said), lambda d, said=said: d.strftime(said)
        except (ValueError, TypeError):
            continue
    found = [QUARTER.match(str(x)) for x in labels]
    if not found or not all(found):
        return None
    dates = pd.Series([pd.Timestamp(whole_year(q["y"] or q["z"]), 3 * int(q["q"] or q["r"]) - 2, 1) for q in found])
    q = found[-1]
    as_there = lambda year, like: str(year)[-len(like):]
    of = lambda d: as_there(d.year, q["y"] or q["z"]) + (f"{over[0]}{as_there(d.year + 1, over[1:])}" if (over := q["g"] or q["f"]) else "")
    return dates, lambda d: f"{of(d)}{q['a']}{d.quarter}" if q["y"] else f"{q['b']}{d.quarter}{q['c']}{of(d)}"


def next_readings(dates: pd.Series, h: int) -> list[pd.Timestamp] | None:
    """The next h readings where a day has the same few each time: after the
    last of a day comes the first of the next, and a closed day is skipped."""
    many = a_day(dates)
    if many == 2:                       # at the usual minute of the morning, and of the evening
        since = (dates - dates.dt.normalize()).dt.total_seconds() / 60
        at = sorted(pd.Timedelta(minutes=5 * round(float(since[dates.dt.hour.ge(12) == late].median()) / 5)) for late in (False, True))
        days = pd.date_range(dates.iloc[-1].normalize(), periods=h + 1)
        return [day + x for day in days for x in at if day > dates.iloc[-1].normalize() or x.total_seconds() >= 43200 > (dates.iloc[-1] - day).total_seconds()][:h]
    if not many or many >= 24 and (dates.diff().dropna().mode().iloc[0] * many) >= pd.Timedelta(days=1):
        return None                     # round the clock: a plain step says it
    at = sorted((dates - dates.dt.normalize()).value_counts().index[:many])
    open_on = set(dates.dt.day_of_week) if dates.dt.normalize().nunique() >= 14 else set(range(7))
    out, day = [], dates.iloc[-1].normalize()
    while len(out) < h:
        out += [day + x for x in at if day + x > dates.iloc[-1] and day.weekday() in open_on]
        day += pd.Timedelta(days=1)
    return out[:h]


def as_days(labels: list[str]) -> list[str]:
    """Dates in a table as they are said, and with the day of the week where
    they are a day or so apart: Saturday 5 December 2026."""
    try:
        days = pd.to_datetime(pd.Series(labels), format="%Y-%m-%d")
    except (ValueError, TypeError):
        return [date_in_words(x) for x in labels]
    by_day = days.diff().max() <= pd.Timedelta(days=4)
    return [f"{day:%A} {date_in_words(x)}" if by_day else date_in_words(x) for x, day in zip(labels, days)]


def future_labels(labels: list[str], h: int) -> list[str]:
    """What the periods after these are called, written as these are."""
    if read := written(labels):
        dates, write = read
        try:
            freq = pd.infer_freq(dates)
        except (ValueError, TypeError):
            freq = None
        if freq:
            return [write(d) for d in pd.date_range(dates.iloc[-1], periods=h + 1, freq=freq)[1:]]
        if ahead := next_readings(dates, h):
            return [write(d) for d in ahead]
        # A few periods with no row do not hide what the rest are apart.
        if step := usual_step(dates):
            return [write(dates.iloc[-1] + step * (i + 1)) for i in range(h)]
        return [f"+{i + 1}" for i in range(h)]
    try:
        at = [float(x) for x in labels]
        step = float(np.median(np.diff(at)))                      # the last gap is not what most are, where a night had cloud
        return [f"{round(at[-1] + step * (i + 1), 4):.12g}" for i in range(h)]
    except ValueError:
        return [f"+{i + 1}" for i in range(h)]


def in_season(labels: list[str], at: int, period: int) -> str:
    """When in a season a position comes: in March, or at the 3rd of every 12 periods."""
    read = written(labels)
    dates = read[0] if read else None
    word = {12: "%B", 7: "%A", 6: "%A", 5: "%A"}.get(period) or ("%H:%M" if read and period in (24, a_day(dates)) else None)
    if read and word:
        same = dates[at::period].dt.strftime(word).value_counts(normalize=True)      # a gap or two moves some of them on
        if same.iloc[0] >= 0.8 and dates[:period].dt.strftime(word).nunique() == period:         # not where every one is a January
            return f"{ {'%A': 'on a', '%H:%M': 'at'}.get(word, 'in')} {same.index[0]}"
    if read and period == 2 and night_and_morning(dates):
        return "in the morning" if dates[at].hour < 12 else "in the evening"
    quarters = [QUARTER.match(x) for x in labels[:4]] if period == 4 else []
    if quarters and all(quarters) and len({q["q"] or q["r"] for q in quarters}) == 4:
        q = quarters[at]
        return f"in quarter {q['q'] or q['r']}"
    nth = f"{at + 1}{'th' if at + 1 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get((at + 1) % 10, 'th')}"
    return f"at the {nth} of every {period} periods"


def ahead_in_step(mean, lo):
    """What writes a forecast and its interval, by how wide that is at first."""
    return in_step([float(mean[0] - lo[0]) / 1.96], [float(v) for v in mean])


_MAY_BE_BELOW = re.compile(r"\b(profits?|loss(es)?|balance|net|change[sd]?|growth|gain(ed|s)?|difference|gap|margin|surplus|deficit|temp(erature)?s?|min|max|low|high|anomaly|returns?|index|deviation|z)\b|°|\+/-", re.I)


def within_reason(ctx, name: str, y: np.ndarray, *made) -> tuple[list[str], list[np.ndarray]]:
    """Forecasts and their limits kept to what the figures can be: no fewer
    than no falls, and no more than 100%. (What to say of it, and the figures.)"""
    said = f"{name} {ctx.label(name)}".replace("_", " ")
    low = 0.0 if y.min() >= 0 and not _MAY_BE_BELOW.search(said) else -np.inf
    high = 100.0 if low == 0 and re.search(r"%|per ?cent|\bpct\b", said, re.I) and 1 < y.max() <= 100 else np.inf
    if low == 0 and high == np.inf and (m := re.search(r"\(stars\)|\bout of (\d{1,3})\b|\b([01]) ?(?:to|-|–) ?(\d{1,2})\b", said, re.I)):          # nobody gives six stars out of five
        most, least = float(m[1] or m[3] or 5), 1.0 if m[2] == "1" or not (m[1] or m[3]) and y.min() >= 1 else 0.0
        if y.max() <= most and y.min() >= least:
            low, high = least, most
    cut = [f"at {x:g}" for x, over in ((low, any((m < low).any() for m in made)), (high, any((m > high).any() for m in made))) if over]
    return [f"Cut off {' and '.join(cut)}, as {ctx.short(name, 40)} does not go {'beyond those' if len(cut) > 1 else 'below that' if cut == [f'at {low:g}'] else 'above that'}."] if cut else [], [np.clip(m, low, high) for m in made]


def when(ctx, slots, label: str) -> str:
    """A period in a sentence: "period 61", and "2027" as it is where the time is a year."""
    if label[:1] == "+":            # dates with no even step between them, so none can be named
        return "the next period" if label == "+1" else f"{label[1:]} periods on"
    if not label.isdigit() or slots["time"] and len(label) > 3:
        return date_in_words(label)
    return f"{ctx.short(slots['time'][0], 30) if slots['time'] else 'period'} {label}"


def next_plain(ctx, slots, labels, mean, lo, hi, y) -> str:
    """A forecast in everyday words (#275): the next period, the last one, and
    what it rests on. Visitors are whole, and nobody expects 155.72 of them."""
    what, labels = ctx.short(slots["series"][0], 40), [when(ctx, slots, x) for x in labels]
    fig = (lambda v: fmt_num(v, 0)) if np.all(y == np.round(y)) and mean[0] - lo[0] >= 5 else ahead_in_step(mean, lo)
    what, fig = as_said(what, fig)
    say = lambda i: f"{fig(float(mean[i]))} for {labels[i]}, and most likely between {fig(float(lo[i]))} and {fig(float(hi[i]))}"
    first, last = ([fig(float(x[i])) for x in (mean, lo, hi)] for i in (0, -1))
    if len(labels) > 1 and first == last and not labels[-1].endswith("periods on"):            # a level forecast is told once
        return f"If things go on as they have, {what} comes to about {first[0]} each time from {labels[0]} to {labels[-1]}, and most likely between {first[1]} and {first[2]}."
    return (f"If things go on as they have, {what} comes to about {say(0)}." + (f" {labels[-1] if labels[-1].endswith('periods on') else f'By {labels[-1]}'} it comes to about {fig(float(mean[-1]))}, between {fig(float(lo[-1]))} and {fig(float(hi[-1]))}." if len(mean) > 1 else ""))


def accuracy(y: np.ndarray, fitted: np.ndarray) -> dict:
    ok = ~np.isnan(fitted)
    e = y[ok] - fitted[ok]
    out = {"rmse": float(np.sqrt(np.mean(e ** 2))), "mae": float(np.mean(np.abs(e)))}
    if np.min(np.abs(y[ok])) > 0.05 * np.median(np.abs(y[ok])):         # 0.1 of a degree in a week of tens makes a typical error of 400%
        out["mape"] = float(np.mean(np.abs(e / y[ok])) * 100)
    return out


def by_lag(y: np.ndarray, lags: int) -> np.ndarray:
    """The autocorrelation at each lag from 0, one sum for each. statsmodels
    works out every lag there is and keeps these, which is the square of the
    length: half a minute for half a million readings."""
    r = y - y.mean()
    den = float(np.sum(r * r))
    return np.array([1.0] + [float(np.sum(r[k:] * r[:-k])) / den for k in range(1, lags + 1)])


def ljung_box(resid: np.ndarray, lags: int, fitted_params: int = 0) -> tuple[float, int, float]:
    n = len(resid)
    r = resid - resid.mean()
    den = float(r @ r)
    q = n * (n + 2) * sum((float(r[k:] @ r[:-k]) / den) ** 2 / (n - k) for k in range(1, lags + 1))
    dfree = max(lags - fitted_params, 1)
    return float(q), dfree, float(stats.chi2.sf(q, dfree))


def forecast_chart(title, labels, y, fitted, flabels, mean, lo, hi, y_label, lo80=None, hi80=None, last=""):
    """Observed, fitted and forecast values, which say the last forecast
    as their headline (chart description, version 2). Given 80% limits too,
    the forecast is a fan: the 80% interval shaded darker inside the 95%."""
    n, h, fig = len(y), len(mean), ahead_in_step(mean, lo)
    kept = to_draw(n, [y, fitted], h)
    pad_h, pad_n = [None] * h, [None] * n
    join = pad_n[:-1] + [float(y[-1])]
    fc = {"name": "Forecast", "values": join + [float(v) for v in mean], "lo": join + [float(v) for v in lo], "hi": join + [float(v) for v in hi]}
    if lo80 is not None and hi80 is not None:
        fc |= {"lo2": join + [float(v) for v in lo80], "hi2": join + [float(v) for v in hi80], "bands": ["95% interval", "80% interval"]}
    series = [{"name": "Observed", "values": [float(v) for v in y] + pad_h}, {"name": "Fitted", "values": [None if v != v else float(v) for v in fitted] + pad_h, "dashed": True}, fc]
    x = labels + flabels
    if kept is not None:
        x, series = [x[i] for i in kept], [{k: [v[i] for i in kept] if k in ("values", "lo", "hi", "lo2", "hi2") else v for k, v in s.items()} for s in series]
    return told(line_chart(title, x, series, y_label=y_label),
                f"The forecast for {last or date_in_words(flabels[-1])} is {fig(float(mean[-1]))} (95% interval {fig(float(lo[-1]))} to {fig(float(hi[-1]))})",
                f"{y_label} over the {fmt_n(n)} observed periods, with the model's fitted values dashed, then a forecast for the next {h} "
                + ("as a fan: its 80% interval shaded darker inside its 95% interval." if lo80 is not None else "with its 95% interval shaded.") + drawn_so(n, kept),
                n=n, n_label="periods")


@procedure(
    "autocorrelation", "series", "Autocorrelations", "Is each value related to the ones before it?",
    slots=[SERIES, TIME],
    options=[Opt("lags", "Number of lags", "number", 16, min=1, max=200), Opt("difference", "Difference the series first (take out a trend)", "check", False)],
    weights="ignored",
)
def autocorrelation(ctx, slots, o):
    from statsmodels.tsa.stattools import pacf

    name, y, labels = ordered(ctx, slots)
    res = Result("Autocorrelations")
    file_order(res, ctx, slots)
    if o["difference"]:
        y = np.diff(y)
    n = len(y)
    lags = int(min(o["lags"], n // 2 - 1))
    if lags < 1 or np.ptp(y) == 0:
        raise Problem("The series is too short or does not vary.")
    a = by_lag(y, lags)
    qs = n * (n + 2) * np.cumsum(a[1:] ** 2 / (n - np.arange(1, lags + 1)))
    pa = pacf(y, nlags=lags, method="ywm")
    rows = []
    for k in range(1, lags + 1):
        q = float(qs[k - 1])
        rows.append({"lag": k, "acf": float(a[k]), "pacf": float(pa[k]), "q": q, "p": float(stats.chi2.sf(q, k))})
    bound = 1.959964 / math.sqrt(n)
    res.table(f"{ctx.label(name)}" + (" (differenced)" if o["difference"] else ""), [col("lag", "Lag", "int"), col("acf", "Autocorrelation", "num3"), col("pacf", "Partial autocorrelation", "num3"), col("q", "Ljung-Box Q"), col("p", "p", "p")], rows,
              [f"{n:,} periods. A value beyond ±{bound:.3f} differs from zero at the 5% level.", "Ljung-Box asks whether the autocorrelations up to that lag are all zero."])
    big = [r["lag"] for r in rows if abs(r["acf"]) > bound]
    near = float(a[1])
    what, high, again, low = ("rise", f"A large rise in {ctx.short(name, 40)}", "another", "a fall") if o["difference"] else ("value", f"A high value of {ctx.short(name, 40)}", "another high one", "a low one")
    far = max(rows, key=lambda r: abs(r["acf"]))           # among many lags one stands out by chance, so it has to stand out by more
    clear = abs(far["acf"]) > stats.norm.ppf(1 - 0.025 / lags) / math.sqrt(n)
    res.plain(f"{high} tends to be followed by {again if near > 0 else low}: each {'change' if o['difference'] else what} says something about the next." if abs(near) > bound else
              f"{high} tends to come with {again if far['acf'] > 0 else low} {far['lag']} periods later, and says little about the next one." if clear else
              f"One {what} of {ctx.short(name, 40)} says little about the next." if what == "value" else f"One change in {ctx.short(name, 40)} says little about the next.")
    res.sentence(f"The series {'was' if significant(rows[-1]['p']) else 'was not significantly'} autocorrelated over {lags} lags (Ljung-Box Q = {fmt_num(rows[-1]['q'])}, {fmt_p(rows[-1]['p'])})." + (f" Lags beyond the bounds: {', '.join(str(b) for b in big[:12])}." if big else ""))
    for key, title in (("acf", "Autocorrelations"), ("pacf", "Partial autocorrelations")):
        beyond = [r["lag"] for r in rows if abs(r[key]) > bound]
        res.chart(told(bar_chart(title, [str(r["lag"]) for r in rows], [{"name": title, "values": [r[key] for r in rows]}], x_label="Lag", decimals=2, studio=False) | {"bounds": [-bound, bound], "bounds_name": "95% bounds for no autocorrelation"},
                       (f"{title} stood out at lag{'s' if len(beyond) > 1 else ''} " + ", ".join(str(b) for b in beyond[:8]) + (" and more" if len(beyond) > 8 else "")) if beyond else f"No {title.lower()} stood out from zero",
                       f"The {title.lower()[:-1]} of {ctx.short(name, 40)}" + (" (differenced)" if o["difference"] else "") + f" at each lag from 1 to {lags}. Bars beyond the lines at ±{bound:.3f} differ from zero at the 5% level.",
                       n=n, n_label="periods"))
    res.code = ctx.code_intro([name] + slots["time"]) + f"from statsmodels.tsa.stattools import acf, pacf\ny = {in_order(slots)}{'.diff().dropna()' if o['difference'] else ''}\nprint(acf(y, nlags={lags}))\nprint(pacf(y, nlags={lags}, method='ywm'))\n"
    return res


@procedure(
    "decomposition", "series", "Seasonal decomposition", "What are the trend and the seasonal pattern in a series?",
    slots=[SERIES, TIME],
    options=[PERIOD, Opt("model", "Season", "select", "additive", (("additive", "Adds to the trend (the same swing every year)"), ("multiplicative", "Multiplies the trend (a bigger swing when the level is higher)")))],
    weights="ignored",
    about="Classical decomposition by moving averages into trend, season and what is left over.",
)
def decomposition(ctx, slots, o):
    from statsmodels.tsa.seasonal import seasonal_decompose

    name, y, labels = ordered(ctx, slots)
    res = Result("Seasonal decomposition")
    period, why = in_a_season(ctx, slots, o)
    if period < 2:
        raise no_season(ctx, slots, o, "Give the number of periods in a season (2 or more).")
    if len(y) < 2 * period:
        raise Problem(f"The series has {len(y)} periods, and this needs at least two full seasons ({2 * period}).")
    if o["model"] == "multiplicative" and np.any(y <= 0):
        raise Problem("A multiplying season needs every value to be above zero.")
    if why:
        res.notice(why)
    file_order(res, ctx, slots)
    d = seasonal_decompose(y, model=o["model"], period=period, two_sided=True)
    seas = d.seasonal[:period]
    names = names_in_season(labels, period)
    res.table("Seasonal pattern", [col("pos", "Position in the season", "text"), col("first", "First such period", "text"), col("effect", "Seasonal effect" if o["model"] == "additive" else "Seasonal factor", "num")],
              [{"pos": names[i], "first": labels[i], "effect": float(seas[i])} for i in range(period)], ["Effects add to the trend." if o["model"] == "additive" else "Factors multiply the trend: 1.10 is 10% above it."])
    ok = ~np.isnan(d.trend)
    var_r, var_s = np.nanvar(d.resid), np.nanvar(d.seasonal[ok] + d.resid[ok]) if o["model"] == "additive" else np.nanvar(np.log(d.seasonal[ok] * d.resid[ok]))
    if o["model"] == "multiplicative":
        var_r = np.nanvar(np.log(d.resid[ok]))
    strength = max(0.0, 1 - var_r / var_s) if var_s > 0 else 0.0
    t_ok = d.trend[ok]
    change = t_ok[-1] - t_ok[0]
    hi, lo = int(np.argmax(seas)), int(np.argmin(seas))
    fig = in_step([float(np.nanstd(y))])
    swing = fig if o["model"] == "additive" else fmt_num
    level = abs(change) < np.nanstd(y - d.trend - d.seasonal if o["model"] == "additive" else y - d.trend * d.seasonal)       # less than one period strays by
    what, say = as_said(ctx.short(name, 40), fig)
    res.plain(f"With the season taken out, {what} " + (f"stayed about level, near {say(float(np.mean(t_ok)))}. " if level else f"went {'up' if change > 0 else 'down'} from {say(t_ok[0])} to {say(t_ok[-1])}. ")
              + (f"It is usually highest {in_season(labels, hi, period)} and lowest {in_season(labels, lo, period)}, and that pattern is strong." if strength > 0.64 else
                 f"It tends to be highest {in_season(labels, hi, period)} and lowest {in_season(labels, lo, period)}, though not every time." if strength > 0.4 else "There is hardly any pattern by season."))
    res.sentence(f"Over the series the trend {'rose' if change > 0 else 'fell'} from {fig(t_ok[0])} to {fig(t_ok[-1])}. The season is {'strong' if strength > 0.64 else 'moderate' if strength > 0.4 else 'weak'} (strength {fmt_num(strength)}): "
                 f"highest {in_season(labels, hi, period)} ({'+' if o['model'] == 'additive' and seas[hi] > 0 else ''}{swing(seas[hi])}) and lowest {in_season(labels, lo, period)} ({swing(seas[lo])}).")
    whole = len(y) <= MOST_SEASONS * period
    kept = to_draw(len(y), [y, d.trend, d.resid] + ([d.seasonal] if whole else []))
    nn = lambda arr: [None if v != v else float(v) for v in (arr if kept is None else np.asarray(arr)[kept])]
    word = "strong" if strength > 0.64 else "moderate" if strength > 0.4 else "weak"
    who = ctx.short(name, 40)
    add = o["model"] == "additive"
    res.chart(told({"kind": "panels", "title": "The series taken apart", "x": [str(v) for v in (labels if kept is None else [labels[i] for i in kept])], "panels": [
                        {"name": "Observed", "y_label": who, "series": [{"name": "Observed", "values": nn(y)}, {"name": "Trend", "values": nn(d.trend), "dashed": True}]},
                        {"name": "Trend", "y_label": who, "series": [{"name": "Trend", "values": nn(d.trend)}]},
                        *([{"name": "Season", "y_label": "Effect" if add else "Factor", "series": [{"name": "Season", "values": nn(d.seasonal)}], "ref": 0.0 if add else 1.0}] if whole else []),
                        {"name": "Left over", "y_label": "Remainder", "series": [{"name": "Remainder", "values": nn(d.resid)}], "ref": 0.0 if add else 1.0}]},
                   f"The trend {'rose' if change > 0 else 'fell'} from {fig(t_ok[0])} to {fig(t_ok[-1])}, with a {word} season highest {in_season(labels, hi, period)} and lowest {in_season(labels, lo, period)}",
                   f"{'Four' if whole else 'Three'} panels sharing one time axis, over {fmt_n(len(y))} periods: {who} with its trend dashed; the trend alone, a moving average over each season of {period}; "
                   + ("" if not whole else f"the seasonal {'effect, added to the trend' if add else 'factor, which multiplies the trend (1.1 is 10% above it)'}, repeating every {period}; ") +
                   "and what is left over, where a pattern would be something the decomposition missed." + drawn_so(len(y), kept), n=len(y), n_label="periods"))
    if not whole:
        named = names_in_season(labels, period)
        res.chart(told(line_chart("One season by itself", named, [{"name": "Season", "values": [float(v) for v in seas]}], y_label="Effect on the trend" if add else "Times the trend"),
                       f"{who} is usually highest {in_season(labels, hi, period)} and lowest {in_season(labels, lo, period)}",
                       f"The seasonal {'effect, added to the trend' if add else 'factor, which multiplies the trend'}, at each of the {period} positions in a season. The {fmt_n(len(y))} periods hold too many seasons to draw them all.", n=len(y), n_label="periods"))
    res.code = ctx.code_intro([name] + slots["time"]) + f"from statsmodels.tsa.seasonal import seasonal_decompose\nd = seasonal_decompose({in_order(slots)}.to_numpy(), model={o['model']!r}, period={period})\nprint(d.seasonal[:{period}])\n"
    return res


def smoothed(y: np.ndarray, spec: dict, x: np.ndarray, h: int) -> np.ndarray:
    """What a smoothing model says of each period, and of the h after them.
    x: the level's weight, the trend's, the season's and the damping, as far
    as the model has them, then the level, trend and season it starts from.
    The sums are statsmodels' own, to the last figure. Weights with an imaginary
    part give their answers one, which is how settled finds a slope."""
    n, m, times = len(y), spec.get("seasonal_periods") or 0, spec.get("seasonal") == "mul"
    kind = complex if np.iscomplexobj(x) else float
    x = [kind(v) for v in x]
    alpha = x.pop(0)
    beta = x.pop(0) if spec["trend"] else 0.0
    gamma = x.pop(0) if m else 0.0
    phi = x.pop(0) if spec.get("damped_trend") else 1.0
    level = x.pop(0)
    trend = x.pop(0) if spec["trend"] else 0.0
    season = x or [1.0 if times else 0.0] * (n + 1)
    said = np.empty(n + h, dtype=kind)
    for i, seen in enumerate(y.tolist()):
        base, s = level + phi * trend, season[i]
        said[i] = base * s if times else base + s
        new = alpha * (seen / s if times else seen - s) + (1 - alpha) * base
        level, trend = new, beta * (new - level) + (1 - beta) * phi * trend
        if m:
            season.append(gamma * (seen / base if times else seen - base) + (1 - gamma) * s)
    far = 0.0
    for j in range(h):
        far += phi ** (j + 1)
        base, s = level + far * trend, season[n + j % m] if m else season[0]
        said[n + j] = base * s if times else base + s
    return said


MOST_SETTLED = 20_000               # periods by the length of a season (4 or more), past which the last of the way takes seconds


def settled(y: np.ndarray, spec: dict, fit) -> np.ndarray:
    """The model statsmodels found, taken the last of the way. Its search
    stops where a step gains next to nothing, and near the best model a long
    way gains next to nothing: moving the data by one in their 16th figure
    moved a forecast in its fifth or sixth, so two computers did not agree on
    the figures shown. From there these steps go by the errors themselves and
    not by their sum, then by where the slope of that sum is nought, and settle to ten figures or more.

    A weight at the end of its range is held there. The trend's weight is a
    share of the level's, and the season's of what the level's leaves, which
    is how statsmodels bounds them. A season and the level it starts from can
    trade any amount without a change to what is said, so that level is kept.

    Its search starts from one place, and on one real series in twenty there was
    a better model elsewhere. So the best few of many weights are tried too."""
    from itertools import product

    from scipy.optimize import least_squares

    p = fit.params
    enough = len(y) * max(spec.get("seasonal_periods") or 0, 4) > MOST_SETTLED
    names = ["alpha"] + ["beta"] * bool(spec["trend"]) + ["gamma"] * bool(spec.get("seasonal")) + ["phi"] * bool(spec.get("damped_trend"))
    at = {n: i for i, n in enumerate(names)}
    alpha = float(p["smoothing_level"])
    weights = {"alpha": alpha, "beta": float(p["smoothing_trend"]) / alpha if alpha > 0 else 0.0, "gamma": float(p["smoothing_seasonal"]) / (1 - alpha) if alpha < 1 else 0.0, "phi": float(p["damping_trend"])}
    x = np.array([weights[n] for n in names] + [float(p["initial_level"])] + [float(p["initial_trend"])] * bool(spec["trend"]) + [float(s) for s in p["initial_seasons"]] * bool(spec.get("seasonal")))
    low, high = np.full(len(x), -np.inf), np.full(len(x), np.inf)
    held = np.zeros(len(x), dtype=bool)
    for n, i in at.items():
        low[i], high[i] = (0.8, 0.995) if n == "phi" else (0.0, 1.0)

    def plain(x):
        x = x.copy()
        if "beta" in at:
            x[at["beta"]] *= x[0]
        if "gamma" in at:
            x[at["gamma"]] *= 1 - x[0]
        return x

    if enough:
        return plain(x)

    def off(full):
        gone = smoothed(y, spec, plain(full), 0) - y
        return gone if np.isfinite(gone).all() else np.full(len(y), 1e6 * np.ptp(y) + 1.0)

    def total(full):
        return float(np.sum(off(full) ** 2))

    tried = []
    for some in product(*({"alpha": (0.05, 0.2, 0.5, 0.9), "beta": (0.02, 0.2, 0.6), "gamma": (0.05, 0.3, 0.8), "phi": (0.85, 0.95)}[n] for n in names)):
        tried.append(np.r_[some, x[len(names):]])
    tried = sorted(tried, key=total)[:3]
    ends = [np.clip(least_squares(off, one, bounds=(low, high), x_scale="jac", max_nfev=30).x, low, high) for one in tried]
    best = min(ends, key=total)
    if total(best) < total(np.clip(x, low, high)) * (1 - 1e-6):
        x = best
        weights = dict(zip(names, x))
    for n, i in at.items():
        end = low[i] if x[i] - low[i] < 1e-6 else high[i] if high[i] - x[i] < 1e-6 else None
        if end is not None:
            x[i], held[i] = end, True
    if "gamma" in at:
        held[len(names)] = True
    for n, end in (("beta", 0.0), ("gamma", 1.0)):          # a share of nothing
        if n in at and x[0] == end:
            x[at[n]], held[at[n]] = 0.0, True

    def errors(some):
        full = x.copy()
        full[~held] = some
        return off(full)

    before = min(float(np.sum((y - fit.fittedvalues) ** 2)), total(x))
    def slopes(some):
        """How each error moves with each number, exactly: a step too small to see, taken in the imaginary direction, has
        nothing to round off. Differences between two sums, as before, were only right to nine figures or so."""
        full = x.astype(complex)
        full[~held] = some
        out = np.empty((len(y), len(some)))
        for j, i in enumerate(np.flatnonzero(~held)):
            full[i] += 1e-30j
            out[:, j] = smoothed(y, spec, plain(full), 0).imag / 1e-30
            full[i] = full[i].real
        return out if np.isfinite(out).all() else np.zeros_like(out)

    end = least_squares(errors, x[~held], bounds=(low[~held], high[~held]), jac=slopes, x_scale="jac", ftol=1e-15, xtol=1e-15, gtol=1e-15, max_nfev=60)
    if not np.isfinite(end.x).all() or 2 * end.cost > before * (1 + 1e-9):
        x[at["alpha"]:len(names)] = [weights[n] for n in names]
        return plain(x)
    x[~held] = lowest(errors, slopes, end.x, low[~held], high[~held])
    return plain(x)


def lowest(errors, slopes, x: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """The last of the way by where the slope is nought (autoregress.bottom), with what is at the end of its range held there."""
    from .. import autoregress

    inside = np.flatnonzero((x - low > 1e-6) & (high - x > 1e-6))

    def among(some):
        full = x.copy()
        full[inside] = some
        return full

    def slope(some):
        full = among(some)
        return slopes(full)[:, inside].T @ errors(full)

    there = among(autoregress.bottom(slope, x[inside]))
    return there if np.all(there >= low) and np.all(there <= high) else x


@procedure(
    "smoothing", "series", "Exponential smoothing", "What will a series do next, going by its level, trend and season?",
    slots=[SERIES, TIME],
    options=[Opt("kind", "Model", "select", "auto", (("auto", "Choose for me (lowest AIC)"), ("simple", "Level only (simple)"), ("holt", "Level and trend (Holt)"), ("damped", "Level and damped trend"), ("hw_add", "Level, trend and adding season (Holt-Winters)"), ("hw_mul", "Level, trend and multiplying season (Holt-Winters)"))),
             PERIOD, Opt("horizon", "Periods to forecast", "number", 12, min=1, max=120)],
    weights="ignored",
)
def smoothing(ctx, slots, o):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    name, y, labels = ordered(ctx, slots)
    res = Result("Exponential smoothing")
    period, why = in_a_season(ctx, slots, o) if o["kind"] in ("auto", "hw_add", "hw_mul") else (0, "")
    h = int(o["horizon"])
    seasonal_ok = period >= 2 and len(y) >= 2 * period + 2
    specs = {"simple": dict(trend=None), "holt": dict(trend="add"), "damped": dict(trend="add", damped_trend=True), "hw_add": dict(trend="add", seasonal="add", seasonal_periods=period), "hw_mul": dict(trend="add", seasonal="mul", seasonal_periods=period)}
    titles = {"simple": "Simple", "holt": "Holt's linear trend", "damped": "Damped trend", "hw_add": "Holt-Winters, adding season", "hw_mul": "Holt-Winters, multiplying season"}
    kinds = [o["kind"]] if o["kind"] != "auto" else ["simple", "holt", "damped"] + (["hw_add"] + (["hw_mul"] if np.all(y > 0) else []) if seasonal_ok else [])
    if o["kind"] in ("hw_add", "hw_mul") and not seasonal_ok:
        raise no_season(ctx, slots, o, f"A seasonal model needs a season of 2 or more periods and at least {2 * max(period, 2) + 2} periods of data.")
    if o["kind"] == "hw_mul" and np.any(y <= 0):
        raise Problem("A multiplying season needs every value to be above zero.")
    fits = {}
    for kind in kinds:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fits[kind] = ExponentialSmoothing(y, initialization_method="estimated", **specs[kind]).fit()
        except Exception:
            continue
    if not fits:
        raise Problem("No smoothing model could be fitted to this series.")
    ends = {k: settled(y, specs[k], f) for k, f in fits.items()}
    # statsmodels' own figure, moved by as much as the last of the way took off the errors.
    least = 1e-30 * max(float(np.sum(y ** 2)), 1e-300)
    left = lambda said: max(float(np.sum((y - said) ** 2)), least)
    aic = {k: float(f.aic + len(y) * math.log(left(smoothed(y, specs[k], ends[k], 0)) / left(f.fittedvalues))) for k, f in fits.items()}
    best = min(fits, key=lambda k: aic[k])
    if why and seasonal_ok:             # with too few periods for a season, none was looked for
        res.notice(why)
    file_order(res, ctx, slots)
    if len(fits) > 1:
        res.table("Models compared", [col("model", "", "text"), col("aic", "AIC"), col("rmse", "RMSE"), col("chosen", "", "text")], [{"model": titles[k], "aic": aic[k], "rmse": accuracy(y, smoothed(y, specs[k], ends[k], 0))["rmse"], "chosen": "Chosen" if k == best else ""} for k, f in fits.items()], ["The lowest AIC is chosen."])
    x = ends[best]
    said = smoothed(y, specs[best], x, h)
    fitted, mean = said[:len(y)], said[len(y):]
    have = ["Level (alpha)"] + ["Trend (beta)"] * bool(specs[best].get("trend")) + ["Season (gamma)"] * bool(specs[best].get("seasonal")) + ["Damping (phi)"] * bool(specs[best].get("damped_trend"))
    prow = [{"what": what, "value": float(v)} for what, v in zip(have, x)]
    acc = accuracy(y, fitted)
    res.table(f"Model: {titles[best]}", [col("what", "Smoothing weight", "text"), col("value", "Value", "num4")], prow, ["A weight near 1 follows the latest values closely; near 0, it changes slowly.", f"RMSE = {acc['rmse']:.4g}; mean absolute error = {acc['mae']:.4g}" + (f"; mean absolute percentage error = {acc['mape']:.1f}%." if "mape" in acc else ".")])
    # The spread of the errors, allowing for the weights and for where the level, trend and season start (R's ets).
    given = len(x) - bool(specs[best].get("seasonal"))
    sigma = math.sqrt(float(np.sum((y - fitted) ** 2)) / max(len(y) - given, 1))
    # What one more in the last value adds to each forecast is what every error on the way adds to those after it.
    nudge = 1e-3 * (float(np.std(y)) or 1.0)
    later = (smoothed(np.r_[y[:-1], y[-1] + nudge], specs[best], x, h)[len(y):] - mean) / nudge
    grow = np.sqrt(1 + np.r_[0.0, np.cumsum(later[:-1] ** 2)])
    cut, (mean, lo, hi, lo80, hi80) = within_reason(ctx, name, y, mean, *(mean + z * sigma * grow for z in (-1.959964, 1.959964, -1.281552, 1.281552)))
    fl = future_labels(labels, h)
    called = as_days(fl)
    res.table("Forecast", [col("period", "Period", "text"), col("mean", "Forecast"), col("lo", "95% interval from"), col("hi", "to")], [{"period": called[i], "mean": float(mean[i]), "lo": float(lo[i]), "hi": float(hi[i])} for i in range(h)],
              ["The intervals allow for how the level, trend and season may move from here on, but take the weights above as if they were known. After a short series the truth can fall outside them more often than one time in 20.", *cut])
    res.plain(next_plain(ctx, slots, fl, mean, lo, hi, y))
    fig = ahead_in_step(mean, lo)
    res.sentence(f"Exponential smoothing ({titles[best]}) fitted {ctx.short(name, 40)} with a typical error of {fig(acc['rmse'])}" + (f" ({acc['mape']:.1f}%)" if "mape" in acc else "") + f". The forecast for {when(ctx, slots, fl[-1])} is {fig(float(mean[-1]))} (95% interval {fig(float(lo[-1]))} to {fig(float(hi[-1]))}).")
    res.chart(forecast_chart("Observed, fitted and forecast", labels, y, fitted, fl, mean, lo, hi, ctx.short(name, 40),
                             lo80, hi80, when(ctx, slots, fl[-1])))
    args = ", ".join(f"{k}={v!r}" for k, v in specs[best].items() if v is not None)
    res.code = ctx.code_intro([name] + slots["time"]) + f"from statsmodels.tsa.holtwinters import ExponentialSmoothing\ny = {in_order(slots)}.to_numpy()\nfit = ExponentialSmoothing(y, initialization_method='estimated'{', ' + args if args else ''}).fit()\nprint(fit.params)\nprint(fit.forecast({h}))\n"
    return res


def differences(res, name: str, r, order, seas, y, patterned: bool) -> None:
    """Say so when the model itself asks for one difference more, or shows
    one was too many, with a button that does it. patterned: its errors
    still show a pattern."""
    along = float(np.corrcoef(np.arange(len(y)), y)[0, 1]) if np.ptp(y) > 0 else 0.0
    if order[1] == 0 and r.n * (1 - r.near_one("ar")) < 3:
        res.notice(f"{name} wanders, with no average it clearly comes back to{', so the constant above says little and the forecasts lean on it' if not seas[1] else ''}. A model of the change from each period to the next (one difference) suits it better.", "warn")
        res.then("Take one difference", options={"d": 1})
    elif order[1] == 0 and not seas[1] and patterned and abs(along) > 0.6:
        res.notice(f"{name} goes {'up' if along > 0 else 'down'} over these periods, and this model takes it to have one average that it comes back to, so its forecasts turn back too. A model of the change from each period to the next (one difference) suits it better.", "warn")
        res.then("Take one difference", options={"d": 1})
    elif seas[1] == 0 and r.near_one("ar.S") > 0.99:
        res.notice(f"The season in {name} repeats almost exactly, so a model of the change from the same period a season before (one seasonal difference) suits it better.", "warn")
        res.then("Take one seasonal difference", options={"sd": 1})
    elif order[1] and r.near_one("ma") > 1 - 1e-4:
        res.notice(f"The moving-average part undoes a difference, which says that {name} was differenced once too often. One difference fewer suits it better.", "warn")
        res.then("Take one difference fewer", options={"d": order[1] - 1})
    elif seas[1] and r.near_one("ma.S") > 1 - 1e-4:
        res.notice(f"The seasonal moving-average part undoes a seasonal difference: the season in {name} is the same every time, and one seasonal difference fewer may do.")


@procedure(
    "arima", "series", "ARIMA", "What will a series do next, going by how each value depends on the ones before?",
    slots=[SERIES, TIME],
    options=[Opt("p", "Autoregressive terms (p)", "number", 1, min=0, max=10), Opt("d", "Differences (d)", "number", 0, min=0, max=3), Opt("q", "Moving-average terms (q)", "number", 0, min=0, max=10),
             Opt("sp", "Seasonal autoregressive terms (P)", "number", 0, min=0, max=4), Opt("sd", "Seasonal differences (D)", "number", 0, min=0, max=2), Opt("sq", "Seasonal moving-average terms (Q)", "number", 0, min=0, max=4), PERIOD,
             Opt("horizon", "Periods to forecast", "number", 12, min=1, max=120)],
    weights="ignored",
    about="An ARIMA(p, d, q) model, with a seasonal part if you ask, fitted by maximum likelihood, with forecasts and their intervals.",
)
def arima(ctx, slots, o):
    from .. import autoregress

    name, y, labels = ordered(ctx, slots)
    order = (int(o["p"]), int(o["d"]), int(o["q"]))
    seas = (int(o["sp"]), int(o["sd"]), int(o["sq"]))
    res = Result("ARIMA")
    seasonal, h = any(seas), int(o["horizon"])
    period, why = in_a_season(ctx, slots, o) if seasonal else (0, "")
    if seasonal and period < 2:
        raise no_season(ctx, slots, o, "A seasonal part needs the number of periods in a season (2 or more).")
    if sum(order) + sum(seas) == 0:
        raise Problem("Ask for at least one term.")
    need = order[0] + order[1] + order[2] + (sum(seas) * period if seasonal else 0) + 8
    if len(y) < need:
        raise Problem(f"The series has {len(y)} periods, too few for this model (it needs about {need}).")
    if seasonal and seas[1] * period + max(seas[0], seas[2]) * period > LONGEST_SEASONS:
        raise Problem(f"A season of {period} periods is too long for a seasonal ARIMA model, which would take many minutes and most of the computer's memory. Add the series up to weeks or months first (Data, Change, Summarise by group into a new file), or use Exponential smoothing.")
    if why:
        res.notice(why)
    file_order(res, ctx, slots)
    flat = order[1] + seas[1] == 0
    try:
        r = autoregress.fit(y, order, seas, period if seasonal else 0)
    except autoregress.Settled:
        raise Problem(f"{ctx.short(name)} is the same in every period, so there is nothing to forecast." if flat else
                      f"Once the difference is taken, {ctx.short(name)} is the same in every period: it goes up or down by a fixed amount, and there is nothing left for a model to explain.")
    except (ArithmeticError, ValueError, np.linalg.LinAlgError):
        raise Problem("This model could not be fitted to the series. Try fewer terms, or one more difference.")
    names = r.names
    nice = {"const": "Constant (mean)", "sigma2": "Error variance"}
    rows = []
    for j, nm in enumerate(names):
        label = nice.get(nm) or nm.replace("ar.S.L", "Seasonal AR, lag ").replace("ma.S.L", "Seasonal MA, lag ").replace("ar.L", "AR, lag ").replace("ma.L", "MA, lag ")
        est, se = float(r.params[j]), float(r.se[j])
        z = est / se if se > 0 else float("nan")
        rows.append({"term": label, "b": est, "se": se if se == se else None, "stat": z if nm != "sigma2" and z == z else None, "p": float(2 * stats.norm.sf(abs(z))) if nm != "sigma2" and z == z else None})
    title = f"ARIMA({order[0]}, {order[1]}, {order[2]})" + (f"({seas[0]}, {seas[1]}, {seas[2]})[{period}]" if seasonal else "")
    resid = (y - r.fitted)[order[1] + seas[1] * period:]
    lags = int(min(max(10, 2 * period if seasonal else 10), len(resid) // 2 - 1))
    q, dfree, pq = ljung_box(resid, lags, order[0] + order[2] + seas[0] + seas[2])
    fitted = r.fitted
    fitted[: order[1] + seas[1] * period] = np.nan
    acc = accuracy(y, fitted)
    res.table(title, [col("term", "", "text"), col("b", "Estimate", "num4"), col("se", "Std. error", "num4"), col("stat", "z"), col("p", "p", "p")], rows, [f"{len(y):,} periods. Log likelihood = {float(r.llf):.3f}; AIC = {float(r.aic):.3f}; BIC = {float(r.bic):.3f}.", f"RMSE = {acc['rmse']:.4g}" + (f"; mean absolute percentage error = {acc['mape']:.1f}%." if "mape" in acc else ".")])
    res.table("Are the errors random?", [col("q", "Ljung-Box Q"), col("df", "df", "int"), col("p", "p", "p")], [{"q": q, "df": dfree, "p": pq}], [f"Over {lags} lags. " + ("The errors still show a pattern (p < .05): the model is missing something." if pq < 0.05 else "No pattern is left in the errors, as a good model should leave.")])
    mean, off = r.ahead(h)
    cut, (mean, lo, hi, lo80, hi80) = within_reason(ctx, name, y, mean, *(mean + z * off for z in (-1.959964, 1.959964, -1.281552, 1.281552)))
    fl = future_labels(labels, h)
    called = as_days(fl)
    res.table("Forecast", [col("period", "Period", "text"), col("mean", "Forecast"), col("lo", "95% interval from"), col("hi", "to")], [{"period": called[i], "mean": float(mean[i]), "lo": float(lo[i]), "hi": float(hi[i])} for i in range(h)], cut)
    res.plain(next_plain(ctx, slots, fl, mean, lo, hi, y))
    fig = ahead_in_step(mean, lo)
    res.sentence(f"{title} fitted {ctx.short(name, 40)} with a typical error of {fig(acc['rmse'])}; its errors {'still show a pattern' if pq < 0.05 else 'look random'} (Ljung-Box {fmt_p(pq)}). The forecast for {when(ctx, slots, fl[-1])} is {fig(float(mean[-1]))} (95% interval {fig(float(lo[-1]))} to {fig(float(hi[-1]))}).")
    differences(res, ctx.short(name, 40), r, order, seas, y, pq < 0.05)
    res.chart(forecast_chart("Observed, fitted and forecast", labels, y, fitted, fl, mean, lo, hi, ctx.short(name, 40), lo80, hi80, when(ctx, slots, fl[-1])))
    res.code = ctx.code_intro([name] + slots["time"]) + f"from statsmodels.tsa.arima.model import ARIMA\ny = {in_order(slots)}.to_numpy()\nfit = ARIMA(y, order={order!r}{', seasonal_order=' + repr(seas + (period,)) if seasonal else ''}).fit()\nprint(fit.summary())\nprint(fit.forecast({h}))\n"
    return res
