"""Describe: frequencies, descriptives, explore, crosstabs, tables and
multiple response."""

from __future__ import annotations

import math
import re
import warnings

import numpy as np
import pandas as pd
from scipy import stats

from .. import survey
from ..happened import control_of, happened_of, told_of
from ..datasets import Problem, code_key, missing_mask
from ..ratings import either_side, ends_in_words, how_far, in_order
from ..results import (Result, as_said, in_a_line, in_and_out, in_step, like_a_year, bar_chart, box_chart, chance, col, diverging_chart, dot_chart, mosaic_chart, fmt_n, fmt_num, fmt_p, format_value, histogram, line_chart, listed, rain_chart, rare_chart, yes_chart, rare_gap, rare_in_words, scatter_chart, significant, size_word, told)
from . import WEIGHT_COL as W, Opt, Slot, plain_code, procedure
from .periods import made_from, not_whole, of_every
from .small import HIDE, STAR, hidden_in, hidden_in_banner, note as small_note, to_hide

ANY = ("number", "text", "date")
CAT = ("nominal", "ordinal")


# ---------------------------------------------------------------- shared

def shape(x: np.ndarray, n: int, sd: float) -> dict:
    """Skewness and excess kurtosis with the small-sample correction (what
    SPSS and R's e1071 type 2 give; scipy.stats' skew and kurtosis with
    bias=False), from one pass over the deviations: scipy's own takes each
    moment separately, a quarter of a second a variable on a million cases."""
    if not (n > 2 and sd > 0):
        return {"skew": float("nan"), "kurtosis": float("nan")}
    d = x - x.mean()
    d2 = d * d
    m2, m3 = float(d2.mean()), float((d2 * d).mean())
    out = {"skew": math.sqrt(n * (n - 1.0)) / (n - 2.0) * m3 / m2 ** 1.5, "kurtosis": float("nan")}
    if n > 3:
        m4 = float((d2 * d2).mean())
        out["kurtosis"] = 1.0 / (n - 2) / (n - 3) * ((n * n - 1.0) * m4 / m2 ** 2 - 3 * (n - 1) ** 2.0)
    return out


def describe_numbers(x: np.ndarray, w: np.ndarray | None = None) -> dict:
    """The usual summaries of one variable. With weights: weighted
    estimates, the mean's standard error by linearisation."""
    x = np.asarray(x, dtype="float64")
    n = len(x)
    out: dict = {"n": n}
    if n == 0:
        return out
    if w is None:
        quartiles = np.percentile(x, [25, 75], method="weibull")         # one pass for both
        mean = float(x.mean())
        sd = float(x.std(ddof=1)) if n > 1 else float("nan")
        out.update(mean=mean, sd=sd, se=sd / math.sqrt(n) if n > 1 else float("nan"), variance=sd ** 2 if n > 1 else float("nan"),
                   median=float(np.median(x)), q1=float(quartiles[0]), q3=float(quartiles[1]),
                   **shape(x, n, sd), sum=float(x.sum()), wn=float(n))
        if n > 2:
            out["se_skew"] = math.sqrt(6.0 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3)))
        if n > 3:
            out["se_kurtosis"] = math.sqrt(4.0 * (n * n - 1) * out.get("se_skew", float("nan")) ** 2 / ((n - 3) * (n + 5)))
    else:
        dof = survey.design_df(w)                    # the design's, when the weights carry strata or clusters
        mean, se = survey.mean_se(x, w)
        w = np.asarray(w, dtype="float64")
        var = survey.wvar(x, w) if n > 1 else float("nan")
        sd = math.sqrt(var) if n > 1 else float("nan")
        m2 = float(np.sum(w * (x - mean) ** 2) / np.sum(w))
        out.update(mean=mean, sd=sd, se=se, variance=var, median=survey.wquantile(x, w, 0.5), q1=survey.wquantile(x, w, 0.25), q3=survey.wquantile(x, w, 0.75),
                   skew=float(np.sum(w * (x - mean) ** 3) / np.sum(w) / m2 ** 1.5) if m2 > 0 else float("nan"),
                   kurtosis=float(np.sum(w * (x - mean) ** 4) / np.sum(w) / m2 ** 2 - 3) if m2 > 0 else float("nan"),
                   sum=float(np.sum(w * x)), wn=float(np.sum(w)), eff=survey.kish_n(w))
    out.update(min=float(x.min()), max=float(x.max()), range=float(x.max() - x.min()), iqr=out["q3"] - out["q1"])
    out["dof"] = (n - 1) if w is None else dof     # what a t test or an interval for the mean uses
    if n > 1 and out["dof"] >= 1 and not math.isnan(out["se"]):
        t = stats.t.ppf(0.975, out["dof"])
        out.update(ci_lo=out["mean"] - t * out["se"], ci_hi=out["mean"] + t * out["se"])
    return out


def proportion_ci(count: float, n: float, level: float = 0.95) -> tuple[float, float]:
    """Wilson's interval for an unweighted proportion."""
    if n <= 0:
        return float("nan"), float("nan")
    z = stats.norm.ppf(0.5 + level / 2)
    p = count / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def logit_ci(p: float, se: float, df: float, level: float = 0.95) -> tuple[float, float]:
    """An interval for a weighted proportion, made on the logit scale so it
    stays between 0 and 1 (survey::svyciprop's "logit")."""
    if not 0 < p < 1 or not se > 0:
        return p, p
    t = stats.t.ppf(0.5 + level / 2, df)
    logit = math.log(p / (1 - p))
    s = se / (p * (1 - p))
    return tuple(1 / (1 + math.exp(min(-end, 700.0))) for end in (logit - t * s, logit + t * s))      # beyond 700 it is nought, and exp would overflow


def weights_note(ctx, n: int, w=None, what: str = "counts and percentages are weighted") -> str:
    """The line under a weighted table. Given the cases' weights it adds
    their effective sample size (Kish): what the cases are worth once the
    weights are unequal, and the number to judge a small group by."""
    if not ctx.weighted:
        return ""
    eff = f" (effective sample size {survey.kish_n(w):,.0f})" if w is not None and len(w) > 1 else ""
    return f"Weighted by {ctx.weight_words()}: {what}; {n:,} cases were used{eff}."


SMALL_BASE = 30         # a group with fewer cases than this is flagged: a figure on so few is not one to rely on


def small_base_notice(res, ctx, name: str, labels: list, cases: list, worth: list | None = None, where: str = "") -> None:
    """Say which groups of a variable rest on few cases. worth: what each
    group's cases are worth once weighted, where a weight is on. where: the
    layer of a table that has several, "Region = North"."""
    where = f" where {where}" if where else ""
    small = [str(l) for l, n in zip(labels, cases) if 0 < n < SMALL_BASE]
    uneven = [str(l) for l, n, e in zip(labels, cases, worth if worth is not None else cases) if n >= SMALL_BASE > e and e < 0.5 * n]

    def names(some: list[str]) -> str:
        return ", ".join(f"“{l}”" for l in some[:5]) + (f" and {len(some) - 5} more" if len(some) > 5 else "")

    if small:
        one = len(small) == 1
        res.notice(f"{len(small)} group{'' if one else 's'} of {ctx.short(name)} {'has' if one else 'have'} fewer than {SMALL_BASE} cases{where} ({names(small)}). "
                   f"A percentage or an average on so few is too uncertain to rely on.", "warn")
    if uneven:
        one = len(uneven) == 1
        res.notice(f"{len(uneven)} group{'' if one else 's'} of {ctx.short(name)} {'is' if one else 'are'} worth fewer than {SMALL_BASE} cases once weighted{where} ({names(uneven)}), because the weights in {'it' if one else 'them'} are very uneven. "
                   f"A percentage or an average on so few is too uncertain to rely on.", "warn")


def _marked_words(ctx, name: str) -> str:
    """A variable's marked codes as a sentence names them: “(DK)” and
    “(Refused)”, or "values marked as missing" when there are many."""
    v = ctx.var(name)
    words = list(dict.fromkeys((v.get("values") or {}).get(code_key(c)) or code_key(c) for c in v.get("missing") or []))
    if not words or len(words) > 3 or v.get("missing_range"):
        return "values marked as missing"
    quoted = [f"“{w}”" for w in words]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]


# ---------------------------------------------------------------- frequencies

MOST_ANSWERS = 11               # 0 to 10


def shared_answers(ctx, given: dict[str, list]) -> tuple[list[float], list[str]]:
    """The answers a set of number questions have in common, lowest first,
    with their labels. given: the codes found in each question, without the
    ones marked as missing. An answer nobody gave still has its place: it
    is on the scale if it has a label, or stands between answers without
    one. Otherwise the middle would move with what people happened to say.
    Refuses questions that label an answer differently."""
    said: dict[float, tuple[str, str]] = {}
    labelled: dict[str, list[float]] = {}
    for name in given:
        v = ctx.var(name)
        if v["type"] != "number":
            raise Problem(f"{ctx.short(name)} holds words, and this needs numbers that run from low to high. Number its answers first: Data, Change, Number the categories.")
        found = {float(c) for c in given[name]}
        for key, label in (v.get("values") or {}).items():
            try:
                code = float(key)
            except ValueError:
                continue
            if code not in found and missing_mask(pd.Series([code]), v).iloc[0]:
                continue
            was = said.setdefault(code, (label, name))
            labelled.setdefault(name, []).append(code)
            if was[0].strip().casefold() != label.strip().casefold():
                raise Problem(f"These questions do not share the same answers: {code:g} is “{was[0]}” in {ctx.short(was[1])} and “{label}” in {ctx.short(name)}. If one of them runs the other way round, reverse it first, under Data, Change.")
    seen = {float(c) for codes in given.values() for c in codes}
    for name in given:                  # a question with no label at an end runs as far as it does in the whole file
        used = [float(c) for c in given[name]]
        own = labelled.get(name) or [math.inf]
        if used and not (min(own) <= min(used) and max(own) >= max(used)):
            whole = ctx.whole_scale(name)
            if whole and all(c.is_integer() for c in whole) and whole[-1] - whole[0] < MOST_ANSWERS:
                seen.update(whole)
                worded = ends_in_words(ctx.label(name))
                if worded and worded[0] <= whole[0] and whole[-1] <= worded[1]:         # nobody need have given its lowest answer
                    seen.update(float(c) for c in range(int(worded[0]), int(worded[1]) + 1))
    seen = sorted(seen)
    codes = sorted({*seen, *said})
    if any(c not in said for c in seen) and all(c.is_integer() for c in codes):
        between = [float(c) for c in range(int(codes[0]), int(codes[-1]) + 1)] if codes[-1] - codes[0] < 2 * MOST_ANSWERS else []
        # Labels at both ends say what the scale runs between, however few of its points were used.
        if codes[0] in said and codes[-1] in said and len(between) <= MOST_ANSWERS or len(between) - len(codes) <= len(codes) // 2:
            codes = between or codes
    if len(codes) > MOST_ANSWERS:
        longest = max(given, key=lambda n: len(given[n]))
        raise Problem(f"{ctx.short(longest)} has {len(given[longest])} different answers" + (f", and there are {len(codes)} in all" if len(codes) > len(given[longest]) else "")
                      + f". This takes questions with up to {MOST_ANSWERS} answers between them. Cut a measure into bands first, under Data, Change.")
    return codes, [said[c][0] if c in said else f"{c:g}" for c in codes]


def ends_missing(ctx, name: str, given: list, codes: list[float]) -> list[float]:
    """The ends of a shared scale that a question may not have offered:
    nobody gave them, and it has no label for them."""
    labelled = ctx.var(name).get("values") or {}
    return [c for c in (codes[0], codes[-1]) if c not in {float(g) for g in given} and not labelled.get(code_key(c))]


def scale_words(items: list[tuple[str, list[float]]], answers: list[str]) -> dict:
    """The headline and description of a chart centred on the middle answer.
    items: each question's name, and the percentage giving each answer."""
    k = len(answers)
    upper = slice(k // 2 + k % 2, k)
    lean = [(name, sum(values[upper])) for name, values in items]
    top = max(lean, key=lambda x: x[1])
    over = "above the middle" if k % 2 else "in the upper half"
    return {"headline": f"“{top[0]}” leaned furthest towards “{answers[-1]}”" if len(items) > 1 else f"{fmt_num(top[1], 1)}% of answers to “{top[0]}” were {over}",
            "description": ((f"A bar for each of {len(items)} items" if len(items) > 1 else "One bar") + f", split into the answers {_and(answers)}, lowest to the left. "
                            + ("The middle answer is split across the centre line. " if k % 2 else "The centre line falls between the two middle answers. ")
                            + "Answers " + over + ": " + listed(sorted(lean, key=lambda x: -x[1]), most=len(lean)) + ".")}


def _scale_chart(ctx, items):
    """Items of a rating scale in one chart, each bar centred on the middle
    answer: the answers below it to the left, those above to the right, and
    the middle one split across the centre. Only when the items share their
    answers, labelled alike, from 2 to 11 of them. items: each question's
    name, the percentage giving each code, and its cases."""
    try:
        codes, answers = shared_answers(ctx, {name: [c for c, m in zip(shares, ctx.is_marked(name, list(shares))) if not m] for name, shares, _ in items})
    except Problem:
        return None
    if len(codes) < 2 or any(ends_missing(ctx, name, list(shares), codes) for name, shares, _ in items):
        return None
    k = len(codes)
    drawn = [(name, [float(shares.get(c, 0.0)) for c in codes], n) for name, shares, n in items]
    return told(diverging_chart("Answers to " + (ctx.short(items[0][0]) if len(items) == 1 else f"{len(items)} items"), answers,
                                [{"name": ctx.label(name), "values": values, "n": n} for name, values, n in drawn],
                                neutral=k // 2 if k % 2 else None, x_label="% of cases with an answer"),
                n=max(n for *_, n in items), **scale_words([(ctx.short(name), values) for name, values, _ in drawn], answers))


def _most_common(ctx, name: str, sums) -> tuple[str, list[str]]:
    """The start of the sentence naming the most common answer, and the
    labels of every answer that ties for it (#254): which of two equal
    answers came first is only the order they sort in, so both are named.
    Past three ties it says how many rather than list them."""
    top = float(sums.max())
    tops = [ctx.vlabel(name, v) for v, w in sums.items() if np.isclose(float(w), top, rtol=1e-9, atol=0)]
    short = ctx.short(name)
    if len(tops) == 1:
        return f"The most common answer for {short} was “{tops[0]}”, given by", tops
    if len(tops) == len(sums):
        return f"{'Both' if len(tops) == 2 else f'All {len(tops)}'} answers for {short} were equally common, each given by", tops
    if len(tops) <= 3:
        return f"The most common answers for {short} were " + _and(tops) + ", each given by", tops
    return f"{len(tops)} answers tied as the most common for {short}, each given by", tops


def _most_common_headline(short: str, tops: list[str], answers: int) -> str:
    if len(tops) == 1:
        return f"“{tops[0]}” was the most common answer for {short}"
    if len(tops) == answers:
        return f"{'Both' if answers == 2 else f'All {answers}'} answers for {short} were equally common"
    if len(tops) <= 3:
        return _and(tops) + f" tied as the most common answers for {short}"
    return f"{len(tops)} answers tied as the most common for {short}"


def _and(labels: list[str]) -> str:
    quoted = [f"“{x}”" for x in labels]
    return ", ".join(quoted[:-1]) + " and " + quoted[-1]


@procedure(
    "frequencies", "describe", "Frequencies", "How many cases gave each answer?",
    slots=[Slot("vars", "Variables", types=ANY, max=None, hint="One table for each")],
    options=[
        Opt("chart", "Chart", "select", "bar", (("bar", "Bar chart"), ("scale", "One chart of all the items, centred on the middle answer"), ("none", "No chart"))),
        Opt("order", "Order", "select", "value", (("value", "By value"), ("count", "Most common first"))),
        Opt("ci", "95% confidence intervals for the percentages", "check", False),
        Opt("statistics", "Mean, median and spread for numbers", "check", False),
        HIDE,
    ],
    about="A table of counts and percentages for each variable, with a bar chart.",
)
def frequencies(ctx, slots, o):
    res = Result("Frequencies")
    scale, held = [], []          # for a scale chart: each item's answers, and its own chart should the items not match
    for name in res.each(slots["vars"], ctx.short):
        var = ctx.var(name)
        counted = ctx.counted_codes([name])           # the file's base is everyone asked: its marked codes are answers here
        df = ctx.frame([name], drop=False, codes=counted)
        total_w = float(df[W].sum())
        valid = df.dropna(subset=[name])
        n_valid, w_valid = len(valid), float(valid[W].sum())
        if not n_valid:
            res.notice(f"{name} has no valid values.", "warn")
            continue
        few = o["hide"]
        if few and n_valid < few:
            res.notice(f"{ctx.short(name)} has fewer than {few:g} cases with an answer, so nothing is shown.", "warn")
            continue
        grouped = valid.groupby(name, sort=True)[W].agg(["sum", "count"])
        if ctx.var(name)["type"] == "text":
            grouped = grouped.loc[ctx.levels(name, valid[name])]
        if o["order"] == "count":
            grouped = grouped.sort_values("sum", ascending=False, kind="mergesort")
        months = not counted and not few and o["order"] != "count" and 2 < len(grouped) <= 400 and made_from(ctx, name) is not None
        if months:                                    # nobody in March is a figure of its own, and not a month to be left out
            every = of_every(ctx, name, grouped.index)
            grouped = grouped.reindex(every, fill_value=0) if len(every) <= 150 else grouped
        shown = grouped
        too_many = len(grouped) > 150
        if too_many:
            shown = grouped.sort_values("sum", ascending=False, kind="mergesort").iloc[:150]
        # With the marked codes counted, "valid" would be the wrong word for a column that has "don't know" in it.
        nobody_missing = not counted and len(df) == n_valid                # and the two percentages are one
        of_valid = "Percent" if nobody_missing else "Percent of those asked" if counted else "Valid percent"
        cols = [col("value", ctx.short(name)), col("count", "Count", "n"), *([] if nobody_missing else [col("pct", "Percent", "pct")]), col("valid_pct", of_valid, "pct")]
        if var.get("measure") != "nominal" or in_order(tuple(str(ctx.vlabel(name, v)) for v in grouped.index)) is not None:             # so much of the way through regions says nothing
            cols.append(col("cum_pct", "Cumulative percent", "pct"))
        if o["ci"]:
            cols += [col("lo", "95% CI from", "pct"), col("hi", "to", "pct")]
        rows, cum = [], 0.0
        for value, r in shown.iterrows():
            cum += r["sum"]
            row = {"value": ctx.vlabel(name, value), "count": r["sum"], "pct": 100 * r["sum"] / total_w, "valid_pct": 100 * r["sum"] / w_valid,
                   "cum_pct": None if too_many or o["order"] == "count" else 100 * cum / w_valid}
            if o["ci"]:
                p = r["sum"] / w_valid
                if ctx.weighted:
                    ind = (valid[name] == value).to_numpy(dtype="float64")
                    wv = ctx.w(valid)
                    _, se = survey.mean_se(ind, wv)
                    lo, hi = logit_ci(p, se, survey.design_df(wv))
                else:
                    lo, hi = proportion_ci(r["sum"], w_valid)
                row.update(lo=100 * lo, hi=100 * hi)
            rows.append(row)
        if too_many:
            rest = w_valid - float(shown["sum"].sum())
            rows.append({"value": f"({len(grouped) - 150:,} other values)", "count": rest, "pct": 100 * rest / total_w, "valid_pct": 100 * rest / w_valid})
        veil = np.zeros(len(rows), dtype=bool)
        if few:
            each = [*shown["count"], *([n_valid - int(shown["count"].sum())] if too_many else [])]
            veil = to_hide([*each, n_valid], [range(len(each) + 1)], few)[:-1]
            for r in (r for r, gone in zip(rows, veil) if gone):
                r.update({k: STAR for k in ("count", "pct", "valid_pct", "lo", "hi") if k in r})
            if veil.any():                                  # the step from one to the next would give a hidden one away
                cols = [c for c in cols if c["key"] != "cum_pct"]
        few_missing = bool(few and 0 < len(df) - n_valid < few)
        if few_missing:
            cols = [c for c in cols if c["key"] != "pct"]
        rows.append({"value": "Total" if nobody_missing else "Total asked" if counted else "Total valid", "count": w_valid, "pct": 100 * w_valid / total_w, "valid_pct": 100.0, "_total": True})
        missing_w = total_w - w_valid
        if missing_w > 0 and not few_missing:
            rows.append({"value": "Not asked, or blank" if counted else "Missing", "count": missing_w, "pct": 100 * missing_w / total_w})
            rows.append({"value": "Total", "count": total_w, "pct": 100.0, "_total": True})
        notes = [weights_note(ctx, n_valid if few_missing else len(df)), ctx.base_note([name]), small_note(few) if veil.any() else "",
                 f"Fewer than {few:g} cases {'were not asked or left it blank' if counted else 'have no answer'}." if few_missing else ""]
        if ctx.weighted and n_valid > 1:
            notes.append(f"Effective sample size of the {n_valid:,} cases {'asked' if counted else 'with an answer'}: {survey.kish_n(ctx.w(valid)):,.0f}. Unequal weights make them worth that many equally weighted cases.")
        if o["ci"]:
            notes.append(f"Intervals are for the {'percentages of those asked' if counted else 'valid percentages'}: " + ("made on the logit scale from linearised standard errors." if ctx.weighted else "Wilson's method."))
        res.table(ctx.label(name), cols, rows, notes)
        gone = len(df) - n_valid if not few_missing else 0
        most, tops = _most_common(ctx, name, grouped["sum"])
        tied = np.isclose(grouped["sum"].to_numpy(dtype="float64"), float(grouped["sum"].max()), rtol=1e-9, atol=0)
        at_top = shown.index.isin(grouped.index[tied])
        # Seven in a hundred were opened again: that is what is wanted, and not that No is the commoner answer.
        said = [ctx.vlabel(name, v) for v in grouped.index]
        if months:
            top, level = fmt_num(float(grouped["sum"].max()), 0), len(tops) > 1
            where = f"{len(tops)} of the {len(grouped)}, level" if len(tops) > 3 else _and(tops) if level else f"“{tops[0]}”"
            found = f"{where} had the most, with {top}{' each' if level else ''}"
            res.sentence(f"By {ctx.short(name)}, {where} had the most: {top}{' each' if level else ''} of the {fmt_n(n_valid)} cases{' with a date' if gone else ''} ({fmt_num(100 * float(grouped['sum'].max()) / w_valid, 1)}%)" + (f". {fmt_n(gone)} were missing." if gone else "."))
        yes = the_yes(said) if len(said) == 2 and not counted and not veil.any() and len(tops) == 1 else None
        if months:
            pass
        elif yes is not None:
            share = fmt_num(100 * float(grouped["sum"].iloc[yes]) / w_valid, 1)
            found = f"{share}% have “{said[yes]}” for {ctx.short(name)}"
            res.sentence(f"{share}% of the {fmt_n(n_valid)} cases with an answer have “{said[yes]}” for {ctx.short(name)}" + (f" ({fmt_n(gone)} were missing)." if gone else "."))
        elif not veil[: len(shown)][at_top].any():
            res.sentence(f"{most} {fmt_num(100 * grouped['sum'].max() / w_valid, 1)}% of the "
                     + (f"{fmt_n(n_valid)} cases asked, {_marked_words(ctx, name)} included" + (f" ({fmt_n(gone)} were not asked or left it blank)." if gone else ".")
                        if counted else
                        f"{fmt_n(n_valid)} cases with an answer" + (f" ({fmt_n(gone)} were missing)." if gone else ".")))
        else:
            tops = []
            res.sentence(f"{ctx.short(name)} was answered by {fmt_n(n_valid)} cases, too thinly spread to name the most common answer.")
        if not counted and not veil.any() and (stages := how_far(said)):          # whoever was appointed was shortlisted first
            here = dict(zip(said, grouped["sum"]))
            got = [100 * sum(float(here[s]) for s in stages[i:]) / w_valid for i in range(1, len(stages))]
            res.sentence(f"{fmt_num(got[0], 0)}% got to “{stages[1]}” or further, " + in_a_line([f"{fmt_num(g, 0)}% to “{s}”" for g, s in zip(got[1:], stages[2:])]) + ".")
        elif not counted and not veil.any() and yes is None and len(slots["vars"]) <= 3 and (sides := either_side(said)):       # how many were satisfied, which the commonest answer does not say
            here = dict(zip(said, grouped["sum"]))
            high, low = ((in_a_line([f"“{s}”" for s in side]).replace(" and ", " or "), fmt_num(100 * sum(float(here[s]) for s in side) / w_valid, 1)) for side in sides)
            res.sentence(f"{high[0]} was given by {high[1]}%, and {low[0]} by {low[1]}%.")
        if counted:
            valid = valid[~missing_mask(valid[name], var)]     # what follows is about the answers themselves: a 98 is not a number to average or to plot
        if o["statistics"] and veil.any():
            res.notice(f"The statistics of {ctx.short(name)} are left out: with the counts that are shown, its mean and spread would give hidden ones away.")
        elif o["statistics"] and var["type"] == "number" and len(valid):
            d = describe_numbers(valid[name].to_numpy(), ctx.w(valid) if ctx.weighted else None)
            for key, end in (("min", valid[name].min()), ("max", valid[name].max())):
                if few and int((valid[name] == end).sum()) < few:           # the one person who gave it
                    d[key] = STAR
            res.table(f"{ctx.short(name)}: statistics", [col("n", "Valid N", "int"), col("mean", "Mean"), col("median", "Median"), col("sd", "Std. deviation"), col("min", "Minimum", "auto"),
                                                        col("max", "Maximum", "auto"), col("q1", "25th percentile"), col("q3", "75th percentile")], [d])
        if o["chart"] == "scale" and veil.any():
            res.notice(f"{ctx.short(name)} is left out of the chart of all the items, because some of its numbers are hidden.")
        elif o["chart"] == "scale":
            scale.append((name, {v: 100 * w / w_valid for v, w in grouped["sum"].items()}, n_valid))
        drawn = "% of those asked" if counted else "% of cases" if nobody_missing else "% of cases with an answer"
        counted_down = o["order"] == "count" and len(shown) > 40 and not veil.any()          # of a long list, the 20 most common
        in_it = shown.iloc[:20] if counted_down else shown
        if months and o["chart"] == "bar" and not o["ci"]:                     # how many there were each month, and a line where a bar each has no room
            at, counts = [ctx.vlabel(name, v) for v in grouped.index], [float(v) for v in grouped["sum"]]
            what = "Cases, weighted" if ctx.weighted else "Cases"
            res.chart(told(line_chart(ctx.label(name), at, [{"name": what, "values": counts}], y_label=what, decimals=0, y_min=0) if len(at) > 14 else
                           bar_chart(ctx.label(name), at, [{"name": what, "values": counts}], y_label=what, decimals=0),
                           headline=found,
                           description=f"{'A line' if len(at) > 14 else 'Bars'} for how many of the {fmt_n(n_valid)} cases each has, from “{at[0]}” to “{at[-1]}”: {listed(sorted(zip(at, counts), key=lambda x: -x[1]), '', decimals=0)}.", n=n_valid))
        elif o["chart"] in ("bar", "scale") and (len(shown) <= 40 or counted_down and o["chart"] == "bar"):
            secret = {v for v, gone in zip(shown.index, veil) if gone}
            ranked = [(ctx.vlabel(name, v), 100 * w / w_valid) for v, w in grouped["sum"].sort_values(ascending=False, kind="mergesort").items() if v not in secret]
            (held.append if o["chart"] == "scale" else res.chart)(told(bar_chart(ctx.label(name) + (f", the {len(in_it)} most common" if counted_down else ""), [ctx.vlabel(name, v) for v in in_it.index], [{"name": drawn, "values": [None if gone else 100 * v / w_valid for v, gone in zip(in_it["sum"], veil)]}],
                                     y_label=drawn, suffix="%", horizontal=len(in_it) > 8 or max(len(ctx.vlabel(name, v)) for v in in_it.index) > 18,
                                     errors=[[None if r["lo"] == STAR else [r["lo"], r["hi"]] for r in rows[:len(in_it)]]] if o["ci"] else None),       # design-based with a weight on
                           headline=found if yes is not None else _most_common_headline(ctx.short(name), tops, len(grouped)) if tops else f"The answers to {ctx.short(name)}, small numbers hidden",
                           description=f"A bar chart of {ctx.short(name)}, as a percentage of the {fmt_n(n_valid)} cases {'asked' if counted else 'with an answer'}: {listed(ranked)}." + (" Small numbers are hidden." if secret else ""),
                           n=n_valid))
        elif o["chart"] in ("bar", "scale") and few and var["type"] == "number":
            res.notice(f"{ctx.short(name)} has no chart: it has too many values for a bar each, and the bars of a histogram would show the small numbers.")
        elif o["chart"] in ("bar", "scale") and var["type"] == "number":
            h = histogram(ctx.label(name), valid[name].to_numpy(), x_label=ctx.short(name), weights=ctx.w(valid) if ctx.weighted else None, normal=False)
            if h:
                (held.append if o["chart"] == "scale" else res.chart)(told(h, headline=f"How {ctx.short(name)} is spread across {fmt_n(len(valid))} cases",
                               description=f"A histogram of {ctx.short(name)} for the {fmt_n(len(valid))} cases with a value, from {float(valid[name].min()):,.6g} to {float(valid[name].max()):,.6g}.",
                               n=len(valid)))
        if months and (note := not_whole(ctx, name)):
            res.notice(note, "info")
    if o["chart"] == "scale" and scale:
        chart = _scale_chart(ctx, scale)
        if chart:
            res.chart(chart)
        else:
            res.notice("The items do not share the same answers (from 2 to 11 of them, labelled alike), so each has a chart of its own.", "info")
            for c in held:
                res.chart(c)
    res.code = ctx.code_intro(slots["vars"], ctx.counted_codes(slots["vars"])) + "\n".join(
        (f"counts = df.groupby({n!r})[{ctx.weight!r}].sum()" if ctx.weighted else f"counts = df[{n!r}].value_counts().sort_index()") + f"\nprint(pd.DataFrame({{'count': counts, 'valid %': 100 * counts / counts.sum()}}))"
        for n in slots["vars"]) + "\n"
    if len(slots["vars"]) == 1 and not o["hide"]:
        from .listing import offer

        offer(ctx, res, slots["vars"][0], [])
    return res


# ---------------------------------------------------------------- descriptives

def _pulled(r: dict, fig) -> str:
    """Said of incomes and blood tests, where the average is nobody's: the middle one, and what moved the average off it."""
    lean, sd, middle = (r.get(k) for k in ("skew", "sd", "median"))
    if any(x is None or not math.isfinite(x) for x in (lean, sd, middle)) or r["n"] < 20 or abs(lean) < 1.5 or abs(r["mean"] - middle) < 0.2 * sd or fig(middle) == fig(r["mean"]):
        return ""
    if middle == r.get("min" if lean > 0 else "max"):               # a claim that most never made: nobody has less than nothing
        return f" At least half the cases were {fig(middle)}, and {'a few high values pull the average up' if lean > 0 else 'a few low values pull the average down'}."
    return f" Half the cases were {fig(middle)} or {'less, as a few high values pull' if lean > 0 else 'more, as a few low values pull'} the average {'up' if lean > 0 else 'down'}."


STAT_COLS = [("n", "N", "int"), ("mean", "Mean", "num"), ("se", "Std. error", "num"), ("sd", "Std. deviation", "num"), ("variance", "Variance", "num"),
             ("min", "Minimum", "auto"), ("max", "Maximum", "auto"), ("range", "Range", "auto"), ("sum", "Sum", "auto"), ("median", "Median", "num"),
             ("q1", "25th percentile", "num"), ("q3", "75th percentile", "num"), ("skew", "Skewness", "num"), ("kurtosis", "Kurtosis", "num")]


_A_LEVEL = re.compile(r"\bL_?A?_?(eq|max|min|\d0)|noise|sound|loud|traffic", re.I)
_IN_DB = re.compile(r"\bdb ?\(?a?\)?(?![a-z])|decibel", re.I)
_OF_AN_EAR = re.compile(r"hearing|threshold|\bHL\b|gain|signal|insulation|reduction|difference|\bL_?A?_?(max|min|\d0)", re.I)          # and a peak is no level to add up


def as_sound(ctx, name: str, sets: list[tuple[str, np.ndarray]]) -> str:
    """Decibels do not add up as metres do: 50 and 70 together are 67, and
    not 60. What each set of readings comes to by its energy, where that is
    another figure than its mean; nothing for what is no level of noise."""
    label = f"{ctx.label(name)} {name}".replace("_", " ")
    if ctx.weighted or not _IN_DB.search(label) or not _A_LEVEL.search(label) or _OF_AN_EAR.search(label):
        return ""
    sets = [(what, y[~np.isnan(y)]) for what, y in sets]
    sets = [(what, y) for what, y in sets if len(y) > 1 and 0 < y.min() and y.max() < 200]
    came = [(what, float(10 * np.log10(np.mean(10 ** (y / 10)))), float(y.mean())) for what, y in sets]
    if not came or len(came) > 12 or max(level - mean for _, level, mean in came) < 0.5:
        return ""
    return ("Noise adds up by its energy, so a loud reading counts for more than a mean gives it. Worked out that way, as noise reports do, and with each reading as long as the next, "
            + in_a_line([f"{what} comes to {level:.1f} dB" for what, level, _ in came]) + ".")


def on_one_scale(labels: list[str], rows: list[dict]) -> bool:
    """Whether three or more averages can be set side by side, as marks out
    of 100 and ratings from 1 to 5 can, and age beside income cannot."""
    if len(rows) < 3 or any(not r.get("n") or r.get("max") is None or not r.get("sd") for r in rows):
        return False
    units = {m[1] if (m := re.search(r"\(([^()]*)\)\s*$", label)) else "" for label in labels}
    tops, spreads, lows = ([float(r[k]) for r in rows] for k in ("max", "sd", "min"))
    return len(units) == 1 and min(lows) >= 0 and max(tops) <= 2 * min(tops) and max(spreads) <= 3 * min(spreads) and not any(_NOT_BESIDE.search(label) for label in labels)


# Numbers of a kind of their own: an age of 70 is not higher than a mark of 65.
_NOT_BESIDE = re.compile(r"\b(age|year|height|weight|bmi|temperature|pulse|income|salary|price|distance|duration|minutes|hours|days)\b", re.I)


def _both_together(a: dict, b: dict) -> str:
    """What the budget and the actual each come to, where they are asked about side by side."""
    if a.get("sum") is None or b.get("sum") is None:
        return ""
    each = [as_said(r["variable"], lambda x: fmt_num(x, 0 if float(x).is_integer() else 2)) for r in (a, b)]
    return f" Added together, {each[0][0]} comes to {each[0][1](a['sum'])} and {each[1][0]} to {each[1][1](b['sum'])}."


def _of_the_one_before(ctx, names: list[str]) -> str:
    """How many who were shown it clicked, and how many of those signed up."""
    from .rate import one_after_another

    if ctx.weighted or not 2 <= len(names) <= 12:
        return ""
    df = ctx.frame(names, numeric=names)
    steps = one_after_another([ctx.short(n) for n in names], [df[n].to_numpy(dtype="float64") for n in names])
    said = [f"{'comes ' if i == 0 else ''}to {fmt_num(pc, 0 if pc >= 10 else 1 if pc >= 1 else 2)}% of {ctx.short(names[of])}" for i, (_, of, pc) in enumerate(steps)]
    if not steps:
        return ""
    told = f" {in_a_line([f'{ctx.short(names[which])} {x}' for (which, _, _), x in zip(steps, said)], 12)}."
    spent = [n for n in names if re.fullmatch(r"\s*(?:(?:ad(?:vert(?:ising)?)?|total|media|marketing) )?(?:spend|spent|cost)\s*\([£$€]\)\s*", ctx.short(n), re.I)]
    if len(spent) != 1:
        return told
    what, money = as_said(ctx.short(spent[0]), lambda x: fmt_num(x, 2))
    of_each = [(names[which], d) for which, _, _ in steps[-2:] if len(d := df[[spent[0], names[which]]].dropna()) and d[names[which]].sum() > 0 and d[spent[0]].min() >= 0]
    return told + (f" {what} comes to {' and '.join(f'{money(float(d[spent[0]].sum() / d[n].sum()))} for each of the {ctx.short(n)}' for n, d in of_each)}." if of_each else "")


def _came_and_went(ctx, name: str, say) -> str:
    df = ctx.frame([name], numeric=[name])
    return in_and_out(ctx.short(name), df[name].astype("float64") * (ctx.w(df) if ctx.weighted else 1.0), say)


def _not_the_same_cases(ctx, names: list[str], a: dict, b: dict) -> str:
    """What 70 houses were put up for beside what the 45 sold so far went for:
    two averages of different houses, so the ones with both are told too."""
    few, many = sorted([a["n"], b["n"]])
    if len(names) != 2 or few >= 0.95 * many or few < 2 or not (a["mean"] and b["mean"]) or not 1 / 3 < a["mean"] / b["mean"] < 3:
        return "."
    both = ctx.frame(names, numeric=names).dropna()
    said = f", over {fmt_n(b['n'])}."
    if len(both) < 2:
        return said
    means = [describe_numbers(both[n].to_numpy(), ctx.w(both) if ctx.weighted else None)["mean"] for n in names]
    x, y = (as_said(r["variable"], in_step([r["sd"]], [r["mean"]]))[1](m) for r, m in zip((a, b), means))
    return f"{said} Those are not all the same cases: of the {fmt_n(len(both))} with both, the averages were {x} and {y}."


@procedure(
    "descriptives", "describe", "Descriptives", "What are the average and spread of these measures?",
    slots=[Slot("vars", "Variables", measures=("scale", "ordinal", "nominal"), max=None)],
    options=[
        Opt("stats", "Show", "checks", ["n", "mean", "se", "sd", "min", "max"], tuple((k, l) for k, l, _ in STAT_COLS)),
        Opt("ci", "95% confidence interval for the mean", "check", False),
        Opt("chart", "Dot plot of the means with their 95% intervals", "check", False,
            hint="One axis for all of them, so it suits measures on the same scale, such as the items of a questionnaire"),
        Opt("parts", "What each adds up to, and its share of them all", "check", False,
            hint="For variables that are parts of one whole, such as votes for each party or what was spent each quarter. The chart then shows the totals"),
    ],
    about="Mean, standard deviation, minimum and maximum for each variable, on one line each.",
)
def descriptives(ctx, slots, o):
    """With what the average hides where a few values pull it well away from the middle one."""
    res = Result("Descriptives")
    rows = []
    for name in slots["vars"]:
        df = ctx.frame([name], numeric=[name])
        d = describe_numbers(df[name].to_numpy(), ctx.w(df) if ctx.weighted else None)
        rows.append({"variable": ctx.short(name), **d})
    chosen = o["stats"] or ["n", "mean", "sd"]
    parts = o.get("parts") and len(rows) > 1
    whole = sum(r.get("sum") or 0.0 for r in rows)
    shares = parts and whole > 0 and all((r.get("sum") or 0.0) >= 0 for r in rows)          # with money going both ways there is no whole to take a share of
    if shares:
        for r in rows:
            r["share"] = 100 * (r.get("sum") or 0.0) / whole
    marks = [] if parts else out_of([ctx.label(n) for n in slots["vars"]], rows)
    for r, most in zip(rows, marks):
        r["of_most"] = 100 * r["mean"] / most
    cols = ([col("variable", "Variable", "text")] + ([col("sum", "Adds up to", "auto")] if parts else []) + ([col("share", "Share of them all", "pct")] if shares else [])
            + [col(k, l, f) for k, l, f in STAT_COLS if k in chosen and not (parts and k == "sum")] + ([col("of_most", "Mean as a share of the most", "pct")] if marks else []))
    if o["ci"]:
        cols += [col("ci_lo", "95% CI from"), col("ci_hi", "to")]
    notes = [weights_note(ctx, 0).split(";")[0] + "; N is the number of cases, and standard errors allow for the weighting." if ctx.weighted else ""]
    if ctx.weighted and ("skew" in chosen or "kurtosis" in chosen):
        notes.append("Skewness and kurtosis are from weighted moments, without a small-sample correction.")
    res.table("Descriptive statistics", cols, rows + ([{"variable": "All together", "sum": whole, **({"share": 100.0} if shares else {}), "_total": True}] if parts else []), notes)
    if parts:
        places = 0 if all(float(r.get("sum") or 0).is_integer() for r in rows) else 2
        of = lambda r: f"{fmt_num(r.get('sum') or 0, places)}{', ' + fmt_num(r['share'], 0) + '%' if shares else ''}"
        most, least = max(rows, key=lambda r: r.get("sum") or 0), min(rows, key=lambda r: r.get("sum") or 0)
        res.plain(f"Added together, the {len(rows)} come to {fmt_num(whole, places)}." + (f" The most is {most['variable']} ({of(most)}) and the least {least['variable']} ({of(least)})." if of(most) != of(least) else ""))
    fig = lambda r: in_step([r["sd"]], [r["mean"]])
    if marks:
        best, worst = max(rows, key=lambda r: r["of_most"]), min(rows, key=lambda r: r["of_most"])
        far = [f"{r['of_most']:.0f}%" for r in (best, worst)]
        res.plain(f"Set against the most each could be, the averages run from {far[1]} for {worst['variable']} to {far[0]} for {best['variable']}." if far[0] != far[1] else f"Set against the most each could be, the averages are all about {far[0]}.")
        res.sentence(f"The mean was {best['of_most']:.1f}% of the most possible for {best['variable']} and {worst['of_most']:.1f}% for {worst['variable']}. The table covers {len(rows)} variables.")
    elif not parts and on_one_scale([ctx.label(n) for n in slots["vars"]], rows):          # five subjects' marks: which is highest is asked, and not how English did
        ends = sorted(rows, key=lambda r: -r["mean"])
        put = in_step([r["sd"] for r in rows], [r["mean"] for r in rows])
        said = lambda r: f"{'“' + r['variable'] + '”' if ' ' in r['variable'] else r['variable']}"
        high, low = (as_said(r["variable"], put)[1](r["mean"]) for r in (ends[0], ends[-1]))
        answered = [min(r["n"] for r in rows), max(r["n"] for r in rows)]
        over = f"{fmt_n(answered[0])} cases" if answered[0] == answered[1] else f"{fmt_n(answered[0])} to {fmt_n(answered[1])} cases"
        res.plain((f"Of these {len(rows)}, {said(ends[0])} was highest on average ({high}) and {said(ends[-1])} lowest ({low})" if high != low else f"The {len(rows)} averages are all about {high}") + f", over {over} with an answer.")
        res.sentence(f"Means ran from {put(ends[-1]['mean'])} (SD = {put(ends[-1]['sd'])}) for {said(ends[-1])} to {put(ends[0]['mean'])} (SD = {put(ends[0]['sd'])}) for {said(ends[0])}. The table covers {len(rows)} variables.")
    elif rows and rows[0].get("n"):
        r = rows[0]
        others = [x for x in rows[1:] if x.get("n")]
        what, say = as_said(r["variable"], fig(r))
        told_as = f"{r['mean']:.0f}" if like_a_year(r["mean"]) and r["sd"] and r["sd"] >= 1 else say(r["mean"])          # in 2013, and not 2013.38
        res.plain(f"On average, {what} was {told_as}, over {fmt_n(r['n'])} cases with an answer.{_pulled(r, say)}"
                  + (f" {as_said(others[0]['variable'])[0]} was {as_said(others[0]['variable'], fig(others[0]))[1](others[0]['mean'])}{_not_the_same_cases(ctx, slots['vars'], r, others[0])}" if len(others) == 1 else f" The table {'has' if parts else 'and chart have'} the other {len(others)} too." if others else "")
                  + (_both_together(r, others[0]) if "sum" in chosen and len(others) == 1 else "")
                  + (_of_the_one_before(ctx, slots["vars"]) if others and "sum" in chosen else "")
                  + (f" Added together, that is {(whole_of := as_said(r['variable'], lambda x: fmt_num(x, 0 if float(x).is_integer() else 2))[1])(r['sum'])}{_came_and_went(ctx, slots['vars'][0], whole_of)}." if "sum" in chosen and not others and r.get("sum") is not None else ""))
        res.sentence(f"{r['variable']} had a mean of {fig(r)(r['mean'])} (SD = {fig(r)(r['sd'])}, N = {fmt_n(r['n'])})" + (f". The table also covers {len(rows) - 1} other variable{'s' if len(rows) > 2 else ''}." if len(rows) > 1 else "."))
    shown = [r for r in rows if r.get("ci_lo") is not None and math.isfinite(r["ci_lo"])]
    if o.get("chart") and parts:
        res.chart(told(bar_chart("What each adds up to", [r["variable"] for r in rows], [{"name": "Adds up to", "values": [r.get("sum") or 0.0 for r in rows]}], y_label="Adds up to", decimals=places),
                       headline=f"{most['variable']} comes to the most, {fmt_num(most.get('sum') or 0, places)}" + (f" ({fmt_num(most['share'], 0)}% of them all)" if shares else ""),
                       description="A bar chart of what each variable adds up to: " + listed(sorted(((r["variable"], r.get("sum") or 0.0) for r in rows), key=lambda x: -x[1]), suffix="", decimals=places) + ".",
                       n=max(r["n"] for r in rows)))
    elif o.get("chart") and marks:
        res.chart(told(bar_chart("Mean as a share of the most each could be", [r["variable"] for r in rows], [{"name": "Share of the most", "values": [r["of_most"] for r in rows]}], y_label="Share of the most (%)", decimals=0),
                       headline=f"{best['variable']} came closest to the most it could be, and {worst['variable']} furthest from it" if far[0] != far[1] else "Each came about as close to the most it could be",
                       description="A bar chart of the mean of each variable as a share of the most it could be: " + listed([(r["variable"], r["of_most"]) for r in rows], suffix="%", decimals=0) + ".",
                       n=max(r["n"] for r in rows)))
    elif o.get("chart") and shown:
        top = max(shown, key=lambda r: r["mean"])
        res.chart(told(dot_chart("Means with 95% confidence intervals", [{"label": r["variable"], "est": r["mean"], "lo": r["ci_lo"], "hi": r["ci_hi"], "n": r["n"]} for r in shown],
                                 x_label="Mean"),
                       headline=(f"{top['variable']} had the highest mean, {fig(top)(top['mean'])}" if len(shown) > 1 else f"The mean of {top['variable']} was {fig(top)(top['mean'])}"),
                       description=f"A dot for the mean of each of {len(shown)} variable{'s' if len(shown) > 1 else ''}, with a line for its 95% confidence interval"
                                   + (", allowing for the weighting" if ctx.weighted else "") + ": "
                                   + ", ".join(f"{r['variable']} {fig(r)(r['mean'])} ({fig(r)(r['ci_lo'])} to {fig(r)(r['ci_hi'])})" for r in shown[:6])
                                   + (f" and {len(shown) - 6} more" if len(shown) > 6 else "") + ".",
                       n=max(r["n"] for r in shown)))
    names = slots["vars"]
    if said := as_sound(ctx, names[0], [(as_said(ctx.short(names[0]))[0], ctx.frame([names[0]], numeric=[names[0]])[names[0]].to_numpy(dtype="float64"))]):
        res.notice(said)
    res.code = ctx.code_intro(names) + (
        f"x = df[{names!r}]\nprint((x.mul(w, axis=0).sum() / x.notna().mul(w, axis=0).sum()).rename('weighted mean'))\n" if ctx.weighted else f"print(df[{names!r}].describe().T)\n")
    return res


_OUT_OF = re.compile(r"(?:(?<!\d)/|\bout of )\s*(\d+(?:\.\d+)?)\s*[)\]]?\s*$", re.I)


def out_of(labels: list[str], rows: list[dict]) -> list[float]:
    """The most that each could be, where the labels say so and it is not the
    same for them all: 1.5 out of 2 is a better mark than 5 out of 12, and the
    averages alone say the opposite. Empty where they can be compared as they are."""
    said = [_OUT_OF.search(label) for label in labels]
    if len(said) < 2 or not all(said) or len(most := [float(m[1]) for m in said]) < 2 or len(set(most)) == 1:
        return []
    return most if all(r.get("n") and m > 0 and r["min"] >= 0 and r["max"] <= m for r, m in zip(rows, most)) else []


# ---------------------------------------------------------------- explore

ALIKE = 0.2             # of a standard deviation, under which averages are told as much the same
WIDER = 1.2             # times the smallest standard deviation, before one group is said to be the most spread out


def spread_plain(name: str, rows: list[dict]) -> str:
    """What a measure's values look like, in everyday words (#275)."""
    name, _ = as_said(label := name)
    if len(rows) > 1:
        top, low = max(rows, key=lambda r: r["mean"]), min(rows, key=lambda r: r["mean"])
        several = [r for r in rows if r["sd"] == r["sd"]]            # one case has no spread
        wide, least = (pick(several, key=lambda r: r["sd"], default={"sd": 0.0}) for pick in (max, min))
        spread = (f" The answers of “{wide['group']}” are the most spread out." if wide["sd"] > WIDER * least["sd"] else " The answers are about as spread out in every group.") if len(several) > 1 and wide["sd"] > 0 else ""
        fig = in_step([r["sd"] for r in rows], [top["mean"], low["mean"]])
        _, say = as_said(label, fig)
        if fig(top["mean"]) == fig(low["mean"]):
            return f"On average, {name} was {say(top['mean'])} in every group." + spread
        if len(several) == len(rows) and top["mean"] - low["mean"] < ALIKE * least["sd"]:             # nothing to point at beside how far apart single cases are
            return f"On average, {name} was much the same in every group, from {say(low['mean'])} (“{low['group']}”) to {say(top['mean'])} (“{top['group']}”).{spread}"
        return f"On average, {name} was highest for “{top['group']}” ({say(top['mean'])}) and lowest for “{low['group']}” ({say(low['mean'])}).{spread}"
    r = rows[0] if rows else {"mean": float("nan"), "median": float("nan"), "skew": float("nan")}
    lean = r.get("skew")
    lean = 0.0 if lean is None or lean != lean else lean
    _, say = as_said(label, in_step([r.get("sd")], [r["mean"]]))
    return (f"On average, {name} was {say(r['mean'])}, and half the cases were below {say(r['median'])}. "
            + ("A few high values pull the average up, so the middle one is the fairer figure for a typical case." if lean > 1 else "A few low values pull the average down, so the middle one is the fairer figure for a typical case." if lean < -1
               else "The values are spread fairly evenly either side of the middle." if abs(lean) < 0.5 else f"There are somewhat more {'low values than high' if lean > 0 else 'high values than low'} ones."))


@procedure(
    "explore", "describe", "Explore", "What does the distribution of a measure look like, overall or in each group?",
    slots=[Slot("vars", "What you measured", measures=("scale", "ordinal"), max=None),
           Slot("by", "Groups", measures=CAT, types=("number", "text"), min=0, most=30)],
    options=[
        Opt("normality", "Tests of normality", "check", True),
        Opt("plots", "Plots", "checks", ["box", "hist"], (("box", "Boxplot"), ("rain", "Raincloud plot"), ("hist", "Histogram"), ("qq", "Normal Q-Q plot"))),
        Opt("extremes", "Five highest and lowest values", "check", False),
    ],
    about="Detailed summaries, normality tests, boxplots and histograms, for all cases or for each group.",
)
def explore(ctx, slots, o):
    from statsmodels.stats.diagnostic import lilliefors

    res = Result("Explore")
    by = slots["by"][0] if slots["by"] else None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name] + ([by] if by else []), numeric=[name])
        if not len(df):
            res.notice(f"{name} has no valid values.", "warn")
            continue
        groups = [(ctx.vlabel(by, g), part) for g, part in ctx.parts(df, by)] if by else [("All cases", df)]
        if len(groups) > 30:
            raise Problem(f"{by} has {len(groups)} groups; Explore shows up to 30.")
        rows, norm_rows, boxes = [], [], []
        for label, part in groups:
            x = part[name].to_numpy(dtype="float64")
            d = describe_numbers(x, ctx.w(part) if ctx.weighted else None)
            d["trimmed"] = float(stats.trim_mean(x, 0.05)) if len(x) else float("nan")
            rows.append({"group": label, **d})
            boxes.append((label, x))
            if o["normality"] and len(x) >= 3 and np.ptp(x) > 0:
                r = {"group": label, "n": len(x)}
                try:
                    ks, kp = lilliefors(x, dist="norm", pvalmethod="table")
                    r.update(ks=float(ks), ks_p=float(kp))
                except Exception:
                    pass
                if len(x) <= 5000:
                    sw = stats.shapiro(x)
                    r.update(sw=float(sw.statistic), sw_p=float(sw.pvalue))
                norm_rows.append(r)
        res.table(f"{ctx.label(name)}: descriptives" + (f" by {ctx.short(by)}" if by else ""), [
            col("group", ctx.short(by) if by else "", "text"), col("n", "N", "int"), col("mean", "Mean"), col("ci_lo", "95% CI from"), col("ci_hi", "to"),
            col("trimmed", "5% trimmed mean"), col("median", "Median"), col("sd", "Std. deviation"), col("min", "Minimum", "auto"), col("max", "Maximum", "auto"),
            col("iqr", "Interquartile range"), col("skew", "Skewness"), col("kurtosis", "Kurtosis")], rows, [weights_note(ctx, len(df)), "The trimmed mean is unweighted." if ctx.weighted else ""])
        res.plain(spread_plain(ctx.short(name), [r for r in rows if r.get("n")]))
        if norm_rows:
            res.table(f"{ctx.short(name)}: tests of normality", [
                col("group", ctx.short(by) if by else "", "text"), col("n", "N", "int"), col("ks", "Kolmogorov-Smirnov"), col("ks_p", "p", "p"), col("sw", "Shapiro-Wilk"), col("sw_p", "p", "p")],
                norm_rows, ["Kolmogorov-Smirnov with Lilliefors' correction. Shapiro-Wilk is given for up to 5,000 cases.",
                            "A p below .05 means the values depart from a normal distribution. With many cases even tiny departures do, so look at the histogram too.",
                            "These tests do not use the weight." if ctx.weighted else ""])
            bad = [r["group"] for r in norm_rows if significant(r.get("sw_p", r.get("ks_p")))]
            if by:
                res.sentence(f"{ctx.short(name)} departed from a normal distribution in {f'{len(bad)} of {len(norm_rows)} groups' if len(norm_rows) > 1 else f'“{bad[0]}”, the one group it could be tested in'}." if bad else f"{ctx.short(name)} was consistent with a normal distribution in every group.")
            else:
                r = norm_rows[0]
                stat = f"W = {fmt_num(r['sw'], 3)}, {fmt_p(r['sw_p'])}" if "sw" in r else f"D = {fmt_num(r['ks'], 3)}, {fmt_p(r['ks_p'])}"
                res.sentence(f"{ctx.short(name)} {'departed from' if bad else 'was consistent with'} a normal distribution ({'Shapiro-Wilk' if 'sw' in r else 'Kolmogorov-Smirnov'} {stat}).")
        if o["extremes"]:
            ex = []
            for label, part in groups:
                s = part[name].sort_values(kind="mergesort")
                for kind, vals in (("Highest", s.iloc[::-1].iloc[:5]), ("Lowest", s.iloc[:5])):
                    for rank, (idx, v) in enumerate(vals.items(), 1):
                        ex.append({"group": label, "kind": kind, "rank": rank, "case": int(idx) + 1, "value": v})
            res.table(f"{ctx.short(name)}: extreme values", [col("group", ctx.short(by) if by else "", "text", merge=True), col("kind", "", "text", merge=True), col("rank", "", "int"), col("case", "Case number", "int"), col("value", "Value", "auto")], ex)
        if "box" in o["plots"]:
            c = box_chart(ctx.label(name), boxes, y_label=ctx.short(name), x_label=ctx.short(by) if by else "", words=ctx.words(name))
            if c:
                res.chart(told(c, headline=(f"How {ctx.short(name)} is spread in each group of {ctx.short(by)}" if by else f"How {ctx.short(name)} is spread"),
                               description=(f"Box plots of {ctx.short(name)} for each of {len(boxes)} groups of {ctx.short(by)}" if by else f"A box plot of {ctx.short(name)}")
                                           + ": each box spans the middle half of the cases, with a line at the median; points beyond the whiskers are unusual values.",
                               n=sum(len(x) for _, x in boxes)))
        if "rain" in o["plots"]:
            c = rain_chart(ctx.label(name), [(label, part[name].to_numpy(), ctx.w(part) if ctx.weighted else None) for label, part in groups[:12]],
                           x_label=ctx.short(name), y_label=ctx.short(by) if by else "")
            if c:
                res.chart(told(c, headline=(f"How {ctx.short(name)} is spread in each group of {ctx.short(by)}" if by else f"How {ctx.short(name)} is spread"),
                               description=(f"Raincloud plots of {ctx.short(name)} for each of {len(c['groups'])} groups of {ctx.short(by)}" if by else f"A raincloud plot of {ctx.short(name)}")
                                           + ": a curve for the shape of the spread, a box for the middle half of the cases with a line at the median, and the cases themselves as points"
                                           + (" (weighted in the curve)" if ctx.weighted else "") + ".",
                               n=sum(g["n"] for g in c["groups"])))
        if "hist" in o["plots"]:
            for label, part in groups[:12]:
                h = histogram(f"{ctx.short(name)}" + (f": {label}" if by else ""), part[name].to_numpy(), x_label=ctx.short(name), weights=ctx.w(part) if ctx.weighted else None)
                if h:
                    res.chart(told(h, headline=f"How {ctx.short(name)} is spread" + (f" for “{label}”" if by else ""),
                                   description=f"A histogram of {ctx.short(name)}" + (f" for “{label}”" if by else "") + f", {fmt_n(len(part))} cases, with a normal curve of the same mean and spread.",
                                   n=len(part)))
        if "qq" in o["plots"]:
            for label, part in groups[:12]:
                x = np.sort(part[name].to_numpy(dtype="float64"))
                if len(x) >= 3 and np.ptp(x) > 0:
                    q = stats.norm.ppf((np.arange(1, len(x) + 1) - 0.375) / (len(x) + 0.25))
                    m, s = x.mean(), x.std(ddof=1)
                    res.chart(told(scatter_chart(f"Normal Q-Q plot: {ctx.short(name)}" + (f", {label}" if by else ""), x, q * s + m, x_label="Observed value", y_label="Expected if normal",
                                                 lines=[{"name": "Normal", "points": [[float(x[0]), float(x[0])], [float(x[-1]), float(x[-1])]]}]),
                                   headline=f"How close {ctx.short(name)} is to a normal distribution" + (f" for “{label}”" if by else ""),
                                   description=f"A normal Q-Q plot of {fmt_n(len(x))} values of {ctx.short(name)}: each value against the value a normal distribution would give in its place. "
                                               "Points on the diagonal line mean the values are spread normally; a bend at either end means long or short tails.",
                                   n=len(x)))
    res.code = ctx.code_intro(slots["vars"] + ([by] if by else [])) + "from scipy import stats\n" + "\n".join(
        (f"for g, part in df.groupby({by!r}):\n    x = part[{n!r}].dropna()\n    print(g, x.describe(), stats.shapiro(x))" if by else f"x = df[{n!r}].dropna()\nprint(x.describe(), stats.shapiro(x))") for n in slots["vars"]) + "\n"
    return res


# ---------------------------------------------------------------- crosstabs

def pair_counts(table: np.ndarray) -> tuple[float, float, np.ndarray, np.ndarray]:
    """Concordant and discordant pairs for an ordered table: (P, Q, C_ij,
    D_ij) with P and Q counted once per pair, twice over (as SPSS's P and Q)."""
    R, Cn = table.shape
    conc = np.zeros_like(table, dtype="float64")
    disc = np.zeros_like(table, dtype="float64")
    for i in range(R):
        for j in range(Cn):
            conc[i, j] = table[:i, :j].sum() + table[i + 1:, j + 1:].sum()
            disc[i, j] = table[:i, j + 1:].sum() + table[i + 1:, :j].sum()
    return float((table * conc).sum()), float((table * disc).sum()), conc, disc


def ordinal_measures(table: np.ndarray) -> dict:
    """Gamma, Kendall's tau-b and tau-c, Somers' d, with the approximate
    test of each against no association (the asymptotic standard error
    under the null, as SPSS's "approximate T")."""
    n = table.sum()
    P, Q, conc, disc = pair_counts(table)
    r, c = table.sum(axis=1), table.sum(axis=0)
    Dr, Dc = n * n - (r ** 2).sum(), n * n - (c ** 2).sum()
    q = min(table.shape)
    base = (table * (conc - disc) ** 2).sum() - (P - Q) ** 2 / n
    out = {}
    if P + Q > 0:
        gamma = (P - Q) / (P + Q)
        ase0 = 2 / (P + Q) * math.sqrt(max(base, 0))
        out["gamma"] = (gamma, gamma / ase0 if ase0 > 0 else float("nan"))
    if Dr > 0 and Dc > 0:
        taub = (P - Q) / math.sqrt(Dr * Dc)
        ase0 = 2 * math.sqrt(max(base, 0) / (Dr * Dc))
        out["tau_b"] = (taub, taub / ase0 if ase0 > 0 else float("nan"))
        tauc = q * (P - Q) / (n * n * (q - 1)) if q > 1 else float("nan")
        ase0c = 2 * q / ((q - 1) * n * n) * math.sqrt(max(base, 0)) if q > 1 else float("nan")
        out["tau_c"] = (tauc, tauc / ase0c if ase0c and ase0c > 0 else float("nan"))
        d_yx = (P - Q) / Dr
        ase0d = 2 / Dr * math.sqrt(max(base, 0))
        out["somers_d"] = (d_yx, d_yx / ase0d if ase0d > 0 else float("nan"))
    return out


def chi_square_table(observed: np.ndarray) -> dict:
    """Pearson's and the likelihood-ratio chi-square for a table of counts."""
    n = observed.sum()
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / n
    with np.errstate(divide="ignore", invalid="ignore"):
        pearson = float(np.where(expected > 0, (observed - expected) ** 2 / expected, 0).sum())
        lr = float(2 * np.where(observed > 0, observed * np.log(observed / expected), 0).sum())
    df = (observed.shape[0] - 1) * (observed.shape[1] - 1)
    return {"pearson": pearson, "lr": lr, "df": df, "p": float(stats.chi2.sf(pearson, df)) if df > 0 else float("nan"),
            "lr_p": float(stats.chi2.sf(lr, df)) if df > 0 else float("nan"), "expected": expected, "n": float(n)}


def cramers_v(pearson: float, n: float, shape: tuple[int, int]) -> float:
    k = min(shape) - 1
    return math.sqrt(pearson / (n * k)) if n > 0 and k > 0 else float("nan")


MOST_LETTERED = 26              # a letter to a group, and 325 pairs of them


def letters_option(what: str) -> Opt:
    return Opt("letters", "Letters showing which groups are higher", "select", "none",
               (("none", "None"), ("bonferroni", "Adjusted for the number of pairs (Bonferroni)"), ("plain", "With no adjustment")),
               hint=f"Each group is given a letter. Under each {what} are the letters of the groups it is higher than, by more than chance would explain (5% level)")


def shares_p(share, size) -> np.ndarray:
    """The two-sided p of the two-proportion z-test (two_shares_z) for every pair of groups: share[g] among size[g]."""
    share, size = np.asarray(share, dtype="float64"), np.asarray(size, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        pooled = (share * size + (share * size)[:, None]) / (size + size[:, None])
        se = np.sqrt(pooled * (1 - pooled) * (1 / size + 1 / size[:, None]))
        return np.where(se > 0, 2 * stats.norm.sf(np.abs((share[:, None] - share) / se)), np.nan)


def means_p(mean, var, size) -> np.ndarray:
    """The two-sided p of Welch's t test for every pair of groups."""
    mean, size = np.asarray(mean, dtype="float64"), np.asarray(size, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        se2 = np.asarray(var, dtype="float64") / size
        both = se2 + se2[:, None]
        part = se2 ** 2 / (size - 1)
        df = both ** 2 / (part + part[:, None])
        return np.where(both > 0, 2 * stats.t.sf(np.abs((mean[:, None] - mean) / np.sqrt(both)), df), np.nan)


def letters_higher(values, p: np.ndarray, adjust: str) -> list[str]:
    """For each group, the letters of the groups whose figure it is higher than, as SPSS's custom tables mark
    columns. With Bonferroni, p is multiplied by the number of pairs."""
    pairs = len(values) * (len(values) - 1) / 2 if adjust == "bonferroni" else 1
    return [", ".join(chr(65 + h) for h in range(len(values)) if h != g and significant(float(p[g, h]) * pairs) and values[g] > values[h]) for g in range(len(values))]


def lettered(res, ctx, by: str, labels: list[str]) -> bool:
    """Whether a table's groups can be given letters; says so when there are too many."""
    if len(labels) > MOST_LETTERED:
        res.notice(f"The groups were not given letters: {ctx.short(by)} has {len(labels)} groups, and there are {MOST_LETTERED} letters. Select the cases of the groups to compare, or recode them into fewer.")
    return 2 <= len(labels) <= MOST_LETTERED


HIGHER = "Higher than"


def letters_note(ctx, groups: int, adjust: str, means: bool = False, shares: bool = True) -> str:
    pairs = groups * (groups - 1) // 2
    test = " and ".join((["a two-proportion z-test on percentages"] if shares else []) + (["Welch's t test on means"] if means else []))
    return (f"“{HIGHER}” gives the letters of the groups with a lower figure on the same line, by more than chance would explain at the 5% level ({test}). "
            + ("" if pairs == 1 else f"The test is adjusted for the {pairs} pairs of groups on each line (Bonferroni)." if adjust == "bonferroni"
               else f"No adjustment is made for the {pairs} pairs of groups on each line: about one in twenty would be marked by chance alone.")
            + (" Each group counts for its effective sample size, so the weights are allowed for; strata and clusters are not." if ctx.weighted else "")).strip()


@procedure(
    "crosstabs", "describe", "Crosstabs", "Do the answers to one question differ between groups?",
    slots=[Slot("rows", "Rows", measures=CAT, types=("number", "text"), max=None, hint="Usually the answer you are interested in"),
           Slot("cols", "Columns", measures=CAT, types=("number", "text"), max=None, hint="Usually the groups to compare"),
           Slot("layer", "Separate tables for each value of", measures=CAT, types=("number", "text"), min=0)],
    options=[
        Opt("percentages", "Percentages", "checks", ["col"], (("row", "Row"), ("col", "Column"), ("total", "Total"))),
        Opt("counts", "Counts", "check", True),
        Opt("expected", "Expected counts", "check", False),
        Opt("residuals", "Adjusted residuals", "check", False),
        Opt("chi", "Chi-square test", "check", True),
        Opt("measures", "Strength of association", "checks", ["nominal"], (("nominal", "Phi and Cramér's V"), ("ordinal", "Gamma, Kendall's tau and Somers' d (ordered categories)"), ("kappa", "Kappa (agreement)"), ("risk", "Odds ratio and relative risk (2 by 2)"), ("mcnemar", "McNemar's test (2 by 2, same people twice)"))),
        Opt("order", "Order of the rows", "select", "coded", (("coded", "As they are coded"), ("share", "By their share of the first column, largest first"))),
        Opt("bases", "Cases and effective sample size (effective n) of each group, on a weighted file", "check", True),
        Opt("compare", "Compare the groups' percentages, pair by pair", "check", False,
            hint="A two-proportion z-test on each answer, for up to six groups. On a weighted file it uses the groups' effective sample sizes, as many survey reports do"),
        letters_option("percentage"),
        Opt("ci", "95% confidence intervals for the percentages", "check", False,
            hint="For the percentages within each column, or within each row when only row percentages are ticked: each is a group of the sample. With a weight on, the intervals are design-based, made on the logit scale; without one, Wilson's method"),
        Opt("chart", "Clustered bar chart", "check", True),
        Opt("mosaic", "Mosaic plot", "check", False,
            hint="The groups are the columns, or the rows when only row percentages are ticked. Each group is a column as wide as its share of the cases, split by the share giving each answer within it. For up to 8 answers and 12 groups"),
        HIDE,
    ],
    about="A two-way table with percentages, the chi-square test and measures of association.",
)
def crosstabs(ctx, slots, o):
    res = Result("Crosstabs")
    layer = slots["layer"][0] if slots["layer"] else None
    pairs = [(r, c) for r in slots["rows"] for c in slots["cols"]]
    if len(pairs) > 40:
        raise Problem("That is more than 40 tables. Choose fewer row or column variables.")
    for rname, cname in res.each(pairs, lambda pair: " by ".join(ctx.short(n) for n in pair)):
        if rname == cname:
            continue
        names_ = [rname, cname] + ([layer] if layer else [])
        df = ctx.frame(names_, codes=ctx.counted_codes(names_))
        if not len(df):
            res.notice(f"No case has both {rname} and {cname}.", "warn")
            continue
        if layer and (each := int(df[layer].nunique())) * len(pairs) > MOST_LAYERS:         # one for each of 4,892 towns took minutes, and nobody would read them
            raise Problem(f"{ctx.short(layer)} has {each:,} groups, so this would be {each * len(pairs):,} tables. Combine its groups into fewer first, under Data, Change, or choose something else to have separate tables for.")
        parts = [(ctx.vlabel(layer, g), part) for g, part in ctx.parts(df, layer)] if layer else [(None, df)]
        for layer_label, part in parts:
            _one_crosstab(ctx, res, part, rname, cname, o, f"{ctx.short(layer)} = {layer_label}" if layer else "")
    names = slots["rows"] + slots["cols"]
    r0, c0 = slots["rows"][0], slots["cols"][0]
    across = ("print(100 * table.div(table.sum(axis=1), axis=0))  # weighted row percentages" if "row" in o["percentages"] and "col" not in o["percentages"]
              else "print(100 * table / table.sum())  # weighted column percentages")
    res.code = ctx.code_intro(names, ctx.counted_codes(names)) + "from scipy import stats\n" + (
        f"table = df.pivot_table(index={r0!r}, columns={c0!r}, values={ctx.weight!r}, aggfunc='sum', fill_value=0)\n{across}\n# The test is Rao and Scott's second-order correction (R: survey::svychisq).\n"
        if ctx.weighted else
        f"table = pd.crosstab(df[{r0!r}], df[{c0!r}])\nprint(table)\nchi2, p, dof, expected = stats.chi2_contingency(table, correction=False)\nprint(chi2, dof, p)\nprint('Cramér\\'s V', np.sqrt(chi2 / (table.values.sum() * (min(table.shape) - 1))))\n")
    if len(pairs) == 1 and not layer and not o["hide"]:
        from .listing import offer

        offer(ctx, res, pairs[0][0], [pairs[0][1]])
    return res


MOST_LAYERS = 200
MOST_ROWS, MOST_COLUMNS, MOST_TABLE_CELLS = 250, 40, 2500     # a question by every country of an international survey (142) fits down the side


def too_large(rows: int, cols: int) -> bool:
    """Whether a table is too large to read, turned on its side if that helps."""
    if cols > MOST_COLUMNS and rows <= MOST_COLUMNS:
        rows, cols = cols, rows
    return rows > MOST_ROWS or cols > MOST_COLUMNS or rows * cols > MOST_TABLE_CELLS


WHOLE_LABEL = 90                # a question's label is written out in a table's cells, which wrap; only a very long one is cut


def _one_crosstab(ctx, res, df, rname, cname, o, layer_note):
    rlev, clev = ctx.levels(rname, df[rname]), ctx.levels(cname, df[cname])
    if len(clev) > MOST_COLUMNS and len(rlev) <= MOST_COLUMNS:
        # More groups than there is room for across the top (a question by country): the table is turned on its
        # side, and its percentages turn with it, so "within each country" is still within each country.
        turned = (f"{ctx.short(cname)} has {len(clev)} groups, more than a table has room for across the top, so it runs down the side. "
                  f"Percentages asked for within its groups are still within its groups.")
        if not any(b.get("text") == turned for b in res.blocks):
            res.notice(turned)
        o = {**o, "percentages": [{"row": "col", "col": "row"}.get(p, p) for p in o["percentages"]]}
        rname, cname, rlev, clev = cname, rname, clev, rlev
    if too_large(len(rlev), len(clev)):
        raise Problem(f"{rname} by {cname} would be a {len(rlev)} by {len(clev)} table, too large to read. Recode one of them into fewer groups first.")
    ri = df[rname].map({v: i for i, v in enumerate(rlev)}).to_numpy()
    ci = df[cname].map({v: i for i, v in enumerate(clev)}).to_numpy()
    w = ctx.w(df)
    R, C = len(rlev), len(clev)
    table = np.zeros((R, C))
    np.add.at(table, (ri, ci), w)
    if o.get("order") == "share" and R > 1:
        # the rows ranked by the share of each that falls in the first column (countries by "very serious threat")
        with np.errstate(divide="ignore", invalid="ignore"):
            first = np.where(table.sum(axis=1) > 0, table[:, 0] / table.sum(axis=1), -1.0)
        rank = np.argsort(-first, kind="stable")
        place = np.empty(R, dtype="int64")
        place[rank] = np.arange(R)
        rlev, ri, table = [rlev[i] for i in rank], place[ri], table[rank]
    counts = np.zeros((R, C))
    np.add.at(counts, (ri, ci), 1.0)
    rl, cl = ctx.level_labels(rname, rlev), ctx.level_labels(cname, clev)
    title = f"{ctx.short(rname)} by {ctx.short(cname)}" + (f" ({layer_note})" if layer_note else "")
    res.about = title
    if o.get("hide") and len(df) < o["hide"]:
        res.notice(f"{title} has fewer than {o['hide']:g} cases, so nothing is shown.", "warn")
        return
    veil = hidden_in(counts, o["hide"]) if o.get("hide") else np.zeros((R + 1, C + 1), dtype=bool)
    if veil[:R, :C].all():
        res.notice(f"{title} is not shown: with every count of fewer than {o['hide']:g} cases hidden, and what would give one away, nothing is left. Join some of the groups first (Data, Change, Recode values).", "warn")
        return
    # A total that is hidden can be had from any percentage of it whose count is shown, and an expected count from both
    # its totals. So what rests on a hidden total is hidden with it: rests, below.
    no_row, no_col = np.broadcast_to(veil[:, [C]], veil.shape), np.broadcast_to(veil[[R], :], veil.shape)
    chi = chi_square_table(table if not ctx.weighted else table * len(df) / table.sum()) if R > 1 and C > 1 else None
    expected = np.outer(table.sum(axis=1), table.sum(axis=0)) / table.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        adj = (table - expected) / np.sqrt(expected * (1 - table.sum(axis=1, keepdims=True) / table.sum()) * (1 - table.sum(axis=0, keepdims=True) / table.sum()))
    # The groups compared are the columns, or the rows when the percentages asked for are within rows only. The
    # intervals, the letters, the charts and the words all follow them, so that they are of the percentages shown.
    within_rows = "row" in o["percentages"] and "col" not in o["percentages"]
    lines = []
    if o["counts"]:
        lines.append(("Count", "n", table, table.sum(axis=1), table.sum(axis=0), table.sum()))
    if o["expected"]:
        lines.append(("Expected count", "num1", expected, expected.sum(axis=1), expected.sum(axis=0), expected.sum()))
    rt, ct, tot = table.sum(axis=1), table.sum(axis=0), table.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        if "row" in o["percentages"]:
            lines.append((f"% within {ctx.short(rname, WHOLE_LABEL)}", "pct", 100 * table / rt[:, None], np.full(R, 100.0), 100 * ct / tot, 100.0))
        if "col" in o["percentages"]:
            lines.append((f"% within {ctx.short(cname, WHOLE_LABEL)}", "pct", 100 * table / ct[None, :], 100 * rt / tot, np.full(C, 100.0), 100.0))
        if o.get("ci"):                                    # right under the percentages they are for
            blank = np.full(R if within_rows else C, np.nan)
            ends = column_intervals(ctx, ci, ri, w, table.T, counts.T) if within_rows else column_intervals(ctx, ri, ci, w, table, counts)
            for label, end in zip(("95% CI from", "to"), ends):
                lines.append((label, "pct", 100 * end[:, :R].T, blank, 100 * end[:, R], np.nan) if within_rows else (label, "pct", 100 * end[:, :C], 100 * end[:, C], blank, np.nan))
        if "total" in o["percentages"]:
            lines.append(("% of total", "pct", 100 * table / tot, 100 * rt / tot, 100 * ct / tot, 100.0))
    if o["residuals"]:
        lines.append(("Adjusted residual", "num1", adj, np.full(R, np.nan), np.full(C, np.nan), np.nan))
    if not lines:
        lines.append(("Count", "n", table, rt, ct, tot))
    by, answers, group_of = (rname, table.T, ri) if within_rows else (cname, table, ci)
    letters = o.get("letters", "none") != "none"
    if letters and not {"row", "col"} & set(o["percentages"]):          # none on show to put them under
        letters = False
        res.notice("Letters go with row or column percentages. Tick one of them under Percentages.")
    given = letters and R > 1 and C > 1 and lettered(res, ctx, by, rl if within_rows else cl)
    heads, sides = cl, rl
    if given:
        sums = answers.sum(axis=0)
        size = sums ** 2 / np.bincount(group_of, weights=np.asarray(w, dtype="float64") ** 2, minlength=len(sums))      # without a weight, the group's cases
        marks = np.array([letters_higher(line / sums, shares_p(line / sums, size), o["letters"]) for line in answers], dtype=object)
        named = [f"{l} ({chr(65 + g)})" for g, l in enumerate(rl if within_rows else cl)]
        heads, sides = (cl, named) if within_rows else (named, rl)
        blank_r, blank_c = np.full(R, None, dtype=object), np.full(C, None, dtype=object)
        compared = [f"% within {ctx.short(n, WHOLE_LABEL)}" for n, kind in ((rname, "row"), (cname, "col")) if kind in o["percentages"]][-1]   # with both, the columns'
        shown = max(k for k, line in enumerate(lines) if line[0] == compared)
        lines.insert(shown + 1, (HIGHER, "text", marks.T if within_rows else marks, blank_r, blank_c, None))
    by_row, by_col = (f"% within {ctx.short(v, WHOLE_LABEL)}" for v in (rname, cname))
    rests = {by_row: no_row, by_col: no_col if by_col != by_row else no_row | no_col, "Expected count": no_row | no_col, "Adjusted residual": no_row | no_col,
             **dict.fromkeys(("95% CI from", "to", HIGHER), no_row if within_rows else no_col)}
    cols = [col("row", ctx.short(rname), "text", merge=True), col("stat", "", "text")] + [col(f"c{j}", heads[j], "auto", plain=cl[j]) for j in range(C)] + [col("total", "Total", "auto")]
    rows, starts = [], []
    for i in range(R + 1):
        starts.append(len(rows))
        for label, fmt, cells, rtot, ctot, grand in lines:
            if i == R and (label == HIGHER or label in ("95% CI from", "to") and not within_rows):
                continue                # the Total row's column percentages are all 100: nothing to put an interval on, or to compare
            row = {"row": sides[i] if i < R else "Total", "stat": label, "_format": fmt, "_total": i == R}
            if given and within_rows and i < R:
                row["_plain"] = rl[i]
            gone = veil[i] | rests[label][i] if label in rests else veil[i]
            for j in range(C):
                row[f"c{j}"] = (cells[i, j] if i < R else ctot[j]) if not gone[j] else "" if label == HIGHER else STAR
            row["total"] = (rtot[i] if i < R else grand) if not gone[C] else "" if label == HIGHER else STAR
            rows.append(row)
    counted = ctx.counted_codes([rname, cname])
    # marked codes that are in this table: they are categories like any other, but have no place in an order
    coded = any(ctx.is_marked(n, lev).any() for n, lev in ((rname, rlev), (cname, clev)) if n in counted)
    # The base of each group the percentages are within: its cases, and what they are worth under the weights.
    notes = [weights_note(ctx, len(df), w), ctx.base_note([rname, cname])]
    eff_r = eff_c = None
    if ctx.weighted:
        squares = np.zeros((R, C))
        np.add.at(squares, (ri, ci), np.asarray(w, dtype="float64") ** 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            eff_r, eff_c, eff_all = rt ** 2 / squares.sum(axis=1), ct ** 2 / squares.sum(axis=0), tot ** 2 / squares.sum()
    if ctx.weighted and o.get("bases", True):
        if within_rows:
            cols += [col("base_n", "Cases", "int"), col("base_eff", "Effective n", "int")]
            for i, k in enumerate(starts):                      # the first line of each row's block carries its base
                if k >= len(rows):
                    continue
                rows[k]["base_n"] = STAR if veil[i, C] else counts[i].sum() if i < R else len(df)
                rows[k]["base_eff"] = STAR if veil[i, C] else eff_r[i] if i < R else eff_all
        else:
            for label, per, whole in (("Cases", counts.sum(axis=0), len(df)), ("Effective n", eff_c, eff_all)):
                rows.append({"row": "Base", "stat": label, "_format": "int", **{f"c{j}": STAR if veil[R, j] else per[j] for j in range(C)}, "total": whole})
        notes.append("Effective n is the effective sample size: what a group's cases are worth once their weights are unequal, (sum of weights)² / sum of squared weights. Judge a small group by it.")
    if o.get("ci"):
        notes.append(f"Intervals are for the % within {ctx.short(by, WHOLE_LABEL)}, each group of it a part of the sample (the Total {'row' if within_rows else 'column'}: all the cases in the table): "
                     + ("made on the logit scale from linearised standard errors, with each group's own design degrees of freedom." if ctx.weighted else "Wilson's method."))
    if given:
        notes.append(letters_note(ctx, len(size), o["letters"]))
    if veil.any():
        notes.append(small_note(o["hide"]))
    res.table(title, cols, rows, notes, spanner=ctx.short(cname))
    if within_rows:
        small_base_notice(res, ctx, rname, rl, counts.sum(axis=1), eff_r, layer_note)
    else:
        small_base_notice(res, ctx, cname, cl, counts.sum(axis=0), eff_c, layer_note)
    if chi is None:
        res.notice("A test needs at least two rows and two columns with cases in them.")
        return
    n = len(df)
    quiet = bool(veil.any())
    if quiet:
        # These say outright, or come close to saying, what the table does not: with the numbers that are left, a
        # chi-square to two decimals is often all it takes to find the rest. So the test's answer is told and not its figures.
        left_out = [w for on, w in ((o["chi"], "the figures of the tests"), (o["measures"], "the measures of association"), (o.get("compare"), "the pair by pair comparison"), (o.get("mosaic"), "the mosaic plot")) if on]
        if left_out:
            res.notice(f"Left out, because {'it' if left_out == ['the pair by pair comparison'] or left_out == ['the mosaic plot'] else 'they'} would give hidden numbers away: {', '.join(left_out)}.")
        o = {**o, "compare": False, "mosaic": False, "measures": []}
    # the shares that may be told: the chart's and the words'
    untold = (veil | (no_row if within_rows else no_col))[:R, :C]
    v = cramers_v(chi["pearson"], chi["n"], (R, C))
    if o.get("compare"):
        if within_rows:
            _compare_groups(ctx, res, title, table.T, counts.sum(axis=1), ri, w, cname, rname, cl, rl)
        else:
            _compare_groups(ctx, res, title, table, counts.sum(axis=0), ci, w, rname, cname, rl, cl)
    small = int((chi["expected"] < 5).sum())
    rs = survey.rao_scott(None, ri, ci, w, R, C) if ctx.weighted else None
    exact = R == 2 and C == 2 and small and not ctx.weighted
    p_main = rs["p"] if ctx.weighted else float(stats.fisher_exact(table)[1]) if exact else chi["p"]      # the test the words go by
    rare = None
    if o["chi"]:
        test_rows = []
        if ctx.weighted:
            test_rows.append({"test": "Rao-Scott adjusted F", "value": rs["F"], "df": f"{rs['df1']:.2f}, {rs['df2']:.1f}", "p": rs["p"]})
            test_rows.append({"test": "Pearson chi-square, before adjustment", "value": rs["pearson"], "df": chi["df"], "p": None})
            stat_text = f"Rao-Scott F({rs['df1']:.2f}, {rs['df2']:.1f}) = {fmt_num(rs['F'])}"
            notes = ["With a weight on, the chi-square is corrected for the weighting by Rao and Scott's second-order method and read against an F distribution."]
        else:
            test_rows.append({"test": "Pearson chi-square", "value": chi["pearson"], "df": chi["df"], "p": chi["p"]})
            if R == 2 and C == 2:
                cc = stats.chi2_contingency(table, correction=True)
                test_rows.append({"test": "Continuity correction", "value": float(cc[0]), "df": 1, "p": float(cc[1])})
            test_rows.append({"test": "Likelihood ratio", "value": chi["lr"], "df": chi["df"], "p": chi["lr_p"]})
            if R == 2 and C == 2:
                test_rows.append({"test": "Fisher's exact test", "value": None, "df": "", "p": float(stats.fisher_exact(table)[1])})
            if ctx.var(rname)["type"] == "number" and ctx.var(cname)["type"] == "number" and (R > 2 or C > 2) and not coded:
                r = float(np.corrcoef(df[rname].to_numpy(dtype="float64"), df[cname].to_numpy(dtype="float64"))[0, 1])
                lbl = (n - 1) * r * r
                test_rows.append({"test": "Linear-by-linear association", "value": lbl, "df": 1, "p": float(stats.chi2.sf(lbl, 1))})
            stat_text = "Fisher's exact test" if exact else f"χ²({chi['df']}, N = {fmt_n(n)}) = {fmt_num(chi['pearson'])}"
            notes = [f"{small} cell{'s' if small != 1 else ''} ({100 * small / (R * C):.0f}%) {'have' if small != 1 else 'has'} an expected count below 5; the smallest is {chi['expected'].min():.2f}."
                     + (" With many such cells the chi-square p value is unreliable: merge categories, or for a 2 by 2 table read Fisher's exact test." if small / (R * C) > 0.2 else "")]
        test_rows.append({"test": "Number of valid cases", "value": n, "df": "", "p": None, "_format": "int"})
        if not quiet:
            res.table(f"{title}: chi-square tests", [col("test", "", "text"), col("value", "Value"), col("df", "df", "auto"), col("p", "p", "p")], test_rows, notes)
        strength = size_word(v, (0.1, 0.3, 0.5), ("negligible", "small", "moderate", "strong"))
        # Name the answer whose share differs most between the groups, and the two groups furthest apart on
        # it. The groups are the columns, or the rows when the percentages are within rows. A group of
        # fewer than SMALL_BASE cases is not held up as the example while two larger ones can be.
        answers, groups = (table.T, counts.sum(axis=1)) if within_rows else (table, counts.sum(axis=0))
        with np.errstate(divide="ignore", invalid="ignore"):
            share = _seen(answers / answers.sum(axis=0)[None, :], untold, within_rows)
        ok = groups >= SMALL_BASE if (groups >= SMALL_BASE).sum() >= 2 else groups > 0
        seen = _between(np.where(ok[None, :], share, np.nan))
        (what, al), (by_, gl) = ((cname, cl), (rname, rl)) if within_rows else ((rname, rl), (cname, cl))
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            gaps = np.nanmax(seen, axis=1) - np.nanmin(seen, axis=1) if np.isfinite(seen).any() else np.array([np.nan])
        example = np.isfinite(gaps).any() and ok.sum() >= 2
        if "kappa" in o["measures"] and rlev == clev and not ctx.weighted and counts.sum():
            res.plain(f"{ctx.short(rname)} and {ctx.short(cname)} were the same for {fmt_n(np.trace(counts))} of the {fmt_n(counts.sum())} cases{f' ({layer_note})' if layer_note else ''}, or {fmt_num(100 * np.trace(counts) / counts.sum(), 0)}%.")
        if example:
            i = answer_told(gaps, al)
            hi, lo = int(np.nanargmax(seen[i])), int(np.nanargmin(seen[i]))
            about = f"For {ctx.short(what)}{f' ({layer_note})' if layer_note else ''}"
            most, least = (fmt_num(100 * share[i, at], 0) for at in (hi, lo))
            if not quiet and significant(p_main) and np.nanmax(gaps) < 0.03:
                rare = rare_gap(seen, al)          # half a point apart, and twenty times over
            if rare:
                i, hi, lo = rare
            res.plain(f"{about}, every answer has the same share in each group." if np.nanmax(gaps) < 1e-9 and ok[groups > 0].all() else
                      f"{about}, {rare_in_words(al[i], share[i, hi], share[i, lo], gl[hi], gl[lo])} {chance(p_main)}" if rare else
                      # a point apart, and there is nothing to point at
                      f"{about}, every answer's share is about the same in each group{'' if ok[groups > 0].all() else f' of {SMALL_BASE} cases or more'}: “{al[i]}” was given by {least if least == most else f'{least}% to {most}'}%. {chance(p_main)}" if np.nanmax(gaps) < 0.015 else
                      f"{about}, the share answering “{al[i]}” {'differs most' if len(al) > 2 else 'goes furthest apart' if ok.sum() > 2 else 'differs'}: {most}% among “{gl[hi]}” against {least}% among “{gl[lo]}”. {chance(p_main)}")
        within = f"Where {layer_note}, " if layer_note else ""
        told_p = "p < .05" if quiet else f"{stat_text}, {fmt_p(p_main)}, Cramér's V = {fmt_num(v)} (a {strength} association)"
        if significant(p_main) and example:
            res.sentence(f"{within}{ctx.short(what)} differed by {ctx.short(by_)}, {told_p}. "
                         f"For example, “{al[i]}” was {format_value(100 * share[i, hi], 'pct')} among “{gl[hi]}” and {format_value(100 * share[i, lo], 'pct')} among “{gl[lo]}”.")
        elif significant(p_main):
            res.sentence(f"{within}{ctx.short(what)} differed by {ctx.short(by_)}, {told_p}.")
        else:
            res.sentence(f"{within}{'t' if within else 'T'}here was no significant association between {ctx.short(rname)} and {ctx.short(cname)}" + (" (p of .05 or more)." if quiet else f", {stat_text}, {fmt_p(p_main)}, Cramér's V = {fmt_num(v)}."))
    m_rows = []
    if "nominal" in o["measures"]:
        p_use = rs["p"] if ctx.weighted else chi["p"]
        if R == 2 and C == 2:
            sign = 1 if table[0, 0] * table[1, 1] - table[0, 1] * table[1, 0] >= 0 else -1
            m_rows.append({"measure": "Phi", "value": sign * math.sqrt(chi["pearson"] / chi["n"]), "p": p_use})
        m_rows.append({"measure": "Cramér's V", "value": v, "p": p_use})
        m_rows.append({"measure": "Contingency coefficient", "value": math.sqrt(chi["pearson"] / (chi["pearson"] + chi["n"])), "p": p_use})
    if "ordinal" in o["measures"]:
        if ctx.weighted:
            res.notice("Gamma, Kendall's tau and Somers' d are not given with a weight on: they have no accepted weighted form.")
        elif coded:
            res.notice("Gamma, Kendall's tau and Somers' d are not given while values marked as missing count as answers: “don’t know” has no place in an order. "
                       "For them, set the base to the cases with an answer under Data, Base for percentages.")
        else:
            names = {"gamma": "Gamma", "tau_b": "Kendall's tau-b", "tau_c": "Kendall's tau-c", "somers_d": f"Somers' d ({ctx.short(cname, 24)} dependent)"}
            for key, (val, z) in ordinal_measures(counts).items():
                m_rows.append({"measure": names[key], "value": val, "z": z, "p": float(2 * stats.norm.sf(abs(z))) if z == z else None})
    if "kappa" in o["measures"]:
        if rlev != clev:
            res.notice("Kappa needs the same categories in the rows and the columns (two ratings of the same things).")
        elif ctx.weighted:
            res.notice("Kappa is not given with a weight on.")
        else:
            from statsmodels.stats.inter_rater import cohens_kappa

            k = cohens_kappa(counts, return_results=True)
            m_rows.append({"measure": "Kappa", "value": float(k.kappa), "z": float(k.z_value), "p": float(k.pvalue_two_sided)})
    if m_rows:
        cols_m = [col("measure", "", "text"), col("value", "Value")] + ([col("z", "Approx. z")] if any("z" in r for r in m_rows) else []) + [col("p", "p", "p")]
        res.table(f"{title}: strength of association", cols_m, m_rows, ["Cramér's V: about 0.1 is small, 0.3 moderate, 0.5 strong."] if "nominal" in o["measures"] else [])
    if "risk" in o["measures"]:
        if R == 2 and C == 2 and (table > 0).all():
            # The groups are those the percentages are within. What is asked of them comes first, and the control last.
            by_rows = within_rows or "col" not in o["percentages"]
            of, (gname, gl), (aname, al) = (table, (rname, rl), (cname, cl)) if by_rows else (table.T, (cname, cl), (rname, rl))
            g, h = (1, 0) if control_of(gl) == 0 else (0, 1)
            what = happened_of(ctx.label(aname), al)
            asked = [what, 1 - what] if what is not None else [0, 1]
            a, b, c, d = of[g, asked[0]], of[g, asked[1]], of[h, asked[0]], of[h, asked[1]]
            scale = len(df) / table.sum() if ctx.weighted else 1.0   # weighted: spread as if n cases (approximate)
            def ci(est, se):
                return math.exp(math.log(est) - 1.96 * se), math.exp(math.log(est) + 1.96 * se)
            orr = a * d / (b * c)
            se_or = math.sqrt(sum(1 / (x * scale) for x in (a, b, c, d)))
            against = f"{gl[g]} / {gl[h]}"
            rr_rows = [{"measure": f"Odds ratio of {ctx.short(aname, 24)} = {al[asked[0]]} ({against})", "value": orr, "lo": ci(orr, se_or)[0], "hi": ci(orr, se_or)[1]}]
            for j in asked:
                x1, x2 = of[g, j], of[h, j]
                rr = (x1 / (a + b)) / (x2 / (c + d))
                se = math.sqrt((1 / x1 - 1 / (a + b) + 1 / x2 - 1 / (c + d)) / scale)
                rr_rows.append({"measure": f"Relative risk of {ctx.short(aname, 24)} = {al[j]} ({against})", "value": rr, "lo": ci(rr, se)[0], "hi": ci(rr, se)[1]})
            res.table(f"{title}: risk estimates", [col("measure", "", "text"), col("value", "Value"), col("lo", "95% CI from"), col("hi", "to")], rr_rows,
                      [f"The groups compared are those of {ctx.short(gname)}. 1 would mean no difference between them."]
                      + (["With a weight on, the intervals are approximate (they treat the weighted table as if it had the unweighted number of cases)."] if ctx.weighted else []))
        else:
            res.notice("Odds ratios and relative risks need a 2 by 2 table with a case in every cell.")
    if "mcnemar" in o["measures"]:
        if R == 2 and C == 2 and rlev == clev and not ctx.weighted:
            from statsmodels.stats.contingency_tables import mcnemar

            m = mcnemar(counts, exact=True)
            res.table(f"{title}: McNemar's test", [col("test", "", "text"), col("n", "N", "int"), col("p", "Exact p", "p")], [{"test": "McNemar", "n": int(counts.sum()), "p": float(m.pvalue)}],
                      ["Binomial distribution used. It asks whether the share giving each answer changed between the two occasions."])
        else:
            res.notice("McNemar's test needs a 2 by 2 table of the same two answers on two occasions, without a weight.")
    # As the words above: an answer to a line, a group to a column.
    answers, cases, what, al, gl = (table.T, counts.sum(axis=1), cname, cl, rl) if within_rows else (table, counts.sum(axis=0), rname, rl, cl)
    A, G = answers.shape
    size = answers.sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        share = _seen(100 * answers / size[None, :], untold, within_rows)
    words = crosstab_words(share, al, gl, ctx.short(what), ctx.short(by), cases, p_main)
    if layer_note and words.get("headline"):
        words["headline"] += f" ({layer_note})"
    if o["chart"] and (A <= 12 and G <= 8 or within_rows and G <= 12 and A <= 8):
        def bar(a, g):
            if not np.isfinite(share[a, g]):
                return None, None
            return float(share[a, g]), [100 * ends[0][a, g], 100 * ends[1][a, g]] if o.get("ci") else None      # design-based with a weight on
        by_answer = G <= 8              # the answers along the axis and a bar for each group; or, with many groups, the other way about
        along, names, bars = (al, gl, [[bar(a, g) for a in range(A)] for g in range(G)]) if by_answer else (gl, al, [[bar(a, g) for g in range(G)] for a in range(A)])
        chart = told(bar_chart(title, along, [{"name": n, "values": [v for v, _ in line]} for n, line in zip(names, bars)], y_label=f"% within {ctx.short(by, 30)}", suffix="%",
                               horizontal=max(len(x) for x in along) > 18, errors=[[e for _, e in line] for line in bars] if o.get("ci") else None), **words)
        if rare and A == 2 and np.isfinite(share).all() and (cases >= SMALL_BASE).all():
            ends_of = [bar(rare[0], g) for g in range(G)]
            chart = rare_chart(chart, al[rare[0]], gl, [v for v, _ in ends_of], [e for _, e in ends_of] if o.get("ci") else None)
            chart["headline"] += f" ({layer_note})" if layer_note else ""
        elif A == 2 and G > 1 and (yes := the_yes(al)) is not None:
            of_yes = [bar(yes, g) for g in range(G)]
            chart = yes_chart(chart, al[yes], gl, [v for v, _ in of_yes], [e for _, e in of_yes] if o.get("ci") else None)
        res.chart(chart)
    if o.get("mosaic") and A <= 8 and G <= 12 and table.sum() > 0:
        widths = [float(100 * s / table.sum()) for s in size]
        heights = [[float(share[a, g]) if size[g] > 0 else 0.0 for a in range(A)] for g in range(G)]
        words["description"] = (f"A mosaic of {ctx.short(what)} by {ctx.short(by)}: a column for each of {G} groups, as wide as its share of the cases ("
                                + listed(list(zip(gl, widths)), most=G) + "), split into the % giving each of "
                                + f"{A} answers within it.")
        res.chart(told(mosaic_chart(title, al, gl, widths, heights, x_label=ctx.short(by, 30), y_label=f"% within {ctx.short(by, 30)}"), **words))
    elif o.get("mosaic"):
        res.notice("A mosaic plot is drawn for up to 8 answers and 12 groups.", "info")


def _seen(share, veil, within_rows: bool):
    """The shares that may be told, an answer to a line and a group to a column."""
    veil = veil.T if within_rows else veil
    if not veil.any():
        return share
    return np.where(veil, np.nan, share)


def _between(share):
    """Without the answers that have a share in fewer than two groups, which say nothing of a difference."""
    return np.where((np.isfinite(share).sum(axis=1) > 1)[:, None], share, np.nan)


def column_intervals(ctx, ri, ci, w, table, counts) -> tuple[np.ndarray, np.ndarray]:
    """95% intervals for a crosstab's column percentages, as fractions: R
    rows by C + 1 columns, the last for the Total column. Each column is a
    domain of the sample. With a weight on, the interval is made on the
    logit scale from the domain's linearised standard error and its own
    design degrees of freedom (survey::svyciprop, method "logit", on a
    subset); without one, Wilson's."""
    R, C = table.shape
    lo, hi = np.full((R, C + 1), np.nan), np.full((R, C + 1), np.nan)
    for j in range(C + 1):
        inside = np.ones(len(ri), dtype=bool) if j == C else ci == j
        if not inside.any():
            continue
        n_j = counts.sum() if j == C else counts[:, j].sum()
        part = table.sum(axis=1) if j == C else table[:, j]
        df_j = survey.design_df(w[inside]) if ctx.weighted else None
        for i in range(R):
            if ctx.weighted:
                p, se = survey.domain_mean_se((ri == i).astype("float64"), w, inside)
                lo[i, j], hi[i, j] = logit_ci(p, se, df_j)
            else:
                lo[i, j], hi[i, j] = proportion_ci(part[i], n_j)
    return lo, hi


YES = {"yes", "true", "ticked", "selected", "checked", "agree", "mentioned"}
NO = {"no", "false", "not ticked", "not selected", "unchecked", "disagree", "not mentioned"}


def the_yes(answers: list[str]) -> int | None:
    """Which of two answers is the yes, and None where neither is (Car and Van)."""
    if len(answers) != 2:
        return None
    said = [str(a).strip().lower() for a in answers]
    if {"1", "2"} == set(said):
        return None                 # codes with no labels: neither is known to be the yes
    return next((i for i in (0, 1) if said[i] in YES or said[1 - i] in NO), told_of(answers))


def answer_told(gaps, answers: list[str]) -> int:
    """Which answer a crosstab is put into words by: the one whose share differs most between the
    groups. With two answers both differ by the same amount, so it is the yes of a yes and no,
    not whichever of the two rounding has left a hair larger."""
    yes = the_yes(answers)
    if yes is not None:
        return yes
    if len(answers) == 2 and np.isfinite(gaps[0]):
        return 0
    return int(np.nanargmax(gaps))


def crosstab_words(share, rl: list[str], cl: list[str], rname: str, cname: str, cases, p: float) -> dict:
    """A crosstab's chart in words: the answer whose share differs most
    between the groups, where it was highest and where lowest. cases: how
    many are in each group; one of under SMALL_BASE is not the example while
    two larger ones can be. p: the table's own test, because a headline must
    not claim a difference the test has not found (#348)."""
    out = {"n": float(cases.sum()), "description": f"Grouped bars: the % giving each answer for {rname}, within each group of {cname} ({len(cl)} groups, {len(rl)} answers)."}
    ok = cases >= SMALL_BASE if (cases >= SMALL_BASE).sum() >= 2 else cases > 0
    seen = _between(np.where(ok[None, :], share, np.nan))
    spread = np.array([np.nanmax(row) - np.nanmin(row) if np.isfinite(row).any() else np.nan for row in seen])
    if np.isfinite(spread).any() and len(cl) > 1:
        i = answer_told(spread, rl)
        hi, lo = int(np.nanargmax(seen[i])), int(np.nanargmin(seen[i]))
        out["headline"] = f"The share answering “{rl[i]}” was highest among “{cl[hi]}” and lowest among “{cl[lo]}”" if significant(p) else f"No clear difference in {rname} between the groups of {cname}"
        out["description"] += f" The biggest difference is for “{rl[i]}”: {format_value(float(share[i, hi]), 'pct')} among “{cl[hi]}” against {format_value(float(share[i, lo]), 'pct')} among “{cl[lo]}”."
    return out


MOST_GROUPS_COMPARED = 6        # fifteen pairs; more than that is a table nobody reads


def two_shares_z(p1: float, n1: float, p2: float, n2: float) -> tuple[float, float]:
    """The two-proportion z-test: is the share p1 among n1 the share p2 among n2? The pooled share stands
    for both under the hypothesis that they are one. Returns z and its two-sided p."""
    pooled = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if not se > 0:
        return float("nan"), float("nan")
    z = (p1 - p2) / se
    return z, float(2 * stats.norm.sf(abs(z)))


def _compare_groups(ctx, res, title, answers, cases, group_of, w, what, by, answer_labels, group_labels):
    """Each answer's share, set against each other for every pair of groups. `answers` holds the (weighted)
    counts, an answer to a row and a group to a column. With a weight on, each group counts for its
    effective sample size, (sum of weights)² / sum of squared weights: the test many survey reports use."""
    G = answers.shape[1]
    if G > MOST_GROUPS_COMPARED:
        res.notice(f"The groups' percentages were not compared pair by pair: {ctx.short(by)} has {G} groups, and the comparison takes up to {MOST_GROUPS_COMPARED}. "
                   "Select the cases of the groups to compare, or recode them into fewer.")
        return
    sums = answers.sum(axis=0)
    if ctx.weighted:
        squares = np.bincount(group_of, weights=np.asarray(w, dtype="float64") ** 2, minlength=G)
        with np.errstate(divide="ignore", invalid="ignore"):
            size = sums ** 2 / squares
    else:
        size = np.asarray(cases, dtype="float64")
    rows = []
    for a, answer in enumerate(answer_labels):
        for g in range(G):
            for h in range(g + 1, G):
                if not (size[g] > 0 and size[h] > 0):
                    continue
                p1, p2 = answers[a, g] / sums[g], answers[a, h] / sums[h]
                z, p = two_shares_z(p1, size[g], p2, size[h])
                rows.append({"answer": answer, "first": group_labels[g], "second": group_labels[h], "p1": 100 * p1, "p2": 100 * p2, "diff": 100 * (p1 - p2),
                             "z": z if z == z else None, "p": p if p == p else None})
    if not rows:
        return
    notes = ["Each line is a two-proportion z-test: the share giving that answer in the first group against the share in the second. The difference is in percentage points."]
    if ctx.weighted:
        notes.append("Each group counts for its effective sample size, not its number of cases, so the weights are allowed for. "
                     "This is the test many survey reports use; it takes no account of strata or clusters, which the Rao-Scott test of the whole table does.")
    if len(rows) > 1:
        notes.append(f"No adjustment is made for the {len(rows)} comparisons. About one in twenty would pass 0.05 by chance alone, so read a lone small p with care.")
    res.table(f"{title}: groups compared", [col("answer", ctx.short(what), "text", merge=True), col("first", "First group", "text"), col("second", "Second group", "text"),
                                            col("p1", "First %", "pct"), col("p2", "Second %", "pct"), col("diff", "Difference", "num1"), col("z", "z", "num2"), col("p", "p", "p")], rows, notes)


# ---------------------------------------------------------------- custom tables

TABLE_STATS = (("count", "Count"), ("colpct", "Column %"), ("rowpct", "Row %"), ("mean", "Mean"), ("median", "Median"), ("sd", "Std. deviation"), ("min", "Minimum"), ("max", "Maximum"), ("sum", "Sum"), ("validn", "Valid N"))


MOST_QUESTIONS, MOST_BANNER, MOST_ACROSS = 60, 8, 60      # a whole questionnaire down the side; questions across the top, and their groups in all


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def spans(ctx, banner: list[str], of: dict, first: int) -> list[dict]:
    """The question over each part of a banner, with the columns it is over."""
    return [{"text": ctx.short(c, 40), "from": first + of[c][0], "to": first + of[c][-1] + 1} for c in banner if of[c]]


def banner_letters(ctx, groups: list[int], adjust: str, means: bool, shares: bool) -> str:
    """The note on the letters, for one question across the top or several."""
    if len(groups) == 1:
        return letters_note(ctx, groups[0], adjust, means, shares)
    note = letters_note(ctx, 2, adjust, means, shares)
    note += (" The test is adjusted for the pairs of groups in the same question (Bonferroni)." if adjust == "bonferroni" else " No adjustment is made for the number of pairs of groups: about one in twenty would be marked by chance alone.") if max(groups) > 2 else ""
    return note + " Letters compare the groups of one question, and never groups of two different ones."


@procedure(
    "tables", "describe", "Tables", "What do the counts, percentages or means look like for every combination of groups?",
    slots=[Slot("rows", "Rows", measures=CAT, types=("number", "text"), max=MOST_QUESTIONS, hint="Stacked down the side, one block each"),
           Slot("cols", "Columns", measures=CAT, types=("number", "text"), min=0, max=MOST_BANNER, most=30, hint="More than one are set side by side as a banner, after a column for everyone"),
           Slot("summary", "Summarise", measures=("scale", "ordinal"), min=0, hint="Leave empty for counts and percentages")],
    options=[Opt("stats", "Show", "checks", ["count", "colpct"], TABLE_STATS),
             Opt("total", "Totals", "check", True),
             letters_option("column percentage and mean"),
             HIDE,
             Opt("chart", "Bar chart of the table", "check", False, hint="One for each row variable. It draws the average when there is something to summarise, or else the percentages; with neither ticked above, the first figure that is.")],
    about="A report table: counts, percentages or the mean of a measure, by rows and columns you choose.",
)
def tables(ctx, slots, o):
    res = Result("Tables")
    banner = slots["cols"]
    cname = banner[0] if banner else None
    many = len(banner) > 1                                      # several questions side by side, each with its own cases and letters (#400)
    sname = slots["summary"][0] if slots["summary"] else None
    chosen = [s for s in (o["stats"] or ["count"]) if (s in ("count", "colpct", "rowpct")) or sname]
    if sname and not any(s in chosen for s in ("mean", "median", "sd", "min", "max", "sum", "validn")):
        chosen = chosen + ["mean"]
    if not chosen:
        chosen = ["count"]
    labels = dict(TABLE_STATS)
    fmts = {"count": "n", "colpct": "pct", "rowpct": "pct", "mean": "num2", "median": "num2", "sd": "num2", "min": "auto", "max": "auto", "sum": "auto", "validn": "int"}
    need = slots["rows"] + banner + ([sname] if sname else [])
    groups_ = slots["rows"] + banner       # the summarised measure never keeps its codes
    base = ctx.frame(need, drop=False, numeric=[sname] if sname else None, codes=ctx.counted_codes(groups_))
    if cname and not many:
        base = base.dropna(subset=[cname])
    levels = {c: ctx.levels(c, base[c]) for c in banner} or {None: [None]}
    for c, found in levels.items():
        if len(found) > 30:
            raise Problem(f"{c} has {len(found)} groups; a table takes up to 30 columns.")
    clev = [(c, v) for c, found in levels.items() for v in found]          # each column of figures: its question and its answer
    if len(clev) > MOST_ACROSS:
        raise Problem(f"These questions make {len(clev)} columns, and a table takes up to {MOST_ACROSS}. Leave one out, or combine answers with Recode.")
    of = {c: [j for j, (q, _) in enumerate(clev) if q == c] for c in levels}
    ckeys = [f"c{j}" for j in range(len(clev))] + (["total"] if o["total"] and cname else [])
    clabels = ([ctx.vlabel(c, v) for c, v in clev] if cname else ["All cases"]) + (["Total"] if o["total"] and cname else [])
    marked = [s for s in chosen if s in ("colpct", "mean")] if o.get("letters", "none") != "none" and cname else []
    by_letter = [c for c in banner if marked and lettered(res, ctx, c, ctx.level_labels(c, levels[c]))]
    if marked and not by_letter:
        marked = []
    elif o.get("letters", "none") != "none" and not marked:
        res.notice("Letters go with column percentages and means, set against each other across the columns. Choose a variable for the columns, and tick Column % or Mean.")
    # Each question's groups are lettered from A: they are set against each other, and never against another question's.
    letter = {j: chr(65 + n) for c in by_letter for n, j in enumerate(of[c])}
    heads = [f"{l} ({letter[j]})" if j in letter else l for j, l in enumerate(clabels)]
    figures = [col(k, l, "auto", plain=p) for k, l, p in zip(ckeys, heads, clabels)]
    if many and o["total"]:             # everyone first, then the questions
        figures = [figures[-1], *figures[:-1]]
    cols = [col("row", "", "text", merge=True), col("stat", "", "text")] + figures

    def marks(crossed, stat, whole):
        """The letters under one line of the table: which of its columns' figures each is higher than.
        crossed: the cases of the line in each column. whole: the weight of the whole column, and how many cases that is worth."""
        if stat == "colpct":
            each = [(float(w.sum()) / total, worth) if worth else (math.nan, 0.0) for (w, _, _), (total, worth) in zip(crossed, whole)]
            values = [v for v, _ in each]
            p = shares_p(values, [n for _, n in each])
        else:
            each = [(survey.wmean(xv, xw), survey.wvar(xv, xw), survey.kish_n(xw)) if len(xv) > 1 else (math.nan, math.nan, 0.0) for _, xv, xw in crossed]
            values = [v for v, _, _ in each]
            p = means_p(values, [v for _, v, _ in each], [n for _, _, n in each])
        return letters_higher(values, p, o["letters"])

    def cell(cases, stat, col_total, row_total):
        """One figure, of the cases' weights, and of the measure and its weights for those that have it."""
        w, xv, xw = cases
        if stat == "count":
            return float(w.sum())
        if stat == "colpct":
            return 100 * float(w.sum()) / col_total if col_total else None
        if stat == "rowpct":
            return 100 * float(w.sum()) / row_total if row_total else None
        if not len(xv):
            return None
        if stat == "validn":
            return len(xv)
        if stat == "mean":
            return survey.wmean(xv, xw)
        if stat == "median":
            return survey.wquantile(xv, xw, 0.5) if ctx.weighted else float(np.median(xv))
        if stat == "sd":
            return math.sqrt(survey.wvar(xv, xw)) if len(xv) > 1 else None
        if stat == "sum":
            return float(np.sum(xv * xw))
        return float(xv.min()) if stat == "min" else float(xv.max())

    few = o.get("hide")
    if few:
        single = [s for s in chosen if s in ("min", "max")]
        if single:
            res.notice("The smallest and the largest value are left out: each can be one person's.")
            chosen = [s for s in chosen if s not in single] or ["count"]
        if many and "rowpct" in chosen:
            res.notice("Row percentages are left out: beside counts, and with several questions across the top, they would give hidden numbers away.")
            chosen = [s for s in chosen if s != "rowpct"] or ["count"]
        if len(base) < few:
            raise Problem(f"There are fewer than {few:g} cases, so with small numbers hidden there is nothing to show.")

    def veils(measure: bool) -> dict:
        """What to hide in each row variable's block: its counts, or the cases
        with a value of the measure. A column's total stands in every block,
        so one hidden in any is hidden in all."""
        counts = {}
        for r in slots["rows"]:
            d = base.dropna(subset=[r] + ([sname] if measure else []))
            rows_, cols_ = pd.Categorical(d[r], categories=ctx.levels(r, base[r])).codes, pd.Categorical(d[cname], categories=levels[cname]).codes if cname else np.zeros(len(d), dtype=int)
            counts[r] = np.zeros((len(ctx.levels(r, base[r])), len(clev)))
            np.add.at(counts[r], (rows_, cols_), 1.0)
        if not cname:                       # one column: its total is the only one, and there is none across
            return {r: np.pad(to_hide([*c[:, 0], c.sum()], [range(len(c) + 1)], few)[:, None], ((0, 0), (0, 1))) for r, c in counts.items()}
        first = {r: hidden_in(c, few) for r, c in counts.items()}
        every = np.logical_or.reduce([v[-1] for v in first.values()])
        return {r: hidden_in(counts[r], few, every) if (first[r][-1] != every).any() else first[r] for r in counts}

    def banner_veils(measure: bool) -> dict:
        """The same for a banner: a column for each group, and the total last."""
        counts = {}
        for r in slots["rows"]:
            d = base.dropna(subset=[r] + ([sname] if measure else []))
            rlev = ctx.levels(r, base[r])
            for c in banner:
                counts[r, c] = np.zeros((len(rlev), len(levels[c]) + 1))
                np.add.at(counts[r, c], (pd.Categorical(d[r], categories=rlev).codes, pd.Categorical(d[c], categories=levels[c]).codes), 1.0)       # a gap has the code -1: the last column
        found = hidden_in_banner(counts, few)
        return {r: np.column_stack([*(found[r, c][:, :-2] for c in banner), found[r, banner[0]][:, -1]]) for r in slots["rows"]}
    veils = banner_veils if many else veils
    veil = veils(False) if few else {}
    if few and sname:
        own = veils(True)
        veil = {r: v | own[r] for r, v in veil.items()}
    drawn = next((s for s in ("mean", "median", "colpct", "rowpct") if s in chosen), chosen[0])        # the figure a chart of the table shows
    rows, charts = [], []
    if cname and set(chosen) & {"colpct", "mean", "median"}:
        for c in banner:
            parts = [base[base[c] == v].dropna(subset=[sname] if sname and "colpct" not in chosen else []) for v in levels[c]]
            small_base_notice(res, ctx, c, ctx.level_labels(c, levels[c]), [len(p) for p in parts], [survey.kish_n(ctx.w(p)) if len(p) else 0 for p in parts] if ctx.weighted else None)
    thin = []                           # row questions with groups too small to rely on, when there are many to say it of
    for rname in slots["rows"]:
        df = base.dropna(subset=[rname])
        rlev = ctx.levels(rname, df[rname])
        if len(rlev) > MOST_ROWS:
            raise Problem(f"{rname} has {len(rlev)} groups; a table takes up to {MOST_ROWS} rows per variable.")
        weights, measure = np.asarray(ctx.w(df)), df[sname].to_numpy(dtype="float64") if sname else np.full(len(df), np.nan)
        known = ~np.isnan(measure)
        everyone = np.ones(len(df), dtype=bool)
        in_col = [np.asarray(df[c] == v, dtype=bool) if c else everyone for c, v in clev] + ([everyone] if o["total"] and cname else [])
        col_totals = [float(weights[there].sum()) for there in in_col]
        col_worth = [(total, survey.kish_n(weights[there]) if there.any() else 0.0) for total, there in zip(col_totals, in_col)]
        if set(chosen) & {"rowpct", "mean", "median"}:
            parts = [df[df[rname] == r].dropna(subset=[sname] if sname and "rowpct" not in chosen else []) for r in rlev]
            if len(slots["rows"]) <= 3:
                small_base_notice(res, ctx, rname, ctx.level_labels(rname, rlev), [len(p) for p in parts], [survey.kish_n(ctx.w(p)) if len(p) else 0 for p in parts] if ctx.weighted else None)
            elif any(0 < len(p) < SMALL_BASE or len(p) and ctx.weighted and survey.kish_n(ctx.w(p)) < SMALL_BASE for p in parts):
                thin.append(ctx.short(rname, 40))
        blocks = [(ctx.vlabel(rname, r), df[df[rname] == r]) for r in rlev] + ([("Total", df)] if o["total"] else [])
        rows.append({"row": ctx.short(rname), "stat": "", "_section": True})
        if many:                        # each question of the banner was answered by its own cases, so each column says how many
            line = {"row": "Base", "stat": "Cases", "_format": "int", **{k: int(there.sum()) for k, there in zip(ckeys, in_col)}}
            if ctx.weighted:
                rows.append(line)
                line = {"row": "Base", "stat": "Weighted", "_format": "n", **dict(zip(ckeys, col_totals))}
            rows.append(line)
            for line in rows[-2 if ctx.weighted else -1:] if few else []:
                line.update({k: STAR for j, k in enumerate(ckeys) if veil[rname][-1, j if j < len(clev) else -1]})
        first = len(rows)
        for at, (rlabel, rpart) in enumerate(blocks):
            in_row = everyone if rpart is df else np.asarray(df[rname] == rlev[at], dtype=bool)
            both = [np.flatnonzero(in_row & there) for there in in_col]
            crossed = [(weights[here], measure[told_], weights[told_]) for here, told_ in ((b, b[known[b]]) for b in both)]
            gone = [bool(few and veil[rname][at if at < len(rlev) else -1, j if j < len(clev) else -1]) for j in range(len(ckeys))]
            row_total = float(rpart[W].sum())
            row_totals = {c: float(rpart.loc[rpart[c].notna(), W].sum()) for c in banner} if many else {}         # those who answered this question of the banner
            for stat in chosen:
                row = {"row": rlabel, "stat": labels[stat], "_format": fmts[stat], "_total": rlabel == "Total"}
                for j, (k, cases, ct_) in enumerate(zip(ckeys, crossed, col_totals)):
                    row[k] = cell(cases, stat, ct_, row_totals.get(clev[j][0], row_total) if j < len(clev) else row_total)
                # a percentage gives away a hidden total that its count is shown beside, so it is hidden with it
                if few and stat in ("colpct", "rowpct"):
                    whole = veil[rname][-1] if stat == "colpct" else np.full(veil[rname].shape[1], veil[rname][at if at < len(rlev) else -1, -1])
                    under = [g or bool(whole[j if j < len(clev) else -1]) for j, g in enumerate(gone)]
                else:
                    under = gone
                row.update({k: STAR for k, hidden in zip(ckeys, under) if hidden})
                rows.append(row)
                if stat in marked and not (stat == "colpct" and rpart is df):       # the Total row's column percentages are all 100
                    found = {ckeys[j]: m for c in by_letter for j, m in zip(of[c], marks([crossed[j] for j in of[c]], stat, [col_worth[j] for j in of[c]]))}
                    rows.append({"row": rlabel, "stat": HIGHER, "_format": "text", "_total": rpart is df, **found, **{k: "" for k, hidden in zip(ckeys, under) if hidden}})
        if o["chart"] and not many:
            mine = [r for r in rows[first:] if r["stat"] == labels[drawn] and not r["_total"]]
            if len(clev) > 8 or len(mine) > 40:
                res.notice(f"{ctx.short(rname)} has no chart: a chart takes up to 8 columns and 40 rows, and this table has {len(clev)} and {len(mine)}.", "info")
            else:
                share, name = drawn in ("colpct", "rowpct"), f"{labels[drawn]} of {ctx.short(sname)}" if sname and drawn not in ("count", "colpct", "rowpct") else labels[drawn]
                series = [{"name": l if cname else name, "values": [None if r[k] == STAR else r[k] for r in mine]} for k, l in zip(ckeys, clabels) if k != "total"]
                found = [(r["row"], s["name"], v) for s in series for r, v in zip(mine, s["values"]) if v is not None and v == v]
                if found:
                    # No test stands behind a table, so its headline gives both ends and leaves the reader to judge.
                    top, low = max(found, key=lambda t: t[2]), min(found, key=lambda t: t[2])
                    (where, lowest), figure = (f"“{t[0]}”" + (f" in “{t[1]}”" if cname else "") for t in (top, low)), lambda v: fmt_n(v) if drawn in ("count", "validn") else f"{fmt_num(v, 1 if share else 2)}{'%' if share else ''}"
                    charts.append(told(bar_chart(f"{name} by {ctx.short(rname, 30)}" + (f" and {ctx.short(cname, 30)}" if cname else ""), [r["row"] for r in mine], series, x_label="" if len(mine) > 6 else ctx.short(rname), y_label=name,
                                                 suffix="%" if share else "", decimals=1 if share else 0 if drawn in ("count", "validn") else 2, horizontal=len(mine) > 6),
                                       headline=f"{name}: from {figure(low[2])} for {lowest} to {figure(top[2])} for {where}" if top[2] > low[2] else f"{name}: {figure(top[2])} throughout",
                                       description=f"Bars for the {name[0].lower() + name[1:]} of each group of {ctx.short(rname)}" + (f", side by side for each group of {ctx.short(cname)}" if cname else "")
                                                   + f". The highest is {figure(top[2])}, for {where}.",
                                       n=int(df[sname].notna().sum()) if sname and drawn not in ("count", "colpct", "rowpct") else len(df)))
    if o["chart"] and many:
        res.notice("A table with several questions across the top has no chart. Leave one question in Columns for a chart of it.", "info")
    if thin:
        res.notice(f"{len(thin)} of the row questions have a group with fewer than {SMALL_BASE} cases, or worth fewer once weighted ({', '.join(f'“{n}”' for n in thin[:5])}{f' and {len(thin) - 5} more' if len(thin) > 5 else ''}). A percentage of a row or an average on so few is too uncertain to rely on.", "warn")
    down = ", ".join(ctx.short(r, 30) for r in slots["rows"]) if len(slots["rows"]) <= 4 else f"{len(slots['rows'])} questions"
    title = (f"{ctx.short(sname)} by " if sname else "") + down + (" by " if many else " and " if cname else "") + _listed([ctx.short(c, 30) for c in banner])
    res.table(title, cols, rows, [weights_note(ctx, len(base)), ctx.base_note(groups_)] + ([banner_letters(ctx, [len(of[c]) for c in by_letter], o["letters"], "mean" in marked, "colpct" in marked)] if marked else [])
              + ([small_note(few)] if few and any(v.any() for v in veil.values()) else []),
              **({"spans": spans(ctx, banner, of, 2 + bool(o["total"]))} if many else {"spanner": ctx.short(cname) if cname else ""}))
    for c in charts:
        res.chart(c)
    if many:
        lines = [f"print(df.pivot_table(index={r!r}, columns={c!r}, values={sname!r}, aggfunc='mean', margins=True))" if sname
                 else f"print(pd.crosstab(df[{r!r}], df[{c!r}], normalize='columns').mul(100))" for r in slots["rows"] for c in banner]
        res.code = ctx.code_intro(need, ctx.counted_codes(groups_)) + "\n".join(lines) + "\n"
        return res
    res.code = ctx.code_intro(need, ctx.counted_codes(groups_)) + (f"print(df.pivot_table(index={slots['rows']!r}, columns={cname!r}, values={sname!r}, aggfunc='mean', margins=True))\n" if sname else f"print(pd.crosstab([df[r] for r in {slots['rows']!r}], df[{cname!r}] if {cname!r} else 'All', margins=True))\n")
    return res


# ---------------------------------------------------------------- multiple response

def widest_gap(ctx, rows: list[dict], size: list[float]):
    """The option that sets two groups apart the most surely, as a function
    that says it, or None where no two groups can be compared. Every pair of
    groups on every option is looked at, so that many are allowed for."""
    groups, best = len(size), None
    pairs = groups * (groups - 1) / 2
    for row in rows:
        share = np.array([np.nan if row[f"g{j}"] is None else row[f"g{j}"] / 100 for j in range(groups)])
        p = shares_p(share, size)
        for a, b in np.argwhere(np.triu(~np.isnan(p), 1)):
            both = (share[a] * size[a] + share[b] * size[b]) / (size[a] + size[b])
            if min(both, 1 - both) * min(size[a], size[b]) < 5:         # too few for the test to be trusted
                continue
            if best is None or p[a, b] < best[0]:
                best = (float(p[a, b]), row["option"], *((a, b) if share[a] > share[b] else (b, a)), share)
    if best is None:
        return None
    p, option, high, low, share = best
    sure, marked = significant(p * len(rows) * pairs), significant(p * pairs)

    def say(by: str, labels: list[str]) -> str:
        shares = f"{fmt_num(100 * share[high], 1)}% of “{labels[high]}” chose it and {fmt_num(100 * share[low], 1)}% of “{labels[low]}”"
        if ctx.complex:             # the strata and clusters are not in this test, so it does not say how sure the gap is
            return f"The groups of {by} are furthest apart on “{option}”: {shares}."
        if sure:
            return f"The groups of {by} are furthest apart on “{option}”: {shares}, a gap wider than chance would explain."
        if marked:                  # letters are given a line at a time, so one can be there without this
            return f"The groups of {by} are furthest apart on “{option}”: {shares}. With {len(rows)} options looked at, chance alone could leave one gap as wide."
        return f"No option clearly sets the groups of {by} apart. The nearest to it is “{option}”: {shares}."

    return say


@procedure(
    "multiple_response", "describe", "Multiple response", "For a tick-all-that-apply question, how many chose each option?",
    slots=[Slot("vars", "The question's variables", types=("number", "text"), min=2, max=None, hint="One per option, or first / second / third choice"),
           Slot("by", "Compare groups", measures=CAT, types=("number", "text"), min=0, most=20)],
    options=[Opt("kind", "The variables are", "select", "dichotomy", (("dichotomy", "One per option, ticked or not"), ("category", "First, second, third choice: each holds an option's code"))),
             Opt("counted", "The value that means ticked", "text", "1", show_if={"option": "kind", "equals": "dichotomy"}),
             letters_option("group's percentage"),
             Opt("chart", "Bar chart", "check", True)],
    about="Counts and percentages for a question answered with several variables, by responses and by cases.",
)
def multiple_response(ctx, slots, o):
    res = Result("Multiple response")
    names = slots["vars"]
    # A question the file knows as one says which it was; the variables themselves are called after its answers.
    known = next((s for s in ctx.meta.get("sets") or [] if set(names) <= set(s.get("vars") or [])), None)
    stem = ctx.asked_of(names)      # or the question that every label opens with
    asked = (known.get("label") if known else "") or stem
    lead = f"{asked}{'' if asked[-1] in '.?!:' else ':'} " if asked else ""
    # Somebody whose only answer is one left out here did answer the question, so they stay in what the percentages are of.
    left_out = [v for v in known["vars"] if v not in names and v in ctx.vars] if known else []
    by = slots["by"][0] if slots["by"] else None
    df = ctx.frame(names + left_out + ([by] if by else []), drop=False)
    if by:
        df = df.dropna(subset=[by])
    w = ctx.w(df)
    if o["kind"] == "dichotomy":
        raw = (o["counted"] or "1").strip()
        try:
            counted = float(raw)
        except ValueError:
            counted = raw
        options = [(ctx.short(n), (df[n] == counted).to_numpy()) for n in names]
    else:
        found = pd.Series(list({v for n in names for v in pd.unique(df[n].dropna())}), dtype=object)
        levels = ctx.levels(names[0], found) if all(isinstance(v, str) for v in found) else sorted(found, key=lambda v: (str(type(v)), v))
        if len(levels) > 100:
            raise Problem("These variables hold more than 100 different options.")
        options = [(ctx.vlabel(names[0], lv), np.logical_or.reduce([(df[n] == lv).to_numpy() for n in names])) for lv in levels]
    also = [(df[n] == counted).to_numpy() if o["kind"] == "dichotomy" else df[n].notna().to_numpy() for n in left_out]
    any_answer = np.logical_or.reduce([*(m for _, m in options), *also]) if options else np.zeros(len(df), dtype=bool)
    cases, answered = float(w[any_answer].sum()), int(any_answer.sum())     # weighted, and as counted
    if cases <= 0:
        raise Problem("No case ticked any of these. Check “the value that means ticked”.")
    responses = sum(float(w[m].sum()) for _, m in options)
    rows = [{"option": label, "n": float(w[m].sum()), "pct_resp": 100 * float(w[m].sum()) / responses, "pct_cases": 100 * float(w[m].sum()) / cases} for label, m in options]
    rows.append({"option": "Total", "n": responses, "pct_resp": 100.0, "pct_cases": 100 * responses / cases, "_total": True})
    res.table(asked or "Responses", [col("option", "", "text"), col("n", "Responses", "n"), col("pct_resp", "% of responses", "pct"), col("pct_cases", "% of cases", "pct")], rows,
              [f"{answered:,} cases gave at least one answer; {len(df) - answered:,} gave none and are left out.", "% of cases adds to more than 100 because a case can tick several options.", weights_note(ctx, len(df))])
    apart = None
    if by:
        blev = ctx.levels(by, df[by])
        if len(blev) > 20:
            raise Problem(f"{by} has {len(blev)} groups; this table takes up to 20.")
        bl = [ctx.vlabel(by, b) for b in blev]
        parts = [(df[by] == b).to_numpy() & any_answer for b in blev]
        size = [survey.kish_n(w[g]) if w[g].sum() > 0 else 0.0 for g in parts]
        g_rows = [{"option": label, **{f"g{j}": 100 * float(w[g & m].sum()) / float(w[g].sum()) if w[g].sum() > 0 else None for j, g in enumerate(parts)}} for label, m in options]
        apart = widest_gap(ctx, g_rows, size)
    top = max(rows[:-1], key=lambda r: r["n"])
    res.sentence(f"{f'For “{asked}”, the' if asked else 'The'} option chosen most often was “{top['option']}”, by {fmt_num(top['pct_cases'], 1)}% of the {answered:,} case{'' if answered == 1 else 's'} that answered.{f" {apart(ctx.short(by), bl)}" if apart else ''}")
    if by:
        note = None
        higher = []
        if o.get("letters", "none") != "none" and lettered(res, ctx, by, bl):
            for row in g_rows:
                share = [math.nan if row[f"g{j}"] is None else row[f"g{j}"] / 100 for j in range(len(blev))]
                higher.append(letters_higher(share, shares_p(share, size), o["letters"]))
            note = letters_note(ctx, len(blev), o["letters"]) + (f" It is not adjusted for the {len(options)} options." if len(options) > 1 else "")
        marked = any(any(line) for line in higher)
        if higher and not marked:
            note = "No group has a higher figure than another by more than chance would explain at the 5% level (a two-proportion z-test for each pair of groups" + (", adjusted for the number of pairs)." if o["letters"] == "bonferroni" and len(blev) > 2 else ").")
        cols = ([col("option", "", "text", merge=True), col("stat", "", "text")] if marked else [col("option", "", "text")]) + [col(f"g{j}", f"{l} ({chr(65 + j)})" if marked else l, "pct", plain=l) for j, l in enumerate(bl)]
        lines = []
        for i, row in enumerate(g_rows):
            lines.append({**row, "stat": "% of cases"} if marked else row)
            if marked and any(higher[i]):       # an option with nothing to mark has no line for it
                lines.append({"option": row["option"], "stat": HIGHER, "_format": "text", **{f"g{j}": m_ for j, m_ in enumerate(higher[i])}})
        res.table(f"{lead}% of cases choosing each option, by {ctx.short(by)}", cols, lines, [note], spanner=ctx.short(by))
        if o["chart"] and len(options) <= 15 and len(blev) <= 6:
            res.chart(told(bar_chart(f"{lead}% of cases choosing each option, by {ctx.short(by)}", [l for l, _ in options], [{"name": ctx.vlabel(by, b), "values": [r[f"g{j}"] for r in g_rows]} for j, b in enumerate(blev)], y_label="% of cases", suffix="%", horizontal=True),
                           headline=f"“{top['option']}” was chosen most often",
                           description=f"Grouped bars: the % of cases choosing each of {len(options)} options, for each group of {ctx.short(by)}.", n=int(any_answer.sum())))
    elif o["chart"] and len(options) <= 40:
        ranked = sorted(((r["option"], r["pct_cases"]) for r in rows[:-1]), key=lambda x: -(x[1] or 0))
        res.chart(told(bar_chart(f"{lead}% of cases choosing each option", [r["option"] for r in rows[:-1]], [{"name": "% of cases", "values": [r["pct_cases"] for r in rows[:-1]]}], y_label="% of cases", suffix="%", horizontal=True),
                       headline=f"“{top['option']}” was chosen most often",
                       description=f"A bar chart of the % of the {answered:,} cases that answered choosing each option: {listed(ranked)}.", n=int(any_answer.sum())))
    counted = (o["counted"] or "1").strip()
    try:
        counted = plain_code(float(counted))
    except ValueError:
        pass
    ticked = f"df[{names!r}].eq({counted!r})" if o["kind"] == "dichotomy" else f"pd.get_dummies(df[{names!r}].stack()).groupby(level=0).any()"
    whole = [*names, *left_out]
    answered_by = "ticked" if not left_out else f"df[{whole!r}].eq({counted!r})" if o["kind"] == "dichotomy" else f"df[{whole!r}].notna()"
    res.code = ctx.code_intro(whole) + f"ticked = {ticked}\nticked = ticked[{answered_by}.any(axis=1)]  # the cases that answered\nprint(ticked.sum(), 100 * ticked.mean())  # % of cases\n"
    return res
