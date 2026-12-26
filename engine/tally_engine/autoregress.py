"""ARIMA models, fitted to where the likelihood is highest.

statsmodels works out the exact likelihood quickly, but its own search starts
from one place, in the units of the series, and stopped short of the best
answer on about one real series in six. Here the series is differenced and
put in units of its own spread first, the search starts from the best of many
places, and it is finished by a second method. R's arima, by maximum
likelihood, gives the same figures where it finds the same height."""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np

STARTS = 60          # how many places are looked at before the search, which climbs from the best few
CLIMBS = 3
LONG_SEASON = 24     # periods the seasonal part looks back over, from which the likelihood is worked out the quicker way
HEAVY = 60           # and past which fewer places are looked at, as each look takes far longer
LONG = 600           # past which the places are looked at on this many periods, and only the climb is made on them all


class Settled(ValueError):
    """The differenced series never changes, so there is nothing to fit."""


@dataclass
class Arima:
    names: list[str]            # as statsmodels names them: const, ar.L1, ma.S.L12, sigma2
    params: np.ndarray
    se: np.ndarray              # nan where the figures do not hold one
    llf: float
    n: int                      # how many periods, once differenced
    whole: object               # the model of the series itself, for its fitted values and forecasts
    size: float                 # what one unit of it is worth
    start: float                # and where its nought is

    @property
    def aic(self) -> float:
        return 2 * len(self.params) - 2 * self.llf

    @property
    def bic(self) -> float:
        return np.log(self.n) * len(self.params) - 2 * self.llf

    @property
    def fitted(self) -> np.ndarray:
        return self.start + self.size * np.asarray(self.whole.fittedvalues, dtype="float64")

    def ahead(self, periods: int) -> tuple[np.ndarray, np.ndarray]:
        """The forecasts and their standard errors."""
        found = self.whole.get_forecast(periods)
        return self.start + self.size * np.asarray(found.predicted_mean), self.size * np.asarray(found.se_mean)

    def near_one(self, kind: str) -> float:
        """How near a part ("ar", "ma", "ar.S" or "ma.S") comes to being a
        difference: 1 is one. An autoregressive part there wants a difference
        taken, and a moving-average part there undoes one that was."""
        terms = {int(n.rsplit("L", 1)[1]): b for n, b in zip(self.names, self.params) if n.startswith(f"{kind}.L")}
        if not terms:
            return 0.0
        each = min(terms)
        line = np.r_[1.0, [(-1 if kind.startswith("ar") else 1) * terms.get(each * (i + 1), 0.0) for i in range(max(terms) // each)]]
        roots = np.roots(line)
        return float(max((r.real for r in roots if abs(r.imag) < 1e-6), default=0.0))


def differenced(y: np.ndarray, d: int, seasonal: int, period: int) -> np.ndarray:
    for _ in range(seasonal):
        y = y[period:] - y[:-period]
    return np.diff(y, d) if d else y


def bottom(slope, x: np.ndarray, reach: float = 1e-3) -> np.ndarray:
    """The very lowest place, from one next to it. What is made small no
    longer changes in its sixteenth figure while the place still has eight
    figures to go, so a search that asks whether it went down stops there, and
    two computers stop apart. These steps (Newton's) ask only where the slope
    is nought, and go on while each is shorter than the one before.

    reach: how far the first may go. The place is given back as it was where
    it is not the bottom of anything."""
    here = slope(x)
    if not len(x) or not np.isfinite(here).all():
        return x
    bend = np.empty((len(x), len(x)))
    for i in range(len(x)):
        near = x.copy()
        near[i] += 1e-6 * (1 + abs(x[i]))
        bend[:, i] = (slope(near) - here) / (near[i] - x[i])
    bend = (bend + bend.T) / 2
    if not np.isfinite(bend).all() or np.linalg.eigvalsh(bend)[0] <= 0:
        return x
    last = reach
    for _ in range(20):
        step = -np.linalg.solve(bend, here)
        size = float(np.max(np.abs(step) / (1 + np.abs(x))))
        if not size < 0.9 * last:
            break
        x, last = x + step, size
        here = slope(x)
        if size < 1e-15:
            break
    return x


def fit(y: np.ndarray, order: tuple[int, int, int], seasonal: tuple[int, int, int] = (0, 0, 0), period: int = 0) -> Arima:
    from scipy.optimize import minimize
    from statsmodels.tools.numdiff import approx_hess
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.innovations.arma_innovations import arma_innovations

    (p, d, q), (sp, sd, sq) = order, seasonal
    level = int(d + sd == 0)                                                          # with no difference the series has an average to come back to
    w = differenced(np.asarray(y, dtype="float64"), d, sd, period)
    middle = float(w.mean()) if level else 0.0
    size = float(np.sqrt(np.mean((w - middle) ** 2)))
    if np.ptp(w) <= 1e-9 * max(np.abs(y).max(), 1e-300):
        raise Settled
    round_ = lambda diffs, sdiffs: {"order": (p, diffs, q), "seasonal_order": (sp, sdiffs, sq, period) if any(seasonal) else (0, 0, 0, 0)}
    of = lambda part: ARIMA((part - middle) / size, trend="c" if level else "n", concentrate_scale=True, **round_(0, 0))
    model = of(w)
    k = p + q + sp + sq

    back_to = period * (sp + sq)
    heavy, quick = back_to > HEAVY, back_to >= LONG_SEASON

    def at_once(on, beta: np.ndarray) -> float:
        """The same likelihood by the innovations of the series, which for a
        long season takes a small part of the time."""
        ar, ma, sar, sma = np.split(beta[level:], np.cumsum([p, q, sp]))
        spread = lambda terms, sign, every: np.r_[1.0, np.ravel([[*[0.0] * (every - 1), sign * t] for t in terms])]
        back, on_errors = np.convolve(spread(ar, -1, 1), spread(sar, -1, period)), np.convolve(spread(ma, 1, 1), spread(sma, 1, period))
        u, v = arma_innovations(np.ravel(on.endog) - (beta[0] if level else 0.0), ar_params=-back[1:], ma_params=on_errors[1:], sigma2=1)
        return -on.nobs / 2 * (np.log(2 * np.pi * np.mean(u * u / v)) + 1) - np.log(v).sum() / 2

    def height(on):
        def lost(free: np.ndarray) -> float:
            try:
                at = at_once(on, np.asarray(on.transform_params(free), dtype="float64")) if quick else on.loglike(free, transformed=False)
            except (np.linalg.LinAlgError, ValueError):
                return 1e10
            return -float(at) / on.nobs if np.isfinite(at) else 1e10
        return lost

    lost, near = height(model), height(of(w[:max(LONG, 4 * period * (sp + sq))]))

    rng = np.random.default_rng(1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if k:
            try:
                own = np.asarray(model.untransform_params(model.start_params), dtype="float64")
            except (np.linalg.LinAlgError, ValueError):
                own = np.zeros(level + k)
            places = [own, np.zeros(level + k), *(np.r_[np.zeros(level), rng.normal(0, 1.5, k)] for _ in range(STARTS // 5 if heavy else STARTS))]
            places = sorted((x for x in places if np.all(np.isfinite(x))), key=near)
            climbed = [minimize(near, x, method="BFGS", options={"gtol": 1e-7, "maxiter": 300}) for x in [own, *places[:1 if heavy else CLIMBS]] if np.all(np.isfinite(x))]
            best = min(climbed, key=lambda r: r.fun)
            if len(w) > LONG or heavy:
                best = minimize(lost, min((x for x in (best.x, own) if np.all(np.isfinite(x))), key=lost), method="BFGS", options={"gtol": 1e-7, "maxiter": 300}).x
            else:
                best = min(best, minimize(lost, best.x, method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-13, "maxiter": 400 * (level + k), "maxfev": 400 * (level + k)}), key=lambda r: r.fun)
                best = min(best, minimize(lost, best.x, method="BFGS", options={"gtol": 1e-9, "maxiter": 300}), key=lambda r: r.fun).x
        else:
            best = minimize(lost, np.zeros(level), method="BFGS").x if level else np.zeros(0)
        def slope(at: np.ndarray) -> np.ndarray:
            """How the height changes with each number, from four places about it: the same on every computer to a dozen figures."""
            out = np.empty(len(inside))
            for j, i in enumerate(inside):
                step = np.zeros(len(at))
                step[i] = 2e-3
                out[j] = (8 * (lost(at + step) - lost(at - step)) - (lost(at + 2 * step) - lost(at - 2 * step))) / (12 * 2e-3)
            return out

        # A moving-average part at the end of its range is out of reach of the search, which stops somewhere on the way there.
        free = np.ones(len(best), dtype=bool)
        for i in (*range(level + p, level + p + q), *range(level + p + q + sp, len(best))):
            if abs(best[i]) > 30:
                out = best.copy()
                out[i] = np.sign(best[i]) * 1e6
                if abs(lost(out) - lost(best)) < 1e-6 and lost(out) <= lost(best) + 1e-12:
                    best, free[i] = out, False
        inside = np.flatnonzero(free)

        def among(some: np.ndarray) -> np.ndarray:
            full = best.copy()
            full[inside] = some
            return full

        best = among(bottom(lambda some: slope(among(some)), best[inside]))
        beta = np.asarray(model.transform_params(best), dtype="float64")
        if len(beta):
            seen = -approx_hess(beta, lambda b: at_once(model, b) if quick else model.loglike(b, transformed=True))
            try:
                spread = np.diag(np.linalg.inv(seen))
            except np.linalg.LinAlgError:
                spread = np.full(len(beta), np.nan)
        else:
            spread = np.zeros(0)
        done = model.filter(beta, cov_type="none")
        noise = float(done.scale)
        start = middle if level else float(y[0])
        whole = ARIMA((np.asarray(y, dtype="float64") - start) / size, trend="c" if level else "n", **round_(d, sd)).filter(np.r_[beta, noise], cov_type="none")
    se = np.sqrt(np.where(spread > 0, spread, np.nan))
    params = beta.copy()
    if level:
        params[0], se[0] = middle + size * beta[0], size * se[0]
    return Arima([*model.param_names, "sigma2"], np.r_[params, noise * size ** 2], np.r_[se, noise * size ** 2 * np.sqrt(2 / len(w))],
                 float(done.llf) - len(w) * np.log(size), len(w), whole, size, start)
