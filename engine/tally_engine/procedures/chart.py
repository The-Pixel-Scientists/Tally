"""A chart made directly, with no analysis chosen first: what to show, what
to set it along and what to colour it by. The kind of chart that suits them
is picked unless the person picks one.

It draws and does not test, so it never says that groups differ. Its averages
and percentages, and their intervals, are those that Means, Frequencies and
Crosstabs give."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .. import amounts, survey
from ..datasets import Problem
from ..published import across_two, through_a_day
from ..ratings import of_one_thing, one_after_another
from ..results import Result, as_said, bar_chart, box_chart, col, date_in_words, fmt_n, histogram, in_a_line, in_step, line_chart, listed, rain_chart, scatter_chart, told
from . import WEIGHT_COL as W, Opt, Slot, cut_apart, of_years, procedure
from .compare import _decimals
from .describe import CAT, describe_numbers, logit_ci, proportion_ci, small_base_notice, weights_note
from .periods import cut_short

ANY = ("nominal", "ordinal", "scale")
MOST_PLACES = 40            # along the bottom, for a bar or a point each
MOST_ON_A_LINE = 400        # for a line through one figure each
MOST_COLOURS = 10           # more cannot be told apart
MOST_BOXES = 30
FEW = 12                    # a measure with more values than this along the bottom is a scatter, not groups
SUMMARIES = ("bar", "line")
SPREADS = {"hist": "A histogram", "box": "Box plots", "rain": "Raincloud plots"}


@procedure(
    "chart", "describe", "Chart", "What does this look like as a chart?",
    slots=[Slot("show", "What to show", measures=ANY, types=("number", "text"), max=MOST_COLOURS, hint="A measure, such as income, or a question people answered. Several measures are set side by side, each in a colour of its own"),
           Slot("along", "Along the bottom", measures=ANY, types=("number", "text", "date"), min=0, hint="Groups, dates or another measure"),
           Slot("colour", "In different colours", measures=CAT, types=("number", "text"), min=0, most=MOST_COLOURS, hint="Groups to compare")],
    options=[
        Opt("kind", "Chart", "select", "auto", (("auto", "The one that suits"), ("bar", "Bars"), ("line", "Lines"), ("hist", "Histogram"), ("box", "Box plots"), ("rain", "Raincloud plots"), ("scatter", "Points (scatter)"))),
        Opt("figure", "Bars and lines show", "select", "auto", (("auto", "What suits it"), ("mean", "The average"), ("total", "What it adds up to"), ("percent", "Percentages"), ("count", "Counts")),
            hint="What suits it is the average of a measure, or the percentage giving each answer", show_if={"kind": ["auto", "bar", "line"]}),
        Opt("answer", "Only one answer", "text", "", hint="Left empty, every answer is shown", levels_of="show", show_if={"kind": ["auto", "bar", "line"], "figure": ["auto", "percent"]}),
        Opt("ci", "95% confidence intervals", "check", False, show_if={"kind": ["auto", "bar", "line"], "figure": ["auto", "mean", "percent"]}),
        Opt("table", "Table of the figures as well", "check", False, show_if={"kind": ["auto", "bar", "line"]}),
    ],
    about="Bars, lines, a histogram, box plots or points, from the variables you choose. Tally picks the kind that suits them, and you can pick another.",
)
def chart(ctx, slots, o):
    show, along, colour = (next(iter(slots[k]), None) for k in ("show", "along", "colour"))
    if len(slots["show"]) > 1:
        return _several(ctx, slots["show"], along, colour, o)
    if len({n for n in (show, along, colour) if n}) < sum(1 for n in (show, along, colour) if n):
        raise Problem("The same variable is in two places. Choose another for one of them, or leave it empty.")
    kind, measure = o["kind"], _is_measure(ctx, show)
    if kind == "auto":
        kind = _kind(ctx, show, along, colour, measure, o)
    res = Result("Chart")
    ctx.shared["no_margins"] = True
    if kind == "scatter":
        _points(ctx, res, show, along, colour)
    elif kind in SPREADS:
        _spread(ctx, res, kind, show, along, colour)
    else:
        _summary(ctx, res, kind, show, along, colour, measure, o)
    return res


def _is_measure(ctx, name: str) -> bool:
    var = ctx.var(name)
    return var["type"] == "number" and var["measure"] == "scale"


def _many_numbers(ctx, name: str) -> bool:
    """A measure with too many values to be groups."""
    return _is_measure(ctx, name) and ctx.frame([name])[name].nunique() > FEW


def _kind(ctx, show, along, colour, measure: bool, o) -> str:
    if o["figure"] == "auto" and not o["answer"] and measure:
        if along and _many_numbers(ctx, along):
            return "line" if of_years(ctx.meta, [along]) else "scatter"
        if not along:
            return "box" if colour else "hist"
    return "line" if along and ctx.var(along)["type"] == "date" else "bar"


# ---------------------------------------------------------------- every case

def _need_measure(ctx, name: str, what: str) -> None:
    if ctx.var(name)["type"] != "number":
        raise Problem(f"{ctx.short(name)} is {'a date' if ctx.var(name)['type'] == 'date' else 'text'}, and {what} needs a number.")


def _groups(ctx, df: pd.DataFrame, by: str, most: int, what: str) -> list[tuple]:
    levels = ctx.levels(by, df[by])
    if len(levels) > most:
        raise Problem(f"{ctx.short(by)} has {len(levels)} different values, and this takes up to {most} {what}. Recode it into fewer, or cut a measure into bands, under Data, Change.")
    return list(zip(levels, ctx.level_labels(by, levels)))


def _points(ctx, res, show, along, colour) -> None:
    if not along:
        raise Problem("Points need two measures: add one along the bottom.")
    dated = ctx.var(along)["type"] == "date"
    for name in (show, *([] if dated else [along])):
        _need_measure(ctx, name, "a chart of points")
    df = ctx.frame([show, along, *([colour] if colour else [])], numeric=[show, *([] if dated else [along])])
    if not len(df):
        raise Problem("No case has a value for all of these.")
    groups = _groups(ctx, df, colour, MOST_COLOURS, "colours") if colour else []
    place = {v: i for i, (v, _) in enumerate(groups)}
    across = (df[along] - pd.Timestamp(0)) / pd.Timedelta(days=1) if dated else df[along]
    c = scatter_chart(f"{ctx.short(show)} by {ctx.short(along)}", across, df[show], x_label=ctx.short(along), y_label=ctx.short(show),
                      groups=[place[v] for v in df[colour]] if colour else None, group_names=[l for _, l in groups] or None)
    if dated:
        c["x_days"] = True
    res.chart(told(c, f"{ctx.short(show)} and {ctx.short(along)}" + (f", with {ctx.short(colour)} in colour" if colour else ""),
                   f"A point for each of {fmt_n(len(df))} cases, by {ctx.short(along)} along the bottom and {ctx.short(show)} up the side" + (f", coloured by {ctx.short(colour)}" if colour else "")
                   + "." + (" Each case is one point, whatever its weight." if ctx.weighted else ""), n=len(df)))
    if ctx.weighted:
        res.notice("Each case is one point, whatever its weight.")
    names = [show, along, *([colour] if colour else [])]
    shape = f", c=df[{colour!r}].astype('category').cat.codes, colormap='viridis'" if colour else ""
    res.code = ctx.code_intro(names) + f"df = df.dropna(subset={names!r})\nprint(df[{names!r}])\n" + _to_draw(f"df.plot.scatter({along!r}, {show!r}{shape})")


def _spread(ctx, res, kind, show, along, colour) -> None:
    _need_measure(ctx, show, SPREADS[kind][0].lower() + SPREADS[kind][1:])
    by = [n for n in (along, colour) if n]
    if along and _many_numbers(ctx, along):
        raise Problem(f"{ctx.short(along)} is a measure with many values, and {SPREADS[kind][0].lower() + SPREADS[kind][1:]} set groups side by side. Choose Points, or cut it into bands under Data, Change.")
    df = ctx.frame([show, *by], numeric=[show])
    if not len(df):
        raise Problem("No case has a value for all of these.")
    if colour:
        _groups(ctx, df, colour, MOST_COLOURS, "colours")
    parts = [("All cases", df)] if not by else [(" / ".join(ctx.vlabel(n, k) for n, k in zip(by, key if isinstance(key, tuple) else (key,))), part) for key, part in ctx.parts(df, by)]
    most = 12 if kind == "hist" else MOST_BOXES
    if len(parts) > most:
        raise Problem(f"That would be {len(parts)} groups, and this kind of chart takes up to {most}. Recode them into fewer, or choose bars.")
    groups, title = " and ".join(ctx.short(n) for n in by), ctx.label(show)
    if kind == "hist":
        for label, part in parts:
            h = histogram(ctx.short(show) + (f": {label}" if by else ""), part[show].to_numpy(), x_label=ctx.short(show), weights=ctx.w(part) if ctx.weighted else None, normal=False)
            res.chart(told(h, f"How {ctx.short(show)} is spread" + (f" for “{label}”" if by else ""),
                           f"A histogram of {ctx.short(show)}" + (f" for “{label}”" if by else "") + f", {fmt_n(len(part))} cases, from {float(part[show].min()):,.6g} to {float(part[show].max()):,.6g}.", n=len(part)))
    else:
        if kind == "box":
            c = box_chart(title, [(label, part[show].to_numpy()) for label, part in parts], y_label=ctx.short(show), x_label=groups, words=ctx.words(show))
            what = "each box spans the middle half of the cases, with a line at the median; points beyond the whiskers are unusual values"
        else:
            c = rain_chart(title, [(label, part[show].to_numpy(), ctx.w(part) if ctx.weighted else None) for label, part in parts], x_label=ctx.short(show), y_label=groups)
            what = "a curve for the shape of the spread, a box for the middle half of the cases with a line at the median, and the cases themselves as points"
        res.chart(told(c, f"How {ctx.short(show)} is spread" + (f" in each group of {groups}" if by else ""), f"{SPREADS[kind]} of {ctx.short(show)}" + (f" for each of {len(parts)} groups of {groups}" if by else "") + f": {what}.", n=len(df)))
        if ctx.weighted:
            res.notice(f"The boxes count each case once, whatever its weight{', and the curves use the weights' if kind == 'rain' else ''}. Bars of the average use the weights throughout.")
    if by:
        small_base_notice(res, ctx, by[0], *_bases(ctx, df, by[0]))
    parted = f", by={by!r}" if by else ""
    each = f"df.dropna(subset={by!r}).groupby({by!r})[{show!r}]" if by else f"df[{show!r}]"
    res.code = ctx.code_intro([show, *by]) + f"print({each}.describe())\n" + _to_draw(f"df.{'hist' if kind == 'hist' else 'boxplot'}(column={show!r}{parted})")


# ---------------------------------------------------------------- a figure for each group

def _dated(days: pd.Series, most: int = MOST_PLACES) -> tuple[pd.Series, str]:
    """Dates as the days, months or years they fall in: the finest that
    leaves a line that can be read."""
    for form, words in (("%Y-%m-%d", "day"), ("%Y-%m", "month"), ("%Y", "year")):
        at = days.dt.strftime(form)
        if at.nunique() <= most:
            break
    return at, words


HOURS = (1, 2, 3, 4, 6, 8, 12)


def _by_the_hour(when: pd.Series, each) -> tuple[pd.Series, int] | None:
    """Readings over a few days, such as those of a ward round, by the hour or
    a few hours together: the finest in which most lines have a point at most
    places. None where a day of them is as fine as they go, or they are many."""
    when, each = pd.to_datetime(when), np.zeros(len(when)) if each is None else each
    days = when.dt.normalize().nunique()
    if days > 7:
        return None
    for hours in HOURS:
        at = when.dt.floor(f"{hours}h")
        places = at.nunique()
        if places < 2 * days or places < 3:
            return None
        if places <= MOST_ON_A_LINE and len(pd.DataFrame({"at": at.to_numpy(), "each": np.asarray(each)}).drop_duplicates()) >= 0.8 * places * pd.Series(np.asarray(each)).nunique():
            return at.dt.strftime("%Y-%m-%d %H:%M"), hours
    return None


def _bases(ctx, df: pd.DataFrame, by: str) -> tuple[list, list, list | None]:
    parts = ctx.parts(df, by)
    return [ctx.vlabel(by, k) for k, _ in parts], [len(p) for _, p in parts], [survey.kish_n(ctx.w(p)) for _, p in parts] if ctx.weighted else None


def _places(ctx, df: pd.DataFrame, kind, along, colour, adds: bool = False) -> tuple[list[tuple], str]:
    """The places along the bottom, each with its name, and the day, month or
    hours that dates are put together by. The dates in df become those.
    adds: what is drawn is added up, so a year of days goes by the month."""
    period = ""
    if along and ctx.var(along)["type"] == "date":
        a_day = pd.to_datetime(df[along]).dt.normalize()
        firsts = bool((a_day.dt.day == 1).all())        # a figure for each month is written as the first of it
        gaps = a_day.drop_duplicates().sort_values().diff().dropna()
        regular = len(gaps) > 0 and (firsts or gaps.median().days in (1, 7) and (gaps == gaps.median()).mean() >= 0.8)          # a price each day or each week: every one of them is a point of the line
        apart = regular and not adds and not df.assign(**{along: a_day}).duplicated([along, *([colour] if colour else [])]).any()
        if hourly := kind == "line" and _by_the_hour(df[along], df[colour] if colour else None):
            df[along], period = hourly[0], "hour" if hourly[1] == 1 else f"{hourly[1]} hours"
        else:
            df[along], period = _dated(df[along], MOST_ON_A_LINE if kind == "line" and apart else MOST_PLACES)
        if firsts and period == "day":
            df[along], period = df[along].str[:7], "month"
        places = [(v, v) for v in sorted(df[along].unique())]
    elif along and kind == "line" and _is_measure(ctx, along):
        places = [(v, f"{v:.0f}" if of_years(ctx.meta, [along]) else v) for v in ctx.levels(along, df[along])]         # in proportion, so any number of them can be read
    else:
        places = _groups(ctx, df, along, 24 * 12 if kind == "line" and through_a_day(ctx.var(along)) else MOST_PLACES, "along the bottom") if along else []
    return places, period


def _summary(ctx, res, kind, show, along, colour, measure, o) -> None:
    figure = o["figure"] if o["figure"] != "auto" else "percent" if o["answer"] or not measure else "mean"
    of_numbers = figure in ("mean", "total")
    if of_numbers:
        _need_measure(ctx, show, "an average" if figure == "mean" else "a total")
    counted = [] if of_numbers else ctx.counted_codes([show])
    df = ctx.frame([n for n in (show, along, colour) if n], numeric=[show] if of_numbers else None, codes=counted)
    if not len(df):
        raise Problem("No case has a value for all of these.")
    said = pd.Series([""] * len(df), index=df.index)                    # for one figure over everybody
    when = df[along].copy() if along and ctx.var(along)["type"] == "date" else None
    places, period = _places(ctx, df, kind, along, colour, figure == "total")
    if figure == "total":
        places = _with_none_between(places, period)
    colours = _groups(ctx, df, colour, MOST_COLOURS, "colours") if colour else []
    asked = o["answer"] if figure == "percent" else ""                    # one answer has a share; a count is of every answer
    of_answers = not of_numbers and not asked
    only = _answer(ctx, df, show, asked) if asked else None
    if of_answers and along and colour:
        raise Problem(f"With {ctx.short(along)} along the bottom and {ctx.short(colour)} in colour there is room for one answer. Name it under Only one answer, or take one of the two out.")
    if of_answers:                                                      # each answer has its place: along the bottom, or in a colour of its own
        answers = _groups(ctx, df, show, MOST_COLOURS if along else MOST_PLACES, "answers")
        places, colours = (places, answers) if along else (answers, colours)
        x, z = (along, show) if along else (show, colour)
        base = along or colour
    else:
        if not along and colour:
            places, colours, along, colour = colours, [], colour, None
        x, z, base = along, colour, None
    place = df[x] if x else said
    tone = df[z] if z else said
    places, colours = places or [("", ctx.short(show))], colours or [("", _named(figure, only))]
    w = ctx.w(df) if ctx.weighted else df[W].to_numpy(dtype="float64")

    def cell(p, c) -> dict:
        here = ((place == p) & (tone == c)).to_numpy()
        if of_answers:
            whole = (df[base] == (p if base == along else c)).to_numpy() if base else np.ones(len(df), dtype=bool)
            return _share(ctx, here, w, whole, figure)
        if figure == "total":
            return _added(df[show], w, here)
        if figure == "mean":
            d = describe_numbers(df[show].to_numpy(dtype="float64")[here], ctx.w(df[here]) if ctx.weighted else None)
            return {"v": d.get("mean"), "lo": d.get("ci_lo"), "hi": d.get("ci_hi"), "n": d["n"]}
        return _share(ctx, here & (df[show] == only[0]).to_numpy(), w, here, figure)

    cells = [[cell(p, c) for p, _ in places] for c, _ in colours]
    if figure == "total" and all(r["n"] <= 1 for row in cells for r in row):          # one figure for each: nothing was added to anything
        figure = "mean"
    ci = bool(o["ci"]) and figure not in ("count", "total")
    suffix, decimals = {"mean": ("", 2), "total": ("", _decimals([r["v"] for row in cells for r in row], ctx.label(show)) if figure == "total" else 0), "percent": ("%", 1), "count": ("", 0)}[figure]
    alone = figure == "mean" and all(r["n"] <= 1 for row in cells for r in row)         # a figure for each place each year is that figure, and no average
    up = ctx.short(show, 40) if alone else _named(figure, only, bool(counted))
    title = ctx.short(show) if alone else f"{up}: {ctx.short(show)}"
    headline = ctx.short(show) + (f" by {ctx.short(along)}" if along else "") + (f"{' and' if along else ' by'} {ctx.short(colour)}" if colour else "")
    across = (ctx.short(along) + (f" ({period})" if period and period != "day" and period not in ctx.short(along).casefold() else "")) if along else ctx.short(show) if of_answers else ""
    if alone and not colour:
        colours = [(c, ctx.short(show, 40)) for c, _ in colours]
    series = [{"name": str(label), "values": [r["v"] for r in row]} for (_, label), row in zip(colours, cells)]
    if kind == "line":
        if len(places) < 2:
            raise Problem("A line needs at least two places along the bottom. Choose bars, or a variable with more groups or dates.")
        if ci:
            for s, row in zip(series, cells):
                s.update(lo=[r["lo"] for r in row], hi=[r["hi"] for r in row])
        numeric = bool(along) and _is_measure(ctx, along)
        c = line_chart(title, [float(v) for v, _ in places] if numeric else [str(l) for _, l in places], series, x_label=across, y_label=up, numeric_x=numeric, suffix=suffix, decimals=decimals, **_from_nought(figure, series))
    else:
        names = [str(l) for _, l in places]
        flat = len(names) > 8 or max(len(n) for n in names) > 18
        c = bar_chart(title, names, series, x_label=across, y_label=up, suffix=suffix, decimals=decimals, horizontal=flat and len(series) == 1,
                      errors=[[[r["lo"], r["hi"]] if r["lo"] is not None and r["lo"] == r["lo"] else None for r in row] for row in cells] if ci else None)
    pairs = [(f"{l}, {k}" if len(colours) > 1 else str(l), r["v"]) for (_, k), row in zip(colours, cells) for (_, l), r in zip(places, row) if r["v"] is not None and r["v"] == r["v"]]
    res.chart(told(c, headline, f"{'Lines' if kind == 'line' else 'Bars'} for {ctx.short(show) if alone else f'{up[0].lower() + up[1:]}, {ctx.short(show)}'}" + (f", for each {period or 'group'} of {ctx.short(along)}" if along else "") + (f", in a colour for each group of {ctx.short(colour)}" if colour else "")
                   + (", with 95% confidence intervals" if ci else "") + f": {listed(pairs, suffix=suffix, most=8, decimals=decimals)}.", n=len(df)))
    ctx.shared["no_margins"] = not ci
    if figure == "total":
        told_of = _whole_ones(res, when, period, places, cells)
        if kind == "line":
            _from_first_to_last(ctx, res, show, along, told_of[0], colours, told_of[1], alone, total=decimals)
        elif not colour and along:
            _highest_and_lowest(ctx, res, show, told_of[0], told_of[1][0], "", "{}", total=decimals)
    elif figure == "mean" and kind == "line" and not colour or alone and kind == "line":
        _from_first_to_last(ctx, res, show, along, places, colours, cells, alone)
    elif of_answers:
        _commonest(ctx, res, show, along, colour, places, colours, cells, figure, kind == "line")
    elif not colour and along and not alone:
        what, shown = (f"The share answering “{only[1]}” to {ctx.short(show)}", "{}%") if only else ("", "{}")
        if kind == "line":
            _from_first_to_last(ctx, res, show, along, places, colours, cells, alone, called=what, measured=shown)
        else:
            _highest_and_lowest(ctx, res, show, places, cells[0], what, shown)
    if figure not in ("count", "total") and not alone:
        for by in dict.fromkeys(n for n in (along, colour) if n and not (n == along and (period or kind == "line"))):
            small_base_notice(res, ctx, by, *_bases(ctx, df, by))
    if o["table"]:
        fmt = {"mean": "num", "total": f"num{decimals}" if decimals else "int", "percent": "pct", "count": "n"}[figure]
        rows = [{"at": str(l), "in": str(k), "v": r["v"], "lo": r["lo"], "hi": r["hi"], "n": r["n"]} for (_, k), row in zip(colours, cells) for (_, l), r in zip(places, row)]
        res.table(f"{headline}: {up[0].lower() + up[1:]}", [*([col("in", ctx.short(z), "text", merge=True)] if len(colours) > 1 else []), col("at", across, "text"), col("v", {"mean": "Value" if alone else "Average", "total": "Total", "percent": "Percentage", "count": "Count"}[figure], fmt),
                          *([col("lo", "95% CI from", fmt), col("hi", "to", fmt)] if ci else []), *([col("n", "Cases", "int")] if figure != "count" else [])], rows,
                  [weights_note(ctx, len(df), what={"mean": "averages are weighted", "total": "totals are weighted", "percent": "percentages are weighted", "count": "counts are weighted"}[figure]), ctx.base_note([show]) if figure == "percent" else ""])
    res.code = ctx.code_intro([n for n in (show, along, colour) if n], counted) + _sketch(ctx, figure, show, along, colour, only, period, kind)


_ITS_UNIT = re.compile(r"^(\S.*?)\s*\(([^()]{1,30})\)$")


def _several(ctx, shows: list[str], along, colour, o) -> Result:
    """Several measures on one chart: a line or a set of bars for each, over
    the same places, or a box for each with nothing along the bottom."""
    if colour or along in shows:
        raise Problem("With several under What to show, each has a colour of its own. Leave In different colours empty, or show one of them." if colour else f"{ctx.short(along)} is in two places. Take it out of one of them.")
    for name in shows:
        _need_measure(ctx, name, "setting several side by side")
    kind, figure = o["kind"], "percent" if o["answer"] else "mean"
    if o["figure"] in ("percent", "count") and not o["answer"]:
        raise Problem("Several together are shown by their averages or what they add up to, or by how many gave one answer, which goes under Only one answer. For every answer to each, choose Question grid.")
    if kind == "scatter":
        raise Problem("Points take one measure up the side. Choose lines, or show one of them.")
    if kind == "auto":
        dated = along and (ctx.var(along)["type"] == "date" or of_years(ctx.meta, [along]) or through_a_day(ctx.var(along)))
        kind = "line" if dated else "bar" if along or o["answer"] or o["figure"] in ("mean", "total") else "box"
    res = Result("Chart")
    ctx.shared["no_margins"] = True
    common, called = of_one_thing([ctx.label(n) for n in shows])
    # Lab (%), Con (%) and Ref (%): the unit they are all in is told once
    units = [_ITS_UNIT.match(c) for c in called]
    unit = units[0][2] if not common and all(units) and len({m[2].casefold() for m in units}) == 1 and len({m[1] for m in units}) == len(units) else ""
    called = [cut_apart(c, called, 40) for c in ([m[1].rstrip(" :") for m in units] if unit else called)]
    names = f"{in_a_line(called, 4)} ({unit})" if unit else in_a_line([ctx.short(n, 30) for n in shows], 4)
    if kind in SPREADS:
        if along:
            raise Problem(f"{SPREADS[kind]} of several measures have nothing along the bottom. Take {ctx.short(along)} out, or show one of them.")
        df = ctx.frame(shows, drop=False)
        parts = [(c, df[df[n].notna()], n) for c, n in zip(called, shows)]
        if any(not len(part) for _, part, _ in parts):
            raise Problem("One of these has no values among the cases used. Take it out.")
        if kind == "hist":
            for c, part, n in parts:
                h = histogram(ctx.short(n), part[n].to_numpy(), x_label=ctx.short(n), weights=ctx.w(part) if ctx.weighted else None, normal=False)
                res.chart(told(h, f"How {ctx.short(n)} is spread", f"A histogram of {ctx.short(n)}, {fmt_n(len(part))} cases, from {float(part[n].min()):,.6g} to {float(part[n].max()):,.6g}.", n=len(part)))
        else:
            made = box_chart(common or "Side by side", [(c, part[n].to_numpy()) for c, part, n in parts], y_label=common or unit, x_label="") if kind == "box" else rain_chart(common or "Side by side", [(c, part[n].to_numpy(), ctx.w(part) if ctx.weighted else None) for c, part, n in parts], x_label=common, y_label="")
            res.chart(told(made, f"How {names} are spread", f"{SPREADS[kind]} of {names}, side by side.", n=len(df)))
            if ctx.weighted:
                res.notice("The boxes count each case once, whatever its weight.")
            _unlike(ctx, res, shows, [float(part[n].abs().median()) for _, part, n in parts])
        res.code = ctx.code_intro(shows) + f"print(df[{shows!r}].describe())\n" + _to_draw(f"df[{shows!r}].{'hist' if kind == 'hist' else 'boxplot'}()")
        return res
    df = ctx.frame([*shows, *([along] if along else [])], drop=False)
    df = df[df[shows].notna().any(axis=1) & (df[along].notna() if along else True)].copy()
    if not len(df):
        raise Problem("No case has a value for all of these.")
    answers = {n: _answer(ctx, df[df[n].notna()], n, o["answer"]) for n in shows} if figure == "percent" else {}
    when, adds = df[along].copy() if along and ctx.var(along)["type"] == "date" else None, o["figure"] == "total" and not answers
    places, period = _places(ctx, df, kind, along, None, adds) if along else ([], "")
    if adds:
        places = _with_none_between(places, period)
    if not along:                                                       # one bar for each
        places = list(zip(shows, called))
    here = (lambda n, p: (df[along] == p).to_numpy() & df[n].notna().to_numpy()) if along else (lambda n, p: (df[n].notna() & (n == p)).to_numpy())
    w = ctx.w(df) if ctx.weighted else df[W].to_numpy(dtype="float64")

    def cell(n: str, p) -> dict:
        at = here(n, p)
        if answers:
            return _share(ctx, at & (df[n] == answers[n][0]).to_numpy(), w, at, figure)
        if adds:
            return _added(df[n], w, at)
        d = describe_numbers(df[n].to_numpy(dtype="float64")[at], ctx.w(df[at]) if ctx.weighted else None)
        return {"v": d.get("mean"), "lo": d.get("ci_lo"), "hi": d.get("ci_hi"), "n": d["n"]}

    colours = list(zip(shows, called)) if along else [("", common or ("Total" if adds else "Average"))]
    cells = [[cell(n, p) for p, _ in places] for n in shows] if along else [[cell(n, n) for n in shows]]
    adds = adds and any(r["n"] > 1 for row in cells for r in row)
    middling = "Total" if adds else "Average"
    alone = bool(along) and not answers and all(r["n"] <= 1 for row in cells for r in row)
    ci, suffix, decimals = bool(o["ci"]) and not alone and not adds, "%" if answers else "", 1 if answers else max(_decimals([r["v"] for r in row], ctx.label(n)) for n, row in zip(shows, cells if along else [[r] for r in cells[0]])) if adds else 2
    up = f"% who answered “{next(iter(answers.values()))[1]}”" if answers else f"{common}{unit}" if alone else f"{middling} {common}".strip() + (f" ({unit})" if unit else "")
    across = ctx.short(along) + (f" ({period})" if period and period != "day" and period not in ctx.short(along).casefold() else "") if along else ""
    series = [{"name": str(c), "values": [r["v"] for r in row]} for (_, c), row in zip(colours, cells)]
    headline = f"{common or names}" + (f" by {ctx.short(along)}" if along else "")
    each_has = f"a {'line' if kind == 'line' else 'colour'} for each" if along else ""
    title = ", ".join(x for x in (up, each_has) if x)
    title = title[0].upper() + title[1:]
    if kind == "line":
        if len(places) < 2 or not along:
            raise Problem("A line needs at least two places along the bottom. Choose bars, or add a date, a year or another variable along the bottom.")
        if ci:
            for one, row in zip(series, cells):
                one.update(lo=[r["lo"] for r in row], hi=[r["hi"] for r in row])
        numeric = _is_measure(ctx, along)
        c = line_chart(title, [float(v) for v, _ in places] if numeric else [str(l) for _, l in places], series, x_label=across, y_label=up, numeric_x=numeric, suffix=suffix, decimals=decimals, **_from_nought("total" if adds else "", series))
    else:
        words = [str(l) for _, l in places]
        flat = len(words) > 8 or max(len(x) for x in words) > 18
        c = bar_chart(title, words, series, x_label=across, y_label=up, suffix=suffix, decimals=decimals, horizontal=flat and len(series) == 1,
                      errors=[[[r["lo"], r["hi"]] if r["lo"] is not None and r["lo"] == r["lo"] else None for r in row] for row in cells] if ci else None)
    pairs = [(f"{l}, {k}" if len(colours) > 1 else str(l), r["v"]) for (_, k), row in zip(colours, cells) for (_, l), r in zip(places, row) if r["v"] is not None and r["v"] == r["v"]]
    res.chart(told(c, headline, f"{'Lines' if kind == 'line' else 'Bars'} for {names}" + (f", for each {period or 'group'} of {ctx.short(along)}" if along else "") + (", with 95% confidence intervals" if ci else "") + f": {listed(pairs, suffix=suffix, most=8, decimals=decimals)}.", n=len(df)))
    told_of = _whole_ones(res, when, period, places, cells) if adds else (places, cells)
    if kind == "line":
        _from_first_to_last(ctx, res, shows[0], along, told_of[0], colours, told_of[1], alone, (f"The total of {common}" if adds else common) if common else "The figure" if alone else "The total" if adds else "The average", "{}%" if unit == "%" else f"{unit}{{}}" if unit in ("£", "$", "€") else f"{{}} {unit}" if unit and (amounts.a_unit(unit) or amounts.a_kind_of_unit(unit)) else "{}")
    if not answers:
        _unlike(ctx, res, shows, [float(np.nanmedian(np.abs([r["v"] if r["v"] is not None else np.nan for r in row]))) for row in (cells if along else [[r] for r in cells[0]])])
    if o["table"]:
        fmt = "pct" if answers else "num"
        rows = [{"in": str(k), "at": str(l), **{x: r[x] for x in ("v", "lo", "hi", "n")}} for (_, k), row in zip(colours, cells) for (_, l), r in zip(places, row)]
        res.table(f"{headline}: {title[0].lower() + title[1:]}", [*([col("in", "", "text", merge=True)] if len(colours) > 1 else []), col("at", across, "text"), col("v", "Percentage" if answers else "Value" if alone else middling, fmt), *([col("lo", "95% CI from", fmt), col("hi", "to", fmt)] if ci else []), col("n", "Cases", "int")], rows,
                  [weights_note(ctx, len(df), what="percentages are weighted" if answers else "totals are weighted" if adds else "averages are weighted")])
    each = "" if not answers else "# 100 where it is that answer, and 0 where it is another\n" + "".join(f"df[{n!r}] = (df[{n!r}] == {float(a[0])!r}).where(df[{n!r}].notna()) * 100.0\n" for n, a in answers.items())
    form = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}.get(period, "%Y-%m-%d %H:%M") if period else ""
    hours = f".dt.floor('{re.match(r'[0-9]*', period)[0] or 1}h')" if ":" in form else ""
    dates = f"df[{along!r}] = pd.to_datetime(df[{along!r}]){hours}.dt.strftime({form!r})\n" if form else ""
    if adds:
        value = f"df[{shows!r}].mul(df[{ctx.weight!r}], axis=0)" if ctx.weighted else f"df[{shows!r}]"
        mean = f"{value}.groupby(df[{along!r}]).sum()" if along else f"{value}.sum()"
    elif ctx.weighted:
        mean = f"pd.DataFrame({{n: (df[n] * df[{ctx.weight!r}]).groupby(df[{along!r}]).sum() / df[{ctx.weight!r}].where(df[n].notna()).groupby(df[{along!r}]).sum() for n in {shows!r}}})" if along else f"pd.Series({{n: (df[n] * df[{ctx.weight!r}]).sum() / df[{ctx.weight!r}].where(df[n].notna()).sum() for n in {shows!r}}})"
    else:
        mean = f"df.groupby({along!r})[{shows!r}].mean()" if along else f"df[{shows!r}].mean()"
    res.code = ctx.code_intro([*shows, *([along] if along else [])]) + dates + each + f"figures = {mean}\nprint(figures)\n" + _to_draw(f"figures.plot{'' if kind == 'line' else '.bar'}()")
    return res


def _unlike(ctx, res, shows: list[str], sizes: list[float]) -> None:
    """Said where one of them is so much larger that another lies flat along the bottom."""
    held = [(s, n) for s, n in zip(sizes, shows) if s == s and s > 0]
    if len(held) > 1 and max(held)[0] > 30 * min(held)[0]:
        res.notice(f"{ctx.short(max(held)[1])} is so much larger than {ctx.short(min(held)[1])} that little can be seen of how the smaller one goes. Chart it by itself to see that.")


def _added(x: pd.Series, w: np.ndarray, here: np.ndarray) -> dict:
    """What these come to. Where there are none, that is nothing, and not unknown."""
    return {"v": float((x.to_numpy(dtype="float64")[here] * w[here]).sum()), "lo": None, "hi": None, "n": int(here.sum())}


def _with_none_between(places: list[tuple], period: str) -> list[tuple]:
    """Every month from the first to the last: one with no sales in it took nothing."""
    freq = {"month": "M", "year": "Y"}.get(period)
    if not freq or len(places) < 2:
        return places
    every = [str(p) for p in pd.period_range(places[0][0], places[-1][0], freq=freq)]
    return [(p, p) for p in every] if len(every) <= MOST_ON_A_LINE else places


def _from_nought(figure: str, series: list[dict]) -> dict:
    """A line of totals stands on nought, as bars do."""
    return {"y_min": 0} if figure == "total" and all(v is None or v >= 0 for s in series for v in s["values"]) else {}


def _whole_ones(res, when: pd.Series | None, period: str, places: list, cells: list) -> tuple[list, list]:
    """The places that the words may go by. A month that the dates stop
    halfway through adds up to less for that alone, so it is said, and left out of them."""
    if period not in ("month", "year") or when is None:
        return places, cells
    said, first, last = cut_short(when, period, lambda d: f"{d:%B %Y}" if period == "month" else f"{d:%Y}")
    if said:
        res.notice(f"{said} What {'they add' if first and last else 'it adds'} up to is less for that.")
    keep = slice(int(first), len(places) - int(last))
    return places[keep], [row[keep] for row in cells]


def _highest_and_lowest(ctx, res, show, places, row, what: str, shown: str, alone: bool = False, number: str = "", total: int | None = None) -> None:
    """Which bar is the tallest and which the shortest, in words."""
    held = [(str(at), r["v"]) for (_, at), r in zip(places, row) if r["v"] is not None and r["v"] == r["v"]]
    if len(held) < 2:
        return
    high, low = max(held, key=lambda h: h[1]), min(held, key=lambda h: h[1])
    figure = (lambda v: f"{v:.1f}") if shown == "{}%" else in_step([float(np.std([v for _, v in held])) or 1.0]) if total is None else lambda v: f"{v:,.{total}f}"
    name, fig = as_said(ctx.short(show), figure) if not what else ("", lambda v: shown.replace("{}", figure(v)))
    if fig(high[1]) != fig(low[1]):
        res.plain(f"{what or (name if alone else f'The {"average" if total is None else "total"} of {name}')} was highest {f'where {number} was {high[0]}' if number else f'for “{high[0]}”'} ({fig(high[1])}) and lowest {f'where it was {low[0]}' if number else f'for “{low[0]}”'} ({fig(low[1])}).")


def _commonest(ctx, res, show, along, colour, places, colours, cells, figure: str, line: bool) -> None:
    """The answer given most, and whether that is so in every group or at every
    time. cells: a row for each of colours, with a figure for each of places."""
    v = np.array([[r["v"] if r["v"] is not None else np.nan for r in row] for row in cells], dtype="float64")
    said = (lambda x: f"{x:.1f}%") if figure == "percent" else (lambda x: f"{x:,.0f} cases")
    answers, groups, by = ([str(n) for _, n in colours], [str(n) for _, n in places], along) if along else ([str(n) for _, n in places], [str(n) for _, n in colours], colour)
    v = v if along else v.T                                             # a row for each answer, a column for each group
    asked = ~np.isnan(v).all(axis=0)
    v, groups = v[:, asked], [g for g, some in zip(groups, asked) if some]
    if len(answers) < 2 or not v.shape[1] or np.isnan(v).any():
        return
    if not by:
        order = np.argsort(-v[:, 0], kind="stable")
        if said(v[order[0], 0]) != said(v[order[1], 0]):
            res.plain(f"“{answers[order[0]]}” was the most common answer to {ctx.short(show)} ({said(v[order[0], 0])}), and then “{answers[order[1]]}” ({said(v[order[1], 0])}).")
        return
    first = [int(np.argmax(v[:, j])) if (v[:, j] == v[:, j].max()).sum() == 1 else -1 for j in range(v.shape[1])]
    best = max(set(first) - {-1}, key=first.count, default=None)
    if best is None:
        return
    among, all_of = first.count(best), len(first)
    times = line and (ctx.var(along)["type"] == "date" or of_years(ctx.meta, [along]))
    what = f"the {all_of} times" if times else f"the {all_of} groups of {ctx.short(by)}"
    low, high = float(v[best].min()), float(v[best].max())
    span = "" if among < all_of else f", with {said(low)}" if said(low) == said(high) else f", with {said(low).removesuffix(' cases')} to {said(high)}"
    at = "at" if times else "in"
    where = f"{at} {'both' if all_of == 2 else f'all {all_of}'} {what.split(' ', 2)[2]}" if among == all_of else f"{at} {among} of {what}"
    if all_of <= 3 and among < all_of and -1 not in first and not times:
        each = [f"“{answers[a]}” for {in_a_line([f'“{g}”' for g, b in zip(groups, first) if a == b])}" for a in dict.fromkeys(first)]
        res.plain(f"The most common answer to {ctx.short(show)} was {in_a_line(each) if len(each) == all_of else ', and '.join(each)}.")
        return
    if 2 * among <= all_of:
        res.plain(f"No one answer to {ctx.short(show)} was the most common {at} more than half of {what}.")
        return
    res.plain(f"“{answers[best]}” was the most common answer to {ctx.short(show)} {where}{span}.")


def _from_first_to_last(ctx, res, show, along, places, colours, cells, alone: bool, called: str = "", measured: str = "{}", total: int | None = None) -> None:
    """How far each line went, in words, where what is along the bottom runs in time."""
    dated = ctx.var(along)["type"] == "date"
    if through_a_day(ctx.var(along)):
        if len(cells) == 1 and len(held := [(str(at), r["v"]) for (_, at), r in zip(places, cells[0]) if r["v"] is not None and r["v"] == r["v"]]) > 1:
            fig = in_step([float(np.std([v for _, v in held])) or 1.0])
            high, low = max(held, key=lambda h: h[1]), min(held, key=lambda h: h[1])
            what, fig = as_said(ctx.short(show), fig)
            res.plain(f"{what if alone else f'The {"average" if total is None else "total"} of {what}'} was highest at {high[0]} ({fig(high[1])}) and lowest at {low[0]} ({fig(low[1])}).")
        return
    counted = re.fullmatch(r"(minute|hour|day|week|month|year)s?(?: (?:number|no\.?))?", ctx.short(along).strip(), re.I) if ctx.var(along)["type"] == "number" and not ctx.var(along).get("values") else None
    unit = counted[1].lower() if counted and all(re.fullmatch(r"\d{1,3}(\.0)?", str(at)) for _, at in places) else ""           # week 1 to week 8
    if not dated and not unit and not of_years(ctx.meta, [along]) and not across_two(ctx.var(along)) and not one_after_another([str(at) for _, at in places]):
        if len(cells) == 1 and not (len(places) > 12 and _is_measure(ctx, along)):                   # Monday to Sunday, or bands of age: no beginning and end to tell of
            _highest_and_lowest(ctx, res, show, places, cells[0], called, measured, alone, ctx.short(along) if ctx.var(along)["type"] == "number" and not ctx.var(along).get("values") else "", total)
        return
    at_ = {"day": "on", "hour": "at", "minute": "at"}.get(unit, "in") if unit else "on" if dated and len(str(places[0][0])) > 7 or not dated and re.match(r"\d{1,2}\D", str(places[0][1])) else "in"
    ends = []
    for (_, name), row in zip(colours, cells):
        held = [(pd.Timestamp(f"{at}-01").strftime("%B %Y") if dated and len(str(at)) == 7 else date_in_words(at) if dated else f"{unit} {str(at).removesuffix('.0')}" if unit else str(at), r["v"]) for (_, at), r in zip(places, row) if r["v"] is not None and r["v"] == r["v"]]
        if len(held) > 1:
            ends.append((str(name), held[0], held[-1], held[-1][1] - held[0][1]))
        on_the_way = held[1:-1]
    if not ends:
        return
    spread = float(np.std([v for _, a, b, _ in ends for v in (a[1], b[1])])) or 1.0
    figure = in_step([spread]) if measured != "{}%" else lambda v: f"{v:.1f}"
    told_of = [v for _, a, b, _ in ends for v in (a[1], b[1])]
    if alone and all(float(v).is_integer() for v in told_of) and max(map(abs, told_of)) < 1e15:                      # 23 searches that week, and not 23.00
        figure = lambda v: f"{v:,.0f}" if float(v).is_integer() else in_step([spread])(v)
    if total is not None:
        figure = lambda v: f"{v:,.{total}f}"
    name, fig = as_said(ctx.short(show), figure) if measured == "{}" and not called else (ctx.short(show), lambda v: measured.replace("{}", figure(v)))
    what = called or (name if alone else f"The {'average' if total is None else 'total'} of {name}")
    went = lambda by, a, b: f"{'rose' if by > 0 else 'fell'} from {fig(a[1])} {at_} {a[0]} to {fig(b[1])} {at_} {b[0]}" if fig(a[1]) != fig(b[1]) else f"was {fig(a[1])} both {at_} {a[0]} and {at_} {b[0]}"
    if len(ends) == 1:
        _, a, b, by = ends[0]
        # A line that dipped and came back is not told by its two ends.
        high, low = (f(on_the_way, key=lambda h: h[1], default=a) for f in (max, min))
        far = (max(high[1], a[1], b[1]) - min(low[1], a[1], b[1])) / 10
        turned = [f"{word} {at_} {h[0]} ({fig(h[1])})" for word, h, past in (("highest", high, high[1] - max(a[1], b[1])), ("lowest", low, min(a[1], b[1]) - low[1])) if past > far and fig(h[1]) not in (fig(a[1]), fig(b[1]))]
        res.plain(f"{what} {went(by, a, b)}." + (f" It was {' and '.join(turned)}." if turned else ""))
        return
    up, down = max(ends, key=lambda e: e[3]), min(ends, key=lambda e: e[3])
    if fig(up[3]) == fig(down[3]):
        return
    most = (f"{what} went up most for “{up[0]}”, which {went(up[3], up[1], up[2])}." if up[3] > 0 else f"{what} went down least for “{up[0]}”, which {went(up[3], up[1], up[2])}.")
    res.plain(f"{most} It went {'down most' if down[3] < 0 else 'up least'} for “{down[0]}”, which {went(down[3], down[1], down[2])}.")


def _answer(ctx, df: pd.DataFrame, show: str, asked: str) -> tuple:
    """The answer a person named, by its label or its code."""
    levels = ctx.levels(show, df[show])
    want = asked.strip().lower()
    for v, label in zip(levels, ctx.level_labels(show, levels)):
        if want in (label.strip().lower(), str(v).strip().lower(), f"{v:g}" if isinstance(v, (int, float, np.number)) else ""):
            return v, label
    raise Problem(f"Nobody here answered “{asked.strip()}” to {ctx.short(show)}. Its answers are " + ", ".join(f"“{l}”" for l in ctx.level_labels(show, levels[:8])) + (" and others." if len(levels) > 8 else "."))


def _named(figure: str, only: tuple | None, asked: bool = False) -> str:
    """What the bars stand for."""
    if figure in ("mean", "total"):
        return "Average" if figure == "mean" else "Total"
    if only:
        return f"% who answered “{only[1]}”"
    return "Count" if figure == "count" else "% of those asked" if asked else "% of answers"


def _share(ctx, here: np.ndarray, w: np.ndarray, whole: np.ndarray, figure: str) -> dict:
    """How many are here, or what percentage of the whole they are, with its interval (as Crosstabs has it)."""
    n = int(whole.sum())
    if figure == "count":
        return {"v": float(np.asarray(w)[here].sum()), "lo": None, "hi": None, "n": n}
    if not n:
        return {"v": None, "lo": None, "hi": None, "n": 0}
    if ctx.weighted:
        p, se = survey.domain_mean_se(here.astype("float64"), w, whole)
        lo, hi = logit_ci(p, se, survey.design_df(w[whole]))
    else:
        count, base = float(w[here].sum()), float(w[whole].sum())
        p, (lo, hi) = count / base, proportion_ci(count, base)
    return {"v": 100 * p, "lo": 100 * lo, "hi": 100 * hi, "n": n}


def _sketch(ctx, figure, show, along, colour, only, period, kind) -> str:
    """The same figures in pandas, and a plain plot of them."""
    out, w = [], repr(ctx.weight) if ctx.weighted else None
    by = [n for n in (along, colour) if n]
    if period:
        form = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}.get(period, "%Y-%m-%d %H:%M")
        hours = "" if ":" not in form else f".dt.floor('{re.match(r'[0-9]*', period)[0] or 1}h')"
        out.append(f"df[{along!r}] = pd.to_datetime(df[{along!r}]){hours}.dt.strftime({form!r})")
    out.append(f"df = df.dropna(subset={[show, *by]!r})")
    if figure == "total":
        value, keys = f"df[{show!r}] * df[{w}]" if w else f"df[{show!r}]", "[" + ", ".join(f"df[{n!r}]" for n in by) + "]"
        out.append(f"figures = ({value}).groupby({keys}).sum()" if by else f"figures = ({value}).sum()")
    elif figure == "mean" or only:
        value = f"df[{show!r}]" if figure == "mean" else f"100.0 * (df[{show!r}] == {only[0] if isinstance(only[0], str) else float(only[0])!r})"
        out.append(f"value = {value}")
        keys = "[" + ", ".join(f"df[{n!r}]" for n in by) + "]"
        if by:
            out.append(f"figures = (value * df[{w}]).groupby({keys}).sum() / df[{w}].groupby({keys}).sum()" if w else f"figures = value.groupby({keys}).mean()")
        else:
            out.append(f"figures = (value * df[{w}]).sum() / df[{w}].sum()" if w else "figures = value.mean()")
    else:
        keys = [*by, show]
        out.append(f"figures = df.groupby({keys!r})" + (f"[{w}].sum()" if w else ".size()"))
        if figure == "percent":
            out.append(f"figures = 100 * figures / figures.groupby({by[0]!r}).transform('sum')" if by else "figures = 100 * figures / figures.sum()")
    out.append("print(figures)")
    if by or not (figure in ("mean", "total") or only):
        nested = len(by) + (0 if figure in ("mean", "total") or only else 1) > 1
        return "\n".join(out) + "\n" + _to_draw(f"figures{'.unstack()' if nested else ''}.plot{'' if kind == 'line' else '.bar'}()")
    return "\n".join(out) + "\n"


def _to_draw(line: str) -> str:
    return f"# To draw it, with matplotlib installed: {line}\n"
