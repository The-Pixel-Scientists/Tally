"""Readings with "<" in a column of its own, and what Prolific says of the people it found."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, transforms
from tally_engine.ratings import in_order


def found(files, df):
    meta = files.adopt("a", df.copy(), {}, {"kind": "upload"}, dates=True)
    return meta, {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}


def test_a_reading_below_the_limit_is_halved(files):
    r = np.random.default_rng(1)
    x = r.lognormal(-1, 1, 80).round(3) + 0.001
    df = pd.DataFrame({"qualifier": np.where(x < 0.15, "<", None), "result": np.where(x < 0.15, 0.15, x), "site": np.tile(["A", "B"], 40)})
    meta, said = found(files, df)
    one = said["at_the_limit"]
    assert [v["name"] for v in one["vars"]] == ["result", "qualifier"] and "mostly_missing" not in said and "constant" not in said
    now = transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])["meta"]
    got = files.read_frame(now)["result_below_halved"].to_numpy()
    assert np.allclose(got, np.where(x < 0.15, 0.075, x))
    assert "at_the_limit" not in {f["id"] for f in quality.check(now, files.read_frame(now))["findings"]}


@pytest.mark.parametrize("sign", ["yes", "<18", "n"])
def test_any_other_mark_is_left_alone(files, sign):
    assert "at_the_limit" not in found(files, pd.DataFrame({"flag": [sign, None] * 20, "result": np.r_[np.full(20, 0.1), np.arange(1, 21)]}))[1]


def test_who_gave_a_prolific_place_back(files):
    n = 60
    status = np.array(["APPROVED"] * 50 + ["RETURNED"] * 6 + ["TIMED-OUT"] * 4)
    took = np.arange(300, 300 + n).astype(float)
    df = pd.DataFrame({"Submission id": [f"s{i}" for i in range(n)], "Participant id": [f"p{i}" for i in range(n)], "Status": status, "Time taken": took, "Completion code": np.where(status == "APPROVED", "C1", "NOCODE"),
                       "Sex": np.where(status == "APPROVED", np.tile(["Male", "Female"], n // 2), "DATA_EXPIRED")})
    _, said = found(files, df)
    assert said["part_way"]["fix"]["args"]["expr"] == 'Status <> "RETURNED" and Status <> "TIMED-OUT"'
    assert said["no_answer_text"]["vars"][0]["name"] == "Sex"


@pytest.mark.parametrize("words", [("Well below average", "Below average", "Average", "Above average", "Well above average"), ("Much worse than average", "Worse than average", "About average", "Better than average"),
                                   ("Working towards", "Expected standard", "Higher standard")])
def test_above_and_below_average_are_in_order(words):
    assert in_order(tuple(sorted(words))).steps == words


def test_nitrate_and_ammonia_are_two_things(files):
    r = np.random.default_rng(4)
    what = np.tile(["Ammoniacal nitrogen", "Nitrate", "Phosphate"], 40)
    df = pd.DataFrame({"determinand": what, "result": (np.tile([0.05, 5, 0.08], 40) * r.lognormal(0, 0.7, 120)).round(4), "site": np.repeat(["Ilkley", "Leeds"], 60)})
    meta = files.adopt("a", df, {}, {"kind": "upload"})
    said = [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["result"], "groups": ["site"]}) if c["kind"] == "several_kinds"]
    assert said and said[0]["fills"] == {"allow": ["determinand"]}
