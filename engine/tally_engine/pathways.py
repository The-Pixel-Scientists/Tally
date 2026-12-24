"""Path models: things that lead to one another, some of them measured by
several items (structural equation models).

A model is a set of things. Some are factors, each measured by items as in
factors.py. The rest are variables used as they are. Paths run between them,
never in a circle:

    things = B x things + what else moves each,    items = L x things + errors

so with G = (I - B)^-1 the things' covariances are F = G P G', and the items'
S = L F L' + E. A variable used as it is stands as a thing with one item, a
loading of 1 and no error.

Every parameter still changes S by u v' + v u', so the fit, the errors, the
robust test, cases with gaps and survey designs are all factors.py's. What is
new here is the paths' own vectors, how they bend, and the routes by which
one thing reaches another.

Things nothing leads to are free to be related to one another. As in
lavaan's sem(), with fixed.x = FALSE: they are taken as answers like the
rest, so a case with a gap in one still counts for the others.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import gaps
from .datasets import Problem
from .factors import STEPS, Fitted, Model, Shape, inverse, possible, settle

DRAWS = 100_000                 # of the paths, for the intervals of what they multiply to
MOST_ROUTES = 200
SEED = 20261224

LOST = "The model did not settle on an answer. That usually means it does not suit these answers: a factor with too few or barely related items, or two things that are really one. Try fewer factors, or fewer paths."


@dataclass
class Web(Shape):
    """loads: each thing's items, the factors first; real: how many of the
    things are factors; paths: (to, from); ties: the things whose variance
    beyond their paths may go together, by pairs."""
    real: int = 0
    paths: list[tuple[int, int]] = field(default_factory=list)
    ties: list[tuple[int, int]] = field(default_factory=list)

    def links(self) -> list[tuple[int, int]]:
        return self.ties

    def fit(self, C: np.ndarray) -> "Flow":
        return fit(C, self)


def order_of(m: int, paths: list[tuple[int, int]]) -> list[int] | None:
    """The things in an order in which each comes after all that lead to it;
    None if some go round in a circle."""
    left, out = set(range(m)), []
    while left:
        ready = sorted(j for j in left if not any(a == j and b in left for a, b in paths))
        if not ready:
            return None
        out += ready
        left -= set(ready)
    return out


class Flow(Model):
    """A Web at some values of its parameters. P is what moves each thing
    beyond its paths; F the things' own covariances. The first item of each
    factor has a loading of 1."""

    def __init__(self, shape: Web, L, P, E, B):
        self.shape, self.L, self.P, self.E, self.B, self.scale = shape, L, P, E, B, "first"
        self.G = np.linalg.solve(np.eye(shape.m) - B, np.eye(shape.m))
        self.F = self.G @ P @ self.G.T
        self.M, self.N = L @ self.G, L @ self.F        # how the items move with what moves a thing, and their covariances with the things
        self.S = self.N @ L.T + E
        u, v, names = [], [], []
        one = np.eye(shape.p)
        for j, items in enumerate(shape.loads):
            for i in items[1:]:
                u.append(one[i]); v.append(self.N[:, j]); names.append(("load", i, j))
        for j in range(shape.real):
            for i in shape.loads[j]:
                if ("error", i, i) not in names:
                    u.append(one[i]); v.append(one[i] / 2); names.append(("error", i, i))
        for i, k in shape.pairs:
            u.append(one[i]); v.append(one[k]); names.append(("error", i, k))
        for j, k in shape.paths:
            u.append(self.M[:, j]); v.append(self.N[:, k]); names.append(("path", j, k))
        for j in range(shape.m):
            u.append(self.M[:, j]); v.append(self.M[:, j] / 2); names.append(("factor", j, j))
        for j, k in shape.ties:
            u.append(self.M[:, j]); v.append(self.M[:, k]); names.append(("factor", j, k))
        self.U, self.V, self.names = np.array(u).T, np.array(v).T, names
        self.at = {n: i for i, n in enumerate(names)}

    def moved(self, step: np.ndarray) -> "Flow":
        L, P, E, B = self.L.copy(), self.P.copy(), self.E.copy(), self.B.copy()
        for (what, i, j), d in zip(self.names, step):
            if what == "load":
                L[i, j] += d
            elif what == "path":
                B[i, j] += d
            else:
                X = E if what == "error" else P
                X[i, j] += d
                if i != j:
                    X[j, i] += d
        return Flow(self.shape, L, P, E, B)

    def bent(self, H, G) -> np.ndarray:
        """A curvature with the part added that comes from the model's own
        bends: a step in a loading, a path or a variance moves the vectors
        the others go by."""
        GU, GV = G @ self.U, G @ self.V
        for b, name in enumerate(self.names):
            dM, dN = self.sway(name)
            if dM is None and dN is None:
                continue
            for a, (what, i, j) in enumerate(self.names):
                if what == "load":
                    H[a, b] += GU[:, a] @ dN[:, j]
                elif what == "path":
                    H[a, b] += GU[:, a] @ dN[:, j] + (dM[:, i] @ GV[:, a] if dM is not None else 0.0)
                elif what == "factor" and dM is not None:
                    H[a, b] += dM[:, i] @ GV[:, a] + GU[:, a] @ dM[:, j] * (0.5 if i == j else 1.0)
        return H

    def sway(self, name) -> tuple[np.ndarray | None, np.ndarray | None]:
        """How M and N move with one parameter; None where they do not."""
        what, i, j = name
        if what == "error":
            return None, None
        if what == "load":
            dM, dN = np.zeros_like(self.M), np.zeros_like(self.N)
            dM[i], dN[i] = self.G[j], self.F[j]
            return dM, dN
        if what == "path":
            return np.outer(self.M[:, i], self.G[j]), np.outer(self.M[:, i], self.F[j]) + np.outer(self.N[:, j], self.G[:, i])
        dN = np.outer(self.M[:, i], self.G[:, j])
        return None, dN if i == j else dN + np.outer(self.M[:, j], self.G[:, i])

    def variances(self) -> np.ndarray:
        """How each thing's own variance moves with the parameters, a row for each thing."""
        out = np.zeros((self.shape.m, self.q))
        for a, (what, i, j) in enumerate(self.names):
            if what == "path":
                out[:, a] = 2 * self.G[:, i] * self.F[:, j]
            elif what == "factor":
                out[:, a] = self.G[:, i] * self.G[:, j] * (1 if i == j else 2)
        return out


# ---------------------------------------------------------------- the fit

def begin(R: np.ndarray, shape: Web, lean: int) -> Flow:
    """Somewhere sensible to start on a correlation matrix. Each factor's
    loadings are its items' first principal component, shrunk (leant as in
    factors.start_values). Those give the things' own covariances, and the
    paths are the regressions in them."""
    p, m = shape.p, shape.m
    L, E = np.zeros((p, m)), np.zeros((p, p))
    for j, items in enumerate(shape.loads):
        if j >= shape.real:
            L[items[0], j] = 1.0
            continue
        vals, vecs = np.linalg.eigh(R[np.ix_(items, items)])
        first = vecs[:, -1] + lean * vecs[:, -2]
        first = first / np.linalg.norm(first) * (1 if first.sum() >= 0 else -1)
        L[items, j] = np.clip(0.8 * first * math.sqrt(max(vals[-1], 1e-6)), -0.9, 0.9)
    for i in {i for items in shape.loads[:shape.real] for i in items}:
        big = float((L[i] ** 2).sum())
        if big > 0.8:
            L[i] *= math.sqrt(0.8 / big)
        E[i, i] = 1 - min(big, 0.8)
    back = np.linalg.pinv(L)
    F = back @ (R - E) @ back.T
    vals, vecs = np.linalg.eigh((F + F.T) / 2)
    F = vecs @ np.diag(np.maximum(vals, 0.05)) @ vecs.T
    B = np.zeros((m, m))
    for j in range(m):
        by = [k for a, k in shape.paths if a == j]
        if by:
            B[j, by] = np.linalg.solve(F[np.ix_(by, by)], F[by, j])
    free = np.eye(m) - B
    P = free @ F @ free.T
    keep = np.eye(m, dtype=bool)
    for j, k in shape.ties:
        keep[j, k] = keep[k, j] = True
    P = np.where(keep, P, 0.0)
    np.fill_diagonal(P, np.maximum(np.diag(P), 0.05))
    # Each factor in the units of its first item.
    lead = np.array([L[items[0], j] if abs(L[items[0], j]) > 0.05 else 0.05 for j, items in enumerate(shape.loads)])
    L = L / lead
    for j, items in enumerate(shape.loads):
        L[items[0], j] = 1.0
    return Flow(shape, L, P * np.outer(lead, lead), E, B * lead[:, None] / lead)


def fit(C: np.ndarray, shape: Web) -> Flow:
    """The maximum likelihood answer for this covariance matrix, worked out
    on the correlations and put back in the items' own units."""
    sd = np.sqrt(np.diag(C))
    R = C / np.outer(sd, sd)
    found = []
    for lean in (0, 1, -1) if shape.real else (0,):
        try:
            x = settle(R, begin(R, shape, lean), 60 if lean else STEPS)
        except np.linalg.LinAlgError:
            x = None
        if x is not None:
            found.append(x)
    if not found:
        raise Problem(LOST)
    now = min(found, key=lambda x: round(x.loss(R), 9))
    info = now.information(np.linalg.inv(now.S))
    d = np.sqrt(np.diag(info))
    if np.any(d <= 0) or np.linalg.eigvalsh(info / np.outer(d, d))[0] < 1e-9:
        raise Problem("The answers cannot tell this model's parts from one another. Give each factor at least three items of its own (two will do if it is related to something else), or take out some paths, cross-loadings or pairs of errors.")
    lead = np.array([sd[items[0]] for items in shape.loads])
    return Flow(shape, now.L * sd[:, None] / lead, now.P * np.outer(lead, lead), now.E * np.outer(sd, sd), now.B * lead[:, None] / lead)


# ---------------------------------------------------------------- what follows from the fit

def standardised(f: Flow) -> dict:
    """Every parameter with the items and the things each given variance 1,
    and how each moves with the model's own parameters: {name: (value, slopes)}."""
    var, dvar = np.diag(f.S), 2 * f.U * f.V
    own, down = np.diag(f.F), f.variances()
    possible(var, own)

    def one(name):
        d = np.zeros(f.q)
        if name in f.at:
            d[f.at[name]] = 1.0
        return d

    out = {}
    for j in range(f.shape.real):
        for i in f.shape.loads[j]:
            root = math.sqrt(own[j] / var[i])
            value = f.L[i, j] * root
            out[("load", i, j)] = (value, one(("load", i, j)) * root + value * (down[j] / (2 * own[j]) - dvar[i] / (2 * var[i])))
    for j, k in f.shape.paths:
        root = math.sqrt(own[k] / own[j])
        value = f.B[j, k] * root
        out[("path", j, k)] = (value, one(("path", j, k)) * root + value * (down[k] / (2 * own[k]) - down[j] / (2 * own[j])))
    for X, what, pairs in ((f.E, "error", f.shape.pairs), (f.P, "factor", f.shape.ties)):
        for i, k in pairs:
            root = math.sqrt(abs(X[i, i] * X[k, k]))
            value = X[i, k] / root
            out[(what, i, k)] = (value, one((what, i, k)) / root - value * (one((what, i, i)) / (2 * X[i, i]) + one((what, k, k)) / (2 * X[k, k])))
    return out


def routes(shape: Web, start: int, end: int, most: int = MOST_ROUTES) -> list[tuple[int, ...]] | None:
    """Every way from one thing to another by at least one more; None if there are more than most."""
    onward: dict[int, list[int]] = {}
    for to, by in shape.paths:
        onward.setdefault(by, []).append(to)
    out: list[tuple[int, ...]] = []

    def go(way):
        for to in onward.get(way[-1], []):
            if to == end:
                if len(way) > 1:
                    out.append((*way, to))
            elif len(out) <= most:
                go((*way, to))

    go((start,))
    return None if len(out) > most else out


@dataclass
class Effect:
    """What one thing does to another by some way. way: the route, or
    "indirect" for all of them together, or "total"."""
    start: int
    end: int
    way: tuple | str
    b: float
    se: float
    lo: float
    hi: float
    std: float


def effects(r: Fitted) -> tuple[list[Effect], bool]:
    """The indirect and total effects, and whether every route is there. A
    product of paths does not follow a bell curve, so each interval is the
    middle 95% of the products of paths drawn from their own errors
    (MacKinnon, Lockwood and Williams 2004)."""
    f, shape = r.model, r.model.shape
    at = [f.at[("path", j, k)] for j, k in shape.paths]
    cov = r.cov[np.ix_(at, at)]
    vals, vecs = np.linalg.eigh((cov + cov.T) / 2)
    noise = np.random.default_rng(SEED).standard_normal((DRAWS // 2, len(at)))
    drawn = np.vstack([noise, -noise]) @ (vecs * np.sqrt(np.maximum(vals, 0))).T
    where = {x: i for i, x in enumerate(shape.paths)}
    middle = np.array([f.B[j, k] for j, k in shape.paths])
    drawn += middle
    sd = np.sqrt(np.diag(f.F))
    order = order_of(shape.m, shape.paths) or []
    total = f.G - np.eye(shape.m)
    out, whole = [], True

    def add(k, j, way, value, x):
        lo, hi = np.quantile(x, [0.025, 0.975])
        out.append(Effect(k, j, way, float(value), float(x.std()), float(lo), float(hi), float(value * sd[k] / sd[j])))

    for k in range(shape.m):
        every: dict[int, np.ndarray] = {}           # what this one does in all to each of the others, draw by draw
        for j in order:
            steps = [drawn[:, where[(j, b)]] * (1.0 if b == k else every[b]) for a, b in shape.paths if a == j and (b == k or b in every)]
            if steps:
                every[j] = np.sum(steps, axis=0)
        for j in range(shape.m):
            ways = routes(shape, k, j) if j != k else []
            if ways == []:
                continue
            if ways is None:
                whole, ways = False, []
            for way in ways:
                steps = [where[(b, a)] for a, b in zip(way, way[1:])]
                add(k, j, way, np.prod(middle[steps]), np.prod(drawn[:, steps], axis=1))
            straight = where.get((j, k))
            if len(ways) != 1:
                add(k, j, "indirect", total[j, k] - f.B[j, k], every[j] - (0 if straight is None else drawn[:, straight]))
            if straight is not None:
                add(k, j, "total", total[j, k], every[j])
    return out, whole


def improvements(r: Fitted) -> list[dict]:
    """What each thing the model leaves out would do if it were let in, as
    factors.improvements: ("path", to, from) for the paths that make no
    circle, with loadings and pairs of errors."""
    f, shape = r.model, r.model.shape
    sd, own = np.sqrt(np.diag(f.S)), np.sqrt(np.abs(np.diag(f.F)))
    one, u, v, what, size = np.eye(shape.p), [], [], [], []

    def add(a, b, name, scale):
        u.append(a); v.append(b); what.append(name); size.append(scale)

    items = sorted({i for x in shape.loads[:shape.real] for i in x})
    for j in range(shape.real):
        for i in items:
            if i not in shape.loads[j]:
                add(one[i], f.N[:, j], ("load", i, j), own[j] / sd[i])
    have = {frozenset(x) for x in shape.pairs}
    for a, i in enumerate(items):
        for k in items[a + 1:]:
            if frozenset((i, k)) not in have:
                add(one[i], one[k], ("error", i, k), 1 / math.sqrt(abs(f.E[i, i] * f.E[k, k])) if f.E[i, i] * f.E[k, k] else 0.0)
    led = {j for j, _ in shape.paths}
    tied = {frozenset(x) for x in shape.ties}
    for j in range(shape.m):
        for k in range(shape.m):
            # Two that nothing leads to are related already, and a path between them would say no more.
            if j == k or (j, k) in shape.paths or (j not in led and frozenset((j, k)) in tied) or order_of(shape.m, [*shape.paths, (j, k)]) is None:
                continue
            add(f.M[:, j], f.N[:, k], ("path", j, k), own[k] / own[j])
    if not what:
        return []
    U, V = np.array(u).T, np.array(v).T
    if r.info is None:
        _, inv, W = f.slopes(r.C)
        G, info, cross = inv - W, f.information(inv), f.information(inv, U, V)
        own_ = np.einsum("ia,ij,ja->a", V, inv, U) ** 2 + np.einsum("ia,ij,ja->a", V, inv, V) * np.einsum("ia,ij,ja->a", U, inv, U)
    else:
        G, D, more = r.G, gaps.moves(f.U, f.V), gaps.moves(U, V)
        info, cross = D.T @ r.info @ D, more.T @ r.info @ D
        own_ = np.einsum("pa,pa->a", more, r.info @ more)
    slope = np.einsum("ia,ij,ja->a", U, G, V)
    left = own_ - np.einsum("ab,bc,ac->a", cross, inverse(info), cross)
    out = []
    for a, name in enumerate(what):
        if left[a] < 1e-8 * own_[a]:             # the model could not tell it apart
            continue
        change = -slope[a] / left[a]
        out.append({"kind": name[0], "i": name[1], "j": name[2], "mi": r.n * slope[a] ** 2 / left[a] / r.scale, "epc": change, "std": change * size[a]})
    return sorted(out, key=lambda x: -x["mi"])
