# SPDX-License-Identifier: Apache-2.0
"""Several variables described in one step (#402)."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import fresh, project, transforms
from tally_engine.datasets import Problem

AGREE = {"1": "Disagree", "2": "Neither", "3": "Agree"}


@pytest.fixture
def items(study):
    rng = np.random.default_rng(1)
    df = pd.DataFrame({f"q{i}": rng.choice([1.0, 2.0, 3.0, 9.0], 60) for i in range(1, 7)})
    df["town"] = rng.choice(["Leeds", "York"], 60)
    df["seen"] = pd.Timestamp("2026-01-05")
    return study(df, known={"q1": {"values": AGREE, "missing": [9.0], "measure": "ordinal"}, "q2": {"label": "Its own words", "values": {"1": "No"}}})


def change(s, **o):
    return transforms.apply(s.files, s.meta["id"], "variables", o)


def of(done, name):
    return next(v for v in done["meta"]["variables"] if v["name"] == name)


def test_one_variables_labels_and_missing_codes_go_to_the_rest_in_one_step(items):
    names = [f"q{i}" for i in range(1, 7)]
    done = change(items, vars=names, like="q1", measure="ordinal")
    assert done["say"] == "The measure, value labels and missing codes of 5 variables are now set, with q1's labels."
    for n in names:
        v = of(done, n)
        assert (v["values"], v["missing"], v["measure"]) == (AGREE, [9.0], "ordinal")
        assert v["stats"]["said"]["max"] == 3                       # counted without the 9s
    assert of(done, "q2")["label"] == "Its own words"               # what was not asked for stays
    assert [st["op"] for st in done["meta"]["steps"]] == ["variables"]
    back = items.files.undo(items.meta["id"])
    assert back["variables"][1]["values"] == {"1": "No"}


def test_only_what_is_given_is_written(items):
    before = {n: dict(of({"meta": items.meta}, n)) for n in ("q1", "q2")}
    done = change(items, vars=["q1", "q2"], measure="scale")
    assert done["say"] == "The measure of 2 variables is now set."
    for n, was in before.items():
        assert {k: v for k, v in of(done, n).items() if k != "measure"} == {k: v for k, v in was.items() if k != "measure"}
    assert change(items, vars=["q1", "q3"], measure="scale")["say"] == "The measure of 2 variables is now set. 1 variable had it already."


def test_missing_codes_given_are_all_of_them(items):
    done = change(items, vars=["q1", "q2"], missing=[3], missing_range=[8, None])
    assert [(of(done, n)["missing"], of(done, n)["missing_range"]) for n in ("q1", "q2")] == [([3.0], [8.0, None])] * 2
    done = change(items, vars=["q1", "q2"], missing=[])
    assert [(of(done, n)["missing"], of(done, n).get("missing_range")) for n in ("q1", "q2")] == [([], None)] * 2
    assert of(change(items, vars=["q1", "q2"], values={}), "q1")["values"] == {}


def test_a_variable_that_cannot_take_it_is_left_and_named(items):
    done = change(items, vars=["q2", "town", "seen"], like="q1")
    assert done["say"].endswith("town was left as it was: only a variable of numbers can take what q1 has. seen was left as it was: a date has no codes.")
    assert of(done, "town")["values"] == {} and of(done, "q2")["values"] == AGREE
    done = change(items, vars=["q2", "town"], measure="scale")
    assert done["say"].endswith("town was left as it was: text cannot be a number.") and of(done, "town")["measure"] == "nominal"
    assert "q2 was left as it was: a label's value is not a number." in change(items, vars=["q2", "town"], values={"Leeds": "In Leeds"})["say"]


@pytest.mark.parametrize("o, words", [
    ({"vars": [], "measure": "scale"}, "Choose the variables"), ({"vars": ["q1"]}, "Choose what to change"), ({"vars": ["q1"], "like": "q1"}, "other than q1"),
    ({"vars": ["town"], "measure": "scale"}, "text cannot be a number"), ({"vars": ["q1"], "measure": "huge"}, "nominal, ordinal or scale"),
    ({"vars": ["q1"], "values": ["Yes"]}, "for each value"), ({"vars": ["nobody"], "measure": "scale"}, "no variable called nobody"),
])
def test_what_cannot_be_done_is_said_and_changes_nothing(items, o, words):
    with pytest.raises(Problem, match=words):
        change(items, **o)
    assert items.files.read_meta(items.meta["id"])["steps"] == []


def test_variables_are_put_in_a_folder_and_taken_out(items, tmp_path):
    done = change(items, vars=["q1", "q2", "seen"], folder="  About\nyou ")
    assert done["say"] == "3 variables are now in the folder About you."
    assert [v.get("folder") for v in done["meta"]["variables"]] == ["About you", "About you", None, None, None, None, None, "About you"]
    assert change(items, vars=["q3"], folder="About you", measure="ordinal")["say"] == "The measure and folder of 1 variable are now set."
    # A change to the data, a new name and a saved project all keep it.
    done = transforms.apply(items.files, items.meta["id"], "compute", {"target": "twice", "expr": "q1 * 2"})
    done = transforms.apply(items.files, items.meta["id"], "variable", {"name": "q1", "rename": "first"})
    assert of(done, "first")["folder"] == "About you" and "folder" not in of(done, "twice")
    project.save(items.files, items.meta["id"], str(tmp_path / "p.tally"))
    opened = items.files.read_meta(project.open_project(items.files, str(tmp_path / "p.tally"))["id"])
    assert [v.get("folder") for v in opened["variables"]] == [v.get("folder") for v in done["meta"]["variables"]]
    assert change(items, vars=["first"], folder="")["say"] == "1 variable is now in no folder."
    assert "folder" not in items.files.read_meta(items.meta["id"])["variables"][0]


def test_a_folder_does_not_put_a_result_out_of_date(items):
    result = items.run("frequencies", vars=["q1"])
    change(items, vars=["q1"], folder="Views")
    meta = items.files.read_meta(items.meta["id"])
    assert fresh.out_of_date(items.files, meta, [result.result]) == {}
