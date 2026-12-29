"""What the model-fitting analyses share: turning variables into a design
matrix with readable names, fitting by least squares with or without a
survey weight, and testing a term.

A categorical variable (a "factor") becomes one column per category bar
one. Two codings are used:

  treatment   each category against a reference category (regressions):
              the coefficient for "Region: South" is South minus the
              reference
  sum         each category against the average of all (ANOVA): with it, a
              Wald test of a term's columns is the Type III test that SPSS
              and car::Anova(type = 3) give

WEIGHTS. With a survey weight the coefficients are the weighted least
squares ones and their covariance is the linearisation ("sandwich")
estimate, which is what survey::svyglm gives. For independently sampled
cases that is svydesign(ids = ~1, weights = ~w), with n / (n - 1). When
the file names strata or clusters the weights carry them (engine/survey.py)
and the same sandwich is built from cluster totals within strata; the
tests then use the design's degrees of freedom less the model's terms.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd
from scipy import stats

from . import survey
from .datasets import Problem
from .happened import control_of


@dataclass
class Term:
    label: str                      # "Region", "Region × Gender", "Age"
    cols: list[int]
    vars: tuple[str, ...]
    kind: str                       # factor, covariate, interaction


@dataclass
class Design:
    X: np.ndarray
    names: list[str]
    terms: list[Term]
    factors: dict = field(default_factory=dict)       # name -> levels
    covariates: list = field(default_factory=list)
    coding: str = "treatment"
    reference: dict = field(default_factory=dict)     # name -> reference level
    labels: dict = field(default_factory=dict)        # name -> {level: label}
    short: dict = field(default_factory=dict)         # name -> short label
    thin: dict = field(default_factory=dict)          # factor -> its levels of fewer than FEW cases
    _blocks: dict = field(default_factory=dict)

    @property
    def p(self) -> int:
        return self.X.shape[1]

    def code_level(self, name: str, level) -> np.ndarray:
        """One factor level as its row of indicator columns."""
        levels = self.factors[name]
        k = len(levels)
        row = np.zeros(k - 1)
        i = levels.index(level)
        if self.coding == "sum":
            if i == k - 1:
                row[:] = -1.0
            else:
                row[i] = 1.0
        else:
            others = [l for l in levels if l != self.reference[name]]
            if level != self.reference[name]:
                row[others.index(level)] = 1.0
        return row

    def row(self, levels: dict, cov_values: dict) -> np.ndarray:
        """The design row for one combination of factor levels, with the
        covariates at the values given."""
        pieces = {n: self.code_level(n, levels[n]) for n in self.factors}
        pieces.update({c: np.array([cov_values[c]]) for c in self.covariates})
        out = np.zeros(self.p)
        if self.names and self.names[0] == "(Intercept)":
            out[0] = 1.0
        for t in self.terms:
            block = np.array([1.0])
            for v in t.vars:
                block = np.kron(block, pieces[v])
            out[t.cols] = block
        return out


def build_design(ctx, df: pd.DataFrame, *, factors=(), covariates=(), interactions=(), coding="treatment", reference="first", intercept=True, full_factorial=False, many=()) -> Design:
    """The design matrix for the rows of df (which must have no missing
    values in the variables used). many: factors allowed more than 50
    categories (fixed effects, whose columns are fitted but not listed)."""
    factors, covariates = list(factors), list(covariates)
    n = len(df)
    if not n:
        raise Problem("No case has a value for all of these.")
    cols, names, terms = [], [], []
    d = Design(X=np.zeros((n, 0)), names=[], terms=[], coding=coding, covariates=covariates)
    if intercept:
        cols.append(np.ones(n))
        names.append("(Intercept)")
    blocks = {}
    for f in factors:
        levels = ctx.levels(f, df[f])
        if len(levels) < 2:
            raise Problem(f"{ctx.short(f)} has only one group among the cases used, so it cannot be a factor.", spare=[f])
        if len(levels) > 50 and f not in many:
            raise Problem(f"{ctx.short(f)} has {len(levels)} categories. Use it as a covariate if it is a measure, or recode it into fewer groups.")
        d.factors[f] = levels
        d.labels[f] = {l: ctx.vlabel(f, l) for l in levels}
        d.short[f] = ctx.short(f, 40)
        first = control_of([d.labels[f][l] for l in levels]) or 0
        d.reference[f] = levels[-1] if reference == "last" else levels[first]
        if first and coding == "treatment":
            ctx.against[f] = levels[first]
        codes = df[f].map({l: i for i, l in enumerate(levels)}).to_numpy()
        k = len(levels)
        if f not in many:
            cases = np.bincount(codes, minlength=k)
            # Nine plots of each in a trial laid out that way are few, but every group rests on the spread of all of them.
            planned = cases.min() >= 3 and cases.max() - cases.min() <= 1 and cases.sum() - k >= 20
            if not planned:
                _few(ctx, f, levels, cases)
                d.thin[f] = {l for l, held in zip(levels, cases) if held < FEW}
        if coding == "sum":
            block = np.zeros((n, k - 1))
            for j in range(k - 1):
                block[codes == j, j] = 1.0
            block[codes == k - 1, :] = -1.0
            bnames = [f"{d.short[f]}: {d.labels[f][l]}" for l in levels[:-1]]
        else:
            others = [l for l in levels if l != d.reference[f]]
            block = np.column_stack([(df[f] == l).to_numpy(dtype="float64") for l in others])
            bnames = [f"{d.short[f]}: {d.labels[f][l]}" for l in others]
        blocks[f] = (block, bnames)
        start = len(cols)
        cols.extend(block.T)
        names.extend(bnames)
        terms.append(Term(d.short[f], list(range(start, start + block.shape[1])), (f,), "factor"))
    for c in covariates:
        x = pd.to_numeric(df[c], errors="coerce").to_numpy(dtype="float64")
        if np.ptp(x) == 0:
            raise Problem(f"{ctx.short(c)} is the same for every case used, so it cannot explain anything.", spare=[c])
        d.short[c] = ctx.short(c, 40)
        blocks[c] = (x[:, None], [d.short[c]])
        terms.append(Term(d.short[c], [len(cols)], (c,), "covariate"))
        cols.append(x)
        names.append(d.short[c])
    inter = [tuple(i) for i in interactions]
    if full_factorial and len(factors) > 1:
        inter = [combo for r in range(2, len(factors) + 1) for combo in itertools.combinations(factors, r)] + [i for i in inter if not all(v in factors for v in i)]
    for combo in inter:
        if any(v not in blocks for v in combo) or len(set(combo)) != len(combo):
            raise Problem("An interaction can only use variables that are in the model, each once.")
        block, bnames = np.ones((n, 1)), [""]
        for v in combo:
            b, bn = blocks[v]
            block = np.column_stack([block[:, i] * b[:, j] for i in range(block.shape[1]) for j in range(b.shape[1])])
            bnames = [f"{a} × {c}" if a else c for a in bnames for c in bn]
        start = len(cols)
        cols.extend(block.T)
        names.extend(bnames)
        terms.append(Term(" × ".join(d.short[v] for v in combo), list(range(start, start + block.shape[1])), tuple(combo), "interaction"))
    d.X = np.column_stack(cols) if cols else np.zeros((n, 0))
    d.names, d.terms, d._blocks = names, terms, blocks
    if d.X.shape[1] >= n:
        raise Problem("There are more things in the model than cases to estimate them from.")
    whole = d.X if intercept else np.column_stack([np.ones(n), d.X])          # a model of categories in order has its thresholds for one
    size = np.sqrt((whole ** 2).sum(axis=0))              # a column in a very small unit is still a column of its own
    if np.linalg.matrix_rank(whole / np.where(size > 0, size, 1.0)) < whole.shape[1]:
        of = {c: t.vars[0] for t in d.terms if len(t.vars) == 1 for c in t.cols}
        rank = lambda M: np.linalg.matrix_rank(M / np.maximum(np.sqrt((M ** 2).sum(axis=0)), 1e-300))
        spare = [v for v in dict.fromkeys(of.values()) if rank(np.column_stack([np.ones(n), d.X[:, [c for c in of if of[c] != v]]])) == rank(np.column_stack([np.ones(n), d.X[:, list(of)]]))]        # the continent of a country, not the country
        if spare:
            told = made_of_the_rest(d.X[:, list(of)])
            raise the_repeat(ctx, next((v for v in spare if told is not None and v == of[list(of)[told]]), spare[-1]))
        if gap := _no_case(d, df, [t.vars for t in d.terms if t.kind == "interaction"], coding == "sum"):
            raise Problem(gap, empty=True)
        raise Problem("Some of the variables repeat one another exactly (or a combination of groups has no cases), so their effects cannot be told apart. Take one out.")
    return d


FEW = 10                # a group with fewer cases than this has an effect too uncertain to read


def _few(ctx, factor: str, levels: list, cases: np.ndarray) -> None:
    """Note a factor's groups of very few cases, for the result to warn of
    (procedures.run). One case alone is refused with a weight on: a standard
    error made from how far its group's cases are from one another is then
    nought, and any difference comes out beyond doubt."""
    alone = [ctx.vlabel(factor, l) for l, n in zip(levels, cases) if n == 1]
    if alone and ctx.shared.get("weighs"):
        raise Problem(f"“{alone[0]}” has only one case in {ctx.short(factor)}, which a weighted model cannot judge: it would call any difference certain. Join it with another group, or leave it out with a filter.")
    few = [f"“{ctx.vlabel(factor, l)}” ({n})" for l, n in zip(levels, cases) if n < FEW]
    if few:
        ctx.shared.setdefault("few", {})[factor] = few


@dataclass
class Fit:
    beta: np.ndarray
    cov: np.ndarray
    df_resid: float
    resid: np.ndarray
    fitted: np.ndarray
    sse: float
    sst: float
    n: int
    weighted: bool
    sigma2: float
    xtx_inv: np.ndarray
    within: float | None = None     # with fixed effects: the variation of the outcome left inside the groups
    k: int = 0                      # with fixed effects: every coefficient estimated, the groups' intercepts included

    @property
    def se(self):
        return np.sqrt(np.diag(self.cov))

    @property
    def r2(self):
        return 1 - self.sse / self.sst if self.sst > 0 else float("nan")

    def t_test(self, j: int) -> tuple[float, float]:
        if self.se[j] == 0:                     # nothing varies, so nothing can be tested
            return math.nan, math.nan
        t = self.beta[j] / self.se[j]
        return float(t), float(2 * stats.t.sf(abs(t), self.df_resid))

    def ci(self, j: int, level: float = 0.95) -> tuple[float, float]:
        h = stats.t.ppf(0.5 + level / 2, self.df_resid) * self.se[j]
        return float(self.beta[j] - h), float(self.beta[j] + h)

    def wald(self, cols: list[int]) -> tuple[float, float, float, float]:
        """An F test that the named coefficients are all zero: (F, df1, df2, p)."""
        b = self.beta[cols]
        V = self.cov[np.ix_(cols, cols)]
        q = len(cols)
        F = float(b @ np.linalg.solve(V, b) / q)
        return F, q, self.df_resid, float(stats.f.sf(F, q, self.df_resid))

    def contrast(self, L: np.ndarray) -> tuple[float, float]:
        """A linear combination of the coefficients: (estimate, SE)."""
        return float(L @ self.beta), float(math.sqrt(max(L @ self.cov @ L, 0.0)))


def must_vary(ctx, df: pd.DataFrame, names: list[str]) -> None:
    """Refuse an outcome that is the same for every case. Its sums come to
    rounding divided by rounding, which can call any effect significant."""
    if not len(df):
        raise Problem("No case has a value for all of these.")
    for n in names:
        if np.ptp(df[n].to_numpy(dtype="float64")) == 0:
            raise Problem(f"{ctx.short(n)} is the same for every case used, so there is nothing to explain or compare.")


def must_leave_some(ctx, name: str, y: np.ndarray, resid: np.ndarray) -> None:
    """Refuse an outcome its predictors give to the last decimal, as the
    items do a total. What is left over is rounding, and every test would be
    made of it: F came to 580,014,173,346,331,757,275,045,167,104."""
    if np.max(np.abs(resid)) <= 1e-9 * np.ptp(y):
        raise Problem(f"{ctx.short(name)} follows exactly from the variables beside it, as a total does from the answers it adds up, so there is nothing left to test. Take out what it is made of.")


def _no_case(d: Design, df, combos, all_of_them: bool) -> str:
    """Which groups nobody is in at once, where that is why an interaction cannot be told."""
    for combo in sorted((c for c in combos if all(v in d.factors for v in c)), key=len):
        for a, b in itertools.combinations(combo, 2):
            held = pd.crosstab(df[a], df[b]).reindex(index=d.factors[a], columns=d.factors[b], fill_value=0)
            if none := [(x, y) for x in held.index for y in held.columns if not held.at[x, y]]:
                x, y = none[0]
                more = f", and {len(none) - 1} more such {'pairs have' if len(none) > 2 else 'pair has'} none" if len(none) > 1 else ""
                return (f"No case is both “{d.labels[a][x]}” on {d.short[a]} and “{d.labels[b][y]}” on {d.short[b]}{more}, so how the two work together cannot be told. "
                        f"{'Untick “Interactions between factors” to' if all_of_them else 'Take them out of the box for two that may work together, to'} test each on its own, or combine some groups first (Data, Change, Recode).")
    return ""


def the_repeat(ctx, name: str, others: str = "variables beside it") -> Problem:
    """What to say of a variable that adds nothing to the others, by name:
    which one it is can be hard to see in a long list. spare: what the page
    offers to run the analysis without."""
    return Problem(f"{ctx.short(name, 40)} follows exactly from the {others}, as a total or a copy does, so its part cannot be told from theirs. Take it out.", spare=[name])


def left_by(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """What the columns of X leave of y."""
    return y - X @ np.linalg.lstsq(X, y, rcond=None)[0]


def made_of_the_rest(X: np.ndarray) -> int | None:
    """The column that follows exactly from the others: the total of them,
    or their average, where one is. None where every column says something
    of its own."""
    if X.shape[1] < 2:
        return None
    D = X - X.mean(axis=0)
    D = D / np.maximum(np.abs(D).max(axis=0), 1e-300)
    if np.linalg.matrix_rank(D) == X.shape[1]:
        return None
    follows = []
    for j in range(X.shape[1]):
        rest = np.delete(D, j, axis=1)
        b = np.linalg.lstsq(rest, D[:, j], rcond=None)[0]
        if np.max(np.abs(D[:, j] - rest @ b)) <= 1e-9:
            at = b * np.abs(X - X.mean(axis=0)).max(axis=0)[j] / np.delete(np.abs(X - X.mean(axis=0)).max(axis=0), j)
            follows.append((float(np.ptp(at)) > 1e-6 * float(np.abs(at).max()), -j))
    return -min(follows)[1] if follows else None


def fit_ols(y: np.ndarray, X: np.ndarray, w: np.ndarray | None = None) -> Fit:
    """Least squares. w given: weighted, with the linearisation covariance."""
    y = np.asarray(y, dtype="float64")
    n, p = X.shape
    if w is None:
        xtx_inv = np.linalg.inv(X.T @ X)
        beta = xtx_inv @ X.T @ y
        resid = y - X @ beta
        sse = float(resid @ resid)
        sigma2 = sse / (n - p)
        cov = sigma2 * xtx_inv
        sst = float(((y - y.mean()) ** 2).sum())
        return Fit(beta, cov, n - p, resid, X @ beta, sse, sst, n, False, sigma2, xtx_inv)
    design, df_resid = survey.design_of(w), model_df(w, p)
    w = np.asarray(w, dtype="float64")
    xtwx_inv = np.linalg.inv(X.T @ (w[:, None] * X))
    beta = xtwx_inv @ X.T @ (w * y)
    resid = y - X @ beta
    # A group whose cases all gave the same answer has no spread. What the sums leave of it, one part in 10^15, is
    # rounding, and a standard error made of rounding calls the very same mean in two groups a certain difference.
    resid[np.abs(resid) <= 1e-12 * np.abs(y).max(initial=0.0)] = 0.0
    scores = X * (w * resid)[:, None]
    meat = design.total_cov(scores) if design is not None else n / (n - 1) * (scores.T @ scores)
    cov = xtwx_inv @ meat @ xtwx_inv
    sse = float(np.sum(w * resid ** 2))
    ybar = float(np.sum(w * y) / np.sum(w))
    sst = float(np.sum(w * (y - ybar) ** 2))
    return Fit(beta, cov, df_resid, resid, X @ beta, sse, sst, n, True, sse / np.sum(w) * n / (n - p), xtwx_inv)


def cluster_cov(bread: np.ndarray, scores: np.ndarray, cluster: np.ndarray, n: int, k: int) -> tuple[np.ndarray, int]:
    """Standard errors that allow cases in one cluster to be alike, for a
    model fitted without a survey weight: the "CR1" sandwich, which is
    Stata's vce(cluster) and R's sandwich::vcovCL(type = "HC1"). k is the
    number of coefficients the model estimates. Returns the covariance and
    the number of clusters."""
    groups, where = np.unique(cluster, return_inverse=True)
    g = len(groups)
    if g < 2:
        raise Problem("Clustered standard errors need at least two clusters among the cases used.")
    if n - k < 1:
        raise Problem("There are more things in the model than cases to estimate them from.")
    totals = np.zeros((g, scores.shape[1]))
    np.add.at(totals, where, scores)
    return g / (g - 1) * (n - 1) / (n - k) * (bread @ (totals.T @ totals) @ bread), g


def absorb(columns: np.ndarray, groups: list[np.ndarray], w: np.ndarray | None = None, count: bool = True) -> tuple[np.ndarray, int | None]:
    """Take a set of fixed effects out of each column: what is left of it
    once every group's own level is removed (the "within" transformation).
    Regressing what is left of y on what is left of X gives the same
    coefficients and residuals as a model with a dummy for every group, by
    the Frisch-Waugh-Lovell theorem, without building the dummies.

    groups: one array of whole-number codes for each fixed effect.
    Returns the columns and the number of parameters the fixed effects use
    up beyond a single intercept (None when count is False: a model fitted
    by repeated steps counts them once, not at every step)."""
    out = np.array(columns, dtype="float64", copy=True)
    ww = np.ones(len(out)) if w is None else np.asarray(w, dtype="float64")
    sums = [np.bincount(g, weights=ww) for g in groups]

    def sweep(m, g, total):
        means = np.column_stack([np.bincount(g, weights=ww * m[:, j], minlength=len(total)) for j in range(m.shape[1])]) / total[:, None]
        return m - means[g]

    if len(groups) == 1:
        out = sweep(out, groups[0], sums[0])
    else:
        scale = np.maximum(np.abs(out).max(axis=0), 1e-300)
        for _ in range(2000):                       # alternating projections, to convergence
            before = out
            for g, total in zip(groups, sums):
                out = sweep(out, g, total)
            if np.max(np.abs(out - before) / scale) < 1e-12:
                break
        else:
            raise Problem("The fixed effects could not be taken out: their groups overlap too closely. Use fewer of them.")
    if not count:
        return out, None
    # Parameters used: the rank of all the dummies together, less the one intercept.
    if len(groups) == 1:
        return out, len(sums[0]) - 1
    sizes = [len(t) for t in sums]
    if sum(sizes) > 4000:
        raise Problem(f"Together the fixed effects have {sum(sizes):,} groups, which is more than can be handled here with more than one fixed effect.")
    starts = np.cumsum([0] + sizes)
    cross = np.zeros((starts[-1], starts[-1]))
    for a, ga in enumerate(groups):
        for b, gb in enumerate(groups):
            block = np.zeros((sizes[a], sizes[b]))
            np.add.at(block, (ga, gb), 1.0)
            cross[starts[a]:starts[a + 1], starts[b]:starts[b + 1]] = block
    return out, int(np.linalg.matrix_rank(cross)) - 1


def fit_linear(y: np.ndarray, X: np.ndarray, w=None, *, cluster: np.ndarray | None = None, absorbed: list[np.ndarray] | None = None, names: list[str] | None = None,
               robust: bool = False) -> Fit:
    """Least squares with the three things a plain fit_ols lacks.

    cluster   (no survey weight) codes of the clusters for CR1 standard
              errors; tests then use clusters - 1 degrees of freedom.
    robust    (no weight, cluster or fixed effects) HC3 standard errors, for
              errors whose spread is uneven: each squared residual is divided
              by (1 - its leverage) squared (R: sandwich::vcovHC(type =
              "HC3"); Stata: vce(hc3)). Tests keep the residual degrees of
              freedom.
    absorbed  fixed effects: X then comes WITHOUT its intercept column, and
              the fit is that of lm(y ~ X + factor(g)), for the columns of X.

    With a survey weight the standard errors follow the design the weights
    carry, as in fit_ols, so a model's own cluster arrives that way (Ctx.w).
    The design's degrees of freedom are reduced by the listed terms only,
    not by the absorbed intercepts: R's svyglm would also take one off for
    every group, which leaves none at all when the groups are the clusters."""
    y = np.asarray(y, dtype="float64")
    n = len(y)
    if absorbed is None and cluster is None and not robust:
        return fit_ols(y, X, w)
    design = survey.design_of(w) if w is not None else None
    wv = None if w is None else np.asarray(w, dtype="float64")
    ww = np.ones(n) if wv is None else wv
    ybar = float(np.sum(ww * y) / np.sum(ww))
    sst = float(np.sum(ww * (y - ybar) ** 2))
    used = 0
    if absorbed is not None:
        both, used = absorb(np.column_stack([y, X]), absorbed, wv)
        yt, Xt = both[:, 0], both[:, 1:]
        flat = [j for j in range(Xt.shape[1]) if np.sum(ww * Xt[:, j] ** 2) <= 1e-18 * max(np.sum(ww * X[:, j] ** 2), 1e-300)]
        if flat:
            raise Problem(f"{(names or [f'Predictor {j + 1}' for j in range(X.shape[1])])[flat[0]]} does not vary within the fixed-effect groups, so its effect cannot be told apart from theirs. Take it out, or drop the fixed effect.")
        if np.linalg.matrix_rank(Xt) < Xt.shape[1]:
            raise Problem("Once the fixed effects are taken out, some predictors repeat one another exactly. Take one out.")
    else:
        yt, Xt = y, X
    p = Xt.shape[1]
    k = p + used + (1 if absorbed is not None else 0)       # every coefficient the model estimates
    bread = np.linalg.inv(Xt.T @ (ww[:, None] * Xt))
    beta = bread @ Xt.T @ (ww * yt)
    resid = yt - Xt @ beta
    sse = float(np.sum(ww * resid ** 2))
    if n - k < 1:
        raise Problem("There are more things in the model than cases to estimate them from.")
    sigma2 = sse / np.sum(ww) * n / (n - k)
    scores = Xt * (ww * resid)[:, None]
    if wv is not None:
        shown = p if absorbed is None else p + 1            # as a model with one intercept and these predictors
        df_resid = model_df(w, shown)
        cov = bread @ (design.total_cov(scores) if design is not None else n / (n - 1) * (scores.T @ scores)) @ bread
    elif cluster is not None:
        cov, g = cluster_cov(bread, scores, cluster, n, k)
        df_resid = g - 1
    elif robust and absorbed is None:
        lever = np.einsum("ij,jk,ik->i", Xt, bread, Xt)
        if np.any(lever > 1 - 1e-9):
            raise Problem("One case has the whole say over a coefficient (a category with a single case, perhaps), so robust standard errors cannot be worked out. "
                          "Take that predictor out, or untick the robust standard errors.")
        pushed = resid / (1 - lever)
        cov, df_resid = bread @ (Xt.T @ (Xt * (pushed ** 2)[:, None])) @ bread, n - k
    else:
        cov, df_resid = sigma2 * bread, n - k
    fit = Fit(beta, cov, df_resid, resid, y - resid, sse, sst, n, wv is not None, sigma2, bread)
    fit.within = float(np.sum(ww * yt ** 2)) if absorbed is not None else None      # what the predictors had to explain
    fit.k = k
    return fit


def model_df(w, p: int) -> float:
    """The degrees of freedom a weighted model's tests use: the design's,
    less the model's terms bar one (survey::svyglm). For independently
    sampled cases that is n - p."""
    df = survey.design_df(w) - p + 1
    if df < 1:
        raise Problem("The sample has too few clusters to test a model with this many terms. Take some predictors out.")
    return df


def emm(design: Design, fit: Fit, df: pd.DataFrame, over: list[str], w: np.ndarray | None = None) -> list[dict]:
    """Estimated marginal means for every combination of the factors in
    `over`: the model's prediction averaged evenly over the other factors'
    categories, with covariates at their means."""
    cov_means = {c: float(np.average(pd.to_numeric(df[c]).to_numpy(dtype="float64"), weights=w)) for c in design.covariates}
    others = [f for f in design.factors if f not in over]
    out = []
    for combo in itertools.product(*[design.factors[f] for f in over]):
        L = np.zeros(design.p)
        grid = list(itertools.product(*[design.factors[f] for f in others])) or [()]
        for g in grid:
            levels = dict(zip(over, combo)) | dict(zip(others, g))
            L += design.row(levels, cov_means)
        L /= len(grid)
        est, se = fit.contrast(L)
        h = stats.t.ppf(0.975, fit.df_resid) * se
        out.append({"levels": dict(zip(over, combo)), "L": L, "mean": est, "se": se, "lo": est - h, "hi": est + h})
    return out


def pairwise(fit: Fit, means: list[dict], adjust: str = "bonferroni") -> list[dict]:
    """Every pair of estimated means compared, p values adjusted."""
    pairs = list(itertools.combinations(range(len(means)), 2))
    out = []
    for i, j in pairs:
        est, se = fit.contrast(means[i]["L"] - means[j]["L"])
        t = est / se if se > 0 else float("nan")
        p = float(2 * stats.t.sf(abs(t), fit.df_resid))
        if adjust == "bonferroni":
            p = min(1.0, p * len(pairs))
        h = stats.t.ppf(1 - (0.05 / (len(pairs) if adjust == "bonferroni" else 1)) / 2, fit.df_resid) * se
        out.append({"i": i, "j": j, "diff": est, "se": se, "t": t, "p": p, "lo": est - h, "hi": est + h})
    return out


def holm(ps: list[float]) -> list[float]:
    order = np.argsort(ps)
    m = len(ps)
    out = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, ps[idx] * (m - rank)))
        out[idx] = running
    return out


# ---------------------------------------------------------------- generalised linear models

FAMILIES = {
    "gaussian": ("Normal, identity link", "linear"),
    "logit": ("Binomial, logit link", "logistic"),
    "probit": ("Binomial, probit link", "probit"),
    "poisson": ("Poisson, log link", "counts"),
    "negbin": ("Negative binomial, log link", "counts that vary more than Poisson allows"),
    "gamma": ("Gamma, log link", "positive, right-skewed amounts"),
}


def _family(name: str):
    import statsmodels.api as sm

    L = sm.families.links
    return {"gaussian": lambda: sm.families.Gaussian(), "logit": lambda: sm.families.Binomial(), "probit": lambda: sm.families.Binomial(L.Probit()),
            "poisson": lambda: sm.families.Poisson(), "gamma": lambda: sm.families.Gamma(L.Log())}[name]()


@dataclass
class GlmFit:
    beta: np.ndarray
    cov: np.ndarray
    n: int
    df_resid: float
    mu: np.ndarray
    family: str
    weighted: bool
    llf: float = float("nan")
    llnull: float = float("nan")
    deviance: float = float("nan")
    null_deviance: float = float("nan")
    aic: float = float("nan")
    bic: float = float("nan")
    scale: float = 1.0
    alpha: float | None = None          # negative binomial dispersion
    alpha_se: float | None = None
    converged: bool = True
    bread: np.ndarray | None = None     # the inverse of the information: the covariance when cases are independent and unweighted

    @property
    def se(self):
        return np.sqrt(np.diag(self.cov))

    @property
    def uses_t(self) -> bool:
        return self.weighted or self.family in ("gaussian", "gamma")

    def test(self, j: int) -> tuple[float, float]:
        """The coefficient over its standard error and its p value: z, or t
        when a weight is on or the model estimates its own spread (the
        normal and gamma ones), as R's glm and svyglm do."""
        z = self.beta[j] / self.se[j]
        p = 2 * stats.t.sf(abs(z), self.df_resid) if self.uses_t else 2 * stats.norm.sf(abs(z))
        return float(z), float(p)

    def ci(self, j: int, level: float = 0.95) -> tuple[float, float]:
        q = stats.t.ppf(0.5 + level / 2, self.df_resid) if self.uses_t else stats.norm.ppf(0.5 + level / 2)
        return float(self.beta[j] - q * self.se[j]), float(self.beta[j] + q * self.se[j])

    def wald(self, cols: list[int]) -> tuple[float, int, float]:
        """All the named coefficients zero: (statistic, df, p). A chi-square,
        or an F when a weight is on or the model is the normal one."""
        b = self.beta[cols]
        chi = float(b @ np.linalg.solve(self.cov[np.ix_(cols, cols)], b))
        q = len(cols)
        if self.uses_t:
            return chi / q, q, float(stats.f.sf(chi / q, q, self.df_resid))
        return chi, q, float(stats.chi2.sf(chi, q))


SEPARATED = "The predictors separate the outcome perfectly, or nearly so, and the model has no finite answer. Take a predictor out, or combine small groups."
NOUGHT = "The model has no finite answer: the cases in some group, or at one end of a predictor, all have a count of nought. Take a predictor out, or combine small groups."
UNSETTLED = "The model did not settle on an answer with these fixed effects. Take a predictor out, or use a fixed effect with fewer groups."


def reach(X: np.ndarray) -> np.ndarray:
    """How far each column goes, in its own unit: from one value to the
    other when it has two, as a dummy has, and otherwise two standard
    deviations. A coefficient times this means the same whatever unit the
    predictor is in. It is 0 for the intercept."""
    low, high = X.min(axis=0), X.max(axis=0)
    two = np.array([np.all((x == a) | (x == b)) for x, a, b in zip(X.T, low, high)], dtype=bool)
    return np.where(two, high - low, 2 * X.std(axis=0))


def runs_off(y: np.ndarray, X: np.ndarray, counts: bool) -> bool:
    """Whether some combination of the predictors has no finite coefficient,
    found exactly, by a linear programme (Konis 2007; R: detectseparation).
    For a yes or no it is one that never points away from the answer and
    somewhere points to it. For counts it is one that does not change
    wherever something was counted, and is never above that elsewhere."""
    from scipy.linalg import null_space
    from scipy.optimize import linprog
    E = evened(X)[0]
    if counts:
        free = null_space(np.linalg.qr(E[y > 0], mode="r"), rcond=1e-9)          # the same as of E itself, whose own takes a square of all the cases
        S = -E[y == 0] @ free
    else:
        S = np.where(y > 0, 1.0, -1.0)[:, None] * E
    S = np.unique(S, axis=0)
    if not S.size:
        return False
    found = linprog(-S.mean(axis=0), A_ub=-S, b_ub=np.zeros(len(S)), bounds=[(-1, 1)] * S.shape[1], method="highs")
    return found.x is None or float(np.max(S @ found.x)) > 1e-5


def check_settled(beta: np.ndarray, bread: np.ndarray, X: np.ndarray, words: str = SEPARATED, y: np.ndarray | None = None) -> None:
    """Refuse a fit whose coefficients were still running off when it
    stopped, as they do when the predictors separate the outcome. bread: the
    model's own covariance, as a robust one can be small there. One that runs
    off is outrun by its standard error, so that is what is looked at, on the
    log of the odds or of the rate across a predictor's reach. A large
    coefficient alone is no sign: two predictors that nearly repeat one
    another can each have one. With the outcome (y), a doubtful fit is
    settled for certain by runs_off."""
    with np.errstate(invalid="ignore"):
        se = np.sqrt(np.diag(bread))
        far, sure = np.max(np.abs(beta) * reach(X)), np.max(se * reach(X)) <= 100
    if not (np.isfinite(far) and np.all(np.isfinite(se))):
        raise Problem(words)
    if y is None or X.size > 2_000_000:
        settled = sure
    else:
        settled = sure and far <= 30 or not runs_off(y, X, words == NOUGHT)
    if not settled:
        raise Problem(words)


def _fit_glm_absorbed(y: np.ndarray, X: np.ndarray, family: str, w, offset, groups: list[np.ndarray], cluster, names) -> GlmFit:
    """A generalised linear model with fixed effects and no dummy for any
    group. The fit is a run of weighted least squares, and each one gives
    the same coefficients once every group's own level has been swept out
    of the working outcome and the predictors (Frisch-Waugh-Lovell again;
    it is how R's fixest::feglm and Stata's ppmlhdfe work). So the answer is
    that of glm(y ~ X + factor(g)) for the columns of X, and a model of
    several survey waves pooled, with a fixed effect for each country, needs no
    more room than its handful of predictors.

    X comes WITHOUT its intercept column. The standard errors are the ones
    fit_glm gives: the model's own, CR1 with a cluster, the design's with a
    survey weight. Each is worked out from the swept predictors, which gives
    the listed coefficients' part of the full model's covariance exactly."""
    fam = _family(family)
    n, p = X.shape
    prior = np.ones(n) if w is None else np.asarray(w, dtype="float64")
    off = 0.0 if offset is None else np.asarray(offset, dtype="float64")
    used = absorb(np.zeros((n, 1)), groups)[1]
    k = p + used + 1                                    # every coefficient the model estimates
    if n - k < 1:
        raise Problem("There are more things in the model than cases to estimate them from.")

    def step(eta, mu):
        """One weighted least squares: the swept predictors, their weights, and where it puts the linear predictor."""
        dmu = fam.link.inverse_deriv(eta)
        W = prior * dmu ** 2 / fam.variance(mu)
        z = eta - off + (y - mu) / dmu
        both = absorb(np.column_stack([z, X]), groups, W, count=False)[0]
        zt, Xt = both[:, 0], both[:, 1:]
        A = Xt.T @ (W[:, None] * Xt)
        return Xt, W, A, z, zt

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        mu = fam.starting_mu(y)
        eta = fam.predict(mu)
        dev = float(fam.deviance(y, mu, freq_weights=prior))
        beta, converged = np.zeros(p), False
        for turn in range(100):
            Xt, W, A, z, zt = step(eta, mu)
            if turn == 0:
                flat = [j for j in range(p) if np.sum(W * Xt[:, j] ** 2) <= 1e-18 * max(np.sum(W * X[:, j] ** 2), 1e-300)]
                if flat:
                    raise Problem(f"{(names or [f'Predictor {j + 1}' for j in range(p)])[flat[0]]} does not vary within the fixed-effect groups, so its effect cannot be told apart from theirs. Take it out, or drop the fixed effect.")
                if np.linalg.matrix_rank(Xt) < p:
                    raise Problem("Once the fixed effects are taken out, some predictors repeat one another exactly. Take one out.")
            try:
                new = np.linalg.solve(A, Xt.T @ (W * zt))
            except np.linalg.LinAlgError:
                raise Problem(SEPARATED if family in ("logit", "probit") else UNSETTLED)
            target = z - (zt - Xt @ new) + off
            # A step that makes the fit worse is halved until it does not.
            for half in range(12):
                eta_new = eta + (target - eta) / 2 ** half
                mu_new = fam.fitted(eta_new)
                dev_new = float(fam.deviance(y, mu_new, freq_weights=prior))
                if np.isfinite(dev_new) and (turn == 0 or dev_new <= dev * (1 + 1e-10) + 1e-10):
                    break
            else:
                raise Problem(SEPARATED if family in ("logit", "probit") else UNSETTLED)
            beta = new if half == 0 else beta + (new - beta) / 2 ** half
            settled = abs(dev_new - dev) <= 1e-12 * (abs(dev_new) + 0.1)
            eta, mu, dev = eta_new, mu_new, dev_new
            if settled and turn > 0:
                converged = True
                break
        if family in ("logit", "probit") and (not converged or not np.all(np.isfinite(beta)) or np.allclose(mu, y, atol=1e-10)):
            raise Problem(SEPARATED)
        if not converged or not np.all(np.isfinite(beta)):
            raise Problem(UNSETTLED)
        Xt, W, A, z, zt = step(eta, mu)
        beta = np.linalg.solve(A, Xt.T @ (W * zt))
        dmu, var = fam.link.inverse_deriv(eta), fam.variance(mu)
    bread = np.linalg.inv(A)
    if family in ("logit", "probit", "poisson"):
        check_settled(beta, bread * float(np.mean(prior)), X, NOUGHT if family == "poisson" else SEPARATED)
    scores = Xt * (prior * (y - mu) * dmu / var)[:, None]
    if w is not None:
        design, df_resid = survey.design_of(w), model_df(w, p + 1)          # as a model with one intercept and these predictors
        cov = bread @ (design.total_cov(scores) if design is not None else n / (n - 1) * (scores.T @ scores)) @ bread
        return GlmFit(beta, cov, n, df_resid, mu, family, True, bread=bread)
    scale = 1.0
    if family == "gaussian":
        scale = float(np.sum((y - mu) ** 2) / (n - k))
    elif family == "gamma":
        scale = float(np.sum((y - mu) ** 2 / var) / (n - k))
    cov, df_resid = scale * bread, n - k
    if cluster is not None:
        cov, g = cluster_cov(bread, scores, cluster, n, k)
        df_resid = g - 1
    return GlmFit(beta, cov, n, df_resid, mu, family, False, deviance=dev, scale=scale, bread=bread)


def evened(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """X with each column but the intercept centred and given a spread of 1,
    and the matrix that turns its coefficients back into X's own. A general
    optimiser stops short, or fails, when one predictor runs to tens of
    thousands (an income) and another from 0 to 1."""
    spread = X.std(axis=0)
    flat = np.flatnonzero(spread == 0)
    back = np.diag(1 / np.where(spread > 0, spread, 1.0))
    if not len(flat):
        return X @ back, back
    back[flat[0]] -= np.where(spread > 0, X.mean(axis=0) / np.where(spread > 0, spread, 1.0), 0.0) / X[0, flat[0]]
    return X @ back, back


def fit_glm(y: np.ndarray, X: np.ndarray, family: str, w: np.ndarray | None = None, offset: np.ndarray | None = None, *,
            cluster: np.ndarray | None = None, listed: int | None = None, absorbed: list[np.ndarray] | None = None, names: list[str] | None = None) -> GlmFit:
    """A generalised linear model by maximum likelihood. With a survey
    weight: the weighted estimates with the linearisation covariance
    (survey::svyglm), following the design the weights carry.

    cluster   (no survey weight) codes of the clusters for CR1 standard errors.
    listed    how many of the columns count against a design's degrees of
              freedom: all of them, unless some are fixed effects (fit_linear
              says why those are left out of the count).
    absorbed  fixed effects, one array of codes each: X then comes WITHOUT
              its intercept column and holds no dummy for them
              (_fit_glm_absorbed). Not for the negative binomial model, whose
              spread is fitted along with its coefficients."""
    import statsmodels.api as sm
    import warnings
    from statsmodels.tools.sm_exceptions import ConvergenceWarning, PerfectSeparationError, PerfectSeparationWarning

    y = np.asarray(y, dtype="float64")
    if absorbed is not None:
        if family == "negbin":
            raise ValueError("the negative binomial model takes its fixed effects as dummies")
        return _fit_glm_absorbed(y, np.asarray(X, dtype="float64"), family, w, offset, absorbed, cluster, names)
    n, p = X.shape
    if family == "negbin":
        if cluster is not None:
            raise Problem("The negative binomial model here does not take a cluster. Use the Poisson model with the cluster: its clustered standard errors already allow for counts that vary more than Poisson expects.")
        steady = fit_glm(y, X, "poisson", offset=offset)                 # refuses what has no finite answer
        even = lambda mu: float(np.sum((y - mu) ** 2 - y)) <= 0         # counts that vary no more than Poisson expects: the likelihood is highest with no spread at all
        if even(steady.mu):
            flat = even(np.asarray(sm.GLM(y, np.ones((n, 1)), family=sm.families.Poisson(), offset=offset).fit().fittedvalues))
            null = steady.llnull if flat else float(sm.NegativeBinomial(y, np.ones((n, 1)), offset=offset).fit(method="bfgs", maxiter=500, disp=False).llf)
            return replace(steady, family=family, llnull=null, aic=steady.aic + 2, bic=math.log(n) * (p + 1) - 2 * steady.llf, alpha=0.0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            Z, back = evened(X)
            start = sm.GLM(y, Z, family=sm.families.Poisson(), offset=offset).fit()
            model = sm.NegativeBinomial(y, Z, offset=offset)
            r = model.fit(start_params=np.append(start.params, 0.1), method="bfgs", maxiter=500, disp=False)
            r = model.fit(start_params=r.params, method="newton", maxiter=100, disp=False)
        beta = back @ np.asarray(r.params[:p])
        cov = back @ np.asarray(r.cov_params())[:p, :p] @ back.T
        check_settled(beta, cov, X, NOUGHT, y)
        eta = X @ beta + (offset if offset is not None else 0.0)
        null = sm.NegativeBinomial(y, np.ones((n, 1)), offset=offset).fit(method="bfgs", maxiter=500, disp=False)
        return GlmFit(beta, cov, n, n - p, np.exp(eta), family, False, llf=float(r.llf), llnull=float(null.llf), aic=float(r.aic), bic=float(r.bic),
                      alpha=float(r.params[p]), alpha_se=float(r.bse[p]), converged=bool(r.mle_retvals.get("converged", True)))
    fam = _family(family)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", PerfectSeparationWarning)
            warnings.simplefilter("ignore", ConvergenceWarning)
            warnings.simplefilter("ignore", RuntimeWarning)
            r = sm.GLM(y, X, family=fam, freq_weights=None if w is None else np.asarray(w, dtype="float64"), offset=offset).fit(maxiter=100, atol=1e-10, rtol=1e-12)            # one step past where the deviance settles, for the standard errors come from the step before
    except (PerfectSeparationError, PerfectSeparationWarning):
        raise Problem("The predictors separate the outcome perfectly: some combination of them picks out one outcome every time, so the model has no finite answer. Take a predictor out, or combine small groups.")
    beta = np.asarray(r.params)
    mu = np.asarray(r.fittedvalues)
    if family in ("logit", "probit", "poisson"):
        check_settled(beta, np.asarray(r.cov_params()) * (1.0 if w is None else float(np.mean(w))), X, NOUGHT if family == "poisson" else SEPARATED, y)
    if w is None:
        scale = float(r.scale)
        if family == "gaussian":
            scale = float(np.sum((y - mu) ** 2) / (n - p))
        cov = np.asarray(r.cov_params()) if family != "gaussian" else scale * np.linalg.inv(X.T @ X)
        df_resid = n - p
        if cluster is not None:
            eta = X @ beta + (offset if offset is not None else 0.0)
            dmu = fam.link.inverse_deriv(eta)
            var = fam.variance(mu)
            cov, g = cluster_cov(np.linalg.inv(X.T @ ((dmu ** 2 / var)[:, None] * X)), X * ((y - mu) * dmu / var)[:, None], cluster, n, p)
            df_resid = g - 1
        return GlmFit(beta, cov, n, df_resid, mu, family, False, llf=float(r.llf), llnull=float(r.llnull), deviance=float(r.deviance), null_deviance=float(r.null_deviance),
                      aic=float(r.aic), bic=float(r.bic_llf), scale=scale, converged=bool(r.converged))
    design, df_resid = survey.design_of(w), model_df(w, p if listed is None else listed)
    w = np.asarray(w, dtype="float64")
    eta = X @ beta + (offset if offset is not None else 0.0)
    dmu = fam.link.inverse_deriv(eta)
    var = fam.variance(mu)
    A_inv = np.linalg.inv(X.T @ ((w * dmu ** 2 / var)[:, None] * X))
    scores = X * (w * (y - mu) * dmu / var)[:, None]
    cov = A_inv @ (design.total_cov(scores) if design is not None else n / (n - 1) * (scores.T @ scores)) @ A_inv
    return GlmFit(beta, cov, n, df_resid, mu, family, True, converged=bool(r.converged))


# ---------------------------------------------------------------- outcomes with several categories

NO_ANSWER = "The model did not settle on an answer: a category is too small, or the predictors pick one out perfectly. Combine small categories or take a predictor out."


def _climb(theta: np.ndarray, value, parts, unit: float = 1.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Newton's method up a log likelihood that has one peak. value(theta)
    is the log likelihood (-inf where theta is not allowed); parts(theta)
    gives each case's score (already times its weight) and the information.
    unit is the average weight, so that the stopping rule means the same
    whatever the weights add up to. Returns the estimate, and the scores and
    the information there.

    When the predictors pick a category out perfectly the likelihood has no
    peak: it flattens as the coefficients run off. That shows as a direction
    left with almost none of the information the data held before any
    predictor was used, and is refused."""
    from scipy.linalg import eigh

    ll = value(theta)
    start = parts(theta)[1]
    for _ in range(200):
        scores, info = parts(theta)
        gradient = scores.sum(axis=0)
        try:
            step = np.linalg.solve(info, gradient)
        except np.linalg.LinAlgError:
            raise Problem(NO_ANSWER)
        if not np.all(np.isfinite(step)):
            raise Problem(NO_ANSWER)
        size = 1.0
        while size > 1e-10:
            trial = theta + size * step
            new = value(trial)
            if np.isfinite(new) and new >= ll - 1e-12 * abs(ll):
                break
            size /= 2
        else:
            raise Problem(NO_ANSWER)
        theta, gain, ll = trial, float(gradient @ step), new
        if size == 1.0 and gain < 1e-10 * unit:   # the Newton decrement: how much higher the peak can still be
            scores, info = parts(theta)
            try:
                least = float(eigh(info, start, eigvals_only=True)[0])
            except (np.linalg.LinAlgError, ValueError):
                raise Problem(NO_ANSWER)
            if not least > 1e-8:
                raise Problem(NO_ANSWER)
            return theta, scores, info
    raise Problem(NO_ANSWER)


def _sandwich(theta, scores, info, n, w, listed: int, family: str, prob: np.ndarray, llf: float) -> GlmFit:
    """The fit of a several-category model: the model's own covariance
    without a weight, the design-based sandwich with one."""
    try:
        bread = np.linalg.inv(info)
    except np.linalg.LinAlgError:
        raise Problem(NO_ANSWER)
    if w is None:
        return GlmFit(theta, bread, n, n - len(theta), prob, family, False, llf=llf, bread=bread)
    df_resid = model_df(w, listed)
    cov = bread @ survey.total_cov(scores, w) @ bread
    return GlmFit(theta, cov, n, df_resid, prob, family, True, llf=llf, bread=bread)


def fit_multinomial(codes: np.ndarray, X: np.ndarray, w=None) -> GlmFit:
    """Multinomial logistic regression by maximum likelihood: each category
    1, 2, ... against category 0. X has the intercept. The coefficients come
    back in one row, category by category: all of X's columns for category
    1, then for category 2, and so on.

    With a survey weight: the weighted estimates and the linearisation
    covariance, following the design the weights carry. R gives the same
    with svyVGAM::svy_vglm(family = multinomial). Its tests use the design's
    degrees of freedom less the predictors' columns, the rule svyglm has for
    a two-category outcome, so the two agree where they meet."""
    codes = np.asarray(codes)
    n, p = X.shape
    m = int(codes.max())
    Y = np.zeros((n, m))
    for k in range(m):
        Y[codes == k + 1, k] = 1.0
    ww = np.ones(n) if w is None else np.asarray(w, dtype="float64")

    def chances(theta):
        eta = X @ theta.reshape(m, p).T
        top = np.maximum(eta.max(axis=1), 0.0)
        log_all = top + np.log(np.exp(-top) + np.exp(eta - top[:, None]).sum(axis=1))
        return eta, log_all

    def value(theta):
        eta, log_all = chances(theta)
        return float(np.sum(ww * ((Y * eta).sum(axis=1) - log_all)))

    def parts(theta):
        eta, log_all = chances(theta)
        P = np.exp(eta - log_all[:, None])
        R = ww[:, None] * (Y - P)
        scores = np.hstack([X * R[:, [k]] for k in range(m)])
        info = np.zeros((m * p, m * p))
        for k in range(m):
            for l in range(k, m):
                block = X.T @ ((ww * P[:, k] * ((k == l) - P[:, l]))[:, None] * X)
                info[k * p:(k + 1) * p, l * p:(l + 1) * p] = block
                info[l * p:(l + 1) * p, k * p:(k + 1) * p] = block
        return scores, info

    theta, scores, info = _climb(np.zeros(m * p), value, parts, float(ww.mean()))
    eta, log_all = chances(theta)
    prob = np.column_stack([np.exp(-log_all), np.exp(eta - log_all[:, None])])
    return _sandwich(theta, scores, info, n, w, p, "multinomial", prob, value(theta))


def fit_ordinal(codes: np.ndarray, X: np.ndarray, link: str = "logit", w=None) -> GlmFit:
    """The proportional odds model (or its probit form) by maximum
    likelihood. codes run 0, 1, ... from the lowest category; X has no
    intercept. The parameters come back as X's coefficients, then the
    thresholds between the categories, lowest first.

    With a survey weight: the weighted estimates and the linearisation
    covariance, following the design the weights carry (survey::svyolr),
    tested with the design's degrees of freedom less X's columns."""
    from scipy.special import expit, ndtr, ndtri

    codes = np.asarray(codes)
    n, q = X.shape
    K = int(codes.max()) + 1
    ww = np.ones(n) if w is None else np.asarray(w, dtype="float64")
    if link == "logit":
        F = expit
        f = lambda z: expit(z) * expit(-z)                              # noqa: E731
        f1 = lambda z: expit(z) * expit(-z) * (expit(-z) - expit(z))    # noqa: E731
        back = lambda s: np.log(s / (1 - s))                            # noqa: E731
    else:
        F = ndtr
        f = stats.norm.pdf
        f1 = lambda z: -z * stats.norm.pdf(z)                           # noqa: E731
        back = ndtri
    above, below = codes < K - 1, codes > 0             # has a threshold above it, below it
    up, down = np.minimum(codes, K - 2), np.maximum(codes - 1, 0)
    rows = np.arange(n)

    def bounds(theta):
        eta = X @ theta[:q]
        zeta = theta[q:]
        return np.where(above, zeta[up] - eta, 0.0), np.where(below, zeta[down] - eta, 0.0)

    def chance(a, b):
        """The chance of a case's own category: F(a) - F(b), taken from
        whichever tail keeps its digits."""
        far = below & (b > 0)
        hi = np.where(above, np.where(far, F(-a), F(a)), np.where(far, 0.0, 1.0))
        lo = np.where(below, np.where(far, F(-b), F(b)), 0.0)
        return np.where(far, lo - hi, hi - lo)

    def value(theta):
        if np.any(np.diff(theta[q:]) <= 0):
            return -np.inf
        pr = chance(*bounds(theta))
        return float(np.sum(ww * np.log(pr))) if np.all(pr > 0) else -np.inf

    def parts(theta):
        a, b = bounds(theta)
        pr = chance(a, b)
        fa, fb = np.where(above, f(a), 0.0), np.where(below, f(b), 0.0)
        ca, cb = np.where(above, f1(a), 0.0), np.where(below, f1(b), 0.0)
        DA, DB = np.hstack([-X, np.zeros((n, K - 1))]), np.hstack([-X, np.zeros((n, K - 1))])
        DA[rows[above], q + up[above]] = 1.0
        DB[rows[below], q + down[below]] = 1.0
        G = (fa[:, None] * DA - fb[:, None] * DB) / pr[:, None]
        info = (G * ww[:, None]).T @ G - DA.T @ ((ww * ca / pr)[:, None] * DA) + DB.T @ ((ww * cb / pr)[:, None] * DB)
        return ww[:, None] * G, info

    share = np.cumsum(np.bincount(codes, weights=ww, minlength=K))[:-1] / ww.sum()
    theta, scores, info = _climb(np.r_[np.zeros(q), back(np.clip(share, 1e-6, 1 - 1e-6))], value, parts, float(ww.mean()))
    eta = X @ theta[:q]
    cum = np.column_stack([np.zeros(n)] + [F(theta[q + k] - eta) for k in range(K - 1)] + [np.ones(n)])
    return _sandwich(theta, scores, info, n, w, q + 1, "ordinal", np.diff(cum, axis=1), value(theta))


def vif(X: np.ndarray, has_intercept: bool = True) -> np.ndarray:
    """Variance inflation factor of each column (not the intercept)."""
    Z = X[:, 1:] if has_intercept else X
    if Z.shape[1] < 2:
        return np.ones(Z.shape[1])
    c = np.corrcoef(Z, rowvar=False)
    return np.diag(np.linalg.inv(c))


def auc(y: np.ndarray, score: np.ndarray, w: np.ndarray | None = None) -> float:
    """The area under the ROC curve (the chance that a random case with the
    outcome scores above a random case without it)."""
    y = np.asarray(y).astype(bool)
    ranks = stats.rankdata(score)
    n1, n0 = int(y.sum()), int((~y).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    return float((ranks[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def roc_points(y: np.ndarray, score: np.ndarray, limit: int = 200) -> list[list[float]]:
    """(1 - specificity, sensitivity) pairs, thinned to at most `limit`."""
    y = np.asarray(y).astype(bool)
    order = np.argsort(-score, kind="stable")
    ys, ss = y[order], np.asarray(score)[order]
    tp, fp = np.cumsum(ys), np.cumsum(~ys)
    last = np.r_[np.nonzero(np.diff(ss))[0], len(ss) - 1]
    tpr, fpr = np.r_[0.0, tp[last] / max(1, ys.sum())], np.r_[0.0, fp[last] / max(1, (~ys).sum())]
    if len(tpr) > limit:
        keep = np.unique(np.r_[np.linspace(0, len(tpr) - 1, limit).round().astype(int), len(tpr) - 1])
        tpr, fpr = tpr[keep], fpr[keep]
    return [[float(a), float(b)] for a, b in zip(fpr, tpr)]


# ---------------------------------------------------------------- the linear mixed model

@dataclass
class MixedFit:
    beta: np.ndarray
    cov: np.ndarray         # of beta: (X' V^-1 X)^-1 at the estimated variances, as lme4 and SPSS report
    between: np.ndarray     # the covariance of the random effects
    within: float           # the residual variance
    llf: float
    freedom: Callable[[np.ndarray], np.ndarray]     # the degrees of freedom of each contrast of beta (a row each), by Satterthwaite's method


def freedom_together(f: MixedFit, M: np.ndarray) -> float:
    """The second degrees of freedom of an F test of several contrasts at
    once (Fai and Cornelius 1996): that of the F whose average is the
    average of the contrasts' own squared t's, once they are made
    independent of each other."""
    size, way = np.linalg.eigh(M @ f.cov @ M.T)
    each = f.freedom(way.T[size > 1e-12 * size[-1]] @ M)
    q = len(each)
    if q == 1:
        return float(each[0])
    over = float(np.sum(each[each > 2] / (each[each > 2] - 2)))
    return max(1.0, 2 * over / (over - q)) if over > q else 1.0


def fit_mixed(y: np.ndarray, X: np.ndarray, codes: np.ndarray, slope: np.ndarray | None = None, reml: bool = True) -> MixedFit | None:
    """A linear mixed model with a random intercept for each cluster and,
    given slope, a random effect of that predictor too (lme4::lmer).
    None when no settled answer is found.

    The clusters enter only through their sums of products, so a turn costs
    the same however many cases there are. The search is over the factor L
    of the random effects' covariance (as a share of the residual one),
    D = LL', where a variance of nought is an ordinary point and not an
    edge. A general optimiser finds the place and Newton's method then goes
    to the figures' last digits: stopping short leaves an answer that turns
    on how a processor adds up (#118)."""
    n, p = X.shape
    q = 1 if slope is None else 2
    # For the sums only, the slope is centred and measured in its own standard deviations, the predictors are made
    # orthogonal, and y is what an ordinary regression leaves of it: figures far from nought would swamp the rest.
    centre, spread = (0.0, 1.0) if slope is None else (float(slope.mean()), float(slope.std()) or 1.0)
    Z = np.ones((n, 1)) if slope is None else np.column_stack([np.ones(n), (slope - centre) / spread])
    Q, R = np.linalg.qr(X)
    plain = Q.T @ y
    e = y - Q @ plain
    more = Q.T @ e                              # once more, for the rounding of the first
    plain, e = plain + more, e - Q @ more
    size = float(np.std(e)) or 1.0
    Y = np.column_stack([Q, e / size])
    k = int(codes.max()) + 1
    B = np.stack([[np.bincount(codes, Z[:, i] * Z[:, j], k) for j in range(q)] for i in range(q)]).transpose(2, 0, 1)
    C = np.stack([[np.bincount(codes, Z[:, i] * Y[:, j], k) for j in range(p + 1)] for i in range(q)]).transpose(2, 0, 1)
    # Each cluster is split into what its own line can follow (J, c) and what is left over (rest), so that clusters
    # hundreds of times further apart than their cases cost no figures.
    sizes, axes = np.linalg.eigh(B)
    root = np.sqrt(np.where(sizes > 1e-10 * sizes[:, -1:], sizes, 0))
    J = root[:, :, None] * axes.transpose(0, 2, 1)
    F = axes * np.divide(1, root, out=np.zeros_like(root), where=root > 0)[:, None, :]
    c = F.transpose(0, 2, 1) @ C
    lines = F @ c
    left = Y - sum(Z[:, [i]] * lines[codes, i] for i in range(q))
    rest = left.T @ left
    freedom = n - p if reml else n
    low = np.tril_indices(q)

    def at(x):
        """(-2 log likelihood but for its constant, its slope in x, and what the answer is made of)."""
        L = np.zeros((q, q))
        L[low] = x
        N = np.linalg.inv(np.eye(q) + J @ (L @ L.T) @ J.transpose(0, 2, 1))
        near = N @ c
        KB, KC = J.transpose(0, 2, 1) @ N @ J, J.transpose(0, 2, 1) @ near          # Z'V^-1 Z and Z'V^-1 [X y], a cluster at a time
        S = rest + c.reshape(-1, p + 1).T @ near.reshape(-1, p + 1)
        A = S[:p, :p]
        inverse = np.linalg.inv(A)
        b = inverse @ S[:p, p]
        rss = float(S[p, p] - S[p, :p] @ b)
        if not rss > 0:
            return np.inf, np.zeros(len(x)), None
        value = -np.linalg.slogdet(N)[1].sum() + freedom * np.log(rss)
        resid = KC[:, :, p] - KC[:, :, :p] @ b
        G = KB.sum(axis=0) - freedom / rss * resid.T @ resid
        if reml:
            value += np.linalg.slogdet(A)[1]
            each = KC[:, :, :p].transpose(1, 0, 2).reshape(q, -1)
            G = G - (KC[:, :, :p] @ inverse).transpose(1, 0, 2).reshape(q, -1) @ each.T
        return float(value), ((G + G.T) @ L)[low], (L, inverse, b, rss)

    from scipy import optimize

    # The spread of the clusters' own lines against that of the cases about them is the first guess.
    free = max(n - int((root > 0).sum()) - p, 1)
    apart = np.sqrt(np.mean(lines[:, :, p] ** 2, axis=0) / max(rest[p, p] / free, 1e-300))
    best = None
    for scale in (np.clip(apart, 0.05, 1e6), np.full(q, 0.3), np.full(q, 0.03)):
        x0 = np.diag(scale)[low]
        each_scale = np.repeat(scale, np.arange(1, q + 1))
        try:
            got = optimize.minimize(lambda u: (lambda v: (v[0], v[1] * each_scale))(at(u * each_scale)), x0 / each_scale, jac=True, method="BFGS", options={"gtol": 1e-6})
        except np.linalg.LinAlgError:
            continue
        if np.isfinite(got.fun) and (best is None or got.fun < best.fun - 1e-7):
            best, found = got, got.x * each_scale
    if best is None:
        return None
    x, slopes = found, at(found)[1]
    for _ in range(30):
        h = 1e-5 * np.maximum(np.abs(x), 0.1)
        H = np.array([(at(x + e)[1] - at(x - e)[1]) / (2 * h[i]) for i, e in enumerate(np.diag(h))])
        try:
            step = np.linalg.solve((H + H.T) / 2, slopes)
        except np.linalg.LinAlgError:
            break
        new = at(x - step)
        if not np.isfinite(new[0]) or np.max(np.abs(new[1])) >= np.max(np.abs(slopes)):
            break
        x, slopes = x - step, new[1]
    L = np.zeros((q, q))
    L[low] = x
    L[np.abs(L) < 1e-5] = 0.0                   # a variance of nought, or two effects that move as one
    value, slopes, answer = at(L[low])
    if answer is None or np.max(np.abs(slopes) * np.maximum(np.abs(L[low]), 0.1)) > 1e-3:
        return None
    L, inverse, b, rss = answer
    within = rss / freedom * size ** 2
    back = np.linalg.inv(R)
    T = np.eye(q)                               # from the centred slope to the slope as it is
    if q == 2:
        T = np.array([[1.0, -centre / spread], [0.0, 1.0 / spread]])
    logs = value + freedom * (1 + np.log(2 * np.pi * size ** 2 / freedom))
    if reml:
        logs += 2 * float(np.sum(np.log(np.abs(np.diag(R)))))
    return MixedFit(back @ (plain + b * size), back @ inverse @ back.T * within, T @ L @ L.T @ T.T * within, within, -logs / 2, satterthwaite(at, L[low], freedom, back))


def satterthwaite(at, x: np.ndarray, freedom: int, back: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """The degrees of freedom of a contrast of a mixed model's coefficients
    (Satterthwaite 1946; Giesbrecht and Burns 1985): twice the square of its
    variance over the variance of that, by how sharply the likelihood falls
    away from the estimates. at, x: as fit_mixed has them, at its answer."""
    turns = len(x)

    def deviance(u):                            # of x and the log of the residual variance, which fit_mixed solves for
        value, _, (_, _, _, rss) = at(u[:turns])
        return value - freedom * np.log(rss) + freedom * u[turns] + rss * np.exp(-u[turns])

    best = np.r_[x, np.log(at(x)[2][3] / freedom)]
    h = np.r_[1e-3 * np.maximum(np.abs(x), 0.1), 1e-3]
    step = np.diag(h)
    H = np.array([[(deviance(best + a + b) - deviance(best + a - b) - deviance(best - a + b) + deviance(best - a - b)) / (4 * a.sum() * b.sum()) for b in step] for a in step])
    size, way = np.linalg.eigh((H + H.T) / 2)
    real = size > 1e-7 * size[-1]
    spread = 2 * (way[:, real] / size[real]) @ way[:, real].T
    ends = [[at(best[:turns] + s * e[:turns])[2][1] * np.exp(best[turns] + s * e[turns]) for s in (1, -1)] for e in step]
    middle = at(x)[2][1] * np.exp(best[turns])

    def of(contrasts: np.ndarray) -> np.ndarray:
        M = np.atleast_2d(contrasts) @ back
        v = np.einsum("ij,jk,ik->i", M, middle, M)
        slopes = np.array([(np.einsum("ij,jk,ik->i", M, up, M) - np.einsum("ij,jk,ik->i", M, down, M)) / (2 * s) for (up, down), s in zip(ends, h)])
        about = np.einsum("in,ij,jn->n", slopes, spread, slopes)
        return np.clip(np.divide(2 * v ** 2, about, out=np.full(len(v), float(freedom)), where=about > 0), 1.0, float(freedom))

    return of


def mixed_predicted(f: MixedFit, y: np.ndarray, X: np.ndarray, codes: np.ndarray, slope: np.ndarray | None = None) -> np.ndarray:
    """What a mixed model says of each case: the average effects, and the
    cluster's own departure from them as best it can be told (the BLUP, as
    lme4's fitted() has it): (s2 I + D Z'Z)^-1 D Z'(y - Xb) for each."""
    q, k = len(f.between), int(codes.max()) + 1
    Z = np.ones((len(y), 1)) if slope is None else np.column_stack([np.ones(len(y)), slope])
    average = X @ f.beta
    left = y - average
    B = np.stack([[np.bincount(codes, Z[:, i] * Z[:, j], k) for j in range(q)] for i in range(q)]).transpose(2, 0, 1)
    c = np.stack([np.bincount(codes, Z[:, i] * left, k) for i in range(q)]).T
    own = np.linalg.solve(f.within * np.eye(q) + f.between @ B, (c @ f.between)[:, :, None])[:, :, 0]
    return average + np.sum(Z * own[codes], axis=1)
