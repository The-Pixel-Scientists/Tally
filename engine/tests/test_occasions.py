"""The same questions at the start and the end of a course: one score for each time."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms
from tally_engine.occasions import apart

ASKED = ["I feel useful", "I feel calm", "I feel close to people", "I sleep badly"]


@pytest.mark.parametrize("names, times", [
    ("q1_pre q2_pre q1_post q2_post", ["Pre", "Post"]), ("T0_pain T1_pain T2_pain T0_mood T1_mood T2_mood", ["T0", "T1", "T2"]), ("w2_a w1_a w2_b w1_b", ["W1", "W2"]),
    ("calm_baseline calm_12_weeks calm_6_weeks glad_baseline glad_12_weeks glad_6_weeks", ["Baseline", "6 weeks", "12 weeks"]),
    ("Before_calm Before_glad After_calm After_glad", ["Before", "After"]),
])
def test_the_question_is_told_from_the_time(names, times):
    found = apart([{"name": n} for n in names.split()])
    assert found["times"] == times and len(found["of"]) == 2


@pytest.mark.parametrize("names", ["q1_1 q1_2 q2_1 q2_2", "Friend Weekend Spend Attend", "First_name Last_name", "q1_pre q2_pre q1_post", "age height weight iq", "a_day_1 b_week_1 a_week_1 b_day_1"])
def test_other_names_are_not_taken_for_times(names):
    assert apart([{"name": n} for n in names.split()]) is None


def course(files, badly=True):
    rng, d = np.random.default_rng(4), {}
    feels = rng.normal(2.6, .8, 90)
    for time, gain in (("Start", 0), ("End", .7)):
        for i, q in enumerate(ASKED):
            x = np.clip(np.round(feels + gain + rng.normal(0, .5, 90)), 1, 5)
            d[f"{time}: {q}"] = 6 - x if i == 3 and badly else x
    return files.adopt("course", pd.DataFrame(d), {}, {"kind": "upload"})


def test_all_of_them_make_a_score_for_each_time(files):
    meta = course(files)
    names = [v["name"] for v in meta["variables"]]
    one = next(c for c in chooser.cautions(files, meta, "repeated", {"measures": names}) if c["kind"] == "asked_each_time")
    assert "4 questions, each asked twice: Start and End" in one["text"] and "I sleep badly runs against the rest" in one["text"]
    said = transforms.apply(files, meta["id"], "scale", {k: v for k, v in one["fix"].items() if k != "op"})["say"]
    assert said.count("made from 4 questions for 90 cases") == 2 and "against the rest" not in said
    meta = files.read_meta(meta["id"])
    df = files.read_frame(meta)
    first, last = one["fills"]["measures"]
    assert df[last].mean() - df[first].mean() == pytest.approx(.6, abs=.15)
    start = df[names[:4]].copy()
    start[names[3]] = 6 - start[names[3]]
    assert np.allclose(df[first], start.mean(axis=1))
    slots = {"measures": [first, last]}
    assert chooser.suggest_tried(files, meta, "repeated", slots)[0]["procedure"] == "ttest_paired" and not [c for c in chooser.cautions(files, meta, "repeated", slots) if c["kind"] == "asked_each_time"]


def test_a_scale_is_of_one_time(files):
    meta = course(files, badly=False)
    names = [v["name"] for v in meta["variables"]]
    one = next(c for c in chooser.cautions(files, meta, "scale", {"items": names}) if c["kind"] == "asked_each_time")
    assert one["fills"] == {"items": names[:4]} and one["fix_label"] == "Look at Start by itself"


@pytest.mark.parametrize("names, first, second", [
    (["height_pre", "weight_pre", "height_post", "weight_post"], ["height_pre", "height_post"], ["weight_pre", "weight_post"]),
    (["BP_baseline_systolic", "BP_baseline_diastolic", "BP_week_4_systolic", "BP_week_4_diastolic"], ["BP_baseline_systolic", "BP_week_4_systolic"], ["BP_baseline_diastolic", "BP_week_4_diastolic"]),
])
def test_two_measures_twice_each_have_a_line_each(files, names, first, second):
    rng = np.random.default_rng(1)
    meta = files.adopt("clinic", pd.DataFrame({n: rng.normal(170 if n in first else 80, 9, 40) for n in names}), {}, {"kind": "upload"})
    got = chooser.suggest_tried(files, meta, "repeated", {"measures": names})
    assert got[0]["procedure"] == "paired_change" and list(zip(got[0]["slots"]["first"], got[0]["slots"]["second"])) == [tuple(first), tuple(second)]
    assert not chooser.cautions(files, meta, "repeated", {"measures": names})


def test_two_measures_three_times_each_have_a_line_for_each_later_time(files):
    rng = np.random.default_rng(1)
    names = [f"{m}_{t}" for m in ("height", "weight") for t in ("pre", "mid", "post")]
    meta = files.adopt("clinic", pd.DataFrame({n: rng.normal(170 if n[0] == "h" else 80, 9, 40) for n in names}), {}, {"kind": "upload"})
    got = chooser.suggest_tried(files, meta, "repeated", {"measures": names})
    assert got[0]["procedure"] == "paired_change" and got[0]["slots"] == {"first": ["height_pre", "weight_pre"], "second": ["height_mid", "weight_mid"], "later": ["height_post", "weight_post"]}
    assert not chooser.cautions(files, meta, "repeated", {"measures": names})


@pytest.mark.parametrize("times", [["before the course", "after the course", "3 months later"], ["Baseline", "Post", "6 month follow-up", "12 month follow-up"], ["Before", "After", "Three months later", "Six months on"], ["March 2025", "September 2025", "January 2026"], ["2024", "2025", "2026"]])
def test_times_in_brackets_are_put_in_order(times):
    named = [{"name": f"{q}{i}", "label": f"{label} ({t})"} for i, t in reversed(list(enumerate(times))) for q, label in (("a", "How sure are you?"), ("b", "Hours a week"))]
    found = apart(named)
    assert [t.lower() for t in found["times"]] == [t.lower() for t in times] and list(found["of"].values()) == [[f"{q}{i}" for i in range(len(times))] for q in "ab"]


def test_every_question_from_the_start_alone_is_no_before_and_after(files):
    meta = course(files)
    names = [v["name"] for v in meta["variables"]]
    one = chooser.cautions(files, meta, "repeated", {"measures": names[4:]})[0]
    assert "4 different questions, all from one time: End" in one["text"] and one["fills"] == {"measures": names} and one["fix_label"] == "Add the answers from Start"
    assert not [c for c in chooser.cautions(files, meta, "repeated", {"measures": [names[0], names[4]]}) if c["kind"] == "asked_each_time"]
