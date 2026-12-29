# SPDX-License-Identifier: Apache-2.0
"""Headings typed into the first row of a file started empty, as in a spreadsheet."""

import datetime as dt

import pandas as pd
import pytest

from tally_engine import cells, quality, textfiles, transforms
from tally_engine.datasets import Problem


def typed(files, rows):
    meta = files.create("New file", cells.blank_file(), None, {"kind": "blank"})
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value:
                meta = transforms.apply(files, meta["id"], "cells", {"at": {"row": r, "column": c}, "value": value})["meta"]
    return meta


def found(files, meta):
    return [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "first_row_names"]


PLANTS = [["Plant", "Feed", "Height (cm)", "Measured on"], ["1", "A", "12.5", "03/05/2026"], ["2", "A", "13", "03/05/2026"], ["3", "B", "15.5", "14/05/2026"], ["4", "B", "", "15/05/2026"]]


def test_headings_in_the_first_row_become_the_names(files):
    meta = typed(files, PLANTS)
    (finding,) = found(files, meta)
    assert finding["level"] == "fix" and "“Plant”" in finding["detail"]
    done = transforms.apply(files, meta["id"], finding["fix"]["op"], finding["fix"]["args"])
    assert done["say"] == "The first row now names the 4 variables, and is no longer a case."
    kinds = {v["name"]: (v["type"], v["measure"]) for v in done["meta"]["variables"]}
    assert list(kinds) == ["Plant", "Feed", "Height_cm", "Measured_on"]
    assert [k[0] for k in kinds.values()] == ["number", "text", "number", "date"]
    assert done["meta"]["variables"][2]["label"] == "Height (cm)"
    frame = files.read_frame(done["meta"])
    assert frame["Height_cm"].tolist()[:3] == [12.5, 13, 15.5] and frame["Height_cm"].isna().tolist() == [False, False, False, True]
    assert not found(files, done["meta"])


def test_words_given_again_and_again_are_answers_and_what_is_over_them_a_heading(files):
    assert found(files, typed(files, [["Colour", "Drink"], ["Red", "Tea"], ["Blue", "Tea"], ["Red", "Coffee"], ["Red", "Coffee"], ["Blue", "Tea"]]))


@pytest.mark.parametrize("rows", [
    [["Ann", "12"], ["Bob", "9"], ["Cat", "15"], ["Dee", "11"]],                                                              # a case like the rest
    [["Red", "Tea"], ["Blue", "Tea"], ["Red", "Coffee"], ["Red", "Coffee"], ["Blue", "Tea"], ["Blue", "Tea"]],                # answers given again below
    [["A12", "x"], ["B07", "y"], ["C33", "z"], ["D01", "w"]],                                                                 # codes over codes
    [["Ann", "none"], ["Bob", "3 kg"], ["Cat", "4 kg"], ["Dee", "2 kg"]],                                                     # nothing given is no heading
    [["Height"], ["12"]],                                                                                                     # too soon to say
])
def test_a_first_case_is_left_a_case(files, rows):
    meta = typed(files, rows)
    assert not found(files, meta)
    with pytest.raises(Problem, match="does not look like headings"):
        transforms.apply(files, meta["id"], "first_row_names", {})


@pytest.mark.parametrize("days", [["3 May", "3 May", "4 May"], ["1st May", "2nd May", "21st May"], ["May 3", "May 4", "May 15"]])
def test_a_few_days_typed_with_no_year_are_dates(days):
    read, year = textfiles.days_of_no_year(pd.Series(days, name="Seen"), today=dt.date(2026, 12, 28))
    assert year == 2026 and read.iloc[0].month == 5 and read.iloc[0].day == int("".join(filter(str.isdigit, days[0])))


@pytest.mark.parametrize("months", [["Apr 23", "May 24", "Jun 25"], ["23-Apr", "24-Apr", "25-May"], ["3 May", "4 May", "about then"], ["3 May"] * 4])
def test_months_of_a_year_are_not_days(months):
    assert textfiles.days_of_no_year(pd.Series(months, name="Seen"), today=dt.date(2026, 12, 28)) is None


def test_a_total_typed_at_the_foot_is_no_case(files):
    meta = typed(files, [["Day", "Sold", "Takings"], ["Mon", "12", "£120.50"], ["Tue", "abt 15", "£98"], ["Wed", "", "closed"], ["Thu", "11", "£1,204"], ["Fri", "20", "£133.10"], ["Total", "58", "£1,555.60"]])
    meta = transforms.apply(files, meta["id"], "first_row_names", {})["meta"]
    findings = {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert findings["totals_typed"]["at"] == [5]
    assert "“abt 15” read as 15" in findings["typed_by_hand"]["vars"][0]["note"]
    meta = transforms.apply(files, meta["id"], findings["totals_typed"]["fix"]["op"], findings["totals_typed"]["fix"]["args"])["meta"]
    assert files.read_frame(meta)["Day"].tolist() == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    assert "totals_typed" not in {f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]}


def test_a_plain_list_has_no_total(files):
    meta = typed(files, [["Ann", "12"], ["Bob", "9"], ["Cat", "15"], ["Dee", "11"], ["Eve", "14"]])
    assert "totals_typed" not in {f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]}
