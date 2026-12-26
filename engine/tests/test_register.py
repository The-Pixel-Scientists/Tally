# SPDX-License-Identifier: Apache-2.0
"""A register, with a mark for each person on each day, and how often each
of them came (register.py)."""

import itertools

import numpy as np
import pandas as pd
import pytest

from conftest import Study
from tally_engine import chooser, quality, register
from tally_engine.datasets import Problem
from tally_engine.transforms import apply

DAYS = [d.strftime("%d/%m/%Y") for d in pd.bdate_range("2024-09-02", periods=10)]


def kept(files, marks: str | list, heads=DAYS, who="Name", rows=12, **more):
    """A register that takes the marks one after another, along each row."""
    turn = itertools.cycle(marks)
    grid = [[next(turn) for _ in heads] for _ in range(rows)]
    df = pd.DataFrame(grid, columns=[f"d{i}" for i in range(len(heads))])
    df.insert(0, "who", [f"Person {i}" for i in range(rows)])
    for name, values in more.items():
        df[name] = values
    return Study(files, df, known={"who": {"label": who}, **{f"d{i}": {"label": h} for i, h in enumerate(heads)}}), pd.DataFrame(grid)


def finding(s):
    return next((f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "a_register"), None)


def made(s):
    f = finding(s)
    done = apply(s.files, s.meta["id"], f["fix"]["op"], f["fix"]["args"])
    s.meta = done["meta"]
    return s.files.read_frame(s.meta), done["say"]


@pytest.mark.parametrize("marks, heads, who, there, late", [
    (["P", "P", "A", "P", "L", "P", "P"], DAYS, "Pupil", {"P", "L"}, {"L"}),
    (["/", "\\", "N", "/", "L", "I", "\\"], [pd.Timestamp(2024, 9, d).strftime("%a %d/%m") for d in (2, 3, 4, 5, 6, 9)], "Name", {"/", "\\", "L"}, {"L"}),
    (["Present", "Absent", "Present"], ["2 Sep", "3 Sep", "4 Sep", "5 Sep", "6 Sep"], "Full name", {"Present"}, set()),
    (["✓", "✗", "✓", "✓", "✗"], [f"Session {i}" for i in range(1, 9)], "Participant", {"✓"}, set()),
    ([1, 0, 1, 1, 1], DAYS, "Student", {1}, set()),
    (["P", "A", "P", "P", "A"], [f"Week {i}" for i in range(1, 9)], "Member", {"P"}, set()),
])
def test_how_often_each_person_came(files, marks, heads, who, there, late):
    s, grid = kept(files, marks, heads, who)
    df, say = made(s)
    came = grid.isin(there).sum(axis=1)
    assert df["Times_there"].tolist() == came.tolist()
    assert np.allclose(df["Attendance"], 100 * came / len(heads))
    assert ("Times_late" in df) == bool(late)
    if late:
        assert df["Times_late"].tolist() == grid.isin(late).sum(axis=1).tolist()
    assert "as there" in say and "as not" in say
    assert finding(s) is None                       # it has been worked out, so it is not asked again


def test_an_empty_cell_is_absent_only_where_presence_is_all_that_is_marked(files):
    s, grid = kept(files, ["x", None, "x", "x", None, None, "x"])
    df, say = made(s)
    assert np.allclose(df["Attendance"], 100 * (grid == "x").sum(axis=1) / 10) and "an empty cell as not" in say
    s, grid = kept(files, ["P", None, "A", "P", "P", None, "P"])
    df, say = made(s)
    assert np.allclose(df["Attendance"], 100 * (grid == "P").sum(axis=1) / grid.notna().sum(axis=1)) and "nothing in it was left out" in say


def test_a_day_that_nobody_could_have_come_counts_against_nobody(files):
    s, _ = kept(files, ["/", "/", "#", "N", "/", "X"], DAYS[:6])
    df, say = made(s)
    assert df["Attendance"].tolist() == [75.0] * 12 and "# and X count as neither" in say


def test_l_is_leave_where_it_is_staff(files):
    s, _ = kept(files, ["P", "P", "A", "L", "P"], who="Employee")
    df, say = made(s)
    assert df["Attendance"].tolist() == [60.0] * 12 and "A and L as not" in say


def test_first_names_that_come_twice_are_told_apart_by_the_surname(files):
    s, _ = kept(files, ["P", "A", "P"], who="First name", surname=[f"S{i}" for i in range(12)])
    df = s.files.read_frame(s.meta)
    df["who"] = ["Sam", "Alex"] * 6
    again = Study(files, df, known={v["name"]: {"label": v.get("label") or v["name"]} for v in s.meta["variables"]})
    assert finding(again)
    alone = Study(files, df.drop(columns="surname"), known={v["name"]: {"label": v.get("label") or v["name"]} for v in s.meta["variables"]})
    assert finding(alone) is None


@pytest.mark.parametrize("marks, heads, who", [
    (["P", "A", "P"], DAYS, "Site"),                                             # a bird is present and absent too
    ([1, 0, 1], [f"Week {i}" for i in range(1, 9)], "Student"),                  # any question asked every week
    ([1, 0, 1], DAYS, "Patient"),                                                # a diary of symptoms
    (["P", "x", "A"], DAYS, "Name"),                                             # which of the two is an x?
    (["Early", "Late", "Night", "Off"], DAYS, "Name"),                           # a rota
    ([3, 4, 5], DAYS, "Name"), (["P", "P"], DAYS, "Name"), (["P", "A"], DAYS[:3], "Name"),
])
def test_what_is_no_register(files, marks, heads, who):
    s, _ = kept(files, marks, heads, who)
    assert finding(s) is None
    with pytest.raises(Problem, match="not a register"):
        apply(s.files, s.meta["id"], "attendance", {})


def test_the_marks_of_a_register():
    assert register.what_marks_say({"p", "l"}) is None                           # nobody was ever away, or it was not marked
    assert register.what_marks_say({"x"}, blanks=True) == {"x": "there"}
    assert register.what_marks_say({"/", "x", "o"}) == {"/": "there", "x": "neither", "o": "not"}
    assert register.what_marks_say({"✓", "x"}) == {"✓": "there", "x": "not"}


def test_a_day_chosen_in_the_guide_gives_way_to_how_often_each_came(files):
    s, _ = kept(files, ["P", "A", "P", "P", "P", "L", "A"], group=["7A", "7B"] * 6)
    chosen = {"outcome": ["d3"], "groups": ["group"]}
    said = chooser.cautions(files, s.meta, "groups", chosen)[0]
    assert said["kind"] == "a_register" and said["fix"] == {"op": "attendance"} and said["fills"] == {"outcome": ["Attendance"]}
    s.meta = apply(files, s.meta["id"], "attendance", {})["meta"]
    said = chooser.cautions(files, s.meta, "groups", chosen)[0]
    assert "fix" not in said and said["fills"] == {"outcome": ["Attendance"]}
    assert not [c for c in chooser.cautions(files, s.meta, "groups", {"outcome": ["Attendance"], "groups": ["group"]}) if c["kind"] == "a_register"]
    assert not [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] in ("a_register", "over_time")]


@pytest.mark.parametrize("marks, heads, column, first", [
    (["P", "P", "A", "P", "L", "P", "P"], DAYS, "Day", pd.Timestamp(2024, 9, 2)),
    (["P", "A", "P", "P", "A"], [f"Week {i}" for i in range(8, 16)], "Week", 8),
    (["✓", "✗", "✓", "✓", "✗"], [f"Session {i}" for i in range(1, 9)], "Session", 1),
    (["P", "A", "P"], ["2 Sep", "3 Sep", "4 Sep", "5 Sep", "30 Sep"], "Day", None),
])
def test_how_many_came_each_day(files, marks, heads, column, first):
    s, grid = kept(files, marks, heads)
    made(s)
    said = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "each_day")
    assert said["level"] == "note" and said["fix"]["args"] == {"to": "days"}
    done = apply(files, s.meta["id"], said["fix"]["op"], said["fix"]["args"])
    new = files.read_frame(files.read_meta(done["new_file"]["id"]))
    came = grid.isin({"P", "L", "✓"}).sum()
    assert list(new.columns)[:4] == [column, "Number_there", "Out_of", "Attendance"] and len(new) == len(heads)
    assert new["Number_there"].tolist() == came.tolist() and new["Out_of"].tolist() == [12] * len(heads)
    assert np.allclose(new["Attendance"], 100 * came / 12)
    assert ("Number_late" in new) == ("L" in marks) and (first is None or new[column].iloc[0] == first)


def test_a_short_series_is_told_as_one(files):
    s, _ = kept(files, ["P", "P", "A", "P", "L", "P", "P"])
    new = files.read_meta(apply(files, s.meta["id"], "restructure", {"to": "days"})["new_file"]["id"])
    said, = chooser.cautions(files, new, "series", {"series": ["Attendance"], "time": ["Day"]})
    assert said["kind"] == "few_periods" and said["text"].startswith("There are only 10 periods") and "difference" not in said["text"]
    weeks = Study(files, pd.DataFrame({"day": pd.date_range("2024-09-02", periods=14, freq="7D"), "sold": np.arange(14) + 0.5}))
    apply(files, weeks.meta["id"], "select", {"expr": "sold > 3"})
    said, = chooser.cautions(files, files.read_meta(weeks.meta["id"]), "series", {"series": ["sold"], "time": ["day"]})
    assert said["text"].startswith("There are only 11 periods"), "the ones in use"


def test_a_day_when_it_was_closed_has_nothing_to_count(files):
    s, grid = kept(files, ["P", "A", "P", "P", "#", "P", "P", "P", "A", "P"])          # the same mark for everybody on each of the ten days
    new = files.read_frame(files.read_meta(apply(files, s.meta["id"], "restructure", {"to": "days"})["new_file"]["id"]))
    assert new["Number_there"].isna().tolist() == [i == 4 for i in range(10)] and new["Attendance"].iloc[0] == 100
    with pytest.raises(Problem, match="not a register"):
        apply(files, Study(files, pd.DataFrame({"a": range(9), "b": range(9)})).meta["id"], "restructure", {"to": "days"})
