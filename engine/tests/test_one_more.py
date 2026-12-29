"""A predictor and its unit in an everyday sentence, what the drivers of an
outcome are in plain words, and which of two numbers goes with the other."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser
from tally_engine.procedures import run
from tally_engine.results import one_more


@pytest.mark.parametrize("label, spread, said", [
    ("Floor area (sq m)", 30, ("Floor area", 1, "each sq m more")), ("Wait (minutes)", 12, ("Wait", 1, "each minute more")), ("Wait (mins)", 12, ("Wait", 1, "each minute more")),
    ("Speed (m/s)", 3, ("Speed", 1, "each m/s more")), ("Income (£)", 15000, ("Income", 10000, "each £10,000 more")), ("Fare (£)", 4, ("Fare", 1, "each £1 more")),
    ("Dose (mg)", 0.03, ("Dose", 0.01, "each 0.01\u00a0mg more")), ("High (°C)", 5, ("High", 1, "each 1°C more")), ("Turnout (%)", 9, ("Turnout (%)", 1, "each one more of it")),
    ("Bedrooms", 1, ("Bedrooms", 1, "each one more of it")), ("How long did you wait? (minutes)", 9, ("How long did you wait? (minutes)", 1, "each one more of it")),
])
def test_one_more_of_a_predictor_is_said_with_its_unit(label, spread, said):
    name, step, more = one_more(label, np.random.default_rng(1).normal(0, spread, 400))
    assert (name, more) == (said[0], said[2]) and step == pytest.approx(said[1])


@pytest.fixture()
def homes(files):
    r = np.random.default_rng(4)
    n = 300
    area, beds, near = r.normal(90, 25, n).round(), r.integers(1, 6, n), r.gamma(2, .6, n).round(1)
    df = pd.DataFrame({"price": (40000 + 1200 * area - 3000 * near + r.normal(0, 15000, n)).round(), "area": area, "beds": beds, "near": near})
    return files.adopt("homes", df, {"price": {"label": "Price paid (£)"}, "area": {"label": "Floor area (sq m)"}, "beds": {"label": "Bedrooms"}, "near": {"label": "To the station (miles)"}}, {"kind": "upload"})


def said(id, files, meta, options=None, **slots):
    return " ".join(b["text"] for b in run(id, {"slots": slots, "options": options or {}}, files, meta)["blocks"] if b.get("plain"))


def test_the_drivers_are_told_in_plain_words(files, homes):
    told = said("key_drivers", files, homes, dependent=["price"], covariates=["area", "beds", "near"])
    assert told.startswith("Floor area goes furthest to explain Price paid, with ") and "of what these 3 tell between them. Together, they account for " in told, told


def test_a_model_says_what_one_more_square_metre_goes_with(files, homes):
    told = said("regression_linear", files, homes, dependent=["price"], covariates=["area", "beds", "near"])
    assert "The clearest link is with Floor area: each sq m more goes with Price paid £1," in told and "of it" not in told, told
    alone = said("regression_linear", files, homes, dependent=["price"], covariates=["area"])
    assert "Each sq m more of Floor area goes with Price paid £1," in alone, alone


@pytest.mark.parametrize("chosen", [["price", "area"], ["area", "price"]])
def test_the_price_goes_with_the_floor_area_whichever_was_chosen_first(files, homes, chosen):
    line = next(s for s in chooser.suggest_tried(files, homes, "relate", {"vars": chosen}) if s["procedure"] == "regression_linear")
    assert line["slots"]["dependent"] == ["price"] and line["slots"]["covariates"] == ["area"]
    assert "how much Price paid (£) changes for each unit of Floor area (sq m)" in line["why"]


def test_the_chart_of_a_model_says_the_largest_difference_in_its_units(files, homes):
    r = run("regression_linear", {"slots": {"dependent": ["price"], "covariates": ["area", "beds", "near"]}, "options": {}}, files, homes)
    first = next(b["chart"] for b in r["blocks"] if b.get("chart"))
    assert first["headline"].startswith("The largest difference in Price paid was with ") and "\u00a0sq m more of Floor area: £" in first["headline"], first["headline"]


@pytest.mark.parametrize("close, told", [(0.99, True), (0.5, False)])
def test_two_measures_that_say_the_same_are_named(files, close, told):
    r = np.random.default_rng(8)
    a = r.normal(0, 1, 300)
    df = pd.DataFrame({"a": a * 20 + 90, "b": (close * a + (1 - close ** 2) ** .5 * r.normal(0, 1, 300)) * 2 + 8, "c": r.normal(5, 1, 300)})
    df["y"] = df["a"] + df["c"] + r.normal(0, 10, 300)
    meta = files.adopt("pair", df, {"a": {"label": "Floor area (sq m)"}, "b": {"label": "Rooms"}}, {"kind": "upload"})
    blocks = run("regression_linear", {"slots": {"dependent": ["y"], "covariates": ["a", "b", "c"]}, "options": {}}, files, meta)["blocks"]
    notes = [b["text"] for b in blocks if "go closely together" in b.get("text", "")]
    assert bool(notes) == told
    if told:
        assert notes[0].startswith("Floor area and Rooms go closely together (a correlation of 0.99), so this cannot tell well how much is down to each.")


def test_a_line_over_time_is_told_with_its_unit(files):
    df = pd.DataFrame({"when": pd.date_range("2026-01-01", periods=10, freq="MS").strftime("%Y-%m-%d"), "price": np.linspace(150000, 180000, 10)})
    meta = files.adopt("prices", df, {"price": {"label": "Price paid (£)"}}, {"kind": "upload"}, dates=True)
    told = said("chart", files, meta, {"kind": "line", "figure": "mean"}, show=["price"], along=["when"])
    assert "Price paid rose from £150,000" in told, told


def test_one_measure_that_goes_with_the_groups_has_no_other_to_be_named_with(files):
    r = np.random.default_rng(6)
    kind = np.repeat(["a", "b", "c"], 40)
    x = np.select([kind == "a", kind == "b"], [0.0, 50.0], 100.0) + r.normal(0, 3, 120)
    meta = files.adopt("apart", pd.DataFrame({"y": x + r.normal(0, 5, 120), "x": x, "kind": kind}), {}, {"kind": "upload"})
    blocks = run("regression_linear", {"slots": {"dependent": ["y"], "covariates": ["x"], "factors": ["kind"]}, "options": {}}, files, meta)["blocks"]
    assert not any("go closely together" in b.get("text", "") for b in blocks)
