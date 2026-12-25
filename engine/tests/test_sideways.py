"""Tables that lie on their side: told from others, and stood up."""

import pandas as pd
import pytest

from tally_engine import datasets, quality
from tally_engine.datasets import Problem
from tally_engine.transforms import apply

SIDE = """Name,Ann,Bob,Cat,Dan,Eve
Age,34,41,29,,52
Town,Hull,York,Hull,Leeds,York
Joined,03/04/2024,21/05/2024,02/06/2024,14/06/2024,30/06/2024
Score,7.5,6,8.25,5,9
"""


@pytest.fixture
def opened(files, tmp_path):
    def go(text):
        (tmp_path / "t.csv").write_text(text)
        df, known, details = datasets.read_upload(str(tmp_path / "t.csv"), "t.csv")
        meta = files.adopt("t", df, known, details, dates=True)
        return meta, [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "on_its_side"]
    return go


def test_a_table_on_its_side_is_stood_up(files, opened):
    meta, found = opened(SIDE)
    assert found and "Age, Town, Joined and so on" in found[0]["detail"]
    fix = found[0]["fix"]
    made = files.read_meta(apply(files, meta["id"], fix["op"], fix["args"])["new_file"]["id"])
    assert [(v["name"], v["type"]) for v in made["variables"]] == [("Name", "text"), ("Age", "number"), ("Town", "text"), ("Joined", "date"), ("Score", "number")]
    df = files.read_frame(made)
    assert df["Name"].tolist() == ["Ann", "Bob", "Cat", "Dan", "Eve"] and df["Score"].tolist() == [7.5, 6, 8.25, 5, 9]
    assert df["Age"].isna().tolist() == [False, False, False, True, False] and df["Joined"].iloc[1] == pd.Timestamp("2024-05-21")
    assert not [f for f in quality.check(made, df)["findings"] if f["id"] == "on_its_side"]
    assert files.read_frame(files.read_meta(meta["id"])).shape == (4, 6), "the file it came from is as it was"


@pytest.mark.parametrize("text", [
    "Name,Town,Job,Note\nAnn,Hull,Nurse,x\nBob,York,Cook,y\nCat,Hull,Clerk,z\nDan,Hull,Clerk,q\n",       # words all through
    "Question,Q1,Q2,Q3\nAge,3,4,5\nScore,3,4,5\nHeight,1,2,3\n",                                             # figures all through: either side up will do
    "Name,A,B,C\nAnn,3,Hull,5\nBob,x,4,5\nCat,1,York,7\nDan,4,5,6\n",                                        # rows with both kinds
    "Name,A,B,C\nAnn,3,4,5\nAnn,x,y,z\nCat,1,2,7\nDan,4,5,6\n",                                              # two rows of one name
])
def test_other_tables_are_left_alone(opened, text):
    assert not opened(text)[1]


def test_turned_round_twice_is_as_it_was(files, opened):
    meta, _ = opened("Region,Men,Women\nNorth,12,15\nSouth,9,11\nEast,14,8\n")
    once = files.read_meta(apply(files, meta["id"], "restructure", {"to": "flip", "id": ["Region"]})["new_file"]["id"])
    assert list(files.read_frame(once).columns) == ["Region", "North", "South", "East"]
    twice = files.read_meta(apply(files, once["id"], "restructure", {"to": "flip", "id": ["Region"], "name": "Back"})["new_file"]["id"])
    assert twice["name"] == "Back"
    pd.testing.assert_frame_equal(files.read_frame(twice), files.read_frame(meta), check_dtype=False)


def test_turned_round_with_no_names_and_with_labels(files):
    known = {n: {"values": {"1": "Low", "2": "High", "9": "Not asked"}, "missing": [9], "measure": "ordinal"} for n in ("a", "b")}
    meta = files.adopt("t", pd.DataFrame({"a": [1.0, 2.0, 9.0], "b": [2.0, 2.0, 1.0]}), known)
    made = files.read_meta(apply(files, meta["id"], "restructure", {"to": "flip"})["new_file"]["id"])
    df = files.read_frame(made)
    assert [v.get("label") or v["name"] for v in made["variables"]] == ["Variable", "Case 1", "Case 2", "Case 3"]
    assert df.iloc[:, 0].tolist() == ["a", "b"] and pd.isna(df.iloc[0, 3]) and made["variables"][1]["values"]["2"] == "High"


def test_what_cannot_be_turned_round_is_said(files):
    meta = files.adopt("t", pd.DataFrame({"a": range(2_001), "b": 1.0}), {})
    with pytest.raises(Problem, match="this file has 2,001"):
        apply(files, meta["id"], "restructure", {"to": "flip", "id": ["a"]})
    meta = files.adopt("t", pd.DataFrame({"a": ["x", "y"]}), {})
    with pytest.raises(Problem, match="no variable left"):
        apply(files, meta["id"], "restructure", {"to": "flip", "id": ["a"]})
