"""ARIMA fitted to where the likelihood is highest, held against R 4.3's arima(method = "ML"), and what a model shows of a difference too few or too many."""

import warnings

import numpy as np
import pandas as pd
import pytest

from conftest import Study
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


@pytest.mark.parametrize("order, season", [((1, 0, 1), (0, 0, 0)), ((2, 1, 2), (0, 0, 0)), ((0, 1, 1), (0, 1, 1))])
def test_the_same_forecast_comes_from_every_computer(order, season):
    """Moving the data by one in their 16th figure, as another processor's sums do, moved these in the eighth and sooner: the
    search stopped where the likelihood no longer changed. The last of the three has a part at the end of its range."""
    r = np.random.default_rng(4)
    noise = r.normal(size=228)
    y = np.round(50 + 10 * np.sin(np.arange(228) * np.pi / 6) + 3 * (np.r_[noise[1:], 0] + noise * 0.5), 1)
    said = []
    for wobble in (0, *(r.integers(-1, 2, len(y)) * 2.2e-16 for _ in range(2))):
        said.append(np.concatenate(autoregress.fit(y * (1 + wobble), order, season, 12 if any(season) else 0).ahead(6)))
    assert np.allclose(said[1:], said[0], rtol=0, atol=1e-9)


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


SEASONED = np.round(100 + 0.5 * np.arange(1, 49) + 10 * np.sin(2 * np.pi * np.arange(1, 49) / 4) + np.cumsum(np.random.default_rng(3).normal(size=48)), 2)


@pytest.mark.parametrize("kind, weights", [("simple", "a"), ("holt", "ab"), ("damped", "abd"), ("hw_add", "abg")])
def test_the_range_of_a_smoothed_forecast_widens_with_each_part(study, kind, weights):
    """It widened with the level alone, and 95% ranges held the truth 70% of the time. Hyndman and others (2008), table 6.1, as R's ets."""
    y = SEASONED if kind == "hw_add" else np.cumsum(np.cumsum(np.random.default_rng(4).normal(size=48))) + np.random.default_rng(5).normal(size=48) * 2
    out = study(pd.DataFrame({"y": y})).run("smoothing", {"kind": kind, "period": 4, "horizon": 6}, series=["y"])
    rows = out.table("Forecast")["rows"]
    half = np.array([(r["hi"] - r["lo"]) / 2 / 1.959964 for r in rows])
    said = [r["value"] for r in out.tables()[-2]["rows"]]
    a, b, g, phi = said[0], said[1] if "b" in weights else 0.0, said[2] if "g" in weights else 0.0, said[-1] if "d" in weights else 1.0
    adds = [a + a * b * sum(phi ** i for i in range(1, j + 1)) + (g if j % 4 == 0 and "g" in weights else 0.0) for j in range(1, 6)]
    if "b" in weights and kind != "hw_add":
        assert b > 0.01, "or the trend is not put to the test"
    assert half / half[0] == pytest.approx(np.sqrt(1 + np.r_[0.0, np.cumsum(np.square(adds))]), rel=1e-5)


def test_smoothing_looks_past_the_first_model_it_finds(study):
    """The search that starts from one place ended with errors 5% larger here."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    from tally_engine.procedures.series import settled, smoothed
    spec, gains = {"trend": "add", "seasonal": "add", "seasonal_periods": 4}, []
    for seed in range(12):
        rng = np.random.default_rng(seed)
        y = np.round(np.cumsum(rng.normal(size=30)) + rng.normal(size=30) * 2 + 50, 1)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = ExponentialSmoothing(y, initialization_method="estimated", **spec).fit()
        gains.append(np.sum((y - fit.fittedvalues) ** 2) / np.sum((y - smoothed(y, spec, settled(y, spec, fit), 0)) ** 2) - 1)
    assert min(gains) > -1e-9 and max(gains) > 0.02


def test_a_long_season_takes_seconds_and_gives_the_same_figures(monkeypatch):
    """A long season's likelihood comes from the innovations: a season of 52 took 28 seconds, and takes 4."""
    rng = np.random.default_rng(5)
    at = np.arange(200)
    y = 50 + np.cumsum(rng.normal(0, 0.3, 200)) + 5 * np.sin(2 * np.pi * at / 26) + rng.normal(0, 1, 200)
    quick = autoregress.fit(y, (1, 0, 1), (0, 1, 1), 26)
    monkeypatch.setattr(autoregress, "LONG_SEASON", 10 ** 6)
    slow = autoregress.fit(y, (1, 0, 1), (0, 1, 1), 26)
    assert quick.llf == pytest.approx(slow.llf, abs=1e-5) and quick.params == pytest.approx(slow.params, rel=1e-3) and quick.se == pytest.approx(slow.se, rel=1e-3, nan_ok=True)


def test_a_season_too_long_for_the_model_is_refused_at_once(study):
    s = study(pd.DataFrame({"sales": np.random.default_rng(1).normal(100, 5, 800)}))
    with pytest.raises(Problem, match="A season of 365 periods is too long"):
        s.run("arima", {"p": 1, "d": 0, "q": 1, "sp": 0, "sd": 1, "sq": 1, "period": 365}, series=["sales"])


def test_a_forecast_that_turns_back_against_the_trend_says_so(files):
    days = pd.date_range("2025-03-01", periods=120, freq="D")
    df = pd.DataFrame({"day": days, "visits": 100 + np.arange(120) * 0.5 + np.random.default_rng(3).normal(0, 9, 120).round(1)})
    said = Study(files, df).run("arima", series=["visits"], time=["day"])
    assert "visits goes up over these periods" in " ".join(said.notices()) and said.result["next"][0]["options"] == {"d": 1}
    assert "for 29 June 2025, and most likely" in said.plain()[0]
    again = Study(files, df).run("arima", {"d": 1, "q": 1}, series=["visits"], time=["day"])
    assert "goes up over these periods" not in " ".join(again.notices())
