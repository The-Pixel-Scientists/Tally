"""Answers with a word cut short: "v good", "Str. agree", "High St"."""
import pandas as pd
import pytest

from tally_engine import quality
from tally_engine.datasets import best_spelling
from tally_engine.ratings import in_order


@pytest.mark.parametrize("steps", [
    ("poor", "ok", "good", "v good"),
    ("Str disagree", "Disagree", "Neutral", "Agree", "Str agree"),
    ("S. Disagree", "Disagree", "Neutral", "Agree", "S. Agree"),
    ("V. Dissat", "Dissat", "Neutral", "Sat", "V Sat"),
    ("v hard", "hard", "easy", "v easy"),
    ("Not at all", "Not really", "Somewhat", "Very much so"),
    ("No", "Yes, to some extent", "Yes, definitely"),
    ("No, not limited at all", "Yes, limited a little", "Yes, limited a lot"),
    ("sad", "happy", "v. happy"),
])
def test_they_are_in_order(steps):
    order = in_order(tuple(reversed(steps)))
    assert order.steps == steps and order.rating


def test_days_and_plain_yes_and_no_are_no_ratings():
    assert not in_order(("Mon", "Tue", "Sat", "Sun")).rating
    assert in_order(("Yes", "No")) is None and in_order(("Yes", "Yes, definitely")) is None


@pytest.mark.parametrize("cases, kept", [
    ({"High St": 5, "High Street": 2, "Mill Rd": 1}, {"High St": "High Street", "High Street": "High Street", "Mill Rd": "Mill Rd"}),
    ({"V good": 5, "Very good": 2, "Good": 3}, {"V good": "Very good", "Very good": "Very good", "Good": "Good"}),
    ({"N": 5, "North": 2, "S": 4, "South": 1}, {"N": "North", "North": "North", "S": "South", "South": "South"}),
    ({"N": 5, "No": 2, "Y": 4, "Yes": 1}, {"N": "No", "No": "No", "Y": "Yes", "Yes": "Yes"}),
    ({"St Mary's": 5, "High Street": 2}, {"St Mary's": "St Mary's", "High Street": "High Street"}),
    ({"Min": 5, "Max": 2}, {"Min": "Min", "Max": "Max"}),
])
def test_they_are_the_whole_word_only_beside_it(cases, kept):
    assert best_spelling(cases) == kept


def test_a_mark_that_was_never_given_is_a_gap():
    df = pd.DataFrame({"Mark": ["12", "15", "late", "9", "EX", "18", "7", "absent", "14", "11", "16", "10"] * 3})
    meta = {"variables": [{"name": "Mark", "type": "text", "measure": "nominal", "label": "", "values": {}, "missing": []}]}
    assert any("numbers" in f["title"].lower() for f in quality.check(meta, df)["findings"])


def test_plant_cover_runs_from_a_trace_up():
    assert in_order(("25", "+", "5", "<1", "10")).steps == ("+", "<1", "5", "10", "25")
    assert in_order(("3", "r", "+", "1", "2")).steps == ("r", "+", "1", "2", "3") and in_order(("+", "x", "1")) is None
