# SPDX-License-Identifier: Apache-2.0
"""A year or four of gas bills, a row for each month. The month was taken for a case number."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms


def bills(name: str) -> pd.DataFrame:
    at = pd.date_range("2023-01-01", periods=36, freq="MS")
    return pd.DataFrame({"Month": at.strftime(name), "Gas used (kWh)": [200.5 + 10 * (i % 12) for i in range(36)]})


@pytest.mark.parametrize("name", ["%Y-%m", "%b-%y", "%B %Y"])
def test_a_row_for_each_month_is_a_line_over_time(files, name):
    s = Study(files, bills(name))
    slots = {"vars": [s.meta["variables"][1]["name"]], "by": ["Month"]}
    (said,) = chooser.cautions(files, s.meta, "describe", slots)
    assert said["kind"] == "dates_as_text" and "a row for each" in said["text"]
    meta = transforms.apply(files, s.meta["id"], "as_dates", {"vars": said["fix"]["vars"]})["meta"]
    assert chooser.suggest_tried(files, meta, "describe", slots)[0]["procedure"] == "chart"
    assert [c["kind"] for c in chooser.cautions(files, meta, "describe", slots)] == ["years_beside"]


def test_a_case_number_is_one_still(files):
    s = Study(files, bills("%Y-%m").assign(Month=[f"M{i:03}" for i in range(36)]))
    assert [c["kind"] for c in chooser.cautions(files, s.meta, "describe", {"vars": [s.meta["variables"][1]["name"]], "by": ["Month"]})] != ["dates_as_text"]
