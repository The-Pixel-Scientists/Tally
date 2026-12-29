# SPDX-License-Identifier: Apache-2.0
"""A budget with a row for each heading and month: what was spent is added
up, whether it is picked beside the budget or by itself."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser
from tally_engine.procedures import run


def budget(actual="Actual (£)", plan="Budget (£)") -> pd.DataFrame:
    return pd.DataFrame({"Heading": [h for h in ("Rent", "Staff", "Travel") for _ in range(12)], "Month": [f"{m} 2026" for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")] * 3,
                         plan: [1000.0 + 10 * i for i in range(36)], actual: [990.0 + 11 * i for i in range(36)]})


def test_what_was_spent_is_added_up_for_each_month(files):
    s = Study(files, budget())
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Actual"], "by": ["Month"]})[0]
    assert first["procedure"] == "means" and first["options"]["total"] is True


@pytest.mark.parametrize("d", [budget(plan="Temperature"), budget(actual="Actual (kg)"), budget(actual="Actual age (£)")])
def test_not_where_nothing_says_that_it_is_money_spent(files, d):
    s = Study(files, d)
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": [s.meta["variables"][3]["name"]], "by": ["Month"]})[0]
    assert not (first.get("options") or {}).get("total")


def test_both_are_added_up_side_by_side(files):
    s = Study(files, budget())
    slots = {"vars": ["Budget", "Actual"]}
    first = chooser.suggest_tried(files, s.meta, "describe", slots)[0]
    said = next(b["text"] for b in run(first["procedure"], {"slots": first["slots"], "options": first["options"]}, files, s.meta)["blocks"] if b.get("plain"))
    assert said.endswith("Added together, Budget comes to £42,300 and Actual to £42,570.")
