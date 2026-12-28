"""Speeds in Kbps and Mbps, what was before and after an arrow, a horse
race's own ways of telling distance, and groups in order."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import amounts, chooser, quality, transforms
from tally_engine.procedures import run
from tally_engine.ratings import grades


def test_speeds_are_all_in_the_commonest_unit():
    found, unit = amounts.as_written(["596 Kbps", "1.2 Mbps", "3.4 Mbps", "20 Mbps", "920 kbit/s"], "Upload")
    assert unit == "Mbps"
    assert found["20 Mbps"] == 20 and found["596 Kbps"] == pytest.approx(0.6) and found["920 kbit/s"] == pytest.approx(0.92)


def test_an_arrow_goes_from_what_was_to_what_is(files):
    battery = [f"{a}% → {a + 20 + a % 7}%" for a in range(10, 50)]
    meta = files.adopt("charging", pd.DataFrame({"Battery": battery}), {}, {"kind": "upload"}, dates=True)
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "two_readings")
    assert "before" in found["vars"][0]["note"]
    transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    df = files.read_frame(files.read_meta(meta["id"]))
    assert list(df["Battery_before"][:2]) == [10, 11] and list(df["Battery_after"][:2]) == [33, 35]


def test_an_arrow_between_unlike_things_is_left():
    assert amounts.two_readings(["5kg -> 7g", "4kg -> 4g", "1kg -> 2g"], "Weight") is None
    assert amounts.two_readings(["3 -> 5", "4 -> 4", "1 -> 2"], "Score")["3 -> 5"] == (3, 5)


def test_how_far_a_race_is_and_how_far_behind():
    found, unit = amounts.as_written(["2m", "2m4f", "1m7f", "2m 3½f", "6f", "2m 110y"], "Distance")
    assert unit == "furlongs"
    assert [found[a] for a in ("2m", "2m4f", "1m7f", "2m 3½f", "6f", "2m 110y")] == [16, 20, 15, 19.5, 6, 16.5]
    assert amounts.as_written(["2m", "3m", "4m", "1m"], "Distance")[1] != "furlongs"
    found, unit = amounts.as_written(["nk", "hd", "½", "1¼", "3½", "12"], "Btn")
    assert unit == "lengths" and found["nk"] == 0.3 and found["1¼"] == 1.25 and found["12"] == 12


def test_stones_and_pounds_with_a_dash_are_not_a_babys_weight():
    riders = [f"{st}-{lb}" for st in (9, 10, 11) for lb in (0, 3, 7, 12)]
    found, unit = amounts.as_written(riders, "Weight")
    assert unit == "pounds" and found["10-3"] == 143
    assert amounts.as_written([f"{lb}-{oz}" for lb in (6, 7, 8) for oz in (0, 3, 7, 12)], "Weight") is None


def test_the_going_runs_from_firm_to_heavy():
    assert grades(["Soft", "Good", "Heavy", "Good to Soft"], "Going").steps == ("Good", "Good to Soft", "Soft", "Heavy")
    assert grades(["Soft", "Good", "Heavy", "Firm"], "Mattress") is None


def test_litres_and_degrees_by_their_heading():
    assert amounts.as_written(["23 L", "23L", "19 L", "25 L"], "Volume") == ({"23 L": 23, "23L": 23, "19 L": 19, "25 L": 25}, "litres")
    assert amounts.as_written(["64C", "65C", "66C", "67C"], "Mash temp")[1] == "°C"
    assert amounts.as_written(["7C", "8C", "9C", "10C"], "Class") is None


def test_a_space_before_the_unit_is_no_other_answer(files):
    meta = files.adopt("brews", pd.DataFrame({"Volume": ["23 L", "23L", "19 L", "23 L", "5 gal"] * 8}), {}, {"kind": "upload"}, dates=True)
    fix = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "untidy_text")["fix"]
    transforms.apply(files, meta["id"], fix["op"], fix["args"])
    assert set(files.read_frame(files.read_meta(meta["id"]))["Volume"]) == {"23 L", "19 L", "5 gal"}


def test_groups_in_order_can_be_followed_up_and_down(files):
    rng = np.random.default_rng(3)
    often = rng.integers(1, 5, 200)
    d = pd.DataFrame({"often": often, "score": often + rng.normal(0, 3, 200)})
    known = {"often": {"measure": "ordinal", "values": {"1": "Never", "2": "Rarely", "3": "Often", "4": "Always"}}}
    meta = files.adopt("habits", d, known, {"kind": "upload"}, dates=True)
    told = chooser.suggest_tried(files, meta, "groups", {"outcome": ["score"], "groups": ["often"]})
    assert told[0]["procedure"] == "anova_oneway"
    steps = next(x for x in told if x["procedure"] == "correlations")
    assert "in order" in steps["why"]
    text = " ".join(b["text"] for b in run("correlations", {"slots": steps["slots"], "options": steps["options"]}, files, meta)["blocks"] if b["type"] == "sentence")
    assert "often" in text and "score" in text
