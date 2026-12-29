"""Relate: correlations between measures, with and without allowing for others."""

from __future__ import annotations

import itertools
import math
import re

import numpy as np
import pandas as pd
from scipy import stats

from .. import survey
from ..datasets import Problem, is_a_place
from ..models import must_leave_some, must_vary
from ..results import ENOUGH, Result, as_said, chance, col, fmt_n, fmt_num, fmt_p, fit_band, heat_chart, in_a_line, resting, scatter_chart, significant, size_word, told
from . import WEIGHT_COL as W, Opt, Slot, procedure

R_CUTS = (0.1, 0.3, 0.5)
NAMES = {"pearson": "Pearson's r", "spearman": "Spearman's rho", "kendall": "Kendall's tau-b"}
SYMBOL = {"pearson": "r", "spearman": "rho", "kendall": "tau-b"}


def weighted_r(x, y, w) -> tuple[float, float]:
    """The weighted Pearson correlation and its standard error by
    linearisation (the delta method on the weighted means of x, y, xy, x
    squared and y squared, as survey::svycontrast gives)."""
    weights, w = w, np.asarray(w, dtype="float64")
    sw = np.sum(w)
    mx, my = np.sum(w * x) / sw, np.sum(w * y) / sw
    sx, sy = math.sqrt(np.sum(w * (x - mx) ** 2) / sw), math.sqrt(np.sum(w * (y - my) ** 2) / sw)
    zx, zy = (x - mx) / sx, (y - my) / sy
    r = float(np.sum(w * zx * zy) / sw)
    u = zx * zy - r / 2 * (zx ** 2 + zy ** 2)
    se = math.sqrt(max(survey.total_cov((w * u)[:, None], weights)[0, 0], 0.0)) / sw
    return r, float(se)


def one_r(x, y, method: str, w=None) -> dict:
    """One correlation with its p value and, for Pearson, a 95% interval."""
    n = len(x)
    if n < 3 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return {"r": None, "p": None, "n": n}
    if method == "pearson" and w is not None:
        r, se = weighted_r(x, y, w)
        dof = survey.design_df(w) - 1                 # n - 2 for independently sampled cases
        p = float(2 * stats.t.sf(abs(r / se), dof)) if se > 0 and dof >= 1 else None
        return {"r": r, "p": p, "n": n, "se": se}
    if method == "pearson":
        res = stats.pearsonr(x, y)
        ci = res.confidence_interval(0.95)
        return {"r": float(res.statistic), "p": float(res.pvalue), "n": n, "lo": float(ci.low), "hi": float(ci.high)}
    if method == "spearman":
        res = stats.spearmanr(x, y)
        return {"r": float(res.statistic), "p": float(res.pvalue), "n": n}
    res = stats.kendalltau(x, y)
    return {"r": float(res.statistic), "p": float(res.pvalue), "n": n}


def strength(r: float) -> str:
    return size_word(r, R_CUTS, ("negligible", "weak", "moderate", "strong"))


def _higher(way: str, what: str) -> str:
    """a higher Price, but higher Points, lower Sales per visit and lower Cakes left."""
    head = re.split(r"[_ ](?:(?:per|in|of|at|on|for|from|by|a|an|the|each)[_ ]|(?:left|remaining|sold|spare|lost|used|eaten|seen|found|taken|missing|worked|attended)$)", what, maxsplit=1)[0]
    many = re.search(r"[a-z]{3}s$", head) and not re.search(r"(?:ss|us|is|diabetes|series|news)$", head, re.I)
    return f"{way} {what}" if many else f"a {way} {what}"


def together(ctx, a, b, r: float) -> str:
    """How two measures move together, in everyday words (#275)."""
    one, other = (as_said(ctx.short(v))[0] for v in (a, b))
    if abs(r) < 0.1:
        return f"{one} and {other} barely move together: as one goes up, the other shows little or no tendency to rise or fall."
    way = "higher" if r > 0 else "lower"
    first, second = (is_a_place(ctx.var(v)) for v in (a, b))           # 1st is the lowest number and the best
    who = f"Cases further down by {one}" if first else f"Cases with {_higher('higher', one)}"
    did = f"be {'further down' if r > 0 else 'nearer the top'} by {other}" if second else f"have {_higher(way, other)}"
    return (f"{who} tended to {did}: a {strength(r)} link, "
            f"{fmt_num(r)} on a scale where 0 is none and {'1' if r > 0 else '-1'} is a perfect line.")


def plain_pair(ctx, a, b, c) -> str:
    """Basic's first sentence for two measures (#275)."""
    return f"{together(ctx, a, b, c['r'])} {chance(c['p'], 'link')}"


def describe_pair(ctx, a, b, c, method) -> str:
    sym = SYMBOL[method]
    if c["r"] is None:
        return f"The correlation between {ctx.short(a)} and {ctx.short(b)} could not be worked out."
    stat = f"{sym}({c['n'] - 2}) = {fmt_num(c['r'])}" if method == "pearson" else f"{sym} = {fmt_num(c['r'])}, N = {c['n']:,}"
    if significant(c["p"]):
        way = "higher" if c["r"] > 0 else "lower"
        return f"{ctx.short(a)} and {ctx.short(b)} were {strength(c['r']).replace('ible', 'ib')}ly {'positively' if c['r'] > 0 else 'negatively'} related, {stat}, {fmt_p(c['p'])}: cases higher on one tended to be {way} on the other."
    return f"There was no significant relationship between {ctx.short(a)} and {ctx.short(b)}, {stat}, {fmt_p(c['p'])}."


@procedure(
    "correlations", "relate", "Correlations", "Do two or more measures go up and down together?",
    slots=[Slot("vars", "Measures", measures=("scale", "ordinal"), min=2, max=40)],
    options=[Opt("method", "Coefficient", "select", "pearson", (("pearson", "Pearson (straight-line, scale measures)"), ("spearman", "Spearman (ranks; ordinal or skewed)"), ("kendall", "Kendall's tau-b (ranks, many ties)"))),
             Opt("missing", "Cases with something missing", "select", "pairwise", (("pairwise", "Use every pair that has both values"), ("listwise", "Use only cases with every variable"))),
             Opt("chart", "Chart", "check", True),
             Opt("pairs", "Scatterplot matrix of three to six variables", "check", False, hint="Every pair of variables as a small scatter plot, for cases with every value (a random 600 in a larger file), to see the shapes behind the coefficients."),
             Opt("circles", "Draw three or more as a matrix of circles", "check", False, hint="Each pair above the diagonal is a circle, its area the size of the coefficient and its colour the sign; the figures sit below the diagonal.")],
    about="A matrix of correlations with p values and the number of cases behind each. With a weight on, Pearson's r is weighted and its p value allows for the weighting; the rank coefficients are not weighted.",
)
def correlations(ctx, slots, o):
    names = slots["vars"]
    method = o["method"]
    res = Result("Correlations")
    df = ctx.frame(names, drop=o["missing"] == "listwise", numeric=names)
    weighted = ctx.weighted and method == "pearson"
    if ctx.weighted and not weighted:
        res.notice(f"{NAMES[method]} has no weighted form, so the weight ({ctx.weight}) was not used here.", "warn")
    cells = {}
    for a, b in itertools.combinations(names, 2):
        part = df[[a, b, W]].dropna()
        c = one_r(part[a].to_numpy(dtype="float64"), part[b].to_numpy(dtype="float64"), method, ctx.w(part) if weighted else None)
        cells[(a, b)] = cells[(b, a)] = c
    flat = [n for n in names if not df[n].nunique() > 1]
    if flat:
        res.notice(f"{', '.join(ctx.short(n, 40) for n in flat)} {'is' if len(flat) == 1 else 'are'} the same for every case, so {'it has' if len(flat) == 1 else 'they have'} no correlation with anything.", "warn")
    labels = {n: ctx.short(n, 30 if len(names) > 3 else 60) for n in names}       # a matrix of two or three has room for a whole question
    rows = []
    for a in names:
        for stat, key, fmt in ((NAMES[method], "r", "num3"), ("p (two-sided)", "p", "p"), ("N", "n", "int")):
            row = {"variable": labels[a], "stat": stat, "_format": fmt}
            for b in names:
                row[b] = (1.0 if key == "r" else None if key == "p" else int(df[a].notna().sum())) if a == b else cells[(a, b)][key]
            rows.append(row)
    notes = ["Weighted by " + ctx.weight_words() + "; each p value comes from a standard error for r that allows for the weighting." if weighted else "", "Pairs use every case with both values, so N can differ between cells." if o["missing"] == "pairwise" else f"{len(df):,} cases with every variable."]
    res.table(NAMES[method] if len(names) > 2 else f"{NAMES[method]}: {labels[names[0]]} and {labels[names[1]]}",
              [col("variable", "", "text", merge=True), col("stat", "", "text")] + [col(b, labels[b], "num") for b in names], rows, notes)
    if len(names) == 2:
        a, b = names
        c = cells[(a, b)]
        if method == "pearson" and not weighted and c.get("lo") is not None:
            res.table("Confidence interval", [col("r", "r", "num3"), col("lo", "95% CI from", "num3"), col("hi", "to", "num3"), col("r2", "R squared", "num3")], [{"r": c["r"], "lo": c["lo"], "hi": c["hi"], "r2": c["r"] ** 2}], ["R squared is the share of the variation in one that goes with the other."])
        if c["r"] is not None:
            res.plain(plain_pair(ctx, a, b, c))
        res.sentence(describe_pair(ctx, a, b, c, method))
        if o["chart"]:
            part = df[[a, b]].dropna()
            x, y = part[a].to_numpy(dtype="float64"), part[b].to_numpy(dtype="float64")
            line = band = None
            if method == "pearson" and len(x) > 2 and np.ptp(x) > 0:
                fb = fit_band(x, y)
                line = [{"name": "Line of best fit", "points": [[p_[0], p_[1]] for p_ in fb["points"][::len(fb["points"]) - 1]]}]
                # The band is the ordinary least-squares one; with a weight on, the cases are a design, not a sample of points, so none is drawn.
                if not weighted:
                    band = {"name": "95% confidence band for the line", "points": [[p_[0], p_[2], p_[3]] for p_ in fb["points"]]}
            related = c.get("p") is not None and significant(c["p"]) and c.get("r") is not None
            res.chart(told(scatter_chart(f"{labels[b]} against {labels[a]}", x, y, x_label=ctx.short(a), y_label=ctx.short(b), lines=line, band=band),
                           headline=(f"{as_said(ctx.short(b))[0]} tended to {'rise' if c['r'] > 0 else 'fall'} as {as_said(ctx.short(a))[0]} rose" if related
                                     else f"No clear relationship between {ctx.short(a)} and {ctx.short(b)}"),
                           description=f"A scatter plot of {ctx.short(b)} against {ctx.short(a)} for {fmt_n(len(x))} cases"
                                       + (", with a line of best fit and its 95% confidence band" if band else ", with a line of best fit" if line else "") + (f": {SYMBOL[method]} = {fmt_num(c['r'])}, {fmt_p(c['p'])}." if c.get("r") is not None else "."),
                           n=len(x)))
    else:
        found = sorted(((c["r"], a, b, c) for (a, b), c in cells.items() if names.index(a) < names.index(b) and c["r"] is not None), key=lambda t: -abs(t[0]))
        sig = [t for t in found if significant(t[3]["p"])]
        if found:
            top = found[0]
            one = len(found) == 1
            shaky = (resting.get() or {}).get("worth", ENOUGH) < ENOUGH
            how_many = f"All {len(found)}" if len(sig) == len(found) > 2 else "Both" if len(sig) == len(found) else f"{len(sig) or 'None'} of the {len(found)}"
            # One pair in twenty passes a test at 5% when nothing is related at all, so among many pairs a few always do.
            beyond = len(found) < 30 or len(sig) > len(found) / 15 or (sig and top[3]["p"] < 0.05 / len(found))
            by_luck = f" With so many pairs, about {len(found) / 20:.0f} would do so if nothing were related." if len(found) >= 30 and sig else ""
            res.plain(f"{'The link' if one else f'The closest link of the {len(found)} pairs'} is between {ctx.short(top[1], 40)} and {ctx.short(top[2], 40)}: cases higher on one tended to be "
                      f"{'higher' if top[0] > 0 else 'lower'} on the other ({fmt_num(top[0])}, where 0 is no link). "
                      + (chance(top[3]["p"], "link") if one or shaky else f"{how_many} links {'is' if len(sig) == 1 else 'are'} larger than chance would easily give." + by_luck))
            res.sentence((f"The pair was {'' if sig else 'not '}significantly related: " if one else f"{how_many} pairs {'was' if len(sig) == 1 else 'were'} significantly related (p < .05). The strongest was between ")
                         + f"{ctx.short(top[1], 40)} and {ctx.short(top[2], 40)} ({SYMBOL[method]} = {fmt_num(top[0])}, {fmt_p(top[3]['p'])}), a {strength(top[0])} {'positive' if top[0] > 0 else 'negative'} relationship.")
        if o["chart"]:
            res.chart(told(heat_chart(NAMES[method], [labels[n] for n in names], [labels[n] for n in names], [[1.0 if a == b else cells[(a, b)]["r"] for b in names] for a in names])
                           | ({"marks": "circles"} if o["circles"] else {}),
                           headline=(f"{ctx.short(sig[0][1], 40)} and {ctx.short(sig[0][2], 40)} were the most closely related" if sig and beyond else f"No pair of the {len(names)} variables was clearly related"),
                           description=f"A grid of the {SYMBOL[method]} between each pair of {len(names)} variables, from −1 to 1. "
                                       + (f"{len(sig)} of the {len(found)} pairs were significantly related; the strongest, between {ctx.short(found[0][1], 40)} and {ctx.short(found[0][2], 40)}, was {fmt_num(found[0][0])}." if found else ""),
                           n=len(df) if o["missing"] != "pairwise" else None))
    if o["pairs"] and 3 <= len(names) <= 6:
        whole = df[names].dropna()
        pick = whole if len(whole) <= 600 else whole.sample(600, random_state=1)
        res.chart(told({"kind": "splom", "title": f"Scatterplot matrix of {len(names)} variables", "variables": [labels[n] for n in names],
                        "rows": pick.to_numpy(dtype="float64").tolist(), "r": [[1.0 if a == b else cells[(a, b)]["r"] for b in names] for a in names], "symbol": SYMBOL[method],
                        **({"note": f"A random 600 of {len(whole):,} cases with every value are drawn."} if len(whole) > 600 else {})},
                       headline=f"Every pair of the {len(names)} variables, case by case",
                       description=f"A scatter plot for each pair of {', '.join(labels[n] for n in names)}, for {fmt_n(len(whole))} cases with every value, with each pair's {SYMBOL[method]} written in its panel.",
                       n=len(whole)))
    fn = {"pearson": "pearson", "spearman": "spearman", "kendall": "kendall"}[method]
    res.code = ctx.code_intro(names) + (f"df = df[{names!r}].dropna()\n" if o["missing"] == "listwise" else "") + f"print(df[{names!r}].corr(method={fn!r}))\nfrom scipy import stats\npair = df[[{names[0]!r}, {names[1]!r}]].dropna()\nprint(stats.{'pearsonr' if method == 'pearson' else 'spearmanr' if method == 'spearman' else 'kendalltau'}(pair[{names[0]!r}], pair[{names[1]!r}]))\n"
    return res


@procedure(
    "partial_correlation", "relate", "Partial correlations", "Do two measures still go together once you allow for something else?",
    slots=[Slot("vars", "Measures", measures=("scale", "ordinal"), min=2, max=20), Slot("controls", "Allowing for", measures=("scale", "ordinal"), max=10)],
    options=[Opt("zero", "Also show the plain correlations", "check", True),
             Opt("chart", "Chart: a scatter plot for two measures, a grid of the correlations for more", "check", True)],
    weights="ignored",
    about="The correlation between each pair of measures with the control variables' straight-line influence removed from both.",
)
def partial_correlation(ctx, slots, o):
    names, controls = slots["vars"], slots["controls"]
    if set(names) & set(controls):
        raise Problem("A variable cannot be both a measure and something allowed for.")
    res = Result("Partial correlations")
    df = ctx.frame(names + controls, numeric=names + controls)
    n = len(df)
    k = len(controls)
    if n < k + 4:
        raise Problem("There are too few complete cases for this many control variables.")
    must_vary(ctx, df, names)
    Z = np.column_stack([np.ones(n), df[controls].to_numpy(dtype="float64")])
    resid = {}
    for v in names:
        y = df[v].to_numpy(dtype="float64")
        beta, *_ = np.linalg.lstsq(Z, y, rcond=None)
        resid[v] = y - Z @ beta
        must_leave_some(ctx, v, y, resid[v])
    dfree = n - 2 - k
    cells, plain = {}, {}
    for a, b in itertools.combinations(names, 2):
        ra, rb = resid[a], resid[b]
        den = math.sqrt(float(ra @ ra) * float(rb @ rb))
        r = float(ra @ rb) / den if den > 0 else float("nan")
        t = r * math.sqrt(dfree / (1 - r * r)) if abs(r) < 1 else float("inf")
        cells[(a, b)] = cells[(b, a)] = {"r": r, "p": float(2 * stats.t.sf(abs(t), dfree)), "df": dfree}
        pr = stats.pearsonr(df[a].to_numpy(dtype="float64"), df[b].to_numpy(dtype="float64"))
        plain[(a, b)] = plain[(b, a)] = {"r": float(pr.statistic), "p": float(pr.pvalue), "df": n - 2}
    labels = {v: ctx.short(v, 30) for v in names}
    ctl = ", ".join(ctx.short(c, 30) for c in controls)

    def matrix(title, source, note):
        rows = []
        for a in names:
            for stat, key, fmt in (("Correlation", "r", "num3"), ("p (two-sided)", "p", "p"), ("df", "df", "int")):
                rows.append({"variable": labels[a], "stat": stat, "_format": fmt, **{b: (1.0 if key == "r" else None) if a == b else source[(a, b)][key] for b in names}})
        res.table(title, [col("variable", "", "text", merge=True), col("stat", "", "text")] + [col(b, labels[b], "num") for b in names], rows, [note])

    matrix(f"Partial correlations, allowing for {ctl}", cells, f"{n:,} cases with every variable.")
    if o["zero"]:
        matrix("Plain correlations (nothing allowed for)", plain, "Pearson's r on the same cases.")
    for a, b in res.each(itertools.combinations(names[:4], 2), lambda pair: " and ".join(ctx.short(n) for n in pair)):
        c, z = cells[(a, b)], plain[(a, b)]
        change = "about the same as" if abs(abs(c["r"]) - abs(z["r"])) < 0.05 else "weaker than" if abs(c["r"]) < abs(z["r"]) else "stronger than"
        found = plain_pair(ctx, a, b, c)
        res.plain(f"Among cases alike on {in_a_line(ctx.short(x, 30) for x in controls)}, {'c' + found[1:] if found.startswith('Cases ') else found}")
        res.sentence(f"Allowing for {ctl}, {ctx.short(a, 40)} and {ctx.short(b, 40)} were {'significantly' if significant(c['p']) else 'not significantly'} related, partial r({dfree}) = {fmt_num(c['r'])}, {fmt_p(c['p'])}; "
                     f"that is {change} the plain correlation (r = {fmt_num(z['r'])}).")
    if o["chart"] and len(names) == 2:
        a, b = names
        short = [ctx.short(v, 30) for v in controls]
        told_by = short[0] + " predicts" if k == 1 else ", ".join(short[:-1]) + f" and {short[-1]} predict"
        c, z = cells[(a, b)], plain[(a, b)]
        line = fit_band(resid[a], resid[b])
        res.chart(told(scatter_chart(f"{labels[b]} against {labels[a]}, allowing for {ctl}", resid[a], resid[b], x_label=f"{ctx.short(a)}, less what {told_by}", y_label=f"{ctx.short(b)}, less what {told_by}",
                                     lines=[{"name": "Line of best fit", "points": [p_[:2] for p_ in (line["points"][0], line["points"][-1])]}] if line else None),
                       headline=(f"{as_said(ctx.short(b))[0]} tended to {'rise' if c['r'] > 0 else 'fall'} as {as_said(ctx.short(a))[0]} rose, allowing for {ctl}" if significant(c["p"])
                                 else f"No clear relationship between {ctx.short(a)} and {ctx.short(b)}, allowing for {ctl}"),
                       description=f"A scatter plot of what is left of {ctx.short(b)} against what is left of {ctx.short(a)} for {fmt_n(n)} cases, once the part {told_by} is taken from each, with a line of best fit. "
                                   f"Their correlation is the partial one, {fmt_num(c['r'])} ({fmt_p(c['p'])}); before, it was {fmt_num(z['r'])}.",
                       n=n))
    elif o["chart"]:
        found = sorted(((cells[pair]["r"], *pair, cells[pair]["p"]) for pair in itertools.combinations(names, 2) if cells[pair]["r"] == cells[pair]["r"]), key=lambda t: -abs(t[0]))
        sig = [t for t in found if significant(t[3])]
        res.chart(told(heat_chart(f"Partial correlations, allowing for {ctl}", [labels[v] for v in names], [labels[v] for v in names], [[1.0 if a == b else cells[(a, b)]["r"] for b in names] for a in names]) | {"marks": "circles"},
                       headline=(f"{ctx.short(sig[0][1], 40)} and {ctx.short(sig[0][2], 40)} were the most closely related, allowing for {ctl}" if sig else f"No pair was clearly related, allowing for {ctl}"),
                       description=f"A grid of the partial correlation between each pair of {len(names)} measures, from −1 to 1, allowing for {ctl}. "
                                   + (f"{len(sig)} of the {len(found)} pairs were significantly related; the strongest, between {ctx.short(found[0][1], 40)} and {ctx.short(found[0][2], 40)}, was {fmt_num(found[0][0])}." if found else ""),
                       n=n))
    res.code = ctx.code_intro(names + controls) + (f"import statsmodels.api as sm\nd = df[{names + controls!r}].dropna()\nZ = sm.add_constant(d[{controls!r}])\n"
                                                    f"ra = sm.OLS(d[{names[0]!r}], Z).fit().resid\nrb = sm.OLS(d[{names[1]!r}], Z).fit().resid\nprint(np.corrcoef(ra, rb)[0, 1])\n")
    return res
