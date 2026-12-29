# SPDX-License-Identifier: Apache-2.0
"""Prices with the sign after the figure, changes above and below nought,
and what a tree surveyor, a sailor, a vet and a wine list write."""
from __future__ import annotations

import re

import pandas as pd
import pytest
from conftest import Study

from tally_engine import amounts, datasets, quality, textfiles
from tally_engine.ratings import in_order
from tally_engine.results import as_said


def read(tmp_path, columns: dict, name: str = "file.csv"):
    path = tmp_path / name
    pd.DataFrame(columns).to_csv(path, index=False, encoding="utf-8")
    return datasets.read_upload(str(path), name)


@pytest.mark.parametrize("typed, made, sign", [
    (["2944.57 €", "7.12 €"], [2944.57, 7.12], "€"),
    (["2,944.57 €", "7.12 €"], [2944.57, 7.12], "€"),
    (["2.944,57 €", "7,12 €"], [2944.57, 7.12], "€"),
    (["€2.944,57", "€7,12"], [2944.57, 7.12], "€"),
    (["1.234,56 EUR", "99,00 EUR"], [1234.56, 99], "€"),
    (["5.500 €", "950,50 €"], [5500, 950.5], "€"),                       # the second says how the first is to be read
    (["7.12£", "£3", "0"], [7.12, 3, 0], "£"),
    (["-12,50 €", "(3,00 €)", "4 €"], [-12.5, -3, 4], "€"),
    (["1 234,50 kr", "12 kr.", "-90,00 kr"], [1234.5, 12, -90], "kr"),
    (["1\u00a0234,50 zł", "12,00 zł"], [1234.5, 12], "zł"),
    (["CHF 1'234.50", "CHF 90.00"], [1234.5, 90], "CHF"),
    (["R$ 1.234,50", "R$ 90,00"], [1234.5, 90], "R$"),
    (["₩2,945", "₩900"], [2945, 900], "₩"),
    (["1 730 Ft", "900 Ft"], [1730, 900], "Ft"),
    (["R 2 944.50", "R 12.00"], [2944.5, 12], "R"),
])
def test_an_amount_with_its_sign_on_either_side(tmp_path, typed, made, sign):
    df, known, details = read(tmp_path, {"Item": [f"Item {i}" for i in range(len(typed))], "Price": typed})
    assert df["Price"].tolist() == made and known["Price"]["label"] == f"Price ({sign})"
    said = " ".join(details["notes"])
    assert sign in said and ("decimal point" in said) == bool(re.search(r",\d\d(?!\d)", " ".join(typed)))
    assert "semicolons" not in said


@pytest.mark.parametrize("heading, typed", [
    ("Price", ["5.500 €", "6.250 €", "7.125 €"]),                        # five and a half, or five thousand five hundred
    ("Price", ["1,459 €", "1,502 €"]),                                   # what a litre of petrol costs
    ("Price", ["1,50 €", "1.50 €"]), ("Price", ["1,50 €", "1.50 £"]),
    ("Room", ["R2", "R3", "R14"]), ("Height", ["5 Ft", "6 Ft"]), ("Code", ["ABC 12", "ABC 13"]), ("Phone", ["020 7946 0958 €", "020 7946 0959 €"]),
])
def test_what_is_no_sure_amount_is_left(heading, typed):
    assert textfiles._money_as_said(pd.Series(typed), heading) is None


def test_other_currencies_are_said_with_their_figures():
    for label, said in (("Price (₹)", "₹2,944.57"), ("Price (R$)", "R$2,944.57"), ("Price (kr)", "2,944.57\u00a0kr"), ("Price (CHF)", "2,944.57\u00a0CHF")):
        name, fig = as_said(label)
        assert (name, fig(2944.57)) == ("Price", said)


def test_a_change_typed_with_its_plus_has_no_codes_for_no_answer(files, tmp_path):
    change = ["-2", "-1", "0", "+1", "+2", "+3", "+4"] * 12
    for typed, found in ((change, []), ([c.lstrip("+") for c in change], ["no_answer_codes"])):
        df, known, details = read(tmp_path, {"Case": [f"C{i}" for i in range(84)], "Score": typed})
        meta = files.adopt("change.csv", df, known, {"kind": "upload", **details})
        score = next(v for v in meta["variables"] if v["name"] == "Score")
        assert bool(score.get("signed")) == (not found)
        assert [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "no_answer_codes"] == found
    df, known, details = read(tmp_path, {"Case": [f"C{i}" for i in range(84)], "GROC": [c.lstrip("+") for c in change]})
    meta = files.adopt("groc.csv", df, known, {"kind": "upload", **details})
    assert not [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "no_answer_codes"], "a rating of change"


def test_a_meters_dial_is_a_number_and_a_code_is_not(tmp_path):
    dial = [f"{41203 + 300 * i:06}" for i in range(20)]
    df, _, _ = read(tmp_path, {"Reading": dial, "Meter no": dial, "Student": dial})
    assert df["Reading"].tolist()[:2] == [41203, 41503] and df["Student"].iloc[0] == "041203" and df["Meter no"].iloc[0] == "041203"


def test_high_water_is_a_time_of_day_in_its_zone(tmp_path):
    df, _, details = read(tmp_path, {"HW": ["0715 BST", "1942 BST", "0803 BST"], "Mixed": ["0715 BST", "1942 GMT", "0803 BST"]})
    assert df["HW"].tolist() == ["07:15", "19:42", "08:03"] and df["Mixed"].iloc[0] == "0715 BST"


def test_nought_days_half_stars_and_a_score_worked_out():
    days, unit = amounts.read(["Same day", "1 day", "2 days", "5 days", "12 days", "next day"], "Days to complete")
    assert unit == "days" and [days[a] for a in ("Same day", "1 day", "next day", "12 days")] == [0, 1, 1, 12]
    stars, _ = amounts.read(["★★", "★★★", "★★★½", "★★★★★"], "Stars")
    assert [stars[a] for a in ("★★", "★★★½")] == [2, 3.5]
    assert amounts.read(["★★★½☆", "★★☆☆☆", "★★★★☆"], "Stars") == ({"★★★½☆": 3.5, "★★☆☆☆": 2, "★★★★☆": 4}, "out of 5")
    score, _ = amounts.read(["3x4=12", "1x2=2", "5 x 5 = 25", "2x4=8"], "Score")
    assert score == {"3x4=12": 12, "1x2=2": 2, "5 x 5 = 25": 25, "2x4=8": 8}


@pytest.mark.parametrize("low_to_high", [
    ["Y", "SM", "EM", "M", "OM", "V"], ["Averse", "Minimal", "Cautious", "Open", "Hungry"], ["↓", "→", "↑"], ["Calm", "Slight", "Moderate", "Rough"], ["Fog", "Poor", "Mod", "Good"],
    ["P1 Emergency", "P2 Urgent", "P3 Routine", "P4 Planned"], ["<2s", "2s", ">2s"], ["Calm", "F2", "F4", "F4-5", "F5"], ["WC", "Frame", "Stick", "Independent"],
    ["Light", "Medium", "Medium-full", "Full"], ["Dry", "Off-dry", "Medium", "Sweet"], ["AM", "PM", "Eve"],
])
def test_the_order_of_what_people_write(low_to_high):
    order = in_order(sorted(low_to_high))
    assert order and list(order.steps) == low_to_high


def test_yes_said_loudly_is_yes():
    assert datasets.best_spelling({"yes": 9, "Yes!": 2, "no": 5, "Wow!": 1}) == datasets.best_spelling({"yes": 2, "Yes!": 9, "no": 5, "Wow!": 1}) == {"yes": "yes", "Yes!": "yes", "no": "no", "Wow!": "Wow!"}


def test_points_and_sales_are_many(files):
    assert amounts.named("Points", "pts") == "Points" and amounts.named("Score", "pts") == "Score (pts)"
    told = Study(files, pd.DataFrame({"Points": range(1, 31), "Price": [2.0 * x + x % 3 for x in range(30)], "Status": [x + x % 2 for x in range(30)]}))
    assert told.run("correlations", vars=["Price", "Points"]).plain()[0].startswith("Cases with a higher Price tended to have higher Points: ")
    assert told.run("correlations", vars=["Points", "Status"]).plain()[0].startswith("Cases with higher Points tended to have a higher Status: ")
