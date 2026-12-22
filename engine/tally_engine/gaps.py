"""The likelihood of answers with gaps in them: every case counts for what it
did answer (full information maximum likelihood).

A case that answered the items o adds the normal likelihood of those items
alone, with their part of the means and covariances. So the cases are taken
a pattern of answers at a time, and each pattern's inverse covariance is put
back in a matrix for all the items, with noughts for those not answered.
After that the sums are the same as with no gaps.

A covariance's parameters are numbered as the pairs (i, j) with i <= j, in
the order of np.triu_indices. The curvature needs the sums over patterns of
one inverse's element times another's. Those are one product of two matrices
with a row for each pattern, which is what makes thousands of patterns quick.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .datasets import Problem

PATTERNS = 256          # looked at together
STEPS = 200


def places(p: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(i and j of each pair, and the number of the pair for any i, j)."""
    i, j = np.triu_indices(p)
    at = np.zeros((p, p), dtype=int)
    at[i, j] = at[j, i] = np.arange(len(i))
    return i, j, at


@dataclass
class Look:
    """What the cases say of some means and covariances. All are sums over
    the cases."""
    loss: float                     # less the log-likelihood, but for its constant
    toward: np.ndarray              # the log-likelihood's slopes for the means
    G: np.ndarray                   # the loss's slope for a covariance, as inv - W is with no gaps
    J: np.ndarray                   # the means' information
    expected: np.ndarray | None = None      # the covariances' information, by pairs
    observed: np.ndarray | None = None      # the curvature of the means and then the covariances


class Answers:
    """Cases with gaps (nan). w: their weights, if they are not to count for one each."""

    def __init__(self, X: np.ndarray, w: np.ndarray | None = None):
        seen = ~np.isnan(X)
        if not seen.any(axis=1).all():
            raise ValueError("a case with no answers")
        self.n, self.p = X.shape
        self.w = np.ones(self.n) if w is None else np.asarray(w, dtype=float)
        self.size = float(self.w.sum())
        self.seen, self.of = np.unique(seen, axis=0, return_inverse=True)
        self.of = self.of.reshape(-1)
        self.middle = np.array([np.average(X[s, k], weights=self.w[s]) for k, s in enumerate(seen.T)])       # sums are taken about here, to keep their digits
        self.Y = np.where(seen, X - self.middle, 0.0)
        self.i, self.j, self.at = places(self.p)
        P = len(self.seen)
        self.count = np.bincount(self.of, weights=self.w, minlength=P)
        self.total = np.zeros((P, self.p))
        self.square = np.zeros((P, len(self.i)))
        order = np.argsort(self.of, kind="stable")
        for k, rows in enumerate(np.split(order, np.cumsum(np.bincount(self.of, minlength=P))[:-1])):
            y, v = self.Y[rows], self.w[rows]
            self.total[k] = v @ y
            self.square[k] = ((y * v[:, None]).T @ y)[self.i, self.j]
        self.answered = float(self.count @ self.seen.sum(axis=1))

    def together(self) -> np.ndarray:
        """How many cases answered both of each pair of items."""
        have = self.seen.astype(float)
        return (have * np.bincount(self.of)[:, None]).T @ have

    def inverses(self, S: np.ndarray, rows: slice) -> tuple[np.ndarray, np.ndarray]:
        """Each pattern's inverse covariance, and ln|S| of its items."""
        have = self.seen[rows].astype(float)
        full = S * have[:, :, None] * have[:, None, :]
        gone = np.einsum("ab,bc->abc", 1 - have, np.eye(self.p))
        half = np.linalg.cholesky(full + gone)
        logdet = 2 * np.log(np.einsum("aii->ai", half)).sum(axis=1)
        return np.linalg.inv(full + gone) - gone, logdet

    def look(self, mean: np.ndarray, S: np.ndarray, deep: bool = False) -> Look | None:
        """None if S is no covariance matrix. deep: the information as well."""
        p, q = self.p, len(self.i)
        m = mean - self.middle
        out = Look(0.0, np.zeros(p), np.zeros((p, p)), np.zeros((p, p)))
        II, IW, IZ = np.zeros((q, q)), np.zeros((q, q)), np.zeros((q, p))
        for first in range(0, len(self.seen), PATTERNS):
            rows = slice(first, first + PATTERNS)
            try:
                inv, logdet = self.inverses(S, rows)
            except np.linalg.LinAlgError:
                return None
            n, total = self.count[rows], self.total[rows]
            about = self.square[rows][:, self.at] - total[:, :, None] * m - m[:, None] * total[:, None, :] + n[:, None, None] * np.outer(m, m)
            z = np.einsum("aij,aj->ai", inv, total - n[:, None] * m)
            W = inv @ about @ inv
            out.loss += 0.5 * float(n @ logdet) + 0.5 * float(np.einsum("aij,aij->", inv, about))
            weighed = np.tensordot(n, inv, 1)
            out.toward += z.sum(axis=0)
            out.J += weighed
            out.G += weighed - W.sum(axis=0)
            if deep:
                flat = inv[:, self.i, self.j]
                II += (flat * n[:, None]).T @ flat
                IW += flat.T @ W[:, self.i, self.j]
                IZ += flat.T @ z
        if deep:
            i, j, at = self.i, self.j, self.at
            c = np.where(i == j, 0.5, 1.0)
            ik, jl, il, jk = (at[a[:, None], b[None, :]] for a, b in ((i, i), (j, j), (i, j), (j, i)))
            out.expected = np.outer(c, c) * (II[ik, jl] + II[il, jk])
            curve = np.outer(c, c) * (IW[il, jk] + IW[jl, ik] + IW[ik, jl] + IW[jk, il]) - out.expected
            cross = c * (IZ[at[:, i], j] + IZ[at[:, j], i])
            out.observed = np.block([[out.J, cross], [cross.T, (curve + curve.T) / 2]])
        return out

    def leans(self, mean: np.ndarray, S: np.ndarray, U: np.ndarray, V: np.ndarray) -> np.ndarray:
        """Each case's slopes of its own log-likelihood, for the means and
        then for each parameter that moves S by u v' + v u'."""
        z, flat = np.zeros((self.n, self.p)), np.zeros((len(self.seen), U.shape[1]))
        D = (self.Y - (mean - self.middle)) * self.seen[self.of]
        order = np.argsort(self.of, kind="stable")
        ends = np.concatenate([[0], np.cumsum(np.bincount(self.of, minlength=len(self.seen)))])
        for first in range(0, len(self.seen), PATTERNS):
            inv, _ = self.inverses(S, slice(first, first + PATTERNS))
            for k, one in enumerate(inv, first):
                rows = order[ends[k]:ends[k + 1]]
                z[rows] = D[rows] @ one
                flat[k] = np.einsum("ia,ia->a", U, one @ V)
        return np.hstack([z, (z @ U) * (z @ V) - flat[self.of]])

    def filled(self, mean: np.ndarray, S: np.ndarray) -> np.ndarray:
        """S^-1 times each case's likeliest distance from the means, given
        what it did answer. With no gaps, S^-1 (y - mean)."""
        return self.leans(mean, S, np.zeros((self.p, 0)), np.zeros((self.p, 0)))

    def loglik(self, loss: float) -> float:
        return -loss - self.answered * math.log(2 * math.pi) / 2

    def free(self) -> tuple[np.ndarray, np.ndarray, Look]:
        """The likeliest means and covariances with nothing asked of them:
        first by EM, which cannot go wrong but slows down, then by Newton's
        steps."""
        p, i, j = self.p, self.i, self.j
        sd = np.sqrt(np.array([np.average((self.Y[s, k] - np.average(self.Y[s, k], weights=self.w[s])) ** 2, weights=self.w[s]) for k, s in enumerate(self.seen[self.of].T)]))
        mean, S = self.middle.copy(), np.diag(sd ** 2)
        now = self.look(mean, S)
        for step in range(STEPS):
            deep = step >= 10
            if deep:
                now = self.look(mean, S, deep=True)
                slope = np.concatenate([now.toward, -now.G[i, j] * np.where(i == j, 0.5, 1.0)])
                scale = np.concatenate([sd, sd[i] * sd[j]])
                info = now.observed * np.outer(scale, scale)
                try:
                    half = np.linalg.cholesky(info)
                    move = scale * np.linalg.solve(half.T, np.linalg.solve(half, slope * scale))
                    gain = float(move @ slope)
                    if gain < 1e-18 * self.size:
                        return mean, S, now
                    D = np.zeros((p, p))
                    D[i, j] = D[j, i] = move[p:]
                    new = self.look(mean + move[:p], S + D)
                    if new and (new.loss <= now.loss - 1e-4 * gain or (gain < 1e-10 * self.size and new.loss <= now.loss + 1e-10 * abs(now.loss))):
                        mean, S, now = mean + move[:p], S + D, new
                        continue
                except np.linalg.LinAlgError:
                    pass
            shift = S @ now.toward / self.size
            S = S - S @ now.G @ S / self.size - np.outer(shift, shift)
            S = (S + S.T) / 2
            mean = mean + shift
            now = self.look(mean, S)
            if now is None:
                break
        raise Problem("There are too many gaps in these answers to work out how the items go together. Leave out the cases with a missing answer, or the items with the most missing.")


def moves(U: np.ndarray, V: np.ndarray) -> np.ndarray:
    """How each covariance, by pairs, moves with parameters that change S by u v' + v u'."""
    i, j = np.triu_indices(len(U))
    return U[i] * V[j] + V[i] * U[j]


def pairs_as_moves(p: int) -> tuple[np.ndarray, np.ndarray]:
    """U and V for the model that leaves every covariance free."""
    i, j = np.triu_indices(p)
    one = np.eye(p)
    return one[:, i], one[:, j] * np.where(i == j, 0.5, 1.0)
