# SPDX-License-Identifier: Apache-2.0
"""Lists that people keep for themselves: a bank statement, the votes in each
ward, parking fines and who was off."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser
from tally_engine.datasets import guess_measure
from tally_engine.textfiles import amounts_to_add


@pytest.mark.parametrize("said, adds", [("Money out", True), ("Debit", True), ("Credit (£)", True), ("Withdrawals", True), ("Credit score", False), ("Credit limit", False), ("Balance", False), ("Debit card holder", False)])
def test_what_a_statement_adds_up(said, adds):
    assert amounts_to_add(said) is adds


def test_a_statement_is_added_up_by_what_it_went_on(files):
    s = Study(files, pd.DataFrame({"Date": pd.date_range("2026-01-01", periods=60), "Description": ["Food", "Petrol", "Rent"] * 20, "Money out": [i * 1.5 + 4 for i in range(60)]}))
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Money_out"], "by": ["Description"]})[0]
    assert first["procedure"] == "means" and "adds up to" in first["why"]


@pytest.mark.parametrize("values, said, measure", [
    ([50, 70], "Amount due", "scale"), ([2100], "Money in", "scale"), ([1, 2], "Amount", "nominal"), ([0, 50], "Fee code", "nominal"), ([10, 11], "Cost", "nominal"), ([50, 70], "Group", "nominal")])
def test_two_fines_are_amounts_and_two_codes_are_not(values, said, measure):
    assert guess_measure(pd.Series(values * 20, dtype=float), "number", 0, None, said) == measure


def wards() -> pd.DataFrame:
    return pd.DataFrame([{"Ward": f"Ward {w}", "Party": p, "Votes": 300 + 97 * i + 211 * j, "Elected": "Yes" if j == 3 else "No"} for i, w in enumerate("ABCDEF") for j, p in enumerate(["Red", "Blue", "Green", "Gold"])])


def test_votes_are_added_up_and_not_counted_by_themselves(files):
    s = Study(files, wards())
    kinds = lambda goal, slots: [c["kind"] for c in chooser.cautions(files, s.meta, goal, slots)]
    assert "counted_up" not in kinds("describe", {"vars": ["Votes"], "by": ["Party"]})
    assert "counted_up" not in kinds("groups", {"outcome": ["Votes"], "groups": ["Party"]})
    assert "counted_up" in kinds("groups", {"outcome": ["Elected"], "groups": ["Party"]}), "and of anything else, each row stands for so many"


@pytest.mark.parametrize("left, said", [(0, "There were none "), (1, "There was 1 "), (3, "There were 3 ")])
def test_how_many_were_off_at_the_end(files, left, said):
    first = pd.date_range("2026-01-05", periods=40, freq="7D")
    last = [d + pd.Timedelta(days=2) for d in first]
    last[40 - left:] = [pd.NaT] * left
    s = Study(files, pd.DataFrame({"First day": first, "Last day": last, "Reason": ["Cold", "Back"] * 20}))
    assert s.run("how_many_at_a_time", start="First_day", end="Last_day").plain()[0].startswith(said)
