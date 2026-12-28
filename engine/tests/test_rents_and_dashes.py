"""Rent by the week beside rent by the month, and a dash that a total shows to be nothing."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import amounts, quality
from tally_engine.datasets import read_upload

RNG = np.random.default_rng(74)


def test_rent_by_the_week_is_told_by_the_month(files):
    meta = files.adopt("l", pd.DataFrame({"Rent": ["£650 pcm", "£150 pw", "£1,100 pcm", "£815 pcm", "£190 pw", "£640 pcm"] * 4}), {}, {"kind": "upload"})
    one = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "amounts_as_text")
    assert "pw”, read as" in one["vars"][0]["note"] and one["vars"][0]["note"].endswith("a month")
    read, unit = amounts._money(["£650 pcm", "£150 pw", "£1,100 pcm", "£12,000 pa"])
    assert unit == "a month" and read == {"£650 pcm": 650, "£150 pw": 650, "£1,100 pcm": 1100, "£12,000 pa": 1000}


@pytest.mark.parametrize("answers", [["£650 pcm", "£150 pw", "£700"], ["£12 an hour", "£24,000 pa", "£13 an hour"]])
def test_what_cannot_be_put_in_one_period_is_left(answers):
    assert amounts._money(answers) is None


def owed(tmp_path, total=sum, dash="-"):
    rows = ["Customer,Current,1-30 days,31-60 days,90+ days,Total"]
    for i in range(30):
        x = [round(float(a), 2) for a in RNG.uniform(5, 3000, 4) * (RNG.random(4) < .5)]
        x[0] = x[0] or 12.5
        rows.append(f"C{i}," + ",".join(f'"{a:,.2f}"' if a else dash for a in x) + f',"{total(x):,.2f}"')
    (tmp_path / "a.csv").write_text("\n".join(rows))
    return read_upload(str(tmp_path / "a.csv"), "a.csv")


def test_a_dash_is_nothing_where_the_total_says_so(tmp_path):
    df, known, details = owed(tmp_path)
    assert not df.isna().any(axis=None) and (df.iloc[:, 1:5].sum(axis=1) - df["Total"]).abs().max() < .01
    assert any("read as 0" in n and "“Total”" in n for n in details["notes"]) and not any("dashes" in k for k in known.values())


@pytest.mark.parametrize("how", [dict(total=lambda x: sum(x) + 40), dict(dash="")])
def test_a_gap_that_no_total_explains_stays_one(tmp_path, how):
    df, _, details = owed(tmp_path, **how)
    assert df.isna().any(axis=None) and not any("read as 0" in n for n in details.get("notes") or [])


def test_points_given_and_taken_away_are_an_amount_and_two_kinds_no_rating(files):
    d = pd.DataFrame({"Behaviour Points": RNG.choice([-3, -2, -1, 1, 2, 3], 80), "Mood": RNG.choice([-3, -2, -1, 1, 2, 3], 80), "Type": RNG.choice(["Positive", "Negative"], 80)})
    meta = files.adopt("b", d, {}, {"kind": "upload"})
    assert [v["measure"] for v in meta["variables"]] == ["scale", "ordinal", "nominal"]
    assert not any(f["id"] == "ratings_as_words" for f in quality.check(meta, files.read_frame(meta))["findings"])
    whole = ["Strongly disagree", "Disagree", "Agree", "Strongly agree"]
    meta = files.adopt("s", pd.DataFrame({"Q1": whole * 20, "Q2": whole[1:3] * 40}), {}, {"kind": "upload"})
    one = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "ratings_as_words")
    assert [v["name"] for v in one["vars"]] == ["Q1", "Q2"] and not any("_words" in v for v in one["vars"])
