# SPDX-License-Identifier: Apache-2.0
"""Answers put together under one name."""

import pandas as pd
import pytest
from conftest import Study

from tally_engine import transforms
from tally_engine.datasets import Problem

AGREE = {"1": "Strongly disagree", "2": "Disagree", "3": "Neither", "4": "Agree", "5": "Strongly agree", "9": "Refused"}


def study_of(files, **more):
    d = pd.DataFrame({"q1": [1.0, 2, 3, 4, 5, 9, None, 5], "q2": [5.0, 5, 4, 4, 2, 2, 3, 9], "Town": ["Leeds", "York", "Otley", None, "Ilkley", "York", "Leeds", "Hull"], "When": pd.date_range("2026-01-01", periods=8), **more})
    s = Study(files, d, known={q: {"label": q.upper(), "values": AGREE, "missing": [9], "measure": "ordinal"} for q in ("q1", "q2")})
    return s


def made(s, **o):
    out = transforms.apply(s.files, s.meta["id"], "group_answers", o)
    df, new = s.files.read_frame(out["meta"]), out["meta"]["variables"][len(s.meta["variables"]):]
    return new, [[None if x != x else v["values"][str(int(x))] for x in df[v["name"]]] for v in new], out["say"]


def test_a_scale_of_five_as_three_keeps_its_order(files):
    (v,), (who,), say = made(study_of(files), vars=["q1"], to=[{"from": [1, 2], "name": "Disagree"}, {"from": [4, 5], "name": "Agree"}])
    assert (v["name"], v["label"], v["measure"], v["values"]) == ("q1_grouped", "Q1 (grouped)", "ordinal", {"1": "Disagree", "2": "Neither", "3": "Agree"})
    assert who == ["Disagree", "Disagree", "Neither", "Agree", "Agree", None, None, "Agree"]
    assert say == "q1_grouped made: “Disagree” is 2 answers together, “Agree” is 2 answers together."


def test_the_two_ends_together_are_no_order(files):
    (v,), _, _ = made(study_of(files), vars=["q1"], to=[{"from": [1, 5], "name": "Strong view"}], label="How strong", into="strong")
    assert (v["name"], v["label"], v["measure"]) == ("strong", "How strong", "nominal")


def test_several_questions_alike(files):
    new, who, say = made(study_of(files), vars=["q1", "q2"], to=[{"from": [4, 5], "name": "Agree"}, {"from": [3], "name": ""}])
    assert [v["name"] for v in new] == ["q1_grouped", "q2_grouped"] and new[0]["values"] == new[1]["values"] == {"1": "Strongly disagree", "2": "Disagree", "3": "Agree"}
    assert who[1] == ["Agree"] * 4 + ["Disagree"] * 2 + [None, None]
    assert say.endswith("1 case is left out of q1_grouped. 1 case is left out of q2_grouped.")


def test_small_towns_together_and_a_new_one_stays(files):
    (v,), (who,), _ = made(study_of(files), vars=["Town"], to=[{"from": ["Otley", "Ilkley"], "name": "Elsewhere"}])
    assert who == ["Leeds", "York", "Elsewhere", None, "Elsewhere", "York", "Leeds", "Hull"] and v["measure"] == "nominal"
    assert list(v["values"].values()) == ["Hull", "Elsewhere", "Leeds", "York"]


@pytest.mark.parametrize("o, why", [
    ({}, "Choose the variable"), ({"vars": ["q1"]}, "Tick the answers"), ({"vars": ["When"], "to": [{"from": ["2026-01-01"], "name": "A"}]}, "holds dates"), ({"vars": ["q1"], "to": [{"from": [8], "name": "A"}]}, "No case has"),
    ({"vars": ["q1"], "to": [{"from": [1], "name": "A"}, {"from": [1, 2], "name": "B"}]}, "two places"),
])
def test_what_cannot_be_done_is_said(files, o, why):
    with pytest.raises(Problem, match=why):
        made(study_of(files), **o)


def test_next_month_has_the_same_numbers_for_the_same_answers(files):
    """A town nobody had been in before takes the next number, and not that of a town that is missing this month."""
    from conftest import Study

    from tally_engine import later

    done = Study(files, pd.DataFrame({"Town": ["Leeds", "York", "Hull"] * 6, "Age": [20.0, 45, 70] * 6}))
    meta = transforms.apply(files, done.meta["id"], "group_answers", {"vars": ["Town"], "to": [{"from": ["Leeds", "York"], "name": "Inland"}]})["meta"]
    meta = transforms.apply(files, meta["id"], "bins", {"var": "Age", "into": "age_band", "method": "cutpoints", "cuts": [39], "label": "Age band"})["meta"]
    assert next(v for v in meta["variables"] if v["name"] == "Town_grouped")["values"] == {"1": "Hull", "2": "Inland"}
    new = Study(files, pd.DataFrame({"Town": ["Leeds", "York", "Goole"] * 6, "Age": [20.0, 45, 70] * 6})).meta
    got = later.same_work(files, new, files.read_meta(meta["id"]))
    assert got["known"]["Town_grouped"]["values"] == {"2": "Inland", "3": "Goole"} and got["df"]["Town_grouped"].tolist()[:3] == [2, 2, 3]
    assert got["known"]["age_band"]["label"] == "Age band"
