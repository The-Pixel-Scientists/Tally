# SPDX-License-Identifier: Apache-2.0
"""What a warning asks for, done in one press: very small groups put
together as Other, and a variable marked as what the analysis takes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms
from tally_engine.datasets import Files

R = np.random.default_rng(3)
N = 300
SEX = {"measure": "nominal", "values": {"1": "Women", "2": "Men"}}


def groups(sizes: dict, known: dict | None = None):
    """A file with a group for each name, of that many cases."""
    who = [name for name, n in sizes.items() for _ in range(n)]
    return pd.DataFrame({"g": who, "sex": R.integers(1, 3, len(who)), "score": R.normal(50, 10, len(who)).round(1)}), {"sex": SEX, "g": known or {}}


def warned(st, files, kind: str, procedure: str, slots: dict) -> dict:
    return next((c for c in chooser.check_spec(files, st.meta, procedure, slots) if c["kind"] == kind), {})


def done(st, files, fix: dict):
    transforms.apply(files, st.meta["id"], fix["op"], fix)
    meta = files.read_meta(st.meta["id"])
    v = meta["variables"][-1]
    return v, files.read_frame(meta, [v["name"]])[v["name"]]


def test_very_small_groups_are_put_together_as_other(files: Files):
    df, known = groups({"South": 90, "North": 80, "East": 60, "Jersey": 4, "Orkney": 3})
    st = Study(files, df, known=known)
    c = warned(st, files, "few_in_group", "crosstabs", {"rows": ["g"], "cols": ["sex"]})
    assert c["fix_label"] == "Put Jersey and Orkney together as Other" and c["becomes"] == "g_grouped"
    v, made = done(st, files, c["fix"])
    assert (v["name"], v["label"], v["measure"]) == ("g_grouped", "g (small groups together)", "nominal")
    assert made.value_counts().to_dict() == {"South": 90, "North": 80, "East": 60, "Other": 7}


def test_coded_groups_get_a_code_of_their_own_and_stay_groups(files: Files):
    df, known = groups({1: 90, 2: 80, 3: 60, 4: 3, 7: 2, 8: 2, 9: 5}, {"measure": "nominal", "label": "Job", "missing": [9, 10], "values": {"1": "Teacher", "2": "Nurse", "3": "Clerk", "4": "Potter", "7": "Diver", "8": "Baker", "9": "Refused"}})
    st = Study(files, df, known=known)
    c = warned(st, files, "few_in_group", "crosstabs", {"rows": ["g"], "cols": ["sex"]})
    assert c["fix_label"] == "Put Potter, Diver and Baker together as Other"
    v, made = done(st, files, c["fix"])
    assert v["measure"] == "nominal" and v["missing"] == [9]
    assert v["values"] == {"1": "Teacher", "2": "Nurse", "3": "Clerk", "9": "Refused", "11": "Other"}      # 10 is a missing code here
    assert made.value_counts().to_dict() == {1: 90, 2: 80, 3: 60, 11: 7, 9: 5}


@pytest.mark.parametrize("other", ["Other", "Somewhere else", "Other (please say)", "Others", "Other region"])
def test_an_answer_that_is_the_rest_already_takes_them_in(files: Files, other):
    df, known = groups({"South": 90, "North": 80, other: 20, "Orkney": 3})
    st = Study(files, df, known=known)
    c = warned(st, files, "few_in_group", "crosstabs", {"rows": ["g"], "cols": ["sex"]})
    assert c["fix_label"] == f"Put Orkney in with {other}"
    assert done(st, files, c["fix"])[1].value_counts().to_dict() == {"South": 90, "North": 80, other: 23}


def test_enough_are_put_together_to_be_a_group(files: Files):
    df, known = groups({"South": 90, "North": 80, "East": 60, "Wales": 6, "Jersey": 3, "Orkney": 1})
    st = Study(files, df, known=known)
    c = warned(st, files, "few_in_group", "crosstabs", {"rows": ["g"], "cols": ["sex"]})
    assert done(st, files, c["fix"])[1].value_counts().to_dict() == {"South": 90, "North": 80, "East": 60, "Other": 10}


@pytest.mark.parametrize("sizes", [
    {"18 to 34": 90, "35 to 54": 80, "55 to 74": 60, "75 and over": 3, "Under 18": 3},      # an order: the oldest are not the youngest
    {"Strongly agree": 90, "Agree": 80, "Disagree": 4, "Strongly disagree": 3},
    {"Yes": 90, "No": 3},                                                              # nothing would be left to compare
    {"South": 90, "North": 80, "Orkney": 3},                                           # one small group by itself is not "Other"
    {"4-0": 30, "0-1": 25, "1-1": 20, "3-3": 2, "5-1": 4},                            # figures, held as words
    {"South": 9, **{f"Place {chr(65 + i)}x": 2 for i in range(12)}},                   # most of them would be Other
])
def test_not_offered_where_other_would_say_nothing(files: Files, sizes):
    df, known = groups(sizes)
    c = warned(Study(files, df, known=known), files, "few_in_group", "crosstabs", {"rows": ["g"], "cols": ["sex"]})
    assert c and "fix" not in c


TOWNS = {f"{a}{b}": n for n, (a, b) in zip([30] * 8 + [9] * 60, ((a, b) for a in ("Ash", "Bur", "Cal", "Den", "Elm", "Fen", "Gor", "Hol", "Ken") for b in ("ton", "ham", "bury", "ford", "wick", "ley", "stead", "mouth")))}


def test_too_many_groups_keeps_the_largest(files: Files):
    df, known = groups(dict(list(TOWNS.items())[:55]))
    st = Study(files, df, known=known)
    c = warned(st, files, "many_groups", "anova_oneway", {"vars": ["score"], "by": ["g"]})
    assert c["fix_label"] == "Put the 36 smaller ones together as Other"
    v, made = done(st, files, c["fix"])
    assert made.nunique() == chooser.FEW_ENOUGH and made.value_counts().index[0] == "Other"
    # Basic says it too, and goes on with what was made.
    said = next(c for c in chooser.cautions(files, st.meta, "groups", {"outcome": ["score"], "groups": ["g"]}) if c["kind"] == "refused")
    assert said["variable"] == "g" and said["becomes"] == "g_grouped" and said["fix"] == c["fix"]


def test_a_mark_is_put_right_where_it_may_well_be_wrong(files: Files):
    df = pd.DataFrame({"sat": R.integers(1, 6, N), "job": R.integers(1, 6, N), "beds": R.integers(0, 9, N), "pay": R.normal(30_000, 5_000, N).round()})
    known = {"sat": {"measure": "ordinal", "label": "Satisfied"}, "job": {"measure": "nominal", "values": {str(i): x for i, x in enumerate("ABCDE", 1)}}, "beds": {"measure": "nominal"}, "pay": {"measure": "scale"}}
    st = Study(files, df, known=known)

    def wants(n, procedure, slot):
        return warned(st, files, "measure", procedure, {slot: [n]})
    assert wants("sat", "glm", "exposure")["fix"] == {"op": "variable", "name": "sat", "measure": "scale"}
    assert wants("sat", "glm", "exposure")["fix_label"] == "Mark Satisfied as scale"
    assert wants("beds", "glm", "exposure")["fix"]["measure"] == "scale"
    assert "fix" not in wants("job", "glm", "exposure")                               # an average job is nothing
    cut = wants("pay", "explore", "by")
    assert cut["change"] == "bins" and cut["values"]["var"] == ["pay"]
    transforms.apply(files, st.meta["id"], "variable", {"name": "beds", "measure": "scale"})
    st.meta = files.read_meta(st.meta["id"])
    assert wants("beds", "explore", "by")["fix"] == {"op": "variable", "name": "beds", "measure": "ordinal"}
