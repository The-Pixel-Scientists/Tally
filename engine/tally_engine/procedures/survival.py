"""Survival: how long until something happens, when some cases have not
got there yet (Kaplan-Meier, the log-rank test, Cox regression)."""

from __future__ import annotations

import math
import warnings

import numpy as np
import pandas as pd
from scipy import stats

from ..datasets import Problem
from ..models import build_design
from ..results import Result, col, fmt_num, fmt_p, forest_chart, significant, told
from . import ONE_PREDICTOR, Opt, Slot, procedure
from .predict import reference_note

NUM = ("scale", "ordinal")
CAT = dict(measures=("nominal", "ordinal", "scale"), types=("number", "text"))
TIME = Slot("time", "Time (to the event, or to when the case was last seen)", measures=("scale", "ordinal"))
EVENT = Slot("event", "Whether the event happened", measures=("nominal", "ordinal", "scale"), types=("number", "text"))
EVENT_OPT = Opt("happened", "Value that means it happened (empty: the higher one)", "text", "", levels_of="event")


def event_flags(ctx, df, name, happened) -> tuple[np.ndarray, str]:
    levels = ctx.levels(name, df[name])
    if len(levels) > 2:
        raise Problem(f"{ctx.short(name)} has {len(levels)} different values, and it should have two: the event happened, or the case was still going when last seen (censored).")
    target = levels[-1]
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
    O, E = np.zeros(k), np.zeros(k)
    V = np.zeros((k, k))
    for u in times:
        at = time >= u
        n_j = np.array([(at & (codes == j)).sum() for j in range(k)], dtype="float64")
        d_j = np.array([((time == u) & event & (codes == j)).sum() for j in range(k)], dtype="float64")
        n, d = n_j.sum(), d_j.sum()
        O += d_j
        E += d * n_j / n
        if n > 1:
            c = d * (n - d) / (n * n * (n - 1))
            V += c * (np.diag(n_j) * n - np.outer(n_j, n_j))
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


@procedure(
    "kaplan_meier", "survival", "Kaplan-Meier survival", "How long until an event happens, and does that differ between groups?",
    slots=[TIME, EVENT, Slot("by", "Groups to compare (optional)", **CAT, min=0)],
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
    if np.any(time < 0):
        raise Problem(f"{ctx.short(t_name)} has times below zero.")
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
        meds = ", ".join(f"“{labels[i]}” {fmt_num(km['median']) if km['median'] is not None else 'not reached'}" for i, km in enumerate(kms))
        res.sentence(f"Survival {'differed' if significant(lr['p']) else 'did not differ significantly'} between the groups of {ctx.short(by, 40)}, log-rank χ²({lr['df']}) = {fmt_num(lr['chi'])}, {fmt_p(lr['p'])}. Median survival times: {meds}.")
    else:
        km = kms[0]
        res.sentence(f"Of {km['n']:,} cases, {km['events']:,} had the event and {km['n'] - km['events']:,} were censored. " + (f"Median survival time was {fmt_num(km['median'])} (95% CI {fmt_num(km['median_lo']) if km['median_lo'] is not None else 'not reached'} to {fmt_num(km['median_hi']) if km['median_hi'] is not None else 'not reached'})." if km["median"] is not None else "Fewer than half had the event, so the median survival time was not reached."))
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
    res.code = ctx.code_intro([t_name, e_name] + ([by] if by else [])) + (f"import statsmodels.api as sm\nd = df[{[t_name, e_name] + ([by] if by else [])!r}].dropna()\nevent = (d[{e_name!r}] == d[{e_name!r}].max()).astype(int)\nprint(sm.SurvfitRight(d[{t_name!r}], event).summary())\n"
                                                                           + (f"print(sm.duration.survdiff(d[{t_name!r}], event, d[{by!r}]))  # log-rank: chi-square, p\n" if by else ""))
    return res


@procedure(
    "cox", "survival", "Cox regression", "Which things make an event happen sooner or later?",
    slots=[TIME, EVENT, Slot("covariates", "Predictors that are measures", measures=NUM, min=0, max=None), Slot("factors", "Predictors that are groups", measures=("nominal", "ordinal"), types=("number", "text"), min=0, max=None)],
    options=[EVENT_OPT, Opt("chart", "Chart of the hazard ratios", "check", True)],
    weights="ignored",
    about="The proportional hazards model: a hazard ratio for each predictor, allowing for cases still going when last seen. Ties are handled by Efron's method.",
    one_of=ONE_PREDICTOR,
)
def cox(ctx, slots, o):
    import statsmodels.api as sm

    t_name, e_name, covs, factors = slots["time"][0], slots["event"][0], slots["covariates"], slots["factors"]
    if not covs and not factors:
        raise Problem("Add at least one predictor.")
    res = Result("Cox regression")
    df = ctx.frame([t_name, e_name] + covs + factors, numeric=[t_name] + covs)
    time = df[t_name].to_numpy(dtype="float64")
    if np.any(time < 0):
        raise Problem(f"{ctx.short(t_name)} has times below zero.")
    event, happened = event_flags(ctx, df, e_name, o["happened"])
    n, ev = len(df), int(event.sum())
    d = build_design(ctx, df, factors=factors, covariates=covs)
    X = d.X[:, 1:]
    p = X.shape[1]
    if ev < p + 1:
        raise Problem(f"The event happens only {ev} times among the cases used, too few for {p} predictors.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = sm.PHReg(time, X, status=event.astype(int), ties="efron")
        r = model.fit()
        ll0 = float(model.loglike(np.zeros(p)))
    beta, se = np.asarray(r.params), np.asarray(r.bse)
    if not np.all(np.isfinite(se)) or np.max(np.abs(beta)) > 30 or np.max(np.abs(beta) + 1.96 * se) > 700:      # past 700 the interval's ends are beyond what a number can hold
        raise Problem("The model did not settle on an answer: a predictor picks out the cases with the event perfectly. Take one out, or combine small groups.")
    ll1 = float(r.llf)
    lr = 2 * (ll1 - ll0)
    wald = float(beta @ np.linalg.solve(np.asarray(r.cov_params()), beta))
    risk = X @ beta
    conc = concordance(time, event, risk)
    res.table("Cases", [col("n", "N", "int"), col("events", "Events", "int"), col("censored", "Censored", "int"), col("pct", "% censored", "pct")], [{"n": n, "events": ev, "censored": n - ev, "pct": 100 * (n - ev) / n}], [f"The event is {ctx.short(e_name, 30)} = {happened}."])
    res.table("Model", [col("test", "", "text"), col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p")], [
        {"test": "Likelihood ratio", "chi": lr, "df": p, "p": float(stats.chi2.sf(lr, p))}, {"test": "Wald", "chi": wald, "df": p, "p": float(stats.chi2.sf(wald, p))}],
        [f"Concordance = {conc:.3f}: the chance that, of two cases, the model gives the higher risk to the one whose event comes first (0.5 is chance).", f"-2 log likelihood = {-2 * ll1:.3f}."])
    rows = []
    for j, name in enumerate(d.names[1:]):
        z = beta[j] / se[j]
        rows.append({"term": name, "b": beta[j], "se": se[j], "stat": z, "p": float(2 * stats.norm.sf(abs(z))), "exp": math.exp(beta[j]), "exp_lo": math.exp(beta[j] - 1.959964 * se[j]), "exp_hi": math.exp(beta[j] + 1.959964 * se[j])})
    res.table("Coefficients", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "z"), col("p", "p", "p"), col("exp", "Hazard ratio"), col("exp_lo", "95% CI from"), col("exp_hi", "to")], rows,
              ["A hazard ratio above 1 means the event comes sooner as the predictor rises; below 1, later.", reference_note(d)])
    sig = [f"{x['term']} (hazard ratio {fmt_num(x['exp'])}, {fmt_p(x['p'])})" for x in rows if significant(x["p"])]
    plr = float(stats.chi2.sf(lr, p))
    res.sentence(f"The model was {'significant' if significant(plr) else 'not significant'}, likelihood-ratio χ²({p}) = {fmt_num(lr)}, {fmt_p(plr)}, concordance = {fmt_num(conc, 3)}. " + ("Significant predictors: " + "; ".join(sig[:6]) + "." if sig else "No single predictor was significant on its own."))
    if o["chart"]:
        from .predict import ratio_words

        res.chart(told(forest_chart("Hazard ratios with 95% confidence intervals", [{"label": x["term"], "est": x["exp"], "lo": x["exp_lo"], "hi": x["exp_hi"]} for x in rows if x["exp_hi"] < 1e6], x_label="Hazard ratio (log scale)", ref=1.0, log=True),
                       **ratio_words(rows, "Hazard ratio", "the hazard of the event", n)))
    terms = " + ".join(covs + [f"C({x})" for x in factors])
    res.code = ctx.code_intro([t_name, e_name] + covs + factors) + f"import statsmodels.formula.api as smf\nd = df[{[t_name, e_name] + covs + factors!r}].dropna()\nstatus = (d[{e_name!r}] == d[{e_name!r}].max()).astype(int)\nprint(smf.phreg('{t_name} ~ {terms}', d, status=status, ties='efron').fit().summary())\n"
    return res


def concordance(time: np.ndarray, event: np.ndarray, risk: np.ndarray, limit: int = 4000, seed: int = 1) -> float:
    """Harrell's concordance. On a random sample of cases when there are
    very many, as every pair is compared."""
    n = len(time)
    if n > limit:
        idx = np.random.default_rng(seed).choice(n, limit, replace=False)
        time, event, risk = time[idx], event[idx], risk[idx]
    conc = disc = tied = 0.0
    for i in np.nonzero(event)[0]:
        later = (time > time[i]) | ((time == time[i]) & ~event)
        conc += np.sum(risk[later] < risk[i])
        disc += np.sum(risk[later] > risk[i])
        tied += np.sum(risk[later] == risk[i])
    total = conc + disc + tied
    return float((conc + tied / 2) / total) if total else float("nan")
