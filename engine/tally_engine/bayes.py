# SPDX-License-Identifier: AGPL-3.0-or-later
"""The sums behind the Bayesian tests (procedures/bayes.py).

Every test here has a prior chosen so that all but one or two of its
unknowns can be integrated out on paper. The rest is one smooth integral,
done on a grid, so a result has no random numbers in it: the same data
give the same figures every time, and there is no chain to check.

The priors are the ones R's BayesFactor package uses, and the figures are
checked against it (tests/reference/make_bayes_reference.R). The methods
are written out here from the papers:

  t-tests, ANOVA and regression   Rouder et al. (2009, 2012); Rouder and
                                  Morey (2012); Liang et al. (2008)
  correlation                     Ly, Verhagen and Wagenmakers (2016)
  crosstab                        Gunel and Dickey (1974); Jamil et al. (2017)

Bayes factors are worked out and handed back as natural logarithms: with a
few hundred cases they pass what a number can hold.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import special, stats
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq

FAR = 40.0              # how far below its peak a log density is dropped: e^-40 of it, under a double's last figure


def on_grid(log_density, lo=-60.0, hi=120.0, points=1201) -> tuple[np.ndarray, np.ndarray]:
    """A smooth, single-peaked density over the whole line, as an even grid
    that covers it and the log of each point's share of the integral. The
    trapezium rule on such a density is exact to a double's precision once
    the steps are finer than its peak."""
    for _ in range(12):
        u = np.linspace(lo, hi, 2001)
        d = log_density(u)
        d = np.where(np.isnan(d), -np.inf, d)
        near = np.flatnonzero(d > d.max() - FAR)
        a, b = u[max(near[0] - 1, 0)], u[min(near[-1] + 1, len(u) - 1)]
        if len(near) > 200:
            break
        lo, hi = a, b
    u = np.linspace(a, b, points)
    return u, log_density(u) + math.log(u[1] - u[0])


def log_t_below(t, dof: float) -> np.ndarray:
    """log P(T < t) for Student's t, however far out t is. SciPy's cdf is
    nought once the chance is under 1e-308, which a mean 2.5 standard
    deviations from the value tested reaches with 1,000 cases. There the
    chance is half an incomplete beta function, whose log is taken from
    its continued fraction (Lentz's method; DLMF 8.17.22)."""
    t = np.asarray(t, dtype="float64")
    p = stats.t.cdf(t, dof)
    out = np.log(np.maximum(p, 1e-300))
    far = np.flatnonzero((p < 1e-280) & (t < 0))
    if not len(far):
        return out
    a, b = dof / 2, 0.5
    x2 = t[far] ** 2
    x, log_x, log_y = dof / (dof + x2), -np.log1p(x2 / dof), -np.log1p(dof / x2)        # y = 1 - x
    c, d = np.ones_like(x), 1 / (1 - (a + b) * x / (a + 1))
    f = d.copy()
    for m in range(1, 10_000):
        for step in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)), -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 / (1 + step * d)
            c = 1 + step / c
            f *= c * d
        if np.max(np.abs(c * d - 1)) < 1e-15:
            break
    out[far] = math.log(0.5) + a * log_x + b * log_y - math.log(a) - special.betaln(a, b) + np.log(f)
    return out


def crossing(cdf, p: float, lo: float, hi: float) -> float:
    """Where a rising function of one number reaches p, looking outwards from lo to hi."""
    step = hi - lo
    while cdf(lo) > p:
        lo -= step
        step *= 2
    step = hi - lo
    while cdf(hi) < p:
        hi += step
        step *= 2
    return float(brentq(lambda x: cdf(x) - p, lo, hi, xtol=1e-12 * max(abs(lo), abs(hi), 1e-300), rtol=1e-12))


class Linear:
    """A linear model y = a + Xb + e against one with no b, under the prior
    b / sd ~ Normal(0, g), g ~ inverse gamma(1/2, width^2 / 2), which makes b
    a Cauchy; the average and the spread take the usual flat priors.

    XX, Xy: the predictors' cross-products and theirs with y, each about its
    mean (or as they stand, for a model with no average to allow for).
    ss: y's sum of squares, likewise. dof: the cases, less one for the average.
    """

    def __init__(self, XX, Xy, ss: float, dof: int, width: float):
        self.XX, self.Xy = np.atleast_2d(np.asarray(XX, dtype="float64")), np.atleast_1d(np.asarray(Xy, dtype="float64"))
        self.L, self.U = np.linalg.eigh(self.XX)
        if self.L[0] <= 1e-10 * self.L[-1]:
            raise np.linalg.LinAlgError("the predictors repeat one another")
        self.z = self.U.T @ self.Xy
        self.ss, self.dof, self.width = float(ss), int(dof), float(width)
        self.explained = self.z ** 2 / self.L
        self.left = max(self.ss - float(self.explained.sum()), 0.0)        # what least squares leaves over
        if self.left <= 1e-14 * self.ss:
            raise np.linalg.LinAlgError("the model fits the data exactly")
        half = width ** 2 / 2

        def log_density(u):                 # over u = log g, the Bayes factor for one g times the prior of g
            shrink = 1 + np.exp(u)[:, None] * self.L
            rest = self.left + (self.explained / shrink).sum(axis=1)
            fit = -0.5 * np.log(shrink).sum(axis=1) - self.dof / 2 * np.log(rest / self.ss)
            return fit + 0.5 * math.log(half) - special.gammaln(0.5) - u / 2 - half * np.exp(-u)

        self.log_density = log_density
        u, part = on_grid(log_density)
        self.log_bf = float(special.logsumexp(part))
        weight = np.exp(part - self.log_bf)
        keep = weight > 1e-15
        self.weight = weight[keep] / weight[keep].sum()
        self.g = np.exp(u[keep])
        self.shrink = 1 + self.g[:, None] * self.L
        self.rest = self.left + (self.explained / self.shrink).sum(axis=1)

    def about(self, c, plus: float = 0.0, extra: float = 0.0) -> "Effect":
        """What the data say of c'b (plus a number): for each g, a t
        distribution. extra: more variance, in units of the model's own, for
        a group's mean, which carries the average's uncertainty too."""
        c = np.atleast_1d(np.asarray(c, dtype="float64")) @ self.U
        cov = self.g[:, None] / self.shrink
        return Effect(self, plus + (c * self.z * cov).sum(axis=1), (c ** 2 * cov).sum(axis=1) + extra)

    def one_way(self, above: bool) -> float:
        """With one effect: the log Bayes factor for its being above nought
        (or below) against its being nought. Integrated afresh and not taken
        as a share of the two-way one, whose far tail would be lost."""
        sign = 1 if above else -1

        def log_density(u):
            g = np.exp(u)
            shrink = 1 + g * self.L[0]
            rest = self.left + self.explained[0] / shrink
            t = self.U[0, 0] * self.z[0] * np.sqrt(g / shrink * self.dof / rest)
            return self.log_density(u) + math.log(2) + log_t_below(sign * t, self.dof)

        return float(special.logsumexp(on_grid(log_density)[1]))


class Effect:
    """The posterior of one quantity in a Linear model: a mixture over g."""

    def __init__(self, model: Linear, at, var):
        self.m, self.at, self.var = model, at, var
        self.scale = np.sqrt(model.rest / model.dof * var)

    def below(self, x: float) -> float:
        return float(self.m.weight @ stats.t.cdf((x - self.at) / self.scale, self.m.dof))

    def above(self, x: float) -> float:
        return float(self.m.weight @ stats.t.sf((x - self.at) / self.scale, self.m.dof))

    def quantiles(self, ps=(0.025, 0.5, 0.975)) -> list[float]:
        mid, wide = float(self.m.weight @ self.at), float(self.scale.max())
        return [crossing(self.below, p, mid - 4 * wide, mid + 4 * wide) for p in ps]

    def standardised(self) -> "Standardised":
        return Standardised(self)


class Standardised:
    """The same quantity divided by the cases' standard deviation, which is
    itself uncertain: a mixture of normals over g and the spread."""

    def __init__(self, e: Effect):
        dof = e.m.dof
        v, part = on_grid(lambda v: dof / 2 * v - np.exp(v) / 2, -80.0, 40.0, 100)       # v = log of ss / variance, a chi-square
        w = np.exp(part - special.logsumexp(part))
        gw = np.flatnonzero(e.m.weight > 1e-12)
        gw = gw[:: max(1, len(gw) // 200)]
        inverse_sd = np.sqrt(np.exp(v)[None, :] / e.m.rest[gw][:, None])
        self.at = (e.at[gw][:, None] * inverse_sd).ravel()
        self.sd = np.repeat(np.sqrt(e.var[gw]), len(v))
        weight = (e.m.weight[gw][:, None] * w[None, :]).ravel()
        keep = weight > 1e-14
        self.at, self.sd, self.weight = self.at[keep], self.sd[keep], weight[keep] / weight[keep].sum()

    def below(self, x: float) -> float:
        return float(self.weight @ special.ndtr((x - self.at) / self.sd))

    def density(self, xs) -> np.ndarray:
        return np.array([float(self.weight @ (np.exp(-0.5 * ((x - self.at) / self.sd) ** 2) / self.sd)) for x in xs]) / math.sqrt(2 * math.pi)

    def quantiles(self, ps=(0.025, 0.5, 0.975)) -> list[float]:
        mid = float(self.weight @ self.at)
        wide = math.sqrt(float(self.weight @ ((self.at - mid) ** 2 + self.sd ** 2)))
        return [crossing(self.below, p, mid - 4 * wide, mid + 4 * wide) for p in ps]


def one_mean(x, value: float, width: float) -> Linear:
    """The mean of x against a value, on the scale of x's own spread."""
    y = np.asarray(x, dtype="float64") - value
    return Linear(len(y), y.sum(), float(y @ y), len(y), width)


def two_means(x1, x2, width: float) -> Linear:
    """The first group's mean less the second's."""
    x1, x2 = np.asarray(x1, dtype="float64"), np.asarray(x2, dtype="float64")
    n1, n2 = len(x1), len(x2)
    n = n1 * n2 / (n1 + n2)
    d = x1.mean() - x2.mean()
    within = float(((x1 - x1.mean()) ** 2).sum() + ((x2 - x2.mean()) ** 2).sum())
    return Linear(n, n * d, within + n * d * d, n1 + n2 - 1, width)


class Groups(Linear):
    """Several groups' means, their departures from the average drawn from
    one prior and adding up to nothing (fixed effects)."""

    def __init__(self, groups: list[np.ndarray], width: float):
        k = len(groups)
        self.n = np.array([len(g) for g in groups], dtype="float64")
        self.mean = np.array([g.mean() for g in groups])
        N = self.n.sum()
        self.grand = float(self.n @ self.mean / N)
        # k - 1 columns that span the ways k numbers can depart from their own average
        self.Q = np.linalg.eigh(np.eye(k) - 1 / k)[1][:, 1:]
        self.centre = self.n @ self.Q / N
        C = self.Q - self.centre
        between = self.n * (self.mean - self.grand)
        ss = float(sum(((g - m) ** 2).sum() for g, m in zip(groups, self.mean)) + between @ (self.mean - self.grand))
        super().__init__(C.T @ (self.n[:, None] * C), C.T @ between, ss, int(N) - 1, width)
        self.N = float(N)

    def group(self, j: int) -> Effect:
        return self.about(self.Q[j] - self.centre, plus=self.grand, extra=1 / self.N)

    def difference(self, i: int, j: int) -> Effect:
        return self.about(self.Q[i] - self.Q[j])


class Regression(Linear):
    """y on several measures, each effect's prior scaled by the predictors'
    own spread and overlap (the Zellner-Siow prior)."""

    def __init__(self, X, y, width: float):
        X, y = np.asarray(X, dtype="float64"), np.asarray(y, dtype="float64")
        n = len(y)
        X = X - X.mean(axis=0)
        sd = np.sqrt((X ** 2).mean(axis=0))
        if not (sd > 0).all():
            raise np.linalg.LinAlgError("a predictor does not vary")
        y = y - y.mean()
        Z = X / sd
        L, U = np.linalg.eigh(Z.T @ Z / n)
        if L[0] <= 1e-10 * L[-1]:
            raise np.linalg.LinAlgError("the predictors repeat one another")
        self.back = (U / np.sqrt(L)) @ U.T / sd[:, None]      # from the scaled effects to each predictor's own units
        W = Z @ (U / np.sqrt(L)) @ U.T
        super().__init__(W.T @ W, W.T @ y, float(y @ y), n - 1, width)

    def coefficient(self, j: int) -> Effect:
        return self.about(self.back[j])


# ---------------------------------------------------------------- one unknown on a grid

class OneUnknown:
    """The posterior of a single number x (a correlation, a share), worked
    out over u, which stretches x's range over the whole line."""

    def __init__(self, log_likelihood, log_prior, to_x, to_u, slope, u0: float):
        """log_prior: of u. slope: of x at u. u0: the value tested, about
        which the prior is even."""
        null = float(log_likelihood(np.array([u0]))[0])
        self.log_prior, self.to_x, self.to_u, self.slope, self.u0 = log_prior, to_x, to_u, slope, u0
        self.log_density = lambda u: log_likelihood(u) + log_prior(u) - null
        self.u, part = on_grid(self.log_density, -45.0, 45.0, 2001)
        self.log_bf = float(special.logsumexp(part))
        w = np.exp(part - self.log_bf)
        self.c = np.cumsum(w) - w / 2          # the share up to each point

    def one_way(self, above: bool) -> float:
        """The log Bayes factor for a value above (or below) the one tested."""
        sign = 1 if above else -1
        part = on_grid(lambda s: self.log_density(self.u0 + sign * np.exp(s)) + s, -60.0, 5.0)[1]
        return float(special.logsumexp(part)) + math.log(2)

    def quantiles(self, ps=(0.025, 0.5, 0.975)) -> list[float]:
        keep = np.concatenate([[True], np.diff(self.c) > 1e-15])
        at = PchipInterpolator(self.c[keep], self.u[keep])
        return [float(self.to_x(at(p))) for p in ps]

    def density(self, xs) -> np.ndarray:
        u = self.to_u(np.asarray(xs, dtype="float64"))
        return np.exp(self.log_density(u) - self.log_bf) / self.slope(u)

    def prior(self, xs) -> np.ndarray:
        u = self.to_u(np.asarray(xs, dtype="float64"))
        return np.exp(self.log_prior(u)) / self.slope(u)


def correlation(r: float, n: int, width: float) -> OneUnknown:
    """A correlation, under a beta prior stretched over -1 to 1."""
    a = 1 / width

    def log_likelihood(u):
        rho = np.tanh(u)
        log_rest = 2 * (math.log(2) - np.logaddexp(u, -u))                 # log(1 - rho^2), exact near the ends
        return (n - 1) / 2 * log_rest - (n - 1.5) * np.log1p(-rho * r) + np.log(special.hyp2f1(0.5, 0.5, n - 0.5, (1 + rho * r) / 2))

    def log_prior(u):
        log_rest = 2 * (math.log(2) - np.logaddexp(u, -u))
        return a * log_rest - (2 * a - 1) * math.log(2) - special.betaln(a, a)       # with the stretch's own 1 - rho^2

    return OneUnknown(log_likelihood, log_prior, np.tanh, np.arctanh, lambda u: 1 - np.tanh(u) ** 2, 0.0)


def log_logistic(u, at: float, scale: float):
    z = (np.asarray(u, dtype="float64") - at) / scale
    return -np.logaddexp(0, z) - np.logaddexp(0, -z) - math.log(scale)


def share(count: int, n: int, value: float, width: float) -> OneUnknown:
    """A share, its log odds drawn about the value's by a logistic prior."""
    def log_likelihood(u):
        return -count * np.logaddexp(0, -u) - (n - count) * np.logaddexp(0, u)

    at = float(special.logit(value))
    return OneUnknown(log_likelihood, lambda u: log_logistic(u, at, width), special.expit, special.logit, lambda u: special.expit(u) * special.expit(-u), at)


# ---------------------------------------------------------------- a crosstab

def log_dirichlet(a) -> float:
    a = np.asarray(a, dtype="float64")
    return float(special.gammaln(a).sum() - special.gammaln(a.sum()))


def crosstab(counts, fixed: str, prior: float = 1.0) -> float:
    """The log Bayes factor for rows and columns that go together, against
    ones that do not. fixed: what was settled before anyone was counted:
    the "total", or how many are in each of the "cols" or "rows". prior:
    the cases each cell is taken to hold beforehand."""
    y = np.asarray(counts, dtype="float64")
    if fixed == "rows":
        return crosstab(y.T, "cols", prior)
    a = np.full(y.shape, float(prior))
    R, C = y.shape
    # Left with no link, the rows' shares have the prior that the cells' own implies when their overlap is counted once
    rows, cols = a.sum(axis=1) - (C - 1), a.sum(axis=0) - (R - 1)
    together = log_dirichlet((y + a).ravel()) - log_dirichlet(a.ravel())
    apart = log_dirichlet(y.sum(axis=1) + rows) - log_dirichlet(rows)
    if fixed == "cols":
        # The columns' own sizes say nothing of a link: what they add to the first is taken out
        apart += log_dirichlet(y.sum(axis=0) + a.sum(axis=0)) - log_dirichlet(a.sum(axis=0))
    else:
        apart += log_dirichlet(y.sum(axis=0) + cols) - log_dirichlet(cols)
    return together - apart


class Shares:
    """The difference between two independent shares, each a beta."""

    def __init__(self, a1, b1, a2, b2):
        self.first, self.second = stats.beta(a1, b1), stats.beta(a2, b2)

        def log_density(u):
            return a2 * -np.logaddexp(0, -u) + b2 * -np.logaddexp(0, u) - special.betaln(a2, b2)

        u, part = on_grid(log_density, -60.0, 60.0, 400)
        w = np.exp(part)
        self.p2, self.w = special.expit(u), w / w.sum()

    def below(self, d: float) -> float:
        return float(self.w @ self.first.cdf(np.clip(self.p2 + d, 0, 1)))

    def quantiles(self, ps=(0.025, 0.5, 0.975)) -> list[float]:
        return [float(brentq(lambda d: self.below(d) - p, -1, 1, xtol=1e-10)) for p in ps]
