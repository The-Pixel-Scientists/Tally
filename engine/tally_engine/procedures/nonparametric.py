"""Non-parametric tests: the ones that work on ranks, signs or counts and
so do not assume a bell-shaped spread. None of them has a weighted form."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
from scipy import stats

from ..datasets import Problem, is_a_place
from ..happened import told_of
from ..ratings import side_by_side
from ..results import Result, as_named, bar_chart, chance, box_chart, col, diverging_chart, dot_chart, fmt_n, fmt_num, in_a_line, in_step, fmt_p, higher_or_lower, histogram, line_chart, listed, significant, size_word, slope_chart, told
from . import Opt, Slot, plain_code, procedure
from .compare import two_groups
from .describe import proportion_ci, shape

CAT = ("nominal", "ordinal")
MEASURE = ("scale", "ordinal")
R_CUTS = (0.1, 0.3, 0.5)
ANY_CAT = dict(measures=("nominal", "ordinal", "scale"), types=("number", "text"))


def med_iqr(x) -> dict:
    x = np.asarray(x, dtype="float64")
    return {"n": len(x), "median": float(np.median(x)), "q1": float(np.percentile(x, 25)), "q3": float(np.percentile(x, 75)), "mean_rank": None}


def median_ci(x, level=0.95) -> tuple[float | None, float | None]:
    """A distribution-free interval for the median from the order
    statistics: the k-th smallest and k-th largest values, where k is the
    binomial(n, 1/2) quantile at (1 - level)/2. Its coverage is at least
    `level`. None for a group too small to have one (R: DescTools::MedianCI,
    method "exact")."""
    xs = np.sort(np.asarray(x, dtype="float64"))
    n = len(xs)
    k = int(stats.binom.ppf((1 - level) / 2, n, 0.5)) if n else 0
    if k < 1:
        return None, None
    return float(xs[k - 1]), float(xs[n - k])


MEDIAN_COLS = [col("median_lo", "Median 95% CI from"), col("median_hi", "to")]


def with_median_ci(row: dict, x) -> dict:
    lo, hi = median_ci(x)
    return {**row, "median_lo": lo, "median_hi": hi}


def medians_chart(ctx, name, by, rows, *, p, pairs_note=""):
    """Each group's median with its interval, straight from the group table's rows."""
    shown = [r for r in rows if r.get("median_lo") is not None]
    if not shown:
        return None
    left = len(rows) - len(shown)
    fig = in_step([r["median_hi"] - r["median_lo"] for r in shown], [r["median"] for r in shown])
    return told(dot_chart(f"Median of {ctx.short(name)} by {ctx.short(by)}", [{"label": r["group"], "est": r["median"], "lo": r["median_lo"], "hi": r["median_hi"], "n": r["n"]} for r in shown], x_label=f"Median of {ctx.short(name, 40)}"),
                headline=(f"The median of {ctx.short(name)} differed between the groups of {ctx.short(by)}" if significant(p) else f"No clear difference in {ctx.short(name)} between the groups of {ctx.short(by)}"),
                description=(f"The median of {ctx.short(name)} for each group of {ctx.short(by)}, each with a distribution-free 95% confidence interval: "
                             + ", ".join(f"“{r['group']}” {fig(r['median'])} ({fig(r['median_lo'])} to {fig(r['median_hi'])})" for r in shown[:6]) + (" and more" if len(shown) > 6 else "")
                             + f" ({fmt_p(p)})." + (f" {left} group{'s' if left != 1 else ''} with fewer than six cases {'have' if left != 1 else 'has'} no interval and {'are' if left != 1 else 'is'} left out." if left else "") + pairs_note),
                n=sum(r["n"] for r in rows))


RANKED = Opt("ranked", "Ranked distributions: the share of each group at or below each value", "check", False,
             hint="Every case in order, a stepped line for each group. A line that stays below the others is a group whose values tend to be higher, which is what this test looks for. For up to eight groups.")


def ranked_chart(ctx, name, by, labels, groups, *, p):
    """Each group's cases in order: the share at or below each value (R's
    ecdf), as a stepped line. The gap between two lines is what a test on
    ranks weighs up. With very many different values, 300 of them spread
    evenly through the cases are drawn."""
    if len(groups) > 8:
        return None
    every = np.unique(np.concatenate(groups))
    if len(every) > 300:
        every = np.unique(np.quantile(np.concatenate(groups), np.linspace(0, 1, 300), method="inverted_cdf"))
    share = [[100 * float(v) for v in np.searchsorted(np.sort(g), every, side="right") / len(g)] for g in groups]
    middle = [float(np.median(g)) for g in groups]
    return told(line_chart(f"{ctx.short(name)} by {ctx.short(by)}, ranked", [float(v) for v in every], [{"name": lb, "values": s, "step": True} for lb, s in zip(labels, share)],
                           x_label=ctx.short(name), y_label="% of group at or below", numeric_x=True, studio=False, suffix="%", decimals=1, y_min=0, y_max=100),
                headline=(f"Values of {ctx.short(name)} tended to be higher in some groups of {ctx.short(by)} than others" if significant(p) else f"No clear difference in {ctx.short(name)} between the groups of {ctx.short(by)}"),
                description=f"A stepped line for each group of {ctx.short(by)}: the share of its cases at or below each value of {ctx.short(name)}, from 0% to 100%. A line further right is a group with higher values. "
                            "Half of each group is at or below: " + ", ".join(f"“{lb}” {fmt_num(m)}" for lb, m in zip(labels, middle)) + ".",
                n=sum(len(g) for g in groups))


def parse_numbers(text: str) -> list[float]:
    out = []
    for part in str(text).replace(";", ",").replace(" ", ",").split(","):
        if part.strip():
            try:
                out.append(float(part))
            except ValueError:
                raise Problem(f"“{part.strip()}” is not a number.")
    return out


# ---------------------------------------------------------------- one sample

FEW_ANSWERS = 7


def answers_chart(ctx, name: str, by: str, groups: list[tuple[str, np.ndarray]]) -> dict | None:
    """The share of each group giving each answer, where there are a few and
    each has a name. A box plot of five answers is a box from one to another:
    it hides how many chose which."""
    from ..ratings import no_answer

    words = {float(c): w for c, w in ctx.words(name).items()}
    codes = sorted(words)
    if not 3 <= len(codes) <= FEW_ANSWERS or len(groups) > 12 or any(no_answer(w) for w in words.values()) or not all(np.isin(x, codes).all() for _, x in groups):
        return None
    k = len(codes)
    return diverging_chart(f"{ctx.short(name)} by {ctx.short(by)}", [words[c] for c in codes],
                           [{"name": label, "values": [100 * float((x == c).mean()) for c in codes], "n": len(x)} for label, x in groups], neutral=k // 2 if k % 2 else None, x_label="% of cases with an answer")


def answers_told(chart: dict) -> str:
    of = chart["categories"]
    half = len(of) // 2 + len(of) % 2
    return (f"A bar for each of {len(chart['items'])} groups, split into the answers {in_a_line([f'“{w}”' for w in of])}, lowest to the left. Answers {'above the middle' if len(of) % 2 else 'in the upper half'}: "
            + listed([(g["name"], sum(g["values"][half:])) for g in chart["items"]], most=len(chart["items"])))


@procedure(
    "chisquare_gof", "nonparametric", "Chi-square goodness of fit", "Do the categories of one variable occur as often as expected?",
    slots=[Slot("vars", "Categories", **ANY_CAT, max=None, most=60)],
    options=[Opt("expected", "Expected shares, in category order (empty: all equal)", "text", "", hint="Such as 50, 30, 20")],
    weights="ignored",
)
def chisquare_gof(ctx, slots, o):
    res = Result("Chi-square goodness of fit")
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name])
        levels = ctx.levels(name, df[name])
        ctx.told_apart(name, levels, "category")
        if len(levels) > 60:
            raise Problem(f"{ctx.short(name)} has {len(levels)} categories, which is too many for this test.")
        obs = np.array([(df[name] == l).sum() for l in levels], dtype="float64")
        share = parse_numbers(o["expected"])
        if share:
            if len(share) != len(levels):
                raise Problem(f"{ctx.short(name)} has {len(levels)} categories, so give {len(levels)} expected shares (you gave {len(share)}).")
            if min(share) <= 0:
                raise Problem("Expected shares must be above zero.")
            exp = np.array(share) / sum(share) * obs.sum()
        else:
            exp = np.full(len(levels), obs.sum() / len(levels))
        chi = float(np.sum((obs - exp) ** 2 / exp))
        dfree = len(levels) - 1
        p = float(stats.chi2.sf(chi, dfree))
        rows = [{"cat": ctx.vlabel(name, l), "obs": o_, "exp": e, "resid": o_ - e, "std": (o_ - e) / math.sqrt(e)} for l, o_, e in zip(levels, obs, exp)]
        rows.append({"cat": "Total", "obs": obs.sum(), "exp": exp.sum(), "_total": True})
        low = int((exp < 5).sum())
        res.table(ctx.label(name), [col("cat", "", "text"), col("obs", "Observed", "int"), col("exp", "Expected", "num1"), col("resid", "Difference", "num1"), col("std", "Standardised residual")], rows,
                  [f"{low} categor{'y has' if low == 1 else 'ies have'} an expected count below 5, so the test may be unreliable." if low else ""])
        w = math.sqrt(chi / obs.sum())
        res.table("Test", [col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("w", "Cohen's w", "num3")], [{"chi": chi, "df": dfree, "p": p, "w": w}])
        big = max(rows[:-1], key=lambda r: abs(r["std"]))
        most, least = max(rows[:-1], key=lambda r: r["obs"]), min(rows[:-1], key=lambda r: r["obs"])
        res.plain(f"For {ctx.short(name)}, each of the {len(levels)} answers came up equally often, {fmt_n(most['obs'])} times." if not share and most["obs"] == least["obs"] else
                  f"For {ctx.short(name)}, “{most['cat']}” came up most often ({100 * most['obs'] / obs.sum():.0f}%) and “{least['cat']}” least ({100 * least['obs'] / obs.sum():.0f}%), "
                  + (f"against the shares you gave. {chance(p)}" if share else f"where an even split would give each {100 / len(levels):.0f}%. {chance(p)}"))
        res.sentence((f"The categories of {ctx.short(name)} did not occur {'as expected' if share else 'equally often'}" if significant(p) else
                      f"The categories of {ctx.short(name)} showed no significant departure from {'the shares expected' if share else 'occurring equally often'}")
                     + (f", χ²({dfree}, N = {int(obs.sum()):,}) = {fmt_num(chi)}, {fmt_p(p)}.")
                     + (f" “{big['cat']}” was the furthest from expected ({int(big['obs']):,} against {big['exp']:,.1f})." if significant(p) else ""))
        res.chart(told(bar_chart(f"{ctx.short(name)}: observed and expected", [r["cat"] for r in rows[:-1]], [{"name": "Observed", "values": [r["obs"] for r in rows[:-1]]}, {"name": "Expected", "values": [r["exp"] for r in rows[:-1]]}], y_label="Count", decimals=0),
                       headline=(f"“{big['cat']}” was furthest from what was expected for {ctx.short(name)}" if significant(p) else f"No clear sign that the answers to {ctx.short(name)} {'differ from the shares expected' if share else 'are not equally common'}"),
                       description=f"Pairs of bars for each of {len(rows) - 1} categories of {ctx.short(name)}: the count observed beside the count expected ({fmt_p(p)}).",
                       n=float(obs.sum())))
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"]) + f"from scipy import stats\ncounts = df[{n0!r}].value_counts().sort_index()\n" + (
        f"shares = np.array({parse_numbers(o['expected'])!r})\nprint(stats.chisquare(counts, shares / shares.sum() * counts.sum()))\n" if parse_numbers(o["expected"]) else "print(stats.chisquare(counts))\n")
    return res


@procedure(
    "binomial_test", "nonparametric", "Binomial test", "Is the share in one of two categories different from a share you name?",
    slots=[Slot("vars", "Variable with two categories", **ANY_CAT, max=None)],
    options=[Opt("proportion", "Expected share", "number", 0.5, min=0.0001, max=99.99, share=True, hint="0.08 and 8 both mean 8%"), Opt("category", "Category to count (empty: the first)", "text", "", levels_of="vars"),
             Opt("chart", "Chart of the share with its 95% interval, beside the expected one", "check", True)],
    weights="ignored",
)
def binomial_test(ctx, slots, o):
    res = Result("Binomial test")
    rows, counted = [], None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name])
        levels = ctx.levels(name, df[name])
        ctx.told_apart(name, levels, "category")
        if len(levels) != 2:
            raise Problem(f"{ctx.short(name)} has {len(levels)} categories among the cases used, and this test needs exactly two.")
        target = levels[0]
        if o["category"].strip():
            match = [l for l in levels if o["category"].strip().lower() in (str(l).lower(), ctx.vlabel(name, l).lower())]
            if not match:
                raise Problem(f"{ctx.short(name)} has no category “{o['category']}”.")
            target = match[0]
        counted = target if counted is None else counted    # for the code, which shows the first variable
        k, n = int((df[name] == target).sum()), len(df)
        t = stats.binomtest(k, n, o["proportion"])
        ci = t.proportion_ci(0.95, method="exact")
        rows.append({"variable": ctx.short(name), "cat": ctx.vlabel(name, target), "k": k, "n": n, "obs": 100 * k / n, "test": 100 * o["proportion"], "p": float(t.pvalue), "lo": 100 * ci.low, "hi": 100 * ci.high})
        res.sentence(f"{100 * k / n:.1f}% of cases were “{ctx.vlabel(name, target)}” on {ctx.short(name)} ({k:,} of {n:,}), which {'differs significantly from' if significant(t.pvalue) else 'does not differ significantly from'} {100 * o['proportion']:g}%, exact binomial {fmt_p(float(t.pvalue))}.")
        res.plain(f"{k:,} of {n:,} cases ({100 * k / n:.0f}%) answered “{ctx.vlabel(name, target)}” for {ctx.short(name)}, against the {100 * o['proportion']:g}% you named. {chance(float(t.pvalue))}")
    res.blocks.insert(0, Result("").table("Test", [col("variable", "", "text"), col("cat", "Category", "text"), col("k", "Count", "int"), col("n", "N", "int"), col("obs", "Observed %", "pct"), col("test", "Test %", "pct"), col("p", "Exact p (two-sided)", "p"), col("lo", "95% CI from", "pct"), col("hi", "to", "pct")], rows,
                                          ["The interval is the exact (Clopper-Pearson) one."]).blocks[0])
    if o["chart"]:
        named, apart = 100 * o["proportion"], [r for r in rows if significant(r["p"])]
        one = f"The share of “{rows[0]['cat']}” on {rows[0]['variable']} was"
        res.chart(told(dot_chart(f"Share{'s' if len(rows) > 1 else ''} against {named:g}%", [{"label": f"{r['variable']}: {r['cat']}", "est": r["obs"], "lo": r["lo"], "hi": r["hi"], "n": r["n"]} for r in rows],
                                 x_label="% of cases", decimals=1, ref={"value": named, "label": f"{named:g}%, the share tested against"}),
                       headline=(f"{one} {'above' if rows[0]['obs'] > named else 'below'} {named:g}%" if len(rows) == 1 and apart else f"{one} not clearly different from {named:g}%" if len(rows) == 1
                                 else f"{len(apart)} of the {len(rows)} shares {'was' if len(apart) == 1 else 'were'} clearly different from {named:g}%" if apart else f"No share was clearly different from {named:g}%"),
                       description=f"Each share as a dot with its exact 95% confidence interval, beside a dashed line at {named:g}%: "
                                   + ", ".join(f"“{r['cat']}” on {r['variable']} {r['obs']:.1f}% ({r['lo']:.1f}% to {r['hi']:.1f}%)" for r in rows[:6]) + (" and more" if len(rows) > 6 else "") + ".",
                       n=rows[0]["n"] if len(rows) == 1 else None))
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"]) + f"from scipy import stats\nx = df[{n0!r}].dropna()\nprint(stats.binomtest(int((x == {plain_code(counted)!r}).sum()), len(x), {o['proportion']!r}))\n"
    return res


RUN_DRAWN = 200         # a runs chart shows this many cases: more, and a run is too narrow to see


@procedure(
    "runs_test", "nonparametric", "Runs test", "Is the order of the values random?",
    slots=[Slot("vars", "Variable, in the order the cases were collected", measures=MEASURE, max=None)],
    options=[Opt("cut", "Cut point", "select", "median", (("median", "Median"), ("mean", "Mean"))),
             Opt("chart", "Chart of the values in order, with the cut point", "check", True, hint=f"The first {RUN_DRAWN} cases, in a longer file.")],
    weights="ignored", split=True,
)
def runs_test(ctx, slots, o):
    res = Result("Runs test")
    rows = []
    for name in res.each(slots["vars"], ctx.short):
        x = ctx.frame([name], numeric=[name])[name].to_numpy(dtype="float64")
        cut = float(np.median(x) if o["cut"] == "median" else x.mean())
        above = x >= cut
        n1, n2 = int(above.sum()), int((~above).sum())
        if n1 == 0 or n2 == 0:
            raise Problem(f"Every value of {ctx.short(name)} is on one side of the cut point.")
        runs = 1 + int(np.sum(above[1:] != above[:-1]))
        mean = 2 * n1 * n2 / (n1 + n2) + 1
        var = 2 * n1 * n2 * (2 * n1 * n2 - n1 - n2) / ((n1 + n2) ** 2 * (n1 + n2 - 1))
        z = (runs - mean) / math.sqrt(var)
        p = float(2 * stats.norm.sf(abs(z)))
        rows.append({"variable": ctx.short(name), "cut": cut, "below": n2, "above": n1, "runs": runs, "expected": mean, "z": z, "p": p})
        res.plain(f"High and low values of {ctx.short(name)} follow one another about as they would by chance: nothing shows that the order of the cases matters." if not significant(p) else
                  f"High values of {ctx.short(name)} tend to come together in the file, and so do low ones, so something changed along the way." if runs < mean else
                  f"High and low values of {ctx.short(name)} take turns down the file more than chance would have them do.")
        res.sentence(f"The order of {ctx.short(name)} {'was not random' if significant(p) else 'showed no departure from randomness'}: {runs:,} runs against {mean:,.1f} expected, z = {fmt_num(z)}, {fmt_p(p)}."
                     + (f" There were {'fewer' if runs < mean else 'more'} runs than chance gives, so values {'cluster' if runs < mean else 'alternate'} in sequence." if significant(p) else ""))
        if o["chart"]:
            shown = x[:RUN_DRAWN]
            part = f" (the first {len(shown)} of {fmt_n(len(x))} cases)" if len(x) > len(shown) else ""
            res.chart(told(line_chart(f"{ctx.short(name)} in order{part}", list(range(1, len(shown) + 1)),
                                      [{"name": ctx.short(name), "values": [float(v) for v in shown]}, {"name": f"Cut point: {o['cut']}", "values": [cut] * len(shown), "dashed": True}],
                                      x_label="Case, in the file's order", y_label=ctx.short(name, 40), numeric_x=True, studio=False),
                           headline=(f"{ctx.short(name)} {'stayed on one side of' if runs < mean else 'crossed'} its {o['cut']} {'for longer' if runs < mean else 'more often'} than chance would give" if significant(p)
                                     else f"{ctx.short(name)} crossed its {o['cut']} about as often as chance would give"),
                           description=f"The values of {ctx.short(name)} joined by a line in the order of the cases{part}, with a dashed line at the {o['cut']}, {in_step([float(np.std(x))])(cut)}. "
                                       f"All {fmt_n(len(x))} cases make {runs:,} runs above or below it, where {mean:,.1f} would be expected by chance.",
                           n=len(x)))
    res.blocks.insert(0, Result("").table("Runs test", [col("variable", "", "text"), col("cut", f"Cut point ({o['cut']})"), col("below", "Cases below", "int"), col("above", "Cases at or above", "int"), col("runs", "Runs", "int"), col("expected", "Expected runs", "num1"), col("z", "z"), col("p", "p (two-sided)", "p")], rows,
                                          ["The cases are taken in the file's current order."]).blocks[0])
    res.code = ctx.code_intro(slots["vars"]) + f"from statsmodels.sandbox.stats.runs import runstest_1samp\nprint(runstest_1samp(df[{slots['vars'][0]!r}].dropna(), cutoff={o['cut']!r}, correction=False))\n"
    return res


@procedure(
    "normality", "nonparametric", "Tests of normality", "Is a measure spread like a bell curve?",
    slots=[Slot("vars", "Measures", measures=MEASURE, max=None)],
    options=[Opt("chart", "Histogram with the normal curve", "check", True)],
    weights="ignored",
    about="Shapiro-Wilk and Kolmogorov-Smirnov (with Lilliefors' correction). With thousands of cases these find trivial departures significant, so look at the histogram too.",
)
def normality(ctx, slots, o):
    from statsmodels.stats.diagnostic import lilliefors

    res = Result("Tests of normality")
    rows = []
    for name in res.each(slots["vars"], ctx.short):
        x = ctx.frame([name], numeric=[name])[name].to_numpy(dtype="float64")
        if len(x) < 4 or np.ptp(x) == 0:
            res.notice(f"{name} needs at least four cases that differ.", "warn")
            continue
        ks, ksp = lilliefors(x, dist="norm", pvalmethod="table")
        sk = shape(x, len(x), float(x.std(ddof=1)))
        row = {"variable": ctx.short(name), "n": len(x), "ks": float(ks), "ks_p": float(ksp), "skew": sk["skew"], "kurt": sk["kurtosis"]}
        if len(x) <= 5000:
            sw = stats.shapiro(x)
            row.update(sw=float(sw.statistic), sw_p=float(sw.pvalue))
        rows.append(row)
        p = row.get("sw_p", row["ks_p"])
        test = f"Shapiro-Wilk W = {fmt_num(row['sw'], 3)}" if "sw" in row else f"Kolmogorov-Smirnov D = {fmt_num(row['ks'], 3)}"
        lean = f"long tail to the {'high' if row['skew'] > 0 else 'low'} side" if abs(row["skew"]) > 0.5 else ""
        res.plain((f"The values of {ctx.short(name)} are not spread like a bell curve{f': they have a {lean}' if lean else ''}." if significant(p) else
                   f"The values of {ctx.short(name)} could well come from a bell curve." + (f" With only {fmt_n(len(x))} cases, though, it would be hard to see if they did not." if len(x) < 30 else ""))
                  + (" With this many cases even a slight difference shows, so go by the chart." if significant(p) and len(x) > 1000 else ""))
        res.sentence(f"{ctx.short(name)} {'departed significantly from' if significant(p) else 'showed no significant departure from'} a normal distribution, {test}, {fmt_p(p)} (skewness {fmt_num(row['skew'])}).")
    res.blocks.insert(0, Result("").table("Tests of normality", [col("variable", "", "text"), col("n", "N", "int"), col("ks", "Kolmogorov-Smirnov D", "num4"), col("ks_p", "p", "p"), col("sw", "Shapiro-Wilk W", "num4"), col("sw_p", "p", "p"), col("skew", "Skewness"), col("kurt", "Kurtosis")], rows,
                                          ["Kolmogorov-Smirnov p values use Lilliefors' correction and are not reported below .001 or above .2 exactly.", "Shapiro-Wilk is given for up to 5,000 cases."]).blocks[0])
    if o["chart"]:
        for name in res.each(slots["vars"][:6], ctx.short):
            x = ctx.frame([name], numeric=[name])[name].to_numpy(dtype="float64")
            h = histogram(ctx.short(name), x, x_label=ctx.short(name))
            if h:
                res.chart(told(h, headline=f"How {ctx.short(name)} is spread, beside a normal curve",
                               description=f"A histogram of {ctx.short(name)} for {fmt_n(int(np.isfinite(x).sum()))} cases, with the normal curve of the same mean and spread drawn over it.",
                               n=int(np.isfinite(x).sum())))
    res.code = ctx.code_intro(slots["vars"]) + f"from scipy import stats\nfrom statsmodels.stats.diagnostic import lilliefors\nx = df[{slots['vars'][0]!r}].dropna()\nprint(stats.shapiro(x))\nprint(lilliefors(x))\n"
    return res


# ---------------------------------------------------------------- independent groups

@procedure(
    "mann_whitney", "nonparametric", "Mann-Whitney U test", "Do two groups differ, for answers in order or numbers that bunch at one end?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", **ANY_CAT)],
    options=[Opt("group1", "First group (leave empty if there are only two)", "text", "", levels_of="by"), Opt("group2", "Second group", "text", "", levels_of="by"), Opt("chart", "Box plot", "check", True),
             Opt("medians", "Medians with 95% intervals", "check", False, hint="Adds a distribution-free interval for each group's median to the table, and draws the medians with their intervals."),
             RANKED],
    weights="ignored",
)
def mann_whitney(ctx, slots, o):
    res = Result("Mann-Whitney U test")
    by, pair = slots["by"][0], None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        a, b = two_groups(ctx, df, by, o["group1"], o["group2"])
        pair = pair or (plain_code(a), plain_code(b))       # for the code, which shows the first measure
        x1, x2 = df.loc[df[by] == a, name].to_numpy(dtype="float64"), df.loc[df[by] == b, name].to_numpy(dtype="float64")
        if min(len(x1), len(x2)) < 2:
            raise Problem("Each group needs at least two cases.")
        if np.ptp(np.r_[x1, x2]) == 0:
            res.notice(f"{ctx.short(name)} has the same value for every case, so there is nothing to compare.")
            continue
        n1, n2 = len(x1), len(x2)
        ranks = stats.rankdata(np.r_[x1, x2])
        t = stats.mannwhitneyu(x1, x2, alternative="two-sided", method="asymptotic", use_continuity=True)
        u1 = float(t.statistic)
        u = min(u1, n1 * n2 - u1)
        ties = np.unique(np.r_[x1, x2], return_counts=True)[1]
        N = n1 + n2
        sd = math.sqrt(n1 * n2 / 12 * ((N + 1) - np.sum(ties ** 3 - ties) / (N * (N - 1))))
        z = (u1 - n1 * n2 / 2) / sd if sd > 0 else float("nan")
        r = abs(z) / math.sqrt(N)
        rb = 2 * u1 / (n1 * n2) - 1
        la, lb = ctx.vlabel(by, a), ctx.vlabel(by, b)
        group_rows = [{"group": la, **med_iqr(x1), "mean_rank": float(ranks[:n1].mean())}, {"group": lb, **med_iqr(x2), "mean_rank": float(ranks[n1:].mean())}]
        if o["medians"]:
            group_rows = [with_median_ci(r, x) for r, x in zip(group_rows, (x1, x2))]
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text"), col("n", "N", "int"), col("median", "Median"), *(MEDIAN_COLS if o["medians"] else []), col("q1", "25th percentile"), col("q3", "75th percentile"), col("mean_rank", "Mean rank")],
                  group_rows, ["Each median's interval is distribution-free, from the order statistics, and covers at least 95%."] if o["medians"] else [])
        res.table("Test", [col("u", "Mann-Whitney U"), col("z", "z"), col("p", "p (two-sided)", "p"), col("r", "Effect size r", "num3"), col("rb", "Rank-biserial correlation", "num3")], [{"u": u, "z": z, "p": float(t.pvalue), "r": r, "rb": rb}],
                  ["p is from the normal approximation with a correction for ties and continuity. Effect size r = z / √N: about 0.1 is small, 0.3 medium, 0.5 large."])
        m1, m2 = float(np.median(x1)), float(np.median(x2))
        fig = in_step([r["q3"] - r["q1"] for r in group_rows], [m1, m2])
        over, more = 100 * u1 / (n1 * n2), f"has the higher {ctx.short(name)}"
        if is_a_place(ctx.var(name)):               # 1st is the lowest number and the best
            over, more = 100 - over, "is placed ahead"
        res.plain(f"Take one case from “{la}” and one from “{lb}” at random: the one from “{la}” {more} {fmt_num(over, 0)}% of the time "
                  f"(a tie counts as half, and 50% would mean no difference). {chance(float(t.pvalue))}")
        if significant(t.pvalue):
            res.sentence(f"{ctx.short(name)} was significantly {'higher' if ranks[:n1].mean() > ranks[n1:].mean() else 'lower'} for “{la}” (Mdn = {fig(m1)}) than for “{lb}” (Mdn = {fig(m2)}), U = {fmt_num(u, 0)}, z = {fmt_num(z)}, {fmt_p(float(t.pvalue))}, r = {fmt_num(r)} (a {size_word(r, R_CUTS)} difference).")
        else:
            res.sentence(f"There was no significant difference in {ctx.short(name)} between “{la}” (Mdn = {fig(m1)}) and “{lb}” (Mdn = {fig(m2)}), U = {fmt_num(u, 0)}, z = {fmt_num(z)}, {fmt_p(float(t.pvalue))}, r = {fmt_num(r)}.")
        if o["chart"]:
            answers = answers_chart(ctx, name, by, [(la, x1), (lb, x2)])
            res.chart(told(answers or box_chart(f"{ctx.short(name)} by {ctx.short(by)}", [(la, x1), (lb, x2)], y_label=ctx.short(name), x_label=ctx.short(by), words=ctx.words(name)),
                           headline=(f"{ctx.short(name)} was {'higher' if ranks[:n1].mean() > ranks[n1:].mean() else 'lower'} for “{la}” than for “{lb}”" if significant(t.pvalue)
                                     else f"No clear difference in {ctx.short(name)} between “{la}” and “{lb}”"),
                           description=f"{answers_told(answers)} ({fmt_p(float(t.pvalue))})." if answers else f"Two box plots of {ctx.short(name)}: the median is {fig(m1)} for “{la}” and {fig(m2)} for “{lb}”; each box spans the middle half of the cases ({fmt_p(float(t.pvalue))}).",
                           n=n1 + n2))
        if o["medians"] and (c := medians_chart(ctx, name, by, group_rows, p=float(t.pvalue))):
            res.chart(c)
        if o["ranked"]:
            res.chart(ranked_chart(ctx, name, by, [la, lb], [x1, x2], p=float(t.pvalue)))
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"] + [by]) + f"from scipy import stats\ngroups = [df.loc[df[{by!r}] == g, {n0!r}].dropna() for g in {pair!r}]\nprint(stats.mannwhitneyu(groups[0], groups[1], alternative='two-sided'))\n"
    return res


def dunn(groups: list[np.ndarray]) -> list[dict]:
    """Dunn's pairwise comparisons after Kruskal-Wallis, Bonferroni-adjusted."""
    allx = np.concatenate(groups)
    N = len(allx)
    ranks = stats.rankdata(allx)
    ties = np.unique(allx, return_counts=True)[1]
    c = np.sum(ties ** 3 - ties) / (12 * (N - 1))
    bounds = np.cumsum([0] + [len(g) for g in groups])
    mean_rank = [ranks[bounds[i]:bounds[i + 1]].mean() for i in range(len(groups))]
    pairs = list(itertools.combinations(range(len(groups)), 2))
    out = []
    for i, j in pairs:
        se = math.sqrt((N * (N + 1) / 12 - c) * (1 / len(groups[i]) + 1 / len(groups[j])))
        z = (mean_rank[i] - mean_rank[j]) / se
        p = float(2 * stats.norm.sf(abs(z)))
        out.append({"i": i, "j": j, "diff": float(mean_rank[i] - mean_rank[j]), "z": float(z), "p_raw": p, "p": min(1.0, p * len(pairs))})
    return out


@procedure(
    "kruskal_wallis", "nonparametric", "Kruskal-Wallis test", "Do three or more groups differ, for answers in order or numbers that bunch at one end?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", **ANY_CAT, most=50)],
    options=[Opt("posthoc", "Which groups differ (Dunn's test, Bonferroni)", "check", True), Opt("chart", "Box plot", "check", True),
             Opt("medians", "Medians with 95% intervals", "check", False, hint="Adds a distribution-free interval for each group's median to the table, and draws the medians with their intervals, naming the pairs Dunn's test finds different."),
             RANKED],
    weights="ignored",
)
def kruskal_wallis(ctx, slots, o):
    res = Result("Kruskal-Wallis test")
    by = slots["by"][0]
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        levels = ctx.levels(by, df[by])
        ctx.told_apart(by, levels, "group")
        if len(levels) > 50:
            raise Problem(f"{ctx.short(by)} has {len(levels)} groups; this test takes up to 50.")
        labels = ctx.level_labels(by, levels)
        groups = [df.loc[df[by] == l, name].to_numpy(dtype="float64") for l in levels]
        ranks = stats.rankdata(np.concatenate(groups))
        bounds = np.cumsum([0] + [len(g) for g in groups])
        if np.ptp(ranks) == 0:
            res.notice(f"{ctx.short(name)} has the same value for every case, so there is nothing to compare.")
            continue
        t = stats.kruskal(*groups)
        H, p, N, k = float(t.statistic), float(t.pvalue), len(ranks), len(levels)
        eps = H / ((N * N - 1) / (N + 1))
        eta = (H - k + 1) / (N - k)
        group_rows = [{"group": labels[i], **med_iqr(g), "mean_rank": float(ranks[bounds[i]:bounds[i + 1]].mean())} for i, g in enumerate(groups)]
        if o["medians"]:
            group_rows = [with_median_ci(r, g) for r, g in zip(group_rows, groups)]
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text"), col("n", "N", "int"), col("median", "Median"), *(MEDIAN_COLS if o["medians"] else []), col("q1", "25th percentile"), col("q3", "75th percentile"), col("mean_rank", "Mean rank")],
                  group_rows, ["Each median's interval is distribution-free, from the order statistics, and covers at least 95%."] if o["medians"] else [])
        res.table("Test", [col("h", "Kruskal-Wallis H"), col("df", "df", "int"), col("p", "p", "p"), col("eps", "Epsilon squared", "num3"), col("eta", "Eta squared (H)", "num3")], [{"h": H, "df": k - 1, "p": p, "eps": eps, "eta": eta}], ["H is corrected for ties."])
        pairs = []
        if o["posthoc"] and 2 < k <= 15:
            pairs = dunn(groups)
            res.table("Pairwise comparisons: Dunn's test", [col("a", "Group", "text", merge=True), col("b", "compared with", "text"), col("diff", "Difference in mean rank", "num1"), col("z", "z"), col("p_raw", "p", "p"), col("p", "Adjusted p", "p")],
                      [{"a": labels[x["i"]], "b": labels[x["j"]], **{k_: x[k_] for k_ in ("diff", "z", "p_raw", "p")}} for x in pairs], ["Adjusted by Bonferroni's method for the number of comparisons."])
        top, bottom = max(group_rows, key=lambda r: r["mean_rank"]), min(group_rows, key=lambda r: r["mean_rank"])
        fig = in_step([r["q3"] - r["q1"] for r in group_rows], [r["median"] for r in group_rows])
        said = {float(c): f"“{w}”" for c, w in ctx.words(name).items()}
        middle = [said.get(r["median"], fig(r["median"])) for r in (top, bottom)]
        medians = f" (medians {middle[0]} and {middle[1]})" if fig(top["median"]) != fig(bottom["median"]) else ""
        if is_a_place(ctx.var(name)):
            medians = f" (median places {middle[1]} and {middle[0]})" if medians else ""
            res.plain(f"Of the {k} groups of {ctx.short(by)}, “{bottom['group']}” tended to be placed best and “{top['group']}” worst{medians}. {chance(p)}")
        else:
            res.plain(f"Of the {k} groups of {ctx.short(by)}, “{top['group']}” tended to give the highest {ctx.short(name)} and “{bottom['group']}” the lowest{medians}. {chance(p)}")
        if significant(p):
            sig = [f"“{labels[x['i']]}” and “{labels[x['j']]}”" for x in sorted(pairs, key=lambda x: x["p"]) if significant(x["p"])]
            res.sentence(f"{ctx.short(name)} differed between the groups of {ctx.short(by)}, H({k - 1}) = {fmt_num(H)}, {fmt_p(p)}, ε² = {fmt_num(eps, 3)}."
                         + ((" The groups that differed were " + ", ".join(sig[:4]) + (f", and {len(sig) - 4} more" if len(sig) > 4 else "") + ".") if sig else (" No single pair differed after adjustment." if pairs else "")))
        else:
            res.sentence(f"{ctx.short(name)} did not differ significantly between the groups of {ctx.short(by)}, H({k - 1}) = {fmt_num(H)}, {fmt_p(p)}.")
        if o["chart"] and k <= 30:
            answers = answers_chart(ctx, name, by, list(zip(labels, groups)))
            res.chart(told(answers or box_chart(f"{ctx.short(name)} by {ctx.short(by)}", list(zip(labels, groups)), y_label=ctx.short(name), x_label=ctx.short(by), words=ctx.words(name)),
                           headline=(f"{ctx.short(name)} differed between the groups of {ctx.short(by)}" if significant(p) else f"No clear difference in {ctx.short(name)} between the groups of {ctx.short(by)}"),
                           description=f"{answers_told(answers)} ({fmt_p(p)})." if answers else f"Box plots of {ctx.short(name)} for each of {k} groups of {ctx.short(by)}: each box spans the middle half of the group's cases, with a line at its median ({fmt_p(p)}).",
                           n=sum(len(g) for g in groups)))
        if o["medians"] and k <= 30:
            sig = [f"“{labels[x['i']]}” and “{labels[x['j']]}”" for x in sorted(pairs, key=lambda x: x["p"]) if significant(x["p"])]
            note = (f" Dunn's test (Bonferroni) finds these pairs different: {', '.join(sig[:6])}{' and more' if len(sig) > 6 else ''}." if sig
                    else " Dunn's test finds no single pair different." if pairs else "")
            if c := medians_chart(ctx, name, by, group_rows, p=p, pairs_note=note):
                res.chart(c)
        if o["ranked"] and (c := ranked_chart(ctx, name, by, labels, groups, p=p)):
            res.chart(c)
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"] + [by]) + f"from scipy import stats\ngroups = [g[{n0!r}].dropna() for _, g in df.groupby({by!r})]\nprint(stats.kruskal(*groups))\n"
    return res


@procedure(
    "median_test", "nonparametric", "Median test", "Do groups have the same median?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", **ANY_CAT)],
    options=[Opt("chart", "Chart of the share of each group above the overall median", "check", True)],
    weights="ignored",
)
def median_test(ctx, slots, o):
    res = Result("Median test")
    by = slots["by"][0]
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        levels = ctx.levels(by, df[by])
        if not 2 <= len(levels) <= 50:
            raise Problem(f"{ctx.short(by)} needs between 2 and 50 groups among the cases used.")
        labels = ctx.level_labels(by, levels)
        groups = [df.loc[df[by] == l, name].to_numpy(dtype="float64") for l in levels]
        grand = float(np.median(np.concatenate(groups)))
        above = np.array([(g > grand).sum() for g in groups], dtype="float64")
        below = np.array([(g <= grand).sum() for g in groups], dtype="float64")
        if above.sum() == 0 or below.sum() == 0:
            raise Problem("Every value is on one side of the overall median.")
        chi, p, dfree, _ = stats.chi2_contingency(np.vstack([above, below]), correction=False)
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text"), col("n", "N", "int"), col("median", "Median"), col("above", "Above the overall median", "int"), col("below", "At or below it", "int")],
                  [{"group": labels[i], "n": len(g), "median": float(np.median(g)), "above": above[i], "below": below[i]} for i, g in enumerate(groups)], [f"Overall median = {as_named(grand)}."])
        res.table("Test", [col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p")], [{"chi": float(chi), "df": int(dfree), "p": float(p)}])
        middles = sorted(((float(np.median(g)), labels[i]) for i, g in enumerate(groups)), key=lambda m: m[0])
        res.plain(f"The middle value of {ctx.short(name)} is {fmt_num(grand)} in every group." if middles[0][0] == middles[-1][0] else
                  f"Half of “{middles[-1][1]}” are above {fmt_num(middles[-1][0])} on {ctx.short(name)}, the highest middle value, and half of “{middles[0][1]}” above {fmt_num(middles[0][0])}, the lowest. {chance(float(p))}")
        res.sentence(f"The medians of {ctx.short(name)} {'differed' if significant(p) else 'did not differ significantly'} between the groups of {ctx.short(by)}, χ²({int(dfree)}) = {fmt_num(float(chi))}, {fmt_p(float(p))}.")
        if o["chart"]:
            over = [100 * float(a / (a + b)) for a, b in zip(above, below)]
            top, low = int(np.argmax(over)), int(np.argmin(over))
            res.chart(told(bar_chart(f"{ctx.short(name)}: share of each group above the overall median", labels,
                                     [{"name": f"Above {as_named(grand)}", "values": over}],
                                     x_label="" if len(labels) > 6 else ctx.short(by), y_label=f"% above {as_named(grand)}", suffix="%", horizontal=len(labels) > 6),
                           headline=(f"“{labels[top]}” had the largest share of cases above the overall median of {ctx.short(name)}" if significant(float(p))
                                     else f"No clear difference in {ctx.short(name)} between the groups of {ctx.short(by)}"),
                           description=f"A bar for each group of {ctx.short(by)}: the share of its cases above the overall median of {ctx.short(name)}, {as_named(grand)}. "
                                       f"It runs from {over[low]:.1f}% (“{labels[low]}”) to {over[top]:.1f}% (“{labels[top]}”).",
                           n=int(above.sum() + below.sum())))
    n0 = slots["vars"][0]
    res.code = ctx.code_intro(slots["vars"] + [by]) + f"from scipy import stats\ngroups = [g[{n0!r}].dropna() for _, g in df.groupby({by!r})]\nprint(stats.median_test(*groups, correction=False))\n"
    return res


# ---------------------------------------------------------------- related samples

@procedure(
    "wilcoxon", "nonparametric", "Wilcoxon signed-rank test", "Did the same people score differently on two occasions, for answers in order or numbers that bunch at one end?",
    slots=[Slot("first", "First measure", measures=MEASURE), Slot("second", "Second measure", measures=MEASURE)],
    options=[Opt("sign", "Also run the sign test", "check", True),
             Opt("slope", "Slope chart: each case's two values joined by a line", "check", True,
                 hint="Shows how each case moved from the first measure to the second (a random 200 in a larger file), coloured by whether it went up or down, with the two medians and their distribution-free intervals.")],
    weights="ignored",
)
def wilcoxon(ctx, slots, o):
    res = Result("Wilcoxon signed-rank test")
    a, b = slots["first"][0], slots["second"][0]
    if a == b:
        raise Problem("Choose two different variables.")
    df = ctx.frame([a, b], numeric=[a, b])
    x, y = df[a].to_numpy(dtype="float64"), df[b].to_numpy(dtype="float64")
    d = y - x
    nz = d[d != 0]
    if len(nz) < 2:
        raise Problem("Too few cases changed between the two measures.")
    ranks = stats.rankdata(np.abs(nz))
    pos, neg = float(ranks[nz > 0].sum()), float(ranks[nz < 0].sum())
    n = len(nz)
    ties = np.unique(np.abs(nz), return_counts=True)[1]
    sd = math.sqrt(n * (n + 1) * (2 * n + 1) / 24 - np.sum(ties ** 3 - ties) / 48)
    z = (min(pos, neg) - n * (n + 1) / 4) / sd
    p = float(2 * stats.norm.sf(abs(z)))
    r = abs(z) / math.sqrt(n)
    sa30, sb30 = ctx.short_pair(a, b, 40)
    res.table("Ranks", [col("what", "", "text"), col("n", "N", "int"), col("mean_rank", "Mean rank"), col("sum", "Sum of ranks", "num1")], [
        {"what": f"{sb30} lower than {sa30}", "n": int((nz < 0).sum()), "mean_rank": neg / max(1, (nz < 0).sum()), "sum": neg},
        {"what": f"{sb30} higher than {sa30}", "n": int((nz > 0).sum()), "mean_rank": pos / max(1, (nz > 0).sum()), "sum": pos},
        {"what": "No change", "n": int((d == 0).sum())}, {"what": "Total", "n": len(d), "_total": True}])
    res.table("Test", [col("w", "W (smaller sum of ranks)", "num1"), col("z", "z"), col("p", "p (two-sided)", "p"), col("r", "Effect size r", "num3")], [{"w": min(pos, neg), "z": z, "p": p, "r": r}], ["Normal approximation, corrected for ties; cases with no change are left out."])
    ma, mb = float(np.median(x)), float(np.median(y))
    fig = in_step([float(stats.iqr(x)), float(stats.iqr(y))], [ma, mb])
    up, down, same = int((d > 0).sum()), int((d < 0).sum()), int((d == 0).sum())
    first, second = ctx.short_pair(a, b)
    beside = side_by_side([ctx.short(a), ctx.short(b)])
    res.plain((f"Of the same {fmt_n(len(d))} cases, {higher_or_lower(first, second, up, down, same, True)}." if beside else
               f"From “{first}” to “{second}”, {fmt_n(up)} of the {fmt_n(len(d))} cases went up, {fmt_n(down)} went down and {fmt_n(same)} stayed the same.") + f" {chance(p)}")
    res.sentence(f"{ctx.short(b)} (Mdn = {fig(mb)}) was {'significantly ' + ('higher' if pos > neg else 'lower') + ' than' if significant(p) else 'not significantly different from'} {ctx.short(a)} (Mdn = {fig(ma)}), z = {fmt_num(z)}, {fmt_p(p)}, r = {fmt_num(r)}.")
    if o["sign"]:
        k, m = int((nz > 0).sum()), len(nz)
        sp = float(stats.binomtest(k, m, 0.5).pvalue)
        res.table("Sign test", [col("pos", "Higher", "int"), col("neg", "Lower", "int"), col("p", "Exact p (two-sided)", "p")], [{"pos": k, "neg": m - k, "p": sp}], ["Counts only the direction of each change, not its size."])
    if o["slope"]:
        sa, sb = ctx.short(a, 40), ctx.short(b, 40)
        centres = [{"mean": med, "lo": ci[0], "hi": ci[1]} for med, ci in ((ma, median_ci(x)), (mb, median_ci(y)))]
        c = slope_chart(f"{ctx.short(a)} and {ctx.short(b)}, case by case", [sa, sb], x, y, centres, y_label="Value", words=ctx.words(a, b))
        c["centre"] = "median"
        k = c["counts"]
        res.chart(told(c, headline=(f"{ctx.short(b)} tended to be {'higher' if pos > neg else 'lower'} than {ctx.short(a)}" if significant(p)
                                    else f"{ctx.short(b)} was higher for {fmt_n(k['up'])} cases and {ctx.short(a)} for {fmt_n(k['down'])}" if beside
                                    else f"{ctx.short(a)} to {ctx.short(b)}: {fmt_n(k['up'])} cases went up and {fmt_n(k['down'])} went down"),
                       description=(f"Each case as a line from its {sa} to its {sb}: {fmt_n(k['up'])} went up, {fmt_n(k['down'])} went down and {fmt_n(k['same'])} stayed the same. "
                                    f"The medians are {fig(ma)} and {fig(mb)}, each with a distribution-free 95% interval ({fmt_p(p)})."),
                       n=len(d)))
    res.code = ctx.code_intro([a, b]) + f"from scipy import stats\npair = df[[{a!r}, {b!r}]].dropna()\nprint(stats.wilcoxon(pair[{b!r}], pair[{a!r}], correction=False, method='approx'))\n"
    return res


@procedure(
    "friedman", "nonparametric", "Friedman test", "Did the same people's scores change across three or more occasions, for answers in order or numbers that bunch at one end?",
    slots=[Slot("measures", "The repeated measures", measures=MEASURE, min=3, max=None)],
    options=[Opt("posthoc", "Compare each pair (Wilcoxon, Bonferroni)", "check", True),
             Opt("medians", "Medians with 95% intervals", "check", True, hint="Adds a distribution-free interval for each measure's median to the table, and draws the medians with their intervals in order.")],
    weights="ignored",
)
def friedman(ctx, slots, o):
    res = Result("Friedman test")
    names = slots["measures"]
    df = ctx.frame(names, numeric=names)
    Y = df[names].to_numpy(dtype="float64")
    n, k = Y.shape
    if n < 3:
        raise Problem("There are too few complete cases.")
    t = stats.friedmanchisquare(*[Y[:, j] for j in range(k)])
    chi, p = float(t.statistic), float(t.pvalue)
    ranks = stats.rankdata(Y, axis=1)      # a row at a time, without a Python call for each (#32)
    W = chi / (n * (k - 1))
    labels = [ctx.short(v, 40) for v in names]
    rank_rows = [{"measure": labels[j], "mean_rank": float(ranks[:, j].mean()), "median": float(np.median(Y[:, j]))} for j in range(k)]
    if o["medians"]:
        rank_rows = [with_median_ci(r, Y[:, j]) for j, r in enumerate(rank_rows)]
    res.table("Ranks", [col("measure", "", "text"), col("mean_rank", "Mean rank"), col("median", "Median"), *(MEDIAN_COLS if o["medians"] else [])], rank_rows,
              [f"{n:,} cases with every measure."] + (["Each median's interval is distribution-free, from the order statistics, and covers at least 95%."] if o["medians"] else []))
    res.table("Test", [col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("w", "Kendall's W", "num3")], [{"chi": chi, "df": k - 1, "p": p, "w": W}], ["Kendall's W runs from 0 (no agreement in the ordering) to 1 (everyone ranks the measures the same way)."])
    res.sentence(f"Scores {'differed' if significant(p) else 'did not differ significantly'} across the {k} measures, χ²({k - 1}) = {fmt_num(chi)}, {fmt_p(p)}, Kendall's W = {fmt_num(W, 3)}.")
    hi, lo = max(rank_rows, key=lambda r: r["mean_rank"]), min(rank_rows, key=lambda r: r["mean_rank"])
    res.plain(f"For the same {fmt_n(n)} cases, answers tended to be highest for “{hi['measure']}” and lowest for “{lo['measure']}”. {chance(p)}")
    if o["posthoc"] and k <= 8:
        m = k * (k - 1) // 2
        rows = []
        for i, j in itertools.combinations(range(k), 2):
            dlt = Y[:, i] - Y[:, j]
            if np.count_nonzero(dlt) < 2:
                continue
            w = stats.wilcoxon(Y[:, i], Y[:, j], correction=False, method="approx")
            rows.append({"a": labels[i], "b": labels[j], "w": float(w.statistic), "p_raw": float(w.pvalue), "p": min(1.0, float(w.pvalue) * m)})
        res.table("Pairwise comparisons: Wilcoxon signed-rank", [col("a", "Measure", "text", merge=True), col("b", "compared with", "text"), col("w", "W", "num1"), col("p_raw", "p", "p"), col("p", "Adjusted p", "p")], rows, ["Adjusted by Bonferroni's method."])
    if o["medians"] and rank_rows[0].get("median_lo") is not None:
        fig = in_step([r["median_hi"] - r["median_lo"] for r in rank_rows], [r["median"] for r in rank_rows])
        res.chart(told(dot_chart("Median of each measure", [{"label": r["measure"], "est": r["median"], "lo": r["median_lo"], "hi": r["median_hi"], "n": n} for r in rank_rows], x_label="Median"),
                       headline=("Scores differed across the measures" if significant(p) else "No clear difference across the measures"),
                       description=("The median of each measure, in order, with a distribution-free 95% confidence interval: "
                                    + ", ".join(f"{r['measure']} {fig(r['median'])} ({fig(r['median_lo'])} to {fig(r['median_hi'])})" for r in rank_rows[:6]) + (" and more" if k > 6 else "") + f" ({fmt_p(p)})."),
                       n=n))
    res.code = ctx.code_intro(names) + f"from scipy import stats\nd = df[{names!r}].dropna()\nprint(stats.friedmanchisquare(*[d[c] for c in d]))\n"
    return res


def binary_matrix(ctx, names):
    """Complete cases of several two-category variables as 0 and 1 (1 = the
    one that says yes, and the higher where neither does), with the label of the category counted."""
    df = ctx.frame(names)
    if not len(df):
        raise Problem("No case has a value for all of these.")
    cols, said = [], []
    for n in names:
        levels = ctx.levels(n, df[n])
        if len(levels) > 2:
            raise Problem(f"{ctx.short(n)} has {len(levels)} categories, and this test needs two (such as no and yes).")
        told = told_of([ctx.vlabel(n, v) for v in levels]) if len(levels) == 2 else None
        top = levels[-1 if told is None else told]
        cols.append((df[n] == top).to_numpy(dtype="float64"))
        said.append(ctx.vlabel(n, top))
    return np.column_stack(cols), said


@procedure(
    "cochran_q", "nonparametric", "Cochran's Q test", "Did the share saying yes change across three or more occasions or questions, for the same people?",
    slots=[Slot("measures", "Yes-or-no variables", **ANY_CAT, min=3, max=None)],
    options=[Opt("chart", "Bar chart of the shares", "check", True)],
    weights="ignored",
)
def cochran_q(ctx, slots, o):
    res = Result("Cochran's Q test")
    names = slots["measures"]
    Y, said = binary_matrix(ctx, names)
    n, k = Y.shape
    colsum, rowsum = Y.sum(axis=0), Y.sum(axis=1)
    den = k * rowsum.sum() - np.sum(rowsum ** 2)
    if den == 0:
        raise Problem("Every case gives the same answer to all of them, so there is nothing to test.")
    Q = float((k - 1) * (k * np.sum(colsum ** 2) - colsum.sum() ** 2) / den)
    p = float(stats.chi2.sf(Q, k - 1))
    res.table("Shares", [col("measure", "", "text"), col("counted", "Category counted", "text"), col("n", "Count", "int"), col("pct", "%", "pct")], [{"measure": ctx.short(v, 40), "counted": said[j], "n": colsum[j], "pct": 100 * colsum[j] / n} for j, v in enumerate(names)], [f"{n:,} cases with every variable."])
    res.table("Test", [col("q", "Cochran's Q"), col("df", "df", "int"), col("p", "p", "p")], [{"q": Q, "df": k - 1, "p": p}])
    res.sentence(f"The share differed {'significantly ' if significant(p) else 'without significance '}across the {k} variables, Q({k - 1}) = {fmt_num(Q)}, {fmt_p(p)}; it ran from {100 * colsum.min() / n:.1f}% to {100 * colsum.max() / n:.1f}%.")
    j_hi, j_lo = int(np.argmax(colsum)), int(np.argmin(colsum))
    res.plain(f"For the same {fmt_n(n)} cases, the share was highest for {ctx.short(names[j_hi], 40)} ({100 * colsum[j_hi] / n:.0f}% “{said[j_hi]}”) "
              f"and lowest for {ctx.short(names[j_lo], 40)} ({100 * colsum[j_lo] / n:.0f}% “{said[j_lo]}”). {chance(p)}")
    if o["chart"]:
        shares = [100 * float(c) / n for c in colsum]
        counts = said[0] if len(set(said)) == 1 else None
        res.chart(told(bar_chart(f"% “{counts}” for each variable" if counts else "Share for each variable", [ctx.short(v, 40) + ("" if counts else f": {said[j]}") for j, v in enumerate(names)],
                                 [{"name": f"% “{counts}”" if counts else "%", "values": shares}], y_label="% of cases", suffix="%", horizontal=k > 6),
                       headline=(f"The share was highest for {ctx.short(names[j_hi], 40)} and lowest for {ctx.short(names[j_lo], 40)}" if significant(p) else f"No clear difference in the share across the {k} variables"),
                       description=f"A bar for each of {k} variables: the share of the same {fmt_n(n)} cases counted on it, in the order they were given: "
                                   + listed([(ctx.short(v, 40), s) for v, s in zip(names, shares)], most=8) + ".",
                       n=n))
    res.code = ctx.code_intro(names) + f"from statsmodels.stats.contingency_tables import cochrans_q\nd = df[{names!r}].dropna()\nprint(cochrans_q((d == d.max()).astype(int)))\n"
    return res


@procedure(
    "mcnemar", "nonparametric", "McNemar test", "Did the share saying yes change between two occasions, for the same people?",
    slots=[Slot("first", "First yes-or-no variable", **ANY_CAT), Slot("second", "Second yes-or-no variable", **ANY_CAT)],
    options=[Opt("chart", "Bar chart of the two shares", "check", True)],
    weights="ignored",
)
def mcnemar(ctx, slots, o):
    res = Result("McNemar test")
    a, b = slots["first"][0], slots["second"][0]
    if a == b:
        raise Problem("Choose two different variables.")
    Y, said = binary_matrix(ctx, [a, b])
    n = len(Y)
    n11, n10 = int(np.sum((Y[:, 0] == 1) & (Y[:, 1] == 1))), int(np.sum((Y[:, 0] == 1) & (Y[:, 1] == 0)))
    n01, n00 = int(np.sum((Y[:, 0] == 0) & (Y[:, 1] == 1))), int(np.sum((Y[:, 0] == 0) & (Y[:, 1] == 0)))
    disc = n10 + n01
    if disc == 0:
        raise Problem("Nobody changed between the two, so there is nothing to test.")
    chi = (abs(n10 - n01) - 1) ** 2 / disc
    p_chi = float(stats.chi2.sf(chi, 1))
    p_exact = float(stats.binomtest(n10, disc, 0.5).pvalue)
    res.table(f"{ctx.short(a, 40)} by {ctx.short(b, 40)}", [col("row", ctx.short(a, 30), "text"), col("c1", f"{ctx.short(b, 20)}: {said[1]}", "int"), col("c0", f"{ctx.short(b, 20)}: not", "int")],
              [{"row": said[0], "c1": n11, "c0": n10}, {"row": "Not", "c1": n01, "c0": n00}], [f"{n:,} cases with both. {disc:,} changed."])
    res.table("Test", [col("chi", "Chi-square (continuity corrected)"), col("p", "p", "p"), col("exact", "Exact p", "p")], [{"chi": chi, "p": p_chi, "exact": p_exact}], ["Read the exact p when fewer than about 25 cases changed."])
    pa, pb = 100 * Y[:, 0].mean(), 100 * Y[:, 1].mean()
    p = p_exact if disc < 25 else p_chi
    res.plain(f"Of the {fmt_n(n)} cases, {fmt_n(n01)} changed to “{said[1]}” and {fmt_n(n10)} changed away from it, so the share went from {pa:.0f}% to {pb:.0f}%. {chance(p, 'change')}")
    res.sentence(f"The share went from {pa:.1f}% ({ctx.short(a, 40)}) to {pb:.1f}% ({ctx.short(b, 40)}), a change that was {'significant' if significant(p) else 'not significant'}, McNemar {'exact ' if disc < 25 else f'χ²(1) = {fmt_num(chi)}, '}{fmt_p(p)}.")
    if o["chart"]:
        same = said[0] == said[1]
        res.chart(told(bar_chart(f"% “{said[1]}” on each occasion" if same else "The two shares", [ctx.short(a, 40) + ("" if same else f": {said[0]}"), ctx.short(b, 40) + ("" if same else f": {said[1]}")],
                                 [{"name": f"% “{said[1]}”" if same else "%", "values": [pa, pb]}], y_label="% of cases", suffix="%"),
                       headline=(f"The share {'rose' if pb > pa else 'fell'} from {pa:.0f}% to {pb:.0f}%" if significant(p) else f"No clear change in the share, from {pa:.0f}% to {pb:.0f}%"),
                       description=f"Two bars for the same {fmt_n(n)} cases: {pa:.1f}% were “{said[0]}” on {ctx.short(a, 40)} and {pb:.1f}% were “{said[1]}” on {ctx.short(b, 40)}. "
                                   f"{fmt_n(n01)} changed to it and {fmt_n(n10)} changed away from it.",
                       n=n))
    res.code = ctx.code_intro([a, b]) + f"from statsmodels.stats.contingency_tables import mcnemar\nd = df[[{a!r}, {b!r}]].dropna()\nprint(mcnemar(pd.crosstab(d[{a!r}], d[{b!r}]), exact=False, correction=True))\n"
    return res
