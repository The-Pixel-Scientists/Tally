"""A predictor in units far larger than any case, and places, of which the first is the best."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser
from tally_engine.procedures import run

RNG = np.random.default_rng(75)
X = RNG.normal(0, 1, 300)


def seeds(files, size):
    chance = 1 / (1 + np.exp(-X))
    d = pd.DataFrame({"Weight": size * (5 + X), "Came up": np.where(RNG.random(300) < chance, "Yes", "No"), "Days": RNG.exponential(10, 300) * np.exp(-X / 2) + 1, "Seen": RNG.integers(0, 2, 300),
                      "Shoots": RNG.poisson(np.exp(.3 * X)), "Tray": [f"T{i % 60}" for i in range(300)], "Vigour": np.digitize(X + RNG.normal(0, 1, 300), [-1, 0, 1]) + 1})
    return files.adopt("seeds", d, {}, {"kind": "upload"})


@pytest.mark.parametrize("procedure, slots, options, key", [
    ("regression_logistic", {"dependent": ["Came_up"]}, {}, "exp"), ("regression_ordinal", {"dependent": ["Vigour"]}, {}, "exp"),
    ("mixed", {"dependent": ["Came_up"], "cluster": ["Tray"]}, {"family": "binomial"}, "exp"), ("gee", {"dependent": ["Shoots"], "cluster": ["Tray"]}, {"family": "poisson"}, "exp"),
    ("cox", {"time": ["Days"], "event": ["Seen"]}, {}, "exp"), ("regression_multinomial", {"dependent": ["Vigour"]}, {}, "exp")])
def test_a_seed_weighed_in_kilograms_is_told_by_a_step_there_is(files, procedure, slots, options, key):
    """The same seeds in kilograms and in tenths of a gram give the same answer, a step of each being the same."""
    said = {}
    for size in (1e-6, 1e-2):
        meta = seeds(files, size)
        out = run(procedure, {"slots": {**slots, "covariates": ["Weight"]}, "options": {**options, "chart": True}}, files, meta)
        said[size] = [b["text"] for b in out["blocks"] if b["type"] == "sentence"]
        table = next(b for b in out["blocks"] if b["type"] == "table" and "oefficients" in b["title"] or b["type"] == "table" and any(key in r for r in b["rows"]))
        assert not any("_log" in r for r in table["rows"])
        if size == 1e-6:
            assert all(r[key] is None for r in table["rows"] if r.get("term") == "Weight")
    assert any("0.0000001 more" in x or "0.000001 more" in x or "sooner" in x or "higher on Weight" in x for x in said[1e-6])


def test_a_link_down_in_tiny_units_is_no_hundred_per_cent(files):
    d = pd.DataFrame({"Weight": 1e-6 * (5 - X), "Up": np.where(RNG.random(300) < 1 / (1 + np.exp(-X)), "Yes", "No")})
    out = run("regression_logistic", {"slots": {"dependent": ["Up"], "covariates": ["Weight"]}, "options": {}}, files, files.adopt("d", d, {}, {"kind": "upload"}))
    plain = next(b["text"] for b in out["blocks"] if b.get("plain"))
    assert "lower odds" in plain and "100% lower" not in plain


@pytest.mark.parametrize("heading, words", [("Place", "is placed ahead"), ("Wait", "has the higher Wait")])
def test_first_is_best(files, heading, words):
    d = pd.DataFrame({heading: range(1, 41), "Class": ["Open"] * 14 + ["Novice", "Open"] * 6 + ["Novice"] * 14})
    meta = files.adopt("race", d, {}, {"kind": "upload"})
    best = chooser.suggest(meta, "groups", {"outcome": [heading], "groups": ["Class"]})
    pick = next(s for s in best if s["procedure"] == "mann_whitney")
    text = next(b["text"] for b in run("mann_whitney", {"slots": pick["slots"], "options": pick["options"]}, files, meta)["blocks"] if b.get("plain"))
    assert f"“Novice” {words} {'5%' if heading == 'Place' else '95%'}" in text


def test_three_classes_by_place(files):
    d = pd.DataFrame({"Place": range(1, 46), "Class": ["Open"] * 15 + ["Club"] * 15 + ["Novice"] * 15})
    meta = files.adopt("race", d, {}, {"kind": "upload"})
    pick = next(s for s in chooser.suggest(meta, "groups", {"outcome": ["Place"], "groups": ["Class"]}) if s["procedure"] == "kruskal_wallis")
    text = next(b["text"] for b in run("kruskal_wallis", {"slots": pick["slots"], "options": pick["options"]}, files, meta)["blocks"] if b.get("plain"))
    assert "“Open” tended to be placed best and “Novice” worst (median places 8" in text


def test_places_beside_a_number(files):
    d = pd.DataFrame({"Place": range(1, 41), "Minutes": np.arange(40) + RNG.normal(0, 3, 40), "Miles a week": 60 - np.arange(40) + RNG.normal(0, 3, 40)})
    meta = files.adopt("race", d, {}, {"kind": "upload"})
    for pair, words in ((["Miles_a_week", "Place"], "tended to be nearer the top by Place"), (["Place", "Minutes"], "Cases further down by Place tended to have a higher Minutes")):
        out = run("correlations", {"slots": {"vars": pair}, "options": {}}, files, meta)
        assert words in next(b["text"] for b in out["blocks"] if b.get("plain"))


def test_the_note_says_one_more_unit_is_past_them_all(files):
    out = run("regression_logistic", {"slots": {"dependent": ["Came_up"], "covariates": ["Weight"]}, "options": {}}, files, seeds(files, 1e-6))
    notes = next(str(b) for b in out["blocks"] if "Coefficients" in str(b.get("title")))
    assert "far more than any case differs by" in notes and "for less of it. Weight, " in notes
