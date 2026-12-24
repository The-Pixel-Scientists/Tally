"""Confirmatory factor analysis: does the structure a person has in mind (these
items measure trust, those measure worry) fit the answers?

The model is the usual one: items = loadings x factors + errors, so their
covariances should be S = L P L' + E. It is fitted by maximum likelihood to
the covariance matrix, as lavaan's cfa() fits it, with each factor scaled by
its first item.

Every parameter changes S by u v' + v u' for some pair of vectors (a
loading: the item, and what the factor covaries with; an error variance: the
item and half of itself). So a model is kept as two matrices of those
vectors, U and V, one column for each parameter, and the slopes, the
information, the curvature and each case's score all come from small
products of them, never from a matrix with a row for every pair of items.

Standard errors and the test come in two kinds. Normal theory ("ml") takes
the answers to follow a bell curve. Robust ("robust") does not: the standard
errors are the sandwich, and the test is divided by how much more the
answers vary than normal ones would (lavaan's estimator = "MLR": Huber and
White's errors, Yuan and Bentler's test as Mplus gives it). Under a survey
weight only the second makes sense. The weighted likelihood is a pseudo one,
and the sandwich's middle is the covariance of the weighted scores' totals
under the sampling design (survey.py), so strata and clusters count.

Cases with gaps in their answers, and several groups that share some of
their parameters, are fitted by Joint, on the likelihood in gaps.py. The
dialog and its words are in procedures/confirm.py. Models in which one thing
leads to another are in pathways.py, fitted by what is here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize, stats

from . import gaps, ordered, survey
from .datasets import Problem

STEPS = 500
SLICE = 50_000


# ---------------------------------------------------------------- the model

@dataclass
class Shape:
    """Which parameters a model has. loads: for each factor, the numbers of
    its items; pairs: items whose errors may covary; free: whether the
    factors may covary."""
    p: int
    loads: list[list[int]]
    pairs: list[tuple[int, int]] = field(default_factory=list)
    free: bool = True

    @property
    def m(self) -> int:
        return len(self.loads)

    def links(self) -> list[tuple[int, int]]:
        return [(j, k) for j in range(self.m) for k in range(j + 1, self.m)] if self.free else []

    def fit(self, C: np.ndarray) -> "Model":
        return fit(C, self)


class Model:
    """A model's matrices at some values of its parameters, and what follows
    from them. scale "first": each factor's first loading is 1 and its
    variance is free. scale "one": the factors' variances are 1."""

    def __init__(self, shape: Shape, L, P, E, scale: str):
        self.shape, self.L, self.P, self.E, self.scale = shape, L, P, E, scale
        self.S = L @ P @ L.T + E
        LP = L @ P
        u, v, names = [], [], []
        one = np.eye(shape.p)
        for j, items in enumerate(shape.loads):
            for i in items[1:] if scale == "first" else items:
                u.append(one[i]); v.append(LP[:, j]); names.append(("load", i, j))
        for i in range(shape.p):
            u.append(one[i]); v.append(one[i] / 2); names.append(("error", i, i))
        for i, k in shape.pairs:
            u.append(one[i]); v.append(one[k]); names.append(("error", i, k))
        if scale == "first":
            for j in range(shape.m):
                u.append(L[:, j]); v.append(L[:, j] / 2); names.append(("factor", j, j))
        for j, k in shape.links():
            u.append(L[:, j]); v.append(L[:, k]); names.append(("factor", j, k))
        self.U, self.V, self.names = np.array(u).T, np.array(v).T, names
        self.at = {n: i for i, n in enumerate(names)}

    @property
    def q(self) -> int:
        return len(self.names)

    def moved(self, step: np.ndarray) -> "Model":
        L, P, E = self.L.copy(), self.P.copy(), self.E.copy()
        for (what, i, j), d in zip(self.names, step):
            if what == "load":
                L[i, j] += d
            else:
                M = E if what == "error" else P
                M[i, j] += d
                if i != j:
                    M[j, i] += d
        return Model(self.shape, L, P, E, self.scale)

    def loss(self, C) -> float:
        """Half of ln|S| + tr(C S^-1): the likelihood's part that varies."""
        try:
            half = np.linalg.cholesky(self.S)
        except np.linalg.LinAlgError:
            return math.inf
        return float(np.sum(np.log(np.diag(half))) + 0.5 * np.trace(np.linalg.solve(self.S, C)))

    def slopes(self, C) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(the loss's slope for each parameter, S^-1, S^-1 C S^-1)."""
        inv = inverse(self.S)
        W = inv @ C @ inv
        return np.einsum("ia,ij,ja->a", self.U, inv - W, self.V), inv, W

    def information(self, inv, U=None, V=None) -> np.ndarray:
        """The expected information of one case; with other vectors, that
        between them and the model's own parameters."""
        X, Y = self.U if U is None else U, self.V if V is None else V
        return (Y.T @ inv @ self.U) * (X.T @ inv @ self.V) + (Y.T @ inv @ self.V) * (X.T @ inv @ self.U)

    def curvature(self, inv, W) -> np.ndarray:
        """The observed information of one case: the loss's second slopes."""
        U, V = self.U, self.V
        UW, VW, UI, VI = U.T @ W, V.T @ W, U.T @ inv, V.T @ inv
        H = -self.information(inv) + (VW @ U) * (UI @ V) + (UW @ U) * (VI @ V) + (VW @ V) * (UI @ U) + (UW @ V) * (VI @ U)
        return self.bent(H, inv - W)

    def bent(self, H, G) -> np.ndarray:
        """A curvature with the part added that comes from the model's own
        bends: a loading's step moves the vectors the others go by."""
        GL = G @ self.L
        for a, (what, i, j) in enumerate(self.names):
            if what != "load":
                continue
            for b in range(a, self.q):
                kind, k, l = self.names[b]
                more = 0.0
                if kind == "load":
                    more = self.P[j, l] * G[i, k]
                elif kind == "factor":
                    more = GL[i, l] * (k == j) if k == l else GL[i, l] * (k == j) + GL[i, k] * (l == j)
                if more:
                    H[a, b] += more
                    if a != b:
                        H[b, a] += more
        return H

    def scores(self, Y, inv) -> np.ndarray:
        """Each case's slope of its own log-likelihood. Y: the answers less their means."""
        Z = Y @ inv
        return (Z @ self.U) * (Z @ self.V) - np.einsum("ia,ij,ja->a", self.U, inv, self.V)


def start_values(C: np.ndarray, shape: Shape, lean: int = 0) -> Model:
    """A sensible beginning on a correlation matrix: each factor's loadings
    are its items' first principal component, shrunk; with a lean, that
    component turned towards (1) or away from (-1) the second, which begins
    on one or other cluster of the items where there are two."""
    L = np.zeros((shape.p, shape.m))
    for j, items in enumerate(shape.loads):
        vals, vecs = np.linalg.eigh(C[np.ix_(items, items)])
        first = vecs[:, -1] + lean * vecs[:, -2]
        first = first / np.linalg.norm(first) * (1 if first.sum() >= 0 else -1)
        L[items, j] = 0.8 * first * math.sqrt(max(vals[-1], 1e-6))
    share = np.minimum((L ** 2).sum(axis=1), 0.8)
    big = (L ** 2).sum(axis=1)
    L *= np.sqrt(share / np.where(big > 0, big, 1.0))[:, None]
    return Model(shape, L, np.eye(shape.m), np.diag(1 - share), "one")


def fit(C: np.ndarray, shape: Shape) -> Model:
    """The maximum likelihood answer for this covariance matrix, worked out
    on the correlations and then put back in the items' own units. A factor
    whose items fall in two clusters has an answer near each, so it is worked
    out from three beginnings and the likeliest answer kept. The second and
    third are given up if they wander."""
    sd = np.sqrt(np.diag(C))
    R = C / np.outer(sd, sd)
    found = [x for x in (settle(R, start_values(R, shape, lean), 60 if lean else STEPS) for lean in (0, 1, -1)) if x]
    if not found:
        raise Problem("The model did not settle on an answer. That usually means it does not suit these items: a factor with too few or barely related items, or two factors that are really one. Try fewer factors, or fewer cross-loadings.")
    now = min(found, key=lambda x: round(x.loss(R), 9))
    g, inv, _ = now.slopes(R)
    info = now.information(inv)
    d = np.sqrt(np.diag(info))
    if np.linalg.eigvalsh(info / np.outer(d, d))[0] < 1e-9:
        raise Problem("The answers cannot tell this model's parts from one another. Give each factor at least three items of its own (two will do if it is related to another factor), or take out some cross-loadings or pairs of errors.")
    # Back to the items' units, each factor scaled by its first item.
    L = now.L * sd[:, None]
    lead = np.array([L[items[0], j] for j, items in enumerate(shape.loads)])
    first = np.array([abs(now.L[items[0], j]) for j, items in enumerate(shape.loads)])       # standardised, so units do not come into it
    if np.any(first < 1e-6):
        j = int(np.argmin(first))
        raise Problem(f"Factor {j + 1}'s first item has almost no relation to it, so the factor cannot be scaled by it. Put another item first.")
    return Model(shape, L / lead, now.P * np.outer(lead, lead), now.E * np.outer(sd, sd), "first")


def settle(R: np.ndarray, now: Model, turns: int = STEPS) -> Model | None:
    """Fisher scoring from a beginning to where no step helps; None if it
    gets nowhere."""
    loss = now.loss(R)
    settled, last = False, math.inf
    for turn in range(turns):
        g, inv, W = now.slopes(R)
        info = now.information(inv)
        if turn >= 20:                  # a slow one: the curvature itself gets there sooner, where it is the right way up
            curve = now.curvature(inv, W)
            if np.linalg.eigvalsh(curve)[0] > 0:
                info = curve
        vals = np.linalg.eigvalsh(info)
        if vals[0] < 1e-10 * vals[-1]:
            info = info + np.eye(len(g)) * (1e-6 * vals[-1])
        step = -np.linalg.solve(info, g)
        gain = -float(g @ step)
        if gain < 1e-22 or (gain < 1e-14 and gain > last / 4):      # there, or as near as the arithmetic gets
            settled = True
            break
        last = gain
        size = 1.0
        while size > 1e-8:
            new = now.moved(size * step)
            after = new.loss(R)
            if after <= loss - 1e-4 * size * gain or (after <= loss + 1e-14 * abs(loss) and gain < 1e-10):
                break
            size /= 2
        else:
            settled = gain < 1e-12
            break
        now, loss = new, after
    return now if settled else None


# ---------------------------------------------------------------- what follows from the fit

def possible(*variances: np.ndarray) -> None:
    """Stop at a fit in which a factor or an item does not vary, or by less than nothing: it has no standardised value."""
    if min(v.min() for v in variances) <= 0:
        raise Problem("The nearest this model comes to the answers gives something in it a variance below nought, which cannot be. The sample is too small for the model, or the model is wrong: too few or barely related items for a factor, or a cross-loading or path that is not there. Take something out.")


def standardised(f: Model) -> dict:
    """Every parameter with the items and the factors each given variance 1,
    and how each moves with the model's own parameters (for its standard
    error): {name: (value, slopes)}."""
    var = np.diag(f.S)
    possible(var, np.diag(f.P))
    dvar = 2 * f.U * f.V                         # how each item's variance moves
    out = {}

    def factor_var(j):
        d = np.zeros(f.q)
        d[f.at[("factor", j, j)]] = 1.0
        return f.P[j, j], d

    def one(name):
        d = np.zeros(f.q)
        if name in f.at:
            d[f.at[name]] = 1.0
        return d

    for j, items in enumerate(f.shape.loads):
        psi, dpsi = factor_var(j)
        for i in items:
            root = math.sqrt(psi / var[i])
            value = f.L[i, j] * root
            out[("load", i, j)] = (value, one(("load", i, j)) * root + value * (dpsi / (2 * psi) - dvar[i] / (2 * var[i])))
    for i in range(f.shape.p):
        out[("error", i, i)] = (f.E[i, i] / var[i], one(("error", i, i)) / var[i] - f.E[i, i] * dvar[i] / var[i] ** 2)
    for M, what, pairs in ((f.E, "error", f.shape.pairs), (f.P, "factor", f.shape.links())):
        for i, k in pairs:
            a, b = abs(M[i, i]), abs(M[k, k])
            value = M[i, k] / math.sqrt(a * b)
            out[(what, i, k)] = (value, one((what, i, k)) / math.sqrt(a * b) - value * (one((what, i, i)) / (2 * M[i, i]) + one((what, k, k)) / (2 * M[k, k])))
    return out


def compared(chi: float, scale: float, base: float, base_scale: float, df: int, df0: int, n: int, groups: int = 1) -> dict:
    """The measures of fit that come from the test, chi, and the test of no
    relations at all, base; scale and base_scale are the robust tests'
    divisors."""
    far, far0 = max(chi - scale * df, 0.0), base - base_scale * df0
    out = {"cfi": 1 - far / max(far, far0, 1e-300)}
    if df:
        out["tli"] = 1 - ((chi - scale * df) / df) / (far0 / df0)
        out |= rmsea(chi / scale, df, n / groups, scale)
    return out


def rmsea(chi: float, df: int, n: float, scale: float) -> dict:
    """RMSEA with its 90% interval and the chance of a value this high if it
    were really 0.05. scale: the robust test's divisor (1 for the plain
    one); chi is the test already divided by it. n: the cases, or with
    several groups the cases for each."""
    def ncp(share):
        if stats.chi2.cdf(chi, df) < share:
            return 0.0
        return optimize.brentq(lambda x: stats.ncx2.cdf(chi, df, x) - share if x > 0 else stats.chi2.cdf(chi, df) - share, 0.0, max(4 * chi, 100.0), xtol=1e-10)

    of = lambda x: math.sqrt(max(x, 0.0) * scale / (n * df))
    close = n * df * 0.05 ** 2 / scale
    return {"rmsea": of(chi - df), "lo": of(ncp(0.95)), "hi": of(ncp(0.05)), "close": float(stats.ncx2.sf(chi, df, close))}


@dataclass
class Fitted:
    model: Model
    n: int
    cov: np.ndarray                 # of the parameters
    chi: float                      # the plain test
    df: int
    scale: float                    # what the robust test is divided by (1: the plain test)
    base: float                     # the plain test of no relations at all
    base_scale: float
    robust: bool
    loglik: float
    C: np.ndarray
    whole: tuple | None = None      # with gaps in the answers: chi, scale, base and base_scale of the misfit had there been none
    mean: np.ndarray | None = None  # with gaps: the items' means
    info: np.ndarray | None = None  # with gaps: the information of the items' covariances, by pairs, a case
    G: np.ndarray | None = None     # with gaps: the loss's slope for the covariances, a case
    shift: float = 0.0              # added to the test once divided
    base_shift: float = 0.0
    steps: ordered.Steps | None = None      # for answers in a few steps

    @property
    def p(self) -> float | None:
        return float(stats.chi2.sf(self.test, self.df)) if self.df else None

    @property
    def test(self) -> float:
        return self.chi / self.scale + self.shift

    def measures(self) -> dict:
        p = self.model.shape.p
        df0 = p * (p - 1) // 2
        sd = np.sqrt(np.diag(self.C))
        off = (self.C - self.model.S) / np.outer(sd, sd)
        out = compared(*(self.whole or (self.chi, self.scale, self.base, self.base_scale)), self.df, df0, self.n - (1 if self.steps else 0))
        out["srmr"] = math.sqrt(np.sum(off[np.tril_indices(p)] ** 2) / (p * (p + 1) / 2))
        q = self.model.q + (0 if self.mean is None else p)
        if not self.steps:                      # least squares has no likelihood
            out |= {"aic": -2 * self.loglik + 2 * q, "bic": -2 * self.loglik + math.log(self.n) * q}
        return out


def analyse_steps(X: np.ndarray, shape: Shape, w=None) -> Fitted:
    """Fit the model to answers in a few ordered steps, by the correlations
    underneath them (ordered.py): least squares, each correlation weighted by
    how sure it is, with errors and a test from the correlations' whole
    covariance. lavaan's WLSMV: the test is scaled and shifted to have the
    mean and spread of chi-square (Asparouhov and Muthen 2010).

    The measures of fit are not taken from that test, which is far kinder
    than maximum likelihood's: the usual limits were found for the latter.
    They compare the correlations with the model's by maximum likelihood,
    less what that would come to by chance (Savalei 2021)."""
    n, p = X.shape
    weights = None
    if w is not None:
        weights = np.asarray(w) * (n / np.sum(w))
        if isinstance(w, survey.Weights):
            weights = survey.Weights(weights, w.design)
    steps = ordered.read(X, weights)
    R, noise = steps.R, steps.noise
    a, b, at = gaps.places(p)
    off = a != b
    lowest = float(np.linalg.eigvalsh(R)[0])
    near = R if lowest > 1e-6 else (R + (1e-3 - lowest) * np.eye(p)) / (1 + 1e-3 - lowest)      # a set of correlations that cannot hold together still gives a start
    now, sure = whole_variance(fit(near, shape)), 1 / np.diag(noise)
    r = (R - now.S)[a, b][off]
    loss, damp, settled = float(sure @ r ** 2), 0.0, False
    for _ in range(STEPS):
        free, D = steps_moves(now)
        J = D[off][:, free]
        g, H = J.T @ (sure * r), J.T @ (sure[:, None] * J)
        d = np.sqrt(np.diag(H))
        step = np.linalg.solve(H / np.outer(d, d) + damp * np.eye(len(d)), g / d) / d
        gain = float(step @ g)
        full = np.zeros(now.q)
        full[free] = step
        new = whole_variance(now.moved(full))
        r_new = (R - new.S)[a, b][off]
        after = float(sure @ r_new ** 2)
        if gain < 1e-20 or (gain < 1e-13 and after >= loss):
            settled = True
            break
        if after <= loss:
            now, r, loss, damp = new, r_new, after, damp / 10
        else:
            damp = max(10 * damp, 1e-4)
            if damp > 1e8:
                break
    if not settled:
        raise Problem("The model did not settle on an answer. That usually means it does not suit these items: a factor with too few or barely related items, or two factors that are really one. Try fewer factors, or fewer cross-loadings.")
    free, D = steps_moves(now)
    J = D[off][:, free]
    d = 1 / np.sqrt(np.diag(noise))
    H = J.T @ (sure[:, None] * J)
    e = np.sqrt(np.diag(H))
    if np.linalg.eigvalsh(H / np.outer(e, e))[0] < 1e-9:
        raise Problem("The answers cannot tell this model's parts from one another. Give each factor at least three items of its own (two will do if it is related to another factor), or take out some cross-loadings or pairs of errors.")
    inner = np.linalg.inv(H)
    held = sure[:, None] * J
    cov = inner @ held.T @ noise @ held @ inner / (n - 1)
    df, df0 = len(r) - len(free), len(r)
    # What is left of the correlations' noise once the model has followed what it can: M N.
    M = np.eye(len(r)) - J @ inner @ held.T

    def adjusted(spread, df):
        """(what to divide the test by, and what to add): spread is W M N."""
        one, two = float(np.trace(spread)), float(np.sum(spread * spread.T))
        return math.sqrt(two / df), df - math.sqrt(df * one ** 2 / two)

    chi, base = (n - 1) * loss, (n - 1) * float(sure @ R[a, b][off] ** 2)          # n - 1, as lavaan and Mplus have it
    scale, shift = adjusted(sure[:, None] * (M @ noise), df) if df else (1.0, 0.0)
    whole = None
    if lowest > 1e-8 and np.linalg.eigvalsh(now.S)[0] > 1e-8:
        inv, i, j = np.linalg.inv(now.S), a[off], b[off]
        V = inv[np.ix_(i, i)] * inv[np.ix_(j, j)] + inv[np.ix_(i, j)] * inv[np.ix_(j, i)]
        logdet = np.linalg.slogdet(R)[1]
        misfit = n * max(np.linalg.slogdet(now.S)[1] - logdet + float(np.trace(inv @ R)) - p, 0.0)
        whole = (misfit, float(np.sum((M.T @ V @ M) * noise)) / df if df else 1.0, -n * logdet, float(np.trace(noise)) / df0)
    base_scale, base_shift = adjusted(sure[:, None] * noise, df0)
    if whole is None:           # the correlations cannot all hold together, so there is no likelihood to compare: the test's own measures
        whole = (chi / scale + shift, 1.0, base / base_scale + base_shift, 1.0)
    # The errors' variances are what the factors leave of 1, so they move with the rest.
    T = np.zeros((now.q, len(free)))
    T[free, np.arange(len(free))] = 1.0
    for k in range(p):
        T[now.at[("error", k, k)]] = -D[at[k, k], free]
    G = np.zeros((p, p))
    G[a[off], b[off]] = G[b[off], a[off]] = -sure * r
    info = np.zeros((len(a),) * 2)
    info[off, off] = sure
    return Fitted(now, n, T @ cov @ T.T, chi, df, scale, base, base_scale, True, float("nan"), R, whole, info=info, G=G, shift=shift, base_shift=base_shift, steps=steps)


def whole_variance(f: Model) -> Model:
    """The model with each item's error left what makes its variance 1."""
    E = f.E.copy()
    np.fill_diagonal(E, 1 - np.einsum("ij,jk,ik->i", f.L, f.P, f.L))
    return Model(f.shape, f.L, f.P, E, f.scale)


def steps_moves(f: Model) -> tuple[np.ndarray, np.ndarray]:
    """(the parameters that are free when variances are 1, and how every
    parameter moves the correlations, by pairs)."""
    return np.array([k for k, (what, i, j) in enumerate(f.names) if not (what == "error" and i == j)]), gaps.moves(f.U, f.V)


def inverse(H: np.ndarray, loose: bool = False) -> np.ndarray:
    """The inverse of a symmetric matrix, whatever units its rows are in: an
    income beside a rating makes entries a million million apart, and the
    small ones would be lost. loose: with directions that say nothing left
    out (a pseudo-inverse)."""
    d = np.sqrt(np.abs(np.diag(H)))
    d = np.where(d > 0, d, 1.0)
    even = H / d[:, None] / d
    return (np.linalg.pinv(even, hermitian=True) if loose else np.linalg.inv(even)) / d[:, None] / d


def covered(scores, Y: np.ndarray, w) -> np.ndarray:
    """The covariance of the cases' summed scores (scores(Y) gives them):
    under the survey design, or the plain sum of squares when no weight is
    on, which is added up a slice of the cases at a time."""
    if w is not None:
        return survey.total_cov(np.asarray(w)[:, None] * scores(Y), w)
    return sum(z.T @ z for z in (scores(Y[at:at + SLICE]) for at in range(0, len(Y), SLICE)))


def spread(Y: np.ndarray, C: np.ndarray, w) -> float:
    """How much the answers' squares and products vary, against normal
    answers' (which give the number of them): the sandwich's trace for the
    model that leaves every covariance free."""
    Z = Y @ np.linalg.inv(np.linalg.cholesky(C)).T        # variances 1, no covariances
    total = 0.0
    for j in range(Z.shape[1]):
        z = Z[:, j:] * Z[:, [j]]
        z[:, 0] = (z[:, 0] - 1) / math.sqrt(2)
        total += float(np.sum(z ** 2)) if w is None else float(np.trace(survey.total_cov(np.asarray(w)[:, None] * z, w)))
    return total / len(Z)


def analyse(X: np.ndarray, shape: Shape, robust: bool, w=None) -> Fitted:
    """Fit the model to the cases X. w: their survey weights (with their
    design), which makes it robust whatever is asked."""
    n, p = X.shape
    if w is None:
        weights, Y = None, X - X.mean(axis=0)
        C = Y.T @ Y / n
    else:
        weights = np.asarray(w) * (n / np.sum(w))
        if isinstance(w, survey.Weights):
            weights = survey.Weights(weights, w.design)
        plain = np.asarray(weights)
        Y = X - plain @ X / n
        C = (Y * plain[:, None]).T @ Y / n
    f = shape.fit(C)
    _, inv, W = f.slopes(C)
    logdet = np.linalg.slogdet(C)[1]
    chi = max(n * (2 * f.loss(C) - logdet - p), 0.0)
    base = n * (float(np.sum(np.log(np.diag(C)))) - logdet)
    df = p * (p + 1) // 2 - f.q
    loglik = -n * (p * math.log(2 * math.pi) / 2 + f.loss(C))
    if not robust and w is None:
        return Fitted(f, n, inverse(f.information(inv)) / n, chi, df, 1.0, base, 1.0, False, loglik, C)
    bread = inverse(f.curvature(inv, W))
    meat = covered(lambda y: f.scores(y, inv), Y, weights) / n
    free = spread(Y, C, weights)
    scale = (free - float(np.sum(bread * meat))) / df if df else 1.0
    # The model of no relations: each item's variance is its own, so its scores are its squares.
    flat = covered(lambda y: y ** 2 / np.diag(C) - 1, Y, weights)
    base_scale = (free - float(np.trace(flat)) / (2 * n)) / (p * (p - 1) / 2)
    return Fitted(f, n, bread @ meat @ bread / n, chi, df, scale, base, base_scale, True, loglik, C)


LEVELS = ("form", "loadings", "starts")          # configural, metric and scalar invariance


class Joint:
    """One model for several groups (or one), whose cases may have gaps in
    their answers. level "form": each group has its own figures;
    "loadings": the loadings are the same in all; "starts": the items'
    starting points as well (their intercepts), and then the groups can
    differ in the factors' means, the first group's being nought.

    The parameters are kept in one list. Each group has a Model, and says
    where in the list the Model's own parameters are (at) and how its means
    move with the list (tilt)."""

    def __init__(self, cases: "Cases", level: str, models: list[Model], starts, middles):
        self.cases, self.level, self.models = cases, level, models
        self.starts, self.middles = starts, middles          # each group's, or one row for all; the factors' means
        p, m, G = cases.p, cases.shape.m, len(models)
        self.names: list[tuple] = []
        where: dict[tuple, int] = {}

        def number(name):
            if name not in where:
                where[name] = len(self.names)
                self.names.append(name)
            return where[name]

        self.at = [np.array([number(n if n[0] == "load" and level != "form" else (g, *n)) for n in f.names]) for g, f in enumerate(models)]
        first = [np.array([number(("start", i) if level == "starts" else (g, "start", i)) for i in range(p)]) for g in range(G)]
        middle = [np.array([number((g, "middle", j)) for j in range(m)]) if level == "starts" and g else None for g in range(G)]
        self.where, self.first, self.middle = where, first, middle
        self.tilt = []
        for g, f in enumerate(models):
            M = np.zeros((p, len(self.names)))
            M[np.arange(p), first[g]] = 1.0
            if middle[g] is not None:
                M[:, middle[g]] = f.L
                for (what, i, j), a in zip(f.names, self.at[g]):
                    if what == "load":
                        M[i, a] = middles[g][j]
            self.tilt.append(M)

    @property
    def q(self) -> int:
        return len(self.names)

    def mean(self, g: int) -> np.ndarray:
        return self.starts[0 if self.level == "starts" else g] + self.models[g].L @ self.middles[g]

    def moved(self, step: np.ndarray) -> "Joint":
        starts = np.array([row + step[self.first[g]] for g, row in enumerate(self.starts)])
        middles = np.array([row if self.middle[g] is None else row + step[self.middle[g]] for g, row in enumerate(self.middles)])
        return Joint(self.cases, self.level, [f.moved(step[a]) for f, a in zip(self.models, self.at)], starts, middles)

    def look(self, deep: bool = False) -> list[gaps.Look] | None:
        out = []
        for g, answers in enumerate(self.cases.answers):
            one = answers.look(self.mean(g), self.models[g].S, deep)
            if one is None:
                return None
            out.append(one)
        return out

    def moves(self, g: int) -> np.ndarray:
        """How the group's means and then its covariances, by pairs, move with the list."""
        f, D = self.models[g], np.zeros((len(self.cases.answers[g].i), self.q))
        D[:, self.at[g]] = gaps.moves(f.U, f.V)
        return np.vstack([self.tilt[g], D])

    def slopes(self, seen: list[gaps.Look]) -> np.ndarray:
        """The log-likelihood's slope for each parameter."""
        out = np.zeros(self.q)
        for g, (f, one) in enumerate(zip(self.models, seen)):
            out += self.tilt[g].T @ one.toward
            np.add.at(out, self.at[g], -np.einsum("ia,ij,ja->a", f.U, one.G, f.V))
        return out

    def curvature(self, seen: list[gaps.Look], sure: bool = False) -> np.ndarray:
        """The observed information; sure: the expected, which is never the wrong way up."""
        out = np.zeros((self.q, self.q))
        for g, (f, one) in enumerate(zip(self.models, seen)):
            D = self.moves(g)
            if sure:
                out += D.T @ informed(one) @ D
                continue
            out += D.T @ one.observed @ D
            out[np.ix_(self.at[g], self.at[g])] += f.bent(np.zeros((f.q, f.q)), one.G)
            if self.middle[g] is not None:              # a loading times a factor's mean bends the item's mean
                for (what, i, j), a in zip(f.names, self.at[g]):
                    if what == "load":
                        out[a, self.middle[g][j]] -= one.toward[i]
                        out[self.middle[g][j], a] -= one.toward[i]
        return out

    def leans(self) -> np.ndarray:
        """Each case's slope of its own log-likelihood for each parameter."""
        out = np.zeros((self.cases.n, self.q))
        for g, (f, answers) in enumerate(zip(self.models, self.cases.answers)):
            p, rows = self.cases.p, self.cases.rows[g]
            z = answers.leans(self.mean(g), f.S, f.U, f.V)
            here = z[:, :p] @ self.tilt[g]
            here[:, self.at[g]] += z[:, p:]
            out[rows] = here
        return out

    def settle(self) -> tuple["Joint", list[gaps.Look], np.ndarray] | None:
        """From here to where no step helps, with what the cases say there
        and the curvature; None if it gets nowhere."""
        now, n = self, self.cases.n
        seen = now.look(deep=True)
        if seen is None:
            return None
        loss, last = sum(x.loss for x in seen), math.inf
        for _ in range(STEPS):
            slope, curve = now.slopes(seen), now.curvature(seen)
            scale = 1 / np.sqrt(np.maximum(np.abs(np.diag(curve)), 1e-300))
            try:
                half = np.linalg.cholesky(curve * np.outer(scale, scale))
            except np.linalg.LinAlgError:           # not near enough yet for the curvature
                info = now.curvature(seen, sure=True)
                scale = 1 / np.sqrt(np.maximum(np.diag(info), 1e-300))
                half = np.linalg.cholesky(info * np.outer(scale, scale) + np.eye(self.q) * 1e-6)
                curve = None
            step = scale * np.linalg.solve(half.T, np.linalg.solve(half, slope * scale))
            gain = float(step @ slope)
            if gain < 1e-18 * n or (gain < 1e-12 * n and gain > last / 4):       # there, or as near as the arithmetic gets
                return (now, seen, curve) if curve is not None else None
            last = gain
            size = 1.0
            while size > 1e-8:
                new = now.moved(size * step)
                there = new.look()
                after = sum(x.loss for x in there) if there else math.inf
                if after <= loss - 1e-4 * size * gain or (gain < 1e-10 * n and after <= loss + 1e-10 * abs(loss)):
                    break
                size /= 2
            else:
                return None
            now, loss = new, after
            seen = now.look(deep=True)
        return None


def informed(one: gaps.Look) -> np.ndarray:
    """The expected information of the means and then the covariances."""
    p = len(one.J)
    out = np.zeros((p + len(one.expected),) * 2)
    out[:p, :p], out[p:, p:] = one.J, one.expected
    return out


@dataclass
class Joined:
    """A Joint that has settled, with its test and its errors."""
    joint: Joint
    seen: list[gaps.Look]
    cov: np.ndarray
    chi: float
    df: int
    scale: float
    whole: tuple | None
    loglik: float
    measures: dict


class Cases:
    """The cases a Joint is fitted to, with all that does not depend on the
    model: the covariances with nothing asked of them, and the model of no
    relations.

    of: each case's group, from 0. The test is on the likelihood of the
    answers there are. With gaps, the measures of fit are not taken from it,
    as gaps make any misfit look smaller. They compare the model with the
    covariances the answers point to, as if there were no gaps, less what
    that misfit would come to by chance in a true model (Zhang and Savalei
    2023, their FIML-C)."""

    def __init__(self, X: np.ndarray, shape: Shape, robust: bool, w=None, of: np.ndarray | None = None):
        self.shape, (self.n, self.p) = shape, X.shape
        self.robust = robust or w is not None
        self.weights = None
        if w is not None:
            self.weights = np.asarray(w) * (self.n / np.sum(w))
            if isinstance(w, survey.Weights):
                self.weights = survey.Weights(self.weights, w.design)
        of = np.zeros(self.n, dtype=int) if of is None else of
        self.rows = [np.flatnonzero(of == g) for g in range(of.max() + 1)]
        plain = None if w is None else np.asarray(self.weights)
        self.answers = [gaps.Answers(X[r], None if plain is None else plain[r]) for r in self.rows]
        self.gappy = bool(np.isnan(X).any())
        self.free = [a.free() for a in self.answers]
        self.own: list[Model] = []          # each group's own answer, once asked for
        self.free_loss = sum(look.loss for _, _, look in self.free)
        p = self.p
        self.pairs = p * (p + 1) // 2
        # Each group's model of no relations: every item's own mean and variance.
        self.alone = []
        for a in self.answers:
            v = np.where(a.seen[a.of], a.w[:, None], 0.0)
            mean = (v * a.Y).sum(axis=0) / v.sum(axis=0)
            var = (v * (a.Y - mean) ** 2).sum(axis=0) / v.sum(axis=0)
            self.alone.append((mean + a.middle, var, a.look(mean + a.middle, np.diag(var), deep=True)))
        self.base = 2 * (sum(look.loss for _, _, look in self.alone) - self.free_loss)
        self.df0 = len(self.rows) * p * (p - 1) // 2

        i, j = gaps.places(p)[:2]
        c = np.where(i == j, 0.5, 1.0)
        # The free covariances' slopes, their information, and what the information would be with no gaps.
        U, V = gaps.pairs_as_moves(p)
        self.slack, self.A, self.filled = [], [], []
        for a, (mean, C, look) in zip(self.answers, self.free):
            self.slack.append(a.leans(mean, C, U, V) if self.robust else None)
            self.A.append(look.observed)
            inv, full = inverse(C), np.zeros((p + self.pairs,) * 2)
            full[:p, :p] = inv
            full[p:, p:] = np.outer(c, c) * (inv[np.ix_(i, i)] * inv[np.ix_(j, j)] + inv[np.ix_(i, j)] * inv[np.ix_(j, i)])
            self.filled.append(full * a.size)
        flat = np.zeros((p + self.pairs, 2 * p))
        flat[:p, :p] = np.eye(p)
        flat[p + gaps.places(p)[2][np.arange(p), np.arange(p)], p + np.arange(p)] = 1.0
        spread = [inverse(A) for A in self.A]
        if self.robust:         # how much each free figure would vary, and the two sums that every test needs of it
            noise = [inv @ self.covered(z, g) @ inv for g, (inv, z) in enumerate(zip(spread, self.slack))]
        else:
            noise = spread
        self.all_free = sum(float(np.sum(A * x)) for A, x in zip(self.A, noise))
        self.all_filled = sum(float(np.sum(F * x)) for F, x in zip(self.filled, noise))
        self.spread = spread
        self.base_scale, self.whole0 = 1.0, None
        if self.robust:
            one, taken = np.eye(p), 0.0
            for g, (a, (mean, var, look)) in enumerate(zip(self.answers, self.alone)):
                z = a.leans(mean, np.diag(var), one, one / 2)
                taken += float(np.sum(np.linalg.inv(flat.T @ look.observed @ flat) * self.covered(z, g)))
            self.base_scale = (self.all_free - taken) / self.df0
        if self.gappy:
            G = len(self.rows)
            moves = [np.hstack([flat if h == g else np.zeros_like(flat) for h in range(G)]) for g in range(G)]
            misfit = sum(self.misfit(g, mean, np.diag(var)) for g, (mean, var, _) in enumerate(self.alone))
            self.whole0 = (misfit, self.chance(moves) / self.df0)

    def covered(self, z: np.ndarray, g: int | None = None) -> np.ndarray:
        """The covariance of the cases' summed scores; g: the scores are that group's alone."""
        if self.weights is None:
            return z.T @ z
        if g is not None:
            every = np.zeros((self.n, z.shape[1]))
            every[self.rows[g]] = z
            z = every
        return survey.total_cov(np.asarray(self.weights)[:, None] * z, self.weights)

    def misfit(self, g: int, mean: np.ndarray, S: np.ndarray) -> float:
        """The test's share from a group, had it no gaps."""
        level, C, _ = self.free[g]
        apart = mean - level
        held = np.linalg.solve(S, np.column_stack([C, apart]))
        return self.answers[g].size * max(np.linalg.slogdet(S)[1] - np.linalg.slogdet(C)[1] + float(np.trace(held[:, :self.p])) - self.p + float(apart @ held[:, self.p]), 0.0)

    def chance(self, moves: list[np.ndarray]) -> float:
        """What the misfit with no gaps comes to by chance, for a model whose
        figures move the groups' means and covariances so: the trace of
        F M N M', where N is the noise in the free figures, F their
        information with no gaps, and M = I - D (D'AD)^-1 D'A takes out what
        the model follows. Written out, so that nothing has a row for every
        group's pairs at once."""
        inner = inverse(sum(D.T @ A @ D for D, A in zip(moves, self.A)))
        filled = sum(D.T @ F @ D for D, F in zip(moves, self.filled))
        if self.robust:
            lead, back = np.zeros((self.n, len(inner))), np.zeros((self.n, len(inner)))
            for rows, z, D, F, inv in zip(self.rows, self.slack, moves, self.filled, self.spread):
                lead[rows], back[rows] = z @ D, z @ (inv @ (F @ D))
            both = self.covered(np.hstack([lead, back]))
            q = len(inner)
            own, cross = both[:q, :q], both[:q, q:]
        else:
            own, cross = inverse(inner), filled
        return self.all_filled - 2 * float(np.sum(inner * cross.T)) + float(np.trace(inner @ own @ inner @ filled))

    def begin(self, level: str) -> list[Joint]:
        """Where to start from: each group's own answer, or theirs brought together."""
        share = np.array([a.size for a in self.answers]) / self.n
        means = np.array([mean for mean, _, _ in self.free])
        none = np.zeros((len(self.rows), self.shape.m))
        if not self.own:
            self.own = [self.shape.fit(C) for _, C, _ in self.free]
        own = self.own
        if level == "form":
            return [Joint(self, level, own, means, none)]
        within = fit(sum(s * C for s, (_, C, _) in zip(share, self.free)), self.shape)
        L = sum(s * f.L for s, f in zip(share, own))
        out = []
        for models in ([Model(self.shape, within.L, within.P, within.E, "first") for _ in own], [Model(self.shape, L, f.P, f.E, "first") for f in own]):
            if level == "loadings":
                out.append(Joint(self, level, models, means, none))
            else:
                middles = np.array([np.linalg.lstsq(models[0].L, mean - means[0], rcond=None)[0] for mean in means])
                out.append(Joint(self, level, models, means[:1], middles))
        return out

    def fit(self, level: str = "form") -> Joined:
        found = [x for x in (one.settle() for one in self.begin(level)) if x]
        if not found:
            raise Problem("The model did not settle on an answer with these cases. Try fewer factors, or fewer cross-loadings." + (" Or leave out the cases that skipped some of the items." if self.gappy else ""))
        joint, seen, curve = min(found, key=lambda x: sum(one.loss for one in x[1]))
        loss, G, p = sum(x.loss for x in seen), len(self.rows), self.p
        df = G * (p + self.pairs) - joint.q
        chi = max(2 * (loss - self.free_loss), 0.0)
        cov, scale = inverse(curve), 1.0
        if self.robust:
            meat = self.covered(joint.leans())
            scale = (self.all_free - float(np.sum(cov * meat))) / df if df else 1.0
            cov = cov @ meat @ cov
        whole = None
        if self.gappy:
            misfit = sum(self.misfit(g, joint.mean(g), f.S) for g, f in enumerate(joint.models))
            whole = (misfit, self.chance([joint.moves(g) for g in range(G)]) / df if df else 1.0, *self.whole0)
        loglik = sum(a.loglik(x.loss) for a, x in zip(self.answers, seen))
        out = compared(*(whole or (chi, scale, self.base, self.base_scale)), df, self.df0, self.n, G)
        # The standardised residual of the means and the covariances, as lavaan's for several groups.
        out["srmr"] = 0.0
        for a, (mean, C, _), g in zip(self.answers, self.free, range(G)):
            sd = np.sqrt(np.diag(C))
            off, apart = (C - joint.models[g].S) / np.outer(sd, sd), (mean - joint.mean(g)) / sd
            out["srmr"] += a.size / self.n * math.sqrt((np.sum(off[np.tril_indices(p)] ** 2) + np.sum(apart ** 2)) / (self.pairs + p))
        out |= {"aic": -2 * loglik + 2 * joint.q, "bic": -2 * loglik + math.log(self.n) * joint.q}
        return Joined(joint, seen, cov, chi, df, scale, whole, loglik, out)


def analyse_gaps(X: np.ndarray, shape: Shape, robust: bool, w=None) -> Fitted:
    """Fit the model to cases with gaps in their answers (nan), each counting
    for what it did answer. As lavaan's missing = "fiml"."""
    cases = Cases(X, shape, robust, w)
    r = cases.fit()
    f, one, at = r.joint.models[0], r.seen[0], r.joint.at[0]
    whole = r.whole or (r.chi, r.scale, cases.base, cases.base_scale)
    return Fitted(f, cases.n, r.cov[np.ix_(at, at)], r.chi, r.df, r.scale, cases.base, cases.base_scale, cases.robust, r.loglik, cases.free[0][1], whole,
                  r.joint.mean(0), one.expected / cases.n, one.G / cases.n)


def stricter(loose: Joined, tight: Joined) -> tuple[float, int, float | None]:
    """The test of what the tighter model asks beyond the looser one:
    (chi-square, df, p). With robust tests, Satorra and Bentler's (2001)
    scaled difference, which can fail to exist: p is then None."""
    df, chi = tight.df - loose.df, max(tight.chi - loose.chi, 0.0)
    scale = (tight.scale * tight.df - loose.scale * loose.df) / df
    if scale <= 0:
        return float("nan"), df, None
    return chi / scale, df, float(stats.chi2.sf(chi / scale, df))


def apart(r: Joined) -> list[dict]:
    """Of what the groups are held to share at this level, how much each
    item asks to be let go: the score test of its own loading (or starting
    point) in every group, with the rest still shared."""
    joint, p = r.joint, r.joint.cases.p
    G, loads = len(joint.models), joint.level == "loadings"
    curve = inverse(joint.curvature(r.seen, sure=True), loose=True)
    what = [(i, j) for j, items in enumerate(joint.cases.shape.loads) for i in items] if loads else [(i, None) for i in range(p)]
    one, out = np.eye(p), []
    for i, j in what:
        slope, own, cross = np.zeros(G - 1), np.zeros((G - 1, G - 1)), np.zeros((G - 1, joint.q))
        for g in range(1, G):
            f, look = joint.models[g], r.seen[g]
            step = np.concatenate([np.zeros(p), gaps.moves(one[:, [i]], (f.L @ f.P)[:, [j]])[:, 0]]) if loads else np.concatenate([one[i], np.zeros(joint.cases.pairs)])
            slope[g - 1] = -one[i] @ look.G @ (f.L @ f.P)[:, j] if loads else look.toward[i]
            info = informed(look) @ step
            own[g - 1, g - 1], cross[g - 1] = step @ info, info @ joint.moves(g)
        left = own - cross @ curve @ cross.T
        chi = float(slope @ inverse(left, loose=True) @ slope) / r.scale
        out.append({"i": i, "j": j, "chi": chi, "df": G - 1, "p": float(stats.chi2.sf(chi, G - 1))})
    return sorted(out, key=lambda x: -x["chi"])


def improvements(r: Fitted) -> list[dict]:
    """What each thing the model leaves at nought would do if it were let go
    (modification indices): how far the test would fall, and what the
    parameter would then be, in its own units and standardised."""
    f, shape = r.model, r.model.shape
    u, v, what = [], [], []
    one = np.eye(shape.p)
    LP = f.L @ f.P
    for j, items in enumerate(shape.loads):
        for i in range(shape.p):
            if i not in items:
                u.append(one[i]); v.append(LP[:, j]); what.append(("load", i, j))
    have = {frozenset(x) for x in shape.pairs}
    for i in range(shape.p):
        for k in range(i + 1, shape.p):
            if frozenset((i, k)) not in have:
                u.append(one[i]); v.append(one[k]); what.append(("error", i, k))
    if not shape.free:
        for j in range(shape.m):
            for k in range(j + 1, shape.m):
                u.append(f.L[:, j]); v.append(f.L[:, k]); what.append(("factor", j, k))
    if not what:
        return []
    U, V = np.array(u).T, np.array(v).T
    if r.info is None:
        _, inv, W = f.slopes(r.C)
        G, info = inv - W, f.information(inv)
        cross = f.information(inv, U, V)
        own = np.einsum("ia,ij,ja->a", V, inv, U) ** 2 + np.einsum("ia,ij,ja->a", V, inv, V) * np.einsum("ia,ij,ja->a", U, inv, U)
    else:
        G, D, more = r.G, gaps.moves(f.U, f.V), gaps.moves(U, V)
        info, cross = D.T @ r.info @ D, more.T @ r.info @ D
        own = np.einsum("pa,pa->a", more, r.info @ more)
    slope = np.einsum("ia,ij,ja->a", U, G, V)
    left = own - np.einsum("ab,bc,ac->a", cross, inverse(info, loose=bool(r.steps)), cross)
    sd = np.sqrt(np.diag(f.S))
    out = []
    for a, (kind, i, j) in enumerate(what):
        if left[a] < 1e-8 * own[a]:             # the model could not tell it apart
            continue
        change = -slope[a] / left[a]
        size = {"load": lambda: math.sqrt(abs(f.P[j, j])) / sd[i], "error": lambda: 1 / math.sqrt(abs(f.E[i, i] * f.E[j, j])), "factor": lambda: 1 / math.sqrt(abs(f.P[i, i] * f.P[j, j]))}[kind]()
        out.append({"kind": kind, "i": i, "j": j, "mi": r.n * slope[a] ** 2 / left[a] / r.scale, "epc": change, "std": change * size})
    return sorted(out, key=lambda x: -x["mi"])


def factor_scores(f: Model, Y: np.ndarray) -> np.ndarray:
    """Each case's score on each factor, by the regression method."""
    return Y @ np.linalg.solve(f.S, f.L @ f.P)
