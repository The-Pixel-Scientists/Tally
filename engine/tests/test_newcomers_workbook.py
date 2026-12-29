# SPDX-License-Identifier: Apache-2.0
"""A café's workbook, typed by the people who opened up: none, lots, twice and sam."""
from __future__ import annotations

import openpyxl
import pandas as pd
import pytest

from tally_engine import datasets, quality, ratings, textfiles, transforms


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


def test_a_race_that_goes_by_its_name_has_a_length(files):
    said = ["5k", "10k", "8k", "Half", "Marathon", "half marathon"]
    assert fixed(files, "Distance", said * 4)[0][:6].tolist() == [5, 10, 8, 21.1, 42.2, 21.1]
    assert fixed(files, "Salary", ["25k", "30k", "42k", "31k", "half"] * 4)[0][:4].tolist() == [25000, 30000, 42000, 31000]


@pytest.mark.parametrize("faces", [["😫", "😐", "😀"], ["😢", "🙁", "😐", "🙂", "😀"], ["😡", "😐", "😍"]])
def test_faces_run_from_sad_to_glad(faces):
    assert list(ratings.in_order(tuple(reversed(faces))).steps) == faces


@pytest.mark.parametrize("title", [True, False])
def test_two_rows_of_headings_beside_a_region_merged_over_its_reps(files, tmp_path, title):
    """Q1 and Q2 over Units and Value, and North once beside six reps."""
    book = openpyxl.Workbook()
    ws = book.active
    if title:
        ws.append(["Sales report"])
        ws.merge_cells("A1:F1")
    ws.append(["Region", "Rep", "Q1", None, "Q2", None])
    ws.append([None, None, "Units", "Value", "Units", "Value"])
    for region in ("North", "South", "East"):
        top = ws.max_row + 1
        for i in range(6):
            ws.append([None if i else region, f"Rep {region[0]}{i + 1}", 10 + i, 125.5 + i, 20 + i, 250.5 + i])
        ws.merge_cells(start_row=top, end_row=top + 5, start_column=1, end_column=1)
        ws.append([f"{region} total", None, 75, 768, 135, 1518])
    book.save(tmp_path / "sales.xlsx")
    df, known, notes = datasets.read_upload(tmp_path / "sales.xlsx", "sales.xlsx")
    assert [known.get(c, {}).get("label") or c for c in df.columns] == ["Region", "Rep", "Q1: Units", "Q1: Value", "Q2: Units", "Q2: Value"]
    assert df["Region"].tolist() == ["North"] * 6 + ["South"] * 6 + ["East"] * 6 and df.iloc[7, 2:].astype(float).tolist() == [11, 126.5, 21, 251.5]


def test_a_first_case_with_no_region_is_no_second_row_of_headings():
    rows = [["Region", "Rep", "Q1", None], [None, "Ann", "12", "3"], ["North", "Bob", "14", "4"], [None, "Cat", "15", "5"]]
    assert textfiles.two_rows(rows) is None
    rows = [["Region", "Rep", "Q1", None], [None, None, "n/a", "n/a"], ["North", "Bob", "14", "4"], [None, "Cat", "15", "5"]]
    assert textfiles.two_rows(rows) is None


GRADES = [[f"Sur{i}", f"For{i}", "PP" if i % 2 else None, *(["WTS", "EXS", "GDS"][(i + j) % 3] for j in range(6))] for i in range(12)]
TERMS = ["Surname", "Forename", "PP", *["Aut", "Spr", "Sum"] * 2]


@pytest.mark.parametrize("above", [
    [["Class 6B Assessment Tracker", None, None, "Reading", None, None, "Maths", None, None]],
    [[None, None, None, "Reading", None, None, "Maths", None, None]],
    [["Class 6B Assessment Tracker"], [None, None, None, "Reading", None, None, "Maths", None, None]],
    [["Class 6B"], ["Updated by Mrs Lee"], [], [None, None, None, "Reading", None, None, "Maths", None, None]],
])
def test_grades_for_each_term_under_each_subject(tmp_path, above):
    """The answers are words, and the headings are told by Aut, Spr and Sum being under both."""
    book = openpyxl.Workbook()
    for row in [*above, TERMS, *GRADES]:
        book.active.append(row)
    book.save(tmp_path / "tracker.xlsx")
    df, known, _ = datasets.read_upload(tmp_path / "tracker.xlsx", "tracker.xlsx")
    assert [known.get(c, {}).get("label") or c for c in df.columns] == ["Surname", "Forename", "PP", "Reading: Aut", "Reading: Spr", "Reading: Sum", "Maths: Aut", "Maths: Spr", "Maths: Sum"]
    assert len(df) == 12 and df.iloc[0].tolist()[3:] == ["WTS", "EXS", "GDS", "WTS", "EXS", "GDS"]


def test_answers_that_say_the_same_twice_are_no_headings():
    rows = [["Name", None, "Before", None, "After", None], ["Ann", "x", "Yes", "No", "Yes", "No"], ["Bob", "y", "No", "Yes", "Yes", "No"], ["Cat", "z", "Yes", "No", "No", "Yes"], ["Di", "z", "Yes", "No", "No", "Yes"]]
    assert textfiles.two_rows(rows) is None


def test_no_tips_is_no_pounds_and_not_a_gap(files):
    """Typed in by hand: £3.50, £4, none."""
    tips = ["£3.50", "£4", "£2.75", "none", "£6"] * 4
    meta = files.adopt("Stall", pd.DataFrame({"Tips": tips}), {}, {"kind": "upload"}, dates=True)
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f.get("fix")]
    meta = transforms.apply(files, meta["id"], found[0]["fix"]["op"], found[0]["fix"]["args"])["meta"]
    assert files.read_frame(meta)["Tips"].tolist()[:5] == [3.5, 4, 2.75, 0, 6]
