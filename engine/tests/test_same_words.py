# SPDX-License-Identifier: Apache-2.0
"""Answers that mean one thing and are spelt apart, and slips of the
keyboard (same_words.py)."""

import pandas as pd
import pytest

from conftest import Study
from tally_engine import quality
from tally_engine.datasets import best_spelling, one_answer
from tally_engine.same_words import slips
from tally_engine.transforms import apply


@pytest.mark.parametrize("answers, together", [
    (["Mon", "Monday", "Tues", "Tuesday", "Weds", "Wed", "Fri"], [{"Mon", "Monday"}, {"Tues", "Tuesday"}, {"Weds", "Wed"}]),
    (["Jan", "January", "Sept", "Sep", "May"], [{"Jan", "January"}, {"Sept", "Sep"}]),
    (["US", "USA", "United Kingdom", "UK", "England", "France"], [{"US", "USA"}, {"United Kingdom", "UK"}]),
    (["Daily", "Every day", "Once a week", "Weekly", "Never"], [{"Daily", "Every day"}, {"Once a week", "Weekly"}]),
    (["1-2 years", "1-2 yrs", "1 - 2 years", "3-5yrs", "3 to 5 years", "5+ years"], [{"1-2 years", "1-2 yrs", "1 - 2 years"}, {"3-5yrs", "3 to 5 years"}]),
    (["<£20k", "£20k-£30k", "£20k - £30k", "£30k+", ">£30k"], [{"£20k-£30k", "£20k - £30k"}]),
    (["White British", "White - British", "White: British", "Asian"], [{"White British", "White - British", "White: British"}]),
    (["TRUE", "FALSE", "1", "0"], [{"TRUE", "1"}, {"FALSE", "0"}]),
    (["Yes", "No", "1", "0", "Y"], [{"Yes", "1", "Y"}, {"No", "0"}]),
    (["Male", "Female", "Man", "Woman"], [{"Male", "Man"}, {"Female", "Woman"}]),
    (["High", "Med", "Medium", "Low"], [{"Med", "Medium"}]),
    (["Year 7", "Yr 7", "Y7", "7", "Year 8", "8", "Y9"], [{"Year 7", "Yr 7", "Y7", "7"}, {"Year 8", "8"}]),
    (["Stage 1", "Stage 2", "Stage II", "II", "3"], [{"Stage 2", "Stage II", "II"}]),
    (["Class A", "A", "Class B", "C"], [{"Class A", "A"}]),
    (["Y7", "W7", "7"], []), (["7", "8", "II"], []), (["Room 1", "Class 1"], []),
    (["1st", "First", "2nd", "Third"], [{"1st", "First"}]),
    (["1", "One", "2", "3+"], [{"1", "One"}]),
    (["AM", "Morning", "PM", "Afternoon"], [{"AM", "Morning"}, {"PM", "Afternoon"}]),
    (["Morning", "PM", "Afternoon", "Evening"], []),                    # where evenings have their own answer, PM may be one
    (["Castle", "Castle ward", "Abbey", "Abbey Ward", "North"], [{"Castle", "Castle ward"}, {"Abbey", "Abbey Ward"}]),
    (["Sales", "Sales team", "Sales department"], []),                  # which of the two is Sales?
    (["Self employed", "Self-employed", "Selfemployed", "Retired"], [{"Self employed", "Self-employed", "Selfemployed"}]),
    (["Phone", "Telephone", "Email", "E-mail"], [{"Phone", "Telephone"}, {"Email", "E-mail"}]),
    (["Tomato", "Tomatoes", "Runner beans", "Runner Bean", "Beans", "Strawberry", "Strawberries"], [{"Tomato", "Tomatoes"}, {"Runner beans", "Runner Bean"}, {"Strawberry", "Strawberries"}]),
    (["PAT", "PATS", "Glass", "Bus"], []), ([f"{a}{b}" for a in ("King", "Cole", "Wood", "Andrew") for b in ("", "s")] + [f"Place {chr(97 + i)}x" for i in range(26)], []),      # a long list of counties
    (["Dbl", "Double", "Twin", "Sgl", "Single"], [{"Dbl", "Double"}, {"Sgl", "Single"}]),
    (["NA-PA", "NA/PA", "CA-SA"], [{"NA-PA", "NA/PA"}]),
])
def test_what_means_one_thing_is_one_answer(answers, together):
    said = {}
    for a, k in one_answer(answers).items():
        said.setdefault(k, set()).add(a)
    assert sorted(map(sorted, (s for s in said.values() if len(s) > 1))) == sorted(map(sorted, together))


@pytest.mark.parametrize("answers", [
    ["Man", "Woman", "Boy", "Girl", "Male"],                    # a boy may be told from a man
    ["1", "0", "2"], ["Yes", "No"], ["1", "0"], ["True", "0"],
    ["Mon", "Tue", "Sat", "Sun"], ["March", "May", "Margaret"],
    ["1-2", "12", "1 2"], ["5+", "5"], ["A/B", "C/D"], ["10-20", "20-10"],
    ["US", "Them"], ["Great Britain", "UK"], ["1-2 years", "1-2 months"],
])
def test_what_may_be_meant_apart_is_left(answers):
    assert len(set(one_answer(answers).values())) == len(answers)


def test_slips_are_one_letter_from_an_answer_that_many_gave():
    cases = {"Leeds": 60, "York": 40, "Hull": 20, "Leds": 1, "Yrok": 1, "Leedss": 2, "Strongly agree": 30, "Stongly agree": 1}
    assert slips(cases) == {"Leds": "Leeds", "Yrok": "York", "Leedss": "Leeds", "Stongly agree": "Strongly agree"}


@pytest.mark.parametrize("cases", [
    {"likely": 40, "unlikely": 1}, {"Group A": 40, "Group B": 1}, {"Phase 1": 40, "Phase 2": 1}, {"Harlow": 40, "Harrow": 9},          # too many to be slips
    {"Hull": 40, "Hall": 1}, {"Harry": 40, "Barry": 1}, {"Burton": 40, "Barton": 40, "Bbrton": 1}, {"Leeds": 5, "Leds": 1},
    {"hypertension": 90, "hypotension": 1}, {"Stage II": 40, "Stage III": 1},
])
def test_what_is_no_slip(cases):
    assert slips(cases) == {}


def test_a_slip_of_two_that_could_be_meant_is_left():
    assert slips({"Marton": 40, "Merton": 40, "Mrton": 1}) == {}


def test_slips_are_asked_about_and_corrected(files):
    s = Study(files, pd.DataFrame({"Town": ["Leeds"] * 60 + ["leeds"] * 5 + ["York"] * 40 + ["Leds"]}))
    found = {f["id"]: f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"]}
    assert found["slips"]["level"] == "look" and found["slips"]["vars"][0]["note"] == "“Leds” (1) for “Leeds” (65)"
    done = apply(files, s.meta["id"], "tidy_text", found["untidy_text"]["fix"]["args"])
    assert files.read_frame(done["meta"])["Town"].value_counts().to_dict() == {"Leeds": 65, "York": 40, "Leds": 1}         # not without being asked
    done = apply(files, s.meta["id"], "tidy_text", found["slips"]["fix"]["args"])
    assert files.read_frame(done["meta"])["Town"].value_counts().to_dict() == {"Leeds": 66, "York": 40} and "“Leds” is now “Leeds”" in done["say"]
    assert not [f for f in quality.check(done["meta"], files.read_frame(done["meta"]))["findings"] if f["id"] in ("slips", "untidy_text")]


def test_a_numbered_kind_is_written_one_way_for_all_of_them():
    assert best_spelling({"Yr 7": 50, "Year 8": 3, "Y8": 9, "9b": 4, "YEAR 9": 1}) == {"Yr 7": "Year 7", "Year 8": "Year 8", "Y8": "Year 8", "9b": "Year 9B", "YEAR 9": "Year 9"}
    assert set(best_spelling({"One": 9, "1": 2, "2": 4, "Two": 6}).values()) == {"1", "2"}
    assert best_spelling({"Year 7": 3, "Year 8": 2}) == {"Year 7": "Year 7", "Year 8": "Year 8"}


def test_a_postcode_with_no_space_is_the_same_postcode():
    from tally_engine.datasets import best_spelling

    kept = best_spelling({"LS6 2AB": 9, "LS62AB": 2, "ls6 2ab": 1, "LS6 2AD": 3, "BD37QQ": 1})
    assert kept == {"LS6 2AB": "LS6 2AB", "LS62AB": "LS6 2AB", "ls6 2ab": "LS6 2AB", "LS6 2AD": "LS6 2AD", "BD37QQ": "BD37QQ"}
