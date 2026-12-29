# SPDX-License-Identifier: Apache-2.0
"""The day a boiler was last serviced, a donor last gave or a volunteer had a
DBS check: what is wanted is whether that was lately enough, and the guide
offered to group the dates by year."""

from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, expiry, transforms
from tally_engine.datasets import Problem

NOW = pd.Timestamp(dt.date.today())


def boilers(heading: str = "Last service", shift: int = 0) -> pd.DataFrame:
    return pd.DataFrame({"Address": [f"{i + 1} Mill Lane" for i in range(40)], "Area": ["North", "South"] * 20,
                         heading: [pd.NaT if i % 10 == 9 else NOW - pd.Timedelta(days=shift + 20 * i) for i in range(40)]})


def told(s: Study, goal="describe", **slots) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == "done_lately"]


def test_who_was_done_in_the_last_year_is_worked_out_at_one_press(files):
    s = Study(files, boilers())
    (said,) = told(s, vars=["Last_service"], by=["Area"])
    assert "in the last 12 months" in said["text"] and "4 have no date, and are counted as not done." in said["text"]
    assert [w["fix"]["lasts"] for w in said["ways"]] == [6, 24] and said["or"]["fix"]["op"] == "date_groups"
    done = transforms.apply(files, s.meta["id"], "in_date", {k: v for k, v in said["fix"].items() if k != "op"})
    d, new = boilers()["Last service"], done["meta"]["variables"][-1]
    assert files.read_frame(done["meta"])[new["name"]].tolist() == [float(pd.notna(x) and x >= NOW - pd.DateOffset(months=12)) for x in d]
    assert new["label"] == f"Last service in the 12 months to {NOW.day} {NOW:%b %Y}"
    assert "whether each was done in the 12 months to" in done["say"] and "counted as not done" in done["say"]
    # and the ones to do again can be listed
    listed = next(x for x in chooser.suggest_tried(files, done["meta"], "describe", {"vars": said["fills"]["vars"]}) if x["procedure"] == "case_list")
    assert listed["options"]["say"] == "no" and listed["slots"]["sort"] == ["Last_service"]


def test_a_dbs_check_is_good_for_three_years(files):
    s = Study(files, boilers("DBS date", 170).assign(**{"DBS date": lambda d: [x - pd.Timedelta(days=900) if i % 3 == 0 and pd.notna(x) else x for i, x in enumerate(d["DBS date"])]}))
    (said,) = told(s, vars=["DBS_date"])
    assert said["fix"]["lasts"] == 36 and said["fix_label"] == "See which were in the last 3 years"
    assert expiry.lately_named("DBS date", "3 years", "29 Dec 2026") == "DBS in the 3 years to 29 Dec 2026"


def test_one_booked_and_not_done_yet_is_left_out(files):
    s = Study(files, pd.DataFrame({"Last visit": [NOW, NOW - pd.DateOffset(months=6), NOW - pd.DateOffset(months=6, days=1), NOW + pd.Timedelta(days=3), pd.NaT]}))
    done = transforms.apply(files, s.meta["id"], "in_date", {"vars": ["Last_visit"], "lasts": 6})
    made = files.read_frame(done["meta"]).iloc[:, -1]
    assert made[:3].tolist() == [1, 1, 0] and made[3:].isna().all() and "1 date after that day is left out." in done["say"]
    with pytest.raises(Problem, match="1 to 120 months"):
        transforms.apply(files, s.meta["id"], "in_date", {"vars": ["Last_visit"], "lasts": -2})


@pytest.mark.parametrize("d", [boilers(shift=900), boilers(shift=-30), boilers("Date of visit"), boilers("Order date"), boilers("Service due"), boilers("Prevented on")],
                         ids=["an old file", "some to come", "a log of visits", "orders", "the day it runs out", "another word"])
def test_where_it_is_not_the_question(files, d):
    s = Study(files, d)
    assert not told(s, vars=[s.meta["variables"][2]["name"]])


@pytest.mark.parametrize("heading, is_it", [("Last seen", True), ("Date last serviced", True), ("Most recent donation date", True), ("Last gas safety check", True), ("First aid training", True), ("Safeguarding completed", True),
                                            ("Last updated", True), ("Last name", False), ("Date of last change of name", False), ("First aid expires", False), ("Training", False), ("Blast test", False)])
def test_headings(heading, is_it):
    assert expiry.was_done({"name": "x", "label": heading, "type": "date"}) is is_it
