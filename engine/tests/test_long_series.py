# SPDX-License-Identifier: Apache-2.0
"""A long series, such as a logger's readings: how long a season is taken to
be where nobody says, what its charts draw, and sums that do not grow with
the square of its length."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine.datasets import Files, Problem
from tally_engine.procedures import series

R = np.random.default_rng(5)


def temps(files: Files, when, every: int) -> Study:
    n = len(when)
    return Study(files, pd.DataFrame({"when": when, "temp": (15 + 5 * np.sin(np.arange(n) * 2 * np.pi / every) + R.normal(0, 1, n)).round(2)}))


def result(st: Study, files: Files, proc: str, slots: dict, options: dict | None = None):
    return st.run(proc, options, **slots)


@pytest.mark.parametrize("when, season, said", [
    (pd.date_range("2024-01-01", periods=240, freq="h"), 24, "24 periods, which is a day, as they are an hour apart"),
    (pd.date_range("2024-01-01", periods=400, freq="30min"), 48, "48 periods, which is a day, as they are half an hour apart"),
    (pd.date_range("2024-01-01", periods=60, freq="D"), 7, "7 periods, which is a week, as they are a day apart"),
    (pd.bdate_range("2024-01-01", periods=60), 5, "5 periods, which is a working week, as they are a day apart"),
    (pd.date_range("2018-01-01", periods=60, freq="MS"), 12, ""),
    (pd.date_range("2010-01-01", periods=40, freq="QS"), 4, ""),
    (pd.date_range("2018-01-01", periods=60, freq="MS").strftime("%b-%y"), 12, ""),            # what anybody would take it to be, so nothing is said
    (pd.date_range("2018-01-01", periods=130, freq="W").strftime("%d/%m/%Y"), 52, "52 periods, which is a year, as they are a week apart"),
    (pd.date_range("2020-01-04", periods=60, freq="14D"), 26, "26 periods, which is a year, as they are a fortnight apart"),
])
def test_a_season_goes_by_the_dates_where_nobody_says(files: Files, when, season, said):
    st = temps(files, when, season)
    out = result(st, files, "decomposition", {"series": ["temp"], "time": ["when"]})
    assert len(out.table("Seasonal pattern")["rows"]) == season
    assert any(said in n for n in out.notices()) if said else not out.notices()
    given = result(st, files, "decomposition", {"series": ["temp"], "time": ["when"]}, {"period": 6})
    assert len(given.table("Seasonal pattern")["rows"]) == 6
    assert not any("A season was taken" in n for n in given.notices())


def test_twelve_and_said_where_nothing_tells(files: Files):
    st = Study(files, pd.DataFrame({"sold": R.normal(50, 5, 48).round(1), "turn": np.arange(48)}))
    for time, said in (([], "There is no time order to say how many periods make a season"), (["turn"], "turn does not say how many periods make a season")):
        out = result(st, files, "decomposition", {"series": ["sold"], "time": time})
        assert len(out.table("Seasonal pattern")["rows"]) == 12
        assert any(said in n for n in out.notices())
    # Nothing is said where no season is looked for.
    for proc, options in (("arima", {}), ("smoothing", {"kind": "simple"})):
        assert not any("season" in n for n in result(st, files, proc, {"series": ["sold"], "time": []}, options).notices())


def test_years_have_no_season(files: Files):
    st = temps(files, pd.date_range("1960-01-01", periods=60, freq="YS"), 12)
    out = result(st, files, "smoothing", {"series": ["temp"], "time": ["when"]})
    assert not any("Holt-Winters" in r["model"] for r in out.table("Models compared")["rows"])


@pytest.mark.parametrize("called, season", [("Week", 52), ("week_no", 52), ("Week number", 52), ("Month", 12), ("Day", 7), ("hour", 24), ("Year", 0), ("Weekly target", 12), ("Turn", 12)])
def test_a_count_of_weeks_says_what_it_is_by_its_name(files: Files, called, season):
    st = Study(files, pd.DataFrame({"t": np.arange(1, 121), "sold": R.normal(50, 5, 120).round(1)}), known={"t": {"label": called}})
    if not season:
        with pytest.raises(Problem, match="a year has no season within it"):
            result(st, files, "decomposition", {"series": ["sold"], "time": ["t"]})
        return
    out = result(st, files, "decomposition", {"series": ["sold"], "time": ["t"]})
    assert len(out.table("Seasonal pattern")["rows"]) == season


def test_dates_at_no_even_step_have_no_season(files: Files):
    st = temps(files, pd.date_range("2023-02-01", periods=60, freq="11D"), 12)
    with pytest.raises(Problem, match="not evenly apart, so they do not say how long a season is"):
        result(st, files, "decomposition", {"series": ["temp"], "time": ["when"]})
    assert not any("season" in n for n in result(st, files, "smoothing", {"series": ["temp"], "time": ["when"]}).notices())


def test_nothing_is_said_of_a_season_there_are_too_few_periods_for(files: Files):
    st = Study(files, pd.DataFrame({"Week": np.arange(1, 53), "sold": R.normal(50, 5, 52).round(1)}))
    assert not any("season" in n for n in result(st, files, "smoothing", {"series": ["sold"], "time": ["Week"]}).notices())


def test_a_chart_of_a_very_long_series_draws_its_highest_and_lowest(files: Files):
    n = 20_000
    st = temps(files, pd.date_range("2020-01-01", periods=n, freq="h"), 24)
    y = files.read_frame(st.meta, ["temp"])["temp"].to_numpy()
    for proc, options in (("decomposition", {}), ("arima", {"horizon": 24})):
        out = result(st, files, proc, {"series": ["temp"], "time": ["when"]}, options)
        chart = out.charts()[0]
        lines = [s for p in chart["panels"] for s in p["series"]] if proc == "decomposition" else chart["series"]
        assert all(len(s["values"]) == len(chart["x"]) for s in lines)
        if proc == "decomposition":             # 833 days of one pattern would be a black block
            assert [p["name"] for p in chart["panels"]] == ["Observed", "Trend", "Left over"]
            once = out.charts()[1]
            assert once["x"] == [f"{h:02d}:00" for h in range(24)] and len(once["series"][0]["values"]) == 24
        assert len(chart["x"]) <= series.MOST_DRAWN + 50 and len(json.dumps(chart)) < 500_000
        seen = [v for v in lines[0]["values"] if v is not None]
        assert max(seen) == pytest.approx(y.max()) and min(seen) == pytest.approx(y.min())
        assert "highest and the lowest of every stretch" in json.dumps(chart)
        if proc == "arima":
            assert sum(v is not None for v in lines[2]["values"]) == 25           # every period ahead, and where they start from
            assert lines[1]["values"][-1] is None and all(k in lines[2] for k in ("lo", "hi", "lo2", "hi2"))


def test_a_series_that_fits_is_drawn_whole(files: Files):
    st = temps(files, pd.date_range("2024-01-01", periods=300, freq="h"), 24)
    chart = result(st, files, "decomposition", {"series": ["temp"], "time": ["when"]}).charts()[0]
    assert len(chart["x"]) == 300 and "stretch" not in json.dumps(chart)


def test_autocorrelations_are_those_of_statsmodels():
    from statsmodels.stats.diagnostic import acorr_ljungbox
    from statsmodels.tsa.stattools import acf

    y = np.cumsum(R.normal(0, 1, 500))
    np.testing.assert_allclose(series.by_lag(y, 20), acf(y, nlags=20, fft=False), rtol=1e-11)
    q, _, p = series.ljung_box(y, 20)
    np.testing.assert_allclose([q, p], acorr_ljungbox(y, lags=[20]).iloc[0], rtol=1e-9)
