"""Key drivers: which of several predictors go furthest to explain an
outcome, when they overlap as survey questions do.

R squared of a linear regression is shared out among the predictors: each
gets what it adds on average over every order they could be put in (the
Shapley value; Lindeman, Merenda and Gold's measure, R: relaimpo's "lmg")."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from .. import survey
from ..datasets import Problem
from ..models import build_design
from ..results import Result, as_said, bar_chart, col, fmt_n, fmt_num, fmt_p, listed, significant, told
from . import ONE_PREDICTOR, Opt, Slot, procedure
from .describe import logit_ci, weights_note
from .predict import must_vary

NUM, CAT = ("scale", "ordinal"), ("nominal", "ordinal")
MOST = 15                       # predictors: with 15 there are 32,768 models, one for every set of them
MOST_WORK = 3e9                 # sums to add up for the intervals: a few seconds


def every_model(S: np.ndarray, groups: list[list[int]]) -> tuple[np.ndarray, np.ndarray]:
    """The regression of the last variable of a covariance matrix on every
    set of the predictors (groups: the columns of each, several for a
    factor). Returns, for each set, the variance it leaves over and the
    combination of the variables that is left over: 1 for the outcome and
    minus the coefficient for each column in the set. The set numbered m
    holds predictor j where bit j of m is on.

    Each predictor in turn is either left out or swept from the variables
    still to come, which doubles the models and shortens what is carried, so
    the work is hardly more than that of the last step."""
    size = len(S)
    left, A, T = list(range(size)), S[None].copy(), np.eye(size)[None].copy()
    floor = 1e-10 * np.diag(S)
    for columns in groups:
        B, U = A.copy(), T.copy()
        for c in columns:
            at = left.index(c)
            pivot = B[:, at, at]
            has = pivot > floor[c]                                  # a column the set already holds adds nothing
            by = np.where(has[:, None], B[:, :, at] / np.where(has, pivot, 1.0)[:, None], 0.0)
            by[:, at] = 0.0
            row, own = B[:, at, :].copy(), U[:, at, :].copy()
            B -= by[:, :, None] * row[:, None, :]
            U -= by[:, :, None] * own[:, None, :]
            B[has, at, :] = 0.0
            B[has, :, at] = 0.0
        keep = [i for i, c in enumerate(left) if c not in columns]
        A = np.concatenate([A[:, keep][:, :, keep], B[:, keep][:, :, keep]])
        T = np.concatenate([T[:, keep], U[:, keep]])
        left = [left[i] for i in keep]
    return A[:, 0, 0], T[:, 0, :]


def shares(S: np.ndarray, groups: list[list[int]]) -> dict:
    """R squared shared out among the predictors, from the covariance matrix
    (the outcome last): what each adds on average over every order, on its
    own and last of all, and for each the matrix G that says how its part
    moves with the covariances (the part is the sum of G * S over the
    outcome's variance)."""
    p, total = len(groups), float(S[-1, -1])
    over, C = every_model(S, groups)
    sets = np.arange(1 << p)
    size = np.array([int(m).bit_count() for m in range(1 << p)])
    r2 = 1 - over / total
    each, G = np.empty(p), []
    for j in range(p):
        inside = (sets >> j & 1).astype(bool)
        # A set of s others comes just before j in s! (p - s - 1)! of the p! orders.
        weight = np.array([1 / (p * math.comb(p - 1, s)) for s in range(p)])
        a = np.where(inside, weight[np.maximum(size - 1, 0)], -weight[np.minimum(size, p - 1)])
        each[j] = float((a * r2).sum())
        G.append(-np.einsum("sk,sl->kl", C * a[:, None], C))        # numpy's own sum: BLAS may add in another order next time
    whole = (1 << p) - 1
    return {"each": each, "r2": float(r2[whole]), "alone": np.array([r2[1 << j] for j in range(p)]), "last": np.array([r2[whole] - r2[whole ^ (1 << j)] for j in range(p)]), "G": G, "total": total}


def influence(Z: np.ndarray, p: np.ndarray, got: dict) -> np.ndarray:
    """How each case moves each predictor's part of R squared: the
    linearised form its standard error comes from. The coefficients of each
    regression are the best for it, so only the covariances themselves count.
    Z: the variables, the outcome last; p: the cases' shares of the weight."""
    D = Z - (p[:, None] * Z).sum(axis=0)
    y2 = D[:, -1] ** 2
    return np.column_stack([(((D @ G) * D).sum(axis=1) - e * y2) / got["total"] for G, e in zip(got["G"], got["each"])])


@procedure(
    "key_drivers", "predict", "Key drivers", "Which of several things go furthest to explain an outcome?",
    slots=[Slot("dependent", "Outcome (a measure)", measures=NUM, two=True, hint="Such as overall satisfaction"),
           Slot("covariates", "Predictors that are measures", measures=NUM, two=True, min=0, max=MOST, hint="Such as ratings of the price, the staff and the waiting time"),
           Slot("factors", "Predictors that are groups", measures=CAT, types=("number", "text"), min=0, max=MOST, most=50, hint="Categories, such as region")],
    options=[Opt("chart", "Chart of the shares, with 95% intervals", "check", True)],
    about="Shares out what a linear regression explains among its predictors, by what each adds on average over every order they could be put in (Shapley values). A regression's own coefficients cannot say this when the predictors overlap, as ratings from one survey do. "
          "It says what goes with the outcome, not what would change it.",
    one_of=ONE_PREDICTOR,
)
def key_drivers(ctx, slots, o):
    y, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    names = [*covs, *factors]
    for n in names:
        if n == y or names.count(n) > 1:
            raise Problem(f"{ctx.short(n)} is {'both the outcome and a predictor' if n == y else 'in both predictor boxes'}. Take it out of one of them.")
    if len(names) < 2:
        raise Problem("Add at least two predictors: with one there is nothing to share out.")
    if len(names) > MOST:
        raise Problem(f"This takes up to {MOST} predictors, because it fits a model for every set of them. Leave some out, or make scales of those on the same theme (Data, Change, Make a scale).")
    res = Result("Key drivers")
    df = ctx.frame([y, *names], numeric=[y, *covs])
    must_vary(ctx, df, [y])
    d = build_design(ctx, df, factors=factors, covariates=covs)
    terms = {t.vars[0]: [c - 1 for c in t.cols] for t in d.terms}          # d.X without its column of ones
    names = sorted(names, key=lambda n: -len(terms[n]))                     # the longest first: see every_model
    k, q, n = len(names), d.p - 1, len(df)
    if (1 << k) * (q + 1) ** 2 * k > MOST_WORK:
        raise Problem("The predictors that are groups have too many groups between them for this. Recode some into fewer, or leave some out.")
    w = ctx.w(df) if ctx.weighted else np.ones(n)
    p = np.asarray(w, dtype="float64") / np.sum(w)
    Z = np.column_stack([d.X[:, 1:], df[y].to_numpy(dtype="float64")])
    D = Z - (p[:, None] * Z).sum(axis=0)
    S = (D * p[:, None]).T @ D
    got = shares(S, [terms[v] for v in names])
    r2, each = got["r2"], got["each"]
    if r2 <= 1e-9:
        raise Problem(f"These predictors explain nothing of {ctx.short(y)}, so there is nothing to share out.")

    # -- each predictor's share of what they explain together, and how sure it is
    share, moves = each / r2, influence(Z, p, got)
    moves = (moves - moves.sum(axis=1, keepdims=True) * share) / r2
    V = survey.total_cov(p[:, None] * moves, w)
    free = survey.design_df(w)
    se = np.sqrt(np.maximum(np.diag(V), 0.0))
    sds = np.sqrt(np.diag(S))
    rows = []
    for j, v in enumerate(names):
        lo, hi = logit_ci(float(share[j]), float(se[j]), free)
        c = terms[v][0]
        rows.append({"predictor": ctx.label(v), "share": 100 * float(share[j]), "lo": 100 * lo, "hi": 100 * hi, "part": float(each[j]), "alone": float(got["alone"][j]), "last": float(got["last"][j]),
                     "r": float(S[c, -1] / (sds[c] * sds[-1])) if v in covs else None, "_at": j})
    rows.sort(key=lambda r: (-round(r["share"], 9), names.index(names[r["_at"]])))
    outcome = ctx.short(y)
    if r2 >= 1 - 1e-12:
        res.notice(f"{outcome} follows exactly from these, as a total does from the answers it adds up. The shares say how much each part moves it, and nothing of why anybody gave the answers they did.", "warn")
    res.table(f"What explains {outcome}", [col("predictor", "Predictor", "text"), col("share", "Share of what they explain", "pct"), col("lo", "95% CI from", "pct"), col("hi", "to", "pct"), col("part", "Part of R squared", "num3"),
                                           col("alone", "R squared on its own", "num3"), col("last", "Added when put in last", "num3"), *([col("r", "Correlation with the outcome", "num3")] if covs else [])],
              [{key: v for key, v in r.items() if key != "_at"} for r in rows] + [{"predictor": "All of them", "share": 100.0, "part": r2, "_total": True}],
              [f"{fmt_n(n)} cases with every answer. R squared of a linear regression, shared out by what each predictor adds on average over every order they could be put in (Shapley values, also called LMG).",
               "Predictors that overlap split what they have in common, so a share is between what a predictor explains on its own and what it adds when put in last.", weights_note(ctx, n, what="every figure is weighted"),
               "Intervals come from linearised standard errors, on the logit scale."])
    first, second = rows[0], rows[1]
    name = ctx.short(names[first["_at"]])
    a, b = first["_at"], second["_at"]
    apart = math.sqrt(max(V[a, a] + V[b, b] - 2 * V[a, b], 0.0))
    p_gap = float(2 * stats.t.sf(abs(share[a] - share[b]) / apart, free)) if apart > 0 and free > 0 else None
    what, one, other = (as_said(x)[0] for x in (outcome, name, ctx.short(names[b])))
    if r2 <= 0.02:
        res.plain(f"These say next to nothing about {what}.")
    elif p_gap is not None and not significant(p_gap):
        res.plain(f"{one} and {other} go furthest to explain {what}, and are too close to say which comes first. Together, {'the two' if k == 2 else f'all {k} of these'} account for {fmt_num(100 * r2, 0)}% of the differences in it.")
    else:
        res.plain(f"{one} goes furthest to explain {what}, with {fmt_num(first['share'], 0)}% of what these {k} tell between them. Together, they account for {fmt_num(100 * r2, 0)}% of the differences in it.")
    res.sentence(f"Together the {k} predictors explained {fmt_num(100 * r2, 1)}% of the variation in {outcome}. “{name}” went furthest, with {fmt_num(first['share'], 1)}% of that, 95% CI [{fmt_num(first['lo'], 1)}, {fmt_num(first['hi'], 1)}]."
                 + (f" “{name}” and “{ctx.short(names[b])}” are too close to say which comes first ({fmt_p(p_gap)} for the gap between them)." if p_gap is not None and not significant(p_gap) else ""))
    if r2 <= 0.02:
        res.notice(f"The predictors explain next to nothing of {outcome}, so how that is shared out says little.", "warn")
    elif r2 <= 2 * q / (n - 1):
        res.notice(f"{fmt_n(n)} cases are few for so many predictors: on answers given at random they would explain about {fmt_num(100 * q / (n - 1), 0)}% between them. So how the {fmt_num(100 * r2, 0)}% is shared out says little.", "warn")
    res.notice(f"This says what goes with {outcome}, not what would change it. Something nobody asked about may lie behind both.")
    if o["chart"]:
        res.chart(told(bar_chart(f"What explains {outcome}", [ctx.short(names[r["_at"]]) for r in rows], [{"name": "Share", "values": [r["share"] for r in rows]}], y_label="% of what they explain together", horizontal=True, suffix="%",
                                 errors=[[[r["lo"], r["hi"]] for r in rows]]),
                       f"“{name}” went furthest to explain {outcome}", f"Each predictor's share of the {fmt_num(100 * r2, 1)}% they explain together, largest first, with its 95% interval: {listed([(ctx.short(names[r['_at']]), r['share']) for r in rows], most=6)}.", n=n))
    res.code = ctx.code_intro([y, *names]) + _sketch(y, names, factors, ctx.weighted)
    return res


def _sketch(y, names, factors, weighted) -> str:
    return "\n".join([
        "from itertools import combinations", "from math import comb", f"d = df[{[y, *names]!r}].dropna()", f"names = {names!r}",
        f"parts = {{n: pd.get_dummies(d[n], drop_first=True).astype(float) if n in {factors!r} else d[[n]] for n in names}}", f"weight = {'w[d.index].to_numpy()' if weighted else 'np.ones(len(d))'}", "",
        "def r2(chosen):  # of the regression on these predictors", "    X = np.column_stack([np.ones(len(d)), *(parts[n] for n in chosen)])", f"    y, root = d[{y!r}].to_numpy(), np.sqrt(weight)",
        "    b = np.linalg.lstsq(X * root[:, None], y * root, rcond=None)[0]", "    return 1 - np.sum(weight * (y - X @ b) ** 2) / np.sum(weight * (y - np.average(y, weights=weight)) ** 2)", "",
        "for n in names:  # what each adds, averaged over every order", "    rest = [m for m in names if m != n]",
        "    print(n, sum((r2([*s, n]) - r2(s)) / (len(names) * comb(len(rest), size)) for size in range(len(rest) + 1) for s in combinations(rest, size)))", ""])
