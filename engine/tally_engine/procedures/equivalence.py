"""Equivalence tests: are two means close enough to count as the same?

A t-test that finds nothing does not show that two means are alike: it may
only have had too few cases. These turn the question round. The person says
how big a difference would still count as the same (the margin), and two
one-sided t-tests (TOST, Schuirmann 1987) ask whether the difference is
above the bottom of that range and below the top of it. Asking only one of
the two gives the test for "not worse than" (non-inferiority)."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from ..datasets import Problem
from ..models import fit_ols
from ..results import Result, col, dot_chart, fmt_n, fmt_num, fmt_p, significant, told
from . import Opt, Slot, plain_code, procedure
from .compare import CAT, D_CUTS, MEASURE, cohens_d, group_table, two_groups
from .describe import describe_numbers, weights_note

NO_MARGIN = "Say how big a difference would still count as the same: a number above zero."
SETTINGS = [
    Opt("margin", "How big a difference still counts as the same", "number", None, required=NO_MARGIN, above=0,        # no start of its own: it decides the answer, so it is the person's to choose (#346)
        hint="The margin. Choose it from what would matter in practice. Nothing is worked out until you do, so that the result cannot sway the choice."),
    Opt("units", "That is in", "select", "sd", (("sd", "Standard deviations"), ("raw", "The measure's own units"))),
    Opt("side", "What to look for", "select", "both", (("both", "The same: no bigger gap either way"), ("lower", "Not lower: the first against the second"), ("higher", "Not higher: the first against the second")),
        hint="By more than the margin, that is."),
    Opt("level", "Chance of a wrong yes", "select", "0.05", (("0.05", "5% (a 90% interval)"), ("0.025", "2.5% (a 95% interval), usual in medical trials")),
        hint="How often two means that differ by the whole margin would still be called the same."),
    Opt("chart", "Chart of the difference and its interval, against the margin", "check", True),
]


class Judged:
    """The tests of one difference against its margin, and the words for them."""

    def __init__(self, est: float, se: float, df: float, sd: float, o: dict, kind: str):
        given = o["margin"]
        if not (se > 0 and df >= 1 and sd > 0):          # such as a sample with one cluster in each stratum
            raise Problem("There is too little to go on here: the standard error of the difference cannot be worked out.")
        self.est, self.se, self.df, self.kind = float(est), float(se), float(df), kind
        self.side, self.alpha = o["side"], float(o["level"])
        self.m = given * sd if o["units"] == "sd" else given
        self.t_low, self.t_high, self.t = (self.est + self.m) / self.se, (self.est - self.m) / self.se, self.est / self.se
        self.p_low, self.p_high = float(stats.t.sf(self.t_low, self.df)), float(stats.t.cdf(self.t_high, self.df))
        self.p_any = float(2 * stats.t.sf(abs(self.t), self.df))
        half = float(stats.t.ppf(1 - self.alpha, self.df)) * self.se
        self.lo, self.hi = self.est - half, self.est + half
        self.places = self.enough_places(exact=o["units"] == "raw")
        self.margin = f"{given:.10g} standard deviations ({self.num(self.m)})" if o["units"] == "sd" else self.num(self.m)
        self.percent = f"{100 * (1 - 2 * self.alpha):g}%"
        # The test to report is the one that came nearer to failing.
        low = self.side == "lower" or (self.side == "both" and self.p_low >= self.p_high)
        self.t_main, self.p_main = (self.t_low, self.p_low) if low else (self.t_high, self.p_high)
        self.shown = significant(self.p_main, self.alpha)
        self.wide = self.m / sd
        self.beyond = (self.side != "lower" and self.lo > self.m) or (self.side != "higher" and self.hi < -self.m)

    def enough_places(self, exact: bool) -> int:
        """Decimal places for the words, the tables and the chart: two, or as
        many more as it takes to write the margin as it was typed (exact) and
        to tell it from an end of the interval. A gap that "could be as big
        as 0.50" is no answer to a margin of 0.50."""
        places = 2 if self.m >= 0.1 else min(8, 1 - math.floor(math.log10(self.m)))      # a margin of 0.002 is not "0.00"
        while places < 12 and 0.6 * 10 ** -places > self.hi - self.lo:                   # nor is a difference beside which the margin is far too wide
            places += 1
        while places < 8 and (exact and round(self.m, places) != self.m
                              or any(end != self.m and fmt_num(end, places) == fmt_num(self.m, places) for end in (abs(self.lo), abs(self.hi)))):
            places += 1
        return places

    def num(self, v: float) -> str:
        return fmt_num(v, self.places)

    def rows(self) -> list[dict]:
        low = {"test": f"Not lower by more than {self.num(self.m)}", "t": self.t_low, "df": self.df, "p": self.p_low}
        high = {"test": f"Not higher by more than {self.num(self.m)}", "t": self.t_high, "df": self.df, "p": self.p_high}
        return [*([low] if self.side != "higher" else []), *([high] if self.side != "lower" else []), {"test": "Any difference at all (two-sided)", "t": self.t, "df": self.df, "p": self.p_any}]

    def tables(self, res: Result, diff_label: str, d: float, d_note: str, notes: list[str]) -> None:
        kind = {2: "num", 3: "num3", 4: "num4"}.get(self.places, "auto")
        level = f"{self.alpha:g}".lstrip("0")
        res.table("Difference and margin", [col("diff_of", "", "text"), col("diff", "Mean difference", kind), col("se", "Std. error", kind), col("lo", f"{self.percent} CI from", kind), col("hi", "to", kind),
                                            col("margin", "Margin", kind), col("d", "Cohen's d", "num3")],
                  [{"diff_of": diff_label, "diff": self.est, "se": self.se, "lo": self.lo, "hi": self.hi, "margin": self.m, "d": d}], [d_note])
        res.table("Tests against the margin", [col("test", "", "text"), col("t", "t"), col("df", "df", "num1" if self.df % 1 else "int"), col("p", "p", "p")], self.rows(),
                  [(f"The two count as the same when both of the first two tests give p below {level}, which is when the {self.percent} interval lies inside the margin." if self.side == "both"
                    else f"The first test answers the question: p below {level} means that the {self.percent} interval stays on the right side of the margin."), *notes])

    def caution(self) -> str:
        """Said where the margin is wider than what is usually called a large
        difference, as nearly anything would count as the same."""
        if self.wide <= D_CUTS[2]:
            return ""
        return (f"The margin is {fmt_num(self.wide, 1) if self.wide < 100 else 'over 100'} standard deviations wide, and a difference of {D_CUTS[2]:g} is usually called large, so even things that are far apart would count as the same. "
                "Choose the smallest difference that would matter in practice.")

    def answer(self, a: str, b: str) -> str:
        """In everyday words. a and b: the two, as the sentence names them."""
        if self.side == "both":
            if self.beyond:
                return f"That gap is bigger than the {self.margin} you allowed, so they do not count as the same."
            if self.shown:
                return ("That gap is unlikely to be chance alone, but it is" if significant(self.p_any) else "That gap is") + f" small enough to count as the same, going by the {self.margin} you allowed."
            return f"This does not show that they are the same: the gap could be as big as {self.num(max(abs(self.lo), abs(self.hi)))}, and you allowed {self.margin}." + (" The gap itself is unlikely to be chance alone." if significant(self.p_any) else "")
        way, far = ("lower", -self.lo) if self.side == "lower" else ("higher", self.hi)
        if self.beyond:
            return f"{a} was {way} than {b} by more than the {self.margin} you allowed."
        if self.shown:
            return f"That shows that {a} is not {way} than {b} by more than the {self.margin} you allowed."
        return f"This does not show that {a} is close enough to {b}: it could be {way} by as much as {self.num(far)}, and you allowed {self.margin}."

    def formal(self, a: str, b: str) -> str:
        """As a report says it."""
        df = fmt_num(self.df, 1) if self.df % 1 else int(self.df)
        figures = f"mean difference = {self.num(self.est)}, {self.percent} CI [{self.num(self.lo)}, {self.num(self.hi)}], "
        if self.beyond:             # the tests here ask for the opposite, so the interval is what shows it
            figures += "which lies wholly outside the margin"
        else:
            figures += f"{self.kind}({df}) = {fmt_num(self.t_main)}, {fmt_p(self.p_main)}" + (" for the larger of the two one-sided tests" if self.side == "both" else ", one-sided")
        if self.side == "both":
            found = "differed by more than the margin of" if self.beyond else "were equivalent within a margin of" if self.shown else "were not shown to be equivalent within a margin of"
            said = f"{a} and {b} {found} {self.margin}"
        else:
            way = "lower" if self.side == "lower" else "higher"
            found = f"was {way}" if self.beyond else f"was not {way}" if self.shown else f"was not shown to be no {way}"
            said = f"{a} {found} than {b} by more than the margin of {self.margin}"
        return f"{said}: {figures}. A test of any difference at all gave {fmt_p(self.p_any)}."

    def chart(self, title: str, label: str, a: str, b: str, about: str, n: int, on: str = "") -> dict:
        ends = {"both": f"−{self.num(self.m)} to {self.num(self.m)}", "lower": f"−{self.num(self.m)} or more", "higher": f"{self.num(self.m)} or less"}[self.side]
        way = "lower" if self.side == "lower" else "higher"
        chart = dot_chart(title, [{"label": label, "est": self.est, "lo": self.lo, "hi": self.hi, "n": n}], x_label=f"Difference in {about}", decimals=self.places, ref={"value": 0, "label": "No difference"},
                          band={"lo": None if self.side == "higher" else -self.m, "hi": None if self.side == "lower" else self.m, "label": f"Margin: {ends}"}, level=round(100 * (1 - 2 * self.alpha)))
        if self.side == "both":
            headline = f"{a} and {b} differ by more than the margin{on}" if self.beyond else f"{a} and {b} are close enough to count as the same{on}" if self.shown else f"The gap between {a} and {b}{on} could be bigger than the margin"
            where = "lies outside" if self.beyond else "lies inside" if self.shown else "reaches past"
        else:
            headline = f"{a} is {way} than {b}{on} by more than the margin" if self.beyond else f"{a} is not {way} than {b}{on} by more than the margin" if self.shown else f"{a} could be {way} than {b}{on} by more than the margin"
            where = "lies outside" if self.beyond else "stays inside" if self.shown else "reaches past"
        return told(chart, headline=headline, n=n,
                    description=f"The difference in {about}, {label}, as a dot at {self.num(self.est)} with its {self.percent} confidence interval, {self.num(self.lo)} to {self.num(self.hi)}. "
                                f"The interval {where} the shaded margin ({ends}). A dashed line marks no difference.")


def code_tests(o: dict, tests: tuple[str, str]) -> str:
    return "".join(f"print({t})\n" for t, side in zip(tests, ("lower", "higher")) if o["side"] in ("both", side))


@procedure(
    "equivalence_independent", "compare", "Equivalence test, two groups", "Are two groups close enough to count as the same?",
    slots=[Slot("vars", "What you measured", measures=MEASURE, max=None), Slot("by", "Groups to compare", measures=CAT, types=("number", "text"))],
    options=[Opt("group1", "First group (leave empty if there are only two)", "text", "", levels_of="by"), Opt("group2", "Second group", "text", "", levels_of="by"), *SETTINGS],
    about="Shows that two groups are alike, which a t-test that finds no difference does not. You say how big a difference would still count as the same, and it tests whether the real difference is smaller than that.",
)
def equivalence_independent(ctx, slots, o):
    res = Result("Equivalence test, two groups")
    by, pair = slots["by"][0], None
    for name in res.each(slots["vars"], ctx.short):
        df = ctx.frame([name, by], numeric=[name])
        a, b = two_groups(ctx, df, by, o["group1"], o["group2"])
        pair = pair or (plain_code(a), plain_code(b))
        df = df[df[by].isin([a, b])]
        x1, x2 = df.loc[df[by] == a, name].to_numpy(dtype="float64"), df.loc[df[by] == b, name].to_numpy(dtype="float64")
        if min(len(x1), len(x2)) < 2:
            res.notice(f"{name}: each group needs at least two cases.", "warn")
            continue
        if np.ptp(x1) == 0 and np.ptp(x2) == 0:
            res.notice(f"{name}: every case in each group has the same value, so there is nothing for a test to work with.", "warn")
            continue
        la, lb = f"“{ctx.vlabel(by, a)}”", f"“{ctx.vlabel(by, b)}”"
        rows = sorted(group_table(ctx, df, name, by, ctx.weighted), key=lambda r: r["_level"] != a)
        (m1, s1), (m2, s2) = ((r["mean"], r["sd"]) for r in rows)
        d, _ = cohens_d(m1, m2, s1, s2, len(x1), len(x2))
        pooled = math.sqrt(((len(x1) - 1) * s1 ** 2 + (len(x2) - 1) * s2 ** 2) / (len(x1) + len(x2) - 2))
        if ctx.weighted:
            fit = fit_ols(df[name].to_numpy(dtype="float64"), np.column_stack([np.ones(len(df)), (df[by] == a).to_numpy(dtype="float64")]), ctx.w(df))
            j = Judged(fit.beta[1], fit.se[1], fit.df_resid, pooled, o, "design-based t")
            note = "With a weight on, the difference is tested by a weighted regression with standard errors that allow for the weighting (R: survey::svyttest)."
        else:
            v1, v2 = s1 ** 2 / len(x1), s2 ** 2 / len(x2)
            j = Judged(m1 - m2, math.sqrt(v1 + v2), (v1 + v2) ** 2 / (v1 ** 2 / (len(x1) - 1) + v2 ** 2 / (len(x2) - 1)), pooled, o, "Welch's t")
            note = "Welch's version of each test, which does not assume that the two groups are equally spread."
        res.table(f"{ctx.label(name)} by {ctx.short(by)}", [col("group", ctx.short(by), "text"), col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error")], rows, [weights_note(ctx, len(df))])
        diff_label = f"{la} minus {lb}"
        j.tables(res, diff_label, d, "Cohen's d is the difference divided by the two groups' pooled standard deviation.", [note])
        res.plain(f"On average, {ctx.short(name)} was {j.num(m1)} for {la} and {j.num(m2)} for {lb}. {j.answer(la, lb)}")
        if j.caution():
            res.notice(j.caution(), "warn")
        res.sentence(f"On {ctx.short(name)}, " + j.formal(f"{la} (M = {j.num(m1)}, SD = {j.num(s1)})", f"{lb} (M = {j.num(m2)}, SD = {j.num(s2)})"))
        if o["chart"]:
            res.chart(j.chart(f"{ctx.short(name)}: the difference against the margin", diff_label, la, lb, f"mean {ctx.short(name, 40)}", len(df), on=f" on {ctx.short(name, 40)}"))
    n0 = slots["vars"][0]
    margin = f"margin = {o['margin']!r}" + (" * (((len(a) - 1) * a.var() + (len(b) - 1) * b.var()) / (len(a) + len(b) - 2)) ** 0.5" if o["units"] == "sd" else "")
    res.code = ctx.code_intro(slots["vars"] + [by]) + (
        f"from scipy import stats\na, b = [df.loc[df[{by!r}] == g, {n0!r}].dropna() for g in {pair!r}]\n{margin}\n"
        + code_tests(o, ("stats.ttest_ind(a + margin, b, equal_var=False, alternative='greater')", "stats.ttest_ind(a - margin, b, equal_var=False, alternative='less')")))
    return res


@procedure(
    "equivalence_paired", "compare", "Equivalence test, paired", "Are two measures of the same people close enough to count as the same?",
    slots=[Slot("first", "First measure", measures=MEASURE), Slot("second", "Second measure", measures=MEASURE)],
    options=SETTINGS,
    about="Shows that two occasions or two measures are alike for the same people, which a paired t-test that finds no difference does not. You say how big a difference would still count as the same.",
)
def equivalence_paired(ctx, slots, o):
    res = Result("Equivalence test, paired")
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
    j = Judged(dd["mean"], dd["se"], dd["dof"], dd["sd"], o, "t")
    first, second = ctx.short_pair(a, b)
    res.table("Paired statistics", [col("variable", "", "text"), col("n", "N", "int"), col("mean", "Mean"), col("sd", "Std. deviation"), col("se", "Std. error")],
              [{"variable": first, **da}, {"variable": second, **db}], [weights_note(ctx, len(df))])
    sa, sb = ctx.short_pair(a, b, 30)
    j.tables(res, f"{sa} − {sb}", dd["mean"] / dd["sd"], "Cohen's d here is the mean difference divided by the standard deviation of the differences, and so is a margin in standard deviations.",
             ["With a weight on, the mean difference and its standard error are the survey estimates." if ctx.weighted else ""])
    res.plain(f"For the same {fmt_n(len(diff))} cases, the average was {j.num(da['mean'])} for {first} and {j.num(db['mean'])} for {second}. {j.answer(first, second)}")
    if j.caution():
        res.notice(j.caution(), "warn")
    res.sentence(j.formal(f"{first} (M = {j.num(da['mean'])}, SD = {j.num(da['sd'])})", f"{second} (M = {j.num(db['mean'])}, SD = {j.num(db['sd'])})"))
    if o["chart"]:
        res.chart(j.chart(f"{sa} and {sb}: the difference against the margin", " minus ".join(ctx.short_pair(a, b, 24)), sa, sb, "means", len(diff)))
    margin = f"margin = {o['margin']!r}" + (" * diff.std()" if o["units"] == "sd" else "")
    res.code = ctx.code_intro([a, b]) + (
        f"from scipy import stats\npair = df[[{a!r}, {b!r}]].dropna()\ndiff = pair[{a!r}] - pair[{b!r}]\n{margin}\n"
        + code_tests(o, ("stats.ttest_1samp(diff, -margin, alternative='greater')", "stats.ttest_1samp(diff, margin, alternative='less')")))
    return res
