"""What was done to one file done to another with the same questions, as this
month's after last month's (engine/later.py, same_work)."""

from __future__ import annotations

import pytest
from test_engine import client, upload  # noqa: F401  (client is a fixture)
from test_later import WORK, change, frame, people, shelf, var  # noqa: F401  (shelf is a fixture)

from tally_engine import fresh, later, waves
from tally_engine.datasets import Problem
from tally_engine.procedures import run
from tally_engine.transforms import apply


def month(n: int, seed: int):
    d = people(n, seed)
    d["Timestamp"] += (seed - 5) * (d["Timestamp"].max() - d["Timestamp"].min() + d["Timestamp"].diff().max())
    return d


def test_what_was_done_to_one_month_is_done_to_the_next(shelf):  # noqa: F811
    files, opened = shelf
    first, second = opened("November", month(80, 5)), opened("December", month(70, 6))
    change(files, first, *WORK, ("select", {"mode": "filter", "expr": "Km > 2"}), ("split", {"vars": ["Glad"]}))
    offered = later.worked_on(files, files.read_meta(second))
    assert offered == {"id": first, "name": "November", "changes": len(WORK) + 2, "results": 0}
    out = apply(files, second, "same_work", {"other": first})
    assert out["say"].startswith(f"{len(WORK) + 2} changes made to November are made here too."), out["say"]
    was, now = files.read_meta(first), files.read_meta(second)
    assert {v["name"] for v in now["variables"]} == {v["name"] for v in was["variables"]}
    assert now["filter"] == was["filter"] and now["split"] == ["Glad"] and [s["vars"] for s in now["sets"]] == [s["vars"] for s in was["sets"]]
    for n in ("Age_n", "Km_band", "Wish_sorted", "Glad"):
        assert var(files, second, n)["values"] == var(files, first, n)["values"]
    got = frame(files, second)
    assert len(got) == 70 and (got["Distance"] - got["Km"] / 1.609).abs().max() < 1e-9 and var(files, second, "Happy")["missing"] == [5]
    # The Report goes the same way, and a third month can follow the second.
    spec = {"slots": {"vars": ["Distance"], "by": ["Age_n"]}, "options": {}}
    result = run("means", spec, files, was)
    run("means", later.with_new_answers(fresh.by_its_names_now(result, now)["spec"], result["reading"], now, "means"), files, now)
    third = opened("January", month(60, 7))
    assert later.worked_on(files, files.read_meta(third))["name"] in ("November", "December")
    apply(files, third, "same_work", {"other": second})
    assert {v["name"] for v in files.read_meta(third)["variables"]} == {v["name"] for v in was["variables"]}
    files.undo(second)
    assert list(frame(files, second)) == list(month(70, 6)) and not files.read_meta(second)["filter"]


def test_what_cannot_be_done_there_is_said(shelf):  # noqa: F811
    files, opened = shelf
    d = month(70, 6)
    first, second = opened("November", month(80, 5)), opened("December", d.drop(columns="Km"))
    change(files, first, ("cells", {"cells": [{"row": 1, "var": "Wish", "value": "A swing"}]}), ("compute", {"target": "Miles", "expr": "Km / 1.609"}),
           ("recode", {"vars": ["Happy"], "into": ["Glad"], "rules": [{"from": {"lo": 1, "hi": 2}, "to": 0}, {"from": "else", "to": 1}]}))
    said = apply(files, second, "same_work", {"other": first})["say"]
    assert said == "The change made to November is made here too. 2 could not be: “1 value typed into Wish” and “Miles made”. Do them by hand if you need them."
    assert "Glad" in frame(files, second) and "Miles" not in frame(files, second)
    with pytest.raises(Problem, match="changes of its own"):
        apply(files, second, "same_work", {"other": first})
    other = opened("Something else", d.rename(columns={n: f"{n}_2" for n in d}))
    assert later.worked_on(files, files.read_meta(other)) is None
    with pytest.raises(Problem, match="None of the changes"):
        apply(files, other, "same_work", {"other": first})
    with pytest.raises(Problem, match="nothing to do again"):
        apply(files, opened("New", d), "same_work", {"other": other})


def test_a_weight_that_an_analysis_made_is_told_of(shelf):  # noqa: F811
    files, opened = shelf
    first, second = opened("November", month(80, 5)), opened("December", month(70, 6))
    run("rake", {"slots": {"vars": ["Age"]}, "options": {"keep": True, "use": True, "targets": [{"vars": ["Age"], "cells": [{"at": [a], "share": 25} for a in ("18-24", "25-44", "45-64", "65+")]}]}}, files, files.read_meta(first), keep=True)
    was = files.read_meta(first)
    change(files, first, ("weight", {"var": "pop_weight"}), ("compute", {"target": "Miles", "expr": "Km / 1.609"}))
    assert "pop_weight" in {v["name"] for v in was["variables"]}
    said = apply(files, second, "same_work", {"other": first})["say"]
    assert "November is weighted by pop_weight, and this file is not weighted." in said and not files.read_meta(second)["weight"]


def test_no_offer_where_it_is_the_same_file_over_again(shelf):  # noqa: F811
    files, opened = shelf
    d = month(80, 5)
    first = opened("November", d)
    change(files, first, ("autorecode", {"vars": ["Age"], "into": "Age_n"}), ("compute", {"target": "Miles", "expr": "Km / 1.609"}))
    look = lambda i: later.worked_on(files, files.read_meta(i))  # noqa: E731
    assert look(opened("November again", d)) is None
    assert look(opened("Saved from Tally", frame(files, first).iloc[:50])) is None
    assert look(opened("December", month(70, 6)))["changes"] == 2


def test_a_report_repeated_makes_what_it_needs_first(client):  # noqa: F811
    put = lambda name, d: upload(client, d, f"{name}.csv")["id"]  # noqa: E731
    first, second, third = put("November", month(80, 5)), put("December", month(70, 6)), put("January", month(60, 7))
    do = lambda i, **o: client.post(f"/files/{i}/transform", json=o)  # noqa: E731
    assert do(first, op="compute", target="Miles", expr="Km / 1.609").status_code == 200
    for spec in ({"slots": {"vars": ["Miles"]}, "options": {}}, {"slots": {"vars": ["Km"]}, "options": {}}):
        assert client.post(f"/files/{first}/run", json={"procedure": "descriptives", "spec": spec}).status_code == 200
    done = client.post(f"/files/{second}/output/replay", json={"from": first}).json()
    assert len(done["results"]) == 2 and not done["skipped"] and done["say"] == "The change made to November is made here too." and done["file"]["can_undo"]
    # A file with work of its own is left as it is, and what it lacks is said.
    do(third, op="compute", target="Far", expr="Km > 10")
    done = client.post(f"/files/{third}/output/replay", json={"from": first}).json()
    assert len(done["results"]) == 1 and "Miles" in done["skipped"][0]["reason"] and "file" not in done


def test_a_wave_put_below_a_file_worked_on_has_the_same_done_to_it(shelf):  # noqa: F811
    files, opened = shelf
    d = month(70, 6)
    d.loc[3, "Age"] = "Under 18"
    first, second = opened("November", month(80, 5)), opened("December", d)
    change(files, first, *[w for w in WORK if w[0] != "delete_variables"])
    look = waves.look(files, files.read_meta(first), {"other": second, "how": "add_cases", "mark": "wave", "here": "November", "there": "December"})
    assert look["rows"] == 150 and not look["asks"], look
    assert look["notes"][0].startswith(f"The {len(WORK) - 2} changes you made here are made to the added cases too. One could not be: “"), look["notes"]
    assert "numbers there are given again, in order." in look["notes"][0] and not any("missing for the added cases: Used" in n for n in look["notes"])
    was = files.read_meta(first)
    out = apply(files, first, "merge", {"other": second, "how": "add_cases", "mark": "wave", "here": "November", "there": "December"})
    got = frame(files, first)
    assert "made to the added cases too" in out["say"] and len(got) == 150
    ages = {float(c): w for c, w in var(files, first, "Age_n")["values"].items()}
    assert [ages[c] for c in sorted(ages)] == ["Under 18", "18-24", "25-44", "45-64", "65+"] and got["Age_n"].map(ages).tolist() == got["Age"].tolist()
    new = got.iloc[80:]
    assert new["Distance"].notna().all() and new["Km_band"].notna().all() and new["Wish_sorted"].notna().any() and new["Used_Bus"].notna().any()
    z = next(n for n in got if n not in frame(files, second) and n.startswith("Z") or n.endswith("_z") or n.lower().startswith("z"))
    assert got[z].iloc[:80].notna().all() and new[z].isna().all(), "a z score goes by all of a file"
    files.undo(first)
    assert files.read_meta(first)["variables"] == was["variables"]


def test_a_third_wave_is_not_told_that_the_second_could_not_be_added_again(shelf):  # noqa: F811
    files, opened = shelf
    ids = [opened(n, month(60, i)) for i, n in enumerate(("October 2026", "November 2026", "December 2026"), 20)]
    change(files, ids[0], WORK[0], WORK[1])
    apply(files, ids[0], "merge", {"other": ids[1], "how": "add_cases", "mark": "wave", "here": "October 2026", "there": "November 2026"})
    said = apply(files, ids[0], "merge", {"other": ids[2], "how": "add_cases", "mark": "wave", "there": "December 2026"})["say"]
    assert "The 2 changes you made here are made to the added cases too." in said and "could not" not in said
    fresh = opened("January 2027", month(60, 30))
    said = apply(files, fresh, "same_work", {"other": ids[0]})["say"]
    assert said.startswith("2 changes made to October 2026 are made here too.") and "could not" not in said


def test_nothing_is_done_to_a_wave_whose_numbers_mean_something_else(shelf):  # noqa: F811
    files, opened = shelf
    here = {"Happy": {"values": {str(i): w for i, w in enumerate(["Very bad", "Bad", "Neither", "Good", "Very good"], 1)}}}
    there = {"Happy": {"values": {str(i): w for i, w in enumerate(["Very good", "Good", "Neither", "Bad", "Very bad"], 1)}}}
    first = files.adopt("a", month(80, 5), here, {"kind": "upload"}, dates=True)["id"]
    second = files.adopt("b", month(70, 6), there, {"kind": "upload"}, dates=True)["id"]
    change(files, first, ("recode", {"vars": ["Happy"], "into": ["Glad"], "rules": [{"from": {"lo": 4, "hi": 5}, "to": 1}, {"from": "else", "to": 0}]}))
    assert later.worked_on(files, files.read_meta(second)) is None
    assert later.with_this_work(files, files.read_meta(first), files.read_meta(second)) is None
    apply(files, first, "merge", {"other": second, "how": "add_cases"})
    assert frame(files, first)["Glad"].iloc[80:].isna().all()


def test_a_spelling_chosen_one_month_is_the_one_the_next(shelf):  # noqa: F811
    files, opened = shelf
    a, b = month(60, 5), month(60, 6)
    a["Best"] = ["The speaker", "The speakers", "The speaker", "Lunch"] * 15
    b["Best"] = ["The speakers", "the speakers", "The speaker", "Networking"] * 15
    first = opened("November", a)
    change(files, first, ("tidy_text", {"vars": ["Best"], "slips": True}))
    here = set(frame(files, first)["Best"])
    second, third = opened("December", b), opened("December too", b)
    apply(files, second, "same_work", {"other": first})
    assert set(frame(files, second)["Best"]) == {"The speaker", "Networking"} and here == {"The speaker", "Lunch"}
    apply(files, first, "merge", {"other": third, "how": "add_cases"})
    assert set(frame(files, first)["Best"]) == {"The speaker", "Lunch", "Networking"}


def headed(files, i, name: str, words: str) -> tuple:
    """A name typed over the heading of a variable, as in the table."""
    return "cells", {"heading": {"column": [v["name"] for v in files.read_meta(i)["variables"]].index(name), "name": words}}


@pytest.mark.parametrize("how", ["over the heading", "in the Variables view"])
def test_what_goes_by_a_variable_renamed_since_goes_by_its_new_name(shelf, how):  # noqa: F811
    """The next month came out unweighted and with a filter on nothing, and
    not a word of it, where the new name was typed over a heading (#521)."""
    files, opened = shelf
    first, second, third = opened("October", month(80, 5)), opened("November", month(70, 6)), opened("December", month(60, 7))
    change(files, first, ("split_answers", {"vars": ["Used"]}), ("select", {"mode": "filter", "expr": 'any(Age, "18-24", "65+")'}), ("weight", {"var": "Km"}), ("split", {"vars": ["Happy"]}))
    one = files.read_meta(first)["sets"][0]["vars"][0]
    for name, words, called in (("Age", "Age group", "Age_group"), ("Km", "How far", "How_far"), ("Happy", "Glad", "Glad"), (one, "First way", "First_way")):
        change(files, first, headed(files, first, name, words) if how == "over the heading" else ("variable", {"name": name, "rename": called, "label": words if words != called else ""}))
    change(files, first, ("compute", {"target": "Miles", "expr": "How_far / 1.609"}))
    was = files.read_meta(first)
    assert was["weight"] == "How_far" and was["filter"]["expr"] == 'any(Age_group, "18-24", "65+")' and was["split"] == ["Glad"] and "First_way" in was["sets"][0]["vars"]
    for after, to in ((first, second), (second, third)):
        said = apply(files, to, "same_work", {"other": after})["say"]
        assert "could not be" not in said and "not weighted" not in said, said
        now = files.read_meta(to)
        assert (now["weight"], now["filter"], now["split"], [s["vars"] for s in now["sets"]]) == (was["weight"], was["filter"], was["split"], [s["vars"] for s in was["sets"]])
        assert [(v["name"], v["label"]) for v in now["variables"]] == [(v["name"], v["label"]) for v in was["variables"]]
        assert var(files, to, "Age_group")["label"] == "Age group"
    result = run("descriptives", {"slots": {"vars": ["Miles"]}, "options": {}}, files, files.read_meta(second))
    assert result["context"]["weight"] and result["context"]["filter"]


def test_a_later_download_goes_by_the_new_heading_as_well(shelf):  # noqa: F811
    files, opened = shelf
    first, later_on = opened("Survey", people(60)), opened("Survey again", people(90))
    change(files, first, ("weight", {"var": "Km"}), headed(files, first, "Km", "How far"), ("compute", {"target": "Miles", "expr": "How_far / 1.609"}))
    apply(files, first, "later", {"other": later_on})
    now = files.read_meta(first)
    assert now["rows"] == 90 and now["weight"] == "How_far" and var(files, first, "How_far")["label"] == "How far"
    got = frame(files, first)
    assert (got["Miles"] - people(90)["Km"] / 1.609).abs().max() < 1e-9


def test_a_heading_that_keeps_its_name_keeps_its_words(shelf):  # noqa: F811
    """Only the words of it change, and those are done again too."""
    files, opened = shelf
    first, second = opened("October", month(80, 5).rename(columns={"Km": "How far?"})), opened("November", month(70, 6).rename(columns={"Km": "How far?"}))
    name = next(v["name"] for v in files.read_meta(first)["variables"] if v["name"].startswith("How"))
    change(files, first, headed(files, first, name, "How far!"))
    said = apply(files, second, "same_work", {"other": first})["say"]
    assert said == "The change made to October is made here too."
    assert var(files, second, name)["label"] == var(files, first, name)["label"]


def test_a_heading_already_there_is_told_of(shelf):  # noqa: F811
    files, opened = shelf
    first, second = opened("October", month(80, 5)), opened("November", month(70, 6).assign(Distance=1.0))
    change(files, first, ("weight", {"var": "Happy"}), headed(files, first, "Km", "Distance"))
    said = apply(files, second, "same_work", {"other": first})["say"]
    assert "One could not be: “Km renamed Distance”" in said, said
    assert sorted(frame(files, second)) == sorted([*month(70, 6), "Distance"]) and files.read_meta(second)["weight"] == "Happy"
