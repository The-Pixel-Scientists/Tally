# SPDX-License-Identifier: Apache-2.0
"""Bayesian tests: how strong the evidence is, for a difference and for none.

Each test compares two accounts of the data (there is a difference, there
is none) by its Bayes factor: how many times as likely the data are under
one as under the other. The sums are in ../bayes.py; the priors are those of
R's BayesFactor package, which the figures are checked against."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
from scipy import stats

from .. import bayes
from ..datasets import Problem
from ..models import made_of_the_rest, the_repeat
from ..ratings import side_by_side
from ..results import all_said, Result, as_named, a_step, bar_chart, col, dot_chart, fmt_effect, fmt_n, fmt_num, format_value, higher_or_lower, in_step, line_chart, of_which, rare_chart, yes_chart, rare_gap, rare_in_words, told
from . import Opt, Slot, plain_code, procedure
from .compare import without_ones
from .describe import small_base_notice, the_yes
from .relate import together

CAT = ("nominal", "ordinal")
MEASURE = ("scale", "ordinal")
ANY = {"measures": ("nominal", "ordinal", "scale"), "types": ("number", "text")}

WIDTHS = {"medium": "Medium", "wide": "Wide", "ultrawide": "Very wide"}
MEAN_WIDTHS = {"medium": math.sqrt(0.5), "wide": 1.0, "ultrawide": math.sqrt(2)}
GROUP_WIDTHS = {"medium": 0.5, "wide": math.sqrt(0.5), "ultrawide": 1.0}
R_WIDTHS = {"medium": 1 / 3, "wide": 1 / math.sqrt(3), "ultrawide": 1.0}
SHARE_WIDTHS = {"medium": 0.5, "wide": math.sqrt(0.5), "ultrawide": 1.0}
SLOPE_WIDTHS = {"medium": math.sqrt(2) / 4, "wide": 0.5, "ultrawide": math.sqrt(2) / 2}

PRIOR = Opt("prior", "Sizes expected beforehand (the prior)", "select", "medium", (("medium", "Medium (the usual choice)"), ("wide", "Wide"), ("ultrawide", "Very wide")),
            hint="How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.")
ROBUST = Opt("robust", "Show how the answer changes with the prior", "check", True)
CHART = Opt("chart", "Chart of what was expected before the data and what is likely after", "check", True)


def either_way(res, o) -> None:
    """The sketches work out the Bayes factor for a difference either way."""
    if o["side"] != "either":
        res.unsaid.append("the direction looked for (they weigh a difference either way)")


def sides(either: str, higher: str, lower: str) -> Opt:
    return Opt("side", "What to look for", "select", "either", (("either", either), ("higher", higher), ("lower", lower)),
               hint="Choose a direction only if you expected it before seeing the data.")


# ---------------------------------------------------------------- the words

LIMIT = 690.0           # past this a Bayes factor is more than a number can hold


def factor(log_bf: float):
    """A Bayes factor for a table: a number, or words where none can hold it."""
    return "over 1e+300" if log_bf > LIMIT else "under 1e-300" if log_bf < -LIMIT else math.exp(log_bf)


def strength(log_bf: float) -> str:
    """The usual words for a Bayes factor of 1 or more (Jeffreys; Lee and Wagenmakers 2013)."""
    for cut, word in ((3, "weak"), (10, "moderate"), (30, "strong"), (100, "very strong")):
        if log_bf < math.log(cut):
            return word
    return "extreme"


def reading(log_bf: float) -> str:
    if abs(log_bf) < math.log(3):
        return "Too weak to tell"
    return f"{strength(abs(log_bf)).capitalize()}, {'for it' if log_bf > 0 else 'against it'}"


def times(log_bf: float) -> str:
    """How many times as likely, for a sentence."""
    if log_bf >= math.log(1e6):
        return "over a million times"
    v = math.exp(log_bf)
    return f"{v:,.0f} times" if v >= 100 else f"{v:.1f} times"


def verdict(log_bf: float, claim: str, against: str, if_so: str, if_not: str) -> str:
    """The evidence in a sentence. claim and against finish "evidence ...";
    if_so and if_not finish "these data are 5 times as likely if ..."."""
    size = abs(log_bf)
    if size < math.log(3):
        about = "about as likely either way" if size < math.log(1.1) else f"only {times(size)} as likely if {if_so if log_bf > 0 else if_not} as if {if_not if log_bf > 0 else if_so}"
        return f"There is too little evidence to say {claim.replace('that ', 'whether ', 1)}: these data are {about}."
    word = strength(size)
    return (f"There is {word} evidence {claim if log_bf > 0 else against}: "
            f"these data are {times(size)} as likely if {if_so if log_bf > 0 else if_not} as if {if_not if log_bf > 0 else if_so}.")


def weighed(log_bf: float, claim: str, against: str) -> str:
    """The same in everyday words, for Basic's first sentence (#275): what the
    figures before it are evidence of, without the odds."""
    if abs(log_bf) < math.log(3):
        return f"That is too little evidence to say {claim.replace('that ', 'whether ', 1)}."
    word = strength(abs(log_bf)).replace("extreme", "extremely strong")
    return f"That is {word} evidence {claim if log_bf > 0 else against}."


HYPOTHESES = [col("what", "Claim", "text"), col("reading", "Evidence", "text"), col("bf10", "For it (BF10)", "bf"), col("bf01", "Against it (BF01)", "bf"), col("chance", "Chance it is right", "pct")]
SCALE_NOTE = "A Bayes factor (BF10) of 10 means the data are 10 times as likely if the claim is right. The chance it is right starts from an even one before the data. By the usual reading, 1 to 3 is too weak to tell, 3 to 10 is moderate, 10 to 30 strong, 30 to 100 very strong and over 100 extreme."
INTERVAL_NOTE = "The interval is a credible one: if there is a difference, there is a 95% chance that it lies in it, given the data and the prior."
CREDIBLE = "The interval is a credible one: there is a 95% chance that the true figure lies in it, given the data and the prior."


def hypothesis(what: str, log_bf: float) -> dict:
    return {"what": what, "bf10": factor(log_bf), "bf01": factor(-log_bf), "chance": 100 / (1 + math.exp(-max(min(log_bf, 700.0), -700.0))), "reading": reading(log_bf)}


def prior_table(res, o, widths: dict, log_bf, what: str) -> None:
    """The same Bayes factor under each prior, and whether they agree."""
    if not o["robust"]:
        return
    rows, values = [], []
    for key, width in widths.items():
        v = log_bf(width)
        values.append(v)
        rows.append({"prior": WIDTHS[key] + (" (used here)" if key == o["prior"] else ""), "width": width, "bf10": factor(v), "reading": reading(v)})
    res.table("Does the prior matter?", [col("prior", "Prior", "text"), col("width", "Width"), col("bf10", f"Bayes factor for {what} (BF10)", "bf"), col("reading", "Evidence", "text")], rows, [agree(values)])


def agree(values: list[float]) -> str:
    kinds = {0 if abs(v) < math.log(3) else 1 if v > 0 else -1 for v in values}
    if len(kinds) == 1:
        return "All of these priors point the same way."
    return "The answer changes with the prior, so the data alone do not settle it."


def before_after(title, x_label, lo, hi, prior, after, fine, tested=0.0) -> dict:
    """What was expected before the data, and what is likely after them.
    fine: the range the second falls in, drawn in finer steps."""
    xs = np.unique(np.concatenate([np.linspace(lo, hi, 121), np.linspace(max(fine[0], lo), min(fine[1], hi), 81), [tested]]))
    chart = line_chart(title, [float(x) for x in xs], [{"name": "After the data", "values": [float(v) for v in after(xs)]}, {"name": "Before the data (the prior)", "values": [float(v) for v in prior(xs)], "dashed": True}],
                       x_label=x_label, y_label="How likely (density)", numeric_x=True, y_min=0)
    return chart


def way(v: float, more: str = "higher", less: str = "lower", d: int = 2, suffix: str = "", fig=None) -> str:
    """A difference in words: 1.40 higher. fig: what writes a figure (in_step), in place of d decimal places."""
    return f"{fig(abs(v)) if fig else fmt_num(abs(v), d)}{suffix} {more if v > 0 else less}"


def between(lo: float, hi: float, more: str = "higher", less: str = "lower", d: int = 2, suffix: str = "", fig=None) -> str:
    """An interval for a difference in words: between 1.40 and 4.07 lower."""
    fig = fig or (lambda v: fmt_num(v, d))
    if (lo > 0) == (hi > 0):
        a, b = sorted((abs(lo), abs(hi)))
        return f"between {fig(a)}{suffix} and {fig(b)}{suffix} {more if hi > 0 else less}"
    return f"between {way(lo, more, less, d, suffix, fig)} and {way(hi, more, less, d, suffix, fig)}"


def spread(x) -> dict:
    x = np.asarray(x, dtype="float64")
    sd = float(x.std(ddof=1))
    return {"n": len(x), "mean": float(x.mean()), "sd": sd, "se": sd / math.sqrt(len(x))}


# ---------------------------------------------------------------- t-tests

GROUP_COLS = [col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error")]
ESTIMATE_COLS = [col("what", "", "text"), col("mid", "Estimate"), col("lo", "95% interval from"), col("hi", "to")]
ESTIMATE_NOTE = "The estimate is the middle (median) of what is likely after the data. The prior draws it a little towards no difference, so it can be smaller than the difference between the plain averages."


def one_difference(res, o, make, words: dict, plus: float = 0.0) -> None:
    """The tables, sentence and chart the three t-tests share. make: the
    model for a prior's width. words: how this test says each part."""
    m = make(MEAN_WIDTHS[o["prior"]])
    logs = {"either": m.log_bf, "higher": m.one_way(True), "lower": m.one_way(False)}
    side = o["side"]
    res.table(f"{words['title']}: evidence", HYPOTHESES, [hypothesis(words[k]["row"], logs[k]) for k in ("either", "higher", "lower")],
              [f"Each is set against {words['none']}. " + SCALE_NOTE])
    raw, std = m.about(1.0, plus=plus), m.about(1.0).standardised()
    a, d = raw.quantiles(), std.quantiles()
    gap = [v - plus for v in a]
    rows = ([{"what": words["mean"], "mid": a[1], "lo": a[0], "hi": a[2]}] if words.get("mean") else []) + [
        {"what": words["gap"], "mid": gap[1], "lo": gap[0], "hi": gap[2]},
        {"what": "Difference in standard deviations", "mid": d[1], "lo": d[0], "hi": d[2]}]
    res.table(f"{words['title']}: size of the difference", ESTIMATE_COLS, rows, [INTERVAL_NOTE, ESTIMATE_NOTE] + (["The intervals leave the direction open, whichever you looked for."] if side != "either" else []))
    v, fig = logs[side], in_step([gap[2] - gap[0]])
    res.plain(f"{words['plain']} {weighed(v, words[side]['claim'], words[side]['against'])}")
    res.sentence(verdict(v, words[side]["claim"], words[side]["against"], words[side]["if"], words["if_none"]) + f" {words['found']} "
                 + (f"There is a 95% chance that the true difference is {between(gap[0], gap[2], fig=fig)}." if v >= math.log(3) else f"If there is a difference, there is a 95% chance that it is {between(gap[0], gap[2], fig=fig)}."))
    other = {"higher": "lower", "lower": "higher"}.get(side)
    if other and logs[other] >= math.log(3):
        res.notice(f"The data point the other way: there is {strength(logs[other])} evidence {words[other]['claim']}.", "warn")
    prior_table(res, o, MEAN_WIDTHS, lambda w: (lambda k: k.log_bf if side == "either" else k.one_way(side == "higher"))(make(w)), words[side]["short"])
    if o["chart"]:
        edge = std.quantiles((0.0002, 0.9998))
        lo, hi = min(edge[0], -0.25), max(edge[1], 0.25)
        width = MEAN_WIDTHS[o["prior"]]
        res.chart(told(before_after(f"{words['title']}: before and after the data", "Difference in standard deviations", lo, hi, lambda xs: stats.cauchy.pdf(xs, 0, width), std.density, edge),
                       headline=words["headline"](logs["either"]),
                       description=(f"Two curves over the possible sizes of the difference, in standard deviations. The dashed one is the prior, centred on no difference. After the data the likely sizes centre on {fmt_num(d[1])}, "
                                    f"with a 95% credible interval from {fmt_num(d[0])} to {fmt_num(d[2])}."), n=words["n"]))


def headline(yes: str, no: str, unsure: str):
    return lambda v: unsure if abs(v) < math.log(3) else yes if v > 0 else no


@procedure(
    "bayes_ttest_one", "bayes", "Bayesian one-sample t-test", "How strong is the evidence that an average differs from a value you name, or that it does not?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None)],
    options=[Opt("value", "Compare with", "number", 0.0, hint="The value the mean is tested against"), sides("A difference either way", "An average above the value", "An average below the value"), PRIOR, ROBUST, CHART],
    weights="ignored",
    about="The Bayesian form of the one-sample t-test. Unlike a p value, its Bayes factor can show evidence for no difference as well as for one.",
)
def bayes_ttest_one(ctx, slots, o):
    res = Result("Bayesian one-sample t-test")
    mu = o["value"]
    for name in res.each(slots["vars"], ctx.short):
        x = ctx.frame([name], numeric=[name])[name].to_numpy(dtype="float64")
        if len(x) < 2 or np.ptp(x) == 0:
            res.notice(f"{ctx.short(name)} needs at least two cases that differ.", "warn")
            continue
        s, label = spread(x), ctx.short(name)
        fig = in_step([s["sd"]], [s["mean"]])
        res.table(ctx.label(name), [col("variable", "", "text")] + GROUP_COLS, [{"variable": label, **s}])
        one_difference(res, o, lambda w: bayes.one_mean(x, mu, w), {
            "title": label, "none": f"a true average of exactly {as_named(mu)}", "if_none": f"it is {as_named(mu)}", "mean": "Average", "gap": f"Difference from {as_named(mu)}", "n": len(x),
            "either": {"row": f"The average is not {as_named(mu)}", "claim": f"that the average of {label} differs from {as_named(mu)}", "against": f"that the average of {label} is {as_named(mu)}", "if": f"it is not {as_named(mu)}", "short": "a difference"},
            "higher": {"row": f"The average is above {as_named(mu)}", "claim": f"that the average of {label} is above {as_named(mu)}", "against": f"against the average of {label} being above {as_named(mu)}", "if": f"it is above {as_named(mu)}", "short": "an average above it"},
            "lower": {"row": f"The average is below {as_named(mu)}", "claim": f"that the average of {label} is below {as_named(mu)}", "against": f"against the average of {label} being below {as_named(mu)}", "if": f"it is below {as_named(mu)}", "short": "an average below it"},
            "plain": f"On average, {label} was {fig(s['mean'])} across the {fmt_n(len(x))} cases, against the {as_named(mu)} you named.",
            "found": f"The average here is {fig(s['mean'])}" + (f", {way(s['mean'] - mu, fig=fig)} than {as_named(mu)}." if s["mean"] != mu else "."),
            "headline": headline(f"Evidence that the average of {label} is not {as_named(mu)}", f"Evidence that the average of {label} is {as_named(mu)}", f"Too little evidence to say whether the average of {label} is {as_named(mu)}"),
        }, plus=mu)
    n0 = slots["vars"][0]
    either_way(res, o)
    res.code = ctx.code_intro(slots["vars"]) + CODE + f"x = df[{n0!r}].dropna() - {mu!r}\nprint(bf10(x.mean() / x.sem(), len(x), len(x) - 1, {MEAN_WIDTHS[o['prior']]:.6g}))\n"
    return res


CODE = """from scipy import integrate
# The Bayes factor for a difference, from t (Rouder et al. 2009)
def bf10(t, n, df, r):
    def part(g):
        s = 1 + n * g * r ** 2
        return s ** -.5 * ((1 + t ** 2 / (s * df)) / (1 + t ** 2 / df)) ** (-(df + 1) / 2) * (2 * np.pi) ** -.5 * g ** -1.5 * np.exp(-1 / (2 * g))
    return integrate.quad(part, 0, np.inf)[0]
"""


@procedure(
    "bayes_ttest_independent", "bayes", "Bayesian independent-samples t-test", "How strong is the evidence that two groups differ on a measure, or that they do not?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", measures=CAT, types=("number", "text"))],
    options=[Opt("group1", "First group (leave empty if there are only two)", "text", "", levels_of="by"), Opt("group2", "Second group", "text", "", levels_of="by"),
             sides("A difference either way", "The first group higher", "The first group lower"), PRIOR, ROBUST, CHART],
    weights="ignored",
    about="The Bayesian form of the two-group t-test, which takes the two groups to be equally spread. Unlike a p value, its Bayes factor can show evidence for no difference as well as for one.",
)
def bayes_ttest_independent(ctx, slots, o):
    from .compare import two_groups

    res = Result("Bayesian independent-samples t-test")
    by, pair = slots["by"][0], None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        a, b = two_groups(ctx, df, by, o["group1"], o["group2"])
        x1, x2 = (df.loc[df[by] == g, name].to_numpy(dtype="float64") for g in (a, b))
        pair = pair or (plain_code(a), plain_code(b))       # for the code, which shows the first measure
        label, la, lb = ctx.short(name), ctx.vlabel(by, a), ctx.vlabel(by, b)
        if min(len(x1), len(x2)) < 2 or np.ptp(x1) == 0 and np.ptp(x2) == 0:
            res.notice(f"{label}: each group needs at least two cases, and some that differ.", "warn")
            continue
        s1, s2 = spread(x1), spread(x2)
        fig = in_step([s1["sd"], s2["sd"]], [s1["mean"], s2["mean"]])
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text")] + GROUP_COLS, [{"group": la, **s1}, {"group": lb, **s2}])
        gap = s1["mean"] - s2["mean"]
        one_difference(res, o, lambda w: bayes.two_means(x1, x2, w), {
            "title": label, "none": "no true difference between the two groups", "if_none": "they do not differ", "gap": f"“{la}” minus “{lb}”", "n": len(x1) + len(x2),
            "either": {"row": "The two groups differ", "claim": f"that {label} differs between “{la}” and “{lb}”", "against": f"that {label} does not differ between “{la}” and “{lb}”", "if": "the groups differ", "short": "a difference"},
            "higher": {"row": f"“{la}” is higher", "claim": f"that {label} is higher for “{la}” than for “{lb}”", "against": f"against {label} being higher for “{la}” than for “{lb}”", "if": f"“{la}” is higher", "short": f"“{la}” higher"},
            "lower": {"row": f"“{la}” is lower", "claim": f"that {label} is lower for “{la}” than for “{lb}”", "against": f"against {label} being lower for “{la}” than for “{lb}”", "if": f"“{la}” is lower", "short": f"“{la}” lower"},
            "plain": f"On average, {label} was {fig(s1['mean'])} for “{la}” and {fig(s2['mean'])} for “{lb}”.",
            "found": f"The average is {fig(s1['mean'])} for “{la}” and {fig(s2['mean'])} for “{lb}”" + (f", so “{la}” is {way(gap, fig=fig)}." if gap else "."),
            "headline": headline(f"Evidence that {label} differs between “{la}” and “{lb}”", f"Evidence that {label} does not differ between “{la}” and “{lb}”", f"Too little evidence to say whether {label} differs between “{la}” and “{lb}”"),
        })
        big, small = max(s1["sd"], s2["sd"]), min(s1["sd"], s2["sd"])
        if big > 2 * small:
            res.notice(f"The spread of {label} is more than twice as large in one group as in the other, and this test takes them to be alike. Check the answer against Welch's line of the ordinary t-test.", "warn")
    n0 = slots["vars"][0]
    either_way(res, o)
    res.code = ctx.code_intro(slots["vars"] + [by]) + CODE + (f"from scipy import stats\na, b = [df.loc[df[{by!r}] == g, {n0!r}].dropna() for g in {pair!r}]\n"
                                                              f"print(bf10(stats.ttest_ind(a, b).statistic, len(a) * len(b) / (len(a) + len(b)), len(a) + len(b) - 2, {MEAN_WIDTHS[o['prior']]:.6g}))\n")
    return res


@procedure(
    "bayes_ttest_paired", "bayes", "Bayesian paired-samples t-test", "How strong is the evidence that the same people scored differently on two occasions, or that they did not?",
    slots=[Slot("first", "First measure", measures=MEASURE), Slot("second", "Second measure", measures=MEASURE)],
    options=[sides("A difference either way", "The first measure higher", "The first measure lower"), PRIOR, ROBUST, CHART],
    weights="ignored",
    about="The Bayesian form of the paired t-test. Unlike a p value, its Bayes factor can show evidence for no change as well as for one.",
)
def bayes_ttest_paired(ctx, slots, o):
    res = Result("Bayesian paired-samples t-test")
    a, b = slots["first"][0], slots["second"][0]
    if a == b:
        raise Problem("Choose two different variables.")
    df = ctx.frame([a, b], numeric=[a, b])
    x, y = df[a].to_numpy(dtype="float64"), df[b].to_numpy(dtype="float64")
    diff = x - y
    if len(diff) < 2 or np.ptp(diff) == 0:
        raise Problem("This needs at least two cases whose two values differ by different amounts.")
    la, lb = ctx.short(a), ctx.short(b)
    s1, s2, sd = spread(x), spread(y), spread(diff)
    fig = in_step([s1["sd"], s2["sd"]], [s1["mean"], s2["mean"]])
    res.table("Paired statistics", [col("variable", "", "text")] + GROUP_COLS, [{"variable": la, **s1}, {"variable": lb, **s2}, {"variable": "Difference", **sd}])
    up, down = int((diff < 0).sum()), int((diff > 0).sum())
    beside = side_by_side([ctx.short(a), ctx.short(b)])
    (ma, mb), much = all_said([la, lb], fig)
    one_difference(res, o, lambda w: bayes.one_mean(diff, 0.0, w), {
        "title": f"{ctx.short(a, 30)} and {ctx.short(b, 30)}", "none": "no true difference between the two measures", "if_none": "they do not differ", "gap": f"{ctx.short(a, 30)} minus {ctx.short(b, 30)}", "n": len(diff),
        "either": {"row": "The two measures differ", "claim": f"that {la} and {lb} differ", "against": f"that {la} and {lb} do not differ", "if": "they differ", "short": "a difference"},
        "higher": {"row": f"{la} is higher", "claim": f"that {la} is higher than {lb}", "against": f"against {la} being higher than {lb}", "if": f"{la} is higher", "short": "the first higher"},
        "lower": {"row": f"{la} is lower", "claim": f"that {la} is lower than {lb}", "against": f"against {la} being lower than {lb}", "if": f"{la} is lower", "short": "the first lower"},
        "plain": (f"For the same {fmt_n(len(diff))} cases, the average " + (f"was {much(s1['mean'])} for {ma} and {much(s2['mean'])} for {mb}" if beside else f"went from {of_which(much(s1['mean']), ma)} to {of_which(much(s2['mean']), mb)}")
                  + f": {higher_or_lower(la, lb, up, down, len(diff) - up - down, beside)}."),
        "found": f"For the same {fmt_n(len(diff))} cases the average is {fig(s1['mean'])} for {la} and {fig(s2['mean'])} for {lb}" + (f", so {la} is {way(sd['mean'], fig=fig)}." if sd["mean"] else "."),
        "headline": headline(f"Evidence that {la} and {lb} differ", f"Evidence that {la} and {lb} do not differ", f"Too little evidence to say whether {la} and {lb} differ"),
    })
    either_way(res, o)
    res.code = ctx.code_intro([a, b]) + CODE + f"pair = df[[{a!r}, {b!r}]].dropna()\nx = pair[{a!r}] - pair[{b!r}]\nprint(bf10(x.mean() / x.sem(), len(x), len(x) - 1, {MEAN_WIDTHS[o['prior']]:.6g}))\n"
    return res


# ---------------------------------------------------------------- one-way ANOVA

@procedure(
    "bayes_anova", "bayes", "Bayesian one-way ANOVA", "How strong is the evidence that several groups differ on a measure, or that they do not?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", measures=CAT, types=("number", "text"), most=50)],
    options=[Opt("posthoc", "Compare each pair of groups", "check", True), PRIOR, ROBUST, Opt("chart", "Chart of the groups' averages", "check", True)],
    weights="ignored",
    about="The Bayesian form of one-way ANOVA, which takes the groups to be equally spread, with the evidence for each pair of groups.",
)
def bayes_anova(ctx, slots, o):
    res = Result("Bayesian one-way ANOVA")
    by = slots["by"][0]
    left_ones = set()          # the measures that some group had one case of
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        levels = ctx.levels(by, df[by])
        labels, label = ctx.level_labels(by, levels), ctx.short(name)
        groups = [df.loc[df[by] == l, name].to_numpy(dtype="float64") for l in levels]
        k = len(levels)
        if k < 2:
            raise Problem(f"{ctx.short(by)} has only one group among the cases used.")
        if k > 50:
            raise Problem(f"{ctx.short(by)} has {k} groups; a one-way ANOVA here takes up to 50.")
        if any(len(g) < 2 for g in groups):
            left_ones.add(name)
        df, levels, labels, groups = without_ones(ctx, res, df, by, levels, labels, groups)
        k = len(levels)
        if all(np.ptp(g) == 0 for g in groups):
            raise Problem(f"{label} does not vary within any group, so there is nothing to test it against.")
        width = GROUP_WIDTHS[o["prior"]]
        m = bayes.Groups(groups, width)
        rows = []
        for j, g in enumerate(groups):
            lo, mid, hi = m.group(j).quantiles()
            rows.append({"group": labels[j], **spread(g), "mid": mid, "lo": lo, "hi": hi})
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text")] + GROUP_COLS[:3] + [col("mid", "Estimate"), col("lo", "95% interval from"), col("hi", "to")], rows,
                  ["The mean is the plain average of the cases. The estimate allows for the prior, which draws the groups a little towards one another.", CREDIBLE])
        small_base_notice(res, ctx, by, labels, [r["n"] for r in rows])
        res.table(f"{label}: evidence", HYPOTHESES, [hypothesis("The groups differ", m.log_bf)], ["Set against no true difference between any of the groups. " + SCALE_NOTE])
        top, low = max(rows, key=lambda r: r["mean"]), min(rows, key=lambda r: r["mean"])
        fig = in_step([r["sd"] for r in rows], [top["mean"], low["mean"]])
        claims = f"that {label} differs between the {k} groups of {ctx.short(by)}", f"that {label} does not differ between the {k} groups of {ctx.short(by)}"
        res.plain(f"On average, {label} was highest for “{top['group']}” ({fig(top['mean'])}) and lowest for “{low['group']}” ({fig(low['mean'])}). {weighed(m.log_bf, *claims)}")
        said = verdict(m.log_bf, *claims, "the groups differ", "they do not")
        said += f" The averages run from {fig(low['mean'])} for “{low['group']}” to {fig(top['mean'])} for “{top['group']}”."
        if o["posthoc"] and 3 <= k <= 12:
            pairs, n_pairs = [], k * (k - 1) // 2
            same = 0.5 ** (2 / k)                       # so that all the groups being alike keeps an even chance (Westfall and others 1997)
            odds = math.log((1 - same) / same)
            for i, j in itertools.combinations(range(k), 2):
                lo, mid, hi = m.difference(i, j).quantiles()
                still = np.ptp(groups[i]) == 0 and np.ptp(groups[j]) == 0
                v = None if still else bayes.two_means(groups[i], groups[j], width * math.sqrt(2)).log_bf
                pairs.append({"a": labels[i], "b": labels[j], "diff": mid, "lo": lo, "hi": hi, "_v": v, "bf10": None if v is None else factor(v), "post": None if v is None else factor(v + odds), "reading": "" if v is None else reading(v)})
            res.table(f"{label}: each pair of groups", [col("a", "Group", "text", merge=True), col("b", "compared with", "text"), col("reading", "Evidence they differ", "text"), col("bf10", "BF10", "bf"), col("post", "Adjusted odds", "bf"),
                                                       col("diff", "Difference"), col("lo", "95% interval from"), col("hi", "to")],
                      [{kk: v for kk, v in p.items() if kk != "_v"} for p in pairs],
                      [f"Each Bayes factor compares the two groups alone. With {n_pairs} pairs some would look different by chance, so the adjusted odds of a difference start lower for each pair (Westfall's correction). The sentence above names a pair only when its odds are 3 or more.",
                       "The differences and intervals come from all the groups together."])
            found = sorted((p for p in pairs if p["_v"] is not None and p["_v"] + odds >= math.log(3)), key=lambda p: -p["_v"])
            if found:
                named = [f"“{p['a']}” and “{p['b']}”" for p in found[:4]]
                more = len(found) - len(named)
                said += " Allowing for the number of pairs, there is evidence of a difference between " + "; ".join(named) + (f"; and {more} more pair{'s' if more > 1 else ''}" if more else "") + "."
            elif m.log_bf >= math.log(3):
                said += " No single pair of groups stands out on its own."
        res.sentence(said)
        prior_table(res, o, GROUP_WIDTHS, lambda w: bayes.Groups(groups, w).log_bf, "a difference")
        if o["chart"]:
            res.chart(told(dot_chart(f"{label} by {ctx.short(by)}", [{"label": r["group"], "est": r["mid"], "lo": r["lo"], "hi": r["hi"], "n": r["n"]} for r in rows], x_label=f"Average of {ctx.short(name, 40)}") | {"credible": True},
                           headline=headline(f"Evidence that {label} differs between the groups, highest for “{top['group']}”", f"Evidence that {label} does not differ between the groups", f"Too little evidence to say whether {label} differs between the groups")(m.log_bf),
                           description=f"The likely average of {label} in each group of {ctx.short(by)}, with a 95% credible interval: "
                                       + ", ".join(f"“{r['group']}” {fig(r['mid'])} ({fig(r['lo'])} to {fig(r['hi'])})" for r in rows[:6]) + (" and more" if k > 6 else "") + ".",
                           n=len(df)))
    n0 = slots["vars"][0]
    ones = f"df = df.groupby({by!r}).filter(lambda g: g[{n0!r}].count() > 1)  # one case says nothing of how far the answers in its group spread\n" if n0 in left_ones else ""
    res.code = ctx.code_intro(slots["vars"] + [by]) + ones + f"# The same Bayes factor in R:\n#   library(BayesFactor)\n#   anovaBF({n0} ~ {by}, data = df, rscaleFixed = {GROUP_WIDTHS[o['prior']]:.6g})\nprint(df.groupby({by!r})[{n0!r}].agg(['count', 'mean', 'std']))\n"
    return res


# ---------------------------------------------------------------- correlation

@procedure(
    "bayes_correlation", "bayes", "Bayesian correlation", "How strong is the evidence that measures go up and down together, or that they do not?",
    slots=[Slot("vars", "Measures", measures=MEASURE, min=2, max=20)],
    options=[sides("A relationship either way", "Rising together", "One falling as the other rises"), PRIOR, ROBUST, CHART],
    weights="ignored",
    about="Pearson's correlation with a Bayes factor for each pair, so it can show evidence that two measures are unrelated as well as that they go together.",
)
def bayes_correlation(ctx, slots, o):
    res = Result("Bayesian correlation")
    names, side, width = slots["vars"], o["side"], R_WIDTHS[o["prior"]]
    df = ctx.frame(names, drop=False, numeric=names)
    rows = []
    for a, b in itertools.combinations(names, 2):
        part = df[[a, b]].dropna()
        x, y = part[a].to_numpy(dtype="float64"), part[b].to_numpy(dtype="float64")
        row = {"a": ctx.short(a, 40), "b": ctx.short(b, 40), "n": len(part), "_pair": (a, b)}
        if len(part) >= 3 and np.ptp(x) > 0 and np.ptp(y) > 0:
            r = float(stats.pearsonr(x, y).statistic)
            row["r"] = r
            if abs(r) < 1 - 1e-12:
                post = bayes.correlation(r, len(part), width)
                lo, mid, hi = post.quantiles()
                v = post.log_bf if side == "either" else post.one_way(side == "higher")
                row.update(lo=lo, mid=mid, hi=hi, _v=v, _post=post, bf10=factor(v), bf01=factor(-v), reading=reading(v))
        rows.append(row)
    done = [r for r in rows if "_v" in r]
    if not done:
        raise Problem("No pair has at least three cases with both values, where both vary and one is not an exact copy of the other.")
    says = {"either": "a relationship", "higher": "the two rising together", "lower": "one falling as the other rises"}[side]
    res.table("Correlations", [col("a", "Measure", "text", merge=True), col("b", "with", "text"), col("n", "N", "int"), col("r", "Pearson's r", "num3")]
              + ([col("reading", "Evidence", "text"), col("bf10", "BF10", "bf"), col("bf01", "BF01", "bf")] if len(names) > 2 else []) + [col("mid", "Estimate"), col("lo", "95% interval from"), col("hi", "to")],
              [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
              ["Each pair uses every case with both values.", "The estimate allows for the prior, which draws it a little towards nought. " + CREDIBLE] + ([f"The evidence is for or against {says}.", SCALE_NOTE.replace("The chance it is right starts from an even one before the data. ", "").replace("the claim", "it")] if len(names) > 2 else [])
              + (["The intervals leave the direction open, whichever you looked for."] if side != "either" else [])
              + (["A pair left blank has too few cases, a measure that does not vary, or two measures that are copies of one another."] if len(done) < len(rows) else []))
    if len(names) == 2:
        r = done[0]
        la, lb = (ctx.short(n) for n in names)
        post = r["_post"]
        logs = {"either": post.log_bf, "higher": post.one_way(True), "lower": post.one_way(False)}
        res.table("Evidence", HYPOTHESES, [hypothesis(w, logs[k]) for k, w in (("either", "They are related"), ("higher", "They rise together"), ("lower", "One falls as the other rises"))],
                  ["Each is set against no straight-line relationship. " + SCALE_NOTE])
        v = logs[side]
        claim, against, if_so = {"either": (f"that {la} and {lb} are related", f"that {la} and {lb} are not related", "they are related"),
                                 "higher": (f"that {la} and {lb} rise together", f"against {la} and {lb} rising together", "they rise together"),
                                 "lower": (f"that {lb} falls as {la} rises", f"against {lb} falling as {la} rises", "one falls as the other rises")}[side]
        res.plain(f"{together(ctx, *names, r['r'])} {weighed(v, claim, against)}")
        res.sentence(verdict(v, claim, against, if_so, "they are not") + f" The correlation here is r = {fmt_num(r['r'])}. "
                     + ("There" if v >= math.log(3) else "If there is a relationship, there") + f" is a 95% chance that the true correlation is between {fmt_num(r['lo'])} and {fmt_num(r['hi'])}.")
        other = {"higher": "lower", "lower": "higher"}.get(side)
        if other and logs[other] >= math.log(3):
            res.notice(f"The data point the other way: there is {strength(logs[other])} evidence that {'one falls as the other rises' if other == 'lower' else 'they rise together'}.", "warn")

        def again(w):
            p = bayes.correlation(r["r"], r["n"], w)
            return p.log_bf if side == "either" else p.one_way(side == "higher")

        prior_table(res, o, R_WIDTHS, again, says)
        if o["chart"]:
            edge = post.quantiles((0.0002, 0.9998))
            res.chart(told(before_after(f"{la} and {lb}: before and after the data", "Correlation", -0.995, 0.995, post.prior, post.density, edge),
                           headline=headline(f"Evidence that {la} and {lb} are related", f"Evidence that {la} and {lb} are not related", f"Too little evidence to say whether {la} and {lb} are related")(post.log_bf),
                           description=(f"Two curves over the possible correlations, from −1 to 1. The dashed one is the prior, centred on nought. After the data the likely correlations centre on {fmt_num(r['mid'])}, "
                                        f"with a 95% credible interval from {fmt_num(r['lo'])} to {fmt_num(r['hi'])}."), n=r["n"]))
    else:
        cut = math.log(3)
        yes, no = [r for r in done if r["_v"] >= cut], [r for r in done if r["_v"] <= -cut]
        top = max(done, key=lambda r: r["_v"])
        close = max(done, key=lambda r: abs(r["r"]))
        res.plain(f"The closest link of the {len(done)} pairs is between {close['a']} and {close['b']}: cases higher on one tended to be {'higher' if close['r'] > 0 else 'lower'} on the other ({fmt_num(close['r'])}, where 0 is no link). "
                  + (f"There is evidence for {says} in {len(yes)} of the pairs, evidence against it in {len(no)}, and too little to tell in {len(done) - len(yes) - len(no)}." if yes and no else
                     f"There is evidence for {says} in {len(yes)} of the pairs, and too little to tell in the rest." if 0 < len(yes) < len(done) else f"There is evidence for {says} in every pair." if yes else
                     f"There is evidence against {says} in {len(no)} of the pairs, and too little to tell in the rest." if 0 < len(no) < len(done) else f"There is evidence against {says} in every pair." if no else
                     "There is too little here to tell for any of the pairs."))
        res.sentence(f"Of the {len(done)} pairs, {len(yes)} {'has' if len(yes) == 1 else 'have'} at least moderate evidence for {says}, {len(no)} {'has' if len(no) == 1 else 'have'} at least moderate evidence against it, and {len(done) - len(yes) - len(no)} {'has' if len(done) - len(yes) - len(no) == 1 else 'have'} too little to tell."
                     + (f" The strongest evidence is for {top['a']} and {top['b']} (r = {fmt_num(top['r'])}): these data are {times(top['_v'])} as likely if they are related as if they are not." if yes else ""))
        if o["robust"]:
            res.table("Does the prior matter?", [col("a", "Measure", "text", merge=True), col("b", "with", "text")] + [col(k, f"{w} prior: BF10", "bf") for k, w in WIDTHS.items()],
                      [{"a": r["a"], "b": r["b"], **{k: factor((lambda p: p.log_bf if side == "either" else p.one_way(side == "higher"))(bayes.correlation(r["r"], r["n"], w))) for k, w in R_WIDTHS.items()}} for r in done])
        if o["chart"] and len(done) <= 30:
            res.chart(told(dot_chart("Correlation of each pair", [{"label": " and ".join(ctx.short(x, 28) for x in r["_pair"]), "est": r["mid"], "lo": r["lo"], "hi": r["hi"], "n": r["n"]} for r in done], x_label="Correlation") | {"credible": True},
                           headline=f"{len(yes)} of {len(done)} pairs have evidence for {says}",
                           description="The likely correlation of each pair, with a 95% credible interval: " + ", ".join(f"{r['a']} and {r['b']} {fmt_num(r['mid'])} ({fmt_num(r['lo'])} to {fmt_num(r['hi'])})" for r in done[:6]) + (" and more" if len(done) > 6 else "") + "."))
    either_way(res, o)
    res.code = ctx.code_intro(names) + (f"from scipy import integrate, special, stats\nd = df[[{names[0]!r}, {names[1]!r}]].dropna()\nr, n, a = stats.pearsonr(d.iloc[:, 0], d.iloc[:, 1]).statistic, len(d), {1 / width:.6g}\n"
                                        "# Ly, Verhagen and Wagenmakers (2016)\nlog_l = lambda p: (n - 1) / 2 * np.log1p(-p * p) - (n - 1.5) * np.log1p(-p * r) + np.log(special.hyp2f1(.5, .5, n - .5, (1 + p * r) / 2))\n"
                                        "prior = lambda p: stats.beta.pdf((p + 1) / 2, a, a) / 2\nprint(integrate.quad(lambda p: np.exp(log_l(p) - log_l(0)) * prior(p), -1, 1, points=[r])[0])\n")
    return res


# ---------------------------------------------------------------- crosstab

@procedure(
    "bayes_crosstab", "bayes", "Bayesian crosstab", "How strong is the evidence that two sets of categories go together, or that they do not?",
    slots=[Slot("rows", "Answers (rows)", **ANY, max=None, most=50), Slot("cols", "Groups to compare (columns)", **ANY, most=50)],
    options=[Opt("fixed", "What was settled before anyone was counted", "select", "total", (("total", "How many people in all (most surveys)"), ("cols", "How many in each column's group"), ("rows", "How many in each row's group")),
                 hint="A study that set out to ask 200 women and 200 men settled how many are in each group."),
             Opt("prior", "Cases each cell is taken to hold beforehand (the prior)", "number", 1, min=1, max=100, hint="1 treats every pattern of answers as equally likely before the data. A larger number expects the answers to be more evenly spread."),
             ROBUST, Opt("chart", "Bar chart of the percentages", "check", True)],
    weights="ignored",
    about="The Bayesian form of the chi-square test of a crosstab, with a credible interval for each percentage.",
)
def bayes_crosstab(ctx, slots, o):
    res = Result("Bayesian crosstab")
    c, a = slots["cols"][0], o["prior"]
    for r in res.each(slots["rows"], ctx.short):
        if r == c:
            raise Problem("Choose different variables for the rows and the columns.")
        df = ctx.frame([r, c])
        rl, cl = ctx.levels(r, df[r]), ctx.levels(c, df[c])
        if min(len(rl), len(cl)) < 2:
            raise Problem(f"{ctx.short(r if len(rl) < 2 else c)} has only one category among the cases used, so there is nothing to compare.")
        if max(len(rl), len(cl)) > 50:
            raise Problem(f"{ctx.short(r if len(rl) > 50 else c)} has {max(len(rl), len(cl))} categories; this takes up to 50.")
        t = pd.crosstab(df[r], df[c]).reindex(index=rl, columns=cl, fill_value=0).to_numpy(dtype="float64")
        ra, ca = ctx.level_labels(r, rl), ctx.level_labels(c, cl)
        lr, lc = ctx.short(r), ctx.short(c)
        n = t.sum(axis=0)
        pct = 100 * t / n
        alpha, whole = t + a, n + a * len(rl)
        lo, hi = 100 * stats.beta.ppf(0.025, alpha, whole - alpha), 100 * stats.beta.ppf(0.975, alpha, whole - alpha)
        rows = [{"answer": ra[i], "group": ca[j], "count": t[i, j], "n": n[j], "pct": pct[i, j], "lo": lo[i, j], "hi": hi[i, j]} for i in range(len(rl)) for j in range(len(cl))]
        res.table(f"{ctx.label(r)} by {lc}", [col("answer", lr, "text", merge=True), col("group", lc, "text"), col("count", "Count", "int"), col("n", "Out of", "int"), col("pct", "% of group", "pct"), col("lo", "95% interval from", "pct"), col("hi", "to", "pct")], rows,
                  [CREDIBLE])
        small_base_notice(res, ctx, c, ca, [int(v) for v in n])
        v = bayes.crosstab(t, o["fixed"], a)
        res.table(f"{lr} by {lc}: evidence", HYPOTHESES, [hypothesis(f"{lr} and {lc} go together", v)], ["Set against the two having nothing to do with one another. " + SCALE_NOTE])
        gaps = pct.max(axis=1) - pct.min(axis=1)
        i = int(np.flatnonzero(gaps >= gaps.max() - 1e-9)[-1])          # of two answers with the same gap (no and yes), the last
        big, small = int(np.argmax(pct[i])), int(np.argmin(pct[i]))
        claims = f"that {lr} differs between the groups of {lc}", f"that {lr} does not differ between the groups of {lc}"
        rare = rare_gap(pct / 100, ra) if gaps.max() < 3 and v > math.log(3) else None          # half a point apart, and twenty times over
        if rare:
            i, big, small = rare
        res.plain(f"For {ctx.short(r)}, every answer has the same share in each group. {weighed(v, *claims)}" if gaps.max() < 1e-9 else
                  f"For {ctx.short(r)}, {rare_in_words(ra[i], pct[i, big] / 100, pct[i, small] / 100, ca[big], ca[small])} {weighed(v, *claims)}" if rare else
                  # a point apart, and there is nothing to point at
                  f"For {ctx.short(r)}, every answer's share is about the same in each group: “{ra[i]}” was given by {fmt_num(pct[i, small], 0)}% to {fmt_num(pct[i, big], 0)}%. {weighed(v, *claims)}" if gaps.max() < 1.5 else
                  f"For {ctx.short(r)}, the share answering “{ra[i]}” differs most: {fmt_num(pct[i, big], 0)}% among “{ca[big]}” against {fmt_num(pct[i, small], 0)}% among “{ca[small]}”. {weighed(v, *claims)}")
        said = verdict(v, *claims, "the groups differ", "they do not")
        gapped = gaps.max() >= 1e-9
        widest = f" The largest gap is in “{ra[i]}”: {format_value(pct[i, big], 'pct')} of “{ca[big]}” and {format_value(pct[i, small], 'pct')} of “{ca[small]}”." if gapped else " Every answer has the same share in each group."
        said += widest
        if len(cl) == 2:
            two = []
            for q in range(len(rl)):
                x, y = alpha[q]
                dl, dm, dh = bayes.Shares(x, whole[0] - x, y, whole[1] - y).quantiles()
                two.append({"answer": ra[q], "diff": 100 * dm, "lo": 100 * dl, "hi": 100 * dh})
            res.table(f"“{ca[0]}” minus “{ca[1]}”, in percentage points", [col("answer", lr, "text"), col("diff", "Estimate", "num1"), col("lo", "95% interval from", "num1"), col("hi", "to", "num1")], two, [INTERVAL_NOTE])
            w = two[i] if big == 0 else {"lo": -two[i]["hi"], "hi": -two[i]["lo"]}
            said += "" if not gapped else (" There" if v >= math.log(3) else " If the groups differ, there") + f" is a 95% chance that “{ca[big]}” is {between(w['lo'], w['hi'], d=1)} on this, in percentage points."
        res.sentence(said)
        if o["robust"]:
            values = {k: bayes.crosstab(t, o["fixed"], k) for k in sorted({1.0, 2.0, 5.0, float(a)})}
            res.table("Does the prior matter?", [col("prior", "Cases in each cell beforehand", "text"), col("bf10", "Bayes factor for a link (BF10)", "bf"), col("reading", "Evidence", "text")],
                      [{"prior": f"{k:g}" + (" (used here)" if k == a else ""), "bf10": factor(b), "reading": reading(b)} for k, b in values.items()], [agree(list(values.values()))])
        if o["chart"] and len(rl) <= 8 and len(cl) <= 12:
            chart = told(bar_chart(f"{lr} by {lc}", ca, [{"name": ra[q], "values": list(pct[q])} for q in range(len(rl))], x_label=lc, y_label="% of group", suffix="%", errors=[[[lo[q, j], hi[q, j]] for j in range(len(cl))] for q in range(len(rl))]) | {"credible": True},
                           headline=headline(f"Evidence that {lr} differs between the groups of {lc}", f"Evidence that {lr} does not differ between the groups of {lc}", f"Too little evidence to say whether {lr} differs between the groups of {lc}")(v),
                           description=f"Bars for the percentage of each group of {lc} giving each answer to {lr}, with 95% credible intervals.{widest}",
                         n=int(n.sum()))
            one, draw = (rare[0], rare_chart) if rare and len(rl) == 2 else (the_yes(ra), yes_chart)
            res.chart(chart if one is None else draw(chart, ra[one], ca, [float(x) for x in pct[one]], [[lo[one, j], hi[one, j]] for j in range(len(cl))]))
    r0 = slots["rows"][0]
    sample = {"total": 'sampleType = "jointMulti"', "cols": 'sampleType = "indepMulti", fixedMargin = "cols"', "rows": 'sampleType = "indepMulti", fixedMargin = "rows"'}[o["fixed"]]
    res.code = ctx.code_intro([r0, c]) + f"# The same Bayes factor in R:\n#   library(BayesFactor)\n#   contingencyTableBF(table(df${r0}, df${c}), {sample}, priorConcentration = {a:g})\nprint(pd.crosstab(df[{r0!r}], df[{c!r}], normalize='columns'))\n"
    return res


# ---------------------------------------------------------------- a share

@procedure(
    "bayes_proportion", "bayes", "Bayesian test of a share", "How strong is the evidence that a share differs from one you name, or that it does not?",
    slots=[Slot("vars", "Variable with two categories", **ANY, max=None)],
    options=[Opt("proportion", "Expected share", "number", 0.5, min=0.0001, max=99.99, share=True, hint="0.08 and 8 both mean 8%"), Opt("category", "Category to count (empty: the first)", "text", "", levels_of="vars"),
             sides("A difference either way", "A share above it", "A share below it"), PRIOR, ROBUST, CHART],
    weights="ignored",
    about="The Bayesian form of the binomial test.",
)
def bayes_proportion(ctx, slots, o):
    res = Result("Bayesian test of a share")
    p0, side, counted = o["proportion"], o["side"], None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name])
        levels, label = ctx.levels(name, df[name]), ctx.short(name)
        ctx.told_apart(name, levels, "category")
        if len(levels) != 2:
            raise Problem(f"{label} has {len(levels)} categories among the cases used, and this test needs exactly two.")
        target, wanted = levels[0], o["category"].strip().lower()
        if wanted:
            match = [l for l in levels if wanted in (str(l).lower(), ctx.vlabel(name, l).lower())]
            if not match:
                raise Problem(f"{label} has no category “{o['category']}”.")
            target = match[0]
        counted = target if counted is None else counted    # for the code, which shows the first variable
        k, n, cat, at = int((df[name] == target).sum()), len(df), ctx.vlabel(name, target), f"{100 * p0:g}%"
        post = bayes.share(k, n, p0, SHARE_WIDTHS[o["prior"]])
        lo, mid, hi = (100 * q for q in post.quantiles())
        res.table(f"{ctx.label(name)}: share who are “{cat}”", [col("k", "Count", "int"), col("n", "N", "int"), col("obs", "Observed %", "pct"), col("mid", "Estimate", "pct"), col("lo", "95% interval from", "pct"), col("hi", "to", "pct")],
                  [{"k": k, "n": n, "obs": 100 * k / n, "mid": mid, "lo": lo, "hi": hi}], ["The estimate allows for the prior, which draws it a little towards the share tested. " + CREDIBLE] + (["The interval leaves the direction open, whichever you looked for."] if side != "either" else []))
        logs = {"either": post.log_bf, "higher": post.one_way(True), "lower": post.one_way(False)}
        res.table(f"{label}: evidence", HYPOTHESES, [hypothesis(f"The share is {w} {at}", logs[q]) for q, w in (("either", "not"), ("higher", "above"), ("lower", "below"))], [f"Each is set against a true share of exactly {at}. " + SCALE_NOTE])
        v = logs[side]
        what = f"the share who are “{cat}” on {label}"
        if side == "either":
            words = (f"that {what} differs from {at}", f"that {what} is {at}", f"it is not {at}")
        else:
            w = "above" if side == "higher" else "below"
            words = (f"that {what} is {w} {at}", f"against {what} being {w} {at}", f"it is {w} {at}")
        res.plain(f"{fmt_n(k)} of the {fmt_n(n)} cases ({fmt_num(100 * k / n, 0)}%) are “{cat}” on {label}, against the {at} you named. {weighed(v, *words[:2])}")
        res.sentence(verdict(v, *words, f"it is {at}") + f" It is {100 * k / n:.1f}% here ({k:,} of {n:,}). " + ("There" if v >= math.log(3) else f"If it is not {at}, there") + f" is a 95% chance that the true share is between {lo:.1f}% and {hi:.1f}%.")
        other = {"higher": "lower", "lower": "higher"}.get(side)
        if other and logs[other] >= math.log(3):
            res.notice(f"The data point the other way: there is {strength(logs[other])} evidence that the share is {'above' if other == 'higher' else 'below'} {at}.", "warn")

        def again(w):
            p = bayes.share(k, n, p0, w)
            return p.log_bf if side == "either" else p.one_way(side == "higher")

        prior_table(res, o, SHARE_WIDTHS, again, "a difference" if side == "either" else f"a share {'above' if side == 'higher' else 'below'} it")
        if o["chart"]:
            edge = [100 * q for q in post.quantiles((0.0002, 0.9998))]
            res.chart(told(before_after(f"Share who are “{cat}”: before and after the data", "Share (%)", 0.2, 99.8, lambda xs: post.prior(xs / 100) / 100, lambda xs: post.density(xs / 100) / 100, edge, 100 * p0),
                           headline=headline(f"Evidence that the share who are “{cat}” is not {at}", f"Evidence that the share who are “{cat}” is {at}", f"Too little evidence to say whether the share who are “{cat}” is {at}")(post.log_bf),
                           description=f"Two curves over the possible shares, from 0% to 100%. The dashed one is the prior, centred on {at}. After the data the likely shares centre on {mid:.1f}%, with a 95% credible interval from {lo:.1f}% to {hi:.1f}%.", n=n))
    n0 = slots["vars"][0]
    either_way(res, o)
    res.code = ctx.code_intro(slots["vars"]) + (f"from scipy import integrate, special, stats\nx = df[{n0!r}].dropna()\nk, n, p0 = int((x == {plain_code(counted)!r}).sum()), len(x), {p0!r}\n"
                                                f"at = special.logit(p0)\nlik = lambda u: np.exp(stats.binom.logpmf(k, n, special.expit(u)) - stats.binom.logpmf(k, n, p0))\n"
                                                f"print(integrate.quad(lambda u: lik(u) * stats.logistic.pdf(u, at, {SHARE_WIDTHS[o['prior']]:.6g}), at - 20, at + 20, points=[special.logit((k + .5) / (n + 1))])[0])\n")
    return res


# ---------------------------------------------------------------- linear regression

@procedure(
    "bayes_regression", "bayes", "Bayesian linear regression", "How strong is the evidence that each thing helps to predict a measure, or that it does not?",
    slots=[Slot("dependent", "What you want to predict", measures=MEASURE), Slot("covariates", "Predictors", measures=MEASURE, max=20)],
    options=[PRIOR, ROBUST, Opt("chart", "Chart of the estimates with their 95% intervals", "check", True)],
    weights="ignored",
    about="The Bayesian form of linear regression with measures as predictors. Each predictor's Bayes factor compares the model with it and without it.",
)
def bayes_regression(ctx, slots, o):
    res = Result("Bayesian linear regression")
    y, xs = slots["dependent"][0], slots["covariates"]
    if y in xs:
        raise Problem("The outcome cannot also be a predictor.")
    df = ctx.frame([y] + xs, numeric=[y] + xs)
    n, k = len(df), len(xs)
    if n < k + 3:
        raise Problem("There are too few complete cases for this many predictors.")
    Y, X = df[y].to_numpy(dtype="float64"), df[xs].to_numpy(dtype="float64")
    for name in [y] + xs:
        if np.ptp(df[name].to_numpy(dtype="float64")) == 0:
            raise Problem(f"{ctx.short(name)} has the same value for every case used, so it has nothing to say here.")
    try:
        models = {w: bayes.Regression(X, Y, width) for w, width in SLOPE_WIDTHS.items()}
    except np.linalg.LinAlgError as e:
        spare = made_of_the_rest(X)
        raise the_repeat(ctx, xs[spare], "other predictors") if spare is not None else Problem("The predictors fit the outcome exactly, so there is nothing left to weigh the evidence by." if "exactly" in str(e) else "Some predictors repeat one another exactly. Take one of them out.")
    m = models[o["prior"]]
    without = {w: [models[w].log_bf - (bayes.Regression(np.delete(X, j, axis=1), Y, SLOPE_WIDTHS[w]).log_bf if k > 1 else 0.0) for j in range(k)] for w in (SLOPE_WIDTHS if o["robust"] else [o["prior"]])}
    ly = ctx.short(y)
    r2 = 1 - m.left / m.ss
    res.table(f"Predicting {ctx.label(y)}: evidence", HYPOTHESES + [col("r2", "R squared", "num3")], [{**hypothesis("The predictors together help", m.log_bf), "r2": r2}],
              ["Set against a model with none of the predictors. " + SCALE_NOTE, f"{n:,} cases with every variable. R squared is the share of the variation in the outcome that goes with the predictors."])
    rows = []
    for j, x in enumerate(xs):
        lo, mid, hi = m.coefficient(j).quantiles()
        v = without[o["prior"]][j]
        rows.append({"term": ctx.short(x), "mid": mid, "lo": lo, "hi": hi, "bf10": factor(v), "bf01": factor(-v), "reading": reading(v)})
    res.table("Each predictor", [col("term", "Predictor", "text"), col("reading", "Evidence", "text"), col("bf10", "For it (BF10)", "bf"), col("bf01", "Against it (BF01)", "bf"), col("mid", "Estimate (B)"), col("lo", "95% interval from"), col("hi", "to")], rows,
              [f"B is the change in {ly} for each unit of the predictor, the others held steady. Its Bayes factor compares the model with every predictor and the model without this one.", CREDIBLE])
    cut, here = math.log(3), without[o["prior"]]

    def named(pick):
        got = [ctx.short(x, 40) for x, v in zip(xs, here) if pick(v)]
        return got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1] if got else ""

    claims = f"that {'the predictors together help' if k > 1 else ctx.short(xs[0]) + ' helps'} to predict {ly}", f"that {'the predictors do' if k > 1 else ctx.short(xs[0]) + ' does'} not help to predict {ly}"
    res.plain(f"{f'Together, the {k} predictors go' if k > 1 else ctx.short(xs[0]) + ' goes'} with {fmt_num(100 * r2, 0)}% of the differences in {ly} between the {fmt_n(n)} cases. {weighed(m.log_bf, *claims)}")
    said = verdict(m.log_bf, *claims, f"{'they help' if k > 1 else 'it helps'}", f"{'they do' if k > 1 else 'it does'} not")
    if k > 1:
        yes, no, unsure = named(lambda v: v >= cut), named(lambda v: v <= -cut), named(lambda v: abs(v) < cut)
        said += "".join([f" With the others in the model, there is evidence that {yes} help{'' if ' and ' in yes else 's'}." if yes else "", f" There is evidence that {no} add{'' if ' and ' in no else 's'} nothing more." if no else "", f" It is too weak to tell for {unsure}." if unsure else ""])
    else:
        r = rows[0]
        step, more = a_step(df[xs[0]])
        fig = in_step([step * (r["hi"] - r["lo"])])
        said += f" For {more} of {ctx.short(xs[0])}, {ly} is about {way(step * r['mid'], fig=fig)}, with a 95% credible interval from {fig(step * r['lo'])} to {fig(step * r['hi'])}."
    res.sentence(said)
    if o["robust"]:
        table = [{"term": "All the predictors", **{w: factor(models[w].log_bf) for w in SLOPE_WIDTHS}}] + ([{"term": ctx.short(x), **{w: factor(without[w][j]) for w in SLOPE_WIDTHS}} for j, x in enumerate(xs)] if k > 1 else [])
        res.table("Does the prior matter?", [col("term", "", "text")] + [col(w, f"{WIDTHS[w]} prior: BF10", "bf") for w in SLOPE_WIDTHS], table)
    if o["chart"]:
        clear = [r for r in rows if r["lo"] > 0 or r["hi"] < 0]
        res.chart(told(dot_chart("Estimates with 95% credible intervals", [{"label": r["term"], "est": r["mid"], "lo": r["lo"], "hi": r["hi"]} for r in rows],
                                 x_label=f"B (change in {ctx.short(y, 30)})", decimals=3, ref={"value": 0.0, "label": "Zero: no change"}) | {"credible": True},
                       headline=(f"{len(clear)} of the {k} intervals {'was' if len(clear) == 1 else 'were'} clear of zero" if clear and k > 1 else f"The interval for {rows[0]['term']} was {'' if clear else 'not '}clear of zero" if k == 1
                                 else "Every interval took in zero"),
                       description=f"Each predictor's B, the change in {ly} for one more unit of it with the others held steady, as a dot with its 95% credible interval, beside a line at zero: "
                                   + ", ".join(f"{r['term']} {fmt_effect(r['mid'])} ({fmt_effect(r['lo'])} to {fmt_effect(r['hi'])})" for r in rows[:6]) + (" and more" if k > 6 else "") + ".",
                       n=n))
    res.code = ctx.code_intro([y] + xs) + f"# The same Bayes factor in R:\n#   library(BayesFactor)\n#   lmBF({y} ~ {' + '.join(xs)}, data = df, rscaleCont = {SLOPE_WIDTHS[o['prior']]:.6g})\nimport statsmodels.api as sm\nd = df[{[y] + xs!r}].dropna()\nprint(sm.OLS(d[{y!r}], sm.add_constant(d[{xs!r}])).fit().summary())\n"
    return res
