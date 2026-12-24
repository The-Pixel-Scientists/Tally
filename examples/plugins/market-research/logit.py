# SPDX-License-Identifier: AGPL-3.0-or-later
"""The conditional logit model: each choice is of one option from a set, and
an option's chance is exp(its utility) over the sum of that for its set.

Fitted by Newton's method. A person answers several questions, so the
standard errors add up each person's own part before squaring (a cluster
sandwich), scaled by people / (people - 1)."""

import numpy as np

Z = 1.959963984540054


class NoAnswer(Exception):
    """The choices do not settle the model: some figure would be endless."""


class OnePerson(NoAnswer):
    """One person's choices cannot say how much people differ."""


def fit(x, sets, chosen, weights, people):
    """x: a row for each option. sets: which set each row is in, in order
    from 0. chosen: whether it was. weights, people: one for each set."""
    if len(set(people.tolist())) < 2:
        raise OnePerson
    starts = np.flatnonzero(np.r_[True, sets[1:] != sets[:-1]])
    row_weight = weights[sets]

    def at(b):
        u = x @ b
        u = u - np.maximum.reduceat(u, starts)[sets]
        e = np.exp(u)
        total = np.add.reduceat(e, starts)
        p = e / total[sets]
        loglik = float(weights @ (u[chosen] - np.log(total)))
        mean = np.add.reduceat(p[:, None] * x, starts)
        return loglik, p, mean

    def bend(p, mean):
        return (x * (p * row_weight)[:, None]).T @ x - (mean * weights[:, None]).T @ mean

    b = np.zeros(x.shape[1])
    loglik, p, mean = at(b)
    chance = loglik
    for _ in range(60):
        slope = weights @ (x[chosen] - mean)
        h = bend(p, mean)
        if np.linalg.cond(h) > 1e10:
            raise NoAnswer
        step = np.linalg.solve(h, slope)
        size = 1.0
        while True:
            now = at(b + size * step)
            if now[0] >= loglik or size < 1e-6:
                break
            size /= 2
        b = b + size * step
        loglik, p, mean = now
        if np.abs(b).max() * np.abs(x).max() > 40:
            raise NoAnswer
        if np.abs(size * step).max() < 1e-9:
            break
    else:
        raise NoAnswer

    parts = (x[chosen] - mean) * weights[:, None]
    _, whose = np.unique(people, return_inverse=True)
    whose = whose.ravel()
    each = np.stack([np.bincount(whose, parts[:, j]) for j in range(x.shape[1])], axis=1)
    bread = np.linalg.inv(bend(p, mean))
    n = len(each)
    cov = bread @ (each.T @ each) @ bread * (n / (n - 1))
    best = np.maximum.reduceat(p, starts)
    right = float(weights @ (p[chosen] >= best - 1e-12)) / float(weights.sum())
    return {"b": b, "cov": cov, "loglik": loglik, "chance": chance, "right": right, "people": n}


def shares(u, cov):
    """Each item's share when all are on offer at once, with an interval that
    stays between 0 and 1. u and cov: utilities, whatever they are measured from."""
    e = np.exp(u - u.max())
    p = e / e.sum()
    out = []
    for i, share in enumerate(p):
        others = np.delete(np.arange(len(u)), i)
        slope = np.zeros(len(u))
        slope[i], slope[others] = 1.0, -e[others] / e[others].sum()
        odds, se = np.log(share / (1 - share)), np.sqrt(max(0.0, slope @ cov @ slope))
        out.append((share, *(1 / (1 + np.exp(-(odds + s * Z * se))) for s in (-1, 1))))
    return out
