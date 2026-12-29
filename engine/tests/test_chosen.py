# SPDX-License-Identifier: Apache-2.0
"""The cases in use, said in words, and that the words are of the same cases."""

import pytest

from conftest import data
from test_compare import KNOWN

from tally_engine import chosen

VARS = [
    {"name": "End_date", "label": "End date", "type": "date"}, {"name": "age", "label": "Age", "type": "number"}, {"name": "pay", "label": "Pay (£)", "type": "number"},
    {"name": "region", "label": "Region", "type": "number", "values": {"1": "North", "2": "South", "3": "East"}}, {"name": "status", "label": "", "type": "text"},
    {"name": "q1", "label": "How satisfied are you?", "type": "number", "values": {"4": "Fairly", "5": "Very"}}, {"name": "note", "label": "Comment", "type": "text"},
    {"name": "sample_", "label": "Random sample of 100 cases", "type": "number", "values": {"0": "Not selected", "1": "Selected"}},
    {"name": "filter_", "label": "age >= 18 (FILTER)", "type": "number", "values": {"0": "Not Selected", "1": "Selected"}},
]


@pytest.mark.parametrize("expr, words", [
    ('days_between("2026-12-29", End_date) >= 0 or missing(End_date)', "End date is 29 Dec 2026 or later, or missing"),
    ('days_between("2026-12-29", End_date) > 30', "End date is after 28 Jan 2027"),
    ('days_between(End_date, "2026-12-29") > 30', "End date is before 29 Nov 2026"),
    ('End_date < "2026-01-05"', "End date is before 5 Jan 2026"),
    ('End_date >= "2026-01-01" and End_date <= "2026-03-31"', "End date is from 1 Jan 2026 to 31 Mar 2026"),
    ("year(End_date) = 2026", "End date is in 2026"), ("month(End_date) <> 3", "End date is not in March"),
    ("age >= 18", "Age is 18 or more"), ("age < 18", "Age is under 18"), ("18 <= age", "Age is 18 or more"), ("age > -1.5", "Age is over -1.5"),
    ("age >= 18 and age <= 24", "Age is from 18 to 24"), ("18 <= age <= 24", "Age is from 18 to 24"), ("range(age, 18, 24)", "Age is from 18 to 24"),
    ("pay > 25000", "Pay (£) is over 25,000"), ("age = 1", "Age is 1"),
    ("region = 1", "Region is “North”"), ("any(region, 1, 3)", "Region is “North” or “East”"), ("region = 1 or region = 2 or region = 3", "Region is “North”, “South” or “East”"),
    ("region <> 1 and region <> 2", "Region is not “North” or “South”"), ("not any(region, 1, 2)", "Region is not “North” or “South”"), ("not (region = 1)", "Region is not “North”"),
    ('status != "Withdrawn"', "status is not “Withdrawn”"), ("not missing(age)", "Age is not missing"),
    ("q1 >= 4", "“How satisfied are you?” is “Fairly” (4) or more"),
    ('contains(note, "risk")', "Comment contains “risk”"), ('contains(note, "risk") or contains(note, "safe")', "Comment contains “risk” or “safe”"), ('not contains(note, "risk")', "Comment does not contain “risk”"),
    ("age >= 18 and region = 1", "Age is 18 or more, and Region is “North”"), ("region = 1 and age > 18", "Region is “North” and Age is over 18"),
    ("(region = 1 or region = 2) and age > 18 and not missing(pay)", "Age is over 18, Pay (£) is not missing, and Region is “North” or “South”"),
    ("any(region, 1, 2, 3) and age > 18 and not missing(pay)", "Region is “North”, “South” or “East”; Age is over 18; and Pay (£) is not missing"),
    ("region = 1 or age > 65", "Region is “North” or Age is over 65"),
    ("sample_ = 1", "Random sample of 100 cases"), ("filter_ = 1", "age >= 18"), ("sample_ = 0", "Random sample of 100 cases is “Not selected”"),
])
def test_a_condition_in_words(expr, words):
    assert chosen.in_words(expr, VARS) == words


@pytest.mark.parametrize("expr", [
    None, "", "age", "age +", "gone = 1", "age * 2 > 10", "(region = 1 or age > 65) and pay > 1", "(region = 1 and age > 65) or pay > 1", "not (18 <= age <= 24)", "age > pay", 'status > "B"',
    'End_date > "soon"', "End_date > 5", 'days_between("2026-12-29", End_date) >= 0.5', "rownum() < 5", "month(End_date) = 13", 'contains(note, "a") and contains(note, "b")', "True", "mean(age, pay) > 3",
    " or ".join(f'status = "{"x" * 40}{i}"' for i in range(20)),
])
def test_what_has_no_plain_words_is_left_as_it_is(expr):
    assert chosen.in_words(expr, VARS) is None


def test_a_result_and_the_file_say_it(study):
    study = study(data("study"), known=KNOWN)
    from tally_engine import transforms
    from tally_engine.results import context_words

    def chosen_by(expr):
        study.meta = transforms.apply(study.files, study.meta["id"], "select", {"expr": expr})["meta"]

    chosen_by("region = 1")
    r = study.run("frequencies", {}, vars=["gender"]).result
    assert r["context"]["filter"] == "region = 1" and r["context"]["filter_words"].startswith("Region")
    assert context_words(r["context"]) == f"cases selected: {r['context']['filter_words']}"
    chosen_by("region * 1 = 1")
    r = study.run("frequencies", {}, vars=["gender"]).result
    assert "filter_words" not in r["context"] and context_words(r["context"]) == "cases selected: region * 1 = 1"
