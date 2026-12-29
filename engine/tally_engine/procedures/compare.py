"""Compare groups: means, t-tests, ANOVA in its several forms and MANOVA."""

from __future__ import annotations

import itertools
import math
import re

import numpy as np
import pandas as pd
from scipy import stats

from .. import survey
from ..counted import got_through
from ..datasets import Problem
from ..ratings import MONTHS, calendar, in_order, of_one_thing, side_by_side
from ..models import build_design, emm, fit_ols, made_of_the_rest, must_leave_some, must_vary, pairwise
from ..results import Result, all_said, as_named, as_said, bar_chart, chance, col, diverging_chart, dot_chart, estimation_chart, group_letters, fmt_n, fmt_num, fmt_p, higher_or_lower, in_a_line, in_and_out, in_step, line_chart, listed, of_which, significant, size_word, slope_chart, told
from . import WEIGHT_COL as W, Opt, Slot, plain_code, procedure, studentized
from .periods import not_whole
from .describe import as_sound, describe_numbers, scale_words, small_base_notice, weights_note

CAT = ("nominal", "ordinal")
MEASURE = ("scale", "ordinal")
D_CUTS = (0.2, 0.5, 0.8)
ETA_CUTS = (0.01, 0.06, 0.14)


def group_table(ctx, df, name, by, weighted):
    """N, mean, SD and standard error of `name` in each group of `by`."""
    rows = []
    for g, part in ctx.parts(df, by):
        d = describe_numbers(part[name].to_numpy(dtype="float64"), ctx.w(part) if weighted else None)
        rows.append({"group": ctx.vlabel(by, g), "_level": g, **d})
    return rows


def two_groups(ctx, df, by, g1, g2):
    """The two groups to compare: the two named, or the only two there are."""
    levels = ctx.levels(by, df[by])

    def find(raw):
        raw = str(raw).strip()
        for l in levels:
            if raw == str(l) or raw.lower() == ctx.vlabel(by, l).lower() or (isinstance(l, float) and raw.replace(".", "", 1).lstrip("-").isdigit() and float(raw) == l):
                return l
        raise Problem(f"{ctx.short(by)} has no group “{raw}”. Its groups are: {', '.join(ctx.vlabel(by, l) for l in levels[:12])}.")
    if str(g1).strip() and str(g2).strip():
        a, b = find(g1), find(g2)
        if a == b:
            raise Problem("Choose two different groups.")
        return a, b
    if (str(g1).strip() or str(g2).strip()) and len(levels) >= 2:
        named = find(g1 if str(g1).strip() else g2)
        if len(levels) > 2:
            raise Problem(f"Name both groups to compare, or neither: only “{ctx.vlabel(by, named)}” is named, and {ctx.short(by)} has {len(levels)} groups.")
        other = next(l for l in levels if l != named)       # there is only one it can be
        return (named, other) if str(g1).strip() else (other, named)
    ctx.told_apart(by, levels, "group")
    if len(levels) != 2:
        raise Problem(f"{ctx.short(by)} has {len(levels)} groups, and this test compares two. Name the two to compare under Options, or use a one-way ANOVA to compare them all.")
    return levels[0], levels[1]


def cohens_d(m1, m2, s1, s2, n1, n2):
    sp = math.sqrt(((n1 - 1) * s1 ** 2 + (n2 - 1) * s2 ** 2) / (n1 + n2 - 2))
    d = (m1 - m2) / sp if sp > 0 else float("nan")
    g = d * (1 - 3 / (4 * (n1 + n2) - 9))
    return d, g


def direction(m1, m2):
    return "higher than" if m1 > m2 else "lower than"


# ---------------------------------------------------------------- means

def shared_out(d: pd.DataFrame, names: list[str]) -> bool:
    """Percentages that share each row out between them: Agree 40, Neither
    15, Disagree 45."""
    x = d[names].to_numpy(dtype="float64")
    return len(names) > 1 and len(x) > 0 and bool(np.isfinite(x).all() and (x >= 0).all()) and any(np.abs(x.sum(axis=1) - whole).max() <= 0.01 * whole * max(1.0, len(names) / 3) for whole in (100, 1))


def answers_down(d: pd.DataFrame, names: list[str]) -> bool:
    """Percentages of each column that share it out, as a published table of
    a survey has them: 35 of 100 women very concerned, 41 fairly, and so on."""
    x = d[names].to_numpy(dtype="float64")
    if len(x) < 3 or not np.isfinite(x).all() or (x < 0).any() or x.max() == 1:
        return False
    whole = 100 if x.max() > 1 else 1
    rounded = 1.5 if whole == 100 and (x == np.round(x)).all() else 0.3
    return bool(np.abs(x.sum(axis=0) - whole).max() <= rounded * whole / 100 + 1e-9)


def _as_filed(ctx, by: str, values: pd.Series) -> list:
    """The names down the side of a table with a row for each, in the order
    somebody put them in, unless they have one of their own, as months do."""
    kinds = list(values.dropna().unique())
    return kinds if ctx.var(by)["type"] == "text" and len(kinds) > 2 and in_order([str(k) for k in kinds]) is None else ctx.levels(by, values)


def _decimals(values: list[float], label: str) -> int:
    """How many places what is added up needs: 372.5 days off sick, and £372.50."""
    if all(float(v).is_integer() for v in values):
        return 0
    return 1 if not re.search(r"[£$€¥₹₦₪₩₺₱₫₽₴₵฿]|\((?:kr|zł|Kč|Ft|lei|[A-Z]{3})\)$", label) and all(abs(10 * v - round(10 * v)) < 1e-6 for v in values) else 2


_BUDGET = re.compile(r"\b(budget(ed)?|plan(ned)?|target|forecast|allocat(ed|ion))\b", re.I)
_ACTUAL = re.compile(r"\b(actuals?|spen[dt]|expenditure|outturn|used|claimed|paid)\b", re.I)


def budget_first(ctx, names: list[str]) -> tuple[list[str], bool]:
    """A budget and what was spent of it, the budget first, and whether these two are that."""
    if len(names) != 2:
        return names, False
    planned, spent = ([bool(way.search(ctx.label(n).replace("_", " "))) for n in names] for way in (_BUDGET, _ACTUAL))
    if planned == [True, False] and spent == [False, True]:
        return names, True
    return (names[::-1], True) if planned == [False, True] and spent == [True, False] else (names, False)


def _side_by_side(ctx, res: Result, names: list[str], by: str, o: dict) -> bool:
    """Several figures for each of a few cases, such as the sales of three
    years for each branch: one table and one chart, where a chart for each
    figure would leave the reader to put them together. False where they
    are not of a kind, or a group has more than one case."""
    if ctx.weighted or not 2 <= len(names) <= 8:
        return False
    names, of_a_budget = budget_first(ctx, names)
    df = ctx.frame([by, *names], numeric=names, drop=False)
    nameless = df[df[by].isna() & df[names].notna().any(axis=1)]
    df = df[df[by].notna() & df[names].notna().any(axis=1)]
    note = ""
    if of_a_budget and o["total"] and df[by].duplicated().any():
        df, note = _where_both_are(ctx, df, names)
        if df.empty:
            return False
    several, counted = bool(df[by].duplicated().any()), len(df)
    if several and o["total"]:                  # eight months of each department: what each comes to, and the same for its budget
        df = df.groupby(by, sort=False, observed=True)[names].sum(min_count=1).reset_index()
        if o["order"] == "coded":
            place = {v: i for i, v in enumerate(ctx.levels(by, df[by]))}
            df = df.sort_values(by, key=lambda s: s.map(place), kind="stable")
    if not 2 <= len(df) <= 40 or df[by].duplicated().any():
        return False
    short = [ctx.short(n, 40) for n in names]
    whole = shared_out(df, names)
    typical = [float(df[n].abs().median()) for n in names]
    if not whole and not 0 < max(typical) <= 10 * min(typical):          # an age beside an income: one axis cannot hold both
        return False
    units = {(m[1] or m[2]) if (m := re.search(r"(?:\(([^()]*)\)|(%))\s*$", s)) else "" for s in short}
    if len(units) > 1:                  # kilograms beside centimetres
        return False
    unit = units.pop()
    if o["total"] and (whole or unit == "%"):          # percentages add up to nothing
        return False
    series = [re.sub(r"\s*(?:\([^()]*\)|%)\s*$", "", s) or s for s in short] if unit else short
    order = in_order(series) if whole else None
    rated = bool(order and order.rating and not order.beside and len(order.steps) == len(series) > 2)
    if rated:
        steps, k = [names[series.index(s)] for s in order.steps], len(series)
        upper = slice(k // 2 + k % 2, k)
    if o["order"] in ("mean", "total"):            # by the first of them, or by all the answers above the middle
        df = df.loc[(df[steps[upper]].sum(axis=1) if rated else df[names[0]]).sort_values(ascending=False, kind="stable", na_position="last").index]
    elif not several:
        df = df.set_index(by).loc[_as_filed(ctx, by, df[by])].reset_index()
    rows = [{"g0": ctx.vlabel(by, r[by]), **{f"v{i}": None if pd.isna(r[n]) else float(r[n]) for i, n in enumerate(names)}} for r in df.to_dict("records")]
    if o["total"]:
        if note:
            res.notice(note)
        if several and len(nameless):           # money with no name beside it is money all the same
            res.notice(f"{fmt_n(len(nameless))} case{' has' if len(nameless) == 1 else 's have'} figures and no {ctx.short(by)}. {'It is' if len(nameless) == 1 else 'They are'} not in the table.")
        _added_up(ctx, res, rows, names, by, short, series, unit, o, of_a_budget, counted if several else 0)
        return True
    res.table(f"{in_a_line(series) if len(series) < 4 else f'{len(series)} figures'} by {ctx.short(by)}", [col("g0", ctx.short(by), "text")] + [col(f"v{i}", s, "auto") for i, s in enumerate(short)], rows, [])
    gaps = [float(df[n].max() - df[n].min()) for n in names]
    at = int(np.argmax(gaps))
    figures = df[names].to_numpy(dtype="float64")
    places, own = (0 if np.nanmax(np.abs(x - np.round(x))) < 1e-9 else 1 if whole else 2 for x in (figures, figures[:, at]))
    say = lambda v: f"{fmt_num(v, own)}{'%' if unit == '%' else ''}"
    low, high = (df.loc[df[names[at]].idxmin()], df.loc[df[names[at]].idxmax()])
    down = not whole and answers_down(df, names)
    if down:
        apart = df[names].max(axis=1) - df[names].min(axis=1)
        widest = df.loc[apart.idxmax()]
        line = widest[names].to_numpy(dtype="float64")
        percent, answer = lambda v: f"{fmt_num(v * (100 if figures.sum(axis=0).max() < 2 else 1), places if unit == '%' else 0)}%", ctx.vlabel(by, widest[by])
        gap = f"{percent(line.max())} for {series[int(line.argmax())]} against {percent(line.min())} for {series[int(line.argmin())]}" if line.max() > line.min() else ""
    if rated:
        scale = 1 if float(np.nansum(figures[0])) > 2 else 100
        items = [(ctx.vlabel(by, g), [float(v) * scale for v in line]) for g, line in zip(df[by], df[steps].to_numpy(dtype="float64"))]
        lean = sorted(((sum(v[upper]), n) for n, v in items), reverse=True)
    res.plain((f"The widest gap is at “{answer}”: {gap}." if gap else f"The answers are the same for {in_a_line(series)}.") if down else f"Each {ctx.short(by)} is a single case, so there is nothing to average or test. " + (
        f"“{lean[0][1]}” had the most answers of {' or '.join(f'“{s}”' for s in order.steps[upper])} ({fmt_num(lean[0][0], 0)}%) and “{lean[-1][1]}” the fewest ({fmt_num(lean[-1][0], 0)}%)." if rated and lean[0][0] > lean[-1][0] else
        f"They differ most on “{series[at]}”: {say(low[names[at]])} for “{ctx.vlabel(by, low[by])}” and {say(high[names[at]])} for “{ctx.vlabel(by, high[by])}”." if gaps[at] > 0 else "They are all the same."))
    if o["chart"]:
        if rated:
            res.chart(told(diverging_chart(f"Answers for each {ctx.short(by)}", list(order.steps), [{"name": n, "values": v} for n, v in items], neutral=k // 2 if k % 2 else None, x_label="%"), **scale_words(items, list(order.steps))))
        else:
            labels, title = [r["g0"] for r in rows], f"{'Shares' if whole else in_a_line(series) if len(series) < 4 else 'Figures'} for each {ctx.short(by)}"
            lines = [{"name": s, "values": [r[f"v{i}"] for r in rows]} for i, s in enumerate(series)]
            along = not whole and len(rows) > 3 and calendar([str(v) for v in labels])          # a month after a month is a line
            res.chart(told(line_chart(title, labels, lines, y_label=unit, decimals=places) if along else
                           bar_chart(title, labels, lines, y_label="%" if whole else unit, stacked=whole, percent_stack=whole, horizontal=max(len(x) for x in labels) > 18 or len(labels) > 8, suffix="%" if unit == "%" else "", decimals=places),
                           headline=(f"“{answer}”: {gap}" if gap else "The answers are the same for all") if down else f"{series[at]} ran from {say(low[names[at]])} for “{ctx.vlabel(by, low[by])}” to {say(high[names[at]])} for “{ctx.vlabel(by, high[by])}”" if gaps[at] > 0 else "The figures are the same for all",
                           description=f"{'Bars split into' if whole else 'A line each for' if along else 'Bars side by side for'} {in_a_line(series)}, over the {len(rows)} cases of {ctx.short(by)}.", n=len(rows)))
    return True


def _to(places: int) -> str:
    """The format of a column of figures added up: £446.50 under £378.00, and not 378."""
    return f"num{places}" if places else "int"


def _share_of(percent: float) -> str:
    return "under 1%" if 0 < percent < 0.5 else f"{fmt_num(percent, 0)}%"


RANKED, TOP = 12, 20            # from how many groups their running share is worth a column, and how many of a long list are drawn
ACROSS = 12         # the most groups that go across a table and still fit a page


def _which_way(ctx, df: pd.DataFrame, by: list[str]) -> list[str]:
    """Which of two groupings goes down the side, and which across: months
    down, and so the longer of the two where a chart has no room for it across."""
    levels = {b: list(ctx.levels(b, df[b])) for b in by}
    months = lambda b: len(levels[b]) > 3 and bool(calendar([ctx.vlabel(b, v) for v in levels[b]]))
    turned = len(levels[by[1]]) > ACROSS or len(levels[by[0]]) <= 8 and (len(levels[by[1]]) > 8 or months(by[1]) and not months(by[0]))
    return by[::-1] if turned else list(by)


def _crossed(ctx, res: Result, df: pd.DataFrame, name: str, by: list[str], rows: list[dict], whole: dict, o: dict) -> tuple[bool, str]:
    """One grouping down the side and the other across the top, with what
    each comes to at the ends, and the chart of it. Gives back whether
    it could, as neither may have few enough groups to go across, and a
    sentence on each grouping by itself."""
    levels = {b: list(ctx.levels(b, df[b])) for b in by}
    down, over = _which_way(ctx, df, by)
    if len(levels[over]) > ACROSS or min(len(levels[b]) for b in by) < 2:
        return False, ""
    one = all(r["n"] == 1 for r in rows)            # a table that was counted already: figures, not averages
    key, last = ("sum", "Total") if o["total"] else ("mean", "Average" if one else "All")
    cell = {(r[f"g{by.index(down)}"], r[f"g{by.index(over)}"]): r[key] for r in rows}
    ends = {b: {ctx.vlabel(b, k[0] if isinstance(k, tuple) else k): describe_numbers(part[name].to_numpy(dtype="float64"), ctx.w(part) if ctx.weighted else None)[key]
                for k, part in ctx.parts(df, [b])} for b in by}
    sides, tops = ([ctx.vlabel(b, v) for v in levels[b] if ctx.vlabel(b, v) in ends[b]] for b in (down, over))
    if o["order"] in ("mean", "total") and not calendar(sides):
        sides.sort(key=lambda s: -ends[down][s])
    table = [{"g0": s, **{f"v{i}": cell.get((s, t)) for i, t in enumerate(tops)}, "all": ends[down][s]} for s in sides]
    foot = {"g0": last, **{f"v{i}": ends[over][t] for i, t in enumerate(tops)}, "all": whole[key], "_total": True}
    # This year beside last: how far apart they are, over the months that both have.
    since = o["total"] and len(tops) > 1 and all(re.fullmatch(r"(19|20)\d\d", t) for t in tops[-2:]) and int(tops[-1]) == int(tops[-2]) + 1 and [r for r in table if r[f"v{len(tops) - 2}"] is not None and r[f"v{len(tops) - 1}"] is not None]
    if since:
        was, this = (f"v{len(tops) - k}" for k in (2, 1))
        for r in since:
            r["gap"] = r[this] - r[was]
        then, now = (math.fsum(r[k] for r in since) for k in (was, this))
        foot["gap"] = now - then
    places = _decimals([v for v in (*cell.values(), whole[key]) if v is not None], ctx.label(name)) if o["total"] or one else 2
    fmt = _to(places)
    what = f"{ctx.short(name)} by {ctx.short(down)} and {ctx.short(over)}"
    res.table(f"{what}, {'added together' if o['total'] else 'one figure each' if one else 'averages'}", [col("g0", ctx.short(down), "text"), *(col(f"v{i}", t, fmt) for i, t in enumerate(tops)), col("all", last, "num2" if one and not o["total"] else fmt), *([col("gap", f"{tops[-1]} less {tops[-2]}", fmt)] if since else [])], [*table, foot],
              ["A gap is where no case is in both groups." if any(r[f"v{i}"] is None for r in table for i in range(len(tops))) else None,
               f"The last column is over what {tops[-2]} and {tops[-1]} both have, its total too. Where either had only begun, or ended early, it is counted as far as it goes." if since else None])
    _, say = as_said(ctx.short(name), lambda v: fmt_num(v, places))
    if o["total"]:
        most = {b: max(ends[b].items(), key=lambda x: x[1]) for b in by}
        share = lambda v: f", {_share_of(100 * v / whole[key])}" if whole[key] > 0 and all(v >= 0 for v in cell.values()) else ""
        of = lambda b: f"“{most[b][0]}” ({say(most[b][1])}{share(most[b][1])})"
        level = [b for b in (down, over) if sum(v == most[b][1] for v in ends[b].values()) > 1]          # the same budget every month: no month has the most
        said = ("" if len(level) == 2 else f"By {ctx.short(level[0])} there is no one highest. By {ctx.short(next(b for b in by if b not in level))} the most is from {of(next(b for b in by if b not in level))}." if level else
                f"Taking each by itself, the most by {ctx.short(down)} is from {of(down)}, and by {ctx.short(over)} from {of(over)}.")
        if since and then > 0:
            gap = now - then
            apart = f"{say(abs(gap))} ({fmt_num(abs(100 * gap / then), 1 if abs(gap) < 0.1 * then else 0)}%) {'more' if gap > 0 else 'less'} than" if gap else "the same as"
            things = "months" if all(re.fullmatch("|".join(MONTHS), s.lower()) for s in sides) else f"groups of {ctx.short(down)}"
            same = f"Over the {len(since)} {things} that both years have, " if len(since) < len(table) else ""
            res.plain(f"{same}{tops[-1]} came to {say(now)}, which is {apart} the {say(then)} of {tops[-2]}.")         # what this table is for comes first
            headline = f"{tops[-1]} came to {apart} {tops[-2]}{f', over the same {things}' if same else ''}"
        else:
            headline = f"{ctx.short(name)} adds up to {fmt_num(whole[key], places)}" if level else f"{ctx.short(name)}: “{most[down][0]}” and “{most[over][0]}” add up to the most"
    else:
        (a, b), top = max(((k, v) for k, v in cell.items() if v is not None), key=lambda x: x[1])
        high = {g: max(ends[g].items(), key=lambda x: x[1]) for g in by}
        said = f"Taking each by itself, the highest average by {ctx.short(down)} is for “{high[down][0]}” ({say(high[down][1])}), and by {ctx.short(over)} for “{high[over][0]}” ({say(high[over][1])})."
        headline = f"{ctx.short(name)} was highest{'' if one else ' on average'} for “{a}” and “{b}”"
        if any(say(high[g][1]) == say(min(ends[g].values())) for g in by):         # nothing between them to speak of
            level = [ctx.short(g) for g in by if say(high[g][1]) == say(min(ends[g].values()))]
            said = f"Taking each by itself, the average is the same for every group of {' and of '.join(level)}."
    if o["chart"] and len(sides) <= 60 and len(tops) <= 8:
        along = len(sides) > 3 and calendar(sides)              # a month after a month is a line
        lines = [{"name": t, "values": [r[f"v{i}"] for r in table]} for i, t in enumerate(tops)]
        stacked = o["total"] and all(v >= 0 for v in cell.values())
        if along or stacked or len(sides) * len(tops) <= 48:
            res.chart(told(line_chart(what, sides, lines, x_label=ctx.short(down), y_label=ctx.short(name, 40), decimals=places, y_min=0 if stacked else None) if along else
                           bar_chart(what, sides, lines, x_label="", y_label=ctx.short(name, 40), stacked=stacked, horizontal=len(sides) > 8 or max(map(len, sides)) > 18, decimals=places),
                           headline=headline, description=f"{'A line' if along else 'Bars stacked' if stacked else 'Bars side by side'} for {'each group' if along else 'the groups'} of {ctx.short(over)}, over the {len(sides)} groups of {ctx.short(down)}.",
                           n=len(df)))
    return True, said


def _ends_early(ctx, res: Result, by: list[str]) -> None:
    """Three days of July add up to less than the whole of June."""
    for b in by:
        if note := not_whole(ctx, b):
            res.notice(note)


def _where_both_are(ctx, df: pd.DataFrame, names: list[str]) -> tuple[pd.DataFrame, str]:
    """The rows with a budget and what was spent of it. A year's budget has
    months still to come, with nothing spent yet: set beside the whole year's
    budget, every department would look far under it. And what to say of the rest."""
    both = df[names].notna().all(axis=1)
    if both.all() or not both.any():
        return df[both], ""
    called = [as_said(ctx.short(n), str)[0] for n in names]
    left = [(int((df[a].notna() & ~both).sum()), x, y) for a, x, y in ((names[0], *called), (names[1], *called[::-1]))]
    note = (" ".join(f"{fmt_n(n)} case{' has' if n == 1 else 's have'} a figure for {x} and none for {y}." for n, x, y in left if n)
               + f" {called[0]} and {called[1]} are set side by side over the {fmt_n(int(both.sum()))} with both.")
    return df[both], note


def _over_and_under(rows: list[dict], say) -> str:
    """Which went over their budget, and which are furthest under it."""
    over, under = (sorted((r for r in rows if way * r["gap"] > 0), key=lambda r: -abs(r["gap"])) for way in (1, -1))
    by = lambda r: f"“{r['g0']}” (by {say(abs(r['gap']))}" + (f", {fmt_num(100 * abs(r['gap']) / r['v0'], 1 if abs(r['gap']) < 0.1 * r['v0'] else 0)}%)" if r["v0"] > 0 else ")")
    return (f" {len(over)} of the {len(rows)} went over: {in_a_line([by(r) for r in over], 3)}." if over else " None went over.") + (f" Furthest under is {by(under[0])}." if under else "")


def _budget_by_two(ctx, res: Result, names: list[str], by: list[str]) -> bool:
    """How far each department was over or under its budget in each month:
    what was spent less the budget, one grouping down the side and the other
    across the top. False where that is not what these are."""
    names, of_a_budget = budget_first(ctx, names)
    if not of_a_budget:
        return False
    planned, spent = names
    df = ctx.frame([planned, spent, *by], numeric=[planned, spent], drop=False).dropna(subset=by)
    df, note = _where_both_are(ctx, df[df[names].notna().any(axis=1)], names)
    down, over = _which_way(ctx, df, by)
    tops, sides = ctx.levels(over, df[over]), ctx.levels(down, df[down])
    if len(df) < 2 or len(tops) > ACROSS or len(tops) < 2 or len(sides) < 2:
        return False
    df = df.assign(_gap=df[spent] - df[planned])
    each, by_side, by_top = (df.groupby(k, observed=True)[["_gap", planned]].sum() for k in ([down, over], down, over))
    labels = [ctx.label(n) for n in (planned, spent)]
    places = max(_decimals([float(v) for v in each["_gap"]], x) for x in labels)
    fmt, say = _to(places), as_said(ctx.short(planned), lambda v: fmt_num(v, places))[1]
    gap = lambda s, t: float(each["_gap"][(s, t)]) if (s, t) in each.index else None
    whole = float(df["_gap"].sum())
    rows = [{"g0": ctx.vlabel(down, s), **{f"v{i}": gap(s, t) for i, t in enumerate(tops)}, "all": float(by_side["_gap"][s])} for s in sides]
    foot = {"g0": "Total", **{f"v{i}": float(by_top["_gap"][t]) for i, t in enumerate(tops)}, "all": whole, "_total": True}
    called = [as_said(ctx.short(n), str)[0] for n in (planned, spent)]
    res.table(f"{called[1]} less {called[0]}, by {ctx.short(down)} and {ctx.short(over)}", [col("g0", ctx.short(down), "text"), *(col(f"v{i}", ctx.vlabel(over, t), fmt) for i, t in enumerate(tops)), col("all", "Total", fmt)], [*rows, foot],
              [f"Above 0 is over the {called[0].lower()}, and below 0 is under it."])
    budget = float(df[planned].sum())
    share = f" ({fmt_num(100 * abs(whole) / budget, 1)}%)" if budget > 0 else ""
    said = f"Altogether, {called[1]} is {say(abs(whole))}{share} {'over' if whole > 0 else 'under'} {called[0]}." if round(whole, places) else f"Altogether, {called[1]} is the same as {called[0]}."
    if not len(over_it := each["_gap"][each["_gap"] > 0]):
        said += " Nothing went over." if round(whole, places) else ""
    else:
        s, t = over_it.idxmax()
        said += f" It went furthest over for “{ctx.vlabel(down, s)}” and “{ctx.vlabel(over, t)}”, by {say(float(over_it.max()))}."
        # Departments go over a budget, months do not: the one that is not months is told of.
        whose, ends = (over, by_top) if calendar([ctx.vlabel(down, s) for s in sides]) else (down, by_side)
        lines = ends["_gap"][ends["_gap"] > 0].sort_values(ascending=False)
        if len(lines) and round(float(lines.iloc[0]), places):
            said += f" By {ctx.short(whose)}, {len(lines)} of the {len(ends)} went over: {in_a_line([f'“{ctx.vlabel(whose, s)}” (by {say(float(v))})' for s, v in lines.items()], 3)}."
        else:
            said += f" By {ctx.short(whose)}, none of the {len(ends)} went over."
    res.plain(said)
    if note:
        res.notice(note)
    return True


def _added_up(ctx, res: Result, rows: list[dict], names: list[str], by: str, short: list[str], series: list[str], unit: str, o: dict, of_a_budget: bool = False, several: int = 0) -> None:
    """Budget beside actual, or this year beside last, for each thing: what
    each comes to, and of two, how far the second is from the first."""
    keys, labels = [f"v{i}" for i in range(len(names))], [r["g0"] for r in rows]
    sums = [math.fsum(r[k] for r in rows if r[k] is not None) for k in keys]
    places = _decimals([r[k] for r in rows for k in keys if r[k] is not None], short[0])
    total = {"g0": "Total", **dict(zip(keys, sums)), "_total": True}
    cols = [col("g0", ctx.short(by), "text")] + [col(k, s, _to(places)) for k, s in zip(keys, short)]
    pair = len(names) == 2
    both = [r for r in rows if pair and r["v0"] is not None and r["v1"] is not None]
    if pair:
        of = all(r["v0"] >= 0 for r in both) and sums[0] > 0
        for r in (*both, total):
            r["gap"] = r["v1"] - r["v0"]
            r["of"] = 100 * r["v1"] / r["v0"] if of and r["v0"] > 0 else None
        cols += [col("gap", "Difference", _to(places))] + ([col("of", f"{series[1]} as a share of {series[0]}", "pct")] if of else [])
    say = as_said(short[0], lambda x: fmt_num(x, places))[1]
    called = [as_said(s, str)[0] for s in short]
    res.table(f"{in_a_line(series) if len(series) < 4 else f'{len(series)} figures'} by {ctx.short(by)}", cols, [*rows, total], [])
    if not pair:
        res.plain(f"Added together, {in_a_line([f'{s} comes to {say(x)}' for s, x in zip(called, sums)])}.")
        headline = f"{series[int(np.argmax(sums))]} adds up to the most, {say(max(sums))}" if max(sums) > min(sums) else f"Each adds up to {say(sums[0])}"
    else:
        gap = total["gap"]
        share = f" ({fmt_num(abs(100 * gap / sums[0]), 1 if abs(gap) < 0.1 * sums[0] else 0)}%)" if sums[0] > 0 else ""
        apart = f"{say(abs(gap))}{share} {'more' if gap > 0 else 'less'}" if gap else "the same"
        most = max(both, key=lambda r: abs(r["gap"]), default=None)
        up, down = sum(r["gap"] > 0 for r in both), sum(r["gap"] < 0 for r in both)
        res.plain(f"Added together, {called[0]} comes to {say(sums[0])} and {called[1]} to {say(sums[1])}, which is {apart}."
                  + (_over_and_under(both, say) if of_a_budget and up + down else "") if of_a_budget else f"Added together, {called[0]} comes to {say(sums[0])} and {called[1]} to {say(sums[1])}, which is {apart}."
                  + (f" {series[1]} is higher than {series[0]} for {up or 'none'} of the {len(both)} and lower for {down or 'none'}. The widest gap is at “{most['g0']}”: {say(most['v0'])} and {say(most['v1'])}." if most and most["gap"] else ""))
        headline = f"{series[1]} comes to {apart if gap else 'the same'} {'than' if gap else 'as'} {series[0]}"
    if o["chart"]:
        res.chart(told(bar_chart(f"{in_a_line(series) if len(series) < 4 else 'Figures'} for each {ctx.short(by)}", labels, [{"name": s, "values": [r[k] for r in rows]} for s, k in zip(series, keys)],
                                 y_label=unit, horizontal=max(map(len, labels)) > 18 or len(labels) > 8, decimals=places),
                       headline=headline, description=f"Bars side by side for {in_a_line(series)}, over the {len(rows)} {'groups' if several else 'cases'} of {ctx.short(by)}.", n=several or len(rows)))


def _most_and_least(shown: list[dict], whose, of, say) -> str:
    """Who had the most of what was added up and who the least, with whoever
    is level with them: two who scored 12 are both named, and seven who
    scored none are counted."""
    ends = [[r for r in shown if r["sum"] == f(x["sum"] for x in shown)] for f in (max, min)]
    if ends[0][0]["sum"] == ends[1][0]["sum"]:
        return ""
    most, least = (f"is from {whose(e[0])} ({of(e[0])})" if len(e) == 1 else f"is from {in_a_line([whose(r) for r in e])} ({say(e[0]['sum'])} each)" if len(e) <= 3 else "" for e in ends)
    if not most:
        return f" {len(ends[0])} are level on the most, {say(ends[0][0]['sum'])} each{f', and the least {least}' if least else ''}."
    return f" The most {most}" + (f" and the least {least[3:]}." if least else f", and {len(ends[1])} are level on the least, {say(ends[1][0]['sum'])} each.")


def _who_led(shown: list[dict], what: str, say) -> str:
    """A league table in words, where each has one figure: the first three
    places with whoever shares them, and the last. Empty where that would be a list."""
    if len(shown) < 5 or any(r["n"] != 1 for r in shown):
        return ""
    places: dict[str, list[str]] = {}
    for r in sorted(shown, key=lambda r: -r["mean"]):
        places.setdefault(say(r), []).append(f"“{r['g0']}”")
    said = [f"{in_a_line(who)} ({figure})" for figure, who in places.items()]
    if len(places) < 4 or len(next(iter(places.values()))) > 3:
        return ""
    first = next((i for i, who in enumerate(places.values()) if i > 2 or len(who) > 3), 3)
    return f"{what} is highest for {', then '.join(said[:first])}, and lowest for {said[-1]}." if len(list(places.values())[-1]) <= 3 else f"{what} is highest for {', then '.join(said[:first])}."


@procedure(
    "means", "compare", "Means", "What is the average of a measure in each group?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups", measures=CAT, types=("number", "text"), max=2, hint="A second one goes across the top of the table")],
    options=[Opt("order", "Order of the groups", "select", "coded", (("coded", "As they are coded"), ("mean", "By their mean, highest first"), ("total", "By what they add up to, highest first"))),
             Opt("total", "What each group adds up to, and its share of the whole", "check", False, hint="For what can be added together, such as money, hours or numbers of things. The chart then shows the totals"),
             Opt("anova", "ANOVA table and eta squared (first grouping variable)", "check", False), Opt("chart", "Bar chart of means", "check", True)],
    about="A table of means, counts and standard deviations by group. With two groupings, such as month and product, one goes down the side and the other across the top, with the totals or the averages of each at the ends, as in a pivot table.",
)
def means(ctx, slots, o):
    res = Result("Totals and means" if o["total"] else "Means")
    by = slots["by"]
    if len(by) == 1 and not o["anova"] and _side_by_side(ctx, res, slots["vars"], by[0], o):
        if o["total"]:
            _ends_early(ctx, res, by)
        res.code = ctx.code_intro(slots["vars"] + by) + f"print(df.set_index({by[0]!r})[{slots['vars']!r}])\n"
        return res
    if len(by) == 2 and o["total"] and not ctx.weighted:
        _budget_by_two(ctx, res, slots["vars"], by)
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name] + by, numeric=[name])
        rows = []
        for key, part in ctx.parts(df, by):
            key = key if isinstance(key, tuple) else (key,)
            d = describe_numbers(part[name].to_numpy(dtype="float64"), ctx.w(part) if ctx.weighted else None)
            rows.append({**{f"g{i}": ctx.vlabel(b, k) for i, (b, k) in enumerate(zip(by, key))}, **d})
        if o.get("order") in ("mean", "total") and len(by) == 1:
            first = "mean" if o["order"] == "mean" else "sum"
            rows.sort(key=lambda r: -r[first] if r.get(first) == r.get(first) and r.get(first) is not None else math.inf)
        single = len(rows) > 1 and all(r["n"] == 1 for r in rows)                # a budget with a row for each thing: nothing is averaged, so no average is uncertain
        steps = False
        if single and len(by) == 1 and not o["total"]:
            place = {ctx.vlabel(by[0], k): i for i, k in enumerate(_as_filed(ctx, by[0], df[by[0]]))}
            filed = sorted(rows, key=lambda r: place[r["g0"]])
            steps = got_through(ctx.label(by[0]), [r["g0"] for r in filed], [r["mean"] for r in filed])
            rows = filed if steps or o.get("order") == "coded" else rows
        if steps:
            for before, r in zip([None, *rows], rows):
                r["kept"], r["of_first"] = 100 * r["mean"] / before["mean"] if before and before["mean"] else None, 100 * r["mean"] / rows[0]["mean"]
        if not o["total"] and not single:       # a total is of the cases there are, and as good for three as for three hundred
            small_base_notice(res, ctx, by[-1], [" / ".join(str(r[f"g{i}"]) for i in range(len(by))) for r in rows], [r["n"] for r in rows], [r["eff"] for r in rows] if ctx.weighted else None)
        tot = describe_numbers(df[name].to_numpy(dtype="float64"), ctx.w(df) if ctx.weighted else None)
        whole = tot.get("sum") or 0.0
        shares = o["total"] and whole > 0 and all((r.get("sum") or 0) >= 0 for r in rows)        # with money going both ways there is no whole to take a share of
        if shares:
            for r in (*rows, tot):
                r["share"] = 100 * (r.get("sum") or 0) / whole
        ranked = shares and o["order"] == "total" and len(by) == 1 and len(rows) >= RANKED
        if ranked:                              # who brings the most in, and how much of it the first few are
            run = 0.0
            for r in rows:
                run += r["share"]
                r["running"] = min(run, 100.0)
        if o["total"]:                          # money with no name beside it is money all the same
            every = ctx.frame([name])
            nameless = every[~every.index.isin(df.index)]
            if len(nameless):
                add = float((nameless[name].astype("float64") * (ctx.w(nameless) if ctx.weighted else 1.0)).sum())
                res.notice(f"{fmt_n(len(nameless))} more case{'' if len(nameless) == 1 else 's'} {'has' if len(nameless) == 1 else 'have'} a value for {ctx.short(name)} and none for {' or '.join(ctx.short(b) for b in by)}. "
                           f"{'It adds' if len(nameless) == 1 else 'They add'} up to {fmt_num(add, 0 if add.is_integer() else 2)}, which is not in the table.")
        crossed, each_alone = _crossed(ctx, res, df, name, by, rows, tot, o) if len(by) == 2 else (False, "")
        rows.append({"g0": "Total", **tot, "_total": True})
        cols = ([col(f"g{i}", ctx.short(b), "text", merge=(i == 0 and len(by) > 1)) for i, b in enumerate(by)] + [col("n", "N", "int")] + ([col("eff", "Effective n", "int")] if ctx.weighted else [])
                + ([col("sum", "Adds up to", _to(_decimals([r["sum"] for r in rows if r.get("sum") is not None], ctx.label(name))))] if o["total"] else []) + ([col("share", "Share of the whole", "pct")] if shares else []) + ([col("running", "Running share", "pct")] if ranked else []) + [col("mean", "Mean"), col("sd", "Std. deviation"), *([] if ranked else [col("se", "Std. error")]), col("median", "Median"), col("min", "Minimum", "auto"), col("max", "Maximum", "auto")])
        if single and not o["total"]:           # one figure each, and their average at the foot
            cols, rows[-1]["g0"] = [c for c in cols if c["key"].startswith("g")] + [col("mean", "Value", "auto")], "Their average"
        if steps:                               # an average of the steps would mean nothing
            cols, rows = [*cols, col("kept", "Of the step before", "pct"), col("of_first", "Of the first", "pct")], rows[:-1]
        res.table(f"{ctx.label(name)} by {' and '.join(ctx.short(b) for b in by)}{', in full' if crossed else ''}", cols, rows, [weights_note(ctx, len(df), ctx.w(df) if ctx.weighted else None)])
        if steps:
            rows.append({"g0": "Total", **tot, "_total": True})
        if len(by) == 1 and not o["total"] and not single and (said := as_sound(ctx, name, [(str(ctx.vlabel(by[0], k[0] if isinstance(k, tuple) else k)), g[name].to_numpy(dtype="float64")) for k, g in ctx.parts(df, by)])):
            res.notice(said)
        # Whether the groups differ at all: for the table when it is asked for, and for what the chart may claim.
        levels = ctx.levels(by[0], df[by[0]])
        enough = len(levels) > 1 and (survey.design_df(ctx.w(df)) if ctx.weighted else len(df) - 1) >= len(levels)
        a = oneway_anova(df[name].to_numpy(dtype="float64"), df[by[0]].to_numpy(), None) if enough else None
        varies = bool(a and a["ssb"] + a["ssw"] > 0)
        found, refused = None, f"No ANOVA: {ctx.short(by[0])} has {len(levels)} groups, and with a weight on this takes up to 50."
        if ctx.weighted and varies and len(levels) <= 50:
            try:
                found = weighted_test(ctx, df, name, by[0])
            except Problem as e:                # the means stand without a test of them
                refused = str(e)
        p = found[2][3] if found else a["p"] if varies and not ctx.weighted else math.nan
        if o["anova"]:
            if not enough:
                res.notice(f"No ANOVA: {ctx.short(by[0])} has {'only one group' if len(levels) < 2 else 'too many groups for so few cases'} here, so there is nothing to compare.")
            elif not varies:
                # Nothing varies, so there is no F to show: say so rather than print an empty table.
                res.notice(f"No ANOVA: {ctx.short(name)} has the same value for every case here, so there is nothing for a test to work with.")
            elif found:
                weighted_test_table(res, f"{ctx.short(name)}: do the groups differ?", found)
            elif ctx.weighted:
                res.notice(refused)
            else:
                res.table(f"{ctx.short(name)}: ANOVA table", ANOVA_COLS, anova_rows(a), [f"Eta squared = {a['eta2']:.3f}"])
        shown = [r for r in rows[:-1] if r.get("mean") is not None and r["mean"] == r["mean"]]
        top, low = (max(shown, key=lambda r: r["mean"]), min(shown, key=lambda r: r["mean"])) if shown else (None, None)
        whose = lambda r: " and ".join(f"“{r[f'g{i}']}”" for i in range(len(by)))
        fig = in_step([r.get("sd") for r in shown], [r["mean"] for r in shown])
        if single and all(float(r["mean"]).is_integer() for r in shown):
            fig = lambda x: fmt_num(x, 0)
        if o["total"] and shown:
            most, least = max(shown, key=lambda r: r["sum"]), min(shown, key=lambda r: r["sum"])
            places = _decimals([r["sum"] for r in shown], ctx.label(name))
            what, say = as_said(ctx.short(name), lambda x: fmt_num(x, places))
            of = lambda r: f"{say(r['sum'])}{', ' + _share_of(r['share']) if shares else ''}"
            res.plain(f"Added together, {what} comes to {say(whole)} over {fmt_n(tot['n'])} cases{in_and_out(ctx.short(name), df[name].astype('float64') * (ctx.w(df) if ctx.weighted else 1.0), say)}." + _most_and_least(shown, whose, of, say))
        head = min(10, len(shown) // 3)
        if ranked and most["sum"] > least["sum"]:
            half = next(i for i, r in enumerate(shown, 1) if r["running"] >= 50 - 1e-9)
            res.plain(f"The {head} highest of the {len(shown)} come to {_share_of(shown[head - 1]['running'])} of it. " + (f"Half of it comes from the first {half}." if half > 1 else f"More than half of it comes from “{shown[0]['g0']}” alone."))
        if steps:
            worst = min(range(1, len(shown)), key=lambda i: shown[i]["kept"] if shown[i]["kept"] is not None else 101)
            through = f"{fmt_num(shown[-1]['of_first'], 1 if shown[-1]['of_first'] < 10 else 0)}%"
            res.plain(f"Of the {fig(shown[0]['mean'])} at {whose(shown[0])}, {fig(shown[-1]['mean'])} ({through}) got as far as {whose(shown[-1])}. "
                      f"The most were lost between {whose(shown[worst - 1])} and {whose(shown[worst])}, where {fmt_num(100 - shown[worst]['kept'], 0)}% went no further.")
        elif len(shown) > 1 and not (o["total"] and all(r["n"] == 1 for r in shown)):            # the average of one is itself
            what, say = as_said(ctx.short(name), fig)
            sound = [r for r in shown if r["n"] >= 5]                       # the highest average of 130 donors is that of whoever gave once, and gave a lot
            few_left = o["total"] and len(shown) >= RANKED and 2 <= len(sound) < len(shown)
            if few_left:
                top, low = max(sound, key=lambda r: r["mean"]), min(sound, key=lambda r: r["mean"])
            res.plain(f"Among the {len(sound)} with 5 cases or more, the average was highest for {whose(top)} ({say(top['mean'])}) and lowest for {whose(low)} ({say(low['mean'])})." if few_left and fig(top["mean"]) != fig(low["mean"]) else
                      league if o.get("order") == "mean" and len(by) == 1 and (league := _who_led(shown, what, lambda r: say(r["mean"]))) else
                      f"Each group is a single case, so there is nothing to average or test. {what} runs from {say(low['mean'])} for {whose(low)} to {say(top['mean'])} for {whose(top)}." if all(r["n"] == 1 for r in shown) else
                      f"On average, {what} was {say(top['mean'])} in every group." if fig(top["mean"]) == fig(low["mean"]) else
                      f"On average, {what} was highest for {whose(top)} ({say(top['mean'])}) and lowest for {whose(low)} ({say(low['mean'])}).{(' ' + chance(p, slight=bool(varies and a['eta2'] < ETA_CUTS[0]))).rstrip() if len(by) == 1 else ''}")
        if crossed and each_alone:
            res.plain(each_alone)
        if o["chart"] and o["total"] and len(by) == 1 and (len(rows) <= 61 or ranked) and shown:
            drawn = shown[:TOP] if ranked and len(shown) > 30 else rows[:-1]            # a bar for each of 170 donors is no picture
            only = f", the {TOP} highest of {len(shown)}" if len(drawn) < len(shown) else ""
            res.chart(told(bar_chart(f"{ctx.short(name)} by {ctx.short(by[0])}, added together{only}", [r["g0"] for r in drawn], [{"name": "Adds up to", "values": [r["sum"] for r in drawn]}],
                                     y_label=ctx.short(name, 40), decimals=places, horizontal=ranked and not calendar([r["g0"] for r in drawn])),
                           headline=f"{head} of the {len(shown)} make up {_share_of(shown[head - 1]['running'])} of {ctx.short(name)}" if only else f"{ctx.short(name)} adds up to {fmt_num(whole, places)}" + (f", with “{most['g0']}” highest" if most["sum"] > least["sum"] and sum(r["sum"] == most["sum"] for r in shown) == 1 else ""),
                           description=f"A bar chart of what {ctx.short(name)} adds up to for {f'the {TOP} highest groups' if only else 'each group'} of {ctx.short(by[0])}: "
                                       + listed(sorted(((r["g0"], r["sum"]) for r in shown), key=lambda x: -x[1]), suffix="", decimals=places) + ".",
                           n=sum(r.get("n") or 0 for r in rows[:-1])))
        elif o["chart"] and not o["total"] and len(by) == 1 and len(rows) <= 31:
            mean_of = "" if single else "Mean of "
            res.chart(told(bar_chart(f"{mean_of}{ctx.short(name)} by {ctx.short(by[0])}", [r["g0"] for r in rows[:-1]], [{"name": "Value" if single else "Mean", "values": [r["mean"] for r in rows[:-1]]}],
                                     y_label=f"{mean_of}{ctx.short(name, 40)}", decimals=0 if single and all(float(r["mean"]).is_integer() for r in shown) else 2, errors=None if single else [[[r.get("ci_lo"), r.get("ci_hi")] for r in rows[:-1]]]),
                           headline=(f"{through} of those at {whose(shown[0])} got as far as {whose(shown[-1])}" if steps
                                     else f"{ctx.short(name)} ran from {fig(low['mean'])} for “{low['g0']}” to {fig(top['mean'])} for “{top['g0']}”" if single and top and fig(top["mean"]) != fig(low["mean"])
                                     else f"{ctx.short(name)} was highest on average for “{top['g0']}”" if len(shown) > 1 and significant(p)
                                     else f"No clear difference in {ctx.short(name)} between the groups of {ctx.short(by[0])}" if len(shown) > 1 and p == p
                                     else f"The mean of {ctx.short(name)} was {fig(top['mean'])} in every group" if len(shown) > 1 and fig(top["mean"]) == fig(low["mean"])
                                     else f"The mean of {ctx.short(name)} ran from {fig(low['mean'])} for “{low['g0']}” to {fig(top['mean'])} for “{top['g0']}”" if len(shown) > 1
                                     else f"The mean of {ctx.short(name)} was {fig(top['mean'])} for “{top['g0']}”" if top
                                     else f"No group had a mean of {ctx.short(name)}"),
                           description=(f"A bar chart of {ctx.short(name)} for each {ctx.short(by[0])}: " if single else f"A bar chart of the mean of {ctx.short(name)} for each group of {ctx.short(by[0])}, with 95% confidence intervals: ")
                                       + listed(sorted(((r["g0"], r["mean"]) for r in shown), key=lambda x: -x[1]), suffix="", fig=fig) + ".",
                           n=sum(r.get("n") or 0 for r in rows[:-1])))
    if o["total"]:
        _ends_early(ctx, res, by)
    res.code = ctx.code_intro(slots["vars"] + by) + f"print(df.groupby({by!r})[{slots['vars']!r}].agg(['count', {"'sum', " if o['total'] else ''}'mean', 'std']))\n" + (
        f"print(df.pivot_table(index={by[0]!r}, columns={by[1]!r}, values={slots['vars']!r}, aggfunc={'sum' if o['total'] else 'mean'!r}, margins=True))\n" if len(by) == 2 else "") + (
        f"from scipy import stats\nprint(stats.f_oneway(*[g[{slots['vars'][0]!r}].dropna() for _, g in df.groupby({by[0]!r})]))\n" if o["anova"] else "")
    return res


# ---------------------------------------------------------------- t-tests

@procedure(
    "ttest_one", "compare", "One-sample t-test", "Is the average different from a value you name?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None)],
    options=[Opt("value", "Compare with", "number", 0.0, hint="The value the mean is tested against"),
             Opt("chart", "Chart of each mean with its 95% interval, beside that value", "check", True)],
)
def ttest_one(ctx, slots, o):
    res = Result("One-sample t-test")
    mu = o["value"]
    rows, tests = [], []
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name], numeric=[name])
        x = df[name].to_numpy(dtype="float64")
        if len(x) < 2 or np.ptp(x) == 0:
            res.notice(f"{name} needs at least two cases that differ.", "warn")
            continue
        d = describe_numbers(x, ctx.w(df) if ctx.weighted else None)
        t = (d["mean"] - mu) / d["se"]
        dfree = int(d["dof"])
        p = float(2 * stats.t.sf(abs(t), dfree))
        h = stats.t.ppf(0.975, dfree) * d["se"]
        dz = (d["mean"] - mu) / d["sd"]
        rows.append({"variable": ctx.short(name), **d})
        tests.append({"variable": ctx.short(name), "t": t, "df": dfree, "p": p, "diff": d["mean"] - mu, "lo": d["mean"] - mu - h, "hi": d["mean"] - mu + h, "d": dz})
        fig = in_step([d["sd"]])
        res.sentence(f"The mean of {ctx.short(name)} (M = {fig(d['mean'])}, SD = {fig(d['sd'])}) was " + (f"significantly {direction(d['mean'], mu)}" if significant(p) else "not significantly different from")
                     + f" {as_named(mu)}, t({dfree}) = {fmt_num(t)}, {fmt_p(p)}, d = {fmt_num(dz)}.")
        what, say = as_said(ctx.short(name), fig)
        res.plain(f"On average, {what} was {say(d['mean'])}, against the {as_said(ctx.short(name), as_named)[1](mu)} you named. {chance(p, slight=abs(dz) < D_CUTS[0])}")
    res.blocks[0:0] = Result("").table("Statistics", [col("variable", "", "text"), col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error")], rows, [weights_note(ctx, max((r["n"] for r in rows), default=0))]).table(
        f"Test against {as_named(mu)}", [col("variable", "", "text"), col("t", "t"), col("df", "df", "int"), col("p", "p (two-sided)", "p"), col("diff", "Mean difference"), col("lo", "95% CI from"), col("hi", "to"), col("d", "Cohen's d", "num3")], tests,
        ["With a weight on, the mean and its standard error are the survey estimates." if ctx.weighted else ""]).blocks
    if o["chart"] and tests:
        shown = [{"label": r["variable"], "est": r["mean"], "lo": mu + t["lo"], "hi": mu + t["hi"], "n": r["n"]} for r, t in zip(rows, tests)]
        apart = [(r, t) for r, t in zip(rows, tests) if significant(t["p"])]
        res.chart(told(dot_chart(f"Mean{'s' if len(shown) > 1 else ''} against {as_named(mu)}", shown, x_label="Mean", ref={"value": mu, "label": f"{as_named(mu)}, the value tested against"}),
                       headline=(f"The mean of {rows[0]['variable']} was {direction(rows[0]['mean'], mu)} {as_named(mu)}" if len(shown) == 1 and apart
                                 else f"The mean of {rows[0]['variable']} was not clearly different from {as_named(mu)}" if len(shown) == 1
                                 else f"{len(apart)} of the {len(shown)} means {'was' if len(apart) == 1 else 'were'} clearly different from {as_named(mu)}" if apart
                                 else f"No mean was clearly different from {as_named(mu)}"),
                       description=f"Each mean as a dot with its 95% confidence interval, beside a dashed line at {as_named(mu)}: "
                                   + ", ".join("{} {} ({} to {})".format(r["label"], *map(in_step([d["sd"]]), (r["est"], r["lo"], r["hi"]))) for r, d in zip(shown[:6], rows)) + (" and more" if len(shown) > 6 else "") + ".",
                       n=rows[0]["n"] if len(shown) == 1 else None))
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"]) + f"from scipy import stats\nprint(stats.ttest_1samp(df[{n0!r}].dropna(), {mu!r}))\n"
    return res


_MONEY = re.compile(r"[£$€¥₹₦₪₩₺₱₫₽₴₵฿]|(?<![a-z])(pay|salar(y|ies)|incomes?|wages?|earnings?|prices?|costs?|spend(ing)?|spent|revenue|sales|donations?|gifts?|fees?|rents?|bills?|bonus)(?![a-z])", re.I)


def less_by(label: str, least: float, one: tuple[float, str], other: tuple[float, str]) -> str:
    """How much less one average is than the other as a percentage, which is
    how a gap in pay or prices is talked about. Only of money that never
    falls below nothing, as 13% less of a loss, or of a rating, means nothing."""
    (low, who), (high, _) = sorted((one, other))
    if not _MONEY.search(label.replace("_", " ")) or least < 0 or low <= 0 or (gap := round(100 * (1 - low / high))) < 1:
        return ""
    return f", which is {gap}% less for “{who}”"


@procedure(
    "ttest_independent", "compare", "Independent-samples t-test", "Do two groups differ on a measure?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", measures=CAT, types=("number", "text"))],
    options=[Opt("group1", "First group (leave empty if there are only two)", "text", "", levels_of="by"), Opt("group2", "Second group", "text", "", levels_of="by"),
             Opt("chart", "Bar chart of the two means", "check", True),
             Opt("estimation", "Estimation plot: each group's cases, then the difference with its 95% interval", "check", False,
                 hint="Shows every case (a random 300 in a larger group), each group's mean and interval, and the difference between the means on an axis of its own, so its size can be read against zero.")],
    about="Compares the means of two separate groups. Welch's version, which does not assume equal spread, is the one to read unless Levene's test says the spreads are alike.",
)
def ttest_independent(ctx, slots, o):
    res = Result("Independent-samples t-test")
    by, pair = slots["by"][0], None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        a, b = two_groups(ctx, df, by, o["group1"], o["group2"])
        pair = pair or (plain_code(a), plain_code(b))       # for the code, which shows the first measure
        df = df[df[by].isin([a, b])]
        x1, x2 = df.loc[df[by] == a, name].to_numpy(dtype="float64"), df.loc[df[by] == b, name].to_numpy(dtype="float64")
        if min(len(x1), len(x2)) < 2:
            res.notice(f"{name}: each group needs at least two cases.", "warn")
            continue
        if np.ptp(x1) == 0 and np.ptp(x2) == 0:
            res.notice(f"{ctx.short(name)} was {fmt_num(float(x1[0]))} for everyone in “{ctx.vlabel(by, a)}” and {fmt_num(float(x2[0]))} for everyone in “{ctx.vlabel(by, b)}”. "
                       "It does not vary within either group, so there is nothing for a test to work with.")
            continue
        la, lb = ctx.vlabel(by, a), ctx.vlabel(by, b)
        # The first group named comes first, whatever order the codes sort in: the difference, d and the sentence all read first minus second.
        rows = sorted(group_table(ctx, df, name, by, ctx.weighted), key=lambda r: r["_level"] != a)
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text"), col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error")], rows, [weights_note(ctx, len(df))])
        m1, m2, s1, s2 = rows[0]["mean"], rows[1]["mean"], rows[0]["sd"], rows[1]["sd"]
        d, g = cohens_d(m1, m2, s1, s2, len(x1), len(x2))
        if ctx.weighted:
            X = np.column_stack([np.ones(len(df)), (df[by] == a).to_numpy(dtype="float64")])
            f = fit_ols(df[name].to_numpy(dtype="float64"), X, ctx.w(df))
            t, p = f.t_test(1)
            lo, hi = f.ci(1)
            res.table("Test", [col("test", "", "text"), col("t", "t"), col("df", "df", "num1"), col("p", "p (two-sided)", "p"), col("diff", "Mean difference"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to")],
                      [{"test": "Design-based t-test", "t": t, "df": f.df_resid, "p": p, "diff": f.beta[1], "se": f.se[1], "lo": lo, "hi": hi}],
                      ["With a weight on, the difference is tested by a weighted regression with standard errors that allow for the weighting (R: survey::svyttest)."])
            dfree, main_t, main_p, kind = f.df_resid, t, p, "design-based t"
            main_ci = (lo, hi)
        else:
            lev = stats.levene(x1, x2, center="mean")
            st = stats.ttest_ind(x1, x2, equal_var=True)
            we = stats.ttest_ind(x1, x2, equal_var=False)
            ci_s, ci_w = st.confidence_interval(0.95), we.confidence_interval(0.95)
            se_s = math.sqrt(((len(x1) - 1) * s1 ** 2 + (len(x2) - 1) * s2 ** 2) / (len(x1) + len(x2) - 2) * (1 / len(x1) + 1 / len(x2)))
            se_w = math.sqrt(s1 ** 2 / len(x1) + s2 ** 2 / len(x2))
            res.table("Test", [col("test", "", "text"), col("t", "t"), col("df", "df", "num1"), col("p", "p (two-sided)", "p"), col("diff", "Mean difference"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to")], [
                {"test": "Welch (equal variances not assumed)", "t": float(we.statistic), "df": float(we.df), "p": float(we.pvalue), "diff": m1 - m2, "se": se_w, "lo": float(ci_w.low), "hi": float(ci_w.high)},
                {"test": "Student (equal variances assumed)", "t": float(st.statistic), "df": float(st.df), "p": float(st.pvalue), "diff": m1 - m2, "se": se_s, "lo": float(ci_s.low), "hi": float(ci_s.high)}],
                [f"Levene's test for equal variances: F(1, {len(x1) + len(x2) - 2}) = {lev.statistic:.3f}, {fmt_p(float(lev.pvalue))}. "
                 + ("The spreads differ, so read Welch's line." if lev.pvalue < 0.05 else "The spreads are similar; the two lines agree closely, and Welch's is safe either way.")])
            dfree, main_t, main_p, kind = float(we.df), float(we.statistic), float(we.pvalue), "Welch's t"
            main_ci = (float(ci_w.low), float(ci_w.high))
        res.table("Effect size", [col("measure", "", "text"), col("value", "Value", "num3")], [{"measure": "Cohen's d", "value": d}, {"measure": "Hedges' g", "value": g}], ["About 0.2 is small, 0.5 medium, 0.8 large." + (" Unweighted group sizes are used." if ctx.weighted else "")])
        size = size_word(d, D_CUTS)
        fig = in_step([s1, s2], [m1, m2])
        what, say = as_said(ctx.short(name), fig)
        res.plain(f"On average, {what} was {say(m1)} for “{la}” and {say(m2)} for “{lb}”{less_by(f'{ctx.label(name)} {name}', min(x1.min(), x2.min()), (m1, la), (m2, lb)) if significant(main_p) else ''}. {chance(main_p, slight=abs(d) < D_CUTS[0])}")
        if significant(main_p):
            res.sentence(f"{ctx.short(name)} was significantly {direction(m1, m2).replace(' than', '')} for “{la}” (M = {fig(m1)}, SD = {fig(s1)}) than for “{lb}” (M = {fig(m2)}, SD = {fig(s2)}), "
                         f"{kind}({fmt_num(dfree, 1) if dfree % 1 else int(dfree)}) = {fmt_num(main_t)}, {fmt_p(main_p)}, d = {fmt_num(d)} (a {size} difference).")
        else:
            res.sentence(f"There was no significant difference in {ctx.short(name)} between “{la}” (M = {fig(m1)}, SD = {fig(s1)}) and “{lb}” (M = {fig(m2)}, SD = {fig(s2)}), "
                         f"{kind}({fmt_num(dfree, 1) if dfree % 1 else int(dfree)}) = {fmt_num(main_t)}, {fmt_p(main_p)}, d = {fmt_num(d)}.")
        if o["chart"]:
            res.chart(told(bar_chart(f"Mean of {ctx.short(name)} by {ctx.short(by)}", [la, lb], [{"name": "Mean", "values": [m1, m2]}], y_label=f"Mean of {ctx.short(name, 40)}", decimals=2,
                                     errors=[[[rows[0].get("ci_lo"), rows[0].get("ci_hi")], [rows[1].get("ci_lo"), rows[1].get("ci_hi")]]]),
                           headline=(f"{ctx.short(name)} was {'higher' if m1 > m2 else 'lower'} for “{la}” than for “{lb}”" if significant(main_p)
                                     else f"No clear difference in {ctx.short(name)} between “{la}” and “{lb}”"),
                           description=f"Two bars with 95% confidence intervals: the mean of {ctx.short(name)} is {fig(m1)} for “{la}” and {fig(m2)} for “{lb}” ({fmt_p(main_p)}).",
                           n=(rows[0].get("n") or 0) + (rows[1].get("n") or 0)))
        if o["estimation"]:
            diff_label = f"“{la}” minus “{lb}”"
            res.chart(told(estimation_chart(f"{ctx.short(name)}: “{la}” and “{lb}”, and the difference", [
                {"name": la, "values": x1, "mean": m1, "lo": rows[0].get("ci_lo"), "hi": rows[0].get("ci_hi"), "n": rows[0].get("n")},
                {"name": lb, "values": x2, "mean": m2, "lo": rows[1].get("ci_lo"), "hi": rows[1].get("ci_hi"), "n": rows[1].get("n")}],
                {"label": diff_label, "est": m1 - m2, "lo": main_ci[0], "hi": main_ci[1]}, y_label=ctx.short(name, 40)),
                headline=(f"“{la}” scored {fig(abs(m1 - m2))} {'higher' if m1 > m2 else 'lower'} on {ctx.short(name)} than “{lb}”" if significant(main_p)
                          else f"The difference in {ctx.short(name)} between “{la}” and “{lb}” could be zero"),
                description=(f"Each case of {ctx.short(name)} as a point for “{la}” and “{lb}”, with each group's mean and 95% interval; then the difference, {diff_label}, "
                             f"of {fig(m1 - m2)} with a 95% interval from {fig(main_ci[0])} to {fig(main_ci[1])} ({kind}), which "
                             + ("does not include zero." if main_ci[0] > 0 or main_ci[1] < 0 else "includes zero.")),
                n=(rows[0].get("n") or 0) + (rows[1].get("n") or 0)))
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"] + [by]) + f"from scipy import stats\ngroups = [df.loc[df[{by!r}] == g, {n0!r}].dropna() for g in {pair!r}]\nprint(stats.levene(*groups, center='mean'))\nprint(stats.ttest_ind(groups[0], groups[1], equal_var=False))  # Welch\n"
    return res


@procedure(
    "ttest_paired", "compare", "Paired-samples t-test", "Did the same people score differently on two occasions or two measures?",
    slots=[Slot("first", "First measure", measures=MEASURE), Slot("second", "Second measure", measures=MEASURE)],
    options=[Opt("chart", "Bar chart of the two means", "check", True),
             Opt("slope", "Slope chart: each case's two values joined by a line", "check", False,
                 hint="Shows how each case moved from the first measure to the second (a random 200 in a larger file), coloured by whether it went up or down, with the two means and their intervals.")],
)
def ttest_paired(ctx, slots, o):
    res = Result("Paired-samples t-test")
    a, b = slots["first"][0], slots["second"][0]
    if a == b:
        raise Problem("Choose two different variables.")
    df = ctx.frame([a, b], numeric=[a, b])
    x, y = df[a].to_numpy(dtype="float64"), df[b].to_numpy(dtype="float64")
    diff = x - y
    if len(diff) < 2 or np.ptp(diff) == 0:
        raise Problem("This needs at least two cases whose two values differ by different amounts.")
    w = ctx.w(df) if ctx.weighted else None
    da, db, dd = describe_numbers(x, w), describe_numbers(y, w), describe_numbers(diff, w)
    res.table("Paired statistics", [col("variable", "", "text"), col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error")],
              [{"variable": ctx.short(a), **da}, {"variable": ctx.short(b), **db}], [weights_note(ctx, len(df))])
    r, rp = stats.pearsonr(x, y)
    t = dd["mean"] / dd["se"]
    dfree = int(dd["dof"])
    p = float(2 * stats.t.sf(abs(t), dfree))
    dz = dd["mean"] / dd["sd"]
    res.table("Paired differences", [col("pair", "", "text"), col("mean", "Mean difference"), col("sd", "Std. deviation"), col("se", "Std. error"), col("ci_lo", "95% CI from"), col("ci_hi", "to"), col("t", "t"), col("df", "df", "int"), col("p", "p (two-sided)", "p"), col("d", "Cohen's d", "num3")],
              [{"pair": f"{ctx.short(a, 30)} − {ctx.short(b, 30)}", **dd, "t": t, "df": dfree, "p": p, "d": dz}],
              [f"The two measures correlate r = {r:.3f} ({fmt_p(float(rp))})" + (", unweighted." if ctx.weighted else "."), "Cohen's d here is the mean difference divided by the standard deviation of the differences."])
    up, down = int((diff < 0).sum()), int((diff > 0).sum())
    first, second = ctx.short_pair(a, b)
    fig = in_step([da["sd"], db["sd"]], [da["mean"], db["mean"]])
    (first, second), much = all_said([first, second], fig)
    if beside := side_by_side([ctx.short(a), ctx.short(b)]):          # nobody went from tea to coffee
        averages = f"was {much(da['mean'])} for {first} and {much(db['mean'])} for {second}"
    else:
        of, (was, now) = of_one_thing([first, second])
        averages = f"{f'of {of} ' if of else ''}went from {of_which(much(da['mean']), was)} to {of_which(much(db['mean']), now)}"
    res.plain(f"For the same {fmt_n(len(diff))} cases, the average {averages}: {higher_or_lower(first, second, up, down, len(diff) - up - down, beside)}. {chance(p, slight=abs(dz) < D_CUTS[0])}")
    if significant(p):
        res.sentence(f"{ctx.short(a)} (M = {fig(da['mean'])}, SD = {fig(da['sd'])}) was significantly {direction(da['mean'], db['mean'])} {ctx.short(b)} (M = {fig(db['mean'])}, SD = {fig(db['sd'])}), "
                     f"t({dfree}) = {fmt_num(t)}, {fmt_p(p)}, d = {fmt_num(dz)} (a {size_word(dz, D_CUTS)} difference).")
    else:
        res.sentence(f"There was no significant difference between {ctx.short(a)} (M = {fig(da['mean'])}, SD = {fig(da['sd'])}) and {ctx.short(b)} (M = {fig(db['mean'])}, SD = {fig(db['sd'])}), t({dfree}) = {fmt_num(t)}, {fmt_p(p)}, d = {fmt_num(dz)}.")
    if o["chart"]:
        res.chart(told(bar_chart("Means of the two measures", [ctx.short(a, 40), ctx.short(b, 40)], [{"name": "Mean", "values": [da["mean"], db["mean"]]}], y_label="Mean", decimals=2,
                                 errors=[[[da.get("ci_lo"), da.get("ci_hi")], [db.get("ci_lo"), db.get("ci_hi")]]]),
                       headline=(f"{ctx.short(a)} was {direction(da['mean'], db['mean'])} {ctx.short(b)}" if significant(p) else f"No clear difference between {ctx.short(a)} and {ctx.short(b)}"),
                       description=f"Two bars with 95% confidence intervals: the mean of {ctx.short(a)} is {fig(da['mean'])} and of {ctx.short(b)} {fig(db['mean'])}, for the same {fmt_n(dfree + 1)} cases ({fmt_p(p)}).",
                       n=dfree + 1))
    if o["slope"]:
        sa, sb = ctx.short(a, 40), ctx.short(b, 40)
        c = slope_chart(f"{ctx.short(a)} and {ctx.short(b)}, case by case", [sa, sb], x, y,
                        [{"mean": da["mean"], "lo": da.get("ci_lo"), "hi": da.get("ci_hi")}, {"mean": db["mean"], "lo": db.get("ci_lo"), "hi": db.get("ci_hi")}], y_label="Value", words=ctx.words(a, b))
        k = c["counts"]
        res.chart(told(c, headline=(f"{ctx.short(b)} was {'lower' if dd['mean'] > 0 else 'higher'} than {ctx.short(a)} for most cases" if significant(p) and k["down" if dd["mean"] > 0 else "up"] > len(x) / 2
                                    else f"{ctx.short(b)} was higher for {fmt_n(k['up'])} cases and {ctx.short(a)} for {fmt_n(k['down'])}" if beside
                                    else f"{ctx.short(a)} to {ctx.short(b)}: {fmt_n(k['up'])} cases went up and {fmt_n(k['down'])} went down"),
                       description=(f"Each case as a line from its {sa} to its {sb}: {fmt_n(k['up'])} went up, {fmt_n(k['down'])} went down and {fmt_n(k['same'])} stayed the same. "
                                    f"The means, with 95% intervals, are {fig(da['mean'])} and {fig(db['mean'])}."),
                       n=len(x)))
    res.code = ctx.code_intro([a, b]) + f"from scipy import stats\npair = df[[{a!r}, {b!r}]].dropna()\nprint(stats.ttest_rel(pair[{a!r}], pair[{b!r}]))\n"
    return res


# ---------------------------------------------------------------- one-way ANOVA

ANOVA_COLS = [col("source", "", "text"), col("ss", "Sum of squares"), col("df", "df", "auto"), col("ms", "Mean square"), col("F", "F"), col("p", "p", "p"), col("eta", "Partial eta squared", "num3")]


def oneway_anova(y, g, w=None) -> dict:
    """The one-way analysis of variance table from raw values and groups."""
    y = np.asarray(y, dtype="float64")
    levels = pd.unique(g)
    k, n = len(levels), len(y)
    grand = y.mean()
    ssb = sum(len(y[g == l]) * (y[g == l].mean() - grand) ** 2 for l in levels)
    ssw = sum(((y[g == l] - y[g == l].mean()) ** 2).sum() for l in levels)
    dfb, dfw = k - 1, n - k
    F = (ssb / dfb) / (ssw / dfw) if dfw > 0 and ssw > 0 else float("nan")
    return {"ssb": float(ssb), "ssw": float(ssw), "dfb": dfb, "dfw": dfw, "F": float(F), "p": float(stats.f.sf(F, dfb, dfw)) if F == F else float("nan"),
            "eta2": float(ssb / (ssb + ssw)) if ssb + ssw > 0 else float("nan"), "omega2": float((ssb - dfb * ssw / dfw) / (ssb + ssw + ssw / dfw)) if dfw > 0 else float("nan")}


def weighted_test(ctx, df: pd.DataFrame, name: str, by: str):
    """What takes a one-way ANOVA's place with a weight on: a Wald test of
    the groups in a weighted regression (R: survey::regTermTest on svyglm).
    -> (the design matrix, the fit, (F, df1, df2, p)).

    A group of one case, or two groups with no spread of their own, leave
    the test nothing to judge their difference by. F would then be made of
    rounding, or come out beyond doubt, so this refuses."""
    refusal = (f"There is no test of {ctx.short(name)} between the groups of {ctx.short(by)}: a group has a single case, or two or more have the same value for every case. "
               "Combine small groups first, or leave them out.")
    if df[by].value_counts().min() == 1:            # one case has no spread, and its distance from the rest would come out as certain
        raise Problem(refusal)
    d = build_design(ctx, df, factors=[by], coding="sum")
    f = fit_ols(df[name].to_numpy(dtype="float64"), d.X, ctx.w(df))
    V = f.cov[np.ix_(d.terms[0].cols, d.terms[0].cols)]
    se = np.sqrt(np.diag(V))
    if not np.all(se > 0) or np.linalg.eigvalsh(V / np.outer(se, se))[0] < 1e-10:
        raise Problem(refusal)
    return d, f, f.wald(d.terms[0].cols)


def weighted_test_table(res, title: str, found) -> None:
    _, f, (F, q, dfe, p) = found
    res.table(title, [col("test", "", "text"), col("F", "F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p"), col("r2", "R squared", "num3")],
              [{"test": "Design-based Wald F", "F": F, "df1": q, "df2": dfe, "p": p, "r2": f.r2}],
              ["With a weight on, the groups are compared by a weighted regression with standard errors that allow for the weighting (R: survey::regTermTest on svyglm)."])


def anova_rows(a) -> list[dict]:
    return [{"source": "Between groups", "ss": a["ssb"], "df": a["dfb"], "ms": a["ssb"] / a["dfb"], "F": a["F"], "p": a["p"], "eta": a["eta2"]},
            {"source": "Within groups", "ss": a["ssw"], "df": a["dfw"], "ms": a["ssw"] / a["dfw"] if a["dfw"] else None},
            {"source": "Total", "ss": a["ssb"] + a["ssw"], "df": a["dfb"] + a["dfw"], "_total": True}]


def ranged(groups: list[np.ndarray], spread) -> list[dict]:
    """Every pair of groups compared by the studentized range.
    spread: two groups' (standard error of the difference, degrees of freedom)."""
    out, dfs = [], []
    for i, j in itertools.combinations(range(len(groups)), 2):
        se, dfree = spread(groups[i], groups[j])
        out.append({"i": i, "j": j, "diff": float(groups[i].mean() - groups[j].mean()), "se": float(se)})
        dfs.append(dfree)
    known = [n for n, pair in enumerate(out) if pair["se"] > 0]
    ps, widths = np.full(len(out), np.nan), np.full(len(out), np.nan)
    if known:
        se, dfs = np.array([out[n]["se"] for n in known]) / math.sqrt(2), np.array(dfs)[known]
        ps[known] = studentized.sf(np.array([abs(out[n]["diff"]) for n in known]) / se, len(groups), dfs)
        widths[known] = studentized.isf(0.05, len(groups), dfs) * se
    return [{**pair, "p": float(p), "lo": pair["diff"] - float(h), "hi": pair["diff"] + float(h)} for pair, p, h in zip(out, ps, widths)]


def games_howell(groups: list[np.ndarray]) -> list[dict]:
    def spread(a, b):
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        return math.sqrt(va + vb), (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1)) if va + vb > 0 else float("nan")

    return ranged(groups, spread)


def tukey(groups: list[np.ndarray], mse: float, dfw: int) -> list[dict]:
    return ranged(groups, lambda a, b: (math.sqrt(mse * (1 / len(a) + 1 / len(b))), dfw))


def bonferroni(groups: list[np.ndarray], mse: float, dfw: int) -> list[dict]:
    k = len(groups)
    m = k * (k - 1) // 2
    out = []
    for i, j in itertools.combinations(range(k), 2):
        a, b = groups[i], groups[j]
        se = math.sqrt(mse * (1 / len(a) + 1 / len(b)))
        diff = a.mean() - b.mean()
        p = min(1.0, float(2 * stats.t.sf(abs(diff / se), dfw)) * m)
        h = stats.t.ppf(1 - 0.05 / (2 * m), dfw) * se
        out.append({"i": i, "j": j, "diff": float(diff), "se": float(se), "p": p, "lo": float(diff - h), "hi": float(diff + h)})
    return out


def pair_table(res, title, labels, pairs, note):
    rows = [{"a": labels[p["i"]], "b": labels[p["j"]], **{k: p[k] for k in ("diff", "se", "p", "lo", "hi")}} for p in pairs]
    res.table(title, [col("a", "Group", "text", merge=True), col("b", "compared with", "text"), col("diff", "Mean difference"), col("se", "Std. error"), col("p", "Adjusted p", "p"), col("lo", "95% CI from"), col("hi", "to")], rows, [note])
    return rows


def who_differed(labels, pairs: list[dict]) -> str:
    """The pairs of groups that differed, surest first, as few clauses as
    will tell them: “Customer Services” differed from “Digital”, “Finance”
    and “People”, and not three pairs with the same name in each."""
    left = [(p["i"], p["j"]) for p in sorted(pairs, key=lambda p: p["p"])]
    if len(left) == len(labels) * (len(labels) - 1) // 2 and len(labels) > 2:
        return "Every group differed from each of the others."
    said = []
    while left and len(said) < 3:
        ends = [g for pair in left for g in pair]
        one = max(dict.fromkeys(ends), key=ends.count)
        others = sorted({b if a == one else a for a, b in left if one in (a, b)})
        left = [pair for pair in left if one not in pair]
        whom = [f"“{labels[g]}”" for g in others]
        if len(others) == len(labels) - 1 and len(others) > 3:
            whom = ["each of the others"]
        elif len(whom) > 6:
            whom = [*whom[:5], f"{len(whom) - 5} more"]
        said.append(f"“{labels[one]}” {'' if said else 'differed '}from {' and '.join([', '.join(whom[:-1]), whom[-1]] if len(whom) > 1 else whom)}")
    if left:
        said.append(f"{len(left)} more pair{'s' if len(left) != 1 else ''} differed")
    return "; ".join(said[:-1]) + ("; and " if len(said) > 1 else "") + said[-1] + "."


def differing_pairs(labels, pairs) -> str:
    sig = [p for p in pairs if significant(p["p"])]
    return who_differed(labels, sig) if sig else "No pair of groups differed significantly."


def letters_for(rows, pairs, test_name) -> dict:
    """Letters over the bars of a means chart from the post hoc table's own
    pairs: groups sharing a letter were not found to differ."""
    if not pairs or len(rows) < 3 or any(r.get("mean") is None for r in rows):
        return {}
    letters = group_letters([r["mean"] for r in rows], [(x["i"], x["j"]) for x in pairs if significant(x["p"])])
    if len(set(letters)) == 1:          # none differed, and a chart of the same letter over every bar says nothing
        return {}
    return {"letters": letters, "letters_note": f"Groups that share a letter did not differ in {test_name}."}


def without_ones(ctx, res, df, by: str, levels: list, labels: list[str], groups: list[np.ndarray]):
    """The groups of more than one case. One case says nothing of how far
    the answers in its group spread, so the group cannot be compared, and
    one stray answer should not stop the rest being."""
    ones = [i for i, g in enumerate(groups) if len(g) < 2]
    keep = [i for i in range(len(groups)) if i not in ones]
    if not ones:
        return df, levels, labels, groups
    if len(keep) < 2:
        raise Problem(f"At least two groups of {ctx.short(by)} need two cases or more, and {'none has' if not keep else 'only “' + labels[keep[0]] + '” has'}.")
    res.notice(f"{in_a_line(['“' + labels[i] + '”' for i in ones])} {'has' if len(ones) == 1 else 'have'} only one case{'' if len(ones) == 1 else ' each'}, too few to compare, and {'is' if len(ones) == 1 else 'are'} left out.", "warn")
    return df[~df[by].isin([levels[i] for i in ones])], [levels[i] for i in keep], [labels[i] for i in keep], [groups[i] for i in keep]


@procedure(
    "anova_oneway", "compare", "One-way ANOVA", "Do three or more groups differ on a measure?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", measures=CAT, types=("number", "text"), most=50)],
    options=[Opt("posthoc", "Which groups differ (post hoc)", "select", "auto", (("auto", "Choose for me"), ("tukey", "Tukey HSD"), ("games_howell", "Games-Howell (unequal spreads)"), ("bonferroni", "Bonferroni"), ("none", "None"))),
             Opt("chart", "Chart of means", "check", True)],
    about="Compares the means of several groups, with Levene's test, Welch's robust version, effect sizes and post hoc comparisons.",
)
def anova_oneway(ctx, slots, o):
    from statsmodels.stats.oneway import anova_oneway as sm_oneway

    res = Result("One-way ANOVA")
    by = slots["by"][0]
    compared = ""              # the post hoc test the first measure had
    left_ones = set()          # the measures that some group had one case of
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        levels = ctx.levels(by, df[by])
        labels = ctx.level_labels(by, levels)
        groups = [df.loc[df[by] == l, name].to_numpy(dtype="float64") for l in levels]
        ctx.told_apart(by, levels, "group")
        if len(levels) > 50:
            raise Problem(f"{ctx.short(by)} has {len(levels)} groups; a one-way ANOVA here takes up to 50.")
        if any(len(g) < 2 for g in groups):
            left_ones.add(name)
        df, levels, labels, groups = without_ones(ctx, res, df, by, levels, labels, groups)
        if said := as_sound(ctx, name, [*zip(map(str, labels), groups)]):
            res.notice(said)
        rows = group_table(ctx, df, name, by, ctx.weighted)
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text"), col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error"), col("ci_lo", "95% CI from"), col("ci_hi", "to")], rows, [weights_note(ctx, len(df))])
        if not any(np.ptp(g) > 0 for g in groups):
            # Every case has the same value in its group: no test can be done, and saying "did not differ" would mislead.
            res.sentence(f"{ctx.short(name)} could not be compared between the groups of {ctx.short(by)}: it does not vary within any group, so there is nothing for a test to work with.")
            continue
        hi, lo = max(rows, key=lambda r: r["mean"]), min(rows, key=lambda r: r["mean"])
        if ctx.weighted:
            found = d, f, (F, q, dfe, p) = weighted_test(ctx, df, name, by)
            weighted_test_table(res, "Test", found)
            means_ = emm(d, f, df, [by], ctx.w(df))
            pairs = pairwise(f, means_) if o["posthoc"] != "none" and len(levels) <= 12 else []
            post_hoc_name = "Bonferroni-adjusted comparisons from the weighted model"
            if pairs:
                pair_table(res, "Pairwise comparisons", labels, pairs, "Bonferroni-adjusted, from the weighted model.")
            eta = f.r2
            stat = f"design-based F({q}, {int(dfe)}) = {fmt_num(F)}"
        else:
            a = oneway_anova(df[name].to_numpy(dtype="float64"), df[by].to_numpy())
            lev = stats.levene(*groups, center="mean")
            res.table("ANOVA", ANOVA_COLS[:-1], anova_rows(a))
            robust = []
            if all(g.var(ddof=1) > 0 for g in groups):
                we = sm_oneway(groups, use_var="unequal", welch_correction=True)
                bf = sm_oneway(groups, use_var="bf")
                robust = [{"test": "Welch", "F": float(we.statistic), "df1": float(we.df_num), "df2": float(we.df_denom), "p": float(we.pvalue)},
                          {"test": "Brown-Forsythe", "F": float(bf.statistic), "df1": float(bf.df_num), "df2": float(bf.df_denom), "p": float(bf.pvalue)}]
                res.table("Robust tests of equality of means", [col("test", "", "text"), col("F", "F"), col("df1", "df1", "auto"), col("df2", "df2", "num1"), col("p", "p", "p")], robust,
                          [f"Levene's test for equal variances: F({len(levels) - 1}, {a['dfw']}) = {lev.statistic:.3f}, {fmt_p(float(lev.pvalue))}. " + ("The spreads differ, so read Welch's F and the Games-Howell comparisons." if lev.pvalue < 0.05 else "The spreads are similar.")])
            res.table("Effect size", [col("measure", "", "text"), col("value", "Value", "num3")], [{"measure": "Eta squared", "value": a["eta2"]}, {"measure": "Omega squared", "value": a["omega2"]}], ["Eta squared: about 0.01 is small, 0.06 medium, 0.14 large."])
            unequal = lev.pvalue < 0.05
            choice = o["posthoc"] if o["posthoc"] != "auto" else ("games_howell" if unequal else "tukey")
            compared = compared or choice
            pairs, post_hoc_name = [], ""
            if choice != "none" and len(levels) > 2 and len(levels) <= 20:
                mse = a["ssw"] / a["dfw"]
                pairs = {"tukey": lambda: tukey(groups, mse, a["dfw"]), "bonferroni": lambda: bonferroni(groups, mse, a["dfw"]), "games_howell": lambda: games_howell(groups)}[choice]()
                title = {"tukey": "Tukey HSD", "bonferroni": "Bonferroni", "games_howell": "Games-Howell"}[choice]
                post_hoc_name = f"the {title} comparisons"
                pair_table(res, f"Post hoc comparisons: {title}", labels, pairs, "Games-Howell does not assume the groups have equal spread." if choice == "games_howell" else "")
            eta = a["eta2"]
            F, p = a["F"], a["p"]
            stat = f"F({a['dfb']}, {a['dfw']}) = {fmt_num(F)}"
            if unequal and robust:
                F, p = robust[0]["F"], robust[0]["p"]
                stat = f"Welch's F({a['dfb']}, {fmt_num(robust[0]['df2'], 1)}) = {fmt_num(F)}"
        fig = in_step([r.get("sd") for r in rows], [hi["mean"], lo["mean"]])
        if pd.notna(p):
            what, say = as_said(ctx.short(name), fig)
            res.plain((f"On average, {what} was {say(hi['mean'])} in every group, " if fig(hi["mean"]) == fig(lo["mean"]) else
                       f"On average, {what} was highest for “{hi['group']}” ({say(hi['mean'])}) and lowest for “{lo['group']}” ({say(lo['mean'])}), ")
                      + f"across the {len(levels)} groups of {ctx.short(by)}. {chance(p, slight=eta < ETA_CUTS[0]) if hi['mean'] > lo['mean'] else 'There is no difference to test.'}")
        if significant(p):
            res.sentence(f"{ctx.short(name)} differed between the groups of {ctx.short(by)}, {stat}, {fmt_p(p)}, {'R²' if ctx.weighted else 'η²'} = {fmt_num(eta)} (a {size_word(eta, ETA_CUTS)} effect). "
                         f"It was highest for “{hi['group']}” (M = {fig(hi['mean'])}) and lowest for “{lo['group']}” (M = {fig(lo['mean'])}). " + (differing_pairs(labels, pairs) if pairs else ""))
        else:
            res.sentence(f"{ctx.short(name)} did not differ significantly between the groups of {ctx.short(by)}, {stat}, {fmt_p(p)}, {'R²' if ctx.weighted else 'η²'} = {fmt_num(eta)}.")
        if o["chart"]:
            res.chart(told(bar_chart(f"Mean of {ctx.short(name)} by {ctx.short(by)}", labels, [{"name": "Mean", "values": [r["mean"] for r in rows]}], y_label=f"Mean of {ctx.short(name, 40)}", decimals=2,
                                     errors=[[[r.get("ci_lo"), r.get("ci_hi")] for r in rows]], horizontal=len(labels) > 8) | letters_for(rows, pairs, post_hoc_name),
                           headline=(f"{ctx.short(name)} differed between the groups of {ctx.short(by)}, highest for “{hi['group']}”" if significant(p)
                                     else f"No clear difference in {ctx.short(name)} between the groups of {ctx.short(by)}"),
                           description=f"A bar chart of the mean of {ctx.short(name)} for each of {len(labels)} groups of {ctx.short(by)}, with 95% confidence intervals: "
                                       + listed(sorted(((lab, r["mean"]) for lab, r in zip(labels, rows) if r.get("mean") is not None), key=lambda x: -x[1]), suffix="", fig=fig) + f" ({fmt_p(p)}).",
                           n=sum(r.get("n") or 0 for r in rows)))
    n0 = slots["vars"][0]
    if compared == "bonferroni":
        res.unsaid.append("the Bonferroni comparisons")
    ones = "groups = [g for g in groups if len(g) > 1]  # one case says nothing of how far the answers in its group spread\n" if n0 in left_ones else ""
    res.code = ctx.code_intro(slots["vars"] + [by]) + (f"from scipy import stats\ngroups = [g[{n0!r}].dropna() for _, g in df.groupby({by!r})]\n{ones}print(stats.levene(*groups, center='mean'))\nprint(stats.f_oneway(*groups))\n"
                                                       + {"tukey": "print(stats.tukey_hsd(*groups))\n", "games_howell": "print(stats.tukey_hsd(*groups, equal_var=False))  # Games-Howell\n"}.get(compared, ""))
    return res


# ---------------------------------------------------------------- factorial ANOVA and ANCOVA

@procedure(
    "anova_factorial", "compare", "Factorial ANOVA and ANCOVA", "How do two or more grouping factors, and their combination, affect a measure?",
    slots=[Slot("dependent", "What you measured", measures=MEASURE), Slot("factors", "Factors (groups)", measures=CAT, types=("number", "text"), max=4, most=50),
           Slot("covariates", "Covariates to allow for", measures=("scale", "ordinal"), min=0, max=None, hint="Adding one makes it an ANCOVA"),
           Slot("blocks", "Blocks to allow for", measures=CAT, types=("number", "text"), min=0, max=None, most=50, hint="Such as the strips of a field, or the days the work was done on")],
    options=[Opt("interactions", "Interactions between factors", "check", True), Opt("emm", "Estimated means for each factor", "check", True),
             Opt("posthoc", "Compare each factor's groups (Bonferroni)", "check", True), Opt("chart", "Chart of means", "check", True)],
    about="The univariate general linear model: Type III tests of each factor, their interactions and any covariates, with partial eta squared and estimated marginal means.",
)
def anova_factorial(ctx, slots, o):
    res = Result("Factorial ANOVA" if not slots["covariates"] else "ANCOVA")
    y_name, factors, covs, blocks = slots["dependent"][0], slots["factors"], slots["covariates"], slots["blocks"]
    if both := [b for b in blocks if b in factors]:
        raise Problem(f"{in_a_line([ctx.short(b) for b in both])} is in two places. A block is allowed for, and a factor is compared, so choose one.")
    df = ctx.frame([y_name] + factors + blocks + covs, numeric=[y_name] + covs)
    must_vary(ctx, df, [y_name])
    y = df[y_name].to_numpy(dtype="float64")
    w = ctx.w(df) if ctx.weighted else None
    d = build_design(ctx, df, factors=factors + blocks, covariates=covs, coding="sum",
                     interactions=[c for k in range(2, len(factors) + 1) for c in itertools.combinations(factors, k)] if o["interactions"] else ())
    f = fit_ols(y, d.X, w)
    must_leave_some(ctx, y_name, y, f.resid)
    cells = ctx.parts(df, factors)
    sizes = {len(part) for _, part in cells}
    if not ctx.weighted and not covs and len(factors + blocks) > 1 and len(sizes) == 1 and len(cells) == math.prod(df[fn].nunique() for fn in factors) and f.df_resid >= 8:
        ctx.shared.pop("few", None)             # an experiment laid out so, as four blocks of five plots are: the spread is judged from them all
    desc = []
    for key, part in cells:
        key = key if isinstance(key, tuple) else (key,)
        s = describe_numbers(part[y_name].to_numpy(dtype="float64"), ctx.w(part) if ctx.weighted else None)
        desc.append({**{f"g{i}": ctx.vlabel(fn, k) for i, (fn, k) in enumerate(zip(factors, key))}, **s})
    if len(desc) <= 100:
        res.table(f"{ctx.label(y_name)}: descriptives", [col(f"g{i}", ctx.short(fn), "text", merge=i < len(factors) - 1) for i, fn in enumerate(factors)] + [col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation")], desc, [weights_note(ctx, len(df))])
    rows, effects = [], []
    in_blocks = f"{in_a_line([ctx.short(b) for b in blocks])} {'is' if len(blocks) == 1 else 'are'}" if blocks else ""
    mse = f.sigma2
    for t in d.terms:
        F, q, dfe, p = f.wald(t.cols)
        ss = F * q * mse
        eta = ss / (ss + f.sse) if not ctx.weighted else F * q / (F * q + dfe)
        rows.append({"source": t.label, "ss": None if ctx.weighted else ss, "df": q, "ms": None if ctx.weighted else ss / q, "F": F, "p": p, "eta": eta})
        effects.append((t, F, q, dfe, p, eta))
    if not ctx.weighted:
        rows.append({"source": "Error", "ss": f.sse, "df": f.df_resid, "ms": mse})
        rows.append({"source": "Corrected total", "ss": f.sst, "df": f.n - 1, "_total": True})
    notes = [f"R squared = {f.r2:.3f}" + (f" (adjusted R squared = {1 - (1 - f.r2) * (f.n - 1) / f.df_resid:.3f})." if not ctx.weighted else "."), "Type III tests."]
    if blocks:
        notes.append(f"{in_blocks} held steady: differences from one to the next are taken out of the error, and no interaction with {'it' if len(blocks) == 1 else 'them'} is fitted.")
    if ctx.weighted:
        notes.append("With a weight on, each effect is a design-based Wald test from the weighted model; sums of squares do not apply.")
    else:
        resid_groups = [f.resid[(df[factors] == pd.Series(dict(zip(factors, key if isinstance(key, tuple) else (key,))))).all(axis=1).to_numpy()] for key, _ in cells]
        resid_groups = [g for g in resid_groups if len(g) > 1]
        if len(resid_groups) > 1:
            lev = stats.levene(*resid_groups, center="mean")
            notes.append(f"Levene's test for equal error variances: F({len(resid_groups) - 1}, {sum(len(g) for g in resid_groups) - len(resid_groups)}) = {lev.statistic:.3f}, {fmt_p(float(lev.pvalue))}.")
    res.table("Tests of between-subjects effects", ANOVA_COLS if not ctx.weighted else [c for c in ANOVA_COLS if c["key"] not in ("ss", "ms")], rows, notes)
    effects = [e for e in effects if not set(e[0].vars) & set(blocks)]           # what is allowed for is not what was asked about
    parts = []
    for t, F, q, dfe, p, eta in effects:
        verb = "a significant" if significant(p) else "no significant"
        what = "interaction between" if t.kind == "interaction" else "effect of"
        parts.append(f"{verb} {what} {t.label.replace(' × ', ' and ') if t.kind == 'interaction' else t.label}, F({q}, {int(dfe)}) = {fmt_num(F)}, {fmt_p(p)}, partial η² = {fmt_num(eta)}")
    alone = [(t, p) for t, *_, p, _ in effects if t.kind == "factor" and significant(p)]
    joint = [t for t, *_, p, _ in effects if t.kind == "interaction" and significant(p)]
    words = []
    outcome, fig = as_said(ctx.short(y_name), in_step([float(df[y_name].std())]))
    for t, _ in alone:
        ends = sorted(emm(d, f, df, [t.vars[0]], w), key=lambda x: x["mean"])
        said = [(d.labels[t.vars[0]][x["levels"][t.vars[0]]], fig(x["mean"])) for x in (ends[-1], ends[0])]
        words.append(f"by {t.label} (highest for “{said[0][0]}”, {said[0][1]}, and lowest for “{said[1][0]}”, {said[1][1]})")
    unclear = [t.label for t, *_, p, _ in effects if t.kind == "factor" and not significant(p)] if words and not joint else []
    res.plain((f"On average, {outcome} differs {in_a_line(words)}. {chance(max(p for _, p in alone)).replace('This difference is', 'These differences are' if len(words) > 1 else 'This difference is')}" + (f" The groups of {in_a_line(unclear)} differ no more than chance could give." if unclear else "") if words else f"Taken one at a time, none of these makes a clear difference to {ctx.short(y_name)}." if joint else f"On average, {ctx.short(y_name)} differs no more between these groups than chance could give.")
              + (f" {joint[0].label.replace(' × ', ' and ')} {'also ' if words else ''}work together: the gap between the groups of one depends on the other, so read the chart before either alone." if joint else ""))
    res.sentence(f"For {ctx.short(y_name)}, there was " + "; ".join(parts) + (f", with {in_a_line([ctx.short(b) for b in blocks])} held steady" if blocks else "") + ".")
    if o["emm"]:
        for fn in factors:
            m = emm(d, f, df, [fn], w)
            labels = [d.labels[fn][x["levels"][fn]] for x in m]
            res.table(f"Estimated marginal means: {ctx.short(fn)}", [col("group", ctx.short(fn), "text"), col("mean", "Mean"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to")],
                      [{"group": l, **{k: x[k] for k in ("mean", "se", "lo", "hi")}} for l, x in zip(labels, m)],
                      ["Averaged evenly over the " + ("other factors and the blocks" if blocks and len(factors) > 1 else "blocks" if blocks else "other factors") + (", with covariates at their means: " + ", ".join(f"{ctx.short(c, 30)} = {np.average(df[c], weights=w):.2f}" for c in covs) if covs else "") + "."])
            if o["posthoc"] and 2 < len(m) <= 12:
                pair_table(res, f"Pairwise comparisons: {ctx.short(fn)}", labels, pairwise(f, m), "Bonferroni-adjusted comparisons of the estimated marginal means.")
    if o["chart"]:
        a = factors[0]
        # With no interactions the lines of a plot run side by side whatever the data, so each factor has bars of its own: the first, and any that matters.
        if len(factors) == 1 or not o["interactions"]:
            clear = {t.vars[0] for t, _ in alone}
            for a in [x for x in factors if x == a or x in clear]:
                m = emm(d, f, df, [a], w)
                res.chart(told(bar_chart(f"Estimated mean of {ctx.short(y_name)}", [d.labels[a][x["levels"][a]] for x in m], [{"name": "Mean", "values": [x["mean"] for x in m]}], y_label=f"Mean of {ctx.short(y_name, 40)}", decimals=2, errors=[[[x["lo"], x["hi"]] for x in m]]),
                               headline=f"Estimated mean of {ctx.short(y_name)} for each group of {ctx.short(a)}",
                               description=f"A bar chart of the estimated marginal mean of {ctx.short(y_name)} for each of {len(m)} groups of {ctx.short(a)}, with 95% confidence intervals: "
                                           + listed([(d.labels[a][x["levels"][a]], x["mean"]) for x in m], suffix="", fig=fig) + ". The model's tests are in the table above.",
                               n=len(df)))
        else:
            b = factors[1]
            in_turn = lambda x: ctx.var(x)["type"] == "number" and ctx.var(x).get("measure") != "nominal"
            if in_turn(b) and not in_turn(a):                    # 0, 100 and 200 kg run along the foot, with a line for each variety
                a, b = b, a
            m = emm(d, f, df, [a, b], w)
            cell = {(x["levels"][a], x["levels"][b]): x for x in m}
            series = [{"name": ctx.group_named(b, lb, d.labels[b][lb]), **{k: [cell[(la, lb)][key] for la in d.factors[a]] for k, key in (("values", "mean"), ("lo", "lo"), ("hi", "hi"))}} for lb in d.factors[b]]
            # The plot reads the model's own test of these two factors' interaction, when the model has one.
            inter = next(((F, q, dfe, p) for t, F, q, dfe, p, _ in effects if t.kind == "interaction" and set(t.vars) == {a, b}), None)
            res.chart(told(line_chart(f"Estimated mean of {ctx.short(y_name)}: {ctx.short(a)} by {ctx.short(b)}", [d.labels[a][la] for la in d.factors[a]], series, x_label=ctx.short(a), y_label=f"Mean of {ctx.short(y_name, 40)}"),
                           headline=(f"Estimated mean of {ctx.short(y_name)} by {ctx.short(a)} and {ctx.short(b)}" if inter is None
                                     else f"The effect of {ctx.short(a)} on {ctx.short(y_name)} {'depended' if significant(inter[3]) else 'did not clearly depend'} on {ctx.short(b)}"),
                           description=f"Lines of the estimated marginal mean of {ctx.short(y_name)} across the groups of {ctx.short(a)}, one for each of {len(series)} groups of {ctx.short(b)}, each point with its 95% confidence interval. "
                                       + ("Lines that are not parallel suggest an interaction; the model's tests are in the table above." if inter is None
                                          else f"Lines that are not parallel suggest an interaction; the model's test of it gives F({inter[1]}, {int(inter[2])}) = {fmt_num(inter[0])}, {fmt_p(inter[3])}."),
                           n=len(df)))
    formula = " * ".join(f"C({x}, Sum)" for x in factors) if o["interactions"] else " + ".join(f"C({x}, Sum)" for x in factors)
    formula += "".join(f" + C({x}, Sum)" for x in blocks)
    res.code = ctx.code_intro([y_name] + factors + blocks + covs) + f"import statsmodels.api as sm\nimport statsmodels.formula.api as smf\nmodel = smf.ols('{y_name} ~ {formula}{''.join(' + ' + c for c in covs)}', data=df).fit()\nprint(sm.stats.anova_lm(model, typ=3))\n"
    return res


# ---------------------------------------------------------------- repeated measures

def helmert(k: int) -> np.ndarray:
    """k - 1 orthonormal contrasts among k repeated measures."""
    m = np.zeros((k, k - 1))
    for j in range(k - 1):
        m[: j + 1, j] = 1.0
        m[j + 1, j] = -(j + 1)
        m[:, j] /= np.linalg.norm(m[:, j])
    return m


def repeated_measures(Y: np.ndarray, groups: np.ndarray | None = None) -> dict:
    """The univariate repeated-measures analysis of variance for the columns
    of Y (one row per person), with an optional between-subjects factor.
    Mauchly's test of sphericity and the Greenhouse-Geisser and Huynh-Feldt
    corrections follow car::Anova's formulas."""
    n, k = Y.shape
    p = k - 1
    Z = Y @ helmert(k)
    glevels = [None] if groups is None else list(pd.unique(groups))
    g = len(glevels)
    masks = [np.ones(n, dtype=bool)] if groups is None else [groups == l for l in glevels]
    ns = np.array([m.sum() for m in masks], dtype="float64")
    zmeans = np.array([Z[m].mean(axis=0) for m in masks])            # g x p
    dfe = n - g
    E = sum((Z[m] - zmeans[i]).T @ (Z[m] - zmeans[i]) for i, m in enumerate(masks))   # p x p error SSCP
    ss_err = float(np.trace(E))
    # Type III: the unweighted mean of the group means of each contrast.
    avg = zmeans.mean(axis=0)
    ss_time = float(np.sum(avg ** 2) / np.sum(1.0 / (g * g * ns)))
    out = {"k": k, "n": n, "g": g, "dfe": dfe, "ss_time": ss_time, "df_time": p, "ss_err": ss_err, "df_err": dfe * p}
    out["F_time"] = (ss_time / p) / (ss_err / (dfe * p))
    if g > 1:
        grand = (Z.mean(axis=0))
        ss_int = float(sum(ns[i] * np.sum((zmeans[i] - grand) ** 2) for i in range(g)))
        out.update(ss_int=ss_int, df_int=(g - 1) * p, F_int=(ss_int / ((g - 1) * p)) / (ss_err / (dfe * p)))
        t = Y.sum(axis=1) / math.sqrt(k)
        tm = np.array([t[m].mean() for m in masks])
        ss_bw = float(sum(((t[m] - tm[i]) ** 2).sum() for i, m in enumerate(masks)))
        ss_b = float(np.sum((tm - tm.mean()) ** 2) / np.sum(1.0 / ns) * g) if False else float(_type3_between(tm, ns))
        out.update(ss_between=ss_b, df_between=g - 1, ss_between_err=ss_bw, df_between_err=dfe, F_between=(ss_b / (g - 1)) / (ss_bw / dfe))
    S = E / dfe
    if p > 1:
        det, tr = np.linalg.det(S), np.trace(S)
        Wm = det / (tr / p) ** p if tr > 0 else float("nan")
        dfm = p * (p + 1) / 2 - 1
        chi = -(dfe - (2 * p * p + p + 2) / (6 * p)) * math.log(Wm) if Wm > 0 else float("nan")
        gg = tr ** 2 / (p * np.trace(S @ S))
        hf = min(1.0, ((dfe + 1) * p * gg - 2) / (p * (dfe - p * gg)))
        out.update(mauchly_W=float(Wm), mauchly_chi=float(chi), mauchly_df=dfm, mauchly_p=float(stats.chi2.sf(chi, dfm)) if chi == chi else float("nan"), gg=float(gg), hf=float(hf), lower=1.0 / p)
    else:
        out.update(gg=1.0, hf=1.0, lower=1.0)
    return out


def _type3_between(means: np.ndarray, ns: np.ndarray) -> float:
    """The Type III sum of squares for a one-way between-subjects factor
    (equal to the usual between-groups sum of squares)."""
    grand = np.sum(ns * means) / np.sum(ns)
    return float(np.sum(ns * (means - grand) ** 2))


@procedure(
    "anova_repeated", "compare", "Repeated-measures ANOVA", "Did the same people's scores change across several occasions or conditions, or more in some groups than others?",
    slots=[Slot("measures", "The repeated measures, in order", measures=MEASURE, min=2, max=None, hint="One variable for each occasion"),
           Slot("between", "Groups of people to compare", measures=CAT, types=("number", "text"), min=0)],
    options=[Opt("factor", "What the occasions are called", "text", "Time"), Opt("posthoc", "Compare each pair of occasions (Bonferroni)", "check", True), Opt("chart", "Chart of means", "check", True)],
    weights="ignored",
    about="Within-subjects ANOVA with Mauchly's test of sphericity and the Greenhouse-Geisser and Huynh-Feldt corrections; with a grouping factor it is a mixed design.",
)
def anova_repeated(ctx, slots, o):
    res = Result("Repeated-measures ANOVA")
    names = slots["measures"]
    bname = slots["between"][0] if slots["between"] else None
    fac = (o["factor"] or "Time").strip()[:40] or "Time"
    beside = fac == "Time" and side_by_side([ctx.short(n) for n in names])          # four parties in each ward are not four occasions
    fac = "Measure" if beside else fac
    df = ctx.frame(names + ([bname] if bname else []), numeric=names)
    glev = ctx.levels(bname, df[bname]) if bname else []
    if len(glev) > 1:
        df, glev, _, _ = without_ones(ctx, res, df, bname, glev, ctx.level_labels(bname, glev), [df.loc[df[bname] == l, names[0]].to_numpy() for l in glev])
    Y = df[names].to_numpy(dtype="float64")
    n, k = Y.shape
    groups = df[bname].to_numpy() if bname else None
    if n < k + (len(glev) or 1):
        raise Problem("There are too few complete cases for this many repeated measures.")
    if bname and len(glev) < 2:
        raise Problem(f"{ctx.short(bname)} has only one group among the cases used, so there are no groups to compare. Leave it out, or choose another.")
    if np.ptp(np.diff(Y, axis=1), axis=0).max() == 0:
        raise Problem("Everyone changed by exactly the same amount, or not at all, so there is no spread to judge the change by and nothing for a test to work with.")
    r = repeated_measures(Y, groups)
    of, labels = of_one_thing([ctx.short(nm) for nm in names])
    if not of or beside or len(of) > 40 or max(map(len, labels)) > 40:
        of, labels = "", [ctx.short(nm, 40) for nm in names]
    desc = []
    for i, nm in enumerate(names):
        if bname:
            for l in glev:
                x = Y[groups == l, i]
                desc.append({"measure": labels[i], "group": ctx.vlabel(bname, l), "n": len(x), "mean": x.mean(), "sd": x.std(ddof=1)})
        else:
            desc.append({"measure": labels[i], "n": n, "mean": Y[:, i].mean(), "sd": Y[:, i].std(ddof=1)})
    res.table("Descriptives", [col("measure", fac, "text", merge=bool(bname))] + ([col("group", ctx.short(bname), "text")] if bname else []) + [col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation")], desc, [f"{n:,} cases with every measure."])
    violated = False
    if k > 2:
        violated = significant(r["mauchly_p"])
        res.table("Mauchly's test of sphericity", [col("W", "Mauchly's W"), col("chi", "Approx. chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("gg", "Greenhouse-Geisser ε"), col("hf", "Huynh-Feldt ε"), col("lb", "Lower bound ε")],
                  [{"W": r["mauchly_W"], "chi": r["mauchly_chi"], "df": r["mauchly_df"], "p": r["mauchly_p"], "gg": r["gg"], "hf": r["hf"], "lb": r["lower"]}],
                  ["Sphericity is violated (p < .05), so read the Greenhouse-Geisser line below." if violated else "Sphericity holds, so the first line below can be read."])
    rows = []

    def lines(source, ss, df1, F, err_ss, err_df):
        eta = ss / (ss + err_ss)
        for label, eps in (("Sphericity assumed", 1.0), ("Greenhouse-Geisser", r["gg"]), ("Huynh-Feldt", r["hf"])) if k > 2 else (("", 1.0),):
            rows.append({"source": source, "correction": label, "ss": ss, "df": df1 * eps, "ms": ss / (df1 * eps), "F": F, "p": float(stats.f.sf(F, df1 * eps, err_df * eps)), "eta": eta})
        return eta

    eta_time = lines(fac, r["ss_time"], r["df_time"], r["F_time"], r["ss_err"], r["df_err"])
    if bname:
        eta_int = lines(f"{fac} × {ctx.short(bname, 30)}", r["ss_int"], r["df_int"], r["F_int"], r["ss_err"], r["df_err"])
    for label, eps in (("Sphericity assumed", 1.0), ("Greenhouse-Geisser", r["gg"]), ("Huynh-Feldt", r["hf"])) if k > 2 else (("", 1.0),):
        rows.append({"source": f"Error ({fac})", "correction": label, "ss": r["ss_err"], "df": r["df_err"] * eps, "ms": r["ss_err"] / (r["df_err"] * eps)})
    res.table("Tests of within-subjects effects", [col("source", "", "text", merge=True), col("correction", "", "text"), col("ss", "Sum of squares"), col("df", "df", "num2"), col("ms", "Mean square"), col("F", "F"), col("p", "p", "p"), col("eta", "Partial eta squared", "num3")], rows)
    eps = r["gg"] if violated else 1.0
    pick = lambda F, df1: float(stats.f.sf(F, df1 * eps, r["df_err"] * eps))
    p_time = pick(r["F_time"], r["df_time"])
    dfs = lambda df1: f"{fmt_num(df1 * eps, 2)}, {fmt_num(r['df_err'] * eps, 2)}" if violated else f"{int(df1)}, {int(r['df_err'])}"
    text = f"{'The averages differed' if beside and significant(p_time) else 'The averages did not differ significantly' if beside else 'Scores changed' if significant(p_time) else 'Scores did not change significantly'} {f'between the {k} measures' if beside else f'across {fac.lower()}'}, F({dfs(r['df_time'])}) = {fmt_num(r['F_time'])}, {fmt_p(p_time)}, partial η² = {fmt_num(eta_time)}" + (" (Greenhouse-Geisser corrected)" if violated else "") + "."
    if bname:
        p_int = pick(r["F_int"], r["df_int"])
        p_b = float(stats.f.sf(r["F_between"], r["df_between"], r["df_between_err"]))
        eta_b = r["ss_between"] / (r["ss_between"] + r["ss_between_err"])
        res.table("Tests of between-subjects effects", ANOVA_COLS, [
            {"source": ctx.short(bname), "ss": r["ss_between"], "df": r["df_between"], "ms": r["ss_between"] / r["df_between"], "F": r["F_between"], "p": p_b, "eta": eta_b},
            {"source": "Error", "ss": r["ss_between_err"], "df": r["df_between_err"], "ms": r["ss_between_err"] / r["df_between_err"]}])
        text += f" {'How they compared' if beside else 'The change'} {'differed' if significant(p_int) else 'did not differ significantly'} between the groups of {ctx.short(bname)}, F({dfs(r['df_int'])}) = {fmt_num(r['F_int'])}, {fmt_p(p_int)}, partial η² = {fmt_num(eta_int)}; "
        text += f"and overall the groups {'differed' if significant(p_b) else 'did not differ significantly'}, F({r['df_between']}, {r['df_between_err']}) = {fmt_num(r['F_between'])}, {fmt_p(p_b)}."
    res.sentence(text)
    means = Y.mean(axis=0)
    fig = in_step(Y.std(axis=0, ddof=1), means)
    low, high = int(means.argmin()), int(means.argmax())
    said, much = all_said(labels, fig)
    steady = {low, high} == {0, k - 1} or low == high       # otherwise it rose and fell, and the two ends say nothing of that
    plain = (f"For the same {fmt_n(n)} cases, the average {f'of {of} ' if of else ''}went from {of_which(much(means[0]), said[0])} to {of_which(much(means[-1]), said[-1])}" + (f" across {k} occasions" if k > 2 else "") if steady else
             f"For the same {fmt_n(n)} cases over {k} occasions, the average {f'of {of} ' if of else ''}was lowest at {much(means[low])} ({said[low]}) and highest at {much(means[high])} ({said[high]})")
    if beside:
        plain = f"For the same {fmt_n(n)} cases, the average was highest for {said[high]} ({much(means[high])}) and lowest for {said[low]} ({much(means[low])})" + (f", of the {k}" if k > 2 else "") if low != high else f"For the same {fmt_n(n)} cases, the average was {much(means[0])} for each of the {k}"
    plain += f". {chance(p_time, 'change' if steady and not beside else 'difference')}"
    if bname:
        # over more occasions the groups may part in the middle, where the two ends do not show it
        grew = {l: float(Y[groups == l, -1].mean() - Y[groups == l, 0].mean()) for l in glev}
        least, most = sorted((min(grew, key=grew.get), max(grew, key=grew.get)), key=lambda l: abs(grew[l]))
        # ...so of three or more, the ends are given only where they part there as well
        ends = k == 2 or significant(oneway_anova(Y[:, -1] - Y[:, 0], groups)["p"])
        by = lambda d: "no change" if much(abs(d)) == much(0.0) else f"{'up' if d > 0 else 'down'} {much(abs(d))}"
        plain += (f" {'How they compare was' if significant(p_int) else 'There is no clear sign that how they compare is'} not the same in every group of {ctx.short(bname)}." if beside else
                  f" There is no clear sign that the change differed between the groups of {ctx.short(bname)}." if not significant(p_int) else
                  f" The change was not the same in every group of {ctx.short(bname)}" + (f": {by(grew[most])} for “{ctx.vlabel(bname, most)}” and {by(grew[least])} for “{ctx.vlabel(bname, least)}”{'' if k == 2 else f', from {said[0]} to {said[-1]}'}." if ends else "."))
    res.plain(plain)
    if o["posthoc"] and not bname and 2 < k <= 10:
        m = k * (k - 1) // 2
        pairs = []
        for i, j in itertools.combinations(range(k), 2):
            dlt = Y[:, i] - Y[:, j]
            se = dlt.std(ddof=1) / math.sqrt(n)
            t = dlt.mean() / se if se > 0 else float("nan")
            pairs.append({"i": i, "j": j, "diff": float(dlt.mean()), "se": float(se), "p": min(1.0, float(2 * stats.t.sf(abs(t), n - 1)) * m),
                          "lo": float(dlt.mean() - stats.t.ppf(1 - 0.025 / m, n - 1) * se), "hi": float(dlt.mean() + stats.t.ppf(1 - 0.025 / m, n - 1) * se)})
        pair_table(res, "Pairwise comparisons", labels, pairs, "Paired t-tests, Bonferroni-adjusted.")
    if o["chart"]:
        if bname:
            series = [{"name": ctx.group_named(bname, l), "values": [float(Y[groups == l, i].mean()) for i in range(k)]} for l in glev]
        else:
            series = [{"name": "Mean", "values": [float(Y[:, i].mean()) for i in range(k)]}]
        if beside:
            res.chart(told(bar_chart(f"Means of the {k} measures", labels, series, y_label="Mean", decimals=2),
                           headline=(f"{labels[high]} was highest on average, and {labels[low]} lowest" if significant(p_time) else f"No clear difference between the {k} averages"),
                           description=f"Bars for the mean of {listed([(s, float(m)) for s, m in zip(labels, means)], suffix='', fig=fig)}" + (f", for each group of {ctx.short(bname)}" if bname else "") + f", for the same {fmt_n(n)} cases ({fmt_p(p_time)}).",
                           n=n))
        else:
            res.chart(told(line_chart(f"Means across {fac.lower()}", labels, series, x_label=fac, y_label=f"Mean of {of}" if of else "Mean"),
                           headline=(f"{of or 'Scores'} changed across {fac.lower()}" if significant(p_time) else f"No clear change in {of or 'scores'} across {fac.lower()}"),
                           description=f"A line of the mean score on each of the {k} occasions ({fac})" + (f", one line for each group of {ctx.short(bname)}" if bname else "") + f", for the same {fmt_n(n)} cases ({fmt_p(p_time)}).",
                           n=n))
    res.code = ctx.code_intro(names) + f"from statsmodels.stats.anova import AnovaRM\nwide = df[{names!r}].dropna().reset_index(names='person')\nlong = wide.melt(id_vars='person', var_name='occasion', value_name='score')\nprint(AnovaRM(long, 'score', 'person', within=['occasion']).fit())  # sphericity assumed\n"
    return res


# ---------------------------------------------------------------- MANOVA

@procedure(
    "manova", "compare", "MANOVA", "Do groups differ on several measures taken together?",
    slots=[Slot("dependents", "What you measured", measures=MEASURE, min=2, max=None), Slot("factors", "Factors (groups)", measures=CAT, types=("number", "text"), max=3, most=50),
           Slot("covariates", "Covariates", measures=("scale", "ordinal"), min=0, max=None)],
    options=[Opt("interactions", "Interactions between factors", "check", True), Opt("univariate", "Follow-up ANOVA for each measure", "check", True),
             Opt("chart", "Chart of each group's means, in standard deviations so the measures can share an axis", "check", True)],
    weights="ignored",
    about="Multivariate analysis of variance: Pillai's trace, Wilks' lambda, Hotelling's trace and Roy's largest root for each effect.",
)
def manova(ctx, slots, o):
    res = Result("MANOVA")
    deps, factors, covs = slots["dependents"], slots["factors"], slots["covariates"]
    df = ctx.frame(deps + factors + covs, numeric=deps + covs)
    must_vary(ctx, df, deps)
    Y = df[deps].to_numpy(dtype="float64")
    d = build_design(ctx, df, factors=factors, covariates=covs, coding="sum", full_factorial=o["interactions"])
    X = d.X
    n, pdim = Y.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    B = xtx_inv @ X.T @ Y
    resid = Y - X @ B
    if (same := made_of_the_rest(resid)) is not None:
        raise Problem(f"{ctx.short(deps[same])} follows exactly from the other measures, as a total does from the answers it adds up, so it cannot be tested beside them. Take it out, or take out what it is made of.", spare=[deps[same]])
    E = resid.T @ resid
    dfe = n - X.shape[1]
    if dfe < pdim:
        raise Problem("There are too few cases for this many measures and groups.")
    rows, said, ps = [], [], []
    for t in d.terms:
        L = np.zeros((len(t.cols), X.shape[1]))
        for i, c in enumerate(t.cols):
            L[i, c] = 1.0
        LB = L @ B
        H = LB.T @ np.linalg.solve(L @ xtx_inv @ L.T, LB)
        q = len(t.cols)
        eig = np.sort(np.real(np.linalg.eigvals(np.linalg.solve(E, H))))[::-1]
        eig = np.clip(eig[: min(pdim, q)], 0, None)
        s = min(pdim, q)
        m = (abs(pdim - q) - 1) / 2
        nn = (dfe - pdim - 1) / 2
        pillai = float(np.sum(eig / (1 + eig)))
        wilks = float(np.prod(1 / (1 + eig)))
        hotelling = float(np.sum(eig))
        roy = float(eig[0])
        # F approximations (Rao for Wilks; the usual ones for the others)
        df1p, df2p = s * (2 * m + s + 1), s * (2 * nn + s + 1)
        Fp = (pillai / (s - pillai)) * (df2p / df1p) if s > pillai else float("nan")
        r_ = dfe - (pdim - q + 1) / 2
        u = (pdim * q - 2) / 4
        tt = math.sqrt((pdim ** 2 * q ** 2 - 4) / (pdim ** 2 + q ** 2 - 5)) if pdim ** 2 + q ** 2 - 5 > 0 else 1.0
        df1w, df2w = pdim * q, r_ * tt - 2 * u
        lam = wilks ** (1 / tt)
        Fw = (1 - lam) / lam * df2w / df1w
        df1h, df2h = s * (2 * m + s + 1), 2 * (s * nn + 1)
        Fh = hotelling / s * df2h / df1h
        r1 = max(pdim, q)
        df1r, df2r = r1, dfe - r1 + q
        Fr = roy * df2r / df1r
        for stat_name, value, F, d1, d2, note in (("Pillai's trace", pillai, Fp, df1p, df2p, ""), ("Wilks' lambda", wilks, Fw, df1w, df2w, ""), ("Hotelling's trace", hotelling, Fh, df1h, df2h, ""), ("Roy's largest root", roy, Fr, df1r, df2r, "upper bound")):
            rows.append({"effect": t.label, "stat": stat_name, "value": value, "F": F, "df1": d1, "df2": d2, "p": float(stats.f.sf(F, d1, d2)) if F == F else None})
        pp = float(stats.f.sf(Fp, df1p, df2p)) if Fp == Fp else float("nan")
        ps.append(pp)
        said.append(f"{'a significant' if significant(pp) else 'no significant'} multivariate effect of {t.label}, Pillai's trace = {fmt_num(pillai, 3)}, F({fmt_num(df1p, 0)}, {fmt_num(df2p, 0)}) = {fmt_num(Fp)}, {fmt_p(pp)}")
    res.table("Multivariate tests", [col("effect", "Effect", "text", merge=True), col("stat", "", "text"), col("value", "Value"), col("F", "F"), col("df1", "Hypothesis df", "auto"), col("df2", "Error df", "num1"), col("p", "p", "p")], rows,
              ["Roy's largest root gives an upper bound on F, so its p is a lower bound.", f"{n:,} cases with every variable."])
    known = [t.label.replace(" × ", " and ") + (" together" if t.kind == "interaction" else "") for t, p in zip(d.terms, ps) if significant(p)]
    res.plain(f"Taken together, {in_a_line((ctx.short(x, 30) for x in deps), 5)} " + (f"differ by {in_a_line(known)}. {chance(max(p for p in ps if significant(p)))}" if known else "differ no more between these groups than chance could give."))
    res.sentence("Taking " + ", ".join(ctx.short(x, 30) for x in deps) + " together, there was " + "; ".join(said) + ".")
    if o["univariate"]:
        urows = []
        for j, dep in enumerate(deps):
            f = fit_ols(Y[:, j], X)
            for t in d.terms:
                F, q, dfe_, p = f.wald(t.cols)
                ss = F * q * f.sigma2
                urows.append({"dep": ctx.short(dep), "source": t.label, "ss": ss, "df": q, "F": F, "p": p, "eta": ss / (ss + f.sse)})
        res.table("Follow-up: tests of between-subjects effects for each measure", [col("dep", "Measure", "text", merge=True), col("source", "Effect", "text"), col("ss", "Sum of squares"), col("df", "df", "int"), col("F", "F"), col("p", "p", "p"), col("eta", "Partial eta squared", "num3")], urows, ["Type III tests, not adjusted for the number of measures."])
    if o["chart"]:
        Z = (Y - Y.mean(axis=0)) / Y.std(axis=0, ddof=1)
        for factor in factors:
            levels = ctx.levels(factor, df[factor])
            if len(levels) > 8:                  # a chart takes eight series at most
                continue
            names = ctx.level_labels(factor, levels)
            means = [[float(Z[(df[factor] == lv).to_numpy(), j].mean()) for j in range(pdim)] for lv in levels]
            gap = [max(m[j] for m in means) - min(m[j] for m in means) for j in range(pdim)]
            most = int(np.argmax(gap))
            top, low = (pick(range(len(levels)), key=lambda i: means[i][most]) for pick in (max, min))
            res.chart(told(bar_chart(f"Means of the {pdim} measures by {ctx.short(factor)}", [ctx.short(v, 24) for v in deps], [{"name": nm, "values": m} for nm, m in zip(names, means)],
                                     y_label="Standard deviations from the overall mean", decimals=2, horizontal=pdim > 6),
                           headline=f"The groups of {ctx.short(factor)} were furthest apart on {ctx.short(deps[most])}",
                           description=f"Bars for the mean of each of {pdim} measures in each group of {ctx.short(factor)}, as standard deviations above or below the mean of all {fmt_n(n)} cases. "
                                       f"The widest gap is on {ctx.short(deps[most])}: “{names[top]}” {fmt_num(means[top][most])} and “{names[low]}” {fmt_num(means[low][most])}.",
                           n=n))
    formula = " * ".join(f"C({x}, Sum)" for x in factors) if o["interactions"] else " + ".join(f"C({x}, Sum)" for x in factors)
    res.code = ctx.code_intro(deps + factors + covs) + f"from statsmodels.multivariate.manova import MANOVA\nprint(MANOVA.from_formula('{' + '.join(deps)} ~ {formula}{''.join(' + ' + c for c in covs)}', data=df).mv_test())\n"
    return res
