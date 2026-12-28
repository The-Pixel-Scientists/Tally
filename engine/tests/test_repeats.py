"""Files with a row for each time (repeats.py): the guide knows the same
people coming back, lays the file out for the test, and never takes the
groups of a survey for one person measured twice."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study
from tally_engine import chooser, transforms


def marks(n=40) -> pd.DataFrame:
    r = np.random.default_rng(3)
    return pd.DataFrame({"Pupil ID": np.repeat(np.arange(n) + 501, 2), "When": ["Before the course", "After the course"] * n, "Sex": np.repeat(r.choice(["Girl", "Boy"], n), 2),
                         "Mark": r.normal(50, 10, 2 * n).round(1), "Passed": r.choice(["Yes", "No"], 2 * n)})


def said(s, goal, **slots) -> list[dict]:
    return chooser.cautions(s.files, s.meta, goal, slots)


@pytest.fixture()
def s(study):
    return study(marks())


def test_a_row_for_each_time_is_laid_out_as_a_column_for_each(s):
    one, = said(s, "repeated", measures=["Mark", "When"], groups=["Sex"])
    assert one["kind"] == "rows_for_times" and one["fills"] == {"measures": ["Mark_Before_the_course", "Mark_After_the_course"], "groups": ["Sex"]}, "Before comes first, whatever the alphabet says"
    assert "Pupil ID says who, and When says when" in one["text"]
    df = s.files.read_frame(s.meta)
    made = apply(s, one["fix"])["df"]
    assert list(made.columns) == ["Pupil_ID", "Sex", "Mark_Before_the_course", "Mark_After_the_course"] and len(made) == 40
    before = df[df.When == "Before the course"]
    assert made["Mark_Before_the_course"].tolist() == before["Mark"].tolist() and made["Sex"].tolist() == before["Sex"].tolist()


def change(s, fix) -> dict:
    return transforms.apply(s.files, s.meta["id"], fix["op"], fix)


def apply(s, fix) -> dict:
    return transforms.OPS[fix["op"]](s.meta, s.files.read_frame(s.meta), fix)["new_file"]


def test_the_same_people_are_not_two_groups(s):
    one, = said(s, "groups", outcome=["Mark"], groups=["When"])
    assert one["kind"] == "same_people" and one["goal"] == "repeated" and one["fills"]["measures"] == ["Mark_Before_the_course", "Mark_After_the_course"]
    assert [c["kind"] for c in said(s, "groups", outcome=["Mark"], groups=["Sex"])] == ["several_each"], "a pupil has one sex, and two rows of it"


def test_different_people_each_time_are_compared_as_groups(study):
    d = marks().assign(**{"Pupil ID": np.arange(80) + 501})
    s = study(d)
    one, = said(s, "repeated", measures=["Mark", "When"])
    assert one["goal"] == "groups" and one["fills"] == {"outcome": ["Mark"], "groups": ["When"]} and "fix" not in one and "says which time each row is from" in one["text"]
    assert not said(s, "groups", outcome=["Mark"], groups=["When"])
    one, = said(s, "repeated", measures=["Mark", "Sex"])
    assert "Sex is a set of groups and Mark is a number" in one["text"] and one["fills"]["groups"] == ["Sex"]


def test_times_that_have_their_own_columns_are_left_alone(study):
    r = np.random.default_rng(1)
    d = pd.DataFrame({"id": np.arange(60), "before": r.normal(size=60), "after": r.normal(size=60), "q1": r.choice(["Yes", "No"], 60), "q2": r.choice(["Yes", "No"], 60), "wave": r.choice([1, 2], 60)})
    s = study(d, known={"wave": {"measure": "nominal"}})
    assert not said(s, "repeated", measures=["before", "after"], groups=["wave"]) and not said(s, "repeated", measures=["q1", "q2"])


def test_a_number_for_whoever_it_is_does_when_nothing_is_called_an_id(study):
    d = marks().rename(columns={"Pupil ID": "ref"})
    assert "ref says who" in said(study(d), "repeated", measures=["Mark", "When"])[0]["text"]


def test_the_layout_keeps_to_the_filter_and_takes_the_weight_with_it(study):
    d = marks()
    d["w"] = np.repeat(np.linspace(0.5, 2, 40), 2)
    d["area"] = np.repeat(["North", "South"], 40)
    s = study(d, weight="w", filter={"expr": "area = \"North\""})
    one, = said(s, "repeated", measures=["Mark", "When"])
    out = change(s, one["fix"])
    made = s.files.read_meta(out["new_file"]["id"])
    assert made["rows"] == 20 and made["weight"] == "w" and "Only the 40 cases in use went into it." in out["say"]
    # A weight that changes from one time to the next is nobody's own.
    s = study(d.assign(w=np.linspace(0.5, 2, 80)), weight="w")
    out = change(s, said(s, "repeated", measures=["Mark", "When"])[0]["fix"])
    assert not s.files.read_meta(out["new_file"]["id"]).get("weight") and "w is not on in the new file" in out["say"]


def test_rows_with_no_one_named_are_not_one_person(study):
    d = marks()
    d["Pupil ID"] = d["Pupil ID"].astype("float64")
    d.loc[[0, 3, 5], "Pupil ID"] = np.nan
    s = study(d)
    out = change(s, said(s, "repeated", measures=["Mark", "When"])[0]["fix"])
    made = s.files.read_frame(s.files.read_meta(out["new_file"]["id"]))
    assert made["Pupil_ID"].notna().all() and len(made) == 40 and "3 rows with no value for Pupil_ID were left out." in out["say"]


def trials(people=12, each=10, seed=4) -> pd.DataFrame:
    """An experiment: ten goes each at two kinds of card, and a person's sex and age in every row."""
    r = np.random.default_rng(seed)
    who = np.repeat(np.arange(people), 2 * each)
    return pd.DataFrame({"Participant": [f"P{i:02}" for i in who], "Sex": np.where(who % 2, "Man", "Woman"), "Age": 20.0 + who * 3, "Card": np.tile(np.repeat(["Same", "Different"], each), people),
                         "Go": np.tile(np.arange(each) + 1.0, 2 * people), "Time_ms": (500 + r.normal(0, 60, people)[who] + r.normal(0, 40, len(who))).round()})


def test_many_goes_by_a_few_people_are_averaged_first(study):
    s = study(trials())
    one, = said(s, "groups", outcome=["Time_ms"], groups=["Card"])
    assert one["kind"] == "several_each" and "240 rows come from only 12" in one["text"]
    df = s.files.read_frame(s.meta)
    new = s.files.read_meta(change(s, one["fix"])["new_file"]["id"])
    made = s.files.read_frame(new)
    assert len(made) == 24 and made["Time_ms_mean"].tolist() == df.groupby(["Participant", "Card"])["Time_ms"].mean().tolist() and set(made["Sex"]) == {"Man", "Woman"}
    then, = chooser.cautions(s.files, new, "groups", one["fills"])
    assert then["kind"] == "same_people", "and each can then be compared with themselves"


def test_many_goes_each_time_come_to_one_row_a_person_in_two_steps(study):
    s = study(trials())
    one, = said(s, "repeated", measures=["Time_ms", "Card"], groups=["Sex"])
    assert one["kind"] == "several_each" and one["goal"] == "repeated"
    new = s.files.read_meta(change(s, one["fix"])["new_file"]["id"])
    then, = chooser.cautions(s.files, new, "repeated", one["fills"])
    assert then["kind"] == "rows_for_times" and len(then["fills"]["measures"]) == 2 and then["fills"]["groups"] == ["Sex"]


def test_a_group_that_people_are_in_for_good_needs_one_row_each(study):
    s = study(trials())
    one, = said(s, "groups", outcome=["Time_ms"], groups=["Sex"])
    assert one["fix"]["by"][:2] == ["Participant", "Sex"] and len(apply(s, one["fix"])["df"]) == 12


def test_a_link_with_what_never_changes_for_a_person(study):
    s = study(trials())
    one, = said(s, "relate", vars=["Time_ms", "Age"])
    assert one["fills"] == {"vars": ["Time_ms_mean", "Age_mean"]} and "pass for a link" in one["text"]
    one, = said(s, "relate", vars=["Time_ms", "Go"])                     # that link is within each person, and an average of each would lose it
    assert one["goal"] == "predict" and one["fills"] == {"outcome": ["Time_ms"], "predictors": ["Go"], "cluster": ["Participant"]}
    left, = said(s, "groups", outcome=["Time_ms"], groups=["Sex"], allow=["Go"])
    assert left["kind"] == "several_each" and "fix" not in left, "the new file would have no Go to allow for"


def test_pupil_one_of_every_school_is_not_one_pupil(study):
    r = np.random.default_rng(1)
    df = pd.DataFrame({"School": np.repeat([f"S{i}" for i in range(20)], 15), "Pupil": np.tile(np.arange(15) + 1.0, 20), "Sex": r.choice(["Girl", "Boy"], 300), "Mark": r.normal(50, 10, 300).round(1)})
    assert not said(study(df), "groups", outcome=["Mark"], groups=["Sex"])


def test_plots_and_trees_are_cases_too_but_the_size_of_a_tank_is_not(files):
    d = pd.DataFrame([(f"P{p}", ["Control", "Feed"][p % 2], w, p + w * 2.0 + (p * w) % 3) for p in range(12) for w in range(1, 7)], columns=["Plot", "Treatment", "Week", "Height"])
    for heading, value, told in (("Plot", d["Plot"], True), ("Tank", d["Plot"].str[1:].astype(float) * 2.5 + 40, False)):
        s = Study(files, d.assign(Plot=value).rename(columns={"Plot": heading}))
        found = [c["kind"] for c in chooser.cautions(files, s.meta, "groups", {"outcome": ["Height"], "groups": ["Treatment"]})]
        assert ("several_each" in found) == told


@pytest.mark.parametrize("heading", ["id", "subj", "PID", "Participant"])
def test_who_it_is_by_any_of_the_usual_short_names(study, heading):
    one, = said(study(trials().rename(columns={"Participant": heading})), "groups", outcome=["Time_ms"], groups=["Card"])
    assert one["kind"] == "several_each" and one["variable"] == heading


def test_a_model_of_many_goes_by_a_few_people_allows_for_who(study):
    s = study(trials())
    one, = said(s, "predict", outcome=["Time_ms"], predictors=["Card", "Go"])
    assert one["kind"] == "several_each" and one["fills"] == {"cluster": ["Participant"]} and "fix" not in one and one["fix_label"] == "Allow for Participant"
    filled = {"outcome": ["Time_ms"], "predictors": ["Card", "Go"], **one["fills"]}
    assert not said(s, "predict", **filled) and chooser.suggest(s.meta, "predict", filled)[0]["procedure"] == "mixed"
    assert not said(s, "predict", outcome=["Age"], predictors=["Sex"]), "every row of a person says the same, which is for another caution to judge"
    assert not said(study(marks().drop_duplicates("Pupil ID")), "predict", outcome=["Mark"], predictors=["Sex"])


def test_a_taster_of_every_wine_is_one_person(study):
    r = np.random.default_rng(6)
    d = pd.DataFrame([(f"T{i}", w, float(r.integers(1, 11))) for i in range(20) for w in ("Rioja", "Merlot", "Malbec")], columns=["Taster", "Wine", "Mark"])
    for who, says in (("Taster", "the same people"), ("Sample", "the same ones")):
        s = study(d.rename(columns={"Taster": who}))
        (told,) = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Mark"], "groups": ["Wine"]}) if c["kind"] == "same_people"]
        assert says in told["text"]
