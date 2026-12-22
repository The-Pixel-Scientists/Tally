"""The studentized range, for Tukey's and Games and Howell's comparisons:
the chance of a gap this wide between the largest and the smallest of k
means that do not differ.

SciPy works each one out alone, and twenty groups have 190 pairs, so an
analysis took half a minute. These take every pair at once, by the
trapezoid rule on two smooth integrals that die away at both ends, where
it settles very fast. They agree with SciPy to 1e-10 or better, and keep
their relative accuracy however small the chance is."""

from __future__ import annotations

import numpy as np
from scipy import special, stats


def sf(q, k: int, df) -> np.ndarray:
    """The chance of a studentized range above q, for k means and df degrees of freedom."""
    q, df = (np.atleast_1d(np.asarray(x, dtype="float64"))[:, None, None] for x in (q, df))
    q, df = np.broadcast_arrays(q, df)
    # over the log of the estimated spread, whose bulk leans low when q is far out
    side = np.sqrt(45 / df)
    lo, hi = -0.5 * np.log1p(q * q / (2 * df)) - side - 45 / df, np.minimum(side, 2.5)
    u = lo + (hi - lo) * np.linspace(0, 1, 400 if np.nanmin(df) < 5 else 128)[:, None]
    w = q * np.exp(u)
    # over the smallest of the means: the chance that not all the others lie within w above it
    first, last = -w / 2 - 8.5, 8.5
    z = first + (last - first) * np.linspace(0, 1, 96)
    above, beyond = special.log_ndtr(-z), special.log_ndtr(-z - w)
    with np.errstate(divide="ignore"):
        part = -np.exp((k - 1) * above - z * z / 2) * np.expm1((k - 1) * np.log1p(-np.exp(np.minimum(beyond - above, 0))))
    inner = k * part.sum(axis=-1, keepdims=True) * (last - first) / 95 / np.sqrt(2 * np.pi)
    density = np.exp(np.log(2) + df / 2 * np.log(df / 2) - special.gammaln(df / 2) + df * u - df * np.exp(2 * u) / 2)
    return np.minimum(1.0, (density * inner).sum(axis=(1, 2)) * ((hi - lo) / (u.shape[1] - 1))[:, 0, 0])


def isf(p: float, k: int, df) -> np.ndarray:
    """The studentized range with chance p of being passed, by the secant rule on the logs of both."""
    df, back = np.unique(np.atleast_1d(np.asarray(df, dtype="float64")), return_inverse=True)
    x0 = np.log(np.sqrt(2) * stats.t.isf(p / (k * (k - 1)), df))          # Bonferroni's, a little too wide
    x1 = x0 - 0.05
    f0, f1 = np.log(sf(np.exp(x0), k, df) / p), np.log(sf(np.exp(x1), k, df) / p)
    for _ in range(30):
        moving = np.abs(f1) > 1e-12
        if not moving.any():
            break
        step = np.where(moving & (f1 != f0), f1 * (x1 - x0) / np.where(f1 != f0, f1 - f0, 1), 0)
        x0, f0, x1 = x1, f1, x1 - np.clip(step, -1, 1)
        f1 = np.where(step != 0, np.log(sf(np.exp(x1), k, df) / p), f1)
    return np.exp(x1)[back]
