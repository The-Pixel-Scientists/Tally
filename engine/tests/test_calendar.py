# SPDX-License-Identifier: Apache-2.0
"""Words that come one after another, such as months and waves, in the order
they come and not the order of the alphabet (ratings.calendar, _in_turn)."""

import datetime as dt
import random

import numpy as np
import pandas as pd
import pytest
from conftest import run_shown

from tally_engine import textfiles, transforms
from tally_engine.datasets import build_variables
from tally_engine.procedures import series
from tally_engine.procedures.series import future_labels
from tally_engine.ratings import in_order

TURNS = [
    ["Jan", "Feb", "March", "Apr."], ["Mon", "Tuesday", "Wed", "Sunday"], ["Jan-20", "Feb-20", "Apr-20", "Jan-21"], ["January 2020", "April 2020"], ["2020 Q1", "2020 Q2", "2021 Q1"],
    ["Q1 2020", "Q2 2020", "Q1 2021"], ["Q1", "Q2", "Q3"], ["2023-01", "2023-02", "2023-10"], ["2022/11", "2022/12", "2023/01"], ["01/2020", "02/2020", "01/2021"], ["2020M01", "2020M02", "2021M01"], ["Jan to Mar 2020", "Apr to Jun 2020"], ["Spring", "Autumn"],
    ["Jan-98", "Feb-98", "Jan-99", "Jan-00"], ["Nov-29", "Dec-29", "Jan-30", "Feb-30"], ["Q4 2029", "Q1 2030"], ["Q4 29", "Q1 30"], ["Jan-03", "Jan-14", "Feb-20"], ["3 Jan", "14 Jan", "1 Feb"],
    ["Wave 1", "Wave 2", "Wave 10"], ["Baseline", "Week 1", "Week 2", "Week 10"], ["Year 7", "Year 8", "Year 10", "Don't know"], ["Before", "After"], ["Pre", "Post"], ["First", "Second", "Third"],
    ["1. North", "2. South", "10. Wales"], ["5 miles", "10 miles"], ["Small", "Medium", "Large"], ["S", "M", "L", "XL"],
]


@pytest.mark.parametrize("words", TURNS, ids=lambda w: w[0])
def test_what_comes_first_goes_first(words):
    for seed in range(5):
        found = in_order(tuple(random.Random(seed).sample(words, len(words))))
        assert [*found.steps, *found.beside] == words and not found.rating


@pytest.mark.parametrize("words", [["North", "South"], ["Mark", "May"], ["12a", "9b"], ["A1", "B2"], ["S", "M"], ["Yes", "No"], ["Wave 1", "Wave 01", "Wave 2"], ["1", "2", "10"], ["Jan-20", "Soon"], ["Nov-18", "Mar-21"], ["Nov-18", "Mar-21", "Jun-23"]], ids=str)
def test_words_that_say_no_order_are_left_to_the_alphabet(words):
    assert in_order(tuple(words)) is None


def run_of(start, periods, freq, said="%b-%y"):
    return list(pd.date_range(start, periods=periods, freq=freq).strftime(said))


@pytest.mark.parametrize("words", [run_of("2016-03-01", 20, "QS-MAR"), run_of("2008-01-01", 156, "MS"), run_of("2001-01-01", 336, "MS"), run_of("2027-01-01", 72, "MS"), run_of("1994-01-01", 120, "MS"),
                                   run_of("2024-01-01", 366, "D", "%b-%d"), run_of("2024-01-05", 20, "W-FRI", "%b-%d"), run_of("2024-01-01", 65, "B", "%b-%d")],
                         ids=["quarters", "13 years of months", "28 years of months", "past 2030", "past 2000", "a year of days", "weeks", "working days"])
def test_months_with_a_year_and_months_with_a_day_are_told_apart_by_their_run(words):
    some = [w for i, w in enumerate(words) if i % 11 != 5]            # and with a few missing
    for said in (words, some) if 60 < len(words) < 300 else (words,):
        assert list(in_order(tuple(random.Random(1).sample(said, len(said)))).steps) == said


def test_a_list_that_is_only_numbered_makes_groups_and_not_a_scale():
    df = pd.DataFrame({"area": ["1. North", "2. South", "10. Wales"] * 4, "size": ["Small", "Large", "Medium"] * 4})
    got = transforms.autorecode({"variables": build_variables(df), "rows": len(df), "sets": [], "filter": None, "weight": None}, df, {"vars": ["area", "size"]})
    known = got["known"]
    assert known["area_n"]["measure"] == "nominal" and known["size_n"]["measure"] == "ordinal"
    assert list(known["area_n"]["values"].values()) == ["1. North", "2. South", "10. Wales"]
    assert "in area_n may only number a list" in str(got)


@pytest.fixture
def monthly(study):
    when = pd.date_range("2019-07-01", periods=48, freq="MS")
    sales = 200 + 3 * np.arange(48) + 40 * np.sin(np.arange(48) * np.pi / 6 + 0.4) + np.random.default_rng(3).normal(size=48)       # with nothing in it exactly nought, which is all rounding
    return lambda said: (study(pd.DataFrame({"Month": when if said is None else when.strftime(said), "Sales": sales}).sample(frac=1, random_state=3)), sales)


@pytest.mark.parametrize("said, first, after", [("%b-%y", "Jul-19", "Jul-23"), ("%B %Y", "July 2019", "July 2023"), ("%m/%Y", "07/2019", "07/2023"), (None, "Jul 2019", "Jul 2023")])
def test_a_series_by_months_in_words_runs_by_the_calendar(monthly, said, first, after):
    s, sales = monthly(said)
    out = s.run("decomposition", {}, series=["Sales"], time=["Month"])
    line = next(c for c in out.charts() if c["kind"] in ("panels", "line"))
    assert line["x"][0] == first and future_labels(line["x"], 2)[0] == after
    seen = line["panels"][0]["series"][0]["values"] if line["kind"] == "panels" else line["series"][0]["values"]
    np.testing.assert_allclose(seen, sales)
    assert not out.notices()
    shown = run_shown(s.run("autocorrelation", {"lags": 3}, series=["Sales"], time=["Month"]).result["code"], s.files.read_frame(s.meta))
    np.testing.assert_allclose(shown["y"], sales)


def test_quarters_go_on_as_they_are_written():
    assert future_labels(["2020 Q3", "2020 Q4"], 2) == ["2021 Q1", "2021 Q2"]
    assert future_labels(["Q3 2020", "Q4 2020"], 1) == ["Q1 2021"]


def test_periods_in_words_nobody_can_order_are_said_to_be_taken_by_the_alphabet(study):
    s = study(pd.DataFrame({"when": [f"{w} day" for w in "good bad slow fast wet dry hot cold late early".split()], "y": np.arange(10.0) ** 2}))
    out = s.run("autocorrelation", {"lags": 3}, series=["y"], time=["when"])
    assert "order of the alphabet" in out.notices()[0]


def test_a_day_as_excel_writes_it_is_a_date():
    """3-Jan-20 is what Excel makes of 3 January 2020, and what it puts in a CSV."""
    from tally_engine.textfiles import dates

    made, way, lost = dates(pd.Series(["3-Jan-20", "14-Feb-20", "1-Dec-99", "9-Jul-29 14:30", None]))
    assert [str(d) for d in made.dropna()] == ["2020-01-03 00:00:00", "2020-02-14 00:00:00", "1999-12-01 00:00:00", "2029-07-09 14:30:00"]
    assert not way and not lost
    assert dates(pd.Series(["Jan-20", "Feb-20"]))[0] is None and dates(pd.Series(["3 Jan", "14 Feb"]))[0] is None


def _days(*a, said="%Y-%m-%d", **k):
    return [d.strftime(said) for d in pd.date_range(*a, **k)]


@pytest.mark.parametrize("labels, after", [
    (_days("2023-01-01", periods=30, freq="MS", said="%b %Y"), ["Jul 2025", "Aug 2025"]),
    (_days("2023-01-31", periods=30, freq="ME"), ["2025-07-31", "2025-08-31"]),
    (_days("2025-01-06", periods=60, freq="D"), ["2025-03-07", "2025-03-08"]),
    (_days("2025-01-06", periods=60, freq="B"), ["2025-03-31", "2025-04-01"]),
    (_days("2025-01-06", periods=30, freq="W"), ["2025-08-10", "2025-08-17"]),
    (_days("2025-01-06 00:00", periods=60, freq="h", said="%Y-%m-%d %H:%M"), ["2025-01-08 12:00", "2025-01-08 13:00"]),
])
def test_a_row_left_out_does_not_hide_what_comes_next(labels, after):
    assert future_labels(labels, 2) == after == future_labels(labels[:12] + labels[13:], 2)


def test_dates_with_no_even_step_are_counted_on_in_words():
    labels = ["2020-01-02", "2020-01-09", "2020-01-20", "2020-02-01", "2020-02-03", "2020-02-20", "2020-03-01", "2020-03-04"]
    ahead = future_labels(labels, 3)
    assert ahead == ["+1", "+2", "+3"]
    assert series.when(None, {}, ahead[0]) == "the next period" and series.when(None, {}, ahead[2]) == "3 periods on"


def test_readings_every_hour_have_a_day_for_a_season():
    hours = pd.Series(pd.date_range("2025-03-01", periods=24 * 10, freq="h"))
    assert series.spacing(hours) == ("hour", 0) and series.season("hour", hours) == 24
    assert series.spacing(hours.drop([50, 51])) == ("hour", 2)
    assert series.spacing(pd.Series(pd.date_range("2025-03-01", periods=200, freq="30min")))[0] == "half hour"
    office = hours[(hours.dt.hour >= 9) & (hours.dt.hour < 17)]
    assert series.spacing(office) is None       # eight a day, so no season of 24


def test_a_percentage_error_is_left_out_where_figures_come_near_nought():
    assert series.accuracy(np.array([10.0, 11, 12, 11, 10]), np.array([10.5, 11, 11.5, 11, 10]))["mape"] > 0
    assert "mape" not in series.accuracy(np.array([10.0, 11, 0.1, 11, 10]), np.array([10.5, 11, 11.5, 11, 10]))


def test_a_gap_early_on_leaves_the_hour_its_name():
    hours = _days("2025-03-01 00:00", periods=24 * 20, freq="h", said="%Y-%m-%d %H:%M")
    assert series.in_season(hours, 10, 24) == "at 10:00"
    assert series.in_season(hours[:50] + hours[52:], 10, 24) == "at 12:00"
    assert series.in_season(hours[:240] + hours[245:], 10, 24) == "at the 11th of every 24 periods"


def test_office_hours_have_a_season_of_the_working_day():
    hours = pd.Series(pd.date_range("2025-03-03", periods=24 * 28, freq="h"))
    office = hours[(hours.dt.hour >= 9) & (hours.dt.hour < 17) & (hours.dt.day_of_week < 5)]
    assert series.a_day(office) == 8 == series.season("reading", office)
    assert series.a_day(pd.Series(pd.date_range("2025-03-03", periods=60))) == 0        # one a day
    assert series.a_day(pd.Series(np.random.default_rng(1).choice(hours, 90, replace=False))) == 0
    labels = [d.strftime("%Y-%m-%d %H:%M") for d in office]
    assert labels[-1] == "2025-03-28 16:00" and future_labels(labels, 9)[::8] == ["2025-03-31 09:00", "2025-04-01 09:00"]
    assert series.in_season(labels, 4, 8) == "at 13:00"


def test_years_and_numbers_go_on_by_the_same_step():
    assert future_labels(["2018", "2019", "2020"], 2) == ["2021", "2022"] and future_labels(["1", "3", "5"], 2) == ["7", "9"]


@pytest.mark.parametrize("said, after", [
    (["Q3 20/21", "Q4 20/21", "Q1 21/22", "Q2 21/22"], ["Q3 21/22", "Q4 21/22", "Q1 22/23"]),
    (["2020/21 Q3", "2020/21 Q4", "2021/22 Q1", "2021/22 Q2"], ["2021/22 Q3", "2021/22 Q4", "2022/23 Q1"]),
    (["Q3 24", "Q4 24", "Q1 25", "Q2 25"], ["Q3 25", "Q4 25", "Q1 26"]),
])
def test_the_quarters_of_a_financial_year_come_in_their_order(said, after):
    assert list(in_order(sorted(said)).steps) == said
    assert future_labels(said, 3) == after


def test_a_week_commencing_is_a_date():
    from tally_engine.textfiles import dates

    for said in (["w/c 06/01/2025", "w/c 13/01/2025"], ["Week commencing 6 Jan 2025", "Week commencing 13 Jan 2025"], ["W/E Mon 06.01.25", "W/E Mon 13.01.25"], ["wk ending: 2025-01-06", "wk ending: 2025-01-13"]):
        assert [str(d.date()) for d in dates(pd.Series(said))[0]] == ["2025-01-06", "2025-01-13"], said
    assert dates(pd.Series(["Week 1", "Week 2"]))[0] is None


def test_a_forecast_is_kept_to_what_the_figures_can_be(study):
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"Month": pd.date_range("2023-01-01", periods=24, freq="MS"), "Errors": rng.poisson(1.2, 24), "Answered %": rng.integers(80, 101, 24), "Net change": rng.integers(0, 9, 24)})
    s = study(df)
    ends = lambda y, proc="smoothing": [(r["lo"], r["hi"]) for t in s.run(proc, {}, series=[y], time=["Month"]).tables() if t["title"] == "Forecast" for r in t["rows"]]
    for proc in ("smoothing", "arima"):
        assert min(lo for lo, _ in ends("Errors", proc)) == 0 and max(hi for _, hi in ends("Errors", proc)) > 2
        assert max(hi for _, hi in ends(s.meta["variables"][2]["name"], proc)) == 100
    assert min(lo for lo, _ in ends(s.meta["variables"][3]["name"])) < 0, "a net change may well be below nought"
    out = s.run("smoothing", {}, series=["Errors"], time=["Month"])
    assert "Cut off at 0, as Errors does not go below that." in str(out.tables())


def test_a_day_of_the_week_and_figures_take_the_year_that_fits():
    days = pd.date_range("2025-01-03", periods=30, freq="3D")
    for said in ("%a %d/%m", "%a %m/%d", "%a %d.%m"):
        made, year = textfiles.dates_with_no_year(pd.Series(days.strftime(said)), dt.date(2026, 12, 25))
        assert year == "2025" and made.tolist() == days.tolist()
    assert textfiles.dates_with_no_year(pd.Series(["Fri 03/13", "Fri 04/13", "Fri 05/13"]), dt.date(2026, 12, 25)) is None


def test_an_age_beside_a_date_of_birth_leaves_the_date():
    made = textfiles.dates(pd.Series(["28/09/1971 (54)", "03/02/1960 (65)", "14/12/1983 (41 yrs)"]))[0]
    assert made.tolist() == [pd.Timestamp("1971-09-28"), pd.Timestamp("1960-02-03"), pd.Timestamp("1983-12-14")]
