"""Answers in a few ordered steps (two to ten), taken as cuts of something
smooth underneath: a normal variable for each item, cut at its thresholds.

The correlations between those variables are the polychoric ones. Each
item's thresholds come from its own percentages, and then each pair's
correlation from its table by maximum likelihood (Olsson 1979's two steps).

A pair's estimate moves with a case only through the cell of the table the
case is in. So all that is needed for the estimates' covariance (Muthen
1984) is a table for each pair of what a case in each cell does to it, and
the rest is looking up.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import log_ndtr, ndtr, ndtri

from . import survey

SLICE = 20_000
PAIRS = 256             # worked out together
HIGHEST = 0.999         # a correlation past this has no estimate
NODES, WEIGHTS = np.polynomial.legendre.leggauss(64)


LOG_ROOT = np.log(2 * np.pi) / 2


def phi(x):
    return np.exp(-0.5 * np.minimum(x ** 2, 1e4)) / np.sqrt(2 * np.pi)


def both_below(h: np.ndarray, k: np.ndarray, rho: np.ndarray) -> np.ndarray:
    """The chance that two standard normals with correlation rho are below h
    and k (finite): the integral, over the correlation up to rho, of their
    density at (h, k), with sin(t) for the correlation (Drezner and
    Wesolowsky 1990)."""
    top = np.arcsin(rho)[..., None]
    t = top * (NODES + 1) / 2
    s, c2 = np.sin(t), np.cos(t) ** 2
    h, k = h[..., None], k[..., None]
    inside = np.exp(-(h ** 2 + k ** 2 - 2 * h * k * s) / (2 * c2))
    return ndtr(h[..., 0]) * ndtr(k[..., 0]) + (inside @ WEIGHTS) * top[..., 0] / (4 * np.pi)


def corners(a: np.ndarray, b: np.ndarray, rho: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For pairs of items with thresholds a and b (rows; inf where an item
    has fewer): each cell's probability, and its slope for rho."""
    m, r, s = len(rho), a.shape[1] + 2, b.shape[1] + 2
    P, D = np.zeros((m, r, s)), np.zeros((m, r, s))
    P[:, -1, 1:-1], P[:, 1:-1, -1], P[:, -1, -1] = ndtr(b), ndtr(a), 1.0
    h, k = np.broadcast_arrays(a[:, :, None], b[:, None, :])
    R = np.broadcast_to(rho[:, None, None], h.shape)
    real = np.isfinite(h) & np.isfinite(k)
    inner, slope = ndtr(np.minimum(h, k)), np.zeros(h.shape)        # where one is inf, the other's own share
    hh, kk, rr = h[real], k[real], R[real]
    inner[real] = both_below(hh, kk, rr)
    slope[real] = np.exp(-(hh ** 2 + kk ** 2 - 2 * rr * hh * kk) / (2 * (1 - rr ** 2))) / (2 * np.pi * np.sqrt(1 - rr ** 2))
    P[:, 1:-1, 1:-1], D[:, 1:-1, 1:-1] = inner, slope
    cells = lambda M: np.diff(np.diff(M, axis=1), axis=2)
    return np.maximum(cells(P), 0.0), cells(D)


@dataclass
class Steps:
    """The items' thresholds and the correlations underneath."""
    values: list[np.ndarray]        # each item's answers, in order
    cuts: list[np.ndarray]          # and its thresholds
    R: np.ndarray
    noise: np.ndarray               # the correlations' covariance, by pairs (i < j), times the number of cases less 1
    empty: int                      # pairs with a cell nobody is in


def read(X: np.ndarray, w=None) -> Steps:
    """X: the cases' answers, nan where there is none; a pair uses the cases
    with both. w: their weights (with their design), adding up to the number
    of cases."""
    n, p = X.shape
    v = np.ones(n) if w is None else np.asarray(w, dtype=float)
    values, codes = [], np.zeros((n, p), dtype=int)
    for i in range(p):
        have = ~np.isnan(X[:, i])
        kinds, at = np.unique(X[have, i], return_inverse=True)
        values.append(kinds)
        codes[have, i], codes[~have, i] = at.reshape(-1), -1
    K = max(len(x) for x in values)
    held = [(codes[:, i][:, None] == np.arange(K)) * 1.0 for i in range(p)]
    share = np.array([v @ h for h in held])                 # each item's answers, weighted
    size = share.sum(axis=1)
    below = np.cumsum(share, axis=1)[:, :-1] / size[:, None]
    steps = np.array([len(x) for x in values])
    a = np.where(np.arange(K - 1) < steps[:, None] - 1, ndtri(np.clip(below, 0, 1)), np.inf)
    # What a case in each category does to each of its item's thresholds.
    with np.errstate(divide="ignore", invalid="ignore"):
        nudge = np.where(np.isfinite(a)[:, None, :], ((np.arange(K)[None, :, None] <= np.arange(K - 1)[None, None, :]) - below[:, None, :]) / (phi(a) * size[:, None])[:, None, :], 0.0)

    one, two = np.triu_indices(p, 1)
    every = np.hstack(held)
    tables = (every * v[:, None]).T @ every
    tables = np.array([tables[i * K:(i + 1) * K, j * K:(j + 1) * K] for i, j in zip(one, two)])
    possible = (np.arange(K) < steps[one][:, None])[:, :, None] & (np.arange(K) < steps[two][:, None])[:, None, :]
    bare = (tables == 0) & possible
    small = (steps[one] == 2) & (steps[two] == 2) & (bare.sum(axis=(1, 2)) == 1)
    fitted = tables.copy()
    for t in np.flatnonzero(small):         # one empty cell of four would give a correlation of 1: half a case is moved into it
        way = 0.5 if bare[t, 0, 0] or bare[t, 1, 1] else -0.5
        fitted[t, :2, :2] += way * np.array([[1, -1], [-1, 1]])
    rho, touch = np.zeros(len(one)), np.zeros((len(one), K, K))
    for first in range(0, len(one), PAIRS):
        at = slice(first, first + PAIRS)
        rho[at] = settle(a[one[at]], a[two[at]], fitted[at])
        touch[at] = moved_by(a[one[at]], a[two[at]], rho[at], tables[at], nudge[one[at]], nudge[two[at]])
    R = np.eye(p)
    R[one, two] = R[two, one] = rho

    def sway(rows) -> np.ndarray:
        """What each of these cases does to each correlation."""
        out = np.empty((len(codes[rows]), len(one)))
        for t, (i, j) in enumerate(zip(one, two)):
            ci, cj = codes[rows, i], codes[rows, j]
            both, x = (ci >= 0) & (cj >= 0), touch[t][ci, cj]
            # a case with only one of the two still moved that item's thresholds
            out[:, t] = np.where(both, x, 0.0)
            if (~both).any():
                own = lone[0][t][ci] * ((ci >= 0) & (cj < 0)) + lone[1][t][cj] * ((cj >= 0) & (ci < 0))
                out[:, t] += own
        return out

    lone = _alone(a, one, two, rho, tables, nudge)
    if w is None:
        noise = sum(z.T @ z for z in (sway(slice(s, s + SLICE)) for s in range(0, n, SLICE))) * n / (n - 1)        # as total_cov has it
    else:
        noise = survey.total_cov(np.asarray(w)[:, None] * sway(slice(None)), w)
    return Steps(values, [x[: s - 1] for x, s in zip(a, steps)], R, noise * (n - 1), int(bare.any(axis=(1, 2)).sum()))


def settle(a: np.ndarray, b: np.ndarray, tables: np.ndarray) -> np.ndarray:
    """Each pair's likeliest correlation given the thresholds: Fisher's
    scoring on its hyperbolic arctangent."""
    n = tables.sum(axis=(1, 2))
    z, last = np.zeros(len(n)), np.full(len(n), np.inf)
    cap = np.arctanh(HIGHEST)
    for _ in range(200):
        rho = np.tanh(z)
        P, D = corners(a, b, rho)
        P = np.maximum(P, 1e-300)
        d = 1 - rho ** 2
        slope = (tables * D / P).sum(axis=(1, 2)) * d
        info = n * (D ** 2 / np.where(P > 1e-280, P, np.inf)).sum(axis=(1, 2)) * d ** 2
        step = np.clip(slope / np.maximum(info, 1e-12 * n), -0.5, 0.5)
        step = np.where(np.sign(step) == -np.sign(last), np.clip(step, -np.abs(last) * 0.7, np.abs(last) * 0.7), step)      # overshooting: come in
        z, last = np.clip(z + step, -cap, cap), step
        if np.all((np.abs(step) < 1e-12) | (np.abs(z) >= cap)):
            break
    return np.tanh(z)


def _slopes(a, b, rho):
    """Each cell's probability, and its slopes for rho and for each threshold of either item."""
    P, D = corners(a, b, rho)
    root = np.sqrt(1 - rho ** 2)[:, None, None]
    r = rho[:, None, None]

    def across(x, y, r, root):              # moving threshold x: what is just below it, less what is just above, by the other's cells
        real = np.where(np.isfinite(x), x, 0.0)
        edge = np.concatenate([np.full((len(y), 1), -np.inf), y, np.full((len(y), 1), np.inf)], axis=1)
        return np.where(np.isfinite(x), phi(real), 0.0)[:, :, None] * np.diff(ndtr((edge[:, None, :] - r * real[:, :, None]) / root), axis=2)

    return P, D, across(a, b, r, root), across(b, a, r, root)


def _pull(a, b, rho, tables):
    """(each cell's slope for rho; the information; and how the slope pairs
    with those for either item's thresholds, all summed over the cases)."""
    P, D, A, B = _slopes(a, b, rho)
    safe = np.where(P > 1e-280, P, np.inf)
    lean = D / safe
    held = tables * lean / safe
    # threshold k adds to row k and takes from row k + 1
    ka = ((held[:, :-1] - held[:, 1:]) * A).sum(axis=2)
    kb = ((held[:, :, :-1] - held[:, :, 1:]) * B.transpose(0, 2, 1)).sum(axis=1)
    return lean, (tables * lean ** 2).sum(axis=(1, 2)), ka, kb


def moved_by(a, b, rho, tables, na, nb) -> np.ndarray:
    """What a case in each cell does to the correlation: through its own
    slope, and through both items' thresholds."""
    lean, info, ka, kb = _pull(a, b, rho, tables)
    return (lean - np.einsum("tk,tck->tc", ka, na)[:, :, None] - np.einsum("tk,tck->tc", kb, nb)[:, None, :]) / info[:, None, None]


def _alone(a, one, two, rho, tables, nudge) -> tuple[np.ndarray, np.ndarray]:
    """What a case that answered only one of a pair does to it."""
    out = ([], [])
    for first in range(0, len(one), PAIRS):
        at = slice(first, first + PAIRS)
        _, info, ka, kb = _pull(a[one[at]], a[two[at]], rho[at], tables[at])
        out[0].append(-np.einsum("tk,tck->tc", ka, nudge[one[at]]) / info[:, None])
        out[1].append(-np.einsum("tk,tck->tc", kb, nudge[two[at]]) / info[:, None])
    return np.concatenate(out[0]), np.concatenate(out[1])


def likeliest(codes_of: list[np.ndarray], cuts: list[np.ndarray], L: np.ndarray, P: np.ndarray) -> np.ndarray | None:
    """Each case's likeliest score on each factor (the posterior's peak),
    given the step it chose on each item (-1: none). L: loadings on the items'
    underlying variables, which have variance 1. None when there are no such
    scores: an item is left no error of its own, or they did not settle."""
    codes = np.column_stack(codes_of)
    kinds, back = np.unique(codes, axis=0, return_inverse=True)
    p, m = L.shape
    error = 1 - np.einsum("ij,jk,ik->i", L, P, L)
    if error.min() <= 1e-6:
        return None
    sd = np.sqrt(error)
    slope = L / sd[:, None]
    low, high = np.full(kinds.shape, -np.inf), np.full(kinds.shape, np.inf)
    for i in range(p):
        edge = np.concatenate([[-np.inf], cuts[i], [np.inf]]) / sd[i]
        have = kinds[:, i] >= 0
        low[have, i], high[have, i] = edge[kinds[have, i]], edge[kinds[have, i] + 1]
    prior, eta = np.linalg.inv(P), np.zeros((len(kinds), m))
    for _ in range(100):
        at = eta @ slope.T
        u, d = high - at, low - at
        flip = d > 0                        # keep the digits in the upper tail
        # in logs, since an item with little error puts a case many SDs from the step it chose
        most = log_ndtr(np.where(flip, -d, u))
        chance = most + np.log(-np.expm1(log_ndtr(np.where(flip, -u, d)) - most))
        fu, fd = (np.exp(-x ** 2 / 2 - LOG_ROOT - chance) for x in (u, d))
        g = fd - fu                         # the slope of each item's log chance for its own mean
        h = g ** 2 + np.where(np.isfinite(high), u, 0) * fu - np.where(np.isfinite(low), d, 0) * fd
        grad = g @ slope - eta @ prior
        curve = np.einsum("ci,ij,ik->cjk", h, slope, slope) + prior
        step = np.linalg.solve(curve, grad[:, :, None])[:, :, 0]
        size = np.abs(step).max(axis=1, keepdims=True)
        eta += step / np.maximum(size, 1.0)
        if size.max() < 1e-10:
            return eta[back.reshape(-1)]
    return None
