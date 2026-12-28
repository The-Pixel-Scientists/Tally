"""Survival: how long until something happens, when some cases have not
got there yet (Kaplan-Meier, the log-rank test, Cox regression)."""

from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd
from scipy import stats

from ..datasets import Problem
from ..happened import happened_of
from ..models import build_design, check_settled
from ..results import Result, chance, col, fmt_n, fmt_num, fmt_p, in_a_line, in_step, significant, told
from . import ONE_PREDICTOR, Opt, Slot, procedure
from .sketch import target, terms
from .predict import by_steps, fmt_ratio, large_units, ratios, ratios_chart, reference_note, steps_note
from .together import TOGETHER, chosen, interaction_note, told_together

NUM = ("scale", "ordinal")
CAT = dict(measures=("nominal", "ordinal", "scale"), types=("number", "text"))
TIME = Slot("time", "Time (to the event, or to when the case was last seen)", measures=("scale", "ordinal"))
EVENT = Slot("event", "Whether the event happened", measures=("nominal", "ordinal", "scale"), types=("number", "text"), most=2)
EVENT_OPT = Opt("happened", "Value that means it happened (empty: read from the words, or the higher one)", "text", "", levels_of="event")


def event_flags(ctx, df, name, happened) -> tuple[np.ndarray, str]:
    if not len(df):
        raise Problem("No case has a value for all of these.")
    levels = ctx.levels(name, df[name])
    if len(levels) > 2:
        raise Problem(f"{ctx.short(name)} has {len(levels)} different values, and it should have two: the event happened, or the case was still going when last seen (censored).")
    by_words = happened_of(ctx.label(name), [ctx.vlabel(name, l) for l in levels])
    target = levels[-1] if by_words is None else levels[by_words]
    if str(happened).strip():
        match = [l for l in levels if str(happened).strip().lower() in (str(l).lower(), ctx.vlabel(name, l).lower())]
        if not match:
            raise Problem(f"{ctx.short(name)} has no value “{happened}”.")
        target = match[0]
    return (df[name] == target).to_numpy(), ctx.vlabel(name, target)


def kaplan_meier(time: np.ndarray, event: np.ndarray) -> dict:
    """The Kaplan-Meier curve with Greenwood's standard errors and log-log
    confidence limits, the median and the restricted mean."""
    order = np.argsort(time, kind="stable")
    t, e = time[order], event[order]
    uniq = np.unique(t)
    n = len(t)
    at_risk = n - np.searchsorted(t, uniq, side="left")
    deaths = np.array([e[(t == u)].sum() for u in uniq]) if len(uniq) < 5000 else np.bincount(np.searchsorted(uniq, t), weights=e, minlength=len(uniq))
    keep = deaths > 0
    tt, d, r = uniq[keep], deaths[keep].astype("float64"), at_risk[keep].astype("float64")
    s = np.cumprod(1 - d / r)
    with np.errstate(divide="ignore", invalid="ignore"):
        gw = np.cumsum(np.where(r > d, d / (r * (r - d)), np.nan))
        se = s * np.sqrt(gw)
        # log-log limits (R's conf.type = "log-log")
        ll = np.log(-np.log(s))
        h = 1.959964 * np.sqrt(gw) / np.abs(np.log(s))
        lo, hi = np.exp(-np.exp(ll + h)), np.exp(-np.exp(ll - h))
    lo, hi = np.where(s > 0, lo, 0.0), np.where(s > 0, hi, 0.0)

    def crossing(curve):
        idx = np.nonzero(curve <= 0.5)[0]
        return float(tt[idx[0]]) if len(idx) else None

    # restricted mean: area under the curve up to the longest time seen
    grid = np.r_[0.0, tt, t.max()]
    surv = np.r_[1.0, s]
    rmean = float(np.sum(np.diff(grid) * surv))
    return {"t": tt, "s": s, "se": se, "lo": lo, "hi": hi, "d": d, "r": r, "n": n, "events": int(e.sum()), "median": crossing(s), "median_lo": crossing(lo), "median_hi": crossing(hi), "rmean": rmean, "tmax": float(t.max())}


def log_rank(time: np.ndarray, event: np.ndarray, codes: np.ndarray, k: int) -> dict:
    """The log-rank (Mantel-Cox) test that k groups share one survival curve."""
    times = np.unique(time[event])
    at = lambda who: len(who) - np.searchsorted(np.sort(who), times, side="left")
    risk = np.column_stack([at(time[codes == j]) for j in range(k)]).astype("float64")
    fell = np.column_stack([np.bincount(np.searchsorted(times, time[event & (codes == j)]), minlength=len(times)) for j in range(k)]).astype("float64")
    n, d = risk.sum(axis=1), fell.sum(axis=1)
    O, E = fell.sum(axis=0), (risk * (d / n)[:, None]).sum(axis=0)
    c = np.where(n > 1, d * (n - d) / (n * n * np.maximum(n - 1, 1)), 0.0)
    V = np.diag((risk * (c * n)[:, None]).sum(axis=0)) - (risk * c[:, None]).T @ risk
    diff = (O - E)[:-1]
    chi = float(diff @ np.linalg.solve(V[:-1, :-1], diff))
    return {"chi": chi, "df": k - 1, "p": float(stats.chi2.sf(chi, k - 1)), "observed": O, "expected": E}


def nice_ticks(top: float, count: int = 7) -> list[float]:
    """Round times from zero to the longest one seen, about count of them,
    in steps of 1, 2 or 5 times a power of ten: where the numbers at risk go."""
    if top <= 0:
        return [0.0]
    raw = top / (count - 1)
    base = 10 ** math.floor(math.log10(raw))
    step = next(m * base for m in (1, 2, 5, 10) if m * base >= raw)
    return [round(k * step, 10) for k in range(int(top // step) + 1)]


def whole_or(fig):
    """What writes a time: 250 as it is, and 22.35 as fig has it."""
    return lambda x: f"{x:,.0f}" if float(x).is_integer() else fig(x)


def in_time(ctx, name: str):
    """How a length of time is said: "43 days" and "After 43 days" where the
    variable's name says what it counts, and by its name where it does not."""
    unit = re.search(r"\b(hour|day|week|month|year)s?\b", f"{ctx.label(name)} {name}".replace("_", " "), re.IGNORECASE)
    figure = lambda x: f"{x:,.0f}" if float(x).is_integer() or x >= 1000 else fmt_num(x)
    if unit is None:
        return (lambda x: f"until {figure(x)}"), (lambda x: f"By {figure(x)} on {ctx.short(name, 40)}")
    long = lambda x: f"{figure(x)} {unit[1].lower()}{'' if x == 1 else 's'}"
    return long, lambda x: f"After {long(x)}"


def none_below_zero(ctx, name: str, time) -> None:
    if n := int((time < 0).sum()):
        raise Problem(f"{ctx.short(name)} is below zero for {n:,} {'case' if n == 1 else 'cases'}, down to {np.min(time):,g}. A time is counted from the start, so check {'its' if n == 1 else 'their'} dates: "
                      f"the end may be before the start, or the two the wrong way round. Or leave {"it" if n == 1 else "them"} out with a filter.")


@procedure(
    "kaplan_meier", "survival", "Kaplan-Meier survival", "How long until an event happens, and does that differ between groups?",
    slots=[TIME, EVENT, Slot("by", "Groups to compare", **CAT, min=0, most=12)],
    options=[EVENT_OPT, Opt("chart", "Survival curves", "check", True)],
    weights="ignored",
    about="Survival curves that allow for cases still going when last seen (censored), with median survival times and the log-rank test between groups.",
)
def kaplan_meier_proc(ctx, slots, o):
    t_name, e_name = slots["time"][0], slots["event"][0]
    by = slots["by"][0] if slots["by"] else None
    res = Result("Kaplan-Meier survival")
    df = ctx.frame([t_name, e_name] + ([by] if by else []), numeric=[t_name])
    time = df[t_name].to_numpy(dtype="float64")
    none_below_zero(ctx, t_name, time)
    event, happened = event_flags(ctx, df, e_name, o["happened"])
    if event.sum() == 0:
        raise Problem("The event never happens among the cases used, so there is nothing to estimate.")
    if by:
        levels = ctx.levels(by, df[by])
        if len(levels) > 12:
            raise Problem(f"{ctx.short(by)} has {len(levels)} groups; this takes up to 12.")
        labels = ctx.level_labels(by, levels)
        codes = df[by].map({l: i for i, l in enumerate(levels)}).to_numpy()
    else:
        levels, labels, codes = [None], ["All cases"], np.zeros(len(df), dtype=int)
    long, After = in_time(ctx, t_name)
    what = f"{ctx.short(e_name, 40)} is “{happened}”"
    kms = [kaplan_meier(time[codes == i], event[codes == i]) for i in range(len(levels))]
    rows = [{"group": labels[i], "n": km["n"], "events": km["events"], "censored": km["n"] - km["events"], "pct": 100 * (km["n"] - km["events"]) / km["n"], "median": km["median"], "lo": km["median_lo"], "hi": km["median_hi"], "rmean": km["rmean"]} for i, km in enumerate(kms)]
    res.table("Summary", [col("group", ctx.short(by, 30) if by else "", "text"), col("n", "N", "int"), col("events", "Events", "int"), col("censored", "Censored", "int"), col("pct", "% censored", "pct"), col("median", "Median survival time"), col("lo", "95% CI from"), col("hi", "to"), col("rmean", "Mean (restricted)")], rows,
              [f"The event is {ctx.short(e_name, 30)} = {happened}; other cases are censored.", "An empty median means fewer than half had the event by the end. The mean is restricted to the longest time seen in the group."])
    marks = np.unique(np.quantile(time, [0.1, 0.25, 0.5, 0.75, 0.9]).round(6))
    trows = []
    for i, km in enumerate(kms):
        for m in marks:
            idx = np.searchsorted(km["t"], m, side="right") - 1
            trows.append({"group": labels[i], "time": float(m), "s": float(km["s"][idx]) * 100 if idx >= 0 else 100.0, "lo": float(km["lo"][idx]) * 100 if idx >= 0 else None, "hi": float(km["hi"][idx]) * 100 if idx >= 0 else None,
                          "risk": int((time[codes == i] >= m).sum())})
    res.table("Share still without the event", [col("group", ctx.short(by, 30) if by else "", "text", merge=True), col("time", "At time", "auto"), col("s", "Surviving", "pct"), col("lo", "95% CI from", "pct"), col("hi", "to", "pct"), col("risk", "Still at risk", "int")], trows)
    if by and len(levels) > 1:
        lr = log_rank(time, event, codes, len(levels))
        res.table("Log-rank test", [col("group", ctx.short(by, 30), "text"), col("obs", "Events observed", "int"), col("exp", "Events expected", "num1")],
                  [{"group": labels[i], "obs": lr["observed"][i], "exp": lr["expected"][i]} for i in range(len(levels))], [f"Chi-square({lr['df']}) = {lr['chi']:.3f}, {fmt_p(lr['p'])}."])
        fig = whole_or(in_step([float(time.std())]))
        meds = ", ".join(f"“{labels[i]}” {fig(km['median']) if km['median'] is not None else 'not reached'}" for i, km in enumerate(kms))
        half = [(labels[i], km["median"]) for i, km in enumerate(kms) if km["median"] is not None]
        if len(half) > 1:
            soon, late = min(half, key=lambda x: x[1]), max(half, key=lambda x: x[1])
            never = [labels[i] for i, km in enumerate(kms) if km["median"] is None]
            said = (f"{After(soon[1])}, half of “{soon[0]}” had had the event ({what}){f'; for “{late[0]}” it took {long(late[1])}' if late[1] > soon[1] else ', and so had half of the others'}"
                    + (f". Fewer than half of {in_a_line(f'“{x}”' for x in never)} had it" if never else "") + ".")
        else:
            most, least = max(range(len(kms)), key=lambda i: kms[i]["events"] / kms[i]["n"]), min(range(len(kms)), key=lambda i: kms[i]["events"] / kms[i]["n"])
            share = lambda km: km["events"] / km["n"]
            said = f"In every group {100 * share(kms[most]):.0f}% had the event." if share(kms[most]) == share(kms[least]) else f"{fmt_n(kms[most]['events'])} of the {fmt_n(kms[most]['n'])} cases of “{labels[most]}” had the event, and {fmt_n(kms[least]['events'])} of the {fmt_n(kms[least]['n'])} of “{labels[least]}”."
        res.plain(f"{said} {chance(lr['p'])}")
        res.sentence(f"Survival {'differed' if significant(lr['p']) else 'did not differ significantly'} between the groups of {ctx.short(by, 40)}, log-rank χ²({lr['df']}) = {fmt_num(lr['chi'])}, {fmt_p(lr['p'])}. Median survival times: {meds}.")
    else:
        km, fig = kms[0], whole_or(in_step([float(time.std())]))
        res.plain((f"The only case {'had' if km['events'] else 'did not have'} the event. " if km["n"] == 1 else f"{fmt_n(km['events'])} of the {fmt_n(km['n'])} cases had the event ({what}). ") + (f"Allowing for those not followed to the end, half had had it {After(km['median'])[0].lower()}{After(km['median'])[1:]}." if km["median"] is not None else "Fewer than half had it in the time they were followed."))
        res.sentence(f"Of {km['n']:,} cases, {km['events']:,} had the event and {km['n'] - km['events']:,} were censored. " + (f"Median survival time was {fig(km['median'])} (95% CI {fig(km['median_lo']) if km['median_lo'] is not None else 'not reached'} to {fig(km['median_hi']) if km['median_hi'] is not None else 'not reached'})." if km["median"] is not None else "Fewer than half had the event, so the median survival time was not reached."))
    if o["chart"]:
        ticks = nice_ticks(float(time.max()))
        groups = []
        for i, km in enumerate(kms):
            mine_t, mine_e = time[codes == i], event[codes == i]
            steps = [[0.0, 100.0, 100.0, 100.0]] + [[float(t_), 100 * float(s_), 100 * float(l_), 100 * float(h_)] for t_, s_, l_, h_ in zip(km["t"], km["s"], km["lo"], km["hi"])]
            if len(steps) > 400:
                steps = [steps[j] for j in np.unique(np.linspace(0, len(steps) - 1, 400).round().astype(int))]
            steps.append([km["tmax"], *steps[-1][1:]])
            cens = np.unique(mine_t[~mine_e])
            if len(cens) > 300:
                cens = cens[np.unique(np.linspace(0, len(cens) - 1, 300).round().astype(int))]
            at = np.searchsorted(km["t"], cens, side="right") - 1
            groups.append({"name": labels[i], "steps": steps, "censored": [[float(c), 100.0 if j < 0 else 100 * float(km["s"][j])] for c, j in zip(cens, at)],
                           "at_risk": [int((mine_t >= m).sum()) for m in ticks]})
        res.chart(told({"kind": "survival", "title": "Survival curves", "x_label": ctx.short(t_name), "y_label": "Still without the event", "groups": groups, "times": [float(m) for m in ticks],
                        "note": "Shaded: 95% confidence band (log-log). Ticks: cases censored, still without the event when last seen." + (" Fewer censoring ticks are drawn than there are." if (~event).sum() > 300 * len(kms) else "")},
                       headline=(f"How long cases went without the event, by {ctx.short(by)}" if by else "How long cases went without the event"),
                       description=f"Kaplan-Meier {'curves' if len(kms) > 1 else 'curve'}: the % of cases still without the event over {ctx.short(t_name)}"
                                   + (f", one step line for each of {len(kms)} groups of {ctx.short(by)}" if by else ", as a step line")
                                   + ", with a shaded 95% confidence band, a tick for each case censored, and the number still at risk below the axis."
                                   + f" {sum(km['events'] for km in kms):,} of {sum(km['n'] for km in kms):,} cases had the event.",
                       n=sum(km["n"] for km in kms)))
    use = [t_name, e_name] + ([by] if by else [])
    fitted = f"sm.SurvfuncRight(d[{t_name!r}], event).summary()"
    if by:
        fitted = f"d.groupby({by!r}).apply(lambda g: sm.SurvfuncRight(g[{t_name!r}], event[g.index]).summary())"
    res.code = ctx.code_intro(use) + (f"import statsmodels.api as sm\nd = df[{use!r}].dropna().reset_index(drop=True)\nevent = (d[{e_name!r}] == {target(df[e_name], event)}).astype(int)\nprint({fitted})\n"
                                      + (f"print(sm.duration.survdiff(d[{t_name!r}], event, d[{by!r}]))  # log-rank: chi-square, p\n" if by else ""))
    return res


@procedure(
    "cox", "survival", "Cox regression", "Which things make an event happen sooner or later?",
    slots=[TIME, EVENT, Slot("covariates", "Predictors that are measures", measures=NUM, min=0, max=None), Slot("factors", "Predictors that are groups", measures=("nominal", "ordinal"), types=("number", "text"), min=0, max=None, most=50), TOGETHER],
    options=[EVENT_OPT, Opt("chart", "Chart of the hazard ratios", "check", True)],
    weights="ignored",
    about="The proportional hazards model: a hazard ratio for each predictor, allowing for cases still going when last seen. Ties are handled by Efron's method.",
    one_of=ONE_PREDICTOR,
)
def cox(ctx, slots, o):
    t_name, e_name, covs, factors = slots["time"][0], slots["event"][0], slots["covariates"], slots["factors"]
    if not covs and not factors:
        raise Problem("Add at least one predictor.")
    together = chosen(ctx, slots, covs + factors)
    res = Result("Cox regression")
    df = ctx.frame([t_name, e_name] + covs + factors, numeric=[t_name] + covs)
    time = df[t_name].to_numpy(dtype="float64")
    none_below_zero(ctx, t_name, time)
    event, happened = event_flags(ctx, df, e_name, o["happened"])
    n, ev = len(df), int(event.sum())
    d = build_design(ctx, df, factors=factors, covariates=covs, interactions=together)
    X = d.X[:, 1:]
    p = X.shape[1]
    if ev < p + 1:
        raise Problem(f"The event happens only {ev} times among the cases used, too few for {p} predictors.")
    r = CoxFit(time, event, X).fit()
    beta, cov, ll1, ll0 = r if r else (np.full(p, np.nan), np.full((p, p), np.nan), 0.0, 0.0)
    with np.errstate(invalid="ignore"):
        se = np.sqrt(np.diag(cov))
    check_settled(beta, cov, X, "The model did not settle on an answer: a predictor picks out the cases with the event perfectly. Take one out, or combine small groups.")
    lr = 2 * (ll1 - ll0)
    wald = float(beta @ np.linalg.solve(cov, beta))
    risk = X @ beta
    conc = concordance(time, event, risk)
    res.table("Cases", [col("n", "N", "int"), col("events", "Events", "int"), col("censored", "Censored", "int"), col("pct", "% censored", "pct")], [{"n": n, "events": ev, "censored": n - ev, "pct": 100 * (n - ev) / n}], [f"The event is {ctx.short(e_name, 30)} = {happened}."])
    res.table("Model", [col("test", "", "text"), col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p")], [
        {"test": "Likelihood ratio", "chi": lr, "df": p, "p": float(stats.chi2.sf(lr, p))}, {"test": "Wald", "chi": wald, "df": p, "p": float(stats.chi2.sf(wald, p))}],
        [f"Concordance = {conc:.3f}: the chance that, of two cases, the model gives the higher risk to the one whose event comes first (0.5 is chance).", f"-2 log likelihood = {-2 * ll1:.3f}."])
    rows = []
    for j, name in enumerate(d.names[1:]):
        z = beta[j] / se[j]
        rows.append({"term": name, "b": beta[j], "se": se[j], "stat": z, "p": float(2 * stats.norm.sf(abs(z))), **ratios(name, beta[j], beta[j] - 1.959964 * se[j], beta[j] + 1.959964 * se[j])})
    res.table("Coefficients", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "z"), col("p", "p", "p"), col("exp", "Hazard ratio"), col("exp_lo", "95% CI from"), col("exp_hi", "to")], rows,
              ["A hazard ratio above 1 means the event comes sooner as the predictor rises; below 1, later.", reference_note(d), interaction_note(d), steps_note(d, rows, "Hazard ratio")])
    sig = [f"{x['term']} (hazard ratio {fmt_ratio(x['exp'])}{' for ' + x['more'] if x.get('more') else ''}, {fmt_p(x['p'])})" for x in by_steps(d, rows) if significant(x["p"])]
    plr = float(stats.chi2.sf(lr, p))
    from .predict import plain_link

    pair = told_together(ctx, res, d, df, None, np.r_[0.0, beta], np.pad(cov, ((1, 0), (1, 0))), "", n, level=False, ratio="Hazard ratio") if together else None
    res.plain(pair["plain"] if pair else plain_link(rows, "", d=d, leans=("tended to have the event sooner", "tended to have the event later")))
    res.sentence(f"The model was {'significant' if significant(plr) else 'not significant'}, likelihood-ratio χ²({p}) = {fmt_num(lr)}, {fmt_p(plr)}, concordance = {fmt_num(conc, 3)}. " + ("Significant predictors: " + "; ".join(sig[:6]) + "." if sig else "No single predictor was significant on its own.") + (pair["sentence"] if pair else ""))
    if o["chart"]:
        res.chart(ratios_chart(d, rows, "Hazard ratio", "the hazard of the event", n))
    res.code = ctx.code_intro([t_name, e_name] + covs + factors) + f"import statsmodels.formula.api as smf\nd = df[{[t_name, e_name] + covs + factors!r}].dropna()\nstatus = (d[{e_name!r}] == {target(df[e_name], event)}).astype(int)\n{large_units(df, covs)}print(smf.phreg('{t_name} ~ {terms(covs, factors, ctx.against, together=together)}', d, status=status, ties='efron').fit().summary())\n"
    return res


class CoxFit:
    """Cox's partial likelihood with Efron's way of handling ties. The sums
    over the cases still at risk are running totals from the longest time
    down, so a fit takes one pass over the cases however many different
    times they have."""

    def __init__(self, time: np.ndarray, event: np.ndarray, X: np.ndarray):
        order = np.argsort(-time, kind="stable")
        self.event, self.middle, self.spread = event[order], X.mean(axis=0), X.std(axis=0)
        self.spread = np.where(self.spread > 0, self.spread, 1.0)
        self.X = (X[order] - self.middle) / self.spread
        down = -time[order]
        times, self.n_at = np.unique(down[self.event], return_counts=True)      # the longest first
        self.last = np.searchsorted(down, times, side="right") - 1              # the last case at risk at each time
        self.first = np.searchsorted(times, down, side="left")                  # each case is at risk from this time on
        self.tie = np.repeat(np.arange(len(times)), self.n_at)
        before = np.repeat(np.cumsum(self.n_at) - self.n_at, self.n_at)
        self.part = (np.arange(len(self.tie)) - before) / self.n_at[self.tie]   # Efron's share of the tied cases taken out

    def look(self, beta: np.ndarray, whole: bool = True):
        """The log likelihood, its slope and its curvature (minus the second
        derivative) at coefficients of the standardised predictors."""
        X, event, tie, part, T = self.X, self.event, self.tie, self.part, len(self.n_at)
        eta = X @ beta
        top = eta.max()
        w = np.exp(eta - top)
        mine = self.first[event]                # each event's own time
        at_risk = np.cumsum(w)[self.last]
        tied = np.bincount(mine, weights=w[event], minlength=T)
        left = at_risk[tie] - part * tied[tie]
        ll = float((eta[event] - top).sum() - np.log(left).sum())
        if not whole:
            return ll
        means = np.empty((len(tie), X.shape[1]))
        for j in range(X.shape[1]):
            v = w * X[:, j]
            means[:, j] = (np.cumsum(v)[self.last][tie] - part * np.bincount(mine, weights=v[event], minlength=T)[tie]) / left
        slope = X[event].sum(axis=0) - means.sum(axis=0)
        # a case counts in the curvature at every time it was still at risk
        a, b = np.bincount(tie, weights=1 / left, minlength=T), np.bincount(tie, weights=part / left, minlength=T)
        ever = np.r_[np.cumsum(a[::-1])[::-1], 0.0][self.first]
        ever[event] -= b[mine]
        return ll, slope, (X * (w * ever)[:, None]).T @ X - means.T @ means

    def fit(self):
        """The coefficients, their covariance and the log likelihood with
        them and without: Newton's steps, halved when one goes too far.
        None when they run away, as they do when a predictor picks out the
        cases with the event."""
        beta = np.zeros(self.X.shape[1])
        ll, slope, curve = self.look(beta)
        none = ll
        for _ in range(60):
            try:
                step = np.linalg.solve(curve, slope)
            except np.linalg.LinAlgError:
                return None
            if not np.all(np.isfinite(step)):
                return None
            if float(slope @ step) < 1e-14 * max(1.0, abs(ll)):
                return (beta + step) / self.spread, np.linalg.inv(curve) / np.outer(self.spread, self.spread), ll, none
            for _ in range(30):
                there = self.look(beta + step, whole=False)
                if there >= ll - 1e-9 * abs(ll):
                    break
                step = step / 2
            beta = beta + step
            ll, slope, curve = self.look(beta)
        return None


def concordance(time: np.ndarray, event: np.ndarray, risk: np.ndarray) -> float:
    """Harrell's concordance, over every pair of cases it is known which of
    comes first. With the cases in order from the longest time, the ones to
    compare an event with are all those before it; how many of them have a
    lower risk is counted in blocks of 1, 2, 4, ... cases, each sorted once."""
    order = np.lexsort((event, -time))          # at one time, the cases censored outlast the events
    t, e = time[order], event[order]
    ranks = np.unique(risk[order], return_inverse=True)[1].astype("int64")
    n, kinds = len(t), int(ranks.max()) + 1
    fresh = np.r_[True, (np.diff(t) != 0) | (e[1:] != e[:-1])]
    ahead = np.maximum.accumulate(np.where(fresh, np.arange(n), 0))[e]          # how many cases outlast each event
    mine = ranks[e]
    lower = same = 0
    for level in range(int(n).bit_length()):
        has = (ahead >> level) & 1 == 1
        if not has.any():
            continue
        block = ((ahead[has] >> (level + 1)) << 1)
        keys = np.sort((np.arange(n) >> level) * kinds + ranks)
        want = block * kinds + mine[has]
        under = np.searchsorted(keys, want, side="left")
        lower += int((under - (block << level)).sum())
        same += int((np.searchsorted(keys, want, side="right") - under).sum())
    pairs = int(ahead.sum())
    return (lower + same / 2) / pairs if pairs else float("nan")
