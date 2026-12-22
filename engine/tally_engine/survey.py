"""Estimates from weighted survey data.

With a weight on, Tally treats it as a survey (probability) weight:
each case stands for that many people. Means and percentages are weighted,
and their standard errors come from Taylor linearisation.

Two designs are known:

  cases sampled independently   svydesign(ids = ~1, weights = ~w) in R's
                                survey package. A weight alone means this:
                                one stratum, each case its own cluster.
  strata and clusters           svydesign(ids = ~cluster, strata = ~stratum,
                                weights = ~w, nest = TRUE): clusters (the
                                primary sampling units) drawn within strata.
                                Either can be left out.

The tests check both against R. Either way, the cases an analysis uses are
a DOMAIN of the sample: a filter, a split, a group or a missing value leaves
cases out, but they (or their clusters) were still drawn, so each stratum
is measured over all its clusters (the ones with no case left count as
nought). That is what R gives for subset() of a design, and it is why a
Design carries the number of clusters each stratum has in the whole sample.
A stratum with a single cluster has no spread of its own to measure; its
cluster is measured about nought instead (R's survey.lonely.psu = "adjust"),
which errs on the cautious side, and the result says so.

A weight that raking or post-stratification made can also carry what it was
matched to (Known), when the person says those figures are known for certain.
The part of an estimate that the known figures explain then does not vary
from sample to sample, and is taken out before the spread is measured
(#296): survey::calibrate, then svymean.

The weights of the cases reach these functions as an array. On a weighted
file that array is a Weights: it remembers each case's stratum and
cluster, and a selection of it (w[mask]) remembers them for the cases
selected. So an analysis passes its weights about as it always did.

SPSS's own "Weight cases" treats weights as counts of identical cases,
which makes every test far too confident on survey data. Tally
offers that too, as the "frequency" kind of weight (procedures/__init__.py
repeats each case that many times), but it is not the default.
"""

from __future__ import annotations

import math

import contextvars

import numpy as np
from scipy import stats


# ---------------------------------------------------------------- the sampling design

class Design:
    """How the cases in hand were sampled: each one's stratum and cluster,
    and the number of clusters every stratum has in the whole sample."""

    def __init__(self, stratum: np.ndarray, cluster: np.ndarray, clusters_in: np.ndarray, own: bool = False, known: "Known | None" = None, rows: np.ndarray | None = None):
        self.stratum = stratum            # each case's stratum, as a whole number from 0
        self.cluster = cluster            # each case's cluster, numbered so that no two strata share one
        self.clusters_in = clusters_in    # clusters in each stratum of the whole sample, by stratum number
        self.own = own                    # every case its own cluster (no clusters named): nothing to group
        self.known = known                # the population figures the weights were matched to, for the whole sample
        self.rows = rows                  # with known: each case's place in the whole sample

    def take(self, key) -> "Design":
        """The design of some of these cases: a domain of the same sample.
        A selection that may repeat a case (by position) is grouped again."""
        kept = self.own and (isinstance(key, slice) or getattr(key, "dtype", None) == bool)
        return Design(self.stratum[key], self.cluster[key], self.clusters_in, kept, self.known, None if self.known is None else self.rows[key])

    def strata(self) -> tuple[np.ndarray, np.ndarray]:
        """The strata among the cases in hand, and each case's place among
        them (np.unique's answer, without the sort when there is one)."""
        if len(self.clusters_in) == 1 and len(self.stratum):
            return np.zeros(1, dtype="int64"), np.zeros(len(self.stratum), dtype="int64")
        return np.unique(self.stratum, return_inverse=True)

    @property
    def df(self) -> int:
        """Design degrees of freedom: clusters less strata, among the cases
        in hand (survey::degf)."""
        clusters = len(self.cluster) if self.own else len(np.unique(self.cluster))
        return int(clusters - len(self.strata()[0]))

    @property
    def lonely(self) -> int:
        """Strata, among the cases in hand, with one cluster in the whole sample."""
        return int(np.sum(self.clusters_in[self.strata()[0]] == 1))

    def total_cov(self, z: np.ndarray) -> np.ndarray:
        """The covariance matrix of the totals of the columns of z (one row
        per case, already multiplied by the weight): cluster totals, about
        their stratum's mean over all its clusters (survey::svyrecvar)."""
        z = np.asarray(z, dtype="float64")
        if z.ndim == 1:
            z = z[:, None]
        if self.known is not None:
            return self.known.total_cov(z, self.rows)
        if self.own:                      # each case is its cluster's total, as on a weight alone
            totals = z
            strata, where_s = self.strata()
            sums = np.stack([z[where_s == h].sum(axis=0) for h in range(len(strata))]) if len(strata) > 1 else z.sum(axis=0)[None, :]
        else:
            clusters, first, where = np.unique(self.cluster, return_index=True, return_inverse=True)
            totals = np.zeros((len(clusters), z.shape[1]))
            np.add.at(totals, where, z)
            strata, where_s = np.unique(self.stratum[first], return_inverse=True)
            sums = np.zeros((len(strata), z.shape[1]))
            np.add.at(sums, where_s, totals)
        n_h = self.clusters_in[strata].astype("float64")
        many = n_h > 1
        scale = np.where(many, n_h / np.where(many, n_h - 1, 1.0), 1.0)
        v = (totals * scale[where_s][:, None]).T @ totals
        if many.any():
            v -= (sums[many] / (n_h[many] - 1)[:, None]).T @ sums[many]
        return v


class Known:
    """The population figures a file's weights were matched to, over the
    whole sample: each case's category in each margin, its weight, the
    weight it started from, and the design.

    A total Z of w u, over whichever cases, is then as precise as the total
    of w e, where e is what is left of u (nought for a case outside the
    domain) after regressing it on the margins' categories with the starting
    weights: the calibration residuals of Deville and Särndal (1992), as
    survey::calibrate leaves them for svyrecvar. A case outside the domain
    has a residual too, so the sum runs over the whole sample.

    blanks: for each margin, the number of its category for the cases with
    no answer, or None. Their share k is this sample's and nobody knows the
    population's, so the raking gives category c the share s_c of the cases
    that did answer: what is known is that the total of w (I_c - s_c A) is
    nought, A being 1 for a case with an answer. The part taken out of u is
    then the sum of b_c (I_c - s_c A) and a constant, in place of the sum of
    b_c I_c, with the same slopes b. With no blanks the two are the same."""

    FIXED = 1e-9        # a variance this small beside its ordinary one is nought but for rounding

    def __init__(self, w: np.ndarray, start: np.ndarray, margins: list[np.ndarray], whole: Design, blanks: list[int | None] | None = None):
        from scipy import sparse

        n = len(w)
        self.w, self.whole = np.asarray(w, dtype="float64"), whole
        sizes = [int(c.max()) + 1 for c in margins]
        begin = np.cumsum([0, *sizes[:-1]])
        at = np.concatenate([c + b for c, b in zip(margins, begin)])
        self.X = sparse.csr_matrix((np.ones(n * len(margins)), (np.tile(np.arange(n), len(margins)), at)), shape=(n, sum(sizes)))
        self.ratio = np.asarray(start, dtype="float64") / self.w
        self.inverse = np.linalg.pinv(np.asarray((self.X.T @ sparse.diags(np.asarray(start, dtype="float64")) @ self.X).todense()), hermitian=True)
        if any(b is not None for b in blanks or []):
            everyone = np.zeros(sum(sizes))         # a column of ones is the sum of the first margin's
            everyone[: sizes[0]] = 1.0
            known = np.eye(sum(sizes))              # each column of X as what is known of it, in terms of X's own columns
            for c, first, size, blank in zip(margins, begin, sizes, blanks):
                if blank is None:
                    continue
                share = np.bincount(c, weights=self.w, minlength=size) / self.w.sum()
                k = share[blank]
                for i in range(size):
                    if i == blank:
                        known[:, first + i] = k * everyone
                    else:                           # I - s A + s (1 - k), and A is 1 less the blanks' column
                        s = share[i] / (1 - k)
                        known[first + blank, first + i] += s
                        known[:, first + i] -= s * k * everyone
            self.inverse = known @ self.inverse

    def total_cov(self, z: np.ndarray, rows: np.ndarray) -> np.ndarray:
        everyone = np.zeros((len(self.w), z.shape[1]))
        np.add.at(everyone, rows, z)
        slopes = self.inverse @ (self.X.T @ (self.ratio[:, None] * everyone))
        plain = self.whole.total_cov(everyone)
        cov = self.whole.total_cov(everyone - self.w[:, None] * (self.X @ slopes))
        return plain if self.fixes(cov, plain) else cov

    def cells(self, cell: np.ndarray, K: int, w: np.ndarray, p: np.ndarray, rows: np.ndarray) -> np.ndarray:
        """total_cov of the scores w (e - p), e being each case's cell of K,
        without writing them out (see cells_cov)."""
        from scipy import sparse

        n, whole = len(self.w), self.whole
        A = sparse.coo_matrix((w, (rows, cell)), shape=(n, K)).tocsr()
        b = sparse.csr_matrix(np.bincount(rows, weights=w, minlength=n)[:, None])
        parts = sparse.hstack([A, b, sparse.diags(self.w) @ self.X]).tocsr()
        if not whole.own:
            clusters, first, where = np.unique(whole.cluster, return_index=True, return_inverse=True)
            parts = sparse.csr_matrix((np.ones(n), (where, np.arange(n))), shape=(len(clusters), n)) @ parts
            stratum = whole.stratum[first]
        else:
            stratum = whole.stratum
        strata, where_s = np.unique(stratum, return_inverse=True)
        n_h = whole.clusters_in[strata].astype("float64")
        many = n_h > 1
        scale = np.where(many, n_h / np.where(many, n_h - 1, 1.0), 1.0)[where_s]
        S = np.asarray((parts.T @ sparse.diags(scale) @ parts).todense())
        if many.any():
            sums = np.asarray((sparse.csr_matrix((np.ones(len(where_s)), (where_s, np.arange(len(where_s)))), shape=(len(n_h), len(where_s))) @ parts).todense())
            S -= (sums[many] / (n_h[many] - 1)[:, None]).T @ sums[many]
        about = np.vstack([np.eye(K), -p[None, :], np.zeros((self.X.shape[1], K))])        # the scores as sums of the columns of parts
        slopes = self.inverse @ (np.asarray((self.X.T @ sparse.diags(self.ratio) @ A).todense()) - (self.X.T @ (self.ratio[:, None] * b.toarray())) * p)
        left = about.copy()
        left[K + 1:] = -slopes
        plain, cov = about.T @ S @ about, left.T @ S @ left
        return plain if self.fixes(cov, plain) else cov

    def fixes(self, cov: np.ndarray, plain: np.ndarray) -> bool:
        """The known figures settle every one of these totals: the share of
        a category the weights were matched to, say. It has no margin of
        error left, and a test of it would divide by nought, so it keeps its
        ordinary one."""
        return bool(np.trace(cov) <= self.FIXED * np.trace(plain))


class Weights(np.ndarray):
    """The weights of some cases, with those cases' Design. Selecting from
    it (w[mask], w[order]) keeps the design of the cases selected; anything
    worked out from it (w * x, w.sum()) is plain numbers."""

    def __new__(cls, w, design: Design):
        out = np.asarray(w, dtype="float64").view(cls)
        out.design = design
        return out

    def __array_finalize__(self, source):
        self.design = None

    def __getitem__(self, key):
        out = super().__getitem__(key)
        if not isinstance(out, np.ndarray):
            return out
        plain = np.asarray(out)
        if self.design is None or plain.ndim != 1 or isinstance(key, tuple):
            return plain
        return Weights(plain, self.design.take(key))

    def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
        inputs = tuple(np.asarray(i) if isinstance(i, Weights) else i for i in inputs)
        if kwargs.get("out") is not None:
            kwargs["out"] = tuple(np.asarray(o) if isinstance(o, Weights) else o for o in kwargs["out"])
        return getattr(ufunc, method)(*inputs, **kwargs)


# Set while an analysis runs on a file with strata or clusters. An estimate
# then asked for with plain weights has lost the design somewhere on the way,
# and its standard error would be too small. Better to stop than to give it.
expects_design: contextvars.ContextVar = contextvars.ContextVar("expects_design", default=False)


def design_of(w) -> Design | None:
    """The design the weights carry; None for cases sampled independently."""
    design = getattr(w, "design", None)
    if design is None and expects_design.get():
        raise RuntimeError("a survey estimate was asked for without the file's sampling design")
    return design


def design_df(w) -> float:
    """Design degrees of freedom for these cases: clusters less strata, or
    cases less one when they were sampled independently."""
    design = design_of(w)
    return float(design.df) if design is not None else float(len(w) - 1)


def wmean(x, w) -> float:
    return float(np.sum(w * x) / np.sum(w))


def wvar(x, w) -> float:
    """The weighted variance of the population the cases stand for: the
    estimate survey::svyvar gives (ratio form with n/(n-1))."""
    n = len(x)
    m = wmean(x, w)
    v = float(np.sum(w * (x - m) ** 2) / np.sum(w))
    return v * n / (n - 1) if n > 1 else v


def mean_se(x, w) -> tuple[float, float]:
    """A weighted mean and its linearised standard error."""
    design = design_of(w)
    x = np.asarray(x, dtype="float64")
    w = np.asarray(w, dtype="float64")
    n = len(x)
    m = wmean(x, w)
    if n < 2:
        return m, float("nan")
    z = w * (x - m) / np.sum(w)
    if design is not None:
        return m, float(math.sqrt(max(design.total_cov(z)[0, 0], 0.0)))
    return m, float(math.sqrt(n / (n - 1) * np.sum(z ** 2)))


def domain_mean_se(x, w, inside) -> tuple[float, float]:
    """A weighted mean over a domain of the sample (the cases where inside
    is true) and its linearised standard error, the way survey::svymean
    gives it on a subset: every case of the sample counts, those outside
    adding nought. When the weights carry the file's design this is what
    mean_se gives on the domain's own cases."""
    design = design_of(w)
    x = np.asarray(x, dtype="float64")
    inside = np.asarray(inside, dtype=bool)
    w = np.asarray(w, dtype="float64")
    n = len(x)
    wd = np.where(inside, w, 0.0)
    m = float(np.sum(wd * np.where(inside, x, 0.0)) / np.sum(wd))
    if n < 2 or inside.sum() < 2:
        return m, float("nan")
    z = wd * np.where(inside, x - m, 0.0) / np.sum(wd)
    if design is not None:
        return m, float(math.sqrt(max(design.total_cov(z)[0, 0], 0.0)))
    return m, float(math.sqrt(n / (n - 1) * np.sum(z ** 2)))


def total_cov(z: np.ndarray, w=None) -> np.ndarray:
    """The covariance matrix of the totals of the columns of z (one row per
    case, already multiplied by the weight). w: the cases' weights, for the
    design they carry; without one the cases are taken as independent."""
    design = design_of(w) if w is not None else None
    if design is not None:
        return design.total_cov(z)
    n = z.shape[0]
    d = z - z.mean(axis=0)
    return n / (n - 1) * d.T @ d


def proportions_cov(indicators: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Weighted proportions of the columns of a 0/1 matrix and their
    linearised covariance matrix."""
    weights = w
    w = np.asarray(w, dtype="float64")
    W = np.sum(w)
    p = (w[:, None] * indicators).sum(axis=0) / W
    z = w[:, None] * (indicators - p) / W
    return p, total_cov(z, weights)


def cells_cov(cell: np.ndarray, K: int, w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The weighted share of the cases in each of K cells (each case is in
    exactly one, numbered from 0) and the linearised covariance matrix of
    those shares: what proportions_cov gives for the cases-by-cells matrix
    of noughts and ones, worked without building it. A question by 141
    countries on a large international survey has 144,500 cases and 705 cells; written
    out, that matrix and its scores take over a gigabyte.

    A case's score is w (e - p) / W, e being its cell. Summed by cluster that
    is (a - b p) / W, with a the cluster's weight in each cell (nearly all
    noughts, so kept sparse) and b its whole weight; the rest is
    Design.total_cov's sum, multiplied out."""
    from scipy import sparse

    design = design_of(w)
    w = np.asarray(w, dtype="float64")
    n, W = len(w), float(np.sum(w))
    p = np.bincount(cell, weights=w, minlength=K) / W
    if design is not None and design.known is not None:
        return p, design.known.cells(cell, K, w, p, design.rows) / (W * W)
    if design is None:                      # every case its own cluster, in one stratum
        where = np.arange(n)
        where_s = np.zeros(n, dtype="int64")
        n_h = np.array([float(n)])
    elif design.own:                        # each case its own cluster: nothing to group
        where = np.arange(n)
        strata, where_s = design.strata()
        n_h = design.clusters_in[strata].astype("float64")
    else:
        _, first, where = np.unique(design.cluster, return_index=True, return_inverse=True)
        strata, where_s = np.unique(design.stratum[first], return_inverse=True)
        n_h = design.clusters_in[strata].astype("float64")
    m = int(where.max()) + 1 if n else 0
    A = sparse.coo_matrix((w, (where, cell)), shape=(m, K)).tocsr()       # each cluster's weight in each cell
    b = np.bincount(where, weights=w, minlength=m)                        # each cluster's whole weight
    many = n_h > 1
    scale = np.where(many, n_h / np.where(many, n_h - 1, 1.0), 1.0)[where_s]
    AtA = np.asarray((A.T @ sparse.diags(scale) @ A).todense())
    u = np.asarray(A.T @ (scale * b)).ravel()
    v = AtA - np.outer(u, p) - np.outer(p, u) + float(np.sum(scale * b * b)) * np.outer(p, p)
    if many.any():
        S = sparse.coo_matrix((np.ones(m), (where_s, np.arange(m))), shape=(len(n_h), m)).tocsr()
        sums = np.asarray((S @ A).todense()) - np.outer(S @ b, p)        # each stratum's summed scores, times W
        v -= (sums[many] / (n_h[many] - 1)[:, None]).T @ sums[many]
    return p, v / (W * W)


def wquantile(x, w, q) -> float:
    """A weighted quantile, by the weighted empirical distribution with
    linear interpolation between the points either side."""
    x = np.asarray(x, dtype="float64")
    w = np.asarray(w, dtype="float64")
    order = np.argsort(x, kind="mergesort")
    x, w = x[order], w[order]
    cum = np.cumsum(w) - 0.5 * w
    cum /= np.sum(w)
    return float(np.interp(q, cum, x))


def kish_n(w) -> float:
    """The effective sample size under the weights (Kish)."""
    w = np.asarray(w, dtype="float64")
    return float(np.sum(w) ** 2 / np.sum(w ** 2))


def rao_scott(table_cells: np.ndarray, row_idx: np.ndarray, col_idx: np.ndarray, w: np.ndarray, R: int, C: int) -> dict:
    """The Rao-Scott second-order corrected chi-square for a weighted
    two-way table, as an F statistic (survey::svychisq's default, and the
    "design-based F" of Stata's svy: tabulate).

    row_idx, col_idx: each case's row and column number; w: its weight."""
    n = len(w)
    nu = design_df(w)                               # n - 1 for independent cases
    weights, w = w, np.asarray(w, dtype="float64")
    W = float(np.sum(w))
    p, V = cells_cov(row_idx * C + col_idx, R * C, weights)     # cell proportions and their design covariance
    P = p.reshape(R, C)
    pr, pc = P.sum(axis=1), P.sum(axis=0)
    expected = np.outer(pr, pc)
    with np.errstate(divide="ignore", invalid="ignore"):
        pearson = n * np.nansum(np.where(expected > 0, (P - expected) ** 2 / expected, 0.0))
    # The interaction contrasts with the main effects taken out, and the
    # generalised design effects: how much more the weighted table's cells
    # vary than a simple random sample's would (survey::svychisq's own steps).
    def dummies(k):
        m = np.zeros((k, k - 1))
        m[1:, :] = np.eye(k - 1)
        return m
    rows_m = np.kron(dummies(R), np.ones((C, 1)))
    cols_m = np.kron(np.ones((R, 1)), dummies(C))
    X1 = np.column_stack([np.ones(R * C), rows_m, cols_m])
    X2 = np.column_stack([rows_m[:, [i]] * cols_m[:, [j]] for i in range(R - 1) for j in range(C - 1)])
    Cmat = X2 - X1 @ np.linalg.lstsq(X1, X2, rcond=None)[0]
    p0 = p                                          # the observed cell proportions, as svychisq uses
    inv = np.where(p0 > 0, 1.0 / np.where(p0 > 0, p0, 1.0), 0.0)
    denom = Cmat.T @ (inv[:, None] * Cmat) / n
    numer = Cmat.T @ (inv[:, None] * V * inv[None, :]) @ Cmat
    # The design effects are the roots of numer against denom (svychisq's solve(denom, numer)). A large, thin
    # table has empty cells (a country where nobody refused), and enough of them leave denom short of full
    # rank: solving it then gives a figure that shifts with the order of the rows. So the roots are taken
    # where denom has something to say, which is every direction when no cell is empty, and there it is the
    # same sum as before.
    vals, vecs = np.linalg.eigh((denom + denom.T) / 2)
    keep = vals > vals.max() * 1e-10
    half = vecs[:, keep] / np.sqrt(vals[keep])
    effects = half.T @ numer @ half
    trace = float(np.trace(effects))
    d0 = float(trace ** 2 / np.sum(effects * effects.T))
    df1 = d0
    df2 = d0 * nu
    F = pearson / trace
    return {"pearson": float(pearson), "F": float(F), "df1": float(df1), "df2": float(df2), "p": float(stats.f.sf(F, df1, df2))}
