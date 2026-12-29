"""Plan and combine: power and sample size (needs no file), meta-analysis of
studies, and propensity score matching."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import optimize, stats

from .. import studies
from ..datasets import Problem
from ..happened import treated_of
from ..models import build_design, fit_glm, must_vary
from ..results import Result, chance, col, fmt_n, fmt_num, fmt_p, forest_chart, in_a_line, line_chart, scatter_chart, significant, size_word, told
from . import Opt, Slot, procedure
from .sketch import target, terms
from .predict import binary_outcome

NUM = ("scale", "ordinal")


# ---------------------------------------------------------------- power

TESTS = {
    "ttest_ind": ("Two separate groups (independent t-test)", "Cohen's d", (0.2, 0.5, 0.8), "in each group"),
    "ttest_paired": ("One group, or the same people twice (one-sample or paired t-test)", "Cohen's d", (0.2, 0.5, 0.8), "in all"),
    "anova": ("Three or more groups (one-way ANOVA)", "Cohen's f", (0.1, 0.25, 0.4), "in each group"),
    "correlation": ("A correlation", "r", (0.1, 0.3, 0.5), "in all"),
    "proportions": ("Two proportions", "Cohen's h", (0.2, 0.5, 0.8), "in each group"),
    "chisquare": ("A chi-square test", "Cohen's w", (0.1, 0.3, 0.5), "in all"),
}


def power_of(test: str, es: float, n: float, alpha: float, k: int = 3, df: int = 1, ratio: float = 1.0) -> float:
    """Power of a two-sided test, by the noncentral distributions (as R's pwr)."""
    es = abs(es)
    if test == "ttest_ind":
        n2 = n * ratio
        dfree = n + n2 - 2
        nc = es * math.sqrt(n * n2 / (n + n2))
        tc = stats.t.ppf(1 - alpha / 2, dfree)
        return float(stats.nct.sf(tc, dfree, nc) + stats.nct.cdf(-tc, dfree, nc))
    if test == "ttest_paired":
        dfree = n - 1
        nc = es * math.sqrt(n)
        tc = stats.t.ppf(1 - alpha / 2, dfree)
        return float(stats.nct.sf(tc, dfree, nc) + stats.nct.cdf(-tc, dfree, nc))
    if test == "anova":
        df1, df2 = k - 1, k * (n - 1)
        return float(stats.ncf.sf(stats.f.ppf(1 - alpha, df1, df2), df1, df2, es * es * k * n))
    if test == "correlation":
        tc = stats.t.ppf(1 - alpha / 2, n - 2)
        rc = math.sqrt(tc * tc / (tc * tc + n - 2))
        zr = math.atanh(es) + es / (2 * (n - 1))
        zrc = math.atanh(rc)
        return float(stats.norm.cdf((zr - zrc) * math.sqrt(n - 3)) + stats.norm.cdf((-zr - zrc) * math.sqrt(n - 3)))
    if test == "proportions":
        n2 = n * ratio
        z = es * math.sqrt(n * n2 / (n + n2))
        zc = stats.norm.ppf(1 - alpha / 2)
        return float(stats.norm.sf(zc - z) + stats.norm.cdf(-zc - z))
    if test == "chisquare":
        return float(stats.ncx2.sf(stats.chi2.ppf(1 - alpha, df), df, n * es * es))
    raise Problem("That test is not offered.")


def solve_n(test, es, power, alpha, **kw) -> float:
    lo = {"ttest_ind": 2.0001, "ttest_paired": 2.0001, "anova": 2.0001, "correlation": 4.0001, "proportions": 2.0, "chisquare": 1.0}[test]
    f = lambda n: power_of(test, es, n, alpha, **kw) - power
    if f(lo) >= 0:
        return lo
    hi = 16.0
    while f(hi) < 0:
        hi *= 2
        if hi > 1e9:
            raise Problem("An effect that small would need more than a billion cases.")
    return float(optimize.brentq(f, lo, hi, xtol=1e-10))


def power_of_whole(test: str, es: float, k: float, worth: float, alpha: float, groups: int = 3, ratio: float = 1.0) -> float:
    """Power where whole classes, practices or villages are allocated: k in
    each group, each worth so many separate cases. What is compared is their
    averages, so it is how many of them there are that counts for the t and F
    (Donner and Klar 2000), and not how many people are in them."""
    if test == "anova":
        df1, df2 = groups - 1, groups * (k - 1)
        return float(stats.ncf.sf(stats.f.ppf(1 - alpha, df1, df2), df1, df2, es * es * groups * k * worth))
    dfree = k * (1 + ratio) - 2
    nc = abs(es) * math.sqrt(k * worth * ratio / (1 + ratio))
    tc = stats.t.ppf(1 - alpha / 2, dfree)
    return float(stats.nct.sf(tc, dfree, nc) + stats.nct.cdf(-tc, dfree, nc))


def _whole_code(test, es, worth, alpha, k, given) -> str:
    if test == "anova":
        body = f"    df1, df2 = {given['groups'] - 1}, {given['groups']} * (k - 1)\n    return stats.ncf.sf(stats.f.ppf(1 - {alpha}, df1, df2), df1, df2, effect**2 * {given['groups']} * k * worth)\n"
    else:
        ratio = given["ratio"]
        body = (f"    df, nc = k * {1 + ratio:g} - 2, effect * np.sqrt(k * worth * {ratio:g} / {1 + ratio:g})\n    t = stats.t.ppf(1 - {alpha} / 2, df)\n"
                "    return stats.nct.sf(t, df, nc) + stats.nct.cdf(-t, df, nc)\n")
    return (f"import numpy as np\nfrom scipy import stats\n\neffect = {es:.6g}\nworth = {worth:.6g}  # separate cases that one class or practice is worth: its size / (1 + (size - 1) * ICC)\n\n"
            f"def power(k):  # k classes or practices in each group\n{body}\nprint(power({k}))\n")


def solve_whole(test, es, worth, power, alpha, **kw) -> int:
    """The fewest classes in each group that give the power."""
    f = lambda k: power_of_whole(test, es, k, worth, alpha, **kw) >= power
    lo, hi = 1, 2
    while not f(hi):
        lo, hi = hi, hi * 2
        if hi > 1e8:
            raise Problem("An effect that small would need more than a hundred million of them.")
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if f(mid) else (mid, hi)
    return hi


def solve_effect(test, n, power, alpha, **kw) -> float:
    return least_effect(lambda es: power_of(test, es, n, alpha, **kw), power, 0.999999 if test == "correlation" else 50.0)


def least_effect(power_at, power: float, top: float = 50.0) -> float:
    f = lambda es: power_at(es) - power
    lo, hi = 1e-9, 0.01
    while True:                                  # power rises with the effect: step up until it is reached
        v = f(min(hi, top))
        if v == v and v >= 0:
            break
        if hi >= top or v != v:
            raise Problem("With so few cases no effect could be detected with that power.")
        lo, hi = hi, hi * 1.25
    return float(optimize.brentq(f, lo, min(hi, top), xtol=1e-12))


@procedure(
    "power", "plan", "Power and sample size", "How many cases does a study need, or how much could it detect?",
    slots=[],
    options=[Opt("test", "The test you plan", "select", "ttest_ind", tuple((k, v[0]) for k, v in TESTS.items())),
             Opt("solve", "Work out", "select", "n", (("n", "How many cases I need"), ("power", "The power I would have"), ("effect", "The smallest effect I could detect"))),
             Opt("effect", "Effect size expected", "number", 0.5, min=0.0001, max=50, show_if={"solve": ["n", "power"]}, hint="d: 0.2 small, 0.5 medium, 0.8 large. f: 0.1, 0.25, 0.4. r and w: 0.1, 0.3, 0.5"),
             Opt("p1", "Or, for two proportions: the first share", "number", None, min=0, max=100, share=True, show_if={"test": "proportions"}, hint="0.3 and 30 both mean 30%"), Opt("p2", "and the second share", "number", None, min=0, max=100, share=True, show_if={"test": "proportions"}),
             Opt("n", "Cases (in each group, or in all for one group, a correlation or chi-square)", "number", 50, min=3, max=10_000_000, show_if={"solve": ["power", "effect"]}),
             Opt("power", "Power wanted", "number", 0.8, min=0.05, max=0.9999, show_if={"solve": ["n", "effect"]}), Opt("alpha", "Significance level", "number", 0.05, min=0.0001, max=0.5),
             Opt("groups", "Number of groups (ANOVA)", "number", 3, min=2, max=50, show_if={"test": "anova"}), Opt("df", "Degrees of freedom (chi-square)", "number", 1, min=1, max=1000, show_if={"test": "chisquare"}),
             Opt("ratio", "Second group's size as a multiple of the first", "number", 1, min=0.05, max=20, show_if={"test": ["ttest_ind", "proportions"]}),
             Opt("lost", "Share of cases you expect to lose", "number", 0, min=0, max=95, share=True, hint="Those who drop out, or whose answers cannot be used. 0.2 and 20 both mean 20%"),
             Opt("whole", "Whole classes, practices or villages are allocated", "check", False, show_if={"test": ["ttest_ind", "proportions", "anova"]}, hint="Rather than each person separately. People in the same one are alike, so the study needs more of them"),
             Opt("size", "Cases in each class, practice or village", "number", 20, min=2, max=100_000, show_if={"whole": True, "test": ["ttest_ind", "proportions", "anova"]}),
             Opt("icc", "How alike the cases in one are (ICC)", "number", 0.05, min=0, max=1, show_if={"whole": True, "test": ["ttest_ind", "proportions", "anova"]}, hint="0 for no more alike than anybody else. Often 0.01 to 0.05 for the health of people in one practice, and 0.1 to 0.2 for the test scores of pupils in one school"),
             Opt("deff", "Design effect", "number", 1, min=1, max=50, hint="1 for a simple random sample. A weighted survey is worth fewer cases than it has: cases divided by effective sample size, often 1.3 to 2 for a national survey")],
    weights="none", needs_file=False, split=False,
    about="Works out the sample size, the power or the smallest detectable effect for the commonest tests (two-sided), allowing for a survey's design effect, for cases that are lost, and for whole classes or practices that are allocated together, if you say so.",
)
def power(ctx, slots, o):
    test = o["test"]
    title, es_name, cuts, where = TESTS[test]
    alpha = o["alpha"]
    kw = {}
    if test == "anova":
        kw["k"] = int(o["groups"])
    if test == "chisquare":
        kw["df"] = int(o["df"])
    if test in ("ttest_ind", "proportions"):
        kw["ratio"] = float(o["ratio"])
    es = float(o["effect"])
    if test == "proportions" and o["p1"] is not None and o["p2"] is not None:
        if o["p1"] == o["p2"]:
            raise Problem("The two shares are the same, so there is no difference to detect.")
        es = abs(2 * math.asin(math.sqrt(o["p1"])) - 2 * math.asin(math.sqrt(o["p2"])))
    if test == "correlation" and o["solve"] != "effect" and es >= 1:
        raise Problem("A correlation must be below 1.")
    res = Result("Power and sample size")
    n, pw = float(o["n"]), float(o["power"])
    # A design effect: the cases of a weighted or clustered survey are worth cases / deff equally weighted
    # ones, so the tests' own sums are done on that many and the cases to collect are that many times more.
    deff = float(o.get("deff") or 1.0)
    lost = float(o.get("lost") or 0.0)
    whole, size = bool(o.get("whole")) and test in ("ttest_ind", "proportions", "anova"), int(o.get("size") or 1)
    left = 1 - lost
    if whole:                   # what one class is worth in separate cases, once some of it is lost
        held = max(1.0, size * left)
        spread = 1 + (held - 1) * float(o["icc"])
        worth = held / (deff * spread)
        given = {"groups": kw["k"]} if test == "anova" else {"ratio": kw["ratio"]}
        strength = lambda n, es: power_of_whole(test, es, n / size, worth, alpha, **given)
    else:
        strength = lambda n, es: power_of(test, es, n * left / deff, alpha, **kw)
    if o["solve"] == "n":
        if whole:
            n = solve_whole(test, es, worth, pw, alpha, **given) * size
        else:
            n = math.ceil(solve_n(test, es, pw, alpha, **kw) * deff / left - 1e-9)
        achieved = strength(n, es)
    else:
        if whole:
            if n < 2 * size:
                raise Problem(f"With {size:,} cases in each class or practice, {n:,.0f} in a group is fewer than two of them, and what they differ by cannot be told from what the groups do. Allow for at least two in each group.")
            n = float(n // size * size)
        if o["solve"] == "power":
            pw = achieved = strength(n, es)
        else:
            es = least_effect(lambda e: strength(n, e), pw) if whole else solve_effect(test, n * left / deff, pw, alpha, **kw)
            achieved = pw
    allows = [f"a design effect of {deff:g}"] * (deff != 1) + [f"an ICC of {float(o['icc']):g}"] * whole + [f"{100 * lost:g}% lost"] * (lost > 0)
    allowing = f", allowing for {in_a_line(allows)}" if allows else ""
    groups = kw.get("k", 2 if test in ("ttest_ind", "proportions") else 1)
    n2 = math.ceil(n * kw.get("ratio", 1.0) - 1e-9) if test in ("ttest_ind", "proportions") else None
    if whole and n2 is not None:
        n2 = math.ceil(n / size * kw["ratio"] - 1e-9) * size
    total = n + n2 if n2 is not None else n * groups if test == "anova" else n
    rows = [{"what": "Test", "value": title}, {"what": f"Effect size ({es_name})", "value": f"{es:.4g} ({size_word(es, cuts)})"}, {"what": "Significance level (two-sided)", "value": f"{alpha:g}"},
            {"what": "Power", "value": f"{achieved:.4f}"}, {"what": f"Cases {where}", "value": f"{n:,.0f}" + (f" and {n2:,.0f}" if n2 is not None and n2 != n else "")}, {"what": "Cases in total", "value": f"{total:,.0f}"}]
    if test == "anova":
        rows.insert(1, {"what": "Groups", "value": str(groups)})
    if test == "chisquare":
        rows.insert(1, {"what": "Degrees of freedom", "value": str(kw["df"])})
    if test == "proportions" and o["p1"] is not None and o["p2"] is not None:
        rows.insert(1, {"what": "Shares compared", "value": f"{o['p1']:g} and {o['p2']:g}"})
    notes = ["Two-sided tests. Effect sizes follow Cohen's conventions; the label (small, medium, large) is a rule of thumb, not a law."]
    if deff != 1:
        rows += [{"what": "Design effect", "value": f"{deff:g}"}, {"what": f"Effective sample size {where}", "value": f"{n * left / deff:,.0f}"}]
        notes.append("The design effect is the cases divided by their effective sample size: the cases counted are the ones to collect, and the power is that of the effective sample size.")
    if whole:
        k2 = n2 / size if n2 is not None else n / size
        rows += [{"what": "Classes, practices or the like in each group", "value": f"{n / size:,.0f}" + (f" and {k2:,.0f}" if k2 != n / size else "")}, {"what": "Cases in each of those", "value": f"{size:,}"}, {"what": "ICC", "value": f"{float(o['icc']):g}"},
                 {"what": "Design effect of allocating them as a whole", "value": f"{spread:.3g}"}]
        notes.append("What is compared is the average of each class or practice, so the test's degrees of freedom are of how many of those there are (Donner and Klar). It takes them to be about the same size: uneven ones need a few more.")
    if lost:
        rows += [{"what": "Share lost", "value": f"{100 * lost:g}%"}, {"what": f"Cases left {where}", "value": f"{n * left:,.0f}"}]
    res.table("Result", [col("what", "", "text"), col("value", "", "text")], rows, notes)
    shows = f"{min(round(achieved * 100), 99)} times in 100"
    if o["solve"] == "n":
        res.plain((f"You need {n / size:,.0f} classes, practices or the like in {f'the first group and {k2:,.0f} in the second' if k2 != n / size else 'each group'}, with {size:,} cases in each: {total:,.0f} cases in all" if whole else
                   f"You need {n:,.0f} cases {where}".rstrip() + (f", {total:,.0f} in all" if total != n else "")) + (f", which leaves {total * left:,.0f} once {100 * lost:g}% are lost" if lost else "") + f". If what you are looking for is there and as large as you said, a study that big would show it {shows}.")
        res.sentence(f"To detect an effect of {es_name} = {es:.3g} with {pw * 100:.0f}% power at the {alpha:g} level, the study needs " + (f"{n / size:,.0f} classes, practices or the like {where}, of {size:,} cases each: " if whole and k2 == n / size else "") + f"{n:,.0f} cases {where}" + (f" ({total:,.0f} in total)" if total != n else "") + f"{allowing}; that gives {achieved * 100:.1f}% power.")
    elif o["solve"] == "power":
        res.plain(f"If what you are looking for is there and as large as you said, a study with {n:,.0f} cases {where}".rstrip() + f" would show it {shows}" + (". Most people aim for at least 80, so this one could easily miss it." if achieved < 0.8 else "."))
        res.sentence(f"With {n:,.0f} cases {where}{allowing}, a study has {achieved * 100:.1f}% power to detect an effect of {es_name} = {es:.3g} at the {alpha:g} level" + (", short of the usual 80%." if achieved < 0.8 else "."))
    else:
        res.plain(f"With {n:,.0f} cases {where}".rstrip() + f", the smallest effect the study would show {shows} is {es_name} = {es:.3g}. A smaller one would show less often.")
        res.sentence(f"With {n:,.0f} cases {where}{allowing} and {pw * 100:.0f}% power at the {alpha:g} level, the smallest effect the study could detect is {es_name} = {es:.3g} (a {size_word(es, cuts)} effect).")
    top = max(n * 2.5, 20)
    start = 2 * size if whole else {"correlation": 5, "chisquare": 2}.get(test, 3) * deff / left
    grid = np.unique(np.linspace(start, max(top, start + 1), 60).round())
    grid = grid[grid >= start]
    goal = 80.0 if o["solve"] == "power" else pw * 100
    goal_name = "80%, the usual aim" if o["solve"] == "power" else f"{goal:.0f}%, the power wanted"
    here = [{"series": "Power", "x": float(n), "y": achieved * 100, "label": f"{n:,.0f} cases: {achieved * 100:.1f}%"}]
    res.chart(told(line_chart("Power by sample size", [float(g) for g in grid], [{"name": "Power", "values": [100 * strength(float(g), es) for g in grid]}, {"name": goal_name, "values": [goal] * len(grid), "dashed": True}],
                         x_label=f"Cases {where}", y_label="Power", numeric_x=True, suffix="%", decimals=0, studio=False, y_min=0, y_max=100, points=here),
                   (f"The smallest effect {n:,.0f} cases {where} could detect is {es_name} = {es:.3g}" if o["solve"] == "effect"
                    else f"{n:,.0f} cases {where} give {achieved * 100:.1f}% power"),
                   f"The power to detect {es_name} = {es:.3g} at the {alpha:g} level for each number of cases {where} from {grid[0]:,.0f} to {grid[-1]:,.0f}, with a dashed line at {goal_name}. The point marks {n:,.0f} cases."))
    sm = {"ttest_ind": f"TTestIndPower().solve_power(effect_size={es:.4g}, nobs1=None, alpha={alpha}, power={pw}, ratio={kw.get('ratio', 1.0)})", "ttest_paired": f"TTestPower().solve_power(effect_size={es:.4g}, nobs=None, alpha={alpha}, power={pw})",
          "anova": f"FTestAnovaPower().solve_power(effect_size={es:.4g}, nobs=None, alpha={alpha}, power={pw}, k_groups={kw.get('k', 3)})  # total cases", "proportions": f"NormalIndPower().solve_power(effect_size={es:.4g}, nobs1=None, alpha={alpha}, power={pw}, ratio={kw.get('ratio', 1.0)})",
          "chisquare": f"GofChisquarePower().solve_power(effect_size={es:.4g}, nobs=None, alpha={alpha}, power={pw}, n_bins={kw.get('df', 1) + 1})", "correlation": f"NormalIndPower().solve_power(effect_size=np.arctanh({es:.4g}), nobs1=None, alpha={alpha}, power={pw}, ratio=0) + 3  # Fisher z approximation"}[test]
    res.code = f"import numpy as np\nfrom statsmodels.stats.power import FTestAnovaPower, GofChisquarePower, NormalIndPower, TTestIndPower, TTestPower\nprint({sm})\n" + (
        f"# With a design effect of {deff:g}: the cases to collect are {deff:g} times the cases this gives.\n" if deff != 1 else "") + (
        f"# With {100 * lost:g}% lost: divide the cases by {left:g}.\n" if lost else "")
    if whole:
        res.code = _whole_code(test, es, worth, alpha, int(n // size), given)
    return res


# ---------------------------------------------------------------- meta-analysis

def meta(y: np.ndarray, v: np.ndarray, method: str = "reml", few: bool = False) -> dict:
    """Pool study effects y with sampling variances v. method: fixed, dl
    (DerSimonian-Laird) or reml. few: allow for how much the studies vary
    being a guess from few of them (Hartung and Knapp 2001; Sidik and Jonkman
    2002), with t in place of the normal and never a narrower standard error."""
    k = len(y)
    w = 1 / v
    mu_f = float(np.sum(w * y) / np.sum(w))
    Q = float(np.sum(w * (y - mu_f) ** 2))
    c = float(np.sum(w) - np.sum(w ** 2) / np.sum(w))
    tau2 = max(0.0, (Q - (k - 1)) / c) if c > 0 else 0.0
    if method == "reml":
        for _ in range(1000):
            wi = 1 / (v + tau2)
            mu = np.sum(wi * y) / np.sum(wi)
            new = max(0.0, float(np.sum(wi ** 2 * ((y - mu) ** 2 - v)) / np.sum(wi ** 2) + 1 / np.sum(wi)))
            if abs(new - tau2) < 1e-12:
                tau2 = new
                break
            tau2 = new
    if method == "fixed":
        tau2_used = 0.0
    else:
        tau2_used = tau2
    wi = 1 / (v + tau2_used)
    est = float(np.sum(wi * y) / np.sum(wi))
    se = float(math.sqrt(1 / np.sum(wi)))
    few = few and method != "fixed" and k > 2             # from two studies nothing can be said of how much they vary
    if few:
        se *= math.sqrt(max(1.0, float(np.sum(wi * (y - est) ** 2)) / (k - 1)))
    away = stats.t(k - 1) if few else stats.norm
    z, reach = est / se, float(away.ppf(0.975)) if few else 1.959964
    s2 = (k - 1) * np.sum(w) / (np.sum(w) ** 2 - np.sum(w ** 2)) if k > 1 else float("nan")
    i2 = 100 * tau2 / (tau2 + s2) if k > 1 and (tau2 + s2) > 0 else 0.0
    out = {"k": k, "est": est, "se": se, "z": z, "df": k - 1 if few else None, "p": float(2 * away.sf(abs(z))), "lo": est - reach * se, "hi": est + reach * se, "Q": Q, "Q_df": k - 1, "Q_p": float(stats.chi2.sf(Q, k - 1)) if k > 1 else None,
           "tau2": tau2, "tau": math.sqrt(tau2), "I2": float(i2), "H2": float((tau2 + s2) / s2) if k > 1 else None, "weights": wi / wi.sum() * 100}
    if method != "fixed" and k > 2:
        half = reach * math.sqrt(tau2 + se * se)
        out.update(pi_lo=est - half, pi_hi=est + half)
    return out


def egger(y: np.ndarray, v: np.ndarray) -> dict | None:
    """Egger's regression test for funnel-plot asymmetry (the weighted
    regression of the effect on its standard error)."""
    k = len(y)
    if k < 3:
        return None
    se = np.sqrt(v)
    X = np.column_stack([np.ones(k), se])
    w = 1 / v
    xtwx_inv = np.linalg.inv(X.T @ (w[:, None] * X))
    b = xtwx_inv @ X.T @ (w * y)
    resid = y - X @ b
    s2 = float(np.sum(w * resid ** 2) / (k - 2))
    t = b[1] / math.sqrt(s2 * xtwx_inv[1, 1])
    return {"t": float(t), "df": k - 2, "p": float(2 * stats.t.sf(abs(t), k - 2)), "slope": float(b[1])}


@procedure(
    "meta_analysis", "plan", "Meta-analysis", "What do several studies say when put together?",
    slots=[Slot("effect", "Each study's effect size", measures=("scale",)), Slot("se", "Its standard error", measures=("scale",)), Slot("study", "Study name", measures=("nominal", "ordinal", "scale"), types=("text", "number", "date"), min=0)],
    options=[Opt("model", "Model", "select", "reml", (("reml", "Random effects (REML): studies estimate different true effects"), ("dl", "Random effects (DerSimonian-Laird)"), ("fixed", "Common effect: one true effect"))),
             Opt("few", "Allow for how few studies there are (Hartung-Knapp)", "check", True, show_if={"model": ["reml", "dl"]}, hint="How much the studies differ is itself a guess, and a poor one from a handful. Without this the interval is too narrow"),
             Opt("exp", "The effects are logs of ratios (odds, risk or hazard ratios): show the ratios", "check", False), Opt("corr", "The effects are Fisher's z: show the correlations", "check", False), Opt("chart", "Forest and funnel plots", "check", True)],
    weights="ignored", split=False,
    about="One row per study. Pools the effects by inverse-variance weighting, measures how much the studies disagree (Q, I squared, tau squared) and checks the funnel plot for asymmetry.",
)
def meta_analysis(ctx, slots, o):
    e_name, s_name = slots["effect"][0], slots["se"][0]
    lab = slots["study"][0] if slots["study"] else None
    res = Result("Meta-analysis")
    df = ctx.frame([e_name, s_name] + ([lab] if lab else []), numeric=[e_name, s_name])
    y, se = df[e_name].to_numpy(dtype="float64"), df[s_name].to_numpy(dtype="float64")
    if np.any(se <= 0):
        raise Problem(f"{ctx.short(s_name)} has standard errors of zero or below.")
    k = len(y)
    if k < 2:
        raise Problem("A meta-analysis needs at least two studies.")
    if k > 2000:
        raise Problem("This takes up to 2,000 studies.")
    labels = [str(ctx.vlabel(lab, v)) if not hasattr(v, "strftime") else v.strftime("%Y-%m-%d") for v in df[lab]] if lab else [f"Study {i + 1}" for i in range(k)]
    v = se ** 2
    m, plain_m = meta(y, v, o["model"], bool(o["few"])), meta(y, v, o["model"])
    if o["exp"] and max(float(np.max(np.abs(y) + 2 * se)), *(abs(m.get(x, 0.0)) for x in ("lo", "hi", "pi_lo", "pi_hi"))) > 700:
        raise Problem(f"{ctx.short(e_name)} is too large to be the log of a ratio. Turn off “show the ratios”, or take its log first with Compute a variable under Change.")
    if o["exp"] and o["corr"]:
        raise Problem("The effects are logs of ratios or they are Fisher's z, and not both. Untick one.")
    tr = (lambda x: math.exp(x)) if o["exp"] else (lambda x: math.tanh(x)) if o["corr"] else (lambda x: x)
    named = studies.on_their_own_scale(ctx.label(e_name))
    unit = (named if named and "ratio" in named else "ratio").capitalize() if o["exp"] else "Correlation" if o["corr"] else named.capitalize() if named and "ratio" not in named and named != "correlation" else "Effect"
    srows = [{"study": labels[i], "est": tr(y[i]), "lo": tr(y[i] - 1.959964 * se[i]), "hi": tr(y[i] + 1.959964 * se[i]), "w": float(m["weights"][i])} for i in range(k)]
    res.table("Studies", [col("study", "", "text"), col("est", unit), col("lo", "95% CI from"), col("hi", "to"), col("w", "Weight", "pct")], srows if k <= 200 else srows[:200], [f"{k} studies." + (" The first 200 are listed." if k > 200 else "")])
    if not o["exp"] and named and "ratio" in named:
        res.notice(f"{ctx.short(e_name)} is on a scale of logs, where 0 is no difference. Tick “show the ratios” to have {named}s, where 1 is.")
    model_name = {"reml": "Random effects (REML)", "dl": "Random effects (DerSimonian-Laird)", "fixed": "Common effect"}[o["model"]]
    prow = {"model": model_name, "est": tr(m["est"]), "lo": tr(m["lo"]), "hi": tr(m["hi"]), "z": m["z"], "df": m["df"], "p": m["p"]}
    pcols = [col("model", "", "text"), col("est", f"Pooled {unit.lower()}"), col("lo", "95% CI from"), col("hi", "to"), *([col("z", "t"), col("df", "df", "int")] if m["df"] else [col("z", "z")]), col("p", "p", "p")]
    if "pi_lo" in m:
        prow.update(pi_lo=tr(m["pi_lo"]), pi_hi=tr(m["pi_hi"]))
        pcols += [col("pi_lo", "95% prediction interval from"), col("pi_hi", "to")]
    res.table("Pooled result", pcols, [prow], ["The prediction interval is where the true effect of a new, similar study would be expected to fall." if "pi_lo" in m else "", "Standard error of the pooled log ratio: " + f"{m['se']:.4f}." if o["exp"] else f"Standard error = {m['se']:.4f}.",
              f"The interval allows for how few studies there are (Hartung and Knapp), as one from {k} cannot say well how much studies differ. Without that it would be {fmt_num(tr(plain_m['lo']))} to {fmt_num(tr(plain_m['hi']))}." if m["df"] else ""])
    res.table("Do the studies agree?", [col("Q", "Q"), col("Q_df", "df", "int"), col("Q_p", "p", "p"), col("I2", "I squared", "pct"), col("tau2", "Tau squared", "num4"), col("tau", "Tau", "num4"), col("H2", "H squared")], [{kk: m[kk] for kk in ("Q", "Q_df", "Q_p", "I2", "tau2", "tau", "H2")}],
              ["I squared is the share of the variation between studies that is real disagreement, not chance: about 25% is low, 50% moderate, 75% high."])
    eg = egger(y, v)
    if eg and k >= 10:
        res.table("Funnel plot asymmetry (Egger's test)", [col("t", "t"), col("df", "df", "int"), col("p", "p", "p")], [{kk: eg[kk] for kk in ("t", "df", "p")}], ["A significant result suggests small studies report different effects from large ones, which publication bias can cause."])
    elif eg:
        res.notice("Egger's test for funnel-plot asymmetry needs about ten studies to mean anything, so it is not shown.")
    hetero = "low" if m["I2"] < 40 else "moderate" if m["I2"] < 60 else "substantial" if m["I2"] < 75 else "considerable"
    res.plain(f"Put together, the {fmt_n(k)} studies point to {'an' if unit[0] in 'AEIOU' else 'a'} {unit.lower()} of {fmt_num(tr(m['est']))}, and it could be anything from {fmt_num(tr(m['lo']))} to {fmt_num(tr(m['hi']))}. {chance(m['p'], 'effect')} "
              + ("The studies agree well with one another." if hetero == "low" else "The studies differ among themselves by more than chance would give." if significant(m["Q_p"]) else "The studies differ somewhat among themselves."))
    res.sentence(f"Across {k} studies the pooled {unit.lower()} was {fmt_num(tr(m['est']))} (95% CI {fmt_num(tr(m['lo']))} to {fmt_num(tr(m['hi']))}), {'t(' + str(m['df']) + ')' if m['df'] else 'z'} = {fmt_num(m['z'])}, {fmt_p(m['p'])}"
                 f"{', a significant effect' if significant(m['p']) else ', not significant'}. Disagreement between studies was {hetero} (I² = {m['I2']:.0f}%, Q({m['Q_df']}) = {fmt_num(m['Q'])}, {fmt_p(m['Q_p'])}).")
    if o["chart"]:
        frows = [{"label": r["study"], "est": r["est"], "lo": r["lo"], "hi": r["hi"], "weight": r["w"]} for r in srows[:60]] + [{"label": f"Pooled: {model_name[0].lower() + model_name[1:]}", "est": tr(m["est"]), "lo": tr(m["lo"]), "hi": tr(m["hi"]), "summary": True}]
        res.chart(told(forest_chart("Forest plot", frows, x_label=f"{unit} with 95% confidence interval" + (" (log scale)" if o["exp"] else ""), ref=1.0 if o["exp"] else 0.0, log=bool(o["exp"])),
                       f"Across {k} studies the pooled {unit.lower()} was {fmt_num(tr(m['est']))}" if significant(m["p"]) else f"No clear pooled {unit.lower()} across the {k} studies",
                       f"Each study's {unit.lower()} with its 95% confidence interval" + (", the first 60 of them," if k > 60 else "") + f" and the pooled result at the foot, against a line at {1 if o['exp'] else 0} for no effect."
                       f" Disagreement between studies was {hetero} (I² = {m['I2']:.0f}%).", n=k, n_label="studies"))
        top = float(se.max())
        res.chart(told(scatter_chart("Funnel plot", y, se, x_label="Effect" + (" (log ratio)" if o["exp"] else ""), y_label="Standard error", labels=labels,
                                lines=[{"name": "Pooled", "points": [[m["est"], 0.0], [m["est"], top]]}, {"name": "95% limits", "points": [[m["est"] - 1.959964 * top, top], [m["est"], 0.0], [m["est"] + 1.959964 * top, top]]}]) | {"flip_y": True},
                       ("Small studies reported different effects from large ones" if significant(eg["p"]) else "No clear sign that small studies differ from large ones") if eg and k >= 10
                       else "How each study's effect sits against its precision",
                       "Each study's effect against its standard error, the most precise at the top. Without small-study bias the points form a symmetrical funnel around the pooled effect."
                       + ("" if eg and k >= 10 else " With fewer than ten studies the shape says little."), n=k, n_label="studies"))
    tau = {"fixed": "", "dl": "w = 1 / v\nq = (w * (y - (w * y).sum() / w.sum()) ** 2).sum()\ntau2 = max(0, (q - len(y) + 1) / (w.sum() - (w ** 2).sum() / w.sum()))  # DerSimonian and Laird\n",
           "reml": "for _ in range(500):  # REML\n    w = 1 / (v + tau2)\n    pooled = (w * y).sum() / w.sum()\n    tau2 = max(0, (w ** 2 * ((y - pooled) ** 2 - v)).sum() / (w ** 2).sum() + 1 / w.sum())\n"}[o["model"]]
    res.code = ctx.code_intro([e_name, s_name]) + (f"d = df[[{e_name!r}, {s_name!r}]].dropna()\ny, v = d[{e_name!r}], d[{s_name!r}] ** 2\ntau2 = 0.0  # how much the true effects vary between studies\n{tau}"
                                                   "w = 1 / (v + tau2)\npooled = (w * y).sum() / w.sum()\nse = w.sum() ** -0.5\n"
                                                   + ("se *= max(1, (w * (y - pooled) ** 2).sum() / (len(y) - 1)) ** 0.5  # Hartung and Knapp, and never narrower\n" if m["df"] else "")
                                                   + "print('pooled effect', pooled, 'standard error', se, 'tau squared', tau2)\n") + ("print('as a ratio', np.exp((w * y).sum() / w.sum()))\n" if o["exp"] else "print('as a correlation', np.tanh((w * y).sum() / w.sum()))\n" if o["corr"] else "")
    return res


# ---------------------------------------------------------------- propensity score matching

def smd(x: np.ndarray, t: np.ndarray, sd: float) -> float:
    return float((x[t].mean() - x[~t].mean()) / sd) if sd > 0 else 0.0



def greedy_matches(tps: np.ndarray, cps: np.ndarray, cal: float) -> list[tuple[int, int]]:
    """One-to-one nearest-neighbour matching without reuse: each treated
    score in turn (tps, in the order given) takes the nearest control score
    still free (cps), if it is within cal. Of two equally near, the control
    that comes first in cps. Returns (treated position, control position)
    pairs.

    The controls are sorted once, and the nearest free one on each side is
    found by binary search with taken places skipped (union-find), so this
    takes n log n time rather than a scan of every control for every treated
    case, which took over a minute on 300,000 cases (#32)."""
    m = len(cps)
    order = np.argsort(cps, kind="stable")             # equal scores stay in their first order
    s = cps[order]
    right = list(range(m + 1))                         # right[i] leads to the first free place >= i (m: none)
    left = list(range(m + 1))                          # left[i + 1] leads to the last free place <= i, plus one (0: none)

    def find(parent, i):
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:
            parent[i], i = root, parent[i]
        return root

    def first_free_from(i):
        return find(right, i)

    def last_free_to(i):
        return find(left, i + 1) - 1

    pairs, taken = [], 0
    for k, p in enumerate(tps):
        if taken == m:
            break
        pos = int(np.searchsorted(s, p, side="left"))
        best = None
        r = first_free_from(pos)
        if r < m:
            best = r
        lft = last_free_to(pos - 1)
        if lft >= 0:
            lft = first_free_from(int(np.searchsorted(s, s[lft], side="left")))   # the first free of its equal scores
            if best is None:
                best = lft
            else:
                dl, dr = abs(s[lft] - p), abs(s[best] - p)
                if dl < dr or (dl == dr and order[lft] < order[best]):
                    best = lft
        if best is not None and abs(s[best] - p) <= cal:
            pairs.append((k, int(order[best])))
            right[best] = best + 1
            left[best + 1] = best
            taken += 1
    return pairs

@procedure(
    "propensity", "plan", "Propensity score matching", "Can a treated group be compared fairly with an untreated one that looks like it?",
    slots=[Slot("treatment", "Treated or not (two categories)", measures=("nominal", "ordinal", "scale"), types=("number", "text")), Slot("covariates", "Things to balance that are measures", measures=NUM, min=0, max=None),
           Slot("factors", "Things to balance that are groups", measures=("nominal", "ordinal"), types=("number", "text"), min=0, max=None), Slot("outcome", "Outcome to compare afterwards", measures=NUM, min=0)],
    options=[Opt("treated", "Category that is “treated” (empty: read from the words, or the higher one)", "text", "", levels_of="treatment"), Opt("caliper", "Closest match allowed, in standard deviations of the score (0 for any)", "number", 0.2, min=0, max=5),
             Opt("save", "Make a new file of the matched cases", "check", False), Opt("chart", "Chart of balance before and after", "check", True)],
    weights="ignored", split=False,
    about="Estimates each case's chance of being treated from the things you name, pairs every treated case with the untreated case whose chance is nearest (one to one, without reuse), and shows how alike the two groups then are.",
    one_of=[(("covariates", "factors"), "Name at least one thing to balance.")],
)
def propensity(ctx, slots, o):
    t_name, covs, factors = slots["treatment"][0], slots["covariates"], slots["factors"]
    out_name = slots["outcome"][0] if slots["outcome"] else None
    if not covs and not factors:
        raise Problem("Name at least one thing to balance.")
    res = Result("Propensity score matching")
    df = ctx.frame([t_name] + covs + factors + ([out_name] if out_name else []), numeric=covs + ([out_name] if out_name else []))
    must_vary(ctx, df, [out_name] if out_name else [])
    y, yes, no = binary_outcome(ctx, df, t_name, o["treated"], treated_of)
    t = y.astype(bool)
    n1, n0 = int(t.sum()), int((~t).sum())
    if min(n1, n0) < 5:
        raise Problem("Each of the two groups needs at least five cases.")
    d = build_design(ctx, df, factors=factors, covariates=covs)
    f = fit_glm(y, d.X, "logit")
    ps = f.mu
    order = np.argsort(-ps[t], kind="stable")                    # treated cases, highest score first
    treated_idx, control_idx = np.nonzero(t)[0][order], np.nonzero(~t)[0]
    cal = float(o["caliper"]) * float(ps.std(ddof=1)) if o["caliper"] > 0 else math.inf
    pairs = [(treated_idx[k], control_idx[j]) for k, j in greedy_matches(ps[treated_idx], ps[control_idx], cal)]
    if len(pairs) < 3:
        raise Problem("Almost no treated case has an untreated case close enough to match. Widen the closest match allowed, or balance on fewer things.")
    mt, mc = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
    matched = np.zeros(len(df), dtype=bool)
    matched[mt] = matched[mc] = True
    res.table("Cases", [col("group", "", "text"), col("all", "All", "int"), col("matched", "Matched", "int"), col("left", "Left unmatched", "int")], [
        {"group": f"Treated ({yes})", "all": n1, "matched": len(pairs), "left": n1 - len(pairs)}, {"group": f"Untreated ({no})", "all": n0, "matched": len(pairs), "left": n0 - len(pairs)}],
        [f"One-to-one nearest-neighbour matching on the propensity score, without reuse" + (f", within {o['caliper']:g} standard deviations of the score." if o["caliper"] > 0 else ".")])
    brows = []
    cols_ = [("Propensity score", ps)] + [(d.names[j], d.X[:, j]) for j in range(1, d.p)]
    for label, x in cols_:
        sd_t = float(x[t].std(ddof=1))
        before = smd(x, t, sd_t)
        after = float((x[mt].mean() - x[mc].mean()) / sd_t) if sd_t > 0 else 0.0
        brows.append({"term": label, "t_before": float(x[t].mean()), "c_before": float(x[~t].mean()), "smd_before": before, "t_after": float(x[mt].mean()), "c_after": float(x[mc].mean()), "smd_after": after})
    res.table("Balance", [col("term", "", "text"), col("t_before", "Treated mean"), col("c_before", "Untreated mean, all"), col("smd_before", "Standardised difference before", "num3"), col("c_after", "Untreated mean, matched"), col("smd_after", "Standardised difference after", "num3")], brows,
              ["Standardised differences are in standard deviations of the treated group. After matching they should be below about 0.1."])
    worst = max(abs(r["smd_after"]) for r in brows[1:]) if len(brows) > 1 else abs(brows[0]["smd_after"])
    first = max(abs(r["smd_before"]) for r in brows[1:] or brows)
    if worst > first and worst >= 0.1:
        res.notice("Matching left the two groups less alike than they were, so do not go by the matched figures. " + (f"There are more treated cases ({n1:,}) than untreated ones ({n0:,}) to match them to: ask for a closer match, or swap which group counts as treated." if n1 > n0 else "Ask for a closer match, or balance on other things."), "warn")
    text = f"{len(pairs):,} of {n1:,} treated cases were matched to an untreated case. The largest standardised difference {'fell' if worst < first else 'went'} from {first:.2f} to {worst:.2f}" + (", so the matched groups are well balanced." if worst < 0.1 else ", so some imbalance remains.")
    beside = f"{fmt_n(len(pairs))} of the {fmt_n(n1)} cases of “{yes}” were each set beside a case of “{no}” " + ("that is like it on the rest." if worst < 0.1 else "chosen to be like it on the rest, but the two sets still differ, so what is found between them may come from that.")
    if out_name:
        yv = df[out_name].to_numpy(dtype="float64")
        diff = yv[mt] - yv[mc]
        se = diff.std(ddof=1) / math.sqrt(len(diff))
        tval = diff.mean() / se if se > 0 else float("nan")
        p = float(2 * stats.t.sf(abs(tval), len(diff) - 1))
        h = stats.t.ppf(0.975, len(diff) - 1) * se
        raw = yv[t].mean() - yv[~t].mean()
        res.table(f"Outcome: {ctx.short(out_name, 40)}", [col("what", "", "text"), col("treated", "Treated mean"), col("control", "Untreated mean"), col("diff", "Difference"), col("lo", "95% CI from"), col("hi", "to"), col("t", "t"), col("p", "p", "p")], [
            {"what": "Before matching (all cases)", "treated": float(yv[t].mean()), "control": float(yv[~t].mean()), "diff": float(raw)},
            {"what": "After matching (pairs)", "treated": float(yv[mt].mean()), "control": float(yv[mc].mean()), "diff": float(diff.mean()), "lo": float(diff.mean() - h), "hi": float(diff.mean() + h), "t": tval, "p": p}],
            ["The matched difference is tested as a paired t-test. It estimates the effect on the treated, if everything that matters has been balanced."])
        spare = set(np.round(ps[~t & ~matched], 12).tolist())                 # scores that an untreated case left over has too
        tied = sum(s in spare for s in np.round(ps[mc], 12).tolist())
        if tied >= 0.1 * len(pairs):
            res.notice(f"For {tied:,} of the {len(pairs):,} pairs there were other untreated cases exactly as near, and the first in the file was taken. Others would balance the groups just as well and give {ctx.short(out_name, 40)} a somewhat different gap, so do not lean on a small one. Balancing on more things, or on a measure in finer steps, leaves fewer ties.")
        beside += f" Between those pairs, {ctx.short(out_name, 40)} was {fmt_num(abs(diff.mean()))} {'higher' if diff.mean() > 0 else 'lower'} for “{yes}”. {chance(p)}"
        text += f" Among matched pairs, {ctx.short(out_name, 40)} was {fmt_num(abs(diff.mean()))} {'higher' if diff.mean() > 0 else 'lower'} for the treated ({fmt_p(p)}), against a raw gap of {fmt_num(raw)}."
    res.plain(beside)
    res.sentence(text)
    if o["chart"]:
        from ..results import bar_chart

        worst = max(brows, key=lambda r: abs(r["smd_after"]))
        res.chart(told(bar_chart("Standardised differences before and after matching", [r["term"] for r in brows], [{"name": "Before", "values": [abs(r["smd_before"]) for r in brows]}, {"name": "After", "values": [abs(r["smd_after"]) for r in brows]}], y_label="Absolute standardised difference", decimals=2, horizontal=True) | {"bounds": [0.1], "bounds_name": "0.1, usually taken as balanced"},
                       f"Every variable was balanced after matching (largest difference {fmt_num(abs(worst['smd_after']))})" if abs(worst["smd_after"]) < 0.1
                       else f"{worst['term']} was still out of balance after matching ({fmt_num(abs(worst['smd_after']))})",
                       f"How far apart the treated and untreated cases were on the propensity score and each of the {len(brows) - 1} variable{'s' if len(brows) > 2 else ''}, in standard deviations, before and after matching."
                       " Below 0.1 is usually taken as balanced.", n=2 * len(pairs)))
    if o["save"]:
        full = ctx.files.read_frame(ctx.meta)
        keep = full.loc[df.index[np.r_[mt, mc]]].copy()
        keep["Pair_"] = np.r_[np.arange(len(pairs)), np.arange(len(pairs))] + 1.0
        keep["Propensity_"] = ps[np.r_[mt, mc]]
        known = {v["name"]: v for v in ctx.meta["variables"]}
        known["Pair_"] = {"label": "Matched pair number", "measure": "nominal"}
        known["Propensity_"] = {"label": "Propensity score", "measure": "scale"}
        res.new_file = {"name": f"{ctx.meta.get('name', 'File')} (matched)", "frame": keep.sort_values("Pair_", kind="stable").reset_index(drop=True), "known": known}
    use = [t_name] + covs + factors + ([out_name] if out_name else [])
    res.unsaid.append("the matching, and what follows from it")
    res.code = ctx.code_intro(use) + (f"import statsmodels.formula.api as smf\nd = df.dropna(subset={use!r}).copy()\nd['treated'] = (d[{t_name!r}] == {target(df[t_name], t)}).astype(int)\n"
                                      f"d['score'] = smf.logit('treated ~ {terms(covs, factors, ctx.against)}', d).fit().predict()\nprint(d.groupby('treated')['score'].describe())\n")
    return res
