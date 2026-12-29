# SPDX-License-Identifier: Apache-2.0
"""A training matrix: the day each certificate runs out, where the question
is who is in date. The guide offered to group the dates by year."""

from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, expiry, transforms
from tally_engine.datasets import Problem


def matrix(shift: int = 0) -> pd.DataFrame:
    today = pd.Timestamp(dt.date.today())
    day = lambda i: today + pd.Timedelta(days=shift + 30 * (i % 9 - 3))
    return pd.DataFrame({"Name": [f"Staff {i}" for i in range(36)], "Team": ["Days", "Nights", "Office"] * 12,
                         "Fire safety expires": [day(i) for i in range(36)], "First aid expires": [pd.NaT if i % 6 == 0 else day(i + 1) for i in range(36)]})


def told(s: Study, goal="describe", **slots) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == "in_date"]


def test_who_is_in_date_is_worked_out_for_every_course_at_one_press(files):
    s = Study(files, matrix())
    both = ["Fire_safety_expires", "First_aid_expires"]
    (said,) = told(s, vars=both, by=["Team"])
    assert "6 have no date: that may mean never done, or not needed" in said["text"] and [w["fix"]["blank"] for w in said["ways"]] == ["no"]
    d, now = matrix(), pd.Timestamp(dt.date.today())
    for fix, share in ((said["fix"], None), (said["ways"][0]["fix"], None)):
        meta = transforms.apply(files, s.meta["id"], "in_date", {k: v for k, v in fix.items() if k != "op"})["meta"]
        made = files.read_frame(meta)[said["fills"]["vars"]]
        assert made.iloc[:, 0].tolist() == [float(x >= now) for x in d["Fire safety expires"]], "in date on the last day too"
        blank = d["First aid expires"].isna()
        assert made.iloc[:, 1][blank].eq(0).all() if fix.get("blank") else made.iloc[:, 1][blank].isna().all()
        label = f"in date on {now.day} {now:%b %Y}"
        assert [v["label"] for v in meta["variables"][-2:]] == [f"Fire safety {label}", f"First aid {label}"]
        assert chooser.suggest_tried(files, meta, "describe", {**{"by": ["Team"]}, **said["fills"]})[0]["procedure"] in ("yes_share", "summary_table")
        s.meta = transforms.apply(files, s.meta["id"], "delete_variables", {"vars": said["fills"]["vars"]})["meta"]


def test_one_date_can_be_grouped_by_month_still(files):
    s = Study(files, matrix())
    (said,) = told(s, vars=["Fire_safety_expires"])
    assert said["or"]["fix"]["op"] == "date_groups" and [w["fix"]["op"] for w in said["ways"]] == ["ends_within"]
    assert told(s, "groups", outcome=["Fire_safety_expires"], groups=["Team"])[0]["fills"] == {"outcome": ["Fire_safety_expires_in_date"]}


@pytest.mark.parametrize("d", [matrix(-900), matrix(900), matrix().rename(columns={"Fire safety expires": "Fire safety done"})], ids=["an old file", "all to come", "the day it was done"])
def test_where_it_is_not_the_question(files, d):
    s = Study(files, d)
    assert not told(s, vars=[s.meta["variables"][2]["name"]])


@pytest.mark.parametrize("label, named", [
    ("Fire safety expires", "Fire safety"), ("DBS expiry date", "DBS"), ("Membership renewal date", "Membership"), ("Expires", ""), ("MOT due", "MOT"), ("Next service due", "Service"),
    ("Boiler service due", "Boiler service"), ("Certificate valid until", "Certificate"), ("Date of expiry", "")])
def test_what_it_is_called(label, named):
    assert expiry.runs_out({"type": "date", "name": "x", "label": label})
    assert expiry.in_date_named(label, "1 May 2026") == (f"{named} in date on 1 May 2026" if named else "In date on 1 May 2026")


def test_what_cannot_be_asked(files):
    s = Study(files, matrix())
    for o, why in (({"vars": ["Team"]}, "not a date"), ({"vars": []}, "Choose the dates"), ({"vars": ["Fire_safety_expires"], "on": "soon"}, "as a date"), ({"vars": ["Fire_safety_expires"], "blank": "yes"}, "left out")):
        with pytest.raises(Problem, match=why):
            transforms.apply(files, s.meta["id"], "in_date", o)
