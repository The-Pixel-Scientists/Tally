"""Predict: regression models of every usual kind, mixed models, GEE,
mediation and moderation."""

from __future__ import annotations

import math
import warnings
from contextlib import contextmanager

import numpy as np
import pandas as pd
from scipy import stats
from scipy.special import expit

from .. import survey
from ..datasets import Problem
from ..happened import control_of, told_of
from ..models import FAMILIES, NOUGHT, SEPARATED, auc, build_design, check_settled, fit_glm, fit_linear, fit_mixed, freedom_together, fit_multinomial, fit_ordinal, fit_ols, mixed_predicted, left_by, must_leave_some, must_vary, roc_points, vif
from ..results import Result, a_step, as_said, one_more, so_much_more, bar_chart, chance, col, fmt_effect, fmt_n, fmt_num, fmt_p, few_pct, fit_band, forest_chart, format_value, histogram, in_a_line, in_step, line_chart, residual_check, scatter_chart, significant, size_word, told
from . import ONE_PREDICTOR, WEIGHT_COL as W, Opt, Slot, cut_short, procedure, short_decimal
from .sketch import clustered, clustered_sketch, literal, target, terms
from .describe import weights_note
from .together import TOGETHER, chosen, interaction_note, told_together

CAT = ("nominal", "ordinal")
NUM = ("scale", "ordinal")
PREDICTORS = [Slot("covariates", "Predictors that are measures", measures=NUM, min=0, max=None, hint="Numbers, such as age or a score"),
              Slot("factors", "Predictors that are groups", measures=CAT, types=("number", "text"), min=0, max=None, most=50, hint="Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group")]
R2_CUTS = (0.02, 0.13, 0.26)


@contextmanager
def naming_groups(ctx, df, y: np.ndarray, groups: list[str], covariates: list[str], said: tuple[str, str] | None = None, together=()):
    """Where a model has no finite answer, the group that is why, if there
    is one: with every case of a group on one side, or with a count of
    nought, there is nothing to say how far off the others it is. said: the
    names of a 0 and a 1 of the outcome; without them it is a count."""
    try:
        yield
    except Problem as e:
        if "no finite answer" not in str(e):
            raise
        found = []
        for name in groups + covariates:
            if df[name].nunique() > (50 if name in groups else 2):
                continue
            levels, before = ctx.levels(name, df[name]), len(found)
            for level in levels:
                of = y[(df[name] == level).to_numpy()]
                if np.ptp(of) == 0 and (said or of[0] == 0):
                    found.append((name, ctx.vlabel(name, level), len(of), said[int(of[0])] if said else "0"))
            if len(found) - before == len(levels):
                raise Problem(f"Which group of {ctx.short(name)} a case is in settles the outcome: within each, every case has the same answer. That leaves nothing to model, so take {ctx.short(name)} out.", spare=[name]) from None
        if not found:
            for a, b in together:
                for (x, z), at in (df.groupby([a, b], observed=True).indices.items() if {a, b} <= set(groups) else ()):
                    if np.ptp(y[at]) == 0 and (said or y[at][0] == 0):
                        raise Problem(f"{'All ' + fmt_n(len(at)) + ' cases' if len(at) > 1 else 'The one case'} with both “{ctx.vlabel(a, x)}” for {ctx.short(a)} and “{ctx.vlabel(b, z)}” for {ctx.short(b)} {'have' if len(at) > 1 else 'has'} "
                                      f"“{said[int(y[at][0])] if said else '0'}” for the outcome, so how the two work together has no finite answer. Take them out of the box for two that may work together, or combine some groups.") from None
            raise
        name, level, n, answer = min(found, key=lambda x: x[2])
        more = f" The same is true of {in_a_line([f'“{l}” of {ctx.short(m, 40)}' for m, l, *_ in found if (m, l) != (name, level)], 3)}." if len(found) > 1 else ""
        raise Problem(f"{'All ' + fmt_n(n) + ' cases' if n > 1 else 'The one case'} with “{level}” for {ctx.short(name)} {'have' if n > 1 else 'has'} “{answer}” for the outcome, so the model has no finite answer for that group.{more} Combine it with another group, or leave those cases out.") from None


def need_predictors(slots):
    if not slots["covariates"] and not slots["factors"]:
        raise Problem("Add at least one predictor.")
    both = set(slots["covariates"]) & set(slots["factors"])
    if both:
        raise Problem(f"{sorted(both)[0]} is in both predictor boxes; put it in one.")


# What a regression can add to its predictors: a cluster for its standard
# errors, and fixed effects. models.py says how each is worked out.
MODEL_EXTRAS = [
    Slot("cluster", "Cluster for the standard errors", types=("number", "text"), min=0, max=1,
         hint="Cases from one cluster are alike, such as pupils in a school or people in a country. The standard errors then allow for it"),
    Slot("fixed", "Fixed effects", types=("number", "text"), min=0, max=3,
         hint="Groups whose own level is taken out, such as country or year. Each group gets its own intercept, which is not listed"),
]
MOST_CELLS = 40_000_000         # cases times columns the negative binomial model may hold when its fixed effects are dummies


def cases_note(ctx, n: int) -> str:
    """Under a model's table of its cases when a survey weight is on: N
    counts the cases, and the percentages are the weighted shares."""
    if not ctx.weighted:
        return ""
    return f"Weighted by {ctx.weight_words()}: N is the number of cases and the percentages are weighted; {n:,} cases were used."


def shares(codes: np.ndarray, w, k: int) -> np.ndarray:
    """The percentage of the cases in each of k categories, weighted when w is given."""
    totals = np.bincount(codes, weights=None if w is None else np.asarray(w, dtype="float64"), minlength=k).astype("float64")
    return 100 * totals / totals.sum()



def large_units(df, covs: list[str]) -> str:
    """A line for the sketch when a predictor runs to large numbers: Tally evens predictors out before it fits
    them, and statsmodels' own optimiser, given them as they are, can stop short of the answer."""
    large = [c for c in covs if df[c].std() > 100]
    return f"# {' and '.join(large)}: divide by 1,000 or so first, as this fit can stop short with large numbers\n" if large else ""


def reference_note(d, skip=()) -> str:
    named = [f for f in d.factors if f not in skip]
    return "Each group is compared with its reference group: " + "; ".join(f"{d.short[f]} = {d.labels[f][d.reference[f]]}" for f in named) + "." if named else ""


def model_extras(ctx, slots, outcome: str, predictors: list[str]) -> tuple[str | None, list[str]]:
    """The cluster and the fixed effects a regression was given, checked."""
    cluster = (slots.get("cluster") or [None])[0]
    fixed = list(slots.get("fixed") or [])
    for name in fixed + ([cluster] if cluster else []):
        if name == outcome:
            raise Problem(f"{name} is the outcome, so it cannot also be a cluster or a fixed effect.")
    both = set(fixed) & set(predictors)
    if both:
        raise Problem(f"{sorted(both)[0]} is a predictor and a fixed effect; put it in one box. As a fixed effect its groups are allowed for but not listed.")
    return cluster, fixed


def model_weights(ctx, df, cluster: str | None):
    """How a model's standard errors are to be worked out, from the file's
    weight and the model's own cluster: (weights, cluster codes, a line for
    the result). With a survey weight the cluster joins the sampling design
    in place of the file's own; without one it gives clustered (CR1)
    standard errors."""
    if ctx.weighted:
        note = ctx.design_note(cluster) if cluster else ""
        return ctx.w(df, cluster), None, note + (" (R: survey::svyglm with these clusters.)" if note else "")
    if not cluster:
        return None, None, ""
    codes = pd.factorize(df[cluster])[0]
    return None, codes, (f"Standard errors are clustered by {ctx.short(cluster, 40)} ({len(np.unique(codes)):,} clusters), so cases from one cluster may be alike. "
                         "They are the CR1 kind (Stata: vce(cluster); R: sandwich::vcovCL), which needs a fair number of clusters, 30 or more, to be trusted.")


def fixed_columns(d, fixed: list[str]) -> set[int]:
    """The columns of a design that are fixed effects, and with them the
    intercept, which is then only the first group's own level. They are
    fitted and not listed. Only the negative binomial model holds its fixed
    effects this way; the others sweep them out (models.fit_glm, absorbed)."""
    if not fixed:
        return set()
    if d.X.size > MOST_CELLS:
        raise Problem(f"With these fixed effects the negative binomial model has {d.X.shape[1]:,} columns for {d.X.shape[0]:,} cases, which is more than can be fitted here. "
                      "Use the Poisson model, which has no such limit (with a cluster, its standard errors allow for counts that vary more than Poisson expects), or fewer cases.")
    return {0} | {c for t in d.terms if t.kind == "factor" and t.vars[0] in fixed for c in t.cols}


def _whole(f, d) -> np.ndarray:
    """The coefficients in the places the design has them: with fixed effects
    the fit has no intercept, as each group has its own."""
    return f.beta if len(f.beta) >= d.p else np.concatenate([[0.0], f.beta])


def _whole_cov(f, d) -> np.ndarray:
    return f.cov if f.cov.shape[0] >= d.p else np.pad(f.cov, ((1, 0), (1, 0)))


def fit_with_fixed(ctx, df, y, fam: str, w, codes, factors, covs, fixed, offset=None, together=()):
    """A model with fixed effects, fitted without a dummy for any group.
    Returns the design of the listed predictors, the fit, what to list (its
    names in the order of the fit's coefficients) and the columns tested
    together: all of them."""
    d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
    names = d.names[1:]
    f = fit_glm(y, d.X[:, 1:], fam, w, offset, cluster=codes, absorbed=[pd.factorize(df[v])[0] for v in fixed], names=names)
    return d, f, type("Listed", (), {"names": names}), list(range(len(names)))


def fixed_note(ctx, df, fixed: list[str]) -> str:
    if not fixed:
        return ""
    return ("Fixed effects: " + " and ".join(f"{ctx.short(f, 40)} ({df[f].nunique():,} groups)" for f in fixed)
            + ". Each group has its own intercept, fitted but not listed, so every B compares cases within the same group.")


def varying_groups(ctx, df, y: np.ndarray, fixed: list[str], what: str) -> tuple[pd.DataFrame, np.ndarray, str]:
    """A fixed effect for a group where every case has the same outcome
    has no finite answer, and such a group says nothing about the
    predictors. Those cases are left out, as Stata and R's fixest do."""
    keep = np.ones(len(df), dtype=bool)
    while True:
        before = int(keep.sum())
        for f in fixed:
            g = pd.Series(y[keep]).groupby(df[f].to_numpy()[keep])
            flat = g.transform("max") == g.transform("min") if what == "the same outcome" else g.transform("max") == 0
            keep[np.flatnonzero(keep)[flat.to_numpy()]] = False
        if int(keep.sum()) == before:
            break
    gone = len(df) - int(keep.sum())
    if not gone:
        return df, y, ""
    if keep.sum() < 10:
        raise Problem(f"Hardly any fixed-effect group has cases with different outcomes, so there is nothing to estimate from.")
    return df[keep], y[keep], f"{gone:,} cases were left out: they are in fixed-effect groups where every case had {what}, which say nothing about the predictors."


def without_flat_groups(y: str, fixed: list[str], fam: str) -> str:
    """varying_groups, as the sketch has it."""
    keep = f"d.groupby(g)[{y!r}].transform('max') > 0" if fam in ("poisson", "negbin") else f"d.groupby(g)[{y!r}].transform('nunique') > 1"
    return (f"for _ in range(len(d)):  # leave out the groups whose cases all have the same outcome, until there are none\n    before = len(d)\n    for g in {fixed!r}:\n        d = d[{keep}]\n"
            "    if len(d) == before:\n        break\n")


def binary_outcome(ctx, df, name, event, usual=told_of):
    """The 0/1 outcome and the labels of its two categories. usual: which of
    the two it is about when nobody has said; the higher where the words do
    not tell."""
    levels = ctx.levels(name, df[name])
    ctx.told_apart(name, levels)
    if len(levels) != 2:
        raise Problem(f"{ctx.short(name)} has {len(levels)} different values among the cases used, and this needs an outcome with exactly two (yes or no). Recode it into two groups first, under Data, Change.")
    by_words = usual([ctx.vlabel(name, l) for l in levels])
    target = levels[1 if by_words is None else by_words]
    if str(event).strip():
        match = [l for l in levels if str(event).strip().lower() in (str(l).lower(), ctx.vlabel(name, l).lower())]
        if not match:
            raise Problem(f"{ctx.short(name)} has no category “{event}”.")
        target = match[0]
    other = [l for l in levels if l != target][0]
    return (df[name] == target).to_numpy(dtype="float64"), ctx.vlabel(name, target), ctx.vlabel(name, other)


def ratios(name: str, b: float, lo: float, hi: float) -> dict:
    """An odds, rate or hazard ratio and its interval. Of a dose in grams
    such as 0.00002, one whole gram more is so far past them all that its
    ratio is past what a number can hold; by_steps tells it for a step there is."""
    held = lambda x: math.exp(x) if x <= 700 else math.inf
    return {"exp": held(b), "exp_lo": held(lo), "exp_hi": held(hi), "_log": (b, lo, hi)}


def coefficient_rows(d, f, exp: bool = False, std: np.ndarray | None = None, vifs: np.ndarray | None = None, hidden=()) -> list[dict]:
    """One row for each coefficient. d: anything with .names in the order
    of the fit's coefficients. hidden: columns fitted but not listed."""
    rows = []
    for j, name in enumerate(d.names):
        if j in hidden:
            continue
        stat, p = f.test(j) if hasattr(f, "test") else f.t_test(j)
        lo, hi = f.ci(j)
        row = {"term": name, "b": f.beta[j], "se": f.se[j], "stat": stat, "p": p, "lo": lo, "hi": hi}
        if exp and name != "(Intercept)":
            row.update(ratios(name, f.beta[j], lo, hi))
        if std is not None and j > 0:
            row["beta"] = std[j]
        if vifs is not None and j > 0:
            row["vif"] = vifs[j - 1]
        rows.append(row)
    return rows


def fmt_ratio(r) -> str:
    return fmt_effect(r, about=1.0, small=0.01) if r > 0.1 else fmt_effect(r)


def changed(ratio: float) -> str:
    """A ratio as a change: "12% higher", or "12 times as high" where a percentage would be in the thousands."""
    if ratio >= 10:
        return f"{fmt_effect(ratio, 0)} times as high"
    return f"{fmt_effect(abs(ratio - 1) * 100, 0, small=1.0)}% {'higher' if ratio >= 1 else 'lower'}"


def by_steps(d, rows) -> list[dict]:
    """The rows of a model of ratios, with the ratio of a predictor in large
    or small units told for a step anybody could speak of. One pound more of
    turnover multiplies the odds by 1.00000010, which a table and a chart
    show as 1.000, no matter how clear the link is; each 1,000,000 more
    multiplies them by 1.10. "more" says the step; a group, and a predictor
    of which one more is something, stay as they are."""
    out = []
    for r in rows:
        x = taken(d, r["term"]) if r.get("_log") else None
        step, more = a_step(x) if x is not None and r["term"] != "(Intercept)" else (1.0, "")
        if r.get("_log") and max(r["_log"]) * step > 700:
            raise Problem(f"{r['term']}: its ratio is too large to work out, as it is where a group has hardly any cases of one answer. Take it out, or combine it with another group.")
        out.append(r if step == 1 else {**r, "more": more, **{k: math.exp(max(-700.0, step * at)) for k, at in zip(("exp", "exp_lo", "exp_hi"), r["_log"])}} if r.get("_log") else r)
    return out


def steps_note(d, rows, ratio_name: str) -> str:
    """What the ratios of predictors in large units come to, under a table that has them for one more unit."""
    told_of = [f"{r['term']}, {r['more']}: {fmt_ratio(r['exp'])}" + (f" (95% CI {fmt_ratio(r['exp_lo'])} to {fmt_ratio(r['exp_hi'])})" if r.get("exp_lo") and r.get("exp_hi") else "")
               for r in by_steps(d, rows) if r.get("more")]
    much = any(r.get("_log") and max(map(abs, r["_log"])) > 50 for r in rows)
    return f"One more unit is {'far more than any case differs by' if much else 'very little here'}, so the {ratio_name.lower()} is also given for {'less' if much else 'more'} of it. " + ". ".join(told_of) + "." if told_of else ""


def ratios_chart(d, rows, ratio_name: str, what: str, n: int, *, of: str = "") -> dict:
    """A forest plot of a model's ratios, and what it shows in words."""
    rows = by_steps(d, rows)
    return told(forest_chart(f"{ratio_name}s with 95% confidence intervals", [{"label": f"{r['term']}, {r['more']}" if r.get("more") else r["term"], "est": r["exp"], "lo": r["exp_lo"], "hi": r["exp_hi"]} for r in rows if "exp" in r and r["exp_hi"] < 1e6],
                             x_label=f"{ratio_name}{of} (log scale)", ref=1.0, log=True), **ratio_words(rows, ratio_name, what, n))


def effects_sentence(d, rows, key="b", outcome="", exp=False, limit=6) -> str:
    """Which predictors matter, in plain words."""
    said = []
    for r in by_steps(d, rows) if exp else rows:
        if r["term"] == "(Intercept)" or not significant(r["p"]):
            continue
        if exp:
            ratio = r["exp"]
            change = changed(ratio)
            said.append(f"{r['term']} ({change}{' for ' + r['more'] if r.get('more') else ''}, ratio {fmt_ratio(ratio)}, {fmt_p(r['p'])})")
        else:
            said.append(f"{r['term']} (B = {fmt_effect(r['b'])}, {fmt_p(r['p'])})")
    if not said:
        return "No single predictor was significant on its own."
    more = len(said) - limit
    return "Significant predictors: " + "; ".join(said[:limit]) + (f"; and {more} more" if more > 0 else "") + "."


def taken(d, name: str):
    """A predictor as the model took it, case by case, or None."""
    names = list(getattr(d, "names", None) or [])
    return np.asarray(d.X)[:, names.index(name)] if name in names else None


def only_one(rows, d) -> str:
    """The predictor of a model that has only one, or "" where there are more."""
    of = {f"{d.short[f]}: {d.labels[f][l]}": d.short[f] for f, levels in (getattr(d, "factors", None) or {}).items() for l in levels}
    names = {of.get(r["term"], r["term"]) for r in rows if r["term"] != "(Intercept)"}
    return names.pop() if len(names) == 1 else ""


def plain_link(rows, outcome: str, odds_of: str | None = None, d=None, times: bool = False, leans: tuple[str, str] | None = None, held: bool = False, whole: float | None = None) -> str:
    """Basic's words for a model's clearest single link (#275): the
    predictor with the largest test statistic among those clearer than
    chance, said as a change in the outcome (or in the odds of odds_of),
    others held steady. A group is said against the model's comparison
    group, which is what its term ("Region: South") means. times: the model
    multiplies the outcome, as with counts. leans: what is said of the cases
    where the predictor raises the outcome and where it lowers it, for a
    model whose figure is no amount of anything. A group of very few cases
    is never the clearest: the result says beside it that such a group is too
    uncertain to rely on. held: the model holds something
    steady that is not among the rows (fixed effects), so a single
    predictor is not said to stand alone. whole: the p of the model taken
    all together, as one link in twenty looks clear where nothing is linked."""
    alone = "" if held else only_one(rows, d)
    sig = [r for r in rows if r["term"] != "(Intercept)" and significant(r["p"]) and np.isfinite(r.get("stat", np.nan))]
    if not sig:
        return f"The link with {alone} is no clearer than chance would give." if alone else "No single thing in the model has a link clearer than chance would give."
    factors = getattr(d, "factors", None) or {}
    group_of = {f"{d.short[f]}: {d.labels[f][l]}": (f, l) for f, levels in factors.items() for l in levels}       # a variable's own label may have a colon in it
    thin = lambda f, l: bool({l, d.reference[f]} & getattr(d, "thin", {}).get(f, set()))
    firm = [r for r in sig if r["term"] not in group_of or not thin(*group_of[r["term"]])]
    if not firm:
        return "The only links clearer than chance would give are with groups of very few cases, too few to rely on."
    r = max(firm, key=lambda r: abs(r["stat"]))
    name, group, against = r["term"], None, "the comparison group"
    if r["term"] in group_of:
        f, l = group_of[r["term"]]
        name, group, against = d.short[f], d.labels[f][l], f"“{d.labels[f][d.reference[f]]}”"
    it, step, more = alone or "it", 1.0, ""
    if not group and not leans:
        called, step, more = one_more(name, taken(d, name))
        more = f"{more.removesuffix(' of it')} of {called}" if alone else more
        name = called
    if leans:
        said = f"“{group}” {leans[int(r['b'] < 0)]} than {against}" if group else f"cases higher on {it} {leans[int(r['b'] < 0)]}"
    elif times:
        change = changed(r["exp"] if step == 1 else math.exp(min(700.0, r["b"] * step)))
        said = f"{outcome} was {change} for “{group}” {'as' if r['exp'] >= 10 else 'than'} for {against}" if group else f"{more} goes with {outcome} {change}"
    elif odds_of is not None:
        ratio = r["exp"] if step == 1 else math.exp(min(700.0, r["b"] * step))
        change = changed(ratio)
        said = (f"the odds of “{odds_of}” were {change} for “{group}” {'as' if ratio >= 10 else 'than'} for {against}" if group
                else f"{more} goes with {change.removesuffix(' as high') + ' the' if ratio >= 10 else change} odds of “{odds_of}”")
    else:
        b = r["b"] * step
        what, say = as_said(outcome, lambda v: fmt_effect(v, 2 if v < 1000 else 0))
        size = say(abs(b))
        said = (f"{what} was {size} {'higher' if b > 0 else 'lower'} for “{group}” than for {against}" if group
                else f"{more} goes with {what} {size} {'higher' if b > 0 else 'lower'}")
    if alone:
        return f"{said if group and odds_of is None else said[0].upper() + said[1:]}."          # a sentence that starts with a variable's name keeps the name as it is
    return f"The clearest link is with {name}: {said}, other things held steady." + may_be_chance(whole)


def may_be_chance(whole: float | None) -> str:
    return "" if whole is None or not whole >= 0.05 else " Taken together, though, the things in this model tell no more than chance would, so that may be chance too."


def alike_said(ctx, cluster: str) -> str:
    return f" This allows for cases with the same {ctx.short(cluster, 40)} being alike."


# ---------------------------------------------------------------- linear

SAVE = "Save predicted values and residuals as new variables"
SAVE_HINT = "Two variables at the end of the file, for a chart, a check or another analysis: what the model says of each case, and the outcome less that."


def to_save(df, outcome: str, predicted, y, words: str = "Predicted") -> list[dict]:
    """What a model says of each case it used, and by how much that is out."""
    return [{"name": "Predicted", "label": f"{words} {outcome}", "measure": "scale", "values": pd.Series(np.asarray(predicted), index=df.index)},
            {"name": "Residual", "label": f"Residual: {outcome}, less what was predicted", "measure": "scale", "values": pd.Series(np.asarray(y) - np.asarray(predicted), index=df.index)}]


PREDICTED_HINT = "For up to three predictors that are measures: what the model predicts across the range of each, with every other predictor held at its average, and a shaded 95% confidence band."


@procedure(
    "regression_linear", "predict", "Linear regression", "Which things predict a measure, and by how much?",
    slots=[Slot("dependent", "Outcome (a measure)", measures=NUM)] + PREDICTORS + [TOGETHER] + MODEL_EXTRAS,
    options=[Opt("effects", "What each predictor goes with", "check", True, hint="How much higher or lower the outcome is for each, with 95% intervals: a group against the one it is compared with, and a measure for one standard deviation more of it. With one measure alone it is a scatter plot with the line."),
             Opt("robust", "Robust standard errors (HC3)", "check", False, hint="For errors more spread out in some cases than others, as in a model of countries with one row each"),
             Opt("diagnostics", "Checks: collinearity (VIF), Durbin-Watson, unusual cases", "check", True), Opt("chart", "Residual charts", "check", True),
             Opt("coefficients", "Coefficient plot with 95% intervals", "check", False, hint="Each predictor's standardised coefficient (Beta) with its interval, against a line at zero, so predictors in different units can be compared. With fixed effects it draws B instead."),
             Opt("predicted", "Predicted values across each measure, with 95% bands", "check", False, hint=PREDICTED_HINT + " Not with fixed effects."),
             Opt("save", SAVE, "check", False, hint=SAVE_HINT + " Without a weight or fixed effects, also the standardised residual and Cook's distance.")],
    about="Ordinary least squares with standardised coefficients, confidence intervals and the usual checks. With a weight on it is the survey-weighted regression with standard errors that allow for the weighting. "
          "It also takes a cluster for the standard errors, fixed effects, and robust (HC3) standard errors.",
    one_of=ONE_PREDICTOR,
)
def regression_linear(ctx, slots, o):
    need_predictors(slots)
    res = Result("Linear regression")
    y_name, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    cluster, fixed = model_extras(ctx, slots, y_name, covs + factors)
    together = chosen(ctx, slots, covs + factors)
    df = ctx.frame([y_name] + covs + factors + fixed + ([cluster] if cluster else []), numeric=[y_name] + covs)
    must_vary(ctx, df, [y_name])
    y = df[y_name].to_numpy(dtype="float64")
    w, codes, se_note = model_weights(ctx, df, cluster)
    d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
    p = d.p - 1
    # Robust (HC3) standard errors are for the model with nothing else to allow for an uneven spread: a weight's
    # and a cluster's standard errors are robust already, and with fixed effects the leverages are not at hand.
    robust = bool(o.get("robust")) and not ctx.weighted and codes is None and not fixed
    if o.get("robust") and not robust:
        why = ("with a weight on, the standard errors already allow for an uneven spread" if ctx.weighted else
               "the clustered standard errors already allow for an uneven spread" if codes is not None else "they are not offered with fixed effects")
        res.notice(f"Robust (HC3) standard errors were not used: {why}.")
    if fixed:
        f = fit_linear(y, d.X[:, 1:], w, cluster=codes, absorbed=[pd.factorize(df[v])[0] for v in fixed], names=d.names[1:])
        listed, tested = d.names[1:], list(range(p))
    else:
        f = fit_linear(y, d.X, w, cluster=codes, robust=robust)
        listed, tested = d.names, list(range(1, d.p))
    must_leave_some(ctx, y_name, y, f.resid)
    if robust:
        se_note = ("Standard errors are robust to an uneven spread of the errors (HC3; R: sandwich::vcovHC, Stata: vce(hc3)). "
                   "The coefficients are those of the usual model; only their standard errors, tests and intervals differ.")
    plain = not ctx.weighted and codes is None and not fixed and not robust      # the textbook model: sums of squares apply
    n = f.n
    F, q, dfe, pF = f.wald(tested)
    if plain:
        ssr = f.sst - f.sse
        F = (ssr / p) / f.sigma2
        pF = float(stats.f.sf(F, p, f.df_resid))
    summary = {"r": math.sqrt(max(f.r2, 0)), "r2": f.r2, "adj": 1 - (1 - f.r2) * (n - 1) / (n - f.k if fixed else n - d.p), "see": math.sqrt(f.sigma2), "F": F, "df1": p, "df2": f.df_resid, "p": pF, "n": n}
    cols = [col("r", "R", "num3"), col("r2", "R squared", "num3"), col("adj", "Adjusted R squared", "num3"), col("see", "Std. error of the estimate"), col("F", "F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p"), col("n", "N", "int")]
    notes = [weights_note(ctx, n)]
    within = None
    if fixed:
        within = 1 - f.sse / f.within if f.within > 0 else float("nan")
        summary["within"] = within
        cols = [c for c in cols if c["key"] != "r"]
        cols.insert(1, col("within", "R squared within groups", "num3"))
        notes.append("R squared counts what the fixed effects explain as well; R squared within groups is what the predictors explain of the variation left inside the groups.")
    if o["diagnostics"] and plain:
        dw = float(np.sum(np.diff(f.resid) ** 2) / f.sse)
        summary["dw"] = dw
        cols.append(col("dw", "Durbin-Watson"))
        notes.append("Durbin-Watson near 2 means neighbouring cases' errors are unrelated; it matters only when the cases are in time order.")
    if ctx.weighted:
        cols = [c for c in cols if c["key"] not in ("adj", "see")]
        notes.append("The F is a design-based Wald test of all the predictors together.")
    elif not plain:
        notes.append("The F is a Wald test of all the predictors together" + (", from the clustered standard errors." if codes is not None else ", from the robust standard errors." if robust else "."))
    res.table("Model summary", cols, [summary], notes)
    if plain:
        res.table("ANOVA", [col("source", "", "text"), col("ss", "Sum of squares"), col("df", "df", "int"), col("ms", "Mean square"), col("F", "F"), col("p", "p", "p")], [
            {"source": "Regression", "ss": f.sst - f.sse, "df": p, "ms": (f.sst - f.sse) / p, "F": F, "p": pF}, {"source": "Residual", "ss": f.sse, "df": f.df_resid, "ms": f.sigma2}, {"source": "Total", "ss": f.sst, "df": n - 1, "_total": True}])
    std = vifs = None
    if not fixed:           # with fixed effects a standardised B would mix the spread within and between groups
        sy = math.sqrt(survey.wvar(y, w)) if ctx.weighted else y.std(ddof=1)
        sx = np.array([0.0] + [math.sqrt(survey.wvar(d.X[:, j], w)) if ctx.weighted else d.X[:, j].std(ddof=1) for j in range(1, d.p)])
        std = f.beta * sx / sy
        vifs = vif(d.X) if o["diagnostics"] and p > 1 else None
    rows = coefficient_rows(type("Listed", (), {"names": listed}), f, std=std, vifs=vifs)
    # With the coefficient plot, Beta's interval is B's scaled the same way (sx / sy), so predictors in different units can be set side by side.
    beta_ci = o["coefficients"] and std is not None
    if beta_ci:
        for j, r in enumerate(rows):
            if j > 0:
                r["beta_lo"], r["beta_hi"] = r["lo"] * sx[j] / sy, r["hi"] * sx[j] / sy
    ccols = [col("term", "", "text"), col("b", "B"), col("se", "Std. error")] + ([col("beta", "Beta", "num3")] if std is not None else []) + ([col("beta_lo", "Beta 95% CI from", "num3"), col("beta_hi", "to", "num3")] if beta_ci else []) + [col("stat", "t"), col("p", "p", "p"), col("lo", "95% CI from"), col("hi", "to")] + ([col("vif", "VIF")] if vifs is not None else [])
    res.table("Coefficients", ccols, rows, [reference_note(d), interaction_note(d), "B is the change in the outcome for one more unit of the predictor, the others held steady." + (" Beta is the same in standard deviations, so predictors can be compared." if std is not None else ""),
                                            fixed_note(ctx, df, fixed), se_note, "A VIF above about 5 means a predictor overlaps heavily with the others." + (f" Those of {in_a_line([ctx.short(v, 30) for v in together[0]])} are high here because the two put together are made from them, which does no harm." if together and max(vifs[j - 1] for t in d.terms if t.kind == "interaction" for j in t.cols) > 5 else "") if vifs is not None else ""])
    pair = told_together(ctx, res, d, df, w, _whole(f, d), _whole_cov(f, d), ctx.short(y_name), int(n), dfe=f.df_resid, level=not fixed, chart=o["chart"]) if together else None
    if vifs is not None and not together:
        told_apart(ctx, res, df, w, {v: vifs[d.names.index(ctx.short(v)) - 1] for v in covs if ctx.short(v) in d.names})
    if fixed:
        res.sentence(f"With fixed effects for {' and '.join(ctx.short(v, 30) for v in fixed)}, the predictors explained {fmt_num(within * 100, 1)}% of the variation in {ctx.short(y_name)} within groups{'' if significant(pF) else ', no more than could be expected by chance'} "
                     f"(within R² = {fmt_num(within, 3)}, F({p}, {int(f.df_resid)}) = {fmt_num(F)}, {fmt_p(pF)}). " + effects_sentence(d, rows) + (pair["sentence"] if pair else ""))
        res.plain(f"Among cases with the same {in_a_line([ctx.short(v, 30) for v in fixed])}, {'this accounts' if only_one(rows, d) else 'these account'} for {'less than 1' if within < 0.005 else f'{within * 100:.0f}'}% of the differences in {as_said(ctx.short(y_name))[0]}. " + (pair["plain"] if pair else plain_link(rows, ctx.short(y_name), d=d, held=True)))
    else:
        res.sentence(f"The model explained {fmt_num(f.r2 * 100, 1)}% of the variation in {ctx.short(y_name)}{'' if significant(pF) else ', no more than could be expected by chance'} (R² = {fmt_num(f.r2, 3)}, F({p}, {int(f.df_resid)}) = {fmt_num(F)}, {fmt_p(pF)})"
                     + (f", a {size_word(f.r2, R2_CUTS)} effect. " if significant(pF) else ". ") + effects_sentence(d, rows) + (pair["sentence"] if pair else ""))
        alone = only_one(rows, d)
        res.plain(f"{f'On its own, {alone} accounts' if alone else 'Together, these account'} for {'less than 1' if f.r2 < 0.005 else f'{f.r2 * 100:.0f}'}% of the differences in {as_said(ctx.short(y_name))[0]}. " + (pair["plain"] if pair else plain_link(rows, ctx.short(y_name), d=d, whole=pF)))
    if o["effects"] and not together and len(rows) <= MOST_EFFECTS:
        res.chart(line_through(ctx, df, f, y_name, covs[0], band=plain) if len(covs) == 1 and not factors and not fixed else effects_chart(d, rows, w, ctx.short(y_name), int(n)))
    if o["coefficients"]:
        if any(r["term"] != "(Intercept)" for r in rows):
            res.chart(coefficient_chart(rows, ctx.short(y_name), int(f.n), beta=beta_ci))
    if not ctx.weighted and not fixed:
        h = np.einsum("ij,jk,ik->i", d.X, f.xtx_inv, d.X)
        sres = f.resid / np.sqrt(f.sigma2 * np.clip(1 - h, 1e-12, None))
        cook = sres ** 2 * h / (np.clip(1 - h, 1e-12, None) * d.p)
    if o["diagnostics"] and not ctx.weighted and not fixed:
        big = int(np.sum(np.abs(sres) > 3))
        by_chance = len(sres) * 2 * float(stats.norm.sf(3))
        res.table("Unusual cases", [col("what", "", "text"), col("value", "Value", "auto")], [
            {"what": "Cases with a standardised residual beyond ±3", "value": big}, {"what": "Largest Cook's distance", "value": float(cook.max())}, {"what": "Largest leverage", "value": float(h.max())}],
            [f"By chance alone about {max(1, round(by_chance))} in {len(sres):,} would lie beyond ±3." if by_chance >= 0.5 else "", "A Cook's distance above 1 marks a case that moves the whole model."])
    if o["chart"] and not ctx.weighted and not fixed:
        chk = residual_check(f.fitted, f.resid, sres, h, d.p)
        sm_ = chk["summary"]
        # One case in 370 lies beyond ±3 where nothing is wrong, so among 400 one is no news.
        many = sm_["beyond3"] and (float(stats.binom.sf(sm_["beyond3"] - 1, len(sres), 2 * stats.norm.sf(3))) < 0.2 or float(np.abs(sres).max()) > 4)
        trouble = [w_ for w_, bad in ((f"{sm_['beyond3']} case{'s' if sm_['beyond3'] != 1 else ''} with a standardised residual beyond ±3", many),
                                      (f"a case with Cook's distance {fmt_num(sm_['max_cook'])}, enough to move the whole model", sm_["max_cook"] > 1)) if bad]
        res.chart(told(chk, headline=(f"Checks of the model of {ctx.short(y_name)}: " + ("look at " + " and ".join(trouble) if trouble else "no case stands out")),
                       description=(f"Four panels for the {fmt_n(len(f.resid))} cases. Residuals against predicted {ctx.short(y_name)}, with a smooth line: a fitting model leaves an even band around zero. "
                                    "A normal Q-Q plot of the standardised residuals: they follow the diagonal when the errors are roughly normal. "
                                    "Scale-location, the square root of the size of each standardised residual against the predicted value: a flat line means even spread. "
                                    f"Standardised residuals against leverage, with Cook's distance 0.5 and 1 marked: the largest Cook's distance is {fmt_num(sm_['max_cook'])}."),
                       n=len(f.resid)), check=True)
    elif o["chart"]:
        res.chart(told(scatter_chart("Residuals against predicted values", f.fitted, f.resid, x_label="Predicted", y_label="Residual", lines=[{"name": "Zero", "points": [[float(f.fitted.min()), 0.0], [float(f.fitted.max()), 0.0]]}]),
                       headline=f"What the model of {ctx.short(y_name)} missed, case by case",
                       description=f"A scatter plot of each case's residual (observed minus predicted {ctx.short(y_name)}) against its predicted value, for {fmt_n(len(f.resid))} cases, "
                                   "with a line at zero. A model that fits leaves an even band around the line with no curve or funnel.",
                       n=len(f.resid)), check=True)
        hres = histogram("Residuals", f.resid, x_label="Residual", weights=None if w is None else np.asarray(w))
        if hres:
            res.chart(told(hres, headline=f"How far the model of {ctx.short(y_name)} was out",
                           description=f"A histogram of the {fmt_n(len(f.resid))} residuals (observed minus predicted {ctx.short(y_name)}). A model that fits leaves them centred on zero and roughly bell-shaped.",
                           n=len(f.resid)), check=True)
    if o["save"]:
        res.save = to_save(df, ctx.short(y_name), f.fitted, y)
        if not ctx.weighted and not fixed:
            res.save += [{"name": "Std_residual", "label": f"Standardised residual of {ctx.short(y_name)}", "measure": "scale", "values": pd.Series(sres, index=df.index)},
                         {"name": "Cooks_distance", "label": f"Cook's distance in the model of {ctx.short(y_name)}", "measure": "scale", "values": pd.Series(cook, index=df.index)}]
    if o["predicted"] and not fixed:
        for c in [c for c in covs if not any(c in two for two in together)][:3]:
            res.chart(predicted_line(ctx, d, f, df, w, c, lambda e: e, int(n), what=f"predicted {ctx.short(y_name, 40)}", outcome=f"The model's average {ctx.short(y_name, 40)}", uses_t=True))
    used = [y_name] + covs + factors + fixed + ([cluster] if cluster else [])
    errors = clustered(cluster) + ", use_t=True" if cluster else "cov_type='HC1', use_t=True" if ctx.weighted else "cov_type='HC3', use_t=True" if robust else ""
    res.code = ctx.code_intro(used) + (f"import statsmodels.formula.api as smf\nd = df.dropna(subset={used!r})\nmodel = smf.{'wls' if ctx.weighted else 'ols'}('{y_name} ~ {terms(covs, factors + fixed, ctx.against, together=together)}', data=d{', weights=w[d.index]' if ctx.weighted else ''}).fit({errors})\n"
                                       "print(model.summary())" + ("  # Tally's standard errors are the survey kind, a little different from these" if ctx.weighted else "") + "\n")
    return res


# ---------------------------------------------------------------- logistic

def hosmer_lemeshow(y, p, groups: int = 10) -> tuple[float, int, float]:
    order = np.argsort(p, kind="stable")
    parts = np.array_split(order, groups)
    chi, used = 0.0, 0
    for part in parts:
        if not len(part):
            continue
        obs, exp, n = y[part].sum(), p[part].sum(), len(part)
        if 0 < exp < n:
            chi += (obs - exp) ** 2 / (exp * (1 - exp / n))
            used += 1
    dfree = max(used - 2, 1)
    return float(chi), dfree, float(stats.chi2.sf(chi, dfree))


def across(d, df, w, c: str):
    """The model's columns across the range of one measure, 61 steps from its
    lowest value to its highest, the others held at their (weighted) average:
    (the steps, a row of the design for each)."""
    v = df[c].to_numpy(dtype="float64")
    j = next(t.cols[0] for t in d.terms if t.kind == "covariate" and t.vars == (c,))
    grid = np.linspace(float(v.min()), float(v.max()), 61)
    L = np.tile(np.average(d.X, axis=0, weights=w), (61, 1))
    L[:, j] = grid
    return grid, L


def places(values, least: int = 2) -> int:
    """Decimal places that keep three figures of the largest of some values,
    so a rate of 0.004 for each person is not written as 0.00."""
    top = float(np.max(np.abs(values)))
    return least if not 0 < top < 1 else min(max(least, 2 - math.floor(math.log10(top))), 10)


def predicted_line(ctx, d, f, df, w, c, inverse, n, *, what: str, outcome: str, share: bool = False, uses_t: bool = False) -> dict:
    """What a model with one line of prediction says across one measure, with
    a 95% band from the fit's own covariance (design-based with a weight,
    clustered with a cluster), worked on the model's own scale and turned
    into the outcome's by `inverse`. what: the figure, as the chart names
    it; share: it is a chance, drawn from 0% to 100%."""
    grid, L = across(d, df, w, c)
    q = L.shape[1]
    eta = L @ f.beta[:q]
    half = (stats.t.ppf(0.975, f.df_resid) if uses_t else stats.norm.ppf(0.975)) * np.sqrt(np.clip(np.einsum("ij,jk,ik->i", L, f.cov[:q, :q], L), 0.0, None))
    vals, lo, hi = ((100 if share else 1) * inverse(e) for e in (eta, eta - half, eta + half))
    first, last = float(vals[0]), float(vals[-1])
    rare = share and max(first, last) < 10             # a chance of a few in a hundred, or fewer, needs its decimals
    keep = places(vals, 1) if share else places(vals)
    said = (lambda v: f"{v:.{keep if rare else 0}f}%") if share else (lambda v: fmt_num(v, keep))
    moved = said(first) != said(last) and (not share or abs(last - first) >= 1 or (rare and max(first, last) >= 1.5 * min(first, last)))
    chart = line_chart(f"{what[0].upper()}{what[1:]} across {ctx.short(c, 40)}", [float(g) for g in grid],
                       [{"name": f"{what[0].upper()}{what[1:]}", "values": vals.tolist(), "lo": lo.tolist(), "hi": hi.tolist()}],
                       x_label=ctx.short(c), y_label=f"{what[0].upper()}{what[1:]}", numeric_x=True, studio=False, decimals=keep, **({"suffix": "%", "y_min": 0, "y_max": 100} if share else {}))
    return told(chart,
                headline=(f"The {what} went from {said(first)} to {said(last)} across the range of {ctx.short(c, 40)}" if moved else f"The {what} hardly changed across the range of {ctx.short(c, 40)}"),
                description=(f"{outcome}, from {format_value(grid[0], 'auto')} to {format_value(grid[-1], 'auto')} of {ctx.short(c, 40)}, "
                             f"with every other predictor held at its average and a shaded 95% confidence band. It runs from {fmt_num(first, keep)}{'%' if share else ''} to {fmt_num(last, keep)}{'%' if share else ''}."),
                n=n)


def predicted_shares(ctx, d, f, df, w, c, y_name, names: list[str], chances, n) -> dict:
    """The chance of each category of the outcome across one measure, from a
    multinomial or ordinal model. chances: a row of the design to (every
    category's chance, and how each moves with every coefficient). The
    bands are worked on the log-odds of each chance, as R's effects package
    does, so they stay between 0% and 100%."""
    grid, L = across(d, df, w, c)
    z = stats.t.ppf(0.975, f.df_resid) if f.uses_t else stats.norm.ppf(0.975)
    est, half = np.empty((len(grid), len(names))), np.empty((len(grid), len(names)))
    for i, row in enumerate(L):
        pr, G = chances(row)
        pr = np.clip(pr, 1e-12, 1 - 1e-12)
        est[i] = np.log(pr / (1 - pr))
        half[i] = z * np.sqrt(np.clip(np.einsum("ij,jk,ik->i", G, f.cov, G), 0.0, None)) / (pr * (1 - pr))
    vals, lo, hi = (100 * expit(e) for e in (est, est - half, est + half))
    moves = vals[-1] - vals[0]
    k = int(np.argmax(np.abs(moves)))
    chart = line_chart(f"Chance of each answer to {ctx.short(y_name, 40)} across {ctx.short(c, 40)}", [float(g) for g in grid],
                       [{"name": nm, "values": vals[:, j].tolist(), "lo": lo[:, j].tolist(), "hi": hi[:, j].tolist()} for j, nm in enumerate(names)],
                       x_label=ctx.short(c), y_label="Chance", numeric_x=True, studio=False, suffix="%", decimals=1, y_min=0, y_max=100)
    return told(chart,
                headline=(f"The chance of “{names[k]}” went from {vals[0, k]:.0f}% to {vals[-1, k]:.0f}% across the range of {ctx.short(c, 40)}" if abs(moves[k]) >= 1
                          else f"The chance of each answer hardly changed across the range of {ctx.short(c, 40)}"),
                description=(f"A line for the model's chance of each of the {len(names)} categories of {ctx.short(y_name, 40)}, from {format_value(grid[0], 'auto')} to {format_value(grid[-1], 'auto')} of {ctx.short(c, 40)}, "
                             "with every other predictor held at its average and shaded 95% confidence bands. " + ", ".join(f"“{nm}” goes from {vals[0, j]:.0f}% to {vals[-1, j]:.0f}%" for j, nm in enumerate(names)) + "."),
                n=n)


@procedure(
    "regression_logistic", "predict", "Binary logistic regression", "Which things predict a yes-or-no outcome?",
    slots=[Slot("dependent", "Outcome (two categories)", measures=("nominal", "ordinal", "scale"), types=("number", "text"))] + PREDICTORS + [TOGETHER] + MODEL_EXTRAS,
    options=[Opt("event", "Category to predict (empty: read from the words, or the higher one)", "text", "", levels_of="dependent"), Opt("chart", "Charts: odds ratios and ROC curve", "check", True),
             Opt("predicted", "Predicted chances across each measure, with 95% bands", "check", False, hint=PREDICTED_HINT + " Not with fixed effects."),
             Opt("save", SAVE, "check", False, hint=SAVE_HINT)],
    about="Odds ratios with confidence intervals, model fit, a classification table, the Hosmer-Lemeshow test and the area under the ROC curve. It also takes a cluster for the standard errors, and fixed effects.",
    one_of=ONE_PREDICTOR,
)
def regression_logistic(ctx, slots, o):
    need_predictors(slots)
    res = Result("Binary logistic regression")
    y_name, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    cluster, fixed = model_extras(ctx, slots, y_name, covs + factors)
    together = chosen(ctx, slots, covs + factors)
    df = ctx.frame([y_name] + covs + factors + fixed + ([cluster] if cluster else []), numeric=covs)
    y, yes, no = binary_outcome(ctx, df, y_name, o["event"])
    left_out = ""
    if fixed:
        df, y, left_out = varying_groups(ctx, df, y, fixed, "the same outcome")
    w, codes, se_note = model_weights(ctx, df, cluster)
    with naming_groups(ctx, df, y, factors, covs, (no, yes), together):
        if fixed:
            d, f, listed, tested = fit_with_fixed(ctx, df, y, "logit", w, codes, factors, covs, fixed, together=together)
        else:
            d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
            f, listed, tested = fit_glm(y, d.X, "logit", w, cluster=codes), d, list(range(1, d.p))
    n, p = f.n, len(tested)
    plain = not ctx.weighted and codes is None and not fixed      # the textbook model: likelihood-based fit measures apply
    share = shares(y.astype(int), w if ctx.weighted else None, 2)
    res.table("Cases", [col("what", "", "text"), col("n", "N", "int"), col("pct", "%", "pct")], [
        {"what": f"{yes} (predicted)", "n": int(y.sum()), "pct": share[1]}, {"what": no, "n": int(n - y.sum()), "pct": share[0]}, {"what": "Total", "n": n, "pct": 100.0, "_total": True}], [cases_note(ctx, n), left_out])
    if plain:
        chi = f.null_deviance - f.deviance
        pchi = float(stats.chi2.sf(chi, p))
        cs = 1 - math.exp(-chi / n)
        nag = cs / (1 - math.exp(-f.null_deviance / n))
        mcf = 1 - f.deviance / f.null_deviance
        hl = hosmer_lemeshow(y, f.mu)
        res.table("Model fit", [col("chi", "Model chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("ll", "-2 log likelihood"), col("cs", "Cox & Snell R squared", "num3"), col("nag", "Nagelkerke R squared", "num3"), col("mcf", "McFadden R squared", "num3"), col("aic", "AIC")],
                  [{"chi": chi, "df": p, "p": pchi, "ll": f.deviance, "cs": cs, "nag": nag, "mcf": mcf, "aic": f.aic}],
                  [f"Hosmer-Lemeshow test: chi-square({hl[1]}) = {hl[0]:.3f}, {fmt_p(hl[2])}. " + ("The model's predicted chances fit the data poorly (p < .05)." if hl[2] < 0.05 else "No sign of poor fit.")])
        whole = pchi
        fit_text = f"The model was {'significant' if significant(pchi) else 'not significant'}, χ²({p}) = {fmt_num(chi)}, {fmt_p(pchi)}, Nagelkerke R² = {fmt_num(nag, 3)}"
    elif ctx.weighted:
        F, q, pF = f.wald(tested)
        res.table("Model test", [col("F", "Design-based Wald F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p")], [{"F": F, "df1": q, "df2": f.df_resid, "p": pF}],
                  ["With a weight on, likelihood-based fit measures do not apply; the predictors are tested together by a Wald test that allows for the weighting (R: survey::svyglm, quasibinomial)."])
        whole = pF
        fit_text = f"The model was {'significant' if significant(pF) else 'not significant'}, design-based F({q}, {int(f.df_resid)}) = {fmt_num(F)}, {fmt_p(pF)}"
    else:
        chi, q, pchi = f.wald(tested)
        res.table("Model test", [col("chi", "Wald chi-square"), col("df", "df", "int"), col("p", "p", "p")], [{"chi": chi, "df": q, "p": pchi}],
                  ["The listed predictors are tested together by a Wald test" + (" from the clustered standard errors" if codes is not None else "") + ". Likelihood-based fit measures are left out: " +
                   ("they assume the cases are independent." if codes is not None and not fixed else "with fixed effects they would mostly measure the groups.")])
        whole = pchi
        fit_text = f"The model was {'significant' if significant(pchi) else 'not significant'}, Wald χ²({q}) = {fmt_num(chi)}, {fmt_p(pchi)}"
    rows = coefficient_rows(listed, f, exp=True)
    res.table("Coefficients", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t" if ctx.weighted else "z"), col("p", "p", "p"), col("exp", "Odds ratio"), col("exp_lo", "95% CI from"), col("exp_hi", "to")], rows,
              [f"Predicting {ctx.short(y_name)} = {yes}. An odds ratio above 1 means the odds of “{yes}” rise with the predictor; below 1, they fall.", reference_note(d, fixed), interaction_note(d), steps_note(d, rows, "Odds ratio"), fixed_note(ctx, df, fixed),
               "With only a few cases in each group, fixed effects push a logistic model's odds ratios away from 1; they are safest with many cases in each group." if fixed else "", se_note])
    pair = told_together(ctx, res, d, df, w, _whole(f, d), _whole_cov(f, d), f"“{yes}”", int(n), dfe=f.df_resid if f.uses_t else None, inverse=expit, share=True, level=not fixed, chart=o["chart"], ratio="Odds ratio") if together else None
    pred = f.mu >= 0.5
    ww = w if w is not None else np.ones(n)
    tp, tn = float(ww[(pred) & (y == 1)].sum()), float(ww[(~pred) & (y == 0)].sum())
    fn_, fp = float(ww[(~pred) & (y == 1)].sum()), float(ww[(pred) & (y == 0)].sum())
    area = auc(y, f.mu)
    res.table("Classification (cut at 0.5)", [col("obs", "Observed", "text"), col("p0", f"Predicted {no}", "n"), col("p1", f"Predicted {yes}", "n"), col("right", "% correct", "pct")], [
        {"obs": no, "p0": tn, "p1": fp, "right": 100 * tn / (tn + fp) if tn + fp else None}, {"obs": yes, "p0": fn_, "p1": tp, "right": 100 * tp / (tp + fn_) if tp + fn_ else None},
        {"obs": "Overall", "right": 100 * (tp + tn) / ww.sum(), "_total": True}], [f"Area under the ROC curve = {area:.3f} (0.5 is chance, 1 is perfect)."])
    alone, right = only_one(rows, d) if not fixed else "", 100 * (tp + tn) / ww.sum()
    usual, most = (yes, 100 * (tp + fn_) / ww.sum()) if tp + fn_ >= tn + fp else (no, 100 * (tn + fp) / ww.sum())
    rare = right <= most + 0.5 and most >= 95          # nearly every case is alike: how many are put right says nothing
    res.plain((f"“{no if usual == yes else yes}” was rare, given by {few_pct(1 - most / 100)} of cases. " if rare else
               f"{f'On its own, {alone} puts' if alone else 'Together, these put'} {right:.0f}% of cases on the right side of “{yes}” or not, {'against' if right > most + 0.5 else 'no better than the'} {most:.0f}% {'by' if right > most + 0.5 else 'that come of'} always guessing “{usual}”. ") + (pair["plain"] if pair else plain_link(rows, ctx.short(y_name), odds_of=str(yes), d=d, held=bool(fixed), whole=whole)))
    res.sentence(fit_text + f", and it classified {100 * (tp + tn) / ww.sum():.1f}% of cases correctly (AUC = {fmt_num(area, 3)}). " + effects_sentence(d, rows, exp=True).replace("Significant predictors:", f"Significant predictors of “{yes}” (change in the odds):") + (pair["sentence"] if pair else ""))
    if o["chart"]:
        res.chart(ratios_chart(d, rows, "Odds ratio", f"the odds of “{yes}”", int(n)))
        pts = roc_points(y, f.mu)
        res.chart(told(line_chart("ROC curve", [pt[0] for pt in pts], [{"name": "Model", "values": [pt[1] for pt in pts]}, {"name": "Chance", "values": [pt[0] for pt in pts], "dashed": True}], x_label="1 − specificity", y_label="Sensitivity", numeric_x=True, studio=False, y_min=0, y_max=1),
                       headline=f"How well the model told “{yes}” from “{no}”: AUC {fmt_num(area, 3)}",
                       description=f"An ROC curve: the share of “{yes}” cases caught (sensitivity) against the share of “{no}” cases wrongly caught, at every cut-off, beside the diagonal of chance. "
                                   f"The area under it is {fmt_num(area, 3)}, where 0.5 is chance and 1 is perfect.",
                       n=int(n)), check=True)
    if o["predicted"] and not fixed:
        for c in [c for c in covs if not any(c in two for two in together)][:3]:
            res.chart(predicted_line(ctx, d, f, df, w, c, expit, int(n), what=f"chance of “{yes}”", outcome=f"The model's chance that {ctx.short(y_name, 40)} is “{yes}”", share=True, uses_t=f.weighted))
    if o["save"]:
        res.save = to_save(df, f"{ctx.short(y_name)} is “{yes}”", f.mu, y, "Predicted chance that")
    used = [y_name] + covs + factors + fixed + ([cluster] if cluster else [])
    res.code = ctx.code_intro(used) + (f"import statsmodels.formula.api as smf\nd = df.dropna(subset={used!r})\nd['outcome'] = (d[{y_name!r}] == {target(df[y_name], y == 1)}).astype(int)\n" + (without_flat_groups("outcome", fixed, "logit") if left_out else "")
                                       + f"model = smf.logit('outcome ~ {terms(covs, factors + fixed, ctx.against, together=together)}', data=d).fit({clustered(cluster)})\nprint(model.summary())\nprint(np.exp(model.params))  # odds ratios\n")
    return res


# ---------------------------------------------------------------- generalised linear models

_FROM_ITS_SCALE = {"logit": expit, "probit": stats.norm.cdf, "gaussian": lambda e: e}              # and exp for the rest


@procedure(
    "glm", "predict", "Generalised linear models", "Which things predict a count, a skewed amount or another kind of outcome?",
    slots=[Slot("dependent", "Outcome", measures=("scale", "ordinal", "nominal"))] + PREDICTORS + [Slot("exposure", "Exposure (for counts)", measures=("scale",), min=0, hint="Such as population or time at risk; rates are modelled")] + [TOGETHER] + MODEL_EXTRAS,
    options=[Opt("family", "Kind of outcome", "select", "poisson", (("poisson", "A count (Poisson)"), ("negbin", "A count with extra spread (negative binomial)"), ("gamma", "A positive, skewed amount (gamma)"),
                                                                   ("logit", "Yes or no, coded 0 and 1 (logit)"), ("probit", "Yes or no, coded 0 and 1 (probit)"), ("gaussian", "An ordinary measure (normal)"))),
             Opt("chart", "Chart of the ratios or coefficients", "check", True),
             Opt("predicted", "Predicted values across each measure, with 95% bands", "check", False, hint=PREDICTED_HINT + " Not with fixed effects."),
             Opt("save", SAVE, "check", False, hint=SAVE_HINT)],
    about="Poisson, negative binomial, gamma, logit, probit and normal models, with rate or odds ratios where they apply. Each also takes a cluster for the standard errors, and fixed effects.",
    one_of=ONE_PREDICTOR,
)
def glm(ctx, slots, o):
    need_predictors(slots)
    fam = o["family"]
    res = Result(f"Generalised linear model: {FAMILIES[fam][0].split(',')[0].lower()}")
    y_name, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    exposure = slots["exposure"][0] if slots["exposure"] else None
    cluster, fixed = model_extras(ctx, slots, y_name, covs + factors)
    together = chosen(ctx, slots, covs + factors)
    df = ctx.frame([y_name] + covs + factors + ([exposure] if exposure else []) + fixed + ([cluster] if cluster else []), numeric=[y_name] + covs + ([exposure] if exposure else []))
    y = df[y_name].to_numpy(dtype="float64")
    left_out = ""
    if fixed and fam in ("logit", "probit", "poisson", "negbin"):
        df, y, left_out = varying_groups(ctx, df, y, fixed, "the same outcome" if fam in ("logit", "probit") else "a count of nought")
    if fam in ("poisson", "negbin") and (np.any(y < 0) or np.any(np.mod(y, 1) != 0)):
        raise Problem(f"{ctx.short(y_name)} is not a count (whole numbers, none below zero), which this kind of model needs.")
    if fam in ("poisson", "negbin") and len(y) and not np.any(y):
        raise Problem(f"{ctx.short(y_name)} is nought for every case used, so there is nothing to predict.")
    if fam == "gamma" and np.any(y <= 0):
        raise Problem(f"{ctx.short(y_name)} has values of zero or below, and the gamma model needs positive amounts.")
    if fam in ("logit", "probit") and not set(np.unique(y)) <= {0.0, 1.0}:
        raise Problem(f"{ctx.short(y_name)} must be coded 0 and 1 for this kind of model. Binary logistic regression takes any two categories.")
    if fam in ("logit", "probit") and len(np.unique(y)) == 1:
        raise Problem(f"{ctx.short(y_name)} is {y[0]:.0f} for every case used, so there is nothing to predict.")
    offset = None
    if exposure:
        if fam not in ("poisson", "negbin"):
            raise Problem("An exposure applies only to counts (Poisson or negative binomial).")
        e = df[exposure].to_numpy(dtype="float64")
        if np.any(e <= 0):
            raise Problem(f"{ctx.short(exposure)} has values of zero or below, and an exposure must be positive.")
        offset = np.log(e)
    if fam == "negbin" and ctx.weighted:
        res.notice(f"The negative binomial model has no weighted form here, so the weight ({ctx.weight}) was not used.", "warn")
        w, codes, se_note = None, (pd.factorize(df[cluster])[0] if cluster else None), ""
    else:
        w, codes, se_note = model_weights(ctx, df, cluster)
    weighted = w is not None
    hidden = set()
    with naming_groups(ctx, df, y, factors, covs, ("0", "1") if fam in ("logit", "probit") else None, together):
        if fixed and fam != "negbin":
            d, f, listed, tested = fit_with_fixed(ctx, df, y, fam, w, codes, factors, covs, fixed, offset, together)
        else:
            # The negative binomial model fits its spread along with its coefficients, so its fixed effects are dummies.
            listed = d = build_design(ctx, df, factors=factors + fixed, covariates=covs, interactions=together, many=fixed)
            hidden = fixed_columns(d, fixed)
            if fam == "gaussian":
                must_leave_some(ctx, y_name, y, left_by(d.X, y))
            f = fit_glm(y, d.X, fam, w, offset, cluster=codes, listed=d.p - len(hidden) + (1 if hidden else 0))
            tested = [j for j in range(1, d.p) if j not in hidden]
    if fam == "negbin" and f.alpha == 0:
        res.notice(f"{ctx.short(y_name)} varies no more than a Poisson model expects, so there is no extra spread for this model to allow for: its figures are the Poisson model's.")
    n, p = f.n, len(tested)
    plain = not weighted and codes is None and not fixed          # the textbook model: likelihood-based fit measures apply
    ratio = fam in ("poisson", "negbin", "gamma", "logit")
    ratio_name = {"poisson": "Rate ratio", "negbin": "Rate ratio", "gamma": "Ratio of means", "logit": "Odds ratio"}.get(fam, "")
    if plain:
        fit_row = {"ll": f.llf, "aic": f.aic, "bic": f.bic, "n": n}
        cols = [col("ll", "Log likelihood"), col("aic", "AIC"), col("bic", "BIC"), col("n", "N", "int")]
        notes = []
        if fam != "negbin":
            chi = f.null_deviance - f.deviance if fam != "gaussian" else None
            fit_row.update(dev=f.deviance, dfr=f.df_resid)
            cols[0:0] = [col("dev", "Deviance"), col("dfr", "Residual df", "int")]
            if fam == "poisson":
                pearson = float(np.sum((y - f.mu) ** 2 / f.mu))
                fit_row["disp"] = pearson / f.df_resid
                cols.append(col("disp", "Pearson chi-square / df"))
                notes.append("A Pearson chi-square / df well above 1 means the counts vary more than Poisson allows: try the negative binomial." if fit_row["disp"] > 1.5 else "Pearson chi-square / df is near 1, as Poisson expects.")
        else:
            chi = 2 * (f.llf - f.llnull)
            fit_row.update(alpha=f.alpha, theta=1 / f.alpha if f.alpha else None)
            cols += [col("alpha", "Dispersion (alpha)", "num4"), col("theta", "Theta (1 / alpha)")]
        if fam == "gaussian":
            stat, q, pm = f.wald(list(range(1, d.p)))
            test_text = f"F({q}, {int(f.df_resid)}) = {fmt_num(stat)}, {fmt_p(pm)}"
        else:
            pm = float(stats.chi2.sf(chi, p))
            fit_row.update(chi=chi, df=p, p=pm)
            cols[0:0] = [col("chi", "Likelihood-ratio chi-square"), col("df", "df", "int"), col("p", "p", "p")]
            test_text = f"likelihood-ratio χ²({p}) = {fmt_num(chi)}, {fmt_p(pm)}"
        res.table("Model fit", cols, [fit_row], notes)
        if fam == "poisson" and fit_row["disp"] > 1.5 and float(stats.chi2.sf(pearson, f.df_resid)) < 0.01:
            res.notice(f"{ctx.short(y_name)} varies more than a Poisson model allows (Pearson chi-square / df = {fit_row['disp']:.2f}, and 1 is what it expects), which makes its p values too small and its intervals too narrow. Choose the count with extra spread under Kind of outcome.", "warn")
    elif weighted:
        stat, q, pm = f.wald(tested)
        res.table("Model test", [col("F", "Design-based Wald F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p")], [{"F": stat, "df1": q, "df2": f.df_resid, "p": pm}], [weights_note(ctx, n), "Standard errors allow for the weighting (R: survey::svyglm)."])
        test_text = f"design-based F({q}, {int(f.df_resid)}) = {fmt_num(stat)}, {fmt_p(pm)}"
    else:
        stat, q, pm = f.wald(tested)
        why = "The listed predictors are tested together by a Wald test" + (" from the clustered standard errors." if codes is not None else ".")
        if f.uses_t:
            res.table("Model test", [col("F", "Wald F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p"), col("n", "N", "int")], [{"F": stat, "df1": q, "df2": f.df_resid, "p": pm, "n": n}], [why])
            test_text = f"Wald F({q}, {int(f.df_resid)}) = {fmt_num(stat)}, {fmt_p(pm)}"
        else:
            res.table("Model test", [col("chi", "Wald chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("n", "N", "int")], [{"chi": stat, "df": q, "p": pm, "n": n}], [why])
            test_text = f"Wald χ²({q}) = {fmt_num(stat)}, {fmt_p(pm)}"
    rows = coefficient_rows(listed, f, exp=ratio, hidden=hidden)
    ccols = [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t" if f.uses_t else "z"), col("p", "p", "p")] + ([col("exp", ratio_name), col("exp_lo", "95% CI from"), col("exp_hi", "to")] if ratio else [col("lo", "95% CI from"), col("hi", "to")])
    res.table("Coefficients", ccols, rows, [reference_note(d, fixed), interaction_note(d), f"{ratio_name}s multiply: 1.10 means 10% more for one more unit of the predictor." if ratio else "", steps_note(d, rows, ratio_name) if ratio else "", f"Rates per unit of {ctx.short(exposure)}." if exposure else "",
                                            fixed_note(ctx, df, fixed), left_out, se_note])
    chance = fam in ("logit", "probit")
    pair = told_together(ctx, res, d, df, w, _whole(f, d), _whole_cov(f, d), f"“1” on {ctx.short(y_name, 40)}" if chance else f"{ctx.short(y_name, 40)} for each unit of {ctx.short(exposure, 40)}" if exposure else ctx.short(y_name), int(n),
                         dfe=f.df_resid if f.uses_t else None, inverse=_FROM_ITS_SCALE.get(fam, np.exp), share=chance, level=not fixed, chart=o["chart"], ratio=ratio_name) if together else None
    res.plain(pair["plain"] if pair else plain_link(rows, ctx.short(y_name), d=d, held=bool(fixed), **({"odds_of": "1"} if fam == "logit" else {"times": True} if ratio else {"leans": (f"“1” on {ctx.short(y_name, 40)} was likelier", f"“1” on {ctx.short(y_name, 40)} was less likely")} if fam == "probit" else {})))
    res.sentence(f"The model of {ctx.short(y_name)} was {'significant' if significant(pm) else 'not significant'}, {test_text}. " + effects_sentence(d, rows, exp=ratio) + (pair["sentence"] if pair else ""))
    if o["chart"] and ratio and p <= 40:
        res.chart(ratios_chart(d, rows, ratio_name, ctx.short(y_name), int(n)))
    elif o["chart"] and p <= 40:
        res.chart(coefficient_chart(rows, ctx.short(y_name), int(n), unit="the probit index" if fam == "probit" else "") if fam == "probit" or together else effects_chart(d, rows, w, ctx.short(y_name), int(n)))
    if o["predicted"] and not fixed:
        event = f"chance that {ctx.short(y_name, 40)} is 1"
        what = event if fam in ("logit", "probit") else f"predicted rate of {ctx.short(y_name, 40)}" if exposure else f"predicted {ctx.short(y_name, 40)}"
        for c in [c for c in covs if not any(c in two for two in together)][:3]:
            res.chart(predicted_line(ctx, d, f, df, w, c, _FROM_ITS_SCALE.get(fam, np.exp), int(n), what=what, uses_t=f.uses_t, share=fam in ("logit", "probit"),
                                     outcome=(f"The model's chance that {ctx.short(y_name, 40)} is 1" if fam in ("logit", "probit") else f"The model's average {ctx.short(y_name, 40)}" + (f" for each unit of {ctx.short(exposure, 40)}" if exposure else ""))))
    sm_family = {"poisson": "Poisson()", "gamma": "Gamma(sm.families.links.Log())", "logit": "Binomial()", "probit": "Binomial(sm.families.links.Probit())", "gaussian": "Gaussian()"}.get(fam)
    if o["save"]:
        res.save = to_save(df, *((f"{ctx.short(y_name)} is 1", f.mu, y, "Predicted chance that") if fam in ("logit", "probit") else (ctx.short(y_name), f.mu, y)))
    used = [y_name] + covs + factors + fixed + ([exposure] if exposure else []) + ([cluster] if cluster else [])
    exposed = f", exposure=d[{exposure!r}]" if exposure else ""
    res.code = ctx.code_intro(used) + f"import statsmodels.api as sm\nimport statsmodels.formula.api as smf\nd = df.dropna(subset={used!r})\n" + (without_flat_groups(y_name, fixed, fam) if left_out else "") + (
        large_units(df, covs) + f"model = smf.negativebinomial('{y_name} ~ {terms(covs, factors + fixed, ctx.against, together=together)}', data=d{exposed}).fit(maxiter=500)" if fam == "negbin" else f"model = smf.glm('{y_name} ~ {terms(covs, factors + fixed, ctx.against, together=together)}', data=d, family=sm.families.{sm_family}{exposed}).fit({clustered(cluster)})") + "\nprint(model.summary())" + (
        "  # Tally's clustered standard errors are those of R's sandwich package, a little different from these" if cluster and fam in ("gamma", "probit") else "") + "\n"
    return res


# ---------------------------------------------------------------- multinomial

FEW_CLUSTERS = "The sample has too few clusters to test a model with this many coefficients ({q}). Take some predictors out, or combine categories of the outcome."


@procedure(
    "regression_multinomial", "predict", "Multinomial logistic regression", "Which things predict an outcome with three or more unordered categories?",
    slots=[Slot("dependent", "Outcome (categories)", measures=CAT, types=("number", "text"), most=12)] + PREDICTORS,
    options=[Opt("reference", "Reference category (empty: one such as None or Placebo, or the first)", "text", "", levels_of="dependent"), Opt("chart", "Chart of the relative risk ratios", "check", True),
             Opt("predicted", "Predicted chance of each category across each measure, with 95% bands", "check", False, hint=PREDICTED_HINT + " For an outcome of up to eight categories.")],
    about="Each outcome category is compared with a reference category; the ratios are relative risk ratios. With a survey weight the standard errors allow for the weighting and the file's strata and clusters.",
    one_of=ONE_PREDICTOR,
)
def regression_multinomial(ctx, slots, o):
    import statsmodels.api as sm

    need_predictors(slots)
    res = Result("Multinomial logistic regression")
    y_name, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    df = ctx.frame([y_name] + covs + factors, numeric=covs)
    levels = ctx.levels(y_name, df[y_name])
    if len(levels) < 3:
        raise Problem(f"{ctx.short(y_name)} has {len(levels)} categories among the cases used; with two, use binary logistic regression.")
    if len(levels) > 12:
        raise Problem(f"{ctx.short(y_name)} has {len(levels)} categories, which is too many for this model. Combine some first.")
    refl = levels[control_of([ctx.vlabel(y_name, l) for l in levels]) or 0]
    if o["reference"].strip():
        match = [l for l in levels if o["reference"].strip().lower() in (str(l).lower(), ctx.vlabel(y_name, l).lower())]
        if not match:
            raise Problem(f"{ctx.short(y_name)} has no category “{o['reference']}”.")
        refl = match[0]
    elif refl != levels[0]:
        ctx.against[y_name] = refl
    order = [refl] + [l for l in levels if l != refl]
    codes = df[y_name].map({l: i for i, l in enumerate(order)}).to_numpy()
    d = build_design(ctx, df, factors=factors, covariates=covs)
    w = ctx.w(df) if ctx.weighted else None
    n, p, m = len(df), d.p - 1, len(order) - 1
    counts, share = np.bincount(codes, minlength=m + 1), shares(codes, w, m + 1)
    res.table("Cases", [col("cat", ctx.short(y_name), "text"), col("n", "N", "int"), col("pct", "%", "pct")], [{"cat": ctx.vlabel(y_name, l) + (" (reference)" if i == 0 else ""), "n": int(counts[i]), "pct": share[i]} for i, l in enumerate(order)],
              [cases_note(ctx, n) or f"{n:,} cases."])
    dfm = p * m
    if w is None:
        f = fit_multinomial(codes, d.X)
        # The model with intercepts alone fits each category's share, so its log likelihood is exact, not fitted.
        llnull = float(sum(c * math.log(c / n) for c in counts if c > 0))
        chi = 2 * (f.llf - llnull)
        pm = float(stats.chi2.sf(chi, dfm))
        cs = 1 - math.exp(-chi / n)
        nag = cs / (1 - math.exp(2 * llnull / n))
        res.table("Model fit", [col("chi", "Likelihood-ratio chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("ll", "-2 log likelihood"), col("nag", "Nagelkerke R squared", "num3"), col("mcf", "McFadden R squared", "num3"), col("aic", "AIC")],
                  [{"chi": chi, "df": dfm, "p": pm, "ll": -2 * f.llf, "nag": nag, "mcf": 1 - f.llf / llnull, "aic": 2 * (d.p * m - f.llf)}])
        fit_text = f"The model was {'significant' if significant(pm) else 'not significant'}, χ²({dfm}) = {fmt_num(chi)}, {fmt_p(pm)}, Nagelkerke R² = {fmt_num(nag, 3)}"
    else:
        if dfm > survey.design_df(w):
            raise Problem(FEW_CLUSTERS.format(q=dfm))
        f = fit_multinomial(codes, d.X, w)
        F, q, pm = f.wald([k * d.p + j for k in range(m) for j in range(1, d.p)])
        res.table("Model test", [col("F", "Design-based Wald F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p")], [{"F": F, "df1": q, "df2": f.df_resid, "p": pm}],
                  ["With a weight on, likelihood-based fit measures do not apply; the predictors are tested together by a Wald test that allows for the weighting (R: svyVGAM::svy_vglm, multinomial)."])
        fit_text = f"The model was {'significant' if significant(pm) else 'not significant'}, design-based F({q}, {int(f.df_resid)}) = {fmt_num(F)}, {fmt_p(pm)}"
    rows = []
    for k in range(m):
        for j, name in enumerate(d.names):
            at = k * d.p + j
            stat, pv = f.test(at)
            row = {"outcome": ctx.vlabel(y_name, order[k + 1]), "term": name, "b": f.beta[at], "se": f.se[at], "stat": stat, "p": pv}
            if j > 0:
                lo, hi = f.ci(at)
                row.update(ratios(name, f.beta[at], lo, hi))
            rows.append(row)
    stepped = by_steps(d, rows)
    res.table("Coefficients", [col("outcome", ctx.short(y_name, 30), "text", merge=True), col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t" if f.uses_t else "z"), col("p", "p", "p"), col("exp", "Relative risk ratio"), col("exp_lo", "95% CI from"), col("exp_hi", "to")], rows,
              [f"Each category is compared with “{ctx.vlabel(y_name, refl)}”.", reference_note(d), "" if not any(r.get("more") for r in stepped) else "The chart and the sentence give the ratios of predictors in large units for more than one unit of them."])
    if o["chart"] and dfm <= 40:
        base = ctx.vlabel(y_name, refl)
        shown = sorted((r for r in stepped if "exp" in r and r["exp_hi"] < 1e6), key=lambda r: d.names.index(r["term"]))      # each term's categories side by side
        clear = [r for r in shown if r["exp_lo"] > 1 or r["exp_hi"] < 1]
        if shown:
            res.chart(told(forest_chart("Relative risk ratios with 95% confidence intervals", [{"label": f"{r['term']}{', ' + r['more'] if r.get('more') else ''}: “{r['outcome']}”", "est": r["exp"], "lo": r["exp_lo"], "hi": r["exp_hi"]} for r in shown],
                                    x_label="Relative risk ratio (log scale)", ref=1.0, log=True),
                       headline=(f"{len(clear)} of the {len(shown)} ratios against “{base}” {'was' if len(clear) == 1 else 'were'} clear of 1" if clear else f"No ratio against “{base}” was clearly away from 1"),
                       description=f"A forest plot of the relative risk ratio of each category of {ctx.short(y_name)} against “{base}”, for each term in the model, with 95% confidence intervals on a log scale and a line at 1, where a term makes no difference. "
                                   + ("Clear of 1: " + ", ".join(f"{r['term']} for “{r['outcome']}” {fmt_num(r['exp'])} ({fmt_num(r['exp_lo'])} to {fmt_num(r['exp_hi'])})" for r in clear[:6]) + (" and more" if len(clear) > 6 else "") + "." if clear else "Every interval crosses 1."),
                       n=n))
    if o["predicted"] and m < 8:
        def chances(row):
            eta = np.r_[0.0, f.beta.reshape(m, d.p) @ row]
            pr = np.exp(eta - eta.max())
            pr /= pr.sum()
            moves = pr[:, None] * (np.eye(m + 1)[:, 1:] - pr[None, 1:])           # each chance by each category's own line
            return pr, np.einsum("ik,j->ikj", moves, row).reshape(m + 1, -1)

        for c in covs[:3]:
            res.chart(predicted_shares(ctx, d, f, df, w, c, y_name, [ctx.vlabel(y_name, l) for l in order], chances, n))
    hit = f.mu.argmax(axis=1) == codes
    right = float(np.average(hit, weights=None if w is None else np.asarray(w)) * 100)
    sig = [f"{x['term']} for “{x['outcome']}” (ratio {fmt_ratio(x['exp'])}{' for ' + x['more'] if x.get('more') else ''}, {fmt_p(x['p'])})" for x in stepped if "exp" in x and significant(x["p"])]
    ww = np.ones(len(codes)) if w is None else np.asarray(w)
    common = 100 * max(float(ww[codes == c].sum()) for c in np.unique(codes)) / float(ww.sum())
    linked = list(dict.fromkeys(x["term"].split(": ", 1)[0] for x in sorted(rows, key=lambda x: x["p"]) if "exp" in x and significant(x["p"])))
    res.plain(f"Going by these, {right:.0f}% of cases could be put in the right group of {ctx.short(y_name)}, against {common:.0f}% by always guessing the commonest. "
              + (f"What is linked with it more clearly than chance would give: {in_a_line(linked)}.{may_be_chance(pm)}" if linked else "No single thing in the model has a link clearer than chance would give."))
    res.sentence(fit_text + f", and put {right:.1f}% of cases in the right category. "
                 + ("Compared with “" + ctx.vlabel(y_name, refl) + "”, significant predictors were: " + "; ".join(sig[:6]) + (f"; and {len(sig) - 6} more." if len(sig) > 6 else ".") if sig else "No single predictor was significant on its own."))
    res.code = ctx.code_intro([y_name] + covs + factors) + f"import statsmodels.formula.api as smf\nd = df.dropna(subset={[y_name] + covs + factors!r})\nd['outcome'] = d[{y_name!r}].map({{{', '.join(f'{literal(l)}: {i}' for i, l in enumerate(order))}}})  # 0 is the category the others are compared with\nprint(smf.mnlogit('outcome ~ {terms(covs, factors, ctx.against)}', data=d).fit().summary())\n"
    return res


# ---------------------------------------------------------------- ordinal

@procedure(
    "regression_ordinal", "predict", "Ordinal regression", "Which things predict an outcome whose categories are in order?",
    slots=[Slot("dependent", "Outcome (ordered categories)", measures=("ordinal", "nominal", "scale"), types=("number",))] + PREDICTORS,
    options=[Opt("link", "Link", "select", "logit", (("logit", "Logit (proportional odds)"), ("probit", "Probit"))), Opt("chart", "Chart of the odds ratios or coefficients", "check", True),
             Opt("predicted", "Predicted chance of each category across each measure, with 95% bands", "check", False, hint=PREDICTED_HINT + " For an outcome of up to eight categories.")],
    about="The proportional odds model: one set of odds ratios for being in a higher category, whichever cut-point is taken. With a survey weight the standard errors allow for the weighting and the file's strata and clusters.",
    one_of=ONE_PREDICTOR,
)
def regression_ordinal(ctx, slots, o):
    need_predictors(slots)
    res = Result("Ordinal regression")
    y_name, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    df = ctx.frame([y_name] + covs + factors, numeric=[y_name] + covs)
    levels = ctx.levels(y_name, df[y_name])
    if len(levels) < 3:
        raise Problem(f"{ctx.short(y_name)} has {len(levels)} categories among the cases used; with two, use binary logistic regression.")
    if len(levels) > 15:
        raise Problem(f"{ctx.short(y_name)} has {len(levels)} different values. Ordinal regression is for a handful of ordered categories; for a measure, use linear regression.")
    codes = df[y_name].map({l: i for i, l in enumerate(levels)}).to_numpy()
    d = build_design(ctx, df, factors=factors, covariates=covs, intercept=False)
    X = d.X
    w = ctx.w(df) if ctx.weighted else None
    p, K, n = X.shape[1], len(levels), len(df)
    counts, share = np.bincount(codes, minlength=K), shares(codes, w, K)
    res.table("Cases", [col("cat", ctx.short(y_name), "text"), col("n", "N", "int"), col("pct", "%", "pct")], [{"cat": ctx.vlabel(y_name, l), "n": int(counts[i]), "pct": share[i]} for i, l in enumerate(levels)],
              ["Categories run from lowest to highest in this order.", cases_note(ctx, n) or f"{n:,} cases."])
    if w is None:
        f = fit_ordinal(codes, X, o["link"])
        null_ll = float(sum(c * math.log(c / n) for c in counts if c))
        chi = 2 * (f.llf - null_ll)
        pm = float(stats.chi2.sf(chi, p))
        cs = 1 - math.exp(-chi / n)
        nag = cs / (1 - math.exp(2 * null_ll / n))
        res.table("Model fit", [col("chi", "Likelihood-ratio chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("ll", "-2 log likelihood"), col("nag", "Nagelkerke R squared", "num3"), col("mcf", "McFadden R squared", "num3"), col("aic", "AIC")],
                  [{"chi": chi, "df": p, "p": pm, "ll": -2 * f.llf, "nag": nag, "mcf": 1 - f.llf / null_ll, "aic": 2 * (p + K - 1 - f.llf)}])
        fit_text = f"The model was {'significant' if significant(pm) else 'not significant'}, χ²({p}) = {fmt_num(chi)}, {fmt_p(pm)}, Nagelkerke R² = {fmt_num(nag, 3)}. "
    else:
        if p > survey.design_df(w):
            raise Problem(FEW_CLUSTERS.format(q=p))
        f = fit_ordinal(codes, X, o["link"], w)
        F, q, pm = f.wald(list(range(p)))
        res.table("Model test", [col("F", "Design-based Wald F"), col("df1", "df1", "int"), col("df2", "df2", "int"), col("p", "p", "p")], [{"F": F, "df1": q, "df2": f.df_resid, "p": pm}],
                  ["With a weight on, likelihood-based fit measures do not apply; the predictors are tested together by a Wald test that allows for the weighting (R: survey::svyolr)."])
        fit_text = f"The model was {'significant' if significant(pm) else 'not significant'}, design-based F({q}, {int(f.df_resid)}) = {fmt_num(F)}, {fmt_p(pm)}. "
    se = f.se
    rows = []
    for j, name in enumerate(d.names):
        stat, pv = f.test(j)
        lo, hi = f.ci(j)
        row = {"term": name, "b": f.beta[j], "se": se[j], "stat": stat, "p": pv, "lo": lo, "hi": hi}
        if o["link"] == "logit":
            row.update(ratios(name, row["b"], row["lo"], row["hi"]))
        rows.append(row)
    ccols = [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t" if f.uses_t else "z"), col("p", "p", "p")] + ([col("exp", "Odds ratio"), col("exp_lo", "95% CI from"), col("exp_hi", "to")] if o["link"] == "logit" else [col("lo", "95% CI from"), col("hi", "to")])
    res.table("Coefficients", ccols, rows, ["An odds ratio above 1 means higher categories become more likely as the predictor rises." if o["link"] == "logit" else "A positive B means higher categories become more likely as the predictor rises.", reference_note(d), steps_note(d, rows, "Odds ratio")])
    if o["chart"] and p <= 40:
        if o["link"] == "logit":
            res.chart(ratios_chart(d, rows, "Odds ratio", f"the odds of a higher {ctx.short(y_name)}", n, of=" for a higher category"))
        else:
            res.chart(coefficient_chart(rows, ctx.short(y_name), n, unit="the probit index"))
    if o["predicted"] and K <= 8:
        whole, slope_at = (expit, lambda v: expit(v) * expit(-v)) if o["link"] == "logit" else (stats.norm.cdf, stats.norm.pdf)

        def chances(row):
            at = f.beta[p:] - row @ f.beta[:p]                                    # each threshold, less the case's own line
            below, steep = np.r_[0.0, whole(at), 1.0], slope_at(at)
            G = np.zeros((K + 1, p + K - 1))                                      # how the chance of being at or below each category moves
            G[1:K, :p] = -steep[:, None] * row
            G[np.arange(1, K), p + np.arange(K - 1)] = steep
            return np.diff(below), np.diff(G, axis=0)

        for c in covs[:3]:
            res.chart(predicted_shares(ctx, d, f, df, w, c, y_name, [ctx.vlabel(y_name, l) for l in levels], chances, n))
    res.table("Thresholds", [col("cut", "Between", "text"), col("b", "Estimate"), col("se", "Std. error")], [{"cut": f"{ctx.vlabel(y_name, levels[k])} | {ctx.vlabel(y_name, levels[k + 1])}", "b": f.beta[p + k], "se": se[p + k]} for k in range(K - 1)])
    res.plain(plain_link(rows, ctx.short(y_name), d=d, leans=(f"tended to be higher on {ctx.short(y_name)}", f"tended to be lower on {ctx.short(y_name)}"), whole=pm))
    res.sentence(fit_text + effects_sentence(d, rows, exp=o["link"] == "logit").replace("Significant predictors:", "Significant predictors of a higher category:" if o["link"] != "logit" else "Significant predictors of a higher category (change in the odds):"))
    res.code = ctx.code_intro([y_name] + covs + factors) + (
        f"from statsmodels.miscmodels.ordinal_model import OrderedModel\nd = df.dropna(subset={[y_name] + covs + factors!r})\n{large_units(df, covs)}"
        + (f"X = pd.get_dummies(d[{covs + factors!r}], columns={factors!r}, drop_first=True, dtype=float)\n" if factors else f"X = d[{covs!r}]\n")
        + f"model = OrderedModel(d[{y_name!r}].astype('category').cat.as_ordered(), X, distr={o['link']!r}).fit(method='bfgs')\nprint(model.summary())  # the last rows are the lowest cut between two categories, then the log of each step up to the next\n")
    return res


# ---------------------------------------------------------------- mixed models

@procedure(
    "mixed", "predict", "Mixed models", "Which things predict an outcome when cases come in clusters, such as pupils in schools or repeat visits?",
    slots=[Slot("dependent", "Outcome", measures=("scale", "ordinal", "nominal"), types=("number", "text"), hint="A measure, a yes-or-no answer or a count")] + PREDICTORS + [Slot("cluster", "Cluster (what the cases are grouped in)", measures=("nominal", "ordinal", "scale"), types=("number", "text")),
                                                                                   Slot("slope", "Predictor whose effect varies between clusters", measures=NUM, min=0), TOGETHER],
    options=[Opt("family", "Kind of outcome", "select", "auto", (("auto", "What suits it"), ("gaussian", "An ordinary measure"), ("logit", "Yes or no"), ("poisson", "A count (Poisson)"), ("negbin", "A count with extra spread (negative binomial)")),
                 hint="What suits it is yes or no for groups, and an ordinary measure for numbers"),
             Opt("event", "Category to predict (empty: read from the words, or the higher one)", "text", "", levels_of="dependent", show_if={"family": ["auto", "logit"]}),
             Opt("reml", "Estimate by REML (the usual choice)", "check", True, hint="For an ordinary measure", show_if={"family": ["auto", "gaussian"]}), Opt("chart", "Chart of the fixed effects", "check", True),
             Opt("save", SAVE, "check", False, hint=SAVE_HINT + " The predicted value takes in how the case's cluster differs from the average one.")],
    weights="ignored",
    about="A multilevel model (linear, logistic, Poisson or negative binomial) with a random intercept for each cluster and, if you ask, a random slope. Reports fixed effects, with odds or rate ratios where they apply, how much the clusters differ, and the intraclass correlation.",
)
def mixed(ctx, slots, o):
    y_name, covs, factors, cluster = slots["dependent"][0], slots["covariates"], slots["factors"], slots["cluster"][0]
    slope = slots["slope"][0] if slots["slope"] else None
    if slope and slope not in covs:
        raise Problem(f"Put {slope} among the predictors that are measures as well, so its average effect is in the model.")
    var = ctx.var(y_name)
    fam = o["family"]
    if fam == "auto":
        fam = "logit" if var["measure"] == "nominal" or var["type"] != "number" else "gaussian"
    if fam != "logit" and var["type"] != "number":
        raise Problem(f"{ctx.short(y_name)} holds words, so it can only be modelled as yes or no. Choose Yes or no under Kind of outcome.")
    res = Result({"gaussian": "Linear", "logit": "Logistic", "poisson": "Poisson", "negbin": "Negative binomial"}[fam] + " mixed model")
    together = chosen(ctx, slots, covs + factors)
    df = ctx.frame([y_name] + covs + factors + [cluster], numeric=([] if fam == "logit" else [y_name]) + covs).sort_values(cluster, kind="stable")
    if fam != "logit":                          # which has its own words for an outcome with one answer (binary_outcome)
        must_vary(ctx, df, [y_name])
    groups = df[cluster]
    n_groups = groups.nunique()
    if n_groups < 3:
        raise Problem(f"{ctx.short(cluster)} has {n_groups} clusters among the cases used; a mixed model needs several (ideally 20 or more).")
    if n_groups == len(df):
        raise Problem(f"Every case has its own value of {ctx.short(cluster)}, so there are no clusters to model.")
    if fam in ("gaussian", "logit") and df.groupby(cluster)[y_name].nunique().max() == 1:
        raise Problem(f"{ctx.short(y_name)} is the same for every case of each {ctx.short(cluster, 30)}, so there is nothing within the clusters to model. Make one row for each {ctx.short(cluster, 30)} with Aggregate, under Data, and run a regression on those.")
    sizes = groups.value_counts()
    res.table("Clusters", [col("what", "", "text"), col("value", "Value", "auto")], [{"what": "Cases", "value": len(df)}, {"what": f"Clusters ({ctx.short(cluster, 30)})", "value": int(n_groups)},
                                                                                      {"what": "Smallest cluster", "value": int(sizes.min())}, {"what": "Average cluster", "value": float(sizes.mean())}, {"what": "Largest cluster", "value": int(sizes.max())}])
    if fam != "gaussian":
        return _mixed_ratios(ctx, res, df, y_name, covs, factors, cluster, slope, fam, o, together)
    if df[y_name].nunique() == 2:
        res.notice(f"{ctx.short(y_name)} has only two values. If they mean yes and no, choose Yes or no under Kind of outcome.")
    y = df[y_name].to_numpy(dtype="float64")
    d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
    must_leave_some(ctx, y_name, y, left_by(d.X, y))
    f = fit_mixed(y, d.X, pd.factorize(groups)[0], df[slope].to_numpy(dtype="float64") if slope else None, o["reml"])
    if f is None:
        raise Problem("The model did not settle on an answer. Try without the varying effect, or with fewer predictors.")
    n = len(df)
    cov_re, resid_var = f.between, f.within
    beta, se = f.beta, np.sqrt(np.diag(f.cov))
    rows, free = [], f.freedom(np.eye(d.X.shape[1]))
    for j, name in enumerate(d.names):
        t, half = beta[j] / se[j], float(stats.t.ppf(0.975, free[j])) * se[j]
        rows.append({"term": name, "b": beta[j], "se": se[j], "stat": t, "df": float(free[j]), "p": float(2 * stats.t.sf(abs(t), free[j])), "lo": beta[j] - half, "hi": beta[j] + half})
    res.table("Fixed effects", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t"), col("df", "df", "num1"), col("p", "p", "p"), col("lo", "95% CI from"), col("hi", "to")], rows, [reference_note(d), interaction_note(d), "The degrees of freedom are Satterthwaite's, which are few for what varies only from one cluster to the next."])
    both = [t.cols for t in d.terms if t.kind == "interaction"][:1]
    pair = told_together(ctx, res, d, df, None, f.beta, f.cov, ctx.short(y_name), n, dfe=freedom_together(f, np.eye(d.X.shape[1])[both[0]]), chart=o["chart"]) if together else None
    vrows = [{"part": "Between clusters: intercept", "var": float(cov_re[0, 0]), "sd": math.sqrt(max(cov_re[0, 0], 0))}]
    if slope:
        vrows.append({"part": f"Between clusters: effect of {ctx.short(slope, 30)}", "var": float(cov_re[1, 1]), "sd": math.sqrt(max(cov_re[1, 1], 0))})
        den = math.sqrt(cov_re[0, 0] * cov_re[1, 1])
        vrows.append({"part": "Correlation of intercept and effect", "var": float(cov_re[0, 1] / den) if den > 0 else None})
    vrows.append({"part": "Within clusters (residual)", "var": resid_var, "sd": math.sqrt(resid_var)})
    if cov_re[0, 0] == 0 and not slope:
        res.notice(f"The cases in one cluster of {ctx.short(cluster, 30)} were no more alike than cases from different ones, so the variation between clusters is put at nought.", "info")
    elif slope and (np.any(np.diag(cov_re) == 0) or abs(cov_re[0, 1]) >= (1 - 1e-6) * math.sqrt(cov_re[0, 0] * cov_re[1, 1])):
        res.notice(f"There is too little in these data to tell how the effect of {ctx.short(slope, 30)} varies between clusters apart from how the clusters differ overall (R's lme4 calls this a singular fit). "
                   "Take the average effects as they are, but leave the varying effect out unless you have a reason to keep it.", "warn")
    icc = float(cov_re[0, 0] / (cov_re[0, 0] + resid_var))
    res.table("Variance components", [col("part", "", "text"), col("var", "Variance"), col("sd", "Std. deviation")], vrows,
              [f"Intraclass correlation = {icc:.3f}: about {icc * 100:.0f}% of the variation left over lies between clusters." if not slope else "", f"{'REML' if o['reml'] else 'Maximum likelihood'} estimates. Log likelihood = {f.llf:.2f}."])
    # Is the random intercept needed? Compare with the same model without it.
    ols = fit_ols(y, d.X)
    if not slope and not o["reml"]:
        ll0 = -n / 2 * (math.log(2 * math.pi * ols.sse / n) + 1)
        lr = max(0.0, 2 * (f.llf - ll0))
        res.blocks[-1]["footnotes"].append(f"Against a model with no clusters: likelihood-ratio chi-square(1) = {lr:.2f}, {fmt_p(0.5 * float(stats.chi2.sf(lr, 1)))} (halved, as a variance cannot be negative).")
    res.plain((pair["plain"] if pair else plain_link(rows, ctx.short(y_name), d=d)) + alike_said(ctx, cluster))
    res.sentence(f"With {int(n_groups)} clusters of {ctx.short(cluster, 30)} allowed for" + (f" (intraclass correlation = {fmt_num(icc, 3)})" if not slope else "") + ", " + effects_sentence(d, rows)[0].lower() + effects_sentence(d, rows)[1:] + (pair["sentence"] if pair else ""))
    if o["chart"] and 1 < d.p <= 41:        # a model with no predictors has no effect to draw
        res.chart(coefficient_chart(rows, ctx.short(y_name), n) if together else effects_chart(d, rows, None, ctx.short(y_name), n))
    if o["save"]:
        res.save = to_save(df, ctx.short(y_name), mixed_predicted(f, y, d.X, pd.factorize(groups)[0], df[slope].to_numpy(dtype="float64") if slope else None), y)
    shape = terms(covs, factors, ctx.against, together=together) or "1"
    res.code = ctx.code_intro([y_name] + covs + factors + [cluster]) + f"import statsmodels.formula.api as smf\nd = df.dropna(subset={[y_name] + covs + factors + [cluster]!r})\nmodel = smf.mixedlm('{y_name} ~ {shape}', data=d, groups=d[{cluster!r}]{', re_formula=' + repr('~' + slope) if slope else ''}).fit(reml={o['reml']}{", method=['powell', 'lbfgs']" if slope else ", method='bfgs', gtol=1e-8"})\nprint(model.summary())  # Tally's standard errors are lme4's, a little different from these\n" + (
        f"# With an effect that varies, statsmodels can stop short of the answer. In R, lme4 gives Tally's figures:\n#   lmer({y_name} ~ {terms(covs, factors, ctx.against, r=True, together=together) or '1'} + ({slope} | {cluster}), data = df, REML = {str(o['reml']).upper()})\n" if slope else "")
    return res


def _mixed_ratios(ctx, res, df, y_name, covs, factors, cluster, slope, fam, o, together=()):
    """A mixed model of a yes-or-no answer or a count (multilevel.py)."""
    from ..multilevel import fit_clustered

    if fam == "logit":
        y, yes, no = binary_outcome(ctx, df, y_name, o["event"])
        outcome = f"{ctx.short(y_name)} is {yes}"
    else:
        y, outcome = df[y_name].to_numpy(dtype="float64"), ctx.short(y_name)
        if np.any(y < 0) or np.any(np.mod(y, 1) != 0):
            raise Problem(f"{ctx.short(y_name)} is not a count (whole numbers, none below zero), which this kind of model needs.")
    d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
    codes = pd.factorize(df[cluster])[0]
    with naming_groups(ctx, df, y, factors, covs, (no, yes) if fam == "logit" else None, together):
        f = fit_clustered(fam, y, d.X, codes, df[slope].to_numpy(dtype="float64") if slope else None)
    if fam == "negbin" and f.spread is None:
        res.notice("Within the clusters these counts vary no more than a Poisson model allows, so this is the Poisson model.")
    elif fam == "poisson" and f.odd > 1.5:
        res.notice(f"The counts vary more than a Poisson model allows (Pearson chi-square / df = {f.odd:.2f}, and 1 is what it expects), which makes its intervals too narrow. Choose the count with extra spread under Kind of outcome.", "warn")
    ratio_name, short, n = "Odds ratio" if fam == "logit" else "Rate ratio", ctx.short(cluster, 30), len(df)
    rows, se = [], np.sqrt(np.diag(f.cov))
    for j, name in enumerate(d.names):
        z, lo, hi = f.beta[j] / se[j], f.beta[j] - 1.959964 * se[j], f.beta[j] + 1.959964 * se[j]
        rows.append({"term": name, "b": f.beta[j], "se": se[j], "stat": z, "p": float(2 * stats.norm.sf(abs(z))), **(ratios(name, f.beta[j], lo, hi) if j else {})})
    res.table("Fixed effects", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "z"), col("p", "p", "p"), col("exp", ratio_name), col("exp_lo", "95% CI from"), col("exp_hi", "to")], rows,
              [f"Predicting {ctx.short(y_name)} = {yes}." if fam == "logit" else "", f"{ratio_name}s compare cases from the same cluster of {short}. For the average across the whole population, use Generalised estimating equations.", reference_note(d), interaction_note(d), steps_note(d, rows, ratio_name), "p values use the normal distribution (Wald z)."])
    own = f.between
    size = math.sqrt(own[0, 0])
    parts = [{"part": "Between clusters: intercept", "var": float(own[0, 0]), "sd": size}]
    if slope:
        den = math.sqrt(own[0, 0] * own[1, 1])
        parts += [{"part": f"Between clusters: effect of {ctx.short(slope, 30)}", "var": float(own[1, 1]), "sd": math.sqrt(own[1, 1])},
                  {"part": "Correlation of intercept and effect", "var": float(own[0, 1] / den) if den > 0 else None}]
        if den == 0 or abs(own[0, 1]) >= (1 - 1e-6) * den:
            res.notice(f"There is too little in these data to tell how the effect of {ctx.short(slope, 30)} varies between clusters apart from how the clusters differ overall. "
                       "Take the average effects as they are, but leave the varying effect out unless you have a reason to keep it.", "warn")
    elif size == 0:
        res.notice(f"The cases in one cluster of {short} were no more alike than cases from different ones, so the variation between clusters is put at nought.")
    if f.spread is not None:
        parts.append({"part": "Extra spread of the counts (theta)", "var": f.spread})
    notes, alike = [], ""
    if not slope:
        middle = math.exp(math.sqrt(2) * size * stats.norm.ppf(0.75))
        notes.append(f"Median {ratio_name.lower()} = {middle:.2f}: for two like cases from different clusters, the {'odds' if fam == 'logit' else 'rate'} in the higher of the two is typically {middle:.2f} times that in the other.")
        if fam == "logit":
            icc = own[0, 0] / (own[0, 0] + math.pi ** 2 / 3)
            notes.append(f"Intraclass correlation = {icc:.3f}, on the scale of the log odds.")
            alike = f" (intraclass correlation = {fmt_num(icc, 3)})"
        lr = max(0.0, 2 * (f.llf - fit_glm(y, d.X, "poisson" if f.spread is None and fam != "logit" else fam).llf))
        notes.append(f"Against a model with no clusters: likelihood-ratio chi-square(1) = {lr:.2f}, {fmt_p(0.5 * float(stats.chi2.sf(lr, 1)))} (halved, as a variance cannot be negative).")
    if f.spread is not None:
        notes.append("The variance of a count is its average plus the average squared over theta, so a small theta means much extra spread.")
    res.table("Variance components", [col("part", "", "text"), col("var", "Variance"), col("sd", "Std. deviation")], parts,
              notes + [f"Maximum likelihood by adaptive quadrature. Log likelihood = {f.llf:.2f}."])
    words = effects_sentence(d, rows, exp=True)
    pair = told_together(ctx, res, d, df, None, f.beta, f.cov, f"“{yes}”" if fam == "logit" else outcome, n, inverse=expit if fam == "logit" else np.exp, share=fam == "logit", chart=o["chart"]) if together else None
    res.plain((pair["plain"] if pair else plain_link(rows, ctx.short(y_name), d=d, **({"odds_of": yes} if fam == "logit" else {"times": True}))) + alike_said(ctx, cluster))
    res.sentence(f"With {codes.max() + 1} clusters of {short} allowed for{alike}, " + words[0].lower() + words[1:] + (pair["sentence"] if pair else ""))
    if o["chart"] and 1 < d.p <= 41:
        res.chart(ratios_chart(d, rows, ratio_name, f"the odds of “{yes}”" if fam == "logit" else outcome, n))
    if o["save"]:
        res.save = to_save(df, outcome, f.mu, y, "Predicted chance that" if fam == "logit" else "Predicted")
    res.code = ctx.code_intro([y_name] + covs + factors + [cluster]) + clustered_sketch(y_name, target(df[y_name], y == 1) if fam == "logit" else None, covs, factors, cluster, slope, "poisson" if fam == "negbin" and f.spread is None else fam, ctx.against, together)
    return res


# ---------------------------------------------------------------- GEE

def cluster_errors(model, beta: np.ndarray) -> np.ndarray:
    """The covariance of a GEE's coefficients that holds whatever the working
    correlation, with each cluster's part in its own fit taken back out
    (Mancl and DeRouen 2001). Without that it is too small where clusters
    are few: with 12 of them a 95% interval holds the truth 88 times in 100.
    Theirs has the inverse of a matrix as wide as the cluster is large, and
    this the same from one as wide as there are coefficients."""
    p = len(beta)
    parts, scores = [], []
    for i, (y, X) in enumerate(zip(model.endog_li, model.exog_li)):
        eta = X @ beta
        mu = model.family.link.inverse(eta)
        D = X * np.asarray(model.family.link.inverse_deriv(eta))[:, None]
        VD, Vr = model.cov_struct.covariance_matrix_solve(mu, i, np.sqrt(model.family.variance(mu)), (D, y - mu))
        parts.append(D.T @ VD)
        scores.append(D.T @ Vr)
    parts, scores = np.array(parts), np.array(scores)
    bread = np.linalg.inv(parts.sum(axis=0))
    own = np.array([np.linalg.lstsq(np.eye(p) - S @ bread, u, rcond=None)[0] for S, u in zip(parts, scores)])
    return bread @ (own.T @ own) @ bread


@procedure(
    "gee", "predict", "Generalised estimating equations", "Which things predict an outcome measured several times on the same people or within clusters, on average across the population?",
    slots=[Slot("dependent", "Outcome", measures=("scale", "ordinal", "nominal"))] + PREDICTORS + [Slot("cluster", "Person or cluster", measures=("nominal", "ordinal", "scale"), types=("number", "text")), TOGETHER],
    options=[Opt("family", "Kind of outcome", "select", "gaussian", (("gaussian", "An ordinary measure"), ("logit", "Yes or no, coded 0 and 1"), ("poisson", "A count"))),
             Opt("structure", "How a cluster's cases relate", "select", "exchangeable", (("exchangeable", "All equally alike (exchangeable)"), ("independence", "Unrelated (independence)"), ("ar1", "Nearer in order, more alike (AR 1)"))),
             Opt("chart", "Chart of the coefficients or ratios", "check", True)],
    weights="ignored",
    about="Population-averaged models with robust standard errors that allow for cases in the same cluster being alike.",
    one_of=ONE_PREDICTOR,
)
def gee(ctx, slots, o):
    import statsmodels.api as sm

    need_predictors(slots)
    res = Result("Generalised estimating equations")
    y_name, covs, factors, cluster = slots["dependent"][0], slots["covariates"], slots["factors"], slots["cluster"][0]
    together = chosen(ctx, slots, covs + factors)
    df = ctx.frame([y_name] + covs + factors + [cluster], numeric=[y_name] + covs).sort_values(cluster, kind="stable")
    if not len(df):
        raise Problem("No case has a value for all of these.")
    y = df[y_name].to_numpy(dtype="float64")
    fam = o["family"]
    if fam == "logit" and not set(np.unique(y)) <= {0.0, 1.0}:
        raise Problem(f"{ctx.short(y_name)} must be coded 0 and 1 for a yes-or-no model.")
    if fam == "poisson" and (np.any(y < 0) or np.any(np.mod(y, 1) != 0)):
        raise Problem(f"{ctx.short(y_name)} is not a count.")
    if np.ptp(y) == 0:
        raise Problem(f"{ctx.short(y_name)} is the same for every case used, so there is nothing to model.")
    groups = pd.factorize(df[cluster])[0]
    n_groups = int(groups.max()) + 1
    if n_groups < 10:
        raise Problem(f"{ctx.short(cluster)} has {n_groups} clusters among the cases used; these standard errors need many more (ideally 40 or more).")
    d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
    if fam == "gaussian":
        must_leave_some(ctx, y_name, y, left_by(d.X, y))
    family = {"gaussian": sm.families.Gaussian(), "logit": sm.families.Binomial(), "poisson": sm.families.Poisson()}[fam]
    struct = {"exchangeable": sm.cov_struct.Exchangeable(), "independence": sm.cov_struct.Independence(), "ar1": sm.cov_struct.Autoregressive(grid=True)}[o["structure"]]
    # How alike a cluster's cases are is worked out from the pairs of cases that share one.
    shared = np.bincount(groups)
    if o["structure"] != "independence" and float((shared * (shared - 1) / 2).sum()) <= d.p:
        alone = int((shared > 1).sum())
        raise Problem(f"{'None' if not alone else 'Only ' + str(alone)} of the {n_groups:,} clusters of {ctx.short(cluster)} {'has' if alone < 2 else 'have'} more than one case, too few to say how alike the cases of a cluster are. "
                      "Check that this variable is the one that says which cases belong together, or choose Unrelated under How a cluster's cases relate.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            r = sm.GEE(y, d.X, groups=groups, family=family, cov_struct=struct).fit(maxiter=100)
        except ValueError:
            raise Problem("The model could not be fitted to these data. Try fewer predictors, or another kind of outcome.") from None
    beta = np.asarray(r.params)
    ratio = fam in ("logit", "poisson")
    if ratio:
        with naming_groups(ctx, df, y, factors, covs, ("0", "1") if fam == "logit" else None, together):
            check_settled(beta, np.asarray(r.cov_naive), d.X, NOUGHT if fam == "poisson" else SEPARATED)
    try:
        cov = cluster_errors(r.model, beta)
    except np.linalg.LinAlgError:
        cov = np.full((len(beta), len(beta)), np.nan)
    se, free = np.sqrt(np.diag(cov)), max(n_groups - len(beta), 1)
    alike = getattr(struct, "dep_params", None)
    possible = o["structure"] == "independence" or alike is None or np.all(np.abs(alike) < 1)          # no correlation is past 1
    if not (possible and np.isfinite(beta).all() and np.isfinite(se).all()):
        raise Problem("The model has no answer on these data. Try fewer predictors, or choose Unrelated under How a cluster's cases relate.")
    if not r.converged:
        res.notice("The model did not settle on one answer, so its figures are only near. Fewer predictors may help.", "warn")
    rows = []
    for j, name in enumerate(d.names):
        t, half = beta[j] / se[j], float(stats.t.ppf(0.975, free)) * se[j]
        row = {"term": name, "b": beta[j], "se": se[j], "stat": t, "p": float(2 * stats.t.sf(abs(t), free)), "lo": beta[j] - half, "hi": beta[j] + half}
        if ratio and j > 0:
            row.update(ratios(name, row["b"], row["lo"], row["hi"]))
        rows.append(row)
    alpha = getattr(struct, "dep_params", None)
    info = [{"what": "Cases", "value": len(df)}, {"what": f"Clusters ({ctx.short(cluster, 30)})", "value": n_groups}, {"what": "Largest cluster", "value": int(np.bincount(groups).max())}]
    if o["structure"] != "independence" and alpha is not None:
        info.append({"what": "Working correlation within a cluster", "value": float(np.atleast_1d(alpha)[0])})
    info.append({"what": "Scale", "value": float(r.scale)})
    res.table("Model", [col("what", "", "text"), col("value", "Value", "auto")], info)
    ratio_name = "Odds ratio" if fam == "logit" else "Rate ratio"
    res.table("Coefficients", [col("term", "", "text"), col("b", "B"), col("se", "Robust std. error"), col("stat", "t"), col("p", "p", "p")] + ([col("exp", ratio_name), col("exp_lo", "95% CI from"), col("exp_hi", "to")] if ratio else [col("lo", "95% CI from"), col("hi", "to")]), rows,
              [reference_note(d), interaction_note(d), steps_note(d, rows, ratio_name) if ratio else "", f"Standard errors are the robust (sandwich) ones, which hold even if the working correlation is wrong, corrected for how few clusters there are (Mancl and DeRouen). Tests use t with {free:,} degrees of freedom, the clusters less the coefficients."])
    pair = told_together(ctx, res, d, df, None, beta, cov, f"“1” on {ctx.short(y_name, 40)}" if fam == "logit" else ctx.short(y_name), len(df), dfe=free, inverse=_FROM_ITS_SCALE.get(fam, np.exp), share=fam == "logit", chart=o["chart"]) if together else None
    res.plain((pair["plain"] if pair else plain_link(rows, ctx.short(y_name), d=d, **({"odds_of": "1"} if fam == "logit" else {"times": True} if ratio else {}))) + alike_said(ctx, cluster))
    res.sentence(f"Allowing for cases in the same cluster of {ctx.short(cluster, 30)} being alike, " + effects_sentence(d, rows, exp=ratio)[0].lower() + effects_sentence(d, rows, exp=ratio)[1:] + (pair["sentence"] if pair else ""))
    if o["chart"] and d.p <= 41:
        if ratio:
            res.chart(ratios_chart(d, rows, ratio_name, ctx.short(y_name), len(df)))
        else:
            res.chart(coefficient_chart(rows, ctx.short(y_name), len(df)) if together else effects_chart(d, rows, None, ctx.short(y_name), len(df)))
    res.code = ctx.code_intro([y_name] + covs + factors + [cluster]) + f"import statsmodels.api as sm\nimport statsmodels.formula.api as smf\nd = df.dropna(subset={[y_name] + covs + factors + [cluster]!r}).sort_values({cluster!r}, kind='stable')\nmodel = smf.gee('{y_name} ~ {terms(covs, factors, ctx.against, together=together)}', groups={cluster!r}, data=d, family=sm.families.{type(family).__name__}(), cov_struct=sm.cov_struct.{type(struct).__name__}({'grid=True' if o['structure'] == 'ar1' else ''})).fit(maxiter=200, cov_type='bias_reduced')\nprint(model.summary())  # Tally's p values and intervals go by t with {free} degrees of freedom\n"
    return res


# ---------------------------------------------------------------- mediation and moderation

@procedure(
    "mediation", "predict", "Mediation", "Does one thing affect an outcome by way of something in between?",
    slots=[Slot("x", "Cause (X)", measures=NUM), Slot("m", "In between (the mediator, M)", measures=NUM), Slot("y", "Outcome (Y)", measures=NUM), Slot("covariates", "Allowing for", measures=NUM, min=0, max=None)],
    options=[Opt("samples", "Bootstrap samples", "number", 2000, min=200, max=10000), Opt("seed", "Random seed", "number", 1, min=0, max=999999),
             Opt("chart", "Path diagram", "check", True)],
    weights="ignored",
    about="The indirect effect (a × b) of X on Y through M, with a percentile bootstrap confidence interval and the Sobel test.",
)
def mediation(ctx, slots, o):
    x, m, y, covs = slots["x"][0], slots["m"][0], slots["y"][0], slots["covariates"]
    if len({x, m, y} | set(covs)) < 3 + len(covs):
        raise Problem("Each variable can be used once.")
    res = Result("Mediation")
    df = ctx.frame([x, m, y] + covs, numeric=[x, m, y] + covs)
    must_vary(ctx, df, [x, m, y])
    n = len(df)
    if n < 10 + len(covs):
        raise Problem("There are too few complete cases.")
    C = df[covs].to_numpy(dtype="float64").reshape(n, len(covs))
    xv, mv, yv = (df[v].to_numpy(dtype="float64") for v in (x, m, y))
    one = np.ones(n)
    Xa = np.column_stack([one, xv, C])
    Xb = np.column_stack([one, xv, mv, C])
    fa, fb, fc = fit_ols(mv, Xa), fit_ols(yv, Xb), fit_ols(yv, Xa)
    must_leave_some(ctx, y, yv, fb.resid)
    a, b, cp, c = fa.beta[1], fb.beta[2], fb.beta[1], fc.beta[1]
    sa, sb = fa.se[1], fb.se[2]
    ind = a * b
    sobel_se = math.sqrt(a * a * sb * sb + b * b * sa * sa)
    sobel_z = ind / sobel_se if sobel_se > 0 else float("nan")
    B = int(o["samples"])
    if n * B > 60_000_000:
        B = max(200, 60_000_000 // n)
    rng = np.random.default_rng(int(o["seed"]))
    boots = np.empty(B)
    # A resample is the cases counted as often as they were drawn, so each fit is the small system
    # X'WX b = X'Wy with W those counts: the same answer as fitting the resampled rows, without making them.
    # Columns are scaled to unit size first so the small system stays well conditioned; the paths are
    # scaled back. Xb is Xa with M after X, so one cross-product serves both fits.
    Z = np.column_stack([one, xv, mv, C, yv])
    scale = np.abs(Z).max(axis=0)
    scale[scale == 0] = 1.0
    Z = Z / scale
    ia = [0, 1] + list(range(3, 3 + len(covs)))
    ib = [0, 1, 2] + list(range(3, 3 + len(covs)))
    for i in range(B):
        w_ = np.bincount(rng.integers(0, n, n), minlength=n).astype("float64")
        G = Z.T @ (Z * w_[:, None])
        ba = np.linalg.lstsq(G[np.ix_(ia, ia)], G[ia, 2], rcond=None)[0]
        bb = np.linalg.lstsq(G[np.ix_(ib, ib)], G[ib, -1], rcond=None)[0]
        boots[i] = (ba[1] * scale[2] / scale[1]) * (bb[2] * scale[-1] / scale[2])
    lo, hi = np.percentile(boots, [2.5, 97.5])

    def path(label, f, j):
        t, p = f.t_test(j)
        l, h = f.ci(j)
        return {"path": label, "b": f.beta[j], "se": f.se[j], "stat": t, "p": p, "lo": l, "hi": h}

    path_rows = [path(f"a: {ctx.short(x, 30)} → {ctx.short(m, 30)}", fa, 1), path(f"b: {ctx.short(m, 30)} → {ctx.short(y, 30)} (allowing for X)", fb, 2),
                 path(f"c: total effect of {ctx.short(x, 30)} on {ctx.short(y, 30)}", fc, 1), path("c′: direct effect (allowing for M)", fb, 1)]
    res.table("Paths", [col("path", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t"), col("p", "p", "p"), col("lo", "95% CI from"), col("hi", "to")], path_rows, [f"{n:,} cases with every variable." + (" Allowing for " + ", ".join(ctx.short(v, 30) for v in covs) + "." if covs else "")])
    res.table("Indirect effect (a × b)", [col("effect", "Effect"), col("boot_se", "Bootstrap std. error"), col("lo", "95% CI from"), col("hi", "to"), col("sobel_z", "Sobel z"), col("sobel_p", "Sobel p", "p"), col("share", "Share of total effect", "pct")],
              [{"effect": ind, "boot_se": float(boots.std(ddof=1)), "lo": float(lo), "hi": float(hi), "sobel_z": sobel_z, "sobel_p": float(2 * stats.norm.sf(abs(sobel_z))), "share": 100 * ind / c if abs(c) > 1e-12 and ind * c > 0 else None}],
              [f"Percentile bootstrap interval from {B:,} resamples (seed {int(o['seed'])}). The effect is taken as real when the interval does not include zero.", "A cross-sectional mediation shows a pattern consistent with a pathway; it cannot prove the order of cause and effect."])
    real = lo > 0 or hi < 0
    _, pc = fb.t_test(1)
    kind = ("full" if not significant(pc) else "partial") if real else "no"
    run = lambda b: "higher" if b > 0 else "lower"
    res.plain((f"{'The' if kind == 'full' else 'Part of the'} link between {ctx.short(x, 40)} and {ctx.short(y, 40)} seems to run through {ctx.short(m, 40)}: cases higher on {ctx.short(x, 40)} tended to be {run(a)} on {ctx.short(m, 40)}, "
               f"and cases higher on {ctx.short(m, 40)} tended to be {run(b)} on {ctx.short(y, 40)}. That fits one thing leading to the next, and does not prove it.") if real
              else f"There is no clear sign that a link between {ctx.short(x, 40)} and {ctx.short(y, 40)} runs through {ctx.short(m, 40)}.")
    res.sentence(f"The indirect effect of {ctx.short(x, 40)} on {ctx.short(y, 40)} through {ctx.short(m, 40)} was {'significant' if real else 'not significant'}, a × b = {fmt_effect(ind, 3)}, 95% bootstrap CI [{fmt_effect(lo, 3)}, {fmt_effect(hi, 3)}]. "
                 + (f"The direct effect {'remained significant' if significant(pc) else 'was no longer significant'} (c′ = {fmt_effect(cp, 3)}, {fmt_p(pc)}), a pattern of {kind} mediation." if real else "There is no evidence of mediation."))
    if o["chart"]:
        pa, pb, pcc, pcp = path_rows
        edge = lambda name, r, frm, to: {"name": name, "from": frm, "to": to, "b": r["b"], "lo": r["lo"], "hi": r["hi"], "p": r["p"]}
        res.chart(told({"kind": "paths", "title": f"{ctx.short(x, 30)} → {ctx.short(m, 30)} → {ctx.short(y, 30)}",
                        "nodes": {"x": ctx.short(x), "m": ctx.short(m), "y": ctx.short(y)},
                        "paths": [edge("a", pa, "x", "m"), edge("b", pb, "m", "y"), edge("c′", pcp, "x", "y")],
                        "total": {"b": pcc["b"], "lo": pcc["lo"], "hi": pcc["hi"], "p": pcc["p"]},
                        "indirect": {"b": ind, "lo": float(lo), "hi": float(hi)}, "decimals": 3},
                       headline=(f"{ctx.short(x, 40)} worked on {ctx.short(y, 40)} partly through {ctx.short(m, 40)}" if real and kind == "partial"
                                 else f"{ctx.short(x, 40)} worked on {ctx.short(y, 40)} through {ctx.short(m, 40)}" if real
                                 else f"No sign that {ctx.short(x, 40)} worked on {ctx.short(y, 40)} through {ctx.short(m, 40)}"),
                       description=(f"A path diagram: {ctx.short(x, 40)} to {ctx.short(m, 40)} (a = {fmt_effect(pa['b'], 3)}, {fmt_p(pa['p'])}), {ctx.short(m, 40)} to {ctx.short(y, 40)} allowing for {ctx.short(x, 40)} "
                                    f"(b = {fmt_effect(pb['b'], 3)}, {fmt_p(pb['p'])}), and the direct effect of {ctx.short(x, 40)} on {ctx.short(y, 40)} (c′ = {fmt_effect(pcp['b'], 3)}, {fmt_p(pcp['p'])}). "
                                    f"The indirect effect a × b is {fmt_effect(ind, 3)}, 95% bootstrap interval {fmt_effect(lo, 3)} to {fmt_effect(hi, 3)}; the total effect c is {fmt_effect(pcc['b'], 3)}."),
                       n=n))
    res.code = ctx.code_intro([x, m, y] + covs) + (f"import statsmodels.formula.api as smf\nd = df[{[x, m, y] + covs!r}].dropna()\na = smf.ols('{m} ~ {' + '.join([x] + covs)}', d).fit().params[{x!r}]\nb = smf.ols('{y} ~ {' + '.join([x, m] + covs)}', d).fit().params[{m!r}]\nprint('indirect effect', a * b)\n")
    return res


def _runs(flags):
    """The first and last index of each run of True in flags."""
    out, start = [], None
    for i, on in enumerate(flags):
        if on and start is None:
            start = i
        if not on and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(flags) - 1))
    return out


@procedure(
    "moderation", "predict", "Moderation", "Does the effect of one thing depend on the level of another?",
    slots=[Slot("x", "Predictor (X)", measures=NUM), Slot("w", "What its effect may depend on (the moderator)", measures=("scale", "ordinal", "nominal")), Slot("y", "Outcome (Y)", measures=NUM), Slot("covariates", "Allowing for", measures=NUM, min=0, max=None)],
    options=[Opt("chart", "Chart of the simple slopes", "check", True),
             Opt("jn", "Johnson-Neyman: the effect at every value of the moderator", "check", False, hint="Draws the effect of the predictor, with its 95% interval, across the whole range of a moderator that is a measure, and gives the values of the moderator where the interval leaves zero.")],
    about="A regression with an interaction between the predictor and the moderator (both centred), and the predictor's effect at low, average and high levels of the moderator.",
)
def moderation(ctx, slots, o):
    x, mod, y, covs = slots["x"][0], slots["w"][0], slots["y"][0], slots["covariates"]
    if len({x, mod, y} | set(covs)) < 3 + len(covs):
        raise Problem("Each variable can be used once.")
    res = Result("Moderation")
    df = ctx.frame([x, mod, y] + covs, numeric=[x, mod, y] + covs)
    must_vary(ctx, df, [x, mod, y])
    n = len(df)
    w = ctx.w(df) if ctx.weighted else None
    xv, wv, yv = (df[v].to_numpy(dtype="float64") for v in (x, mod, y))
    if np.ptp(xv) == 0 or np.ptp(wv) == 0:
        raise Problem("The predictor and the moderator must each vary.")
    mx, mw = np.average(xv, weights=w), np.average(wv, weights=w)
    sdw = math.sqrt(survey.wvar(wv, w)) if w is not None else wv.std(ddof=1)
    xc, wc = xv - mx, wv - mw
    C = df[covs].to_numpy(dtype="float64").reshape(n, len(covs))
    X = np.column_stack([np.ones(n), xc, wc, xc * wc, C])
    names = ["(Intercept)", f"{ctx.short(x, 30)} (centred)", f"{ctx.short(mod, 30)} (centred)", "Interaction"] + [ctx.short(v, 30) for v in covs]
    f = fit_ols(yv, X, w)
    must_leave_some(ctx, y, yv, f.resid)
    X0 = np.column_stack([np.ones(n), xc, wc, C])
    f0 = fit_ols(yv, X0, w)
    rows = []
    for j, name in enumerate(names):
        t, p = f.t_test(j)
        lo, hi = f.ci(j)
        rows.append({"term": name, "b": f.beta[j], "se": f.se[j], "stat": t, "p": p, "lo": lo, "hi": hi})
    res.table("Model", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t"), col("p", "p", "p"), col("lo", "95% CI from"), col("hi", "to")], rows,
              [f"R squared = {f.r2:.3f}; the interaction adds {max(f.r2 - f0.r2, 0):.3f}.", weights_note(ctx, n), "Predictor and moderator are centred on their means, so each one's B is its effect at the average of the other."])
    two = len(np.unique(wv)) == 2
    points = [(ctx.vlabel(mod, v), v - mw) for v in np.unique(wv)] if two else [("Low (mean − 1 SD)", -sdw), ("Average", 0.0), ("High (mean + 1 SD)", sdw)]
    slopes = []
    for label, at in points:
        L = np.zeros(X.shape[1])
        L[1], L[3] = 1.0, at
        est, se = f.contrast(L)
        t = est / se
        h = stats.t.ppf(0.975, f.df_resid) * se
        slopes.append({"at": label, "b": est, "se": se, "stat": t, "p": float(2 * stats.t.sf(abs(t), f.df_resid)), "lo": est - h, "hi": est + h, "_at": at})
    res.table(f"Effect of {ctx.short(x, 30)} at levels of {ctx.short(mod, 30)}", [col("at", ctx.short(mod, 30), "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t"), col("p", "p", "p"), col("lo", "95% CI from"), col("hi", "to")], [{k: v for k, v in s.items() if k != "_at"} for s in slopes])
    ti, pi = f.t_test(3)
    lows, highs = slopes[0], slopes[-1]
    step, more = a_step(xv)
    each = lambda s: f"{ctx.short(y, 40)} {fmt_effect(abs(s['b'] * step))} {'higher' if s['b'] > 0 else 'lower'}"
    where = lambda s, word: f"for “{s['at']}”" if two else f"where {ctx.short(mod, 40)} is {word}"
    res.plain(f"The link between {ctx.short(x, 40)} and {ctx.short(y, 40)} is not the same for everybody: {where(lows, 'low')}, {more} of {ctx.short(x, 40)} goes with {each(lows)}, and {where(highs, 'high')} with {each(highs)}. {chance(pi)}" if significant(pi)
              else f"Nothing shows that the link between {ctx.short(x, 40)} and {ctx.short(y, 40)} depends on {ctx.short(mod, 40)}. What difference there is could easily be chance.")
    res.sentence(f"The effect of {ctx.short(x, 40)} on {ctx.short(y, 40)} {'depended' if significant(pi) else 'did not depend significantly'} on {ctx.short(mod, 40)} (interaction B = {fmt_effect(f.beta[3], 3)}, t({int(f.df_resid)}) = {fmt_num(ti)}, {fmt_p(pi)})."
                 + (f" It was {fmt_effect(lows['b'], 3)} at “{lows['at']}” ({fmt_p(lows['p'])}) and {fmt_effect(highs['b'], 3)} at “{highs['at']}” ({fmt_p(highs['p'])})." if significant(pi) else ""))
    if o["jn"] and not two:
        # The effect of x at each value of the moderator, with its interval from the model's own covariance (design-based with a weight on).
        grid = np.linspace(float(wv.min()), float(wv.max()), 401)
        crit = stats.t.ppf(0.975, f.df_resid)
        eff = []
        for g in grid:
            L = np.zeros(X.shape[1])
            L[1], L[3] = 1.0, g - mw
            est, se = f.contrast(L)
            eff.append((float(g), est, est - crit * se, est + crit * se))
        sig = [lo > 0 or hi < 0 for _, _, lo, hi in eff]
        bounds = []
        for i in range(1, len(eff)):
            if sig[i] != sig[i - 1]:
                # Where the nearer interval end crosses zero, between the two grid points.
                (g0, _, l0, h0), (g1, _, l1, h1) = eff[i - 1], eff[i]
                a, b = (l0, l1) if (l0 > 0) != (l1 > 0) else (h0, h1)
                bounds.append(g0 + (g1 - g0) * (0 - a) / (b - a) if b != a else g1)
        along = in_step([float(np.std(wv))])
        region = ("everywhere in the range of the data" if all(sig) else "nowhere in the range of the data" if not any(sig) else
                  "; ".join(f"{along(eff[a_][0])} to {along(eff[b_][0])}" for a_, b_ in _runs(sig)))
        res.table("Johnson-Neyman", [col("what", "", "text"), col("value", ctx.short(mod, 30), "auto")],
                  [{"what": "The interval leaves zero at", "value": b} for b in bounds] or [{"what": "The interval never crosses zero in the range of the data", "value": None}],
                  [f"The effect of {ctx.short(x, 30)} is clear of zero (p < .05) {region if all(sig) or not any(sig) else f'where {ctx.short(mod, 30)} is {region}'}."])
        res.chart(told(line_chart(f"Effect of {ctx.short(x, 40)} across {ctx.short(mod, 40)}", [e[0] for e in eff[::4]],
                                  [{"name": f"Effect of {ctx.short(x, 30)}", "values": [e[1] for e in eff[::4]], "lo": [e[2] for e in eff[::4]], "hi": [e[3] for e in eff[::4]]},
                                   {"name": "No effect", "values": [0.0] * len(eff[::4]), "dashed": True}],
                                  x_label=ctx.short(mod), y_label=f"Effect of {ctx.short(x, 30)} (B)", numeric_x=True, studio=False, decimals=3),
                       headline=(f"The effect of {ctx.short(x, 40)} was clear of zero where {ctx.short(mod, 40)} was {region}" if any(sig) and not all(sig)
                                 else f"The effect of {ctx.short(x, 40)} was clear of zero {region}"),
                       description=(f"The effect of {ctx.short(x, 40)} on {ctx.short(y, 40)} (its B) at each value of {ctx.short(mod, 40)}, with a shaded 95% confidence band and a dashed line at zero. "
                                    + (f"The band leaves zero at {', '.join(along(b) for b in bounds)}." if bounds else "")),
                       n=n))
    if o["chart"]:
        xs = [float(np.percentile(xv, 5)), float(np.percentile(xv, 95))]
        cm = C.mean(axis=0) if len(covs) else np.zeros(0)
        series = []
        for s in slopes:
            vals = [float(f.beta[0] + f.beta[1] * (xx - mx) + f.beta[2] * s["_at"] + f.beta[3] * (xx - mx) * s["_at"] + (f.beta[4:] @ cm if len(covs) else 0.0)) for xx in xs]
            series.append({"name": s["at"], "values": vals})
        res.chart(told(line_chart(f"{ctx.short(y, 40)} by {ctx.short(x, 40)}, at levels of {ctx.short(mod, 40)}", xs, series, x_label=ctx.short(x), y_label=f"Predicted {ctx.short(y, 40)}", numeric_x=True, studio=False),
                       headline=(f"The effect of {ctx.short(x, 40)} on {ctx.short(y, 40)} depended on {ctx.short(mod, 40)}" if significant(pi)
                                 else f"No clear sign that {ctx.short(mod, 40)} changed the effect of {ctx.short(x, 40)} on {ctx.short(y, 40)}"),
                       description=f"Lines of predicted {ctx.short(y, 40)} across {ctx.short(x, 40)}, one for each of {len(series)} levels of {ctx.short(mod, 40)}. Lines that are not parallel show the effect changing.",
                       n=n))
    res.code = ctx.code_intro([x, mod, y] + covs) + (f"import statsmodels.formula.api as smf\nd = df[{[x, mod, y] + covs!r}].dropna()\nd['xc'] = d[{x!r}] - d[{x!r}].mean()\nd['wc'] = d[{mod!r}] - d[{mod!r}].mean()\nprint(smf.ols('{y} ~ xc * wc{''.join(' + ' + c for c in covs)}', d).fit().summary())\n")
    return res


MOST_EFFECTS = 41


def told_apart(ctx, res, df, w, vifs: dict[str, float]) -> None:
    """Two measures that rise and fall together share what they tell between
    them, so each one's own figure is unsure: said of the pair, as a VIF of
    16 in a table tells most people nothing."""
    much = [v for v, by in vifs.items() if by > 5]
    if not much or len(vifs) < 2:           # one measure alone overlaps with a group, and not with another measure
        return
    X = df[[*vifs]].to_numpy(dtype="float64")
    r = np.cov(X, rowvar=False, aweights=w if ctx.weighted else None)
    size = np.sqrt(np.diag(r))
    r = np.abs(r / np.outer(size, size))
    np.fill_diagonal(r, 0.0)
    names = [*vifs]
    i, j = np.unravel_index(int(np.argmax(r)), r.shape)
    if r[i, j] < 0.8 or not {names[i], names[j]} & {*much}:            # several that make up another between them have no pair to name
        return
    one, other = (as_said(ctx.short(names[k]))[0] for k in sorted((i, j)))
    res.notice(f"{one} and {other} go closely together (a correlation of {fmt_num(r[i, j])}), so this cannot tell well how much is down to each. Leave one of them out, or use Key drivers, which shares out what they explain between them.")


def effects_chart(d, rows: list[dict], w, outcome: str, n: int) -> dict:
    """How much higher or lower the outcome is for each predictor, in its own
    units, so that groups and measures can be read on one line: a group
    against its reference, a measure for about one standard deviation more."""
    shown = []
    for r in rows:
        if r["term"] == "(Intercept)":
            continue
        x, step = taken(d, r["term"]), 1.0
        if x is not None and not np.isin(x, (0, 1)).all():          # a group, or a yes or no as 1 and 0, is there or is not
            step = float(f"{math.sqrt(survey.wvar(x, w)) if w is not None else np.std(x, ddof=1):.2g}") or 1.0
        shown.append({"label": r["term"] if step == 1 else f"{r['term']}, {short_decimal(step)} more", "term": r["term"], "p": r["p"], **{k: r[at] * step for k, at in (("est", "b"), ("lo", "lo"), ("hi", "hi"))}})
    found = [r for r in shown if significant(r["p"])]
    measures = any(r["label"] != r["term"] for r in shown)
    if found:
        top = max(found, key=lambda r: abs(r["est"]))
        term, more = top["term"], top["label"][len(top["term"]) + 2:]
        groups = {f"{d.short[f]}: {d.labels[f][l]}": f"“{d.labels[f][l]}” against “{d.labels[f][d.reference[f]]}”" for f, levels in d.factors.items() for l in levels}
        what, say = as_said(outcome, lambda v: fmt_effect(v, 2 if v < 1000 else 0))
        headline = (f"The {'one clear' if len(found) == 1 else 'largest'} difference in {what} was {f'with {so_much_more(term, more.split()[0])}' if more else f'for {groups.get(term, term)}'}: "
                    f"{say(abs(top['est']))} {'higher' if top['est'] > 0 else 'lower'}")
    else:
        headline = f"Nothing in the model clearly went with {outcome}"
    chart = forest_chart("How much higher or lower, with 95% confidence intervals", [{k: r[k] for k in ("label", "est", "lo", "hi")} for r in shown], x_label=f"Difference in {cut_short(outcome, 40)}", ref=0.0)
    if against := reference_note(d):
        chart["note"] = against
    return told(chart, headline=headline,
                description=f"How much higher or lower {outcome} was for each of {len(shown)} term{'s' if len(shown) != 1 else ''} in the model, the others held steady, with 95% confidence intervals and a line at 0, where a term makes no difference. "
                            + ("A measure is taken about one standard deviation more, as its label says. " if measures else "") + f"{len(found)} of the {len(shown)} intervals miss 0.",
                n=n)


def line_through(ctx, df, f, y_name: str, x_name: str, *, band: bool) -> dict:
    """One measure alone: every case, and the line of the model through them."""
    x, y, outcome, by = df[x_name].to_numpy(dtype="float64"), df[y_name].to_numpy(dtype="float64"), ctx.short(y_name), ctx.short(x_name)
    ends = [float(x.min()), float(x.max())]
    around = {"name": "95% confidence band for the line", "points": [[p_[0], p_[2], p_[3]] for p_ in fit_band(x, y)["points"]]} if band else None
    return told(scatter_chart(f"{outcome} against {by}", x, y, x_label=by, y_label=outcome, lines=[{"name": "The model", "points": [[e, float(f.beta[0] + f.beta[1] * e)] for e in ends]}], band=around),
                headline=f"{as_said(outcome)[0]} tended to {'rise' if f.beta[1] > 0 else 'fall'} as {as_said(by)[0]} rose" if significant(f.t_test(1)[1]) else f"No clear relationship between {by} and {outcome}",
                description=f"A scatter plot of {outcome} against {by} for {fmt_n(len(x))} cases, with the line of the model{' and its 95% confidence band' if band else ''}: {fmt_effect(f.beta[1])} for one more of {by}, {fmt_p(f.t_test(1)[1])}.",
                n=len(x))


def coefficient_chart(rows: list[dict], outcome: str, n: int, *, beta: bool = False, unit: str = "") -> dict:
    """A model's coefficients as a forest plot against zero, in the table's
    own figures: B, or with beta the standardised ones. unit: what B is a
    change in, when it is not the outcome itself."""
    shown = [r for r in rows if r["term"] != "(Intercept)"]
    k, lo, hi = ("beta", "beta_lo", "beta_hi") if beta else ("b", "lo", "hi")
    clear = [r for r in shown if r[lo] > 0 or r[hi] < 0]
    what = f"Beta, the change in {outcome} in standard deviations for one standard deviation more of it" if beta else f"B, the change in {unit or outcome} for one more unit of it"
    return told(forest_chart("Coefficients with 95% confidence intervals", [{"label": r["term"], "est": r[k], "lo": r[lo], "hi": r[hi]} for r in shown],
                             x_label="Beta (standard deviations)" if beta else f"B (change in {cut_short(unit or outcome, 40)})", ref=0.0),
                headline=(f"The coefficient of {clear[0]['term']} was clear of zero" if len(clear) == len(shown) == 1 else f"{len(clear)} of the {len(shown)} coefficients {'was' if len(clear) == 1 else 'were'} clear of zero" if clear else "No coefficient was clearly away from zero"),
                description=(f"Each predictor's {what}, with the others held steady, as a dot with its 95% confidence interval, against a line at zero. "
                             + (("Clear of zero: " + ", ".join(f"{r['term']} {fmt_effect(r[k])} ({fmt_effect(r[lo])} to {fmt_effect(r[hi])})" for r in clear[:6]) + (" and more" if len(clear) > 6 else "") + ".") if clear else "Every interval crosses zero.")),
                n=n)


def ratio_words(rows: list[dict], ratio_name: str, what: str, n: int) -> dict:
    """A forest chart of odds, rate or other ratios in words: which terms the
    model found to change the outcome, and which way. Terms in different
    units are not ranked against one another."""
    shown = [r for r in rows if "exp" in r and r.get("exp_hi") is not None and r["exp_hi"] < 1e6 and r.get("exp")]
    found = [r for r in shown if r.get("p") is not None and significant(r["p"])]
    terms = f"{len(shown)} term{'s' if len(shown) != 1 else ''}"
    out = {"n": n, "description": f"A forest plot of the {ratio_name.lower()} for each of the {terms} in the model of {what}, with 95% confidence intervals on a log scale "
                                  f"and a line at 1, where a term makes no difference. {len(found)} of the {terms.split()[0]} intervals miss 1."}
    if len(found) == 1:
        r = found[0]
        out["headline"] = f"{r['term']} {'raised' if r['exp'] > 1 else 'lowered'} {what} ({ratio_name.lower()} {fmt_ratio(r['exp'])}{' for ' + r['more'] if r.get('more') else ''})"
    elif found:
        up = [r["term"] for r in found if r["exp"] > 1]
        down = [r["term"] for r in found if r["exp"] < 1]
        both = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) < 5 else f"{', '.join(xs[:3])} and {len(xs) - 3} more"
        out["headline"] = "; ".join(x for x in (f"{both(up)} raised {what}" if up else "", f"{both(down)} lowered {what}" if down else "") if x)
    else:
        out["headline"] = f"No term clearly changed {what}"
    return out
