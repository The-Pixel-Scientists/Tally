"""Files with a row for each time (repeats.py): the guide knows the same
people coming back, lays the file out for the test, and never takes the
groups of a survey for one person measured twice."""

import numpy as np
import pandas as pd
import pytest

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
    assert not said(s, "groups", outcome=["Mark"], groups=["Sex"]), "a pupil has one sex"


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
