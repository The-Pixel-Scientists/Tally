# SPDX-License-Identifier: Apache-2.0
"""A question with one answer each that has a variable for each answer, put
together as one (one_choice.py)."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study
from tally_engine import chooser, one_choice, quality
from tally_engine.datasets import Problem
from tally_engine.transforms import apply


def finding(s):
    return next((f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "one_choice"), None)


def fixed(s, f=None):
    done = apply(s.files, s.meta["id"], "one_choice", (f or finding(s))["fix"]["args"])
    s.meta = done["meta"]
    return s.files.read_frame(s.meta), done["say"]


def ticks(which, answers, yes=1, no=0):
    return {a: [yes if w == a else no for w in which] for a in answers}


REGION = ["north", "south", "north_east", "south", "north"] * 6
SEX = ["m", "f", "f", "m", "f", "m"] * 5


def made_for_a_model():
    return {**{f"region_{k}": v for k, v in ticks(REGION, ["north", "south", "north_east"]).items()}, **{f"sex_{k}": v for k, v in ticks(SEX, ["m", "f"]).items()}}


def test_indicators_become_the_groups_they_came_from(files):
    s = Study(files, pd.DataFrame({"id": range(30), **made_for_a_model(), "smoker": [0, 1, 1] * 10, "score": np.arange(30) * 1.5}))
    f = finding(s)
    assert f["fix"]["args"]["groups"] == [["region_north", "region_south", "region_north_east"], ["sex_m", "sex_f"]]
    d, say = fixed(s, f)
    assert list(d["region"]) == [r.replace("_", " ") for r in REGION] and list(d["sex"]) == SEX
    assert list(d.columns).index("region") == list(d.columns).index("region_north_east") + 1 and "smoker" in d
    assert "region says which of the 3 answers each case has." in say
    assert finding(s) is None                                   # and it is not asked again


def test_a_paper_form_with_two_rows_of_headings(files):
    way = ["Agree", "Neither", "Disagree", "Agree"] * 10
    grid = {f"q{i}": [("x" if w == a and n != 7 else None) for n, w in enumerate(way)] for i, a in enumerate(["Agree", "Neither", "Disagree"])}
    s = Study(files, pd.DataFrame(grid), known={f"q{i}": {"label": f"I feel safe: {a}"} for i, a in enumerate(["Agree", "Neither", "Disagree"])})
    d, say = fixed(s)
    assert list(d["I_feel_safe"].fillna("")) == ["" if n == 7 else w for n, w in enumerate(way)]
    assert "1 with none is missing" in say
    assert not [f for f in quality.check(s.meta, d)["findings"] if f["id"] in ("ticks_as_words", "ticked_or_blank")]


def test_headings_that_are_the_answers_alone(files):
    s = Study(files, pd.DataFrame({**ticks(["Male", "Female", "Female"] * 10, ["Male", "Female"], "x", None), **ticks(["Full time", "Casual", "Part time", "Casual", "Casual"] * 6, ["Full time", "Part time", "Casual"], "x", None),
                                   **ticks(["W", "D", "L"] * 10, ["W", "D", "L"])}))
    d, _ = fixed(s)
    assert list(d["Sex"][:3]) == ["Male", "Female", "Female"] and list(d["Result"][:3]) == ["W", "D", "L"]
    assert list(d["Full_time_Part_time_or_Casual"][:3]) == ["Full time", "Casual", "Part time"]


def test_a_few_who_ticked_two_are_told_of_first(files):
    grid = pd.DataFrame(ticks(["Bus", "Car", "Walk", "Car"] * 10, ["Bus", "Car", "Walk"], "x", None))
    grid.loc[0, "Car"] = "x"
    s = Study(files, grid.rename(columns=lambda c: f"way_{c}"))
    assert finding(s) is None                                   # the names alone do not say that it is one question
    s = Study(files, grid.set_axis(["a", "b", "c"], axis=1), known={n: {"label": f"How did you come? - {w}"} for n, w in zip("abc", grid.columns)})
    f = finding(s)
    assert f["vars"][0]["note"].endswith("with 1 case that has more than one missing") and "hardly anybody" in f["detail"]
    d, say = fixed(s, f)
    assert d["How_did_you_come"].isna().tolist() == [True] + [False] * 39 and "1 with more than one is missing." in say


def test_an_answer_that_nobody_gave(files):
    s = Study(files, pd.DataFrame({**{f"region_{k}": v for k, v in ticks(["n", "s", "s"] * 10, ["n", "w", "s"]).items()}}))
    d, _ = fixed(s)
    assert finding(s) is None and list(d["region"][:3]) == ["n", "s", "s"]


@pytest.mark.parametrize("columns", [
    {"uses_bus": [1, 0, 1, 0] * 10, "uses_train": [1, 1, 0, 0] * 10, "uses_car": [0, 1, 1, 0] * 10},             # as many as apply
    {"died": [0, 0, 0, 1] * 10, "moved": [0, 1, 0, 0] * 10},                                                    # most did neither
    {"region_north": [1, 0, 0, 0] * 10, "region_south": [0, 1, 0, 0] * 10},                                      # one left out, as models have it: nobody says which
    {"Car": [1, 0, 0, 1, 1] * 2, "Bus": [0, 1, 1, 0, 0] * 2},                                                    # so few that it may be chance
])
def test_what_is_left_alone(files, columns):
    assert finding(Study(files, pd.DataFrame(columns))) is None


def test_ticks_that_tally_made_are_not_put_back(files):
    s = Study(files, pd.DataFrame({"region": ["North", "South", "East"] * 10}))
    s.meta = apply(files, s.meta["id"], "dummies", {"var": "region"})["meta"]
    assert finding(s) is None


def test_from_the_menu_and_what_it_says_no_to(files):
    s = Study(files, pd.DataFrame({**made_for_a_model(), "both": [1] * 15 + [0] * 15, "word": ["a", "b", "c"] * 10}))
    meta = apply(files, s.meta["id"], "one_choice", {"vars": ["sex_m", "sex_f"], "into": "Gender"})["meta"]
    assert meta["variables"][5]["name"] == "Gender"
    for asked, said in (({"vars": ["sex_m"]}, "two or more"), ({"vars": ["sex_m", "both"]}, "more than one of these answers"), ({"vars": ["sex_m", "word"]}, "word does not say only"), ({"vars": ["sex_m", "nope"]}, "no variable called nope"), ({}, "two or more")):
        with pytest.raises(Problem, match=said):
            apply(files, s.meta["id"], "one_choice", asked)


def test_the_guide_says_so_where_they_are_chosen_together(files):
    s = Study(files, pd.DataFrame({**made_for_a_model(), "age": np.arange(30) % 17 + 20, "score": np.arange(30) * 1.5 % 13}))
    asked = {"outcome": ["score"], "predictors": ["age", "region_north", "region_south", "region_north_east"]}
    said, = chooser.cautions(files, s.meta, "predict", asked)
    assert said["kind"] == "one_choice" and said["fills"] == {"predictors": ["age", "region"]} and "a model can work out" in said["text"]
    assert said["text"].startswith("region_north, region_south and region_north_east are the answers to one question, and nobody has more than one of them.")
    s.meta = apply(files, s.meta["id"], said["fix"]["op"], {"vars": said["fix"]["vars"]})["meta"]
    again, = chooser.cautions(files, s.meta, "predict", asked)
    assert "fix" not in again and again["fills"] == said["fills"] and again["fix_label"] == "Use region"
    assert not [c for c in chooser.cautions(files, s.meta, "predict", {"outcome": ["score"], "predictors": ["region", "age"]}) if c["kind"] == "one_choice"]
    assert not [c for c in chooser.cautions(files, s.meta, "predict", {"outcome": ["score"], "predictors": ["region_north", "region_south"]}) if c["kind"] == "one_choice"]


def test_a_file_of_many_flags_is_not_read_twice():
    """1,500 yes or no variables took five times as long to check when each was read again for this."""
    rng = np.random.default_rng(4)
    flags = pd.DataFrame({f"f{i}": rng.integers(0, 2, 400).astype(float) for i in range(80)})
    variables = [{"name": n, "type": "number"} for n in flags]
    read = []
    assert one_choice.spread(variables, {v["name"]: one_choice.glance(flags[v["name"]], v) for v in variables}, 400, lambda n: read.append(n) or flags[n]) == []
    assert not read
