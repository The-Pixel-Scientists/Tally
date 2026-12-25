"""Rates (tally_engine/procedures/rate.py): held to R in test_rsketch.py,
and here to figures anyone can work out."""

import pandas as pd
import pytest

from conftest import data
from test_compare import KNOWN
from tally_engine import chooser
from tally_engine.datasets import Problem
from tally_engine.procedures.rate import counts_of, out_of

SMOKING = pd.DataFrame({"Smoking": ["Current smoker", "Ex-smoker", "Never smoked"], "Cases": [112, 61, 45], "Person-years": [41870, 54310, 98200]})
DEATHS = pd.DataFrame({"Region": ["North", "South", "East"] * 2, "Year": [2021] * 3 + [2022] * 3, "Deaths": [900, 120, 60, 910, 118, 63], "Population": [900000, 60000, 58000, 905000, 61000, 57000]})
PAGES = pd.DataFrame({"Version": ["A", "B"], "Visitors": [10234, 10190], "Conversions": [512, 587]})


def names(s):
    return {(v.get("label") or v["name"]): v["name"] for v in s.meta["variables"]}


def first(s, goal, **slots):
    got = chooser.suggest_tried(s.files, s.meta, goal, slots)
    return got[0]["procedure"], got[0]["slots"]


def test_cases_for_the_time_at_risk(study):
    s = study(SMOKING)
    out = s.run("rates", events=["Cases"], base=["Person_years"], by=["Smoking"])
    rows = {r["group"]: r for r in out.table("Rates")["rows"]}
    assert rows["Current smoker"]["rate"] == pytest.approx(10000 * 112 / 41870) and rows["All of them"]["events"] == 218
    assert (rows["Never smoked"]["lo"], rows["Never smoked"]["hi"]) == pytest.approx((3.342496, 6.131725), abs=1e-6)       # poisson.test
    against = {r["group"]: r.get("ratio") for r in out.table("against Never smoked")["rows"]}           # not against the first in the file
    assert against["Never smoked"] == 1 and against["Current smoker"] == pytest.approx(5.837, abs=1e-3)
    assert out.plain()[0].startswith("Current smoker had the highest rate of Cases, 26.7 per 10,000 person-years")


def test_the_rows_of_a_group_are_added_up_and_the_most_is_not_the_highest(study):
    out = study(DEATHS).run("rates", events=["Deaths"], base=["Population"], by=["Region"])
    assert [r["events"] for r in out.table("Rates")["rows"]] == [123, 1810, 238, 2171]
    assert "North had the most in number (1,810)" in out.plain()[0] and "South had the highest rate" in out.plain()[0]
    assert not out.notices()


def test_a_share_of_things_that_count_once_is_a_percentage(study):
    out = study(PAGES).run("rates", events=["Conversions"], base=["Visitors"], by=["Version"])
    assert "B had the higher rate of Conversions, 5.8% against 5.0% in A" in out.plain()[0]
    assert out.table("Do the rates differ?")["rows"][0]["p"] == pytest.approx(0.01693427, abs=1e-7)                       # fisher.test
    assert (out.table("Rates")["rows"][0]["lo"], out.table("Rates")["rows"][0]["hi"]) == pytest.approx((4.597187, 5.442443), abs=1e-5)     # prop.test


def test_rows_far_apart_widen_the_intervals(study):
    uneven = DEATHS.assign(Deaths=[100, 120, 60, 1500, 20, 200])
    out = study(uneven).run("rates", events=["Deaths"], base=["Population"], by=["Region"])
    assert any("differ more than chance" in n for n in out.notices()) and out.table("Do the rates differ?")["rows"][0]["p"] > 0.05


def test_visits_for_the_years_people_have_lived(study):
    out = study(data("study"), known=KNOWN).run("rates", events=["visits"], base=["age"], by=["region"])
    d = data("study")[["visits", "age", "region"]].dropna()
    assert out.table("Rates")["rows"][-1]["rate"] == pytest.approx(100 * d["visits"].sum() / d["age"].sum())


def test_one_rate_for_everybody(study):
    out = study(DEATHS).run("rates", events=["Deaths"], base=["Population"])
    assert out.table("Rates")["rows"][0]["rate"] == pytest.approx(1000 * 2171 / 2041000) and len(out.charts()) == 1


@pytest.mark.parametrize("change, says", [({"Cases": [1.5, 2, 3]}, "whole numbers from 0 up"), ({"Person-years": [0, 54310, 98200]}, "0 or below"), ({"Cases": [0, 0, 0]}, "0 all the way down")])
def test_what_has_no_rate_is_refused(study, change, says):
    with pytest.raises(Problem, match=says):
        study(SMOKING.assign(**change)).run("rates", events=["Cases"], base=["Person_years"], by=["Smoking"])


def test_a_count_beside_what_it_is_out_of_is_offered_as_a_rate(study):
    s = study(SMOKING)
    want = {"events": ["Cases"], "base": ["Person_years"], "by": ["Smoking"]}
    assert first(s, "groups", outcome=["Cases"], groups=["Smoking"]) == ("rates", want)
    assert first(s, "describe", vars=["Cases", "Person_years"], by=["Smoking"]) == ("rates", want)
    assert first(s, "relate", vars=["Smoking", "Cases"]) == ("rates", want)
    assert chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Cases"], "groups": ["Smoking"]}) == []
    assert first(study(PAGES), "groups", outcome=["Conversions"], groups=["Version"])[0] == "rates"


def test_what_is_no_count_is_not(study):
    s = study(DEATHS.assign(Income=[21000.5, 30000.5, 25000.5, 22000.5, 31000.5, 26000.5]))
    assert first(s, "groups", outcome=["Income"], groups=["Region"])[0] != "rates"
    assert first(study(DEATHS.drop(columns="Population")), "groups", outcome=["Deaths"], groups=["Region"])[0] != "rates"
    assert out_of("Person-years") and out_of("Population") and out_of("live births") and out_of("Bed days") and not out_of("Base") and not out_of("Age")
    assert counts_of("Deaths") and not any(counts_of(x) for x in ("Mean score", "Visit", "Row number", "GDP", "Population"))
