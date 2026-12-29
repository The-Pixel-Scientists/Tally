# SPDX-License-Identifier: Apache-2.0
"""A campaign's weeks: how many were shown it, clicked and signed up. Each is
some of the one before, and the money spent is so much for each."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser
from tally_engine.procedures.rate import how_far_along, some_of_those


def weeks(**more) -> pd.DataFrame:
    return pd.DataFrame({"Week": [f"Week {i + 1}" for i in range(12)], "Impressions": [1000 + 10 * i for i in range(12)], "Clicks": [100 + i for i in range(12)],
                         "Sign-ups": [10 + i % 3 for i in range(12)], "Spend": [250 + 5 * i for i in range(12)], **more})


def said(files, s, names) -> str:
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": names})[0]
    assert first["procedure"] == "descriptives"
    return " ".join(b["text"] for b in s.run("descriptives", first["options"], vars=names).result["blocks"] if b.get("plain"))


def test_each_is_a_share_of_the_one_before(files):
    s = Study(files, weeks(), known={"Spend": {"label": "Spend (£)"}})
    told = said(files, s, ["Clicks", "Sign_ups", "Impressions"])
    assert "Clicks comes to 10% of Impressions and Sign-ups to 10% of Clicks." in told
    assert "for each of" not in told
    # 3,330 spent on 1,266 clicks and 132 sign-ups
    assert "Spend comes to £2.63 for each of the Clicks and £25.23 for each of the Sign-ups." in said(files, s, ["Impressions", "Clicks", "Sign_ups", "Spend"])


def test_nothing_is_said_where_one_row_has_more_than_the_one_before(files):
    s = Study(files, weeks(**{"Sign-ups": [10] * 11 + [400]}))
    assert "% of" not in said(files, s, ["Clicks", "Sign_ups"])


@pytest.mark.parametrize("count, of, so", [("Sign-ups", "Clicks", True), ("Emails opened", "Emails sent", True), ("Opens", "Emails sent", True), ("Orders", "Website visits", True),
                                          ("Clicks", "Sign-ups", False), ("Interviewed", "Applications", True), ("Hired", "Interviewed", True), ("Orders", "Sales", False)])
def test_who_went_further(count, of, so):
    assert some_of_those(count, of) == so


def test_a_sentence_about_clicks_is_no_step():
    assert how_far_along("Clicks per visit") is None and how_far_along("Paid leave") is None and how_far_along("Number of clicks") == how_far_along("Visits")
