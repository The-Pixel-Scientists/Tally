# SPDX-License-Identifier: Apache-2.0
"""A bank statement, with what came in and what went out in one column: the
one less the other hid both, and its line by the month was of an average."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser
from tally_engine.procedures import run


def statement(heading="Amount (£)") -> pd.DataFrame:
    days = pd.date_range("2026-01-03", periods=120, freq="2D")
    return pd.DataFrame({"Date": days, "Category": ["Wages" if i % 15 == 0 else ["Food", "Fuel"][i % 2] for i in range(120)], heading: [2000.0 if i % 15 == 0 else -50.5 for i in range(120)]})


def plain(s, procedure, slots, options):
    return " ".join(b["text"] for b in run(procedure, {"slots": slots, "options": options}, s.files, s.meta)["blocks"] if b.get("plain"))


def test_what_came_in_and_what_went_out_are_both_told(files):
    s = Study(files, statement())
    name = s.meta["variables"][2]["name"]
    says = "£10,344: £16,000 came in and £5,656 went out."
    assert f"Added together, Amount comes to {says.replace(':', ' over 120 cases:')}" in plain(s, "means", {"vars": [name], "by": ["Category"]}, {"total": True})
    assert f"Added together, that is {says}" in plain(s, "descriptives", {"vars": [name]}, {"stats": ["n", "sum", "mean"]})


@pytest.mark.parametrize("heading", ["Profit (£)", "Change in amount (£)", "Amount"])
def test_a_loss_is_no_payment(files, heading):
    s = Study(files, statement(heading))
    assert "went out" not in plain(s, "means", {"vars": [s.meta["variables"][2]["name"]], "by": ["Category"]}, {"total": True})


def test_its_line_by_the_month_is_of_what_it_added_up_to(files):
    s = Study(files, statement(), known={"Amount (£)": {"measure": "scale"}})
    name = s.meta["variables"][2]["name"]
    line = next(x for x in chooser.suggest_tried(files, s.meta, "series", {"series": [name], "time": ["Date"]}) if x["procedure"] == "chart")
    assert line["options"]["figure"] == "total"
    s = Study(files, statement("Temperature"))
    line = next(x for x in chooser.suggest_tried(files, s.meta, "series", {"series": ["Temperature"], "time": ["Date"]}) if x["procedure"] == "chart")
    assert line["options"]["figure"] == "mean"
