"""What was done to one file done to another with the same questions, as this
month's after last month's (engine/later.py, same_work)."""

from __future__ import annotations

import pytest
from test_engine import client, upload  # noqa: F401  (client is a fixture)
from test_later import WORK, change, frame, people, shelf, var  # noqa: F401  (shelf is a fixture)

from tally_engine import fresh, later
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
