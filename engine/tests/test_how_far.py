# SPDX-License-Identifier: Apache-2.0
"""Recruitment by the stage each candidate reached. Whoever was appointed was
shortlisted too, and the file says only the last of the two."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, ratings, transforms

STAGES = ["Applied", "Shortlisted", "Interviewed", "Appointed"]


def candidates() -> pd.DataFrame:
    """Of 60 women 30 were shortlisted or more, and of 60 men 15: under Shortlisted itself there are 10 of each."""
    women, men = [30, 10, 10, 10], [45, 10, 3, 2]
    reached = lambda counts: [s for s, n in zip(STAGES, counts) for _ in range(n)]
    return pd.DataFrame({"Gender": ["Female"] * 60 + ["Male"] * 60, "Stage reached": reached(women) + reached(men)})


def told(s: Study, goal="groups", **slots) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots or {"outcome": ["Stage_reached"], "groups": ["Gender"]}) if c["kind"] in ("how_far", "one_answer")]


def test_everybody_who_got_that_far_is_counted(files):
    s = Study(files, candidates())
    (said,) = told(s)
    assert said["kind"] == "how_far" and "not among the 20 under “Shortlisted”" in said["text"]
    assert [w["fix_label"] for w in [said, *said["ways"]]] == ["Got to “Shortlisted” or further", "Got to “Interviewed” or further", "Got to “Appointed”"]
    s.meta = transforms.apply(files, s.meta["id"], "recode", {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    made = files.read_frame(s.meta)
    assert made.groupby("Gender")[said["becomes"]].apply(lambda x: int((x == "Yes").sum())).to_dict() == {"Female": 30, "Male": 15}
    assert s.meta["variables"][-1]["label"] == "Stage reached: Shortlisted or further"
    assert told(s, "describe", vars=["Stage_reached"], by=["Gender"])


def test_the_table_of_stages_says_how_many_got_to_each(files):
    s = Study(files, candidates())
    out = s.run("frequencies", vars=["Stage_reached"])
    assert [r["value"] for r in out.tables()[0]["rows"]][:4] == STAGES
    assert any(t == "38% got to “Shortlisted” or further, 21% to “Interviewed” and 10% to “Appointed”." for t in out.sentences()), out.sentences()


@pytest.mark.parametrize("words, far", [
    (STAGES, 4), (["Lead", "Qualified", "Proposal sent", "Won"], 4), (["Invited", "Attended", "Completed"], 3),
    (["Applied", "Shortlisted", "Rejected"], 0), (["Applied", "Shortlisted", "Withdrawn", "Appointed"], 0),          # and turned down at which stage nobody can tell
    (["Low", "Medium", "High"], 0), (["Bronze", "Silver", "Gold"], 0), (["Applied", "Appointed"], 0)])
def test_what_is_a_run_of_stages(words, far):
    assert len(ratings.how_far(words)) == far


def test_a_quote_won_is_asked_about_first_and_one_not_settled_is_left_out(files):
    s = Study(files, pd.DataFrame({"Result": ["Lost", "Won", "Lost", "Pending", "Lost"] * 14, "Source": ["Web", "Leaflet"] * 35}))
    (said,) = [c for c in chooser.cautions(files, s.meta, "groups", {"outcome": ["Result"], "groups": ["Source"]}) if c["kind"] == "one_answer"]
    assert said["fix_label"] == "“Won”, yes or no" and "“Pending” is not decided yet, and is left out." in said["text"]
    assert {"from": "Pending", "to": "missing"} in said["fix"]["rules"]
