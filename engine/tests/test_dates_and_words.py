"""Dates with a word where some of them would be: On loan beside the day a book came back."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, transforms
from tally_engine.datasets import Problem


def loans(word="On loan", other=None):
    back = [f"{d.day:02}/{d.month:02}/{d.year}" for d in pd.date_range("2025-01-09", periods=40, freq="3D")]
    back[3::5] = [word] * len(back[3::5])
    if other:
        back[7] = other
    return pd.DataFrame({"Member": [f"M{i % 9}" for i in range(40)], "Returned": back})


def finding(s, df):
    return next((f for f in quality.check(s.meta, df)["findings"] if f["id"] == "dates_as_text"), None)


def test_dates_are_read_and_the_word_is_kept_beside_them(study):
    df = loans(other="Lost")
    s = study(df)
    found = finding(s, df)
    assert found["vars"][0]["note"] == "“On loan” and “Lost” beside 31 dates"
    said = transforms.apply(s.files, s.meta["id"], found["fix"]["op"], found["fix"]["args"])["say"]
    out = s.files.read_frame(meta := s.files.read_meta(s.meta["id"]))
    assert next(v for v in meta["variables"] if v["name"] == "Returned")["type"] == "date" and "“On loan” or “Lost”" in said
    assert out["Returned"].iloc[0] == pd.Timestamp("2025-01-09") and out["Returned"].isna().sum() == 9
    assert out["Returned_or_not"].value_counts().to_dict() == {"Has a date": 31, "On loan": 8, "Lost": 1}
    assert not finding(s, out)


def test_no_answer_is_only_a_gap(study):
    df = loans(word="N/A")
    s = study(df)
    transforms.apply(s.files, s.meta["id"], "as_dates", {"vars": ["Returned"]})
    assert list(s.files.read_frame(s.files.read_meta(s.meta["id"])).columns) == ["Member", "Returned"]


def test_the_guide_offers_it_too(study):
    s = study(loans())
    one = next(c for c in chooser.cautions(s.files, s.meta, "describe", {"vars": ["Returned"]}) if c["kind"] == "dates_as_text")
    assert one["fix"] == {"op": "as_dates", "vars": ["Returned"]} and "“On loan”" in one["text"]


@pytest.mark.parametrize("col", [
    [f"Seen on 0{i % 9 + 1}/02/2025 by {w}" for i, w in enumerate("abcdefghij" * 4)],       # remarks
    ["Low", "High"] * 20,
    [f"{w} {i}" for i, w in enumerate(["May", "June"] * 20)],
])
def test_what_is_no_date_is_left_alone(study, col):
    df = pd.DataFrame({"Note": col, "x": np.arange(40.0)})
    s = study(df)
    assert not finding(s, df)
    with pytest.raises(Problem, match="does not hold dates"):
        transforms.apply(s.files, s.meta["id"], "as_dates", {"vars": ["Note"]})
