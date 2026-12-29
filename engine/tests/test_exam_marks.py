# SPDX-License-Identifier: Apache-2.0
"""A school's exam marks: a column for each subject, and ABS where a pupil
was away. Which subject is highest is what is asked of them all at once."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, quality, transforms
from tally_engine.procedures.describe import on_one_scale

SUBJECTS = {"English": 58, "Maths": 52, "Science": 55, "History": 64, "French": 44}


def marks(away: str = "ABS") -> pd.DataFrame:
    rng = np.random.default_rng(8)
    able = rng.normal(0, 12, 90)
    return pd.DataFrame({s: [away if i % 17 == k else str(int(x)) for i, x in enumerate(np.clip(mean + able + rng.normal(0, 6, 90), 1, 99))] for k, (s, mean) in enumerate(SUBJECTS.items())})


def test_the_word_among_the_marks_is_named(files):
    s = Study(files, marks())
    (found,) = [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "numbers_as_text"]
    assert "though their values are numbers, because some cells hold “ABS”. Text cannot" in found["detail"]


def test_five_subjects_say_which_is_highest_and_which_lowest(files):
    s = Study(files, marks())
    s.meta = transforms.apply(files, s.meta["id"], "as_numbers", {"vars": list(SUBJECTS)})["meta"]
    means = files.read_frame(s.meta).mean()
    out = s.run("descriptives", vars=list(SUBJECTS))
    assert out.plain() == [f"Of these 5, History was highest on average ({means['History']:.2f}) and French lowest ({means['French']:.2f}), over 84 cases with an answer."]
    assert "Means ran from" in out.sentences()[-1]
    assert s.run("descriptives", vars=["English", "Maths"]).plain()[0].startswith("On average, English was"), "two are both told of"


@pytest.mark.parametrize("labels, tops, there", [(["Maths", "Art", "PE"], [98, 95, 100], True), (["Age", "Art", "PE"], [98, 95, 100], False), (["Cost (£)", "Weight (kg)", "PE"], [98, 95, 100], False),
                                                 (["Q1", "Q2", "Q3"], [5, 5, 5], True), (["Q1", "Q2", "Q3"], [5, 5, 100], False), (["Maths", "Art"], [98, 95], False)])
def test_what_can_be_set_side_by_side(labels, tops, there):
    assert on_one_scale(labels, [{"n": 40, "min": 1.0, "max": float(t), "sd": t / 6} for t in tops]) is there


def test_a_score_before_and_a_score_after_are_measured_alike(files):
    """A risk register: 1 to 25 to begin with, and only eight different ones once something was done."""
    first = [(i % 5 + 1) * (i // 5 % 5 + 1) for i in range(50)]
    d = pd.DataFrame({"Likelihood": [i % 5 + 1 for i in range(50)], "Inherent score": first, "Residual score": [max(1, min(8, x // 3)) for x in first]})
    s = Study(files, d)
    assert {v["name"]: v["measure"] for v in s.meta["variables"]} == {"Likelihood": "ordinal", "Inherent_score": "scale", "Residual_score": "scale"}
    # and with other columns before them, so that the two are not read from the file together
    wide = pd.concat([pd.DataFrame({f"Note {c}": [i * k + 0.5 for i in range(50)] for k, c in enumerate("abcdef", 1)}), d], axis=1)
    assert [v["measure"] for v in files.adopt("Wide", wide, {}, {"kind": "upload"})["variables"]][-2:] == ["scale", "scale"]
    both = ["Inherent_score", "Residual_score"]
    assert chooser.suggest_tried(files, s.meta, "describe", {"vars": both})[0]["procedure"] == "descriptives"
    assert not chooser.cautions(files, s.meta, "repeated", {"measures": both}), "not a set of groups and a number"
    assert chooser.suggest_tried(files, s.meta, "repeated", {"measures": both})[0]["procedure"] == "ttest_paired"


def test_marks_in_several_subjects_are_read_as_numbers_with_one_press(files):
    s = Study(files, marks())
    (all_five,) = [c for c in chooser.cautions(files, s.meta, "scale", {"items": list(SUBJECTS)}) if c["kind"] == "numbers_as_text"]
    assert all_five["fix"] == {"op": "as_numbers", "vars": list(SUBJECTS)} and all_five["fix_label"] == "Read all 5 as numbers"
    assert "English, Maths, Science, History and French are stored as text" in all_five["text"]
    (two,) = [c for c in chooser.cautions(files, s.meta, "relate", {"vars": ["English", "French"]}) if c["kind"] == "numbers_as_text"]
    assert two["fix_label"] == "Read both as numbers"
    done = transforms.apply(files, s.meta["id"], "as_numbers", {"vars": all_five["fix"]["vars"]})["meta"]
    assert {v["type"] for v in done["variables"] if v["name"] in SUBJECTS} == {"number"}
    (one,) = [c for c in chooser.cautions(files, s.meta, "describe", {"vars": ["English"]}) if c["kind"] == "numbers_as_text"]
    assert one["fix_label"] == "Read English as numbers"
