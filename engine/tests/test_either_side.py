# SPDX-License-Identifier: Apache-2.0
"""How many were satisfied, which the commonest answer to a rating does not
say: 26% said Good, and 45% said Good or Excellent."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import ratings
from tally_engine.procedures import run

FIVE = ["Excellent", "Good", "Average", "Poor", "Terrible"]


@pytest.mark.parametrize("words, sides", [
    (FIVE, (["Good", "Excellent"], ["Poor", "Terrible"])),
    (FIVE[:4], (["Good", "Excellent"], ["Poor"])),                                  # nobody said Terrible
    ([*FIVE, "Don't know"], (["Good", "Excellent"], ["Poor", "Terrible"])),
    (["Very satisfied", "Satisfied", "Dissatisfied", "Very dissatisfied"], (["Satisfied", "Very satisfied"], ["Dissatisfied", "Very dissatisfied"])),
    (["Yes, definitely", "Yes, probably", "Probably not", "Definitely not", "Not sure"], (["Yes, probably", "Yes, definitely"], ["Probably not", "Definitely not"])),
    (["18-24", "25-34", "35-44", "45+"], None),
    (["Primary", "Secondary", "College", "Degree"], None),
    (["Agree", "Neither", "Disagree"], None),
    (["Red", "Green", "Blue", "White"], None),
])
def test_the_two_sides_of_the_middle(words, sides):
    assert ratings.either_side(words) == sides


def said(files, d, known=None, **options):
    s = Study(files, d, known=known)
    r = run("frequencies", {"slots": {"vars": [v["name"] for v in s.meta["variables"]]}, "options": options}, files, s.meta)
    return " ".join(b["text"] for b in r["blocks"] if b["type"] == "sentence")


def test_it_is_said_under_the_commonest_answer(files):
    d = pd.DataFrame({"Rating": FIVE[:1] * 4 + FIVE[1:2] * 5 + FIVE[2:3] * 6 + FIVE[3:4] * 3 + FIVE[4:] * 2})
    assert "“Good” or “Excellent” was given by 45.0%, and “Poor” or “Terrible” by 25.0%." in said(files, d)
    codes = d.replace(dict(zip(FIVE, [5, 4, 3, 2, 1]))).astype("float64")
    assert "“Good” or “Excellent” was given by 45.0%" in said(files, codes, {"Rating": {"values": dict(zip("54321", FIVE)), "measure": "ordinal"}})
    assert "was given by" not in said(files, pd.DataFrame({"Colour": ["Red", "Green", "Blue", "White"] * 5}))


def test_not_where_small_counts_are_hidden(files):
    d = pd.DataFrame({"Rating": FIVE[:1] * 14 + FIVE[1:2] * 15 + FIVE[2:3] * 16 + FIVE[3:4] * 3 + FIVE[4:] * 12})
    assert "was given by" not in said(files, d, hide=5)
