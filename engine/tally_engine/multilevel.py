"""Mixed models for a yes-or-no answer or a count: a logistic, Poisson or
negative binomial model in which each cluster has its own level and, if
asked, its own effect of one predictor (R: lme4::glmer, glmmTMB).

The clusters' own effects are not seen, so the likelihood is an average over
all they might be, one integral for each cluster. It is worked out by
adaptive Gauss-Hermite quadrature: the points are laid about where that
cluster's effect most likely is. lme4 with nAGQ = 25 does the same for a
varying level; its default is a single point (Laplace), which is near enough
in large clusters and falls short in small ones.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import digamma, expit, gammaln, polygamma

from .datasets import Problem
from .models import NOUGHT, SEPARATED, check_settled, evened, fit_glm

KINDS = ("logit", "poisson", "negbin")
POINTS = {1: 25, 2: 11}         # quadrature points each way: one varying effect, or two
BLOCK = 1_500_000               # cases times points worked on at once, to bound the memory
UNSETTLED = "The model did not settle on an answer. Try without the varying effect, with fewer predictors, or another kind of outcome."


@dataclass
class ClusteredFit:
    beta: np.ndarray
    cov: np.ndarray             # of beta, from the observed information of every parameter together
    between: np.ndarray         # the covariance of the clusters' own effects
    llf: float
    mu: np.ndarray              # what the model says of each case, its cluster's own effects taken in
    spread: float | None        # the negative binomial's size (theta; the variance is mu + mu^2 / theta)
    odd: float                  # the Pearson chi-square over its degrees of freedom: near 1 when the counts vary as the model says


def _terms(kind: str, y: np.ndarray, eta: np.ndarray, size: float, more: bool = True):
    """Each case's log likelihood, and its first and second derivative in eta
    (the second with its sign turned, so it is not negative)."""
    if kind == "logit":
        ll = y * eta - np.logaddexp(0, eta)
        if not more:
            return ll, None, None
        mu = expit(eta)
        return ll, y - mu, mu * (1 - mu)
    mu = np.exp(np.minimum(eta, 300))
    if kind == "poisson":
        return y * eta - mu, (y - mu) if more else None, mu
    share = expit(eta - np.log(size))           # mu / (mu + size), whatever their size
    ll = y * eta - (y + size) * np.logaddexp(eta, np.log(size))
    return ll, (y - (y + size) * share) if more else None, (y + size) * share * (1 - share)


class _Clusters:
    """The cases in order of their cluster, and sums over each cluster."""

    def __init__(self, codes: np.ndarray):
        self.order = np.argsort(codes, kind="stable")
        self.codes = codes[self.order]
        self.starts = np.flatnonzero(np.r_[True, np.diff(self.codes) != 0])
        self.k = len(self.starts)

    def sum(self, a: np.ndarray) -> np.ndarray:
        return np.add.reduceat(a, self.starts, axis=0)


def _modes(kind, y, base, V, c: _Clusters, size, u):
    """Where each cluster's own effects most likely are, and the curvature
    there: Newton's method on every cluster at once. V: the cases' columns
    times the factor of the covariance, so the effects sought are standard
    normal ones."""
    q = V.shape[1]
    eye = np.eye(q)

    def at(u):
        return c.sum(_terms(kind, y, base + np.sum(V * u[c.codes], axis=1), size, False)[0]) - 0.5 * np.sum(u * u, axis=1)

    here = at(u)
    for _ in range(100):
        _, first, second = _terms(kind, y, base + np.sum(V * u[c.codes], axis=1), size)
        g = c.sum(V * first[:, None]) - u
        H = c.sum(V[:, :, None] * V[:, None, :] * second[:, None, None]) + eye
        step = np.linalg.solve(H, g[:, :, None])[:, :, 0]
        gain = np.sum(g * step, axis=1)
        if not np.all(np.isfinite(gain)):
            raise Problem(UNSETTLED)
        if np.max(gain) < 1e-16:
            break
        scale = np.ones(c.k)
        for _ in range(40):
            trial = u + scale[:, None] * step
            new = at(trial)
            worse = ~(new >= here - 1e-10 * (1 + np.abs(here)))
            if not worse.any():
                break
            scale[worse] /= 2
        u, here = trial, new
    _, _, second = _terms(kind, y, base + np.sum(V * u[c.codes], axis=1), size)
    return u, c.sum(V[:, :, None] * V[:, None, :] * second[:, None, None]) + eye


def _grid(q: int, points: int) -> tuple[np.ndarray, np.ndarray]:
    """The quadrature's points for a standard normal, and the log of each
    one's weight over the normal density there."""
    x, w = np.polynomial.hermite_e.hermegauss(points)
    logs = np.log(w) + x * x / 2                # the weight over exp(-x^2/2)
    if q == 1:
        return x[:, None], logs
    a, b = np.meshgrid(x, x, indexing="ij")
    return np.column_stack([a.ravel(), b.ravel()]), (logs[:, None] + logs[None, :]).ravel()


class _Model:
    """The log likelihood of all the parameters together, with its slope and
    its information. The parameters are the coefficients, then the factor L
    of the clusters' covariance (LL'), row by row, then the log of the
    negative binomial's size."""

    def __init__(self, kind, y, X, Z, clusters: _Clusters, points: int):
        self.kind, self.y, self.X, self.Z, self.c = kind, y, X, Z, clusters
        self.p, self.q = X.shape[1], Z.shape[1]
        self.low = np.tril_indices(self.q)
        self.m = self.p + len(self.low[0]) + (kind == "negbin")
        self.nodes, self.logs = _grid(self.q, points)
        self.u = np.zeros((clusters.k, self.q))
        # Runs of whole clusters, each small enough to hold with every point.
        ends = np.append(clusters.starts[1:], len(y))
        most = max(BLOCK // len(self.logs), 1)
        self.runs, first = [], 0
        while first < clusters.k:
            last = max(int(np.searchsorted(ends, clusters.starts[first] + most, side="right")), first + 1)
            self.runs.append((first, last, clusters.starts[first], ends[last - 1]))
            first = last

    def split(self, theta):
        L = np.zeros((self.q, self.q))
        L[self.low] = theta[self.p:self.p + len(self.low[0])]
        return theta[:self.p], L, float(np.exp(theta[-1])) if self.kind == "negbin" else 1.0

    def __call__(self, theta, more: bool = False):
        beta, L, size = self.split(theta)
        base = self.X @ beta
        V = self.Z @ L
        self.u, H = _modes(self.kind, self.y, base, V, self.c, size, self.u)
        # The points about each cluster's mode: H^-1 = R R', u = mode + R x.
        R = np.linalg.cholesky(np.linalg.inv(H))
        u = self.u[:, None, :] + np.einsum("gab,kb->gka", R, self.nodes)                    # cluster, point, effect
        plain = self.logs + np.log(np.abs(np.diagonal(R, axis1=1, axis2=2))).sum(axis=1)[:, None] - 0.5 * np.sum(u * u, axis=2) - 0.5 * self.q * np.log(2 * np.pi)
        total, slope, info = 0.0, np.zeros(self.m), np.zeros((self.m, self.m))
        for first, last, a, b in self.runs:
            y, X, Z = self.y[a:b, None], self.X[a:b], self.Z[a:b]
            codes = self.c.codes[a:b] - self.c.codes[a]
            starts = self.c.starts[first:last] - a
            here = u[first:last]
            eta = base[a:b, None] + np.einsum("na,nka->nk", V[a:b], here[codes])
            ll, d1, d2 = _terms(self.kind, y, eta, size, more)
            each = plain[first:last] + np.add.reduceat(ll, starts, axis=0)
            top = each.max(axis=1, keepdims=True)
            share = np.exp(each - top)
            whole = share.sum(axis=1, keepdims=True)
            total += float((top[:, 0] + np.log(whole[:, 0])).sum())
            if not more:
                continue
            share /= whole
            # The slope is the average, over what the cluster's effects might be, of the slope were they known (Fisher);
            # the information is the average of its own, less how much that slope varies (Louis).
            weight = share[codes]
            S = np.empty((last - first, len(self.logs), self.m))
            for j in range(self.p):
                S[:, :, j] = np.add.reduceat(d1 * X[:, [j]], starts, axis=0)
            moved = []                                                                      # how eta moves with each entry of L
            for i, (r, s) in enumerate(zip(*self.low)):
                move = Z[:, [r]] * here[codes, :, s]
                moved.append(move)
                S[:, :, self.p + i] = np.add.reduceat(d1 * move, starts, axis=0)
            wd = weight * d2
            C = np.zeros((self.m, self.m))
            C[:self.p, :self.p] = X.T @ (wd.sum(axis=1)[:, None] * X)
            for i, move in enumerate(moved):
                C[self.p + i, :self.p] = X.T @ (wd * move).sum(axis=1)
                for j in range(i + 1):
                    C[self.p + i, self.p + j] = float(np.sum(wd * move * moved[j]))
            if self.kind == "negbin":
                part = expit(eta - np.log(size))                                            # mu / (mu + size)
                own = digamma(y + size) - digamma(size) - np.logaddexp(0, eta - np.log(size)) + part - y * (1 - part) / size
                S[:, :, -1] = np.add.reduceat(size * own, starts, axis=0)
                cross = size * part ** 2 - y * part * (1 - part)
                bend = polygamma(1, y + size) - polygamma(1, size) + part ** 2 / size + y * ((1 - part) / size) ** 2
                C[-1, :self.p] = X.T @ (weight * cross).sum(axis=1)
                for i, move in enumerate(moved):
                    C[-1, self.p + i] = float(np.sum(weight * cross * move))
                C[-1, -1] = -float(np.sum(weight * (size * size * bend + size * own)))
            mean = np.einsum("gk,gkm->gm", share, S)
            slope += mean.sum(axis=0)
            spare = np.sqrt(share)[:, :, None] * (S - mean[:, None, :])
            spare = spare.reshape(-1, self.m)
            info += np.tril(C) + np.tril(C, -1).T - spare.T @ spare
        if self.kind == "poisson":
            total -= float(gammaln(self.y + 1).sum())
        elif self.kind == "negbin":
            total += float((gammaln(self.y + size) - gammaln(size) - gammaln(self.y + 1)).sum() + len(self.y) * size * np.log(size))
        return (total, slope, info) if more else total


def fit_clustered(kind: str, y: np.ndarray, X: np.ndarray, codes: np.ndarray, slope: np.ndarray | None = None, points: int | None = None) -> ClusteredFit:
    """A model of this kind with a level of its own for each cluster and,
    given slope, an effect of its own of that predictor. By maximum
    likelihood: Newton's method on every parameter at once."""
    y, X = np.asarray(y, dtype="float64"), np.asarray(X, dtype="float64")
    clusters = _Clusters(codes)
    q = 1 if slope is None else 2
    # The sums are done with the predictors evened out, and the answer turned back into their own units.
    E, back = evened(X)
    centre, spread = (0.0, 1.0) if slope is None else (float(slope.mean()), float(slope.std()) or 1.0)
    Z = np.ones((len(y), 1)) if slope is None else np.column_stack([np.ones(len(y)), (slope - centre) / spread])
    words = SEPARATED if kind == "logit" else NOUGHT
    first = fit_glm(y, X, "logit" if kind == "logit" else "poisson")                        # refuses what has no finite answer
    model = _Model(kind, y[clusters.order], E[clusters.order], Z[clusters.order], clusters, points or POINTS[q])
    p, low = model.p, model.low
    start = [np.linalg.solve(back, first.beta), np.where(low[0] == low[1], 0.5, 0.0)]
    if kind == "negbin":
        extra = float(np.mean((y - first.mu) ** 2 - first.mu) / np.mean(first.mu ** 2))      # the variance is mu + mu^2 / size
        start.append([-np.log(np.clip(extra, 0.02, 20))])
    theta = np.concatenate(start)
    value, gradient, info = model(theta, True)
    for _ in range(100):
        sizes, axes = np.linalg.eigh(info)
        steady = np.maximum(np.abs(sizes), 1e-6 * np.abs(sizes).max())                      # uphill even where the surface bends the wrong way
        step = axes @ ((axes.T @ gradient) / steady)
        step *= min(1.0, 3.0 / max(float(np.abs(step).max()), 1e-300))
        gain = float(gradient @ step)
        if gain < 1e-12:
            break
        size = 1.0
        while size > 1e-6:
            new = model(theta + size * step)
            if np.isfinite(new) and new >= value - 1e-9 * (1 + abs(value)):
                break
            size /= 2
        else:
            if gain > 1e-5:
                raise Problem(UNSETTLED)
            break
        theta = theta + size * step
        if kind == "negbin" and theta[-1] > np.log(1e5):                                     # no more spread than a Poisson model's: that is the answer
            return fit_clustered("poisson", y, X, codes, slope, points)
        value, gradient, info = model(theta, True)
        if np.max(np.abs(E @ theta[:p])) > 200:
            raise Problem(words)
    else:
        raise Problem(UNSETTLED)
    b, L, extra = model.split(theta)
    sizes, axes = np.linalg.eigh(info)
    known = sizes > 1e-9 * sizes.max()                                                      # with a variance of nought the entries beside it are nobody's to tell
    inverse = (axes[:, known] / sizes[known]) @ axes[:, known].T
    beta, cov = back @ b, back @ inverse[:p, :p] @ back.T
    check_settled(beta, cov, X, words)
    eta = model.X @ b + np.sum((model.Z @ L) * model.u[clusters.codes], axis=1)
    fitted = expit(eta) if kind == "logit" else np.exp(eta)
    mu = np.empty(len(y))
    mu[clusters.order] = fitted
    varies = mu * (1 - mu) if kind == "logit" else mu + (mu ** 2 / extra if kind == "negbin" else 0)
    T = np.eye(q)
    if q == 2:                                                                              # from the centred slope to the slope as it is
        T = np.array([[1.0, -centre / spread], [0.0, 1.0 / spread]])
    D = L @ L.T
    D[np.abs(D) < 1e-9] = 0.0
    return ClusteredFit(beta, cov, T @ D @ T.T, value, mu, extra if kind == "negbin" else None, float(np.sum((y - mu) ** 2 / varies) / max(len(y) - model.m, 1)))
