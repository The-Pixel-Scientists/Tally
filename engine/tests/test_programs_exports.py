"""What Google Trends, LimeSurvey, Kahoot and the WHO save: each read for what it is."""

import datetime as dt

import pandas as pd
import pytest
from conftest import Study

from tally_engine import quality, transforms
from tally_engine.quality import past_limits


def found(files, df, known=None):
    meta = files.adopt("a", df, known or {}, {"kind": "upload"}, dates=True)
    return meta, {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}


@pytest.mark.parametrize("typed, read", [
    (["<1", "0", "1", "2", "3"], {"<1": (0.5, True)}),
    (["<1", "1", "2"], {}),                                                          # three groups, as likely as not
    (["<5", "1", "2", "3", "4"], {}),                                                # past nothing: there are less than five beside it
    (["1", "2", "3", "4+"], {}),
    (["trace", "1", "2", "3"], {})])
def test_less_than_one_beside_a_few_whole_numbers(typed, read):
    assert past_limits(typed, "slow cooker: (United Kingdom)") == read


def test_an_age_under_one_is_a_group():
    assert past_limits(["<1", "1", "2", "3"], "Age") == {}


def test_who_never_sent_a_limesurvey_in(files):
    n = 40
    df = pd.DataFrame({"id. Response ID": range(1, n + 1), "submitdate. Date submitted": [None if i % 8 == 0 else dt.datetime(2026, 5, 1, 9) + dt.timedelta(hours=5 * i) for i in range(n)],
                       "lastpage. Last page": [1 if i % 8 == 0 else 4 for i in range(n)], "startlanguage. Start language": ["en"] * n, "G01Q01. What is your age group?": ["18-34", "35-54"] * 20})
    meta, all_of = found(files, df.set_axis(["id", "submitdate", "lastpage", "startlanguage", "G01Q01"], axis=1), {a: {"label": b} for a, b in zip(["id", "submitdate", "lastpage", "startlanguage", "G01Q01"], df.columns)})
    said = all_of["part_way"]
    assert said["fix"]["args"]["expr"] == "not missing(submitdate)"
    kept = transforms.apply(files, meta["id"], said["fix"]["op"], said["fix"]["args"])["meta"]
    assert "part_way" not in {f["id"] for f in quality.check(kept, files.read_frame(kept))["findings"]}


def test_the_time_a_question_took_is_no_quarter(files):
    df = pd.DataFrame({"Player": [f"p{i}" for i in range(20)], **{k: v for q in (1, 2, 3) for k, v in ((f"Q{q}", ["✔", "✘"] * 10), (f"Time Q{q} (s)", [2.5 + (i * q) % 17 for i in range(20)]))}})
    assert "over_time" not in found(files, df.copy())[1]
    assert "over_time" in found(files, df.drop(columns=["Q1", "Q2", "Q3"]).rename(columns=lambda c: c.replace("Time", "Sales").replace(" (s)", "")))[1]


def test_the_whos_own_figures_are_named_by_their_indicator(files):
    df = pd.DataFrame({"Indicator": ["Life expectancy at birth (years)"] * 12, "Location": [f"Country {i}" for i in range(12)], "FactValueNumeric": [70.5 + i for i in range(12)]})
    assert found(files, df)[1]["said_beside"]["fix"]["args"] == {"name": "FactValueNumeric", "label": "Life expectancy at birth (years)"}


@pytest.mark.parametrize("ends, plain", [("(kg)", "from 20.00 kg in"), ("(£)", "from £20.00 in"), (": (UK)", "from 20.00 in")])
def test_a_shared_ending_is_said_as_a_unit_only_where_it_is_one(files, ends, plain):
    df = pd.DataFrame({"Month": pd.date_range("2025-01-01", periods=10, freq="MS"), "a": [30.0 - i for i in range(10)], "b": [20.0 + i for i in range(10)]})
    out = Study(files, df, known={"a": {"label": f"Air fryer{ends if ends[0] == ':' else ' ' + ends}"}, "b": {"label": f"Slow cooker{ends if ends[0] == ':' else ' ' + ends}"}}).run("chart", show=["a", "b"], along=["Month"])
    assert [x["name"] for x in out.charts()[0]["series"]] == ["Air fryer", "Slow cooker"] and plain in out.plain()[0]
