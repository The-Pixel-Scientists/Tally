"""Latent class models: the sums behind procedures/latent.py.

Each case belongs to one of k classes that nobody asked about, and within a
class the answers have nothing to do with each other. The model is each
class's share of the cases and, for every question, the chance of each answer
in it. The fit is by maximum likelihood (the EM algorithm, sped up by
Varadhan and Roland's squared steps), from many random starts, because one
start often ends at an answer that is not the best. A question somebody
skipped is left out of their likelihood, which uses every answer there is.

Cases that answered alike are counted together, so the work follows the
number of different sets of answers rather than the number of cases.

The steps keep to NumPy's own sums and to sparse products. A dense product
(@) goes to BLAS, which on some computers adds in an order that depends on
where the numbers lie in memory (issue #118). The last figure would then
differ from one run to the next, though the seed is the same, and every step
builds on the one before."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.special import logsumexp

STARTS, SHORT_STEPS, POLISHED = 24, 30, 6       # random starts, the steps each takes, and how many of the best then run to the end
MOST_STEPS = 3000
MOST_WORK = 5e9                                 # answers times classes times steps for one number of classes: ten to twenty seconds on a laptop
SAMPLE = 4000                                   # sets of answers the random starts are tried on
FLOOR = 1e-12                                   # a chance of nought, kept off nought for its logarithm
MOST_SETS = 1000                                # possible sets of answers for each case, above which a test over them all says nothing
STILL, FURTHER = 1e-14, 300                     # how little the figures move once they are as good as they get, and the most steps to spend on it
FULL = 200_000                                  # cells of a table of answers small enough to be written out in full
SAME = 0.01                                     # two fits whose log-likelihoods are this close are one


@dataclass
class Answers:
    """The cases as sets of answers: X has a row for each different set and
    a column for each answer of each question, 1 where that was given."""
    X: sparse.csr_matrix
    w: np.ndarray                   # how many cases gave that set (weights scaled to average 1)
    row: np.ndarray                 # each case's row of X
    first: np.ndarray               # each question's first column
    sizes: np.ndarray               # how many answers each question has

    @property
    def n(self) -> float:
        return self.cases

    def __post_init__(self):
        self.cases = float(self.w.sum())
        self.item = np.repeat(np.arange(len(self.sizes)), self.sizes)
        # A small table is multiplied several times faster written out in full, nought by nought.
        self.by = self.X.toarray() if self.X.shape[0] * self.X.shape[1] <= FULL else self.X


def answers(codes: np.ndarray, sizes: list[int], w: np.ndarray | None = None) -> Answers:
    """codes: cases by questions, each answer as 0, 1, 2..., -1 where skipped."""
    sets, row = np.unique(codes, axis=0, return_inverse=True)
    row = row.ravel()
    counts = np.bincount(row, weights=None if w is None else w * (len(w) / w.sum()), minlength=len(sets)).astype("float64")
    sizes = np.asarray(sizes)
    first = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    at, q = np.nonzero(sets >= 0)
    X = sparse.csr_matrix((np.ones(len(at)), (at, first[q] + sets[at, q])), shape=(len(sets), int(sizes.sum())))
    return Answers(X, counts, row, first, sizes)


@dataclass
class Fit:
    k: int
    share: np.ndarray               # each class's share of the cases, largest first
    chance: np.ndarray              # answers by classes
    loglik: float
    parameters: int
    again: int                      # of the starts run to the end, how many reached this same answer
    ended: int                      # how many were
    settled: bool

    def bic(self, n: float) -> float:
        return -2 * self.loglik + self.parameters * math.log(n)

    def aic(self) -> float:
        return -2 * self.loglik + 2 * self.parameters

    def adjusted_bic(self, n: float) -> float:
        return -2 * self.loglik + self.parameters * math.log((n + 2) / 24)


def parameters(sizes, k: int) -> int:
    return k - 1 + k * int(sum(s - 1 for s in sizes))


def can_be_told(sizes, k: int, n: int) -> bool:
    """Whether the answers could pin the model down at all: no more figures
    to find than there are different sets of answers to find them from, or
    cases. It is a needed condition, not a sufficient one."""
    p = parameters(sizes, k)
    return p < n and (k == 1 or math.log(p + 1) <= sum(math.log(s) for s in sizes) + 1e-9)


def _step(a: Answers, log_share: np.ndarray, log_chance: np.ndarray):
    """One EM step for several fits at once. log_share: fits by classes;
    log_chance: answers by (fits x classes). Returns the next two and the
    log-likelihood of the ones given."""
    s, k = log_share.shape
    # Fits by classes by sets of answers: the long side last, which is the way numpy adds up quickly.
    L = np.ascontiguousarray((a.by @ log_chance).T).reshape(s, k, -1) + log_share[:, :, None]
    most = L.max(axis=1, keepdims=True)
    L -= most
    R = np.exp(L, out=L)
    total = R.sum(axis=1, keepdims=True)
    R *= a.w / total
    counts = a.by.T @ R.reshape(s * k, -1).T
    given = np.add.reduceat(counts, a.first, axis=0)[a.item]
    chance = counts / given if given.min() > 0 else np.where(given > 0, counts / np.where(given > 0, given, 1), np.exp(log_chance))
    share = R.sum(axis=2) / a.n
    return np.log(np.maximum(share, FLOOR)), np.log(np.maximum(chance, FLOOR)), (most + np.log(total))[:, 0] @ a.w


def _settle(a: Answers, log_share: np.ndarray, log_chance: np.ndarray, gain: float, steps: int, further: int = 0):
    """One fit run on by squared EM steps until ten in a row add less than
    `gain` to the log-likelihood: (log share, log chance, log-likelihood,
    whether it got there). Where many sets of figures fit equally well the
    figures never stop moving, so it is not they that say when to stop.

    further: how many more steps to take after that, for the figures to stop
    moving. The log-likelihood is flat at its top, so it is already as high
    as a computer can tell while they still have a way to go, and two
    computers would show figures that differ."""
    k = log_share.shape[1]

    def step(x):
        s, c, ll = _step(a, x[None, :k], x[k:].reshape(-1, k))
        return np.concatenate([s.ravel(), c.ravel()]), float(ll[0])

    def proper(x):
        s, c = x[:k], x[k:].reshape(-1, k)
        s = s - s.max()
        s = s - math.log(np.exp(s).sum())
        c = c - np.maximum.reduceat(c, a.first, axis=0)[a.item]          # so that the sum below is never nought
        c = c - np.log(np.add.reduceat(np.exp(c), a.first, axis=0))[a.item]
        return np.maximum(np.concatenate([s, c.ravel()]), math.log(FLOOR))

    x = np.concatenate([log_share.ravel(), log_chance.ravel()])
    settled, slow, before, left = False, 0, -math.inf, further
    for _ in range(steps):
        x1, _ll = step(x)
        x2, ll1 = step(x1)
        r, v = x1 - x, x2 - 2 * x1 + x
        moved = float(np.max(np.abs(np.exp(x2) - np.exp(x1))))
        # At the top, or along a ridge where many sets of figures fit equally well.
        slow = slow + 1 if ll1 - before < gain else 0
        before = ll1
        settled = settled or slow >= 10
        if moved < (STILL if further else 1e-10) or settled and left <= 0:
            x, settled = x2, True
            break
        left -= settled
        length = -math.sqrt(float((r * r).sum()) / max(float((v * v).sum()), 1e-300))
        x = x2
        if length < -1:
            leap = proper(x1 - r - 2 * length * r + length ** 2 * v)
            x3, ll_leap = step(leap)
            if ll_leap >= ll1:          # a leap that makes things worse is not taken
                x = x3
    _, ll = step(x)
    return x[None, :k], x[k:].reshape(-1, k), ll, settled


def fit(a: Answers, k: int, seed: int = 1) -> Fit:
    p = parameters(a.sizes, k)
    if k == 1:
        s, c, _ = _step(a, np.zeros((1, 1)), np.zeros((a.X.shape[1], 1)))
        *_, ll = _step(a, s, c)
        return Fit(1, np.ones(1), np.exp(c), float(ll[0]), p, 1, 1, True)
    rng = np.random.default_rng([seed, k])
    few = a
    if a.X.shape[0] > SAMPLE:
        at = np.sort(rng.choice(a.X.shape[0], SAMPLE, replace=False, p=a.w / a.w.sum()))
        few = Answers(a.X[at], np.ones(SAMPLE), at, a.first, a.sizes)
    chance = rng.uniform(0.1, 0.9, (a.X.shape[1], STARTS * k))
    chance /= np.add.reduceat(chance, a.first, axis=0)[a.item]
    log_share, log_chance = np.full((STARTS, k), -math.log(k)), np.log(chance)
    for _ in range(SHORT_STEPS):
        log_share, log_chance, ll = _step(few, log_share, log_chance)
    *_, ll = _step(few, log_share, log_chance)
    # A squared step is three plain ones. On a very large file fewer starts are run on, and not for ever.
    steps = max(30, int(MOST_WORK / (3 * a.X.nnz * k)))
    best = np.argsort(-ll, kind="stable")[:int(np.clip(steps // 100, 2, POLISHED))]
    each = min(MOST_STEPS, steps // (len(best) + 1))
    ends = [_settle(a, log_share[i:i + 1], log_chance[:, i * k:(i + 1) * k], SAME / 20, each) for i in best]
    top = max(e[2] for e in ends)
    near = next(e for e in ends if e[2] >= top - SAME)          # the first of those that tie, on any computer
    log_share, log_chance, loglik, settled = _settle(a, near[0], near[1], 1e-9, each, FURTHER)
    share, chance = np.exp(log_share[0]), np.exp(log_chance)
    order = np.lexsort((-chance[0], -np.round(share, 9)))
    return Fit(k, share[order] / share.sum(), chance[:, order], loglik, p, sum(e[2] >= top - SAME for e in ends), len(ends), settled)


def belongs(a: Answers, f: Fit) -> np.ndarray:
    """The chance that each set of answers comes from each class."""
    L = a.X @ np.log(np.maximum(f.chance, FLOOR)) + np.log(np.maximum(f.share, FLOOR))
    return np.exp(L - logsumexp(L, axis=1, keepdims=True))


def entropy(a: Answers, f: Fit) -> float | None:
    """How clearly the cases are told apart: 1 when every case is surely in one class, 0 when the model cannot say."""
    if f.k == 1:
        return None
    R = belongs(a, f)
    return 1 + float(a.w @ np.sum(np.where(R > 0, R * np.log(np.where(R > 0, R, 1)), 0), axis=1)) / (a.n * math.log(f.k))


def against_all_sets(a: Answers, f: Fit) -> dict | None:
    """The likelihood-ratio and Pearson chi-squares over every possible set
    of answers. None when somebody skipped a question, when no degrees of
    freedom are left, or when nearly every set was given by nobody: twenty
    five-point questions have a hundred million million of them."""
    if a.X.nnz != a.X.shape[0] * len(a.sizes):
        return None
    cells = math.prod(int(s) for s in a.sizes)
    df = cells - 1 - f.parameters
    if df < 1 or cells > MOST_SETS * a.n:
        return None
    L = a.X @ np.log(np.maximum(f.chance, FLOOR)) + np.log(np.maximum(f.share, FLOOR))
    expected = a.n * np.exp(logsumexp(L, axis=1))
    return {"g2": float(2 * np.sum(a.w * np.log(a.w / expected))), "x2": float(np.sum((a.w - expected) ** 2 / expected) + max(0.0, a.n - expected.sum())), "df": df, "cells": cells}


def left_over(a: Answers, f: Fit) -> list[tuple[int, int, float]]:
    """For each two questions, how far their own two-way table is from what
    the classes would give (Pearson's chi-square over its degrees of
    freedom, the bivariate residual): well above 1 when the two still go
    together inside a class. Most first."""
    out = []
    X = a.X.tocsc()
    for i in range(len(a.sizes)):
        A = X[:, a.first[i]:a.first[i] + a.sizes[i]]
        for j in range(i + 1, len(a.sizes)):
            B = X[:, a.first[j]:a.first[j] + a.sizes[j]]
            table = np.asarray((A.multiply(a.w[:, None])).T.dot(B).todense())
            n = table.sum()
            if n <= 0:
                continue
            expected = n * (f.chance[a.first[i]:a.first[i] + a.sizes[i]] * f.share) @ f.chance[a.first[j]:a.first[j] + a.sizes[j]].T
            chi = float(np.sum(np.where(expected > 1e-9, (table - expected) ** 2 / np.where(expected > 1e-9, expected, 1), 0)))
            out.append((i, j, chi / ((a.sizes[i] - 1) * (a.sizes[j] - 1))))
    return sorted(out, key=lambda x: -x[2])
