"""ARIMA fitted to where the likelihood is highest, held against R 4.3's arima(method = "ML"), and what a model shows of a difference too few or too many."""

import warnings

import numpy as np
import pandas as pd
import pytest

from tally_engine import autoregress
from tally_engine.datasets import Problem


def wandering(seed):
    rng = np.random.default_rng(seed)
    return np.round(np.cumsum(rng.normal(size=60)) * 200 + 3000 + rng.normal(size=60) * 150, 1)


@pytest.mark.parametrize("seed, params, se, llf", [
    (1, [2912.296, 1.023461, -0.094820, -0.454330, 45513.03], [181.542, 0.337446, 0.291835, 0.304540], -407.4793253),
    (32, [3384.010, -0.022460, 0.832303, 0.767655, 48201.12], [231.274, 0.0900335, 0.0793955, 0.1086707], -409.5557568),
])
def test_the_search_does_not_stop_short(seed, params, se, llf):
    """statsmodels' own stops two lower on each, with other terms: 1.78, -0.78 and -1.00 on the first."""
    from statsmodels.tsa.arima.model import ARIMA
    y = wandering(seed)
    r = autoregress.fit(y, (2, 0, 1))
    assert r.names == ["const", "ar.L1", "ar.L2", "ma.L1", "sigma2"]
    assert r.params == pytest.approx(params, rel=1e-3) and r.se[:4] == pytest.approx(se, rel=1e-2) and r.llf == pytest.approx(llf, abs=1e-5)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert ARIMA(y, order=(2, 0, 1)).fit().llf < r.llf - 1.5


def test_the_unit_of_the_series_changes_nothing():
    y = wandering(5)
    small, large = (autoregress.fit(y * by, (1, 1, 1)) for by in (1e-4, 1e5))
    assert small.params[:2] == pytest.approx(large.params[:2], abs=1e-6) and small.se[:2] == pytest.approx(large.se[:2], rel=1e-4)
    assert [a * 1e9 for a in small.ahead(3)[1]] == pytest.approx(list(large.ahead(3)[1]), rel=1e-6)


def test_near_one_reads_each_part_by_itself():
    r = autoregress.Arima(["ar.L1", "ar.L2", "ma.L1", "ma.S.L12", "sigma2"], np.array([1.5, -0.5, -0.4, -1.0, 1.0]), np.zeros(5), 0.0, 50, None, 1.0, 0.0)
    assert r.near_one("ar") == pytest.approx(1.0) and r.near_one("ma") == pytest.approx(0.4)
    assert r.near_one("ma.S") == pytest.approx(1.0) and r.near_one("ar.S") == 0.0


@pytest.fixture
def run(study):
    return lambda y, **options: study(pd.DataFrame({"y": y})).run("arima", {"horizon": 3, **options}, series=["y"]).result


def test_a_difference_too_few_or_too_many_is_said_with_a_button(run):
    rng = np.random.default_rng(5)
    walk, still = np.cumsum(rng.normal(size=120)), rng.normal(size=80) + 5
    few = run(walk, p=1)
    assert "y wanders" in str(few["blocks"]) and few["next"][0]["options"] == {"d": 1}
    many = run(still, p=0, d=1, q=1)
    assert "differenced once too often" in str(many["blocks"]) and many["next"][0]["options"] == {"d": 0}
    for right in (run(walk, p=0, d=1, q=1), run(still, p=1)):
        assert "wanders" not in str(right["blocks"]) and "too often" not in str(right["blocks"]) and not right.get("next")


def test_a_straight_line_is_not_modelled(run):
    """It gave a log likelihood of nought, and terms of nought."""
    with pytest.raises(Problem, match="goes up or down by a fixed amount"):
        run(np.arange(40) * 2.5 + 3, p=1, d=1)
    with pytest.raises(Problem, match="the same in every period"):
        run(np.full(40, 3.0), p=1)
