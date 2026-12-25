# SPDX-License-Identifier: Apache-2.0
"""Words that come one after another, such as months and waves, in the order
they come and not the order of the alphabet (ratings.calendar, _in_turn)."""

import random

import numpy as np
import pandas as pd
import pytest
from conftest import run_shown

from tally_engine import transforms
from tally_engine.datasets import build_variables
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
