# SPDX-License-Identifier: Apache-2.0
"""A café's workbook, typed by the people who opened up: none, lots, twice and sam."""
from __future__ import annotations

import pandas as pd
import pytest

from tally_engine import datasets, quality, transforms


def fixed(files, name, said):
    meta = files.adopt("cafe.csv", pd.DataFrame({"Case": [f"c{i}" for i in range(len(said))], name: said}), {}, {"kind": "upload"}, dates=True)
    v = meta["variables"][1]
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f.get("fix") and f["fix"]["op"] == "as_numbers"]
    if not found:
        return None, "", v
    made = transforms.apply(files, meta["id"], "as_numbers", found[0]["fix"]["args"])["meta"]
    return files.read_frame(made)[v["name"]], found[0]["detail"] + " " + found[0]["vars"][0]["note"], v


@pytest.mark.parametrize("name, said, read", [
    ("Cakes left", ["0", "1", "none", "lots", "4", "6"], [0, 1, 0, None, 4, 6]),
    ("Children", ["1", "2", "none", "several", "3", "1"], [1, 2, 0, None, 3, 1]),
    ("Eggs", ["12", "7", "none", "loads", "didn't check", "9", "8", "11", "10", "14"], [12, 7, 0, None, None, 9, 8, 11, 10, 14]),
    ("Mugs broken", ["0", "1", "none", "3", "2", "1"], [0, 1, 0, 3, 2, 1]),
    ("Marks", ["1", "2", "none", "7", "3", "5"], [1, 2, None, 7, 3, 5]),                 # may be no answer
])
def test_none_is_nought_where_the_rest_say_how_much(files, name, said, read):
    got, words, _ = fixed(files, name, said * 6)
    assert [None if pd.isna(x) else x for x in got[: len(said)]] == read
    much = [w for w in ("lots", "several", "loads") if w in said]
    assert ("an average would come out too low" in words) is bool(much) and all(f"“{w}”" in words for w in much)


def test_a_few_words_and_fewer_numbers_stay_words(files):
    assert fixed(files, "Birds", ["some", "many", "few", "1", "2"] * 6)[0] is None, "groups, with a number or two among them"


@pytest.mark.parametrize("name", ["Times visited", "How often do you come?"])
def test_never_once_and_twice_are_numbers_of_times(files, name):
    said = ["1", "2", "3", "4", "5", "never", "once", "twice", "3", "4"]
    assert fixed(files, name, said * 4)[0][:10].tolist() == [1, 2, 3, 4, 5, 0, 1, 2, 3, 4]


@pytest.mark.parametrize("cases, kept", [
    ({"sam": 30, "Sam": 9, "SAM": 2, "Priya": 40, "Jo": 50}, "Sam"), ({"rain": 30, "Rain": 9, "sunny": 40, "cloudy": 50}, "rain"),
    ({"yes": 30, "Yes": 9, "No": 40}, "yes"), ({"NHS": 30, "nhs": 9, "Private": 40, "Charity": 50}, "NHS"), ({"USA": 9, "usa": 30, "France": 4, "Spain": 5}, "USA"),
])
def test_a_name_keeps_its_capital_beside_the_rest(cases, kept):
    best = datasets.best_spelling(cases)
    assert {best[a] for a in cases if a.casefold() == kept.casefold()} == {kept}


def test_months_with_a_unit_after_them_still_become_rows(files):
    months = [f"{m} 2025 (£)" for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun")]
    df = pd.DataFrame({"Category": ["Food", "Energy", "Petrol"], **{m: [400.0 + i, 140.0 + i, 95.0 + i] for i, m in enumerate(months)}})
    meta = files.adopt("budget.csv", df, {}, {"kind": "upload"}, dates=True)
    (found,) = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"] == "A column for each month"]
    assert "Jan 2025 to Jun 2025 are 6 columns" in found["detail"]
    made = files.read_meta(transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["new_file"]["id"])
    read, value = files.read_frame(made), made["variables"][-1]
    assert len(read) == 18 and value["label"] == "Value (£)" and read[value["name"]].tolist()[:2] == [140, 141]
    when = read["Month"]                    # each category in turn, by the alphabet
    assert when.tolist()[:6] == [1, 2, 3, 4, 5, 6]


def test_stars_typed_as_asterisks_are_numbers(files):
    said = ["*****", "***", "****", "**", "*****"]
    assert fixed(files, "Rating", said * 4)[0][:5].tolist() == [5, 3, 4, 2, 5]
    assert fixed(files, "Sig", ["***", "*", "**", "*"] * 4)[0] is None, "how small a p value is"
