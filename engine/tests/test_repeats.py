"""Files with a row for each time (repeats.py): the guide knows the same
people coming back, lays the file out for the test, and never takes the
groups of a survey for one person measured twice."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser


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


def apply(s, fix) -> dict:
    from tally_engine.transforms import OPS
    return OPS[fix["op"]](s.meta, s.files.read_frame(s.meta), fix)["new_file"]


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
