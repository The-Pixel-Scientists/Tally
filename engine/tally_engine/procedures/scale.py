"""Scales and structure: reliability, factor analysis and principal
components, correspondence analysis."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from .. import survey
from ..datasets import Problem
from ..models import made_of_the_rest, the_repeat
from ..results import Result, chance, col, fmt_num, fmt_p, heat_chart, in_a_line, line_chart, scatter_chart, significant, told
from . import Opt, Slot, procedure
from .describe import weights_note

NUM = ("scale", "ordinal")


# ---------------------------------------------------------------- reliability

def spread(X: np.ndarray, w=None) -> tuple[np.ndarray, np.ndarray]:
    """The items' means and their covariance matrix. w: survey weights, for
    the population the cases stand for (survey::svyvar)."""
    if w is None:
        return X.mean(axis=0), np.cov(X, rowvar=False)
    n, p = len(X), np.asarray(w, dtype="float64") / np.sum(w)
    m = (p[:, None] * X).sum(axis=0)
    D = X - m
    return m, n / (n - 1) * (D * p[:, None]).T @ D


def together(S: np.ndarray) -> float:
    """The variance of the items' total, from their covariance matrix. Items
    that cancel each other out, as an item and its own reverse, leave a total
    that never varies: exactly 0, not what rounding makes of it."""
    total = float(S.sum())
    return total if total > 1e-12 * float(np.trace(S)) else 0.0


def cronbach(S: np.ndarray) -> float:
    """Cronbach's alpha from the items' covariance matrix."""
    k, total = len(S), together(S)
    return float(k / (k - 1) * (1 - np.trace(S) / total)) if total > 0 else float("nan")


def can_tell(S: np.ndarray, n: int) -> bool:
    """Whether against can say anything: from 10 cases that answered every
    item, and some difference in the answers to each."""
    return len(S) > 1 and n >= 10 and bool(np.all(np.diag(S) > 0))


def against(S: np.ndarray, n: int) -> list[int]:
    """Items that run against the others by more than chance: the sign of
    questions worded the other way round. Which side is which comes from the
    first principal component, as in R's psych::check.keys, with most of the
    items on the right side (the first item's, when they split evenly). An
    item's correlation with the plain total of the rest cannot tell: of three
    items with one reversed, it can point at the other two."""
    if not can_tell(S, n):
        return []
    sds = np.sqrt(np.diag(S))
    first = np.linalg.eigh(S / np.outer(sds, sds))[1][:, -1]
    first = np.where(np.abs(first) < 1e-9, 0.0, first)
    up, down = int((first > 0).sum()), int((first < 0).sum())
    key = np.sign(first) * (-1 if down > up or (down == up and first[0] < 0) else 1)
    out = []
    for j in np.flatnonzero(key < 0):
        rest = np.where(np.arange(len(S)) == j, 0.0, key)
        with_rest = float(S[j] @ rest / (sds[j] * math.sqrt(rest @ S @ rest))) if rest @ S @ rest > 0 else 0.0
        if with_rest < -1.96 / math.sqrt(n):                # a correlation a hair below nought is no sign of anything
            out.append(int(j))
    return out


def alpha_se(X: np.ndarray, w) -> float:
    """The linearised standard error of a weighted alpha: how each case moves
    the ratio of the items' variances to the total's, given the sampling
    design (R: survey::svycontrast on svyvar)."""
    k, p = X.shape[1], np.asarray(w, dtype="float64") / np.sum(w)
    D = X - (p[:, None] * X).sum(axis=0)
    own, whole = (D ** 2).sum(axis=1), D.sum(axis=1) ** 2
    ratio, total = (p * own).sum() / (p * whole).sum(), (p * whole).sum()
    moved = p * (own - ratio * whole) / total
    return float(k / (k - 1) * math.sqrt(max(survey.total_cov(moved[:, None], w)[0, 0], 0.0)))


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def alpha_word(a: float) -> str:
    return "excellent" if a >= 0.9 else "good" if a >= 0.8 else "acceptable" if a >= 0.7 else "questionable" if a >= 0.6 else "poor" if a >= 0.5 else "unacceptable"


SAVE_SCORES = "Save factor scores as new variables"


def _opened(words: str) -> str:
    """With a capital to start a sentence, and the names in it as they are."""
    return words[:1].upper() + words[1:]


@procedure(
    "reliability", "scale", "Reliability analysis", "Do a set of questions hang together as one scale?",
    slots=[Slot("items", "Items in the scale", measures=NUM, two=True, min=2, max=200)],
    options=[Opt("reverse", "Items to reverse-score first (names, separated by commas)", "text", "", hint="For items worded the other way round"), Opt("chart", "Chart of how the items go together", "check", False)],
    about="Cronbach's alpha with a confidence interval, the standardised alpha, split-half reliability, and what each item adds. With a survey weight they describe the population, and the interval allows for the weighting and the file's strata and clusters.",
)
def reliability(ctx, slots, o):
    names = slots["items"]
    res = Result("Reliability analysis")
    df = ctx.frame(names, numeric=names)
    X = df[names].to_numpy(dtype="float64").copy()
    n, k = X.shape
    if n < 3:
        raise Problem("There are too few cases with every item.")
    rev = [r.strip() for r in o["reverse"].split(",") if r.strip()]
    for r in rev:
        if r not in names:
            raise Problem(f"{r} is not one of the items, so it cannot be reversed.")
        j = names.index(r)
        X[:, j] = X[:, j].max() + X[:, j].min() - X[:, j]
    if np.any(X.var(axis=0, ddof=1) == 0):
        still = names[int(np.argmin(X.var(axis=0, ddof=1)))]
        raise Problem(f"{ctx.short(still)} is the same for every case, so it cannot be part of a scale.", spare=[still])
    if k > 2 and (total := made_of_the_rest(X)) is not None:
        res.notice(f"{ctx.short(names[total])} follows exactly from the other items, as their total does. Take it out: it says nothing the rest do not, and makes them look as if they belong together more than they do.", "warn")
    w = ctx.w(df) if ctx.weighted else None
    means, S = spread(X, w)
    if not together(S):
        raise Problem("These items cancel each other out: their total is the same for every case, so they cannot form a scale. An item and its own reverse do this. Take one of the pair out.")
    alpha = cronbach(S)
    sds = np.sqrt(np.diag(S))
    R = S / np.outer(sds, sds)
    rbar = (R.sum() - k) / (k * (k - 1))
    std_alpha = k * rbar / (1 + (k - 1) * rbar)
    if w is None:       # Feldt's interval
        f_lo, f_hi = stats.f.ppf(0.975, n - 1, (n - 1) * (k - 1)), stats.f.ppf(0.025, n - 1, (n - 1) * (k - 1))
        lo, hi = 1 - (1 - alpha) * f_lo, 1 - (1 - alpha) * f_hi
    else:               # on the log of 1 - alpha, so that it cannot pass 1
        half = stats.t.ppf(0.975, survey.design_df(w)) * alpha_se(X, w) / (1 - alpha) if survey.design_df(w) > 0 else float("nan")
        lo, hi = 1 - (1 - alpha) * math.exp(half), 1 - (1 - alpha) * math.exp(-half)
    summary = {"alpha": alpha, "lo": lo, "hi": hi, "std": std_alpha, "k": k, "n": n, "rbar": rbar, "mean": float(means.sum()), "sd": math.sqrt(together(S))}
    if k >= 4:
        halves = together(S[0::2, 0::2]) * together(S[1::2, 1::2])
        r_half = float(S[0::2, 1::2].sum() / math.sqrt(halves)) if halves > 0 else float("nan")
        summary["split"] = 2 * r_half / (1 + r_half)
    res.table("Reliability", [col("alpha", "Cronbach's alpha", "num"), col("lo", "95% CI from"), col("hi", "to"), col("std", "Standardised alpha"), col("split", "Split-half (Spearman-Brown)"), col("rbar", "Mean correlation between items", "num3"), col("k", "Items", "int"), col("n", "N", "int"), col("mean", "Scale mean"), col("sd", "Scale SD")],
              [summary], [f"{n:,} cases with every item." + (f" Reversed first: {', '.join(rev)}." if rev else ""), "Split-half compares the odd-numbered items with the even-numbered ones." if k >= 4 else "",
                          weights_note(ctx, n, what="every figure but N is weighted")])
    # Marked right or wrong, or answered yes or no: a mean of noughts and ones is a share, and is read as one.
    noughts = bool(np.isin(X, (0.0, 1.0)).all())
    # Marks cannot be worded the other way round: a question that good candidates get wrong is hard to follow, or has the wrong key.
    marks = all({str(x).casefold() for x in (ctx.var(v).get("values") or {}).values()} in ({"right", "wrong"}, {"correct", "incorrect"}) for v in names)
    rows, worse = [], []
    for j, name in enumerate(names):
        others = np.arange(k) != j
        rest = S[np.ix_(others, others)]
        r_it = float(S[j, others].sum() / math.sqrt(S[j, j] * together(rest))) if together(rest) > 0 else float("nan")
        a_del = cronbach(rest) if k > 2 else None
        rows.append({"item": ctx.short(name, 50), "mean": float(means[j]) * (100 if noughts else 1), "sd": float(sds[j]), "r": r_it, "alpha": a_del})
        if a_del is not None and a_del > alpha + 0.005:
            worse.append((a_del, name))
    turn = against(S, n)
    for j in turn:
        res.notice(f"{names[j]} runs against the rest: those who got it right tended to get the others wrong. Check its answer key, and whether the question could be misread." if marks else
                   f"{names[j]} runs against the rest of the scale: cases high on it are low on the others. If it is worded the other way round, reverse-score it under Options." + (" If it is a question marked right or wrong, check its answer key." if noughts else ""), "warn")
    if noughts:
        ones = {str((ctx.var(v).get("values") or {}).get("1", "")) for v in names if v not in rev}
        share = "Share right" if marks else f"Share {ones.pop()}" if len(ones) == 1 and ones != {""} and not rev else "Share with 1"
    res.table("What each item adds", [col("item", "", "text"), *([col("mean", share, "pct")] if noughts else [col("mean", "Mean"), col("sd", "Std. deviation")]), col("r", "Correlation with the rest", "num3"), col("alpha", "Alpha if item deleted")], rows,
              ["For answers of 0 and 1 this alpha is also called KR-20. In a test marked right or wrong, the share with 1 is how easy a question was, and one whose correlation with the rest is below about 0.2 hardly tells those who know the subject from those who do not." if noughts else
               "An item whose correlation with the rest is below about 0.3 adds little to the scale."])
    text = f"The {k} items formed a scale of {alpha_word(alpha)} reliability, Cronbach's α = {fmt_num(alpha)}, 95% CI [{fmt_num(lo)}, {fmt_num(hi)}]."
    if worse:
        best = max(worse)
        text += f" Leaving out {ctx.short(best[1], 40)} would raise it to {fmt_num(best[0])}."
    if noughts and k >= 5:
        order = sorted(rows, key=lambda r: r["mean"])
        if order[-1]["mean"] - order[0]["mean"] >= 10:
            least, most = order[0], order[-1]
            text += (f" {most['item']} was the easiest, with {most['mean']:.0f}% right, and {least['item']} the hardest, with {least['mean']:.0f}%." if marks else
                     f" {most['item']} has the most answers of 1 ({most['mean']:.0f}%) and {least['item']} the fewest ({least['mean']:.0f}%).")
    if turn and marks:
        them = [ctx.short(names[j], 40) for j in turn]
        text += f" {_and(them)} {'runs' if len(turn) == 1 else 'run'} against the rest, so check the answer key."
        res.plain(f"{_and(them)} {'goes' if len(turn) == 1 else 'go'} against the rest: those who did well on the others tended to get {'it' if len(turn) == 1 else 'them'} wrong. Check the answer key, and whether {'the question' if len(turn) == 1 else 'those questions'} could be misread.")
        if len(names) - len(turn) >= 2:
            res.then(f"Leave {'it' if len(turn) == 1 else 'them'} out and look again", slots={"items": [v for j, v in enumerate(names) if j not in turn]})
    elif turn:                          # a question worded the other way round is one to turn, not to throw away
        them = [ctx.short(names[j], 40) for j in turn]
        text += f" {_and(them)} {'runs' if len(turn) == 1 else 'run'} against the rest: if worded the other way round, reverse {'it' if len(turn) == 1 else 'them'} first and look again."
        res.plain(f"{_and(them)} {'runs' if len(turn) == 1 else 'run'} against the other questions. Reverse {'it' if len(turn) == 1 else 'them'} first if {'it is' if len(turn) == 1 else 'they are'} worded the other way round, and then see how well the {k} items hang together.")
        res.then(f"Reverse {'it' if len(turn) == 1 else 'them'} and look again", options={"reverse": ", ".join(v for v in names if (v in rev) != (v in {names[j] for j in turn}))})
    else:
        if worse:
            weakest = max(worse)[1]
            res.then(f"Leave out {ctx.short(weakest, 40)} and look again", slots={"items": [v for v in names if v != weakest]}, options={"reverse": ", ".join(v for v in rev if v != weakest)})
        if alpha >= 0.7:
            res.then("Make the score", change="scale", values={"vars": names, "reverse": rev})
        res.plain(f"The {k} items " + ("hang together well enough to add up into one score" if alpha >= 0.7 else "do not hang together well enough to add up into one score")
                  + (f"; leaving out {ctx.short(max(worse)[1], 40)} would help." if worse else "."))
    res.sentence(text)
    if alpha > 0.995:
        res.notice("The items are all but copies of one another. Check that the same question is not here more than once.", "warn")
    if o["chart"] and noughts and 5 <= k <= 60 and all(len(r["item"]) <= 12 for r in rows) and all(math.isfinite(r["r"]) for r in rows):
        weak = [r["item"] for r in rows if r["r"] < 0.2]
        chart = scatter_chart("How easy each question was, and how well it goes with the rest" if marks else "How many have 1 on each item, and how well it goes with the rest", [r["mean"] for r in rows], [r["r"] for r in rows], x_label=f"{share} (%)", y_label="Correlation with the rest", labels=[r["item"] for r in rows])
        chart["named"] = True
        res.chart(told(chart, f"{in_a_line(weak)} {'goes' if len(weak) == 1 else 'go'} least with the rest" if 0 < len(weak) <= 3 else f"{len(weak)} of the {k} items hardly go with the rest" if weak else f"All {k} items go with the rest",
                       f"A dot for each of the {k} items: the further right, the more had 1 on it, and the higher, the better it goes with the others. Below about 0.2 it adds little.", n=n))
    elif o["chart"] and k <= 40:
        off = R[~np.eye(k, dtype=bool)]
        res.chart(told(heat_chart("Correlations between items", [ctx.short(v, 24) for v in names], [ctx.short(v, 24) for v in names], R.tolist()),
                       f"The {k} items formed a scale of {alpha_word(alpha)} reliability (α = {fmt_num(alpha)})",
                       f"A grid of the correlation between each pair of the {k} items, from {fmt_num(float(off.min()))} to {fmt_num(float(off.max()))}"
                       f" (average {fmt_num(rbar)}). Items that belong together correlate positively.", n=n))
    res.code = (ctx.code_intro(names) + f"items = df[{names!r}].dropna()\n" + "".join(f"items[{r!r}] = items[{r!r}].max() + items[{r!r}].min() - items[{r!r}]  # reversed\n" for r in rev)
                + ("spread = items.cov()\n" if w is None else "spread = np.cov(items, rowvar=False, aweights=w[items.index])  # weighted\n")
                + "k = items.shape[1]\nalpha = k / (k - 1) * (1 - np.trace(spread) / np.sum(np.asarray(spread)))\nprint(alpha)\n")
    return res


# ---------------------------------------------------------------- factor analysis

def kmo_bartlett(R: np.ndarray, n: int) -> dict:
    p = R.shape[0]
    inv = np.linalg.inv(R)
    d = np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    partial = -inv / d
    off = ~np.eye(p, dtype=bool)
    r2, q2 = (R ** 2)[off].sum(), (partial ** 2)[off].sum()
    msa = [(R[j, off[j]] ** 2).sum() / ((R[j, off[j]] ** 2).sum() + (partial[j, off[j]] ** 2).sum()) for j in range(p)]
    chi = -(n - 1 - (2 * p + 5) / 6) * math.log(np.linalg.det(R))
    dfree = p * (p - 1) // 2
    return {"kmo": float(r2 / (r2 + q2)), "msa": [float(m) for m in msa], "chi": float(chi), "df": dfree, "p": float(stats.chi2.sf(chi, dfree))}


def kmo_word(k: float) -> str:
    return "marvellous" if k >= 0.9 else "meritorious" if k >= 0.8 else "middling" if k >= 0.7 else "mediocre" if k >= 0.6 else "miserable" if k >= 0.5 else "unacceptable"


def principal_axis(R: np.ndarray, m: int, max_iter: int = 1000, tol: float = 1e-9) -> np.ndarray:
    """Principal axis factoring: loadings from the correlation matrix with
    communalities on its diagonal, repeated until they settle."""
    h2 = 1 - 1 / np.diag(np.linalg.inv(R))
    Rr = R.copy()
    L = None
    for _ in range(max_iter):
        np.fill_diagonal(Rr, h2)
        vals, vecs = np.linalg.eigh(Rr)
        idx = np.argsort(vals)[::-1][:m]
        L = vecs[:, idx] * np.sqrt(np.clip(vals[idx], 0, None))
        new = (L ** 2).sum(axis=1)
        if np.max(np.abs(new - h2)) < tol:
            h2 = new
            break
        h2 = new
    return L


def rotate(L: np.ndarray, method: str):
    """(rotated loadings, factor correlations or None)."""
    from statsmodels.multivariate.factor_rotation import rotate_factors

    if method == "none" or L.shape[1] < 2:
        return L, None
    h = np.sqrt((L ** 2).sum(axis=1))
    h[h == 0] = 1.0
    Ln = L / h[:, None]                         # Kaiser normalisation
    if method == "varimax":
        Lr, T = rotate_factors(Ln, "varimax")
        return Lr * h[:, None], None
    if method == "quartimax":
        Lr, T = rotate_factors(Ln, "quartimax")
        return Lr * h[:, None], None
    if method == "oblimin":
        Lr, T = rotate_factors(Ln, "oblimin", 0, "oblique")
        return Lr * h[:, None], T.T @ T             # the loadings are Ln @ inv(T).T
    if method == "promax":
        V, T = rotate_factors(Ln, "varimax")
        target = np.abs(V) ** 3 * V                        # power 4, keeping signs
        U = np.linalg.lstsq(V, target, rcond=None)[0]
        d = np.diag(np.linalg.inv(U.T @ U))
        U = U * np.sqrt(d)
        Lr = V @ U
        Ui = np.linalg.inv(U)
        return Lr * h[:, None], Ui @ Ui.T
    raise Problem("That rotation is not offered.")


def tidy_signs(L: np.ndarray, phi):
    """Flip factors so each one's loadings sum to a positive number."""
    s = np.sign(L.sum(axis=0))
    s[s == 0] = 1.0
    L = L * s
    if phi is not None:
        phi = phi * np.outer(s, s)
    return L, phi


@procedure(
    "factor", "scale", "Factor analysis and principal components", "What underlying themes run through a set of questions?",
    slots=[Slot("vars", "Variables", measures=NUM, min=3, max=200)],
    options=[Opt("method", "Method", "select", "pca", (("pca", "Principal components"), ("paf", "Principal axis factoring"))),
             Opt("count", "How many factors", "select", "kaiser", (("kaiser", "Eigenvalues above 1"), ("fixed", "A number I choose"))), Opt("n", "Number of factors", "number", 2, min=1, max=50, show_if={"count": "fixed"}),
             Opt("rotation", "Rotation", "select", "varimax", (("varimax", "Varimax (factors kept unrelated)"), ("oblimin", "Direct oblimin (factors may correlate)"), ("promax", "Promax (factors may correlate)"), ("quartimax", "Quartimax"), ("none", "None"))),
             Opt("hide", "Hide loadings below", "number", 0.3, min=0, max=0.9), Opt("save", SAVE_SCORES, "check", False), Opt("chart", "Scree plot", "check", True),
             Opt("biplot", "Biplot of the first two", "check", False, hint="The cases placed on the first two components or factors, with an arrow for each variable showing which way and how strongly it loads. Needs two or more kept."),
             Opt("loadings", "Heat map of the loadings", "check", False, hint="Every loading as a shaded cell, variables in the order of the loadings table, so the groups each factor gathers show as blocks.")],
    weights="ignored",
    about="Checks that the variables suit factoring (KMO, Bartlett), extracts components or factors from their correlations and rotates them so each is easier to name.",
)
def factor(ctx, slots, o):
    names = slots["vars"]
    res = Result("Principal components analysis" if o["method"] == "pca" else "Factor analysis")
    df = ctx.frame(names, numeric=names)
    X = df[names].to_numpy(dtype="float64")
    n, p = X.shape
    if n < p + 2:
        raise Problem("There are fewer complete cases than variables; factoring needs many more cases than variables.")
    sd = X.std(axis=0, ddof=1)
    if np.any(sd == 0):
        still = names[int(np.argmin(sd))]
        raise Problem(f"{ctx.short(still)} is the same for every case, so it goes with nothing else.", spare=[still])
    R = np.corrcoef(X, rowvar=False)
    if np.linalg.matrix_rank(R) < p:
        spare = made_of_the_rest(X)
        raise the_repeat(ctx, names[spare], "other variables") if spare is not None else Problem("Some variables repeat one another exactly, so their correlations cannot be factored. Take one out.")
    kb = kmo_bartlett(R, n)
    res.table("Do the variables suit factoring?", [col("kmo", "Kaiser-Meyer-Olkin measure"), col("chi", "Bartlett's chi-square"), col("df", "df", "int"), col("p", "p", "p")], [kb],
              [f"KMO is {kmo_word(kb['kmo'])} (above 0.6 is wanted). Bartlett's test should be significant: it asks whether the variables are related at all.", f"{n:,} cases with every variable."])
    if not significant(kb["p"]) or kb["kmo"] < 0.5:
        res.notice(f"These variables are hardly related to one another (KMO = {fmt_num(kb['kmo'])}, Bartlett's test {fmt_p(kb['p'])}), so there may be nothing here for a factor to stand for. Do not read much into the groupings below.", "warn")
    vals = np.sort(np.linalg.eigvalsh(R))[::-1]
    m = int((vals > 1).sum()) if o["count"] == "kaiser" else int(o["n"])
    m = max(1, min(m, p - 1))
    if o["method"] == "pca":
        w, v = np.linalg.eigh(R)
        idx = np.argsort(w)[::-1][:m]
        L = v[:, idx] * np.sqrt(w[idx])
    else:
        L = principal_axis(R, m)
    Lr, phi = rotate(L, o["rotation"])
    Lr, phi = tidy_signs(Lr, phi)
    order = np.argsort(-(Lr ** 2).sum(axis=0), kind="stable")
    Lr = Lr[:, order]
    if phi is not None:
        phi = phi[np.ix_(order, order)]
    ss = (Lr ** 2).sum(axis=0)
    word = "Component" if o["method"] == "pca" else "Factor"
    erow, cum = [], 0.0
    for j in range(min(p, max(m + 3, 8))):
        cum += vals[j] / p * 100
        erow.append({"f": f"{j + 1}", "eig": vals[j], "pct": vals[j] / p * 100, "cum": cum, "rot": ss[j] if j < m else None, "rot_pct": ss[j] / p * 100 if j < m else None})
    res.table("Variance explained", [col("f", word, "text"), col("eig", "Eigenvalue"), col("pct", "% of variance", "pct"), col("cum", "Cumulative %", "pct"), col("rot", "After rotation: sum of squared loadings"), col("rot_pct", "% of variance", "pct")], erow,
              [f"{m} {word.lower()}{'s' if m != 1 else ''} kept" + (" (eigenvalues above 1)." if o["count"] == "kaiser" else "."), "With factors that may correlate, the rotated sums overlap and do not add up to the total." if phi is not None else ""])
    h2 = (L ** 2).sum(axis=1)
    hide = float(o["hide"])
    top = np.argmax(np.abs(Lr), axis=1)
    sort_rows = sorted(range(p), key=lambda i: (top[i], -abs(Lr[i, top[i]])))
    rows = []
    for i in sort_rows:
        row = {"variable": ctx.short(names[i], 50), "h2": h2[i]}
        for j in range(m):
            row[f"f{j}"] = Lr[i, j] if abs(Lr[i, j]) >= hide else None
        rows.append(row)
    rot_name = {"varimax": "varimax", "oblimin": "direct oblimin", "promax": "promax", "quartimax": "quartimax", "none": "no"}[o["rotation"]] if m > 1 else "no"
    res.table(("Pattern matrix" if phi is not None else "Rotated loadings" if rot_name != "no" else "Loadings"), [col("variable", "", "text")] + [col(f"f{j}", f"{word} {j + 1}", "num3") for j in range(m)] + [col("h2", "Communality", "num3")], rows,
              [f"{'Principal components' if o['method'] == 'pca' else 'Principal axis factoring'}, {rot_name} rotation" + (" with Kaiser normalisation." if rot_name != "no" else "."), f"Loadings below {hide:g} are hidden; variables are sorted by the {word.lower()} they load on most." if hide > 0 else ""])
    if phi is not None:
        res.table(f"Correlations between {word.lower()}s", [col("f", "", "text")] + [col(f"f{j}", f"{word} {j + 1}", "num3") for j in range(m)], [{"f": f"{word} {i + 1}", **{f"f{j}": phi[i, j] for j in range(m)}} for i in range(m)])
    groups = []
    for j in range(m):
        mine = [ctx.short(names[i], 30) for i in sort_rows if top[i] == j and abs(Lr[i, j]) >= max(hide, 0.3)]
        if mine:
            groups.append(f"{word.lower()} {j + 1} gathers {', '.join(mine[:6])}" + (f" and {len(mine) - 6} more" if len(mine) > 6 else ""))
    sets = [[ctx.short(names[i], 40) for i in sort_rows if top[i] == j and abs(Lr[i, j]) >= max(hide, 0.3)] for j in range(m)]
    if not significant(kb["p"]):
        res.plain(f"These {p} variables hardly go together: what links there are could easily be chance, so do not make much of the sets below.")
    elif m == 1:
        out = [ctx.short(names[i], 40) for i in sort_rows if abs(Lr[i, 0]) < max(hide, 0.3)]
        res.plain((f"The {p} variables go together as one set" if not out else f"{in_a_line(sets[0], 5)} go together as one set, and {in_a_line(out)} {'does' if len(out) == 1 else 'do'} not go with them" if len(sets[0]) > 1 else f"These {p} variables hardly go together at all")
                  + (": cases high on one tended to be high, or low, on the rest." if not out else "."))
    elif any(sets):
        together, on_its_own = [s for s in sets if len(s) > 1], [s[0] for s in sets if len(s) == 1]
        neither = [ctx.short(n, 40) for i, n in enumerate(names) if all(ctx.short(n, 40) not in s for s in sets)]
        res.plain((f"The {p} variables fall into {len(together)} sets, each of things that go together: {'; '.join(in_a_line(s, 5) for s in together)}." if len(together) > 1 else
                   f"{in_a_line(together[0], 5)} go together as one set." if together else f"None of the {p} variables go together with another.")
                  + (f" {in_a_line(on_its_own + neither)} {'stands' if len(on_its_own + neither) == 1 else 'stand'} apart." if together and on_its_own + neither else ""))
    res.sentence(f"{m} {word.lower()}{'s' if m != 1 else ''} explained {vals[:m].sum() / p * 100:.1f}% of the variance in the {p} variables (KMO = {fmt_num(kb['kmo'])}; Bartlett's χ²({kb['df']}) = {fmt_num(kb['chi'])}, {fmt_p(kb['p'])}). "
                 + (_opened("; ".join(groups)) + "." if groups else ""))
    if o["chart"]:
        res.chart(told(line_chart("Scree plot", [str(j + 1) for j in range(p)], [{"name": "Eigenvalue", "values": [float(v) for v in vals]}, {"name": "1", "values": [1.0] * p, "dashed": True}], x_label=word, y_label="Eigenvalue"),
                       f"{m} {word.lower()}{'s' if m != 1 else ''} explained {vals[:m].sum() / p * 100:.1f}% of the variance",
                       f"The eigenvalue of each of the {p} possible {word.lower()}s, largest first, with a dashed line at 1, the usual cut-off. {m} {'were' if m != 1 else 'was'} kept.", n=n))
    if o["loadings"]:
        heads = [f"{word[:4] + '.' if m > 4 else word} {j + 1}" for j in range(m)]
        res.chart(told(heat_chart(f"{'Pattern' if phi is not None else 'Rotated' if rot_name != 'no' else ''} loadings".strip().capitalize(), [ctx.short(names[i], 24) for i in sort_rows], heads,
                                  [[float(Lr[i, j]) for j in range(m)] for i in sort_rows]),
                       _opened("; ".join(groups)) if groups else f"No variable loaded strongly on any {word.lower()}",
                       f"A grid of the {p} variables against the {m} {word.lower()}{'s' if m != 1 else ''}, each cell the loading from −1 to 1, strong positive loadings in one colour and strong negative ones in the other, near zero pale. "
                       f"Variables are sorted by the {word.lower()} they load on most, so each {word.lower()}'s variables form a block.", n=n))
    if o["biplot"] and m >= 2:
        struct2 = Lr @ phi if phi is not None else Lr
        sc = ((X - X.mean(axis=0)) / sd) @ np.linalg.solve(R, struct2)[:, :2]
        k = 0.9 * float(np.abs(sc).max()) / max(float(np.abs(Lr[:, :2]).max()), 1e-12)
        chart = scatter_chart(f"Biplot: the cases and variables on {word.lower()}s 1 and 2", sc[:, 0], sc[:, 1], x_label=f"{word} 1 score", y_label=f"{word} 2 score", limit=1000)
        chart["arrows"] = [{"name": ctx.short(names[i], 20), "x": k * float(Lr[i, 0]), "y": k * float(Lr[i, 1])} for i in range(p)]
        chart["note"] = " ".join(filter(None, [chart.get("note"), f"Arrows are the loadings multiplied by {k:.2f} to share the axes with the scores."]))
        lead = [max(range(p), key=lambda i, j=j: abs(Lr[i, j])) for j in (0, 1)]
        res.chart(told(chart, f"{ctx.short(names[lead[0]], 30)} pointed along {word.lower()} 1 and {ctx.short(names[lead[1]], 30)} along {word.lower()} 2",
                       f"Each case placed by its scores on {word.lower()}s 1 and 2, with an arrow from the centre for each of the {p} variables: an arrow's direction shows which {word.lower()} the variable goes with, its length how strongly. "
                       "Arrows close together are variables that go together; cases lie towards the variables they score high on.", n=n))
    if o["save"]:
        Z = (X - X.mean(axis=0)) / sd
        struct = Lr @ phi if phi is not None else Lr
        scores = Z @ np.linalg.solve(R, struct)                 # regression method
        res.save = [{"name": f"{'PC' if o['method'] == 'pca' else 'FAC'}{j + 1}", "label": f"{word} {j + 1} score", "measure": "scale", "values": pd.Series(scores[:, j], index=df.index)} for j in range(m)]
    else:
        res.then(SAVE_SCORES, options={"save": True})
    turn = o["rotation"] if m > 1 else "none"
    if turn == "promax":
        res.unsaid.append("the promax rotation, for which varimax stands in")
        turn = "varimax"
    res.code = ctx.code_intro(names) + (
        f"d = df[{names!r}].dropna()\nR = d.corr().to_numpy(copy=True)\nvalues, vectors = np.linalg.eigh(R)\nprint(values[::-1])  # eigenvalues\n"
        + ("" if o["method"] == "pca" else
           f"shared = 1 - 1 / np.diag(np.linalg.inv(R))\nfor _ in range(1000):  # principal axis factoring: the communalities, until they settle\n    np.fill_diagonal(R, shared)\n    values, vectors = np.linalg.eigh(R)\n    shared = (vectors[:, -{m}:] ** 2 * values[-{m}:]).sum(axis=1)\n")
        + f"loadings = vectors[:, -{m}:][:, ::-1] * np.sqrt(values[-{m}:][::-1])\n"
        + ("" if turn == "none" else
           "from statsmodels.multivariate.factor_rotation import rotate_factors\nsize = np.sqrt((loadings ** 2).sum(axis=1))[:, None]  # Kaiser normalisation\n"
           + f"loadings = rotate_factors(loadings / size, {turn!r}{', 0, ' + repr('oblique') if turn == 'oblimin' else ''})[0] * size\n")
        + "print(pd.DataFrame(loadings, index=d.columns))  # the order and the signs of the columns are arbitrary\n")
    return res


# ---------------------------------------------------------------- correspondence analysis

@procedure(
    "correspondence", "scale", "Correspondence analysis", "Which categories of two variables go together?",
    slots=[Slot("row", "Rows", measures=("nominal", "ordinal", "scale"), types=("number", "text"), most=60), Slot("column", "Columns", measures=("nominal", "ordinal", "scale"), types=("number", "text"), most=60)],
    options=[Opt("chart", "Map of the categories", "check", True)],
    about="Places the categories of two variables on a map so that those which occur together sit near one another.",
)
def correspondence(ctx, slots, o):
    from . import WEIGHT_COL as W

    a, b = slots["row"][0], slots["column"][0]
    if a == b:
        raise Problem("Choose two different variables.")
    res = Result("Correspondence analysis")
    df = ctx.frame([a, b])
    rl, cl = ctx.levels(a, df[a]), ctx.levels(b, df[b])
    if len(rl) < 3 or len(cl) < 3:
        raise Problem("Each variable needs at least three categories; with fewer, a crosstab says it all.")
    if len(rl) > 60 or len(cl) > 60:
        n, levels = (a, rl) if len(rl) > 60 else (b, cl)
        raise Problem(f"{ctx.short(n)} has {len(levels)} categories, and this takes up to 60 a side.")
    N = df.pivot_table(index=a, columns=b, values=W, aggfunc="sum", fill_value=0.0, observed=True).reindex(index=rl, columns=cl, fill_value=0.0).to_numpy(dtype="float64")
    total = N.sum()
    P = N / total
    r, c = P.sum(axis=1), P.sum(axis=0)
    S = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    U, sv, Vt = np.linalg.svd(S, full_matrices=False)
    k = min(len(rl), len(cl)) - 1
    sv = sv[:k]
    inertia = sv ** 2
    if inertia.sum() < 1e-12:
        raise Problem(f"{ctx.short(a)} and {ctx.short(b)} have nothing to do with each other here: every group of the one gave the answers of the other in just the same shares, so there is nothing to map.")
    F = (U[:, :k] * sv) / np.sqrt(r)[:, None]            # row principal coordinates
    G = (Vt.T[:, :k] * sv) / np.sqrt(c)[:, None]
    chi = total * inertia.sum()
    dfree = (len(rl) - 1) * (len(cl) - 1)
    p = float(stats.chi2.sf(chi, dfree)) if not ctx.weighted else None
    cum = np.cumsum(inertia) / inertia.sum() * 100
    res.table("Dimensions", [col("dim", "Dimension", "text"), col("sv", "Singular value", "num4"), col("inertia", "Inertia", "num4"), col("pct", "% of inertia", "pct"), col("cum", "Cumulative %", "pct")],
              [{"dim": str(j + 1), "sv": sv[j], "inertia": inertia[j], "pct": inertia[j] / inertia.sum() * 100, "cum": cum[j]} for j in range(k)],
              [f"Total inertia = {inertia.sum():.4f}; chi-square({dfree}) = {chi:.2f}" + (f", {fmt_p(p)}." if p is not None else " (weighted counts, so no p value)."), f"{len(df):,} cases."])
    d2 = min(2, k)

    def points(labels, coords, mass, title):
        res.table(title, [col("cat", "", "text"), col("mass", "Mass", "num4")] + [col(f"d{j}", f"Dimension {j + 1}", "num4") for j in range(d2)], [{"cat": l, "mass": mass[i], **{f"d{j}": coords[i, j] for j in range(d2)}} for i, l in enumerate(labels)])

    rlab, clab = ctx.level_labels(a, rl), ctx.level_labels(b, cl)
    points(rlab, F, r, f"Row points: {ctx.short(a, 40)}")
    points(clab, G, c, f"Column points: {ctx.short(b, 40)}")
    pull = np.sort(S.ravel())[::-1]
    i, j = np.unravel_index(int(S.argmax()), S.shape)
    lo_i, lo_j = np.unravel_index(int(S.argmin()), S.shape)
    res.plain(f"“{rlab[i]}” on {ctx.short(a, 40)} and “{clab[j]}” on {ctx.short(b, 40)} go together most: more cases gave both than you would expect if the two had nothing to do with each other. “{rlab[lo_i]}” and “{clab[lo_j]}” go together least.{' ' + chance(p, 'link') if p is not None else ''}"
              if pull[0] > 1e-9 else f"{ctx.short(a, 40)} and {ctx.short(b, 40)} have nothing to do with each other here.")
    res.sentence(f"The first {'two dimensions' if d2 == 2 else 'dimension'} hold {cum[d2 - 1]:.1f}% of the association between {ctx.short(a, 40)} and {ctx.short(b, 40)}"
                 + (f" (χ²({dfree}) = {fmt_num(chi)}, {fmt_p(p)})." if p is not None else "."))
    if o["chart"] and d2 == 2:
        x = np.r_[F[:, 0], G[:, 0]]
        y = np.r_[F[:, 1], G[:, 1]]
        res.chart(told(scatter_chart("Map of the categories", x, y, x_label=f"Dimension 1 ({inertia[0] / inertia.sum() * 100:.1f}%)", y_label=f"Dimension 2 ({inertia[1] / inertia.sum() * 100:.1f}%)",
                                groups=[0] * len(rl) + [1] * len(cl), group_names=[ctx.short(a, 30), ctx.short(b, 30)], labels=rlab + clab),
                       f"The first two dimensions hold {cum[1]:.1f}% of the association between {ctx.short(a, 40)} and {ctx.short(b, 40)}",
                       f"The {len(rl)} categories of {ctx.short(a, 40)} and the {len(cl)} of {ctx.short(b, 40)} placed on the first two dimensions."
                       " Categories near each other, and far from the centre, tend to go together.", n=len(df)))
    res.code = ctx.code_intro([a, b]) + (f"N = pd.crosstab(df[{a!r}], df[{b!r}]).to_numpy(dtype=float)\nP = N / N.sum()\nr, c = P.sum(1), P.sum(0)\nS = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))\nU, sv, Vt = np.linalg.svd(S, full_matrices=False)\nprint(sv ** 2)                       # inertia of each dimension\nprint(U * sv / np.sqrt(r)[:, None])  # row coordinates\n")
    return res
