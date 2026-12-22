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
under the sampling design (engine/survey.py), so strata and clusters count.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import optimize, stats

from .. import gaps, survey
from ..datasets import Problem
from ..results import Result, col, fmt_num, fmt_p, heat_chart, told
from . import Opt, Slot, procedure

MOST_ITEMS = 100
MOST_WITH_GAPS = 50                 # past this the curvature of all the covariances is too large to hold
FEWEST_TOGETHER = 10                # cases that answered both of any two items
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
        inv = np.linalg.inv(self.S)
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
    out from three beginnings and the likeliest answer kept."""
    sd = np.sqrt(np.diag(C))
    R = C / np.outer(sd, sd)
    found = [x for x in (settle(R, start_values(R, shape, lean)) for lean in (0, 1, -1)) if x]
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


def settle(R: np.ndarray, now: Model) -> Model | None:
    """Fisher scoring from a beginning to where no step helps; None if it
    gets nowhere."""
    loss = now.loss(R)
    settled = False
    for _ in range(STEPS):
        g, inv, _ = now.slopes(R)
        info = now.information(inv)
        vals = np.linalg.eigvalsh(info)
        if vals[0] < 1e-10 * vals[-1]:
            info = info + np.eye(len(g)) * (1e-6 * vals[-1])
        step = -np.linalg.solve(info, g)
        gain = -float(g @ step)
        if gain < 1e-22:
            settled = True
            break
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

def standardised(f: Model) -> dict:
    """Every parameter with the items and the factors each given variance 1,
    and how each moves with the model's own parameters (for its standard
    error): {name: (value, slopes)}."""
    var = np.diag(f.S)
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


def rmsea(chi: float, df: int, n: int, scale: float) -> dict:
    """RMSEA with its 90% interval and the chance of a value this high if it
    were really 0.05. scale: the robust test's divisor (1 for the plain
    one); chi is the test already divided by it."""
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

    @property
    def p(self) -> float | None:
        return float(stats.chi2.sf(self.chi / self.scale, self.df)) if self.df else None

    def measures(self) -> dict:
        p = self.model.shape.p
        df0 = p * (p - 1) // 2
        chi, scale, base, base_scale = self.whole or (self.chi, self.scale, self.base, self.base_scale)
        far, far0 = max(chi - scale * self.df, 0.0), base - base_scale * df0
        sd = np.sqrt(np.diag(self.C))
        off = (self.C - self.model.S) / np.outer(sd, sd)
        out = {"cfi": 1 - far / max(far, far0, 1e-300), "srmr": math.sqrt(np.sum(off[np.tril_indices(p)] ** 2) / (p * (p + 1) / 2))}
        if self.df:
            out["tli"] = 1 - ((chi - scale * self.df) / self.df) / (far0 / df0)
            out |= rmsea(chi / scale, self.df, self.n, scale)
        q = self.model.q + (0 if self.mean is None else p)
        out |= {"aic": -2 * self.loglik + 2 * q, "bic": -2 * self.loglik + math.log(self.n) * q}
        return out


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
    f = fit(C, shape)
    _, inv, W = f.slopes(C)
    logdet = np.linalg.slogdet(C)[1]
    chi = max(n * (2 * f.loss(C) - logdet - p), 0.0)
    base = n * (float(np.sum(np.log(np.diag(C)))) - logdet)
    df = p * (p + 1) // 2 - f.q
    loglik = -n * (p * math.log(2 * math.pi) / 2 + f.loss(C))
    if not robust and w is None:
        return Fitted(f, n, np.linalg.inv(f.information(inv)) / n, chi, df, 1.0, base, 1.0, False, loglik, C)
    bread = np.linalg.inv(f.curvature(inv, W))
    meat = covered(lambda y: f.scores(y, inv), Y, weights) / n
    free = spread(Y, C, weights)
    scale = (free - float(np.sum(bread * meat))) / df if df else 1.0
    # The model of no relations: each item's variance is its own, so its scores are its squares.
    flat = covered(lambda y: y ** 2 / np.diag(C) - 1, Y, weights)
    base_scale = (free - float(np.trace(flat)) / (2 * n)) / (p * (p - 1) / 2)
    return Fitted(f, n, bread @ meat @ bread / n, chi, df, scale, base, base_scale, True, loglik, C)


def settle_gaps(f: Model, answers: gaps.Answers, mean: np.ndarray) -> tuple[Model, np.ndarray, gaps.Look, np.ndarray]:
    """The likeliest answer from cases with gaps, starting from the answer
    for the covariances they give when nothing is asked of them. Returns the
    model, the means, what the cases say there and the curvature."""
    p = f.shape.p
    now = answers.look(mean, f.S, deep=True)
    for _ in range(STEPS):
        D = np.block([[np.eye(p), np.zeros((p, f.q))], [np.zeros((len(answers.i), p)), gaps.moves(f.U, f.V)]])
        slope = np.concatenate([now.toward, -np.einsum("ia,ij,ja->a", f.U, now.G, f.V)])
        curve = D.T @ now.observed @ D
        curve[p:, p:] = f.bent(curve[p:, p:], now.G)
        scale = 1 / np.sqrt(np.abs(np.diag(curve)))
        try:
            half = np.linalg.cholesky(curve * np.outer(scale, scale))
        except np.linalg.LinAlgError:           # not near enough yet for the curvature: the expected one always leads down
            sure = np.block([[now.J, np.zeros((p, f.q))], [np.zeros((f.q, p)), D[p:, p:].T @ now.expected @ D[p:, p:]]])
            scale = 1 / np.sqrt(np.diag(sure))
            half = np.linalg.cholesky(sure * np.outer(scale, scale) + np.eye(len(sure)) * 1e-9)
        step = scale * np.linalg.solve(half.T, np.linalg.solve(half, slope * scale))
        gain = float(step @ slope)
        if gain < 1e-18 * answers.n:
            return f, mean, now, curve
        size = 1.0
        while size > 1e-8:
            new = f.moved(size * step[p:])
            after = answers.look(mean + size * step[:p], new.S)
            if after and (after.loss <= now.loss - 1e-4 * size * gain or (gain < 1e-10 * answers.n and after.loss <= now.loss + 1e-10 * abs(now.loss))):
                break
            size /= 2
        else:
            break
        f, mean = new, mean + size * step[:p]
        now = answers.look(mean, f.S, deep=True)
    raise Problem("The model did not settle on an answer with the gaps in these answers. Try it on the cases with an answer to every item.")


def analyse_gaps(X: np.ndarray, shape: Shape, robust: bool, w=None) -> Fitted:
    """Fit the model to cases with gaps in their answers (nan), each counting
    for what it did answer. As lavaan's missing = "fiml".

    The test is on the likelihood of the answers there are. The measures of
    fit are not taken from it: gaps make any misfit look smaller. They
    compare the model with the covariances the answers point to, as if there
    were no gaps, less what that misfit would come to by chance in a true
    model (Zhang and Savalei 2023, their FIML-C)."""
    n, p = X.shape
    weights = None
    if w is not None:
        weights = np.asarray(w) * (n / np.sum(w))
        if isinstance(w, survey.Weights):
            weights = survey.Weights(weights, w.design)
    robust = robust or w is not None
    answers = gaps.Answers(X, weights)
    level, C, free = answers.free()
    f, mean, now, curve = settle_gaps(fit(C, shape), answers, level)
    pairs = len(answers.i)
    df, df0 = pairs - f.q, p * (p - 1) // 2
    # The model of no relations: each item's own mean and variance.
    alone = answers.Y + answers.middle
    seen = answers.seen[answers.of]
    v = np.where(seen, answers.w[:, None], 0.0)
    flat_mean = (v * alone).sum(axis=0) / v.sum(axis=0)
    flat_var = (v * (alone - flat_mean) ** 2).sum(axis=0) / v.sum(axis=0)
    flat = answers.look(flat_mean, np.diag(flat_var), deep=True)
    chi, base = max(2 * (now.loss - free.loss), 0.0), 2 * (flat.loss - free.loss)
    cov = np.linalg.inv(curve)

    # What the free covariances' errors would be, and how far each model can follow them.
    U, V = gaps.pairs_as_moves(p)
    A = free.observed / n
    A_inv = np.linalg.inv(A)

    def leans(mean, S, U, V) -> np.ndarray:
        """The covariance of the cases' summed scores, a case."""
        z = answers.leans(mean, S, U, V)
        return (z.T @ z if weights is None else survey.total_cov(np.asarray(weights)[:, None] * z, weights)) / n

    noise = A_inv @ leans(level, C, U, V) @ A_inv if robust else A_inv
    inv = np.linalg.inv(C)
    c = np.where(answers.i == answers.j, 0.5, 1.0)
    i, j = answers.i, answers.j
    filled = np.zeros_like(A)                   # the information had there been no gaps
    filled[:p, :p] = inv
    filled[p:, p:] = np.outer(c, c) * (inv[np.ix_(i, i)] * inv[np.ix_(j, j)] + inv[np.ix_(i, j)] * inv[np.ix_(j, i)])
    model_moves = np.block([[np.eye(p), np.zeros((p, f.q))], [np.zeros((pairs, p)), gaps.moves(f.U, f.V)]])
    flat_moves = np.zeros((p + pairs, 2 * p))
    flat_moves[:p, :p] = np.eye(p)
    flat_moves[p + answers.at[np.arange(p), np.arange(p)], p + np.arange(p)] = 1.0

    def chance(moves) -> float:
        """What the misfit with no gaps comes to by chance."""
        out = np.eye(p + pairs) - moves @ np.linalg.solve(moves.T @ A @ moves, moves.T @ A)
        return float(np.sum(filled * (out @ noise @ out.T)))

    logdet = np.linalg.slogdet(C)[1]
    apart = mean - level
    held = np.linalg.solve(f.S, np.column_stack([C, apart]))
    misfit = n * max(np.linalg.slogdet(f.S)[1] - logdet + np.trace(held[:, :p]) - p + float(apart @ held[:, p]), 0.0)
    apart = flat_mean - level
    misfit0 = n * (float(np.sum(np.log(flat_var) + (np.diag(C) + apart ** 2) / flat_var)) - logdet - p)
    whole = (misfit, chance(model_moves) / df if df else 1.0, misfit0, chance(flat_moves) / df0)
    loglik = answers.loglik(now.loss)
    info = now.expected / n
    if not robust:
        return Fitted(f, n, cov[p:, p:], chi, df, 1.0, base, 1.0, False, loglik, C, whole, mean, info, now.G / n)
    all_free = float(np.sum(A * noise.T))
    meat = leans(mean, f.S, f.U, f.V) * n
    scale = (all_free - float(np.sum(cov * meat))) / df if df else 1.0
    one = np.eye(p)
    flat_curve = flat_moves.T @ flat.observed @ flat_moves
    flat_meat = leans(flat_mean, np.diag(flat_var), one, one / 2) * n
    base_scale = (all_free - float(np.sum(np.linalg.inv(flat_curve) * flat_meat))) / df0
    return Fitted(f, n, (cov @ meat @ cov)[p:, p:], chi, df, scale, base, base_scale, True, loglik, C, whole, mean, info, now.G / n)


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
    left = own - np.einsum("ab,bc,ac->a", cross, np.linalg.inv(info), cross)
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


# ---------------------------------------------------------------- the analysis

def pairs_named(text: str, names: list[str]) -> list[tuple[int, int]]:
    """Pairs of items typed as "q1 with q2, q4 with q5"."""
    out = []
    for part in re.split(r"[,;\n]+", text):
        if not part.strip():
            continue
        two = [x.strip() for x in re.split(r"\s+with\s+|\s+and\s+|~~|\s+", part.strip()) if x.strip()]
        if len(two) != 2 or two[0] == two[1]:
            raise Problem(f"“{part.strip()}” is not a pair of items. Write each pair as “{names[0]} with {names[1]}”, with commas between pairs.")
        for x in two:
            if x not in names:
                raise Problem(f"{x} is not one of the items, so its error cannot be paired.")
        pair = tuple(sorted(names.index(x) for x in two))
        if pair not in out:
            out.append(pair)
    return out


def fit_word(m: dict) -> str:
    """The usual rules of thumb (Hu and Bentler 1999; Browne and Cudeck 1993)."""
    if "rmsea" not in m:
        return ""
    if m["cfi"] >= 0.95 and m["rmsea"] <= 0.06 and m["srmr"] <= 0.08:
        return "well"
    if m["cfi"] >= 0.90 and m["rmsea"] <= 0.08 and m["srmr"] <= 0.10:
        return "acceptably"
    return "poorly"


@procedure(
    "cfa", "scale", "Confirmatory factor analysis", "Do the questions measure the things they were written to measure?",
    slots=[Slot("items", "Items", measures=("scale", "ordinal"), min=3, max=MOST_ITEMS, hint="Every question in the model. Say which factor each belongs to under Options.")],
    options=[Opt("factors", "Which items measure which factor", "groups", None, hint="A factor is what a set of items was written to measure, such as trust. Each is put on the scale of the first item that is its alone.", of="items"),
             Opt("method", "Standard errors and test", "select", "robust", (("robust", "Robust to answers that do not follow a bell curve (MLR)"), ("ml", "Normal theory (ML)")), hint="Robust suits rating scales. With a survey weight on, it is always robust."),
             Opt("gaps", "Cases that skipped some of the items", "select", "out", (("out", "Leave them out"), ("use", "Count them for what they did answer")), hint="Counting them uses every answer (full information maximum likelihood). It assumes nobody skipped an item because of what they would have answered, beyond what their other answers show. Leaving cases out assumes more."),
             Opt("related", "Factors may be related to one another", "check", True),
             Opt("errors", "Pairs of items whose errors may be related", "text", "", hint="Such as q1 with q2, q4 with q5. For items that share something besides the factor, such as their wording."),
             Opt("chart", "Diagram of the model", "check", True), Opt("changes", "What would improve the fit most", "check", True),
             Opt("residuals", "Heat map of the correlations the model misses", "check", False), Opt("save", "Save factor scores as new variables", "check", False)],
    about="Tests a structure you already have in mind: which questions go with which underlying factor. Shows how well it fits, how strongly each question reflects its factor, and how reliable each factor is. To find a structure instead, use factor analysis.",
)
def cfa(ctx, slots, o):
    names = slots["items"]
    given = o["factors"] or [{"name": "Factor 1", "items": names}]
    heads = [g["name"] or f"Factor {j + 1}" for j, g in enumerate(given)]
    if len({h.lower() for h in heads}) < len(heads):
        raise Problem("Two factors have the same name. Give each its own.")
    for h, g in zip(heads, given):
        if len(g["items"]) < 2:
            raise Problem(f"{h} needs at least two items, and three to stand on its own.")
    used = {x for g in given for x in g["items"]}
    loose = [x for x in names if x not in used]
    if loose:
        raise Problem(f"{', '.join(loose[:5])}{' and others' if len(loose) > 5 else ''} {'is' if len(loose) == 1 else 'are'} in no factor. Tick a factor for {'it' if len(loose) == 1 else 'each'}, or take {'it' if len(loose) == 1 else 'them'} out.")
    # A factor is scaled by its first item, so begin with those it does not share: a small cross-loading would make a poor scale.
    shared = {x for x in names if sum(x in g["items"] for g in given) > 1}
    shape = Shape(len(names), [[names.index(x) for x in sorted(g["items"], key=lambda x: x in shared)] for g in given], pairs_named(o["errors"], names), bool(o["related"]))
    p, m = shape.p, shape.m
    count = sum(len(x) for x in shape.loads) + p + len(shape.pairs) + len(shape.links())
    df_ = p * (p + 1) // 2 - count
    if df_ < 0:
        raise Problem(f"This model has more to work out ({count}) than the items' variances and covariances can tell it ({p * (p + 1) // 2}). Give each factor at least three items, or take out cross-loadings or pairs of errors.")
    res = Result("Confirmatory factor analysis")
    df = ctx.frame(names, drop=False, numeric=names)
    asked = len(df)
    holes = df[names].isna()
    partly = int((holes.any(axis=1) & ~holes.all(axis=1)).sum())
    with_gaps = o["gaps"] == "use" and partly > 0
    df = df[~holes.all(axis=1)] if with_gaps else df.dropna(subset=names)
    X = df[names].to_numpy(dtype="float64")
    n = len(X)
    if n <= p:
        raise Problem(f"There are {n:,} cases with an answer to every item, too few for {p} items." if not with_gaps else f"There are {n:,} cases with an answer, too few for {p} items.")
    if with_gaps:
        if p > MOST_WITH_GAPS:
            raise Problem(f"Cases that skipped some items can be counted with up to {MOST_WITH_GAPS} items, and this model has {p}. Leave those cases out, or take out some items.")
        have = (~np.isnan(X)).astype(float)
        both = have.T @ have
        if both.min() < FEWEST_TOGETHER:
            i, k = np.unravel_index(int(np.argmin(both)), both.shape)
            raise Problem(f"Only {int(both[i, k]):,} cases answered {names[i]}." if i == k else f"Only {int(both[i, k]):,} cases answered both {names[i]} and {names[k]}, too few to say how the two go together. Take one of them out.")
    same = np.nanmax(X, axis=0) == np.nanmin(X, axis=0)
    if same.any():
        raise Problem(f"{names[int(np.argmax(same))]} is the same for every case, so it cannot measure anything.")
    alike = pd.DataFrame(X).corr().to_numpy() if with_gaps else np.corrcoef(X, rowvar=False)
    if np.any(np.abs(alike[np.tril_indices(p, -1)]) > 1 - 1e-12) or (not with_gaps and np.linalg.matrix_rank(alike) < p):
        raise Problem("Some items repeat one another exactly, so a model cannot tell them apart. Take one out.")
    r = (analyse_gaps if with_gaps else analyse)(X, shape, o["method"] == "robust", ctx.w(df) if ctx.weighted else None)
    f, fits = r.model, r.measures()
    se = np.sqrt(np.clip(np.diag(r.cov), 0, None))
    std = standardised(f)
    label = [ctx.short(x, 50) for x in names]

    def spreads(name):
        value, d = std[name]
        s = math.sqrt(max(float(d @ r.cov @ d), 0.0))
        z = value / s if s > 0 else float("nan")
        return {"std": value, "std_se": s, "lo": value - 1.959963984540054 * s, "hi": value + 1.959963984540054 * s, "p": float(2 * stats.norm.sf(abs(z)))}

    # -- the fit
    chi = r.chi / r.scale
    missing = asked - n
    left_out = ""
    if missing:
        left_out = f"{missing:,} {'case was' if missing == 1 else 'cases were'} left out for lack of " + ("any answer." if with_gaps else "an answer to every item.")
        if not with_gaps and partly:
            left_out += f" To count the {'one' if partly == 1 else f'{partly:,}'} that answered some, change “Cases that skipped some of the items”."
    how = "Robust maximum likelihood (MLR)" if r.robust else "Maximum likelihood"
    res.table("Test of the model", [col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p")] + ([col("scale", "Scaling correction")] if r.robust else []) + [col("n", "N", "int")],
              [{"chi": chi, "df": r.df, "p": r.p, "scale": r.scale, "n": n}],
              [how + (f", weighted by {ctx.weight}." if ctx.weighted else "."), "The test asks whether the model fits exactly. With many cases it is significant for small faults too, so read it with the measures of fit." if r.df else "The model uses up everything the items can tell it (df = 0), so its fit cannot be tested.",
               f"{partly:,} {'case' if partly == 1 else 'cases'} skipped some of the items and {'counts' if partly == 1 else 'count'} for what {'it' if partly == 1 else 'they'} did answer (full information maximum likelihood)." if with_gaps else "", left_out])
    word = fit_word(fits)
    if r.df:
        measures = [{"name": "Comparative fit index (CFI)", "value": fits["cfi"], "good": "0.95 or more"}, {"name": "Tucker-Lewis index (TLI)", "value": fits["tli"], "good": "0.95 or more"},
                    {"name": "Error of approximation (RMSEA)", "value": fits["rmsea"], "lo": fits["lo"], "hi": fits["hi"], "good": "0.06 or less"},
                    {"name": "Standardised residual (SRMR)", "value": fits["srmr"], "good": "0.08 or less"}]
        if not ctx.weighted:
            measures += [{"name": "AIC", "value": fits["aic"], "good": "Lower than another model's"}, {"name": "BIC", "value": fits["bic"], "good": "Lower than another model's"}]
        res.table("Measures of fit", [col("name", "", "text"), col("value", "Value"), col("lo", "90% CI from"), col("hi", "to"), col("good", "Usually wanted", "text")], measures,
                  [f"Chance of an RMSEA this high if it were really 0.05 or less: {fmt_p(fits['close'])}.", "CFI, TLI and RMSEA are worked out as if nobody had skipped an item, with Zhang and Savalei's correction, since gaps in the answers make a poor fit look better." if with_gaps else "CFI, TLI and RMSEA are the robust versions." if r.robust else "", "The usual limits are rules of thumb, not tests. A CFI or TLI of 0.90, an RMSEA of 0.08 and an SRMR of 0.10 are often accepted."])

    # -- the loadings
    rows, weak = [], []
    for j, items in enumerate(shape.loads):
        for k, i in enumerate(items):
            name = ("load", i, j)
            if abs(std[name][0]) < 0.4:
                weak.append(label[i] + (f" (on {heads[j]})" if names[i] in shared else ""))
            row = {"factor": heads[j] if k == 0 else "", "item": label[i], "b": f.L[i, j], **spreads(name), "r2": 1 - f.E[i, i] / f.S[i, i]}
            if name in f.at:
                row["se"] = se[f.at[name]]
            rows.append(row)
    res.table("Loadings", [col("factor", "Factor", "text"), col("item", "Item", "text"), col("b", "B"), col("se", "Std. error"), col("std", "Standardised"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p"), col("r2", "R²")], rows,
              ["Each factor is measured in the units of its first item, whose B is set to 1. p tests the standardised loading.", "R² is the share of an item's variance its factor explains. A standardised loading of 0.7 explains about half; below about 0.4 the item says little of its factor."])

    # -- each factor, and how they go together
    link = np.eye(m)
    for j, k in shape.links():
        link[j, k] = link[k, j] = std[("factor", j, k)][0]
    frows = []
    for j, items in enumerate(shape.loads):
        sums = np.zeros(p)
        sums[items] = 1.0
        shared = float((sums @ f.L[:, j]) ** 2 * f.P[j, j])
        omega = shared / float(sums @ f.S @ sums)
        ave = float(np.mean([std[("load", i, j)][0] ** 2 for i in items]))
        near = max((link[j, k] ** 2 for k in range(m) if k != j), default=None)
        row = {"factor": heads[j], "k": len(items), "var": f.P[j, j], "se": se[f.at[("factor", j, j)]], "omega": omega, "ave": ave, "near": near}
        frows.append(row)
    res.table("The factors", [col("factor", "", "text"), col("k", "Items", "int"), col("var", "Variance"), col("se", "Std. error"), col("omega", "Reliability (omega)"), col("ave", "Average variance extracted")] + ([col("near", "Largest squared correlation with another")] if m > 1 and shape.free else []), frows,
              ["Omega is the reliability of the items added up; 0.7 or more is usually wanted.", "Average variance extracted is the mean of the squared standardised loadings; 0.5 or more is usually wanted" + (", and more than the squared correlation with any other factor." if m > 1 and shape.free else ".")])
    if shape.links():
        res.table("Correlations between factors", [col("a", "", "text"), col("b", "", "text"), col("std", "Correlation"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p")],
                  [{"a": heads[j], "b": heads[k], **spreads(("factor", j, k))} for j, k in shape.links()])
    if shape.pairs:
        res.table("Correlations between errors", [col("a", "", "text"), col("b", "", "text"), col("std", "Correlation"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p")],
                  [{"a": label[i], "b": label[k], **spreads(("error", i, k))} for i, k in shape.pairs])

    better = improvements(r) if o["changes"] and r.df else []

    def said(x):
        a, b = (label[x["i"]], heads[x["j"]]) if x["kind"] == "load" else (label[x["i"]], label[x["j"]]) if x["kind"] == "error" else (heads[x["i"]], heads[x["j"]])
        return f"{a} also measures {b}" if x["kind"] == "load" else f"The errors of {a} and {b} are related" if x["kind"] == "error" else f"{a} and {b} are related"

    if better:
        top = [x for x in better[:10] if x["mi"] >= 3.84]
        if top:
            res.table("What would improve the fit most", [col("change", "If the model allowed that", "text"), col("mi", "Chi-square would fall by about", "num1"), col("std", "Expected value, standardised")], [{"change": said(x), "mi": x["mi"], "std": x["std"]} for x in top],
                      ["One change at a time, largest first; a fall of 3.84 is significant at 5%.", "Change a model only where you can say why. One tuned to these answers may not hold for others, so test it on new data."])

    # -- in words
    strong = max(rows, key=lambda x: abs(x["std"]))
    what = f"{m} factors" if m > 1 else "one factor"
    end = f"χ²({r.df}) = {fmt_num(chi)}, {fmt_p(r.p)}; CFI = {fmt_num(fits['cfi'], 3)}, RMSEA = {fmt_num(fits['rmsea'], 3)}, SRMR = {fmt_num(fits['srmr'], 3)}" if r.df else ""
    res.sentence((f"The model with {what} fitted the answers {word} ({end}). " if r.df else f"The model with {what} has as many parts as the items can tell it, so its fit cannot be tested. ")
                 + f"The standardised loadings ran from {fmt_num(min(x['std'] for x in rows))} to {fmt_num(max(x['std'] for x in rows))}" + (f", and {strong['item']} reflected its factor most strongly." if abs(strong["std"]) < 1 else "."))
    idea = f"that these {p} items measure {m} things" if m > 1 else f"that these {p} items measure one thing"
    good = sum(abs(x["std"]) >= 0.4 for x in rows)
    if r.df:
        res.plain({"well": f"The answers fit the idea {idea}.", "acceptably": f"The answers fit the idea {idea} fairly well, though not closely.", "poorly": f"The answers do not fit the idea {idea}."}[word]
                  + ("" if word == "poorly" else f" {'Every item goes' if good == len(rows) else f'{good} of the {len(rows)} links between an item and its factor are'} {'clearly with its factor' if good == len(rows) else 'clear'}."))
    else:
        res.plain(f"There are too few items to test the idea {idea}. The figures below show how strongly each item goes with {'its factor' if m > 1 else 'the rest'}.")
    if word == "poorly":
        res.notice("The model fits poorly, so do not rest much on its loadings or reliabilities. " + (f"The largest single fault: {said(better[0])[0].lower() + said(better[0])[1:] if better[0]['kind'] == 'error' else said(better[0])}." if better else "Look again at which items belong together."), "warn")
    wrong = [label[i] for i in range(p) if f.E[i, i] < 0]
    if wrong:
        res.notice(f"The error variance of {', '.join(wrong)} came out below nought, which cannot be. The sample is small for this model, or the model is wrong: too few items for a factor, or a cross-loading that is not there.", "warn")
    if m > 1 and np.linalg.eigvalsh(link)[0] < 1e-8 or np.any(np.diag(f.P) <= 0):
        res.notice("The factors' correlations came out beyond what is possible (a correlation above 1, or a set that cannot hold together). Two of the factors may really be one.", "warn")
    elif m > 1 and shape.free:
        j, k = max(shape.links(), key=lambda x: abs(link[x]))
        if abs(link[j, k]) > 0.85:
            res.notice(f"{heads[j]} and {heads[k]} are correlated {fmt_num(link[j, k])}, so high that these items may be measuring one thing. Compare the fit of a model that joins them.", "warn")
    if weak:
        res.notice(f"{'; '.join(weak[:4])}{' and others' if len(weak) > 4 else ''} {'has' if len(weak) == 1 else 'have'} a standardised loading below 0.4, so {'it says' if len(weak) == 1 else 'they say'} little about {'its' if len(weak) == 1 else 'their'} factor.")
    if n < 10 * count:
        res.notice(f"{n:,} cases is few for a model with {count} things to work out: at least 10 for each is a common guide. Treat the figures as rough.", "warn")

    if o["chart"] and p <= 40:
        key = lambda i, j: ("load", i, j)
        res.chart(told({"kind": "factors", "title": "Standardised loadings", "decimals": 2,
                        "items": [ctx.short(x, 34) for x in names],
                        "factors": [{"name": heads[j], "loads": [{"item": i, "std": std[key(i, j)][0], "p": spreads(key(i, j))["p"]} for i in items]} for j, items in enumerate(shape.loads)],
                        "links": [{"a": j, "b": k, "r": link[j, k], "p": spreads(("factor", j, k))["p"]} for j, k in shape.links()]},
                       f"The model with {what} fitted the answers {word}" if r.df else f"Loadings on {what}",
                       "A diagram of the model: each factor with a line to each of its items, thicker the more strongly the item reflects it, labelled with the standardised loading"
                       + (", and curves between the factors labelled with their correlations. " if shape.links() else ". ")
                       + " ".join(f"{heads[j]}: {', '.join(f'{ctx.short(names[i], 30)} {fmt_num(std[key(i, j)][0])}' for i in items[:8])}{' and others' if len(items) > 8 else ''}." for j, items in enumerate(shape.loads)), n=n))
    if o["residuals"] and p <= 40:
        sd = np.sqrt(np.diag(r.C))
        off = (r.C - f.S) / np.outer(sd, sd)
        a, b = max(((i, k) for i in range(p) for k in range(i)), key=lambda x: abs(off[x]))
        res.chart(told(heat_chart("Correlations the model misses", [ctx.short(x, 24) for x in names], [ctx.short(x, 24) for x in names], off.tolist()),
                       f"The model missed {ctx.short(names[a], 30)} and {ctx.short(names[b], 30)} by most ({fmt_num(off[a, b])})",
                       f"A grid of each pair of the {p} items: the correlation in the answers less the one the model gives. Beyond about 0.1 either way, the model misses something about the pair.", n=n))
    if o["save"]:
        if with_gaps:                           # the likeliest scores, given what each case did answer
            s = gaps.Answers(X).filled(r.mean, f.S) @ f.L @ f.P
        else:
            plain = np.asarray(ctx.w(df)) if ctx.weighted else np.ones(n)
            s = factor_scores(f, X - plain @ X / plain.sum())
        res.save = [{"name": heads[j], "label": f"{heads[j]} (factor score)", "measure": "scale", "values": pd.Series(s[:, j], index=df.index)} for j in range(m)]
    res.code = ctx.code_intro(names) + (_sketch_gaps if with_gaps else _sketch)(names, shape, ctx.weight if ctx.weighted else None)
    return res


def _implied(shape: Shape) -> str:
    """The part of the code that builds a model's covariances."""
    return f'''factors = {shape.loads!r}             # each factor's items, by position
errors = {shape.pairs!r}              # items whose errors may covary
links = {shape.links()!r}             # factors that may correlate
loads = [(i, j) for j, items in enumerate(factors) for i in items]


def implied(x):
    L, P, E = np.zeros((p, len(factors))), np.eye(len(factors)), np.diag(x[len(loads):len(loads) + p])
    for (i, j), v in zip(loads, x):
        L[i, j] = v
    rest = x[len(loads) + p:]
    for M, pairs, values in ((E, errors, rest), (P, links, rest[len(errors):])):
        for (i, j), v in zip(pairs, values):
            M[i, j] = M[j, i] = v
    return L @ P @ L.T + E'''


def _sketch(names: list[str], shape: Shape, weight: str | None) -> str:
    """The method in a page of SciPy: the same estimates, by a general
    optimiser."""
    return f'''from scipy.optimize import minimize

d = df[{names!r}].dropna()
n, p = d.shape
S = np.cov(d.to_numpy().T, bias=True{", aweights=w[d.index]" if weight else ""})
sd = np.sqrt(np.diag(S))
R = S / np.outer(sd, sd)
{_implied(shape)}

def misfit(x):
    M = implied(x)
    sign, logdet = np.linalg.slogdet(M)
    return logdet + np.trace(np.linalg.solve(M, R)) - np.linalg.slogdet(R)[1] - p if sign > 0 else 1e6


# From several beginnings, as there can be more than one place where no small step helps.
begin = np.random.default_rng(1)
starts = [np.r_[begin.uniform(0.1, 0.9, len(loads)), np.full(p, 0.6), np.zeros(len(errors) + len(links))] for _ in range(8)]
fit = min((minimize(misfit, x, method="BFGS") for x in starts), key=lambda f: f.fun)
print("chi-square", n * fit.fun, "df", p * (p + 1) // 2 - len(fit.x))       # before the robust correction
for (i, j), v in zip(loads, fit.x):
    print("factor", j + 1, d.columns[i], round(v, 3))      # standardised loadings
'''


def _sketch_gaps(names: list[str], shape: Shape, weight: str | None) -> str:
    """As _sketch, with each case counting for the items it answered."""
    return f'''from scipy.optimize import minimize

d = df[{names!r}].dropna(how="all")
n, p = d.shape
X = ((d - d.mean()) / d.std()).to_numpy()
weight = {"(w[d.index] * n / w[d.index].sum()).to_numpy()" if weight else "np.ones(n)"}
{_implied(shape)}


# The cases a pattern of answers at a time: how many, their means and their covariances.
seen = ~np.isnan(X)
patterns = []
for have in np.unique(seen, axis=0):
    rows = (seen == have).all(axis=1)
    x, v = X[rows][:, have], weight[rows]
    mean = v @ x / v.sum()
    patterns.append((have, v.sum(), mean, ((x - mean) * v[:, None]).T @ (x - mean) / v.sum()))


def misfit(x):
    """-2 times the log-likelihood of the answers there are, but for a constant."""
    means, M, total = x[:p], implied(x[p:]), 0.0
    if np.linalg.eigvalsh(M)[0] <= 0:
        return 1e9
    for have, count, mean, cov in patterns:
        part, off = M[np.ix_(have, have)], mean - means[have]
        total += count * (np.linalg.slogdet(part)[1] + np.trace(np.linalg.solve(part, cov + np.outer(off, off))))
    return total


# From several beginnings, as there can be more than one place where no small step helps.
begin = np.random.default_rng(1)
starts = [np.r_[np.zeros(p), begin.uniform(0.1, 0.9, len(loads)), np.full(p, 0.6), np.zeros(len(errors) + len(links))] for _ in range(4)]
fit = min((minimize(misfit, x, method="BFGS") for x in starts), key=lambda f: f.fun)
x = fit.x[p:]
sd = np.sqrt(np.diag(implied(x)))
for (i, j), v in zip(loads, x):
    print("factor", j + 1, d.columns[i], round(v / sd[i], 3))      # standardised loadings
'''
