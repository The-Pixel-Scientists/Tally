"""A result says when its file has moved on, and is run again in its place (fresh.py, issue #399)."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data
from test_bygroup import ran, report_on, tables
from test_engine import client, upload  # noqa: F401  (client is a fixture)
from test_sketch import RUNS, frame  # noqa: F401  (frame is a fixture)

from tally_engine import datasets, fresh, transforms
from tally_engine.procedures import run


def told(client, url):
    return client.get(f"{url}/output/changed").json()["changed"]


def change(client, url, **o):
    r = client.post(f"{url}/transform", json=o)
    assert r.status_code == 200, r.text


@pytest.fixture
def kept(client):
    url = report_on(client)
    means = ran(client, url, "means", vars=["score1"], by=["region"])
    counts = ran(client, url, "frequencies", vars=["gender"])
    return url, means["id"], counts["id"]


SINCE = "The file has changed since this was run: "


def test_a_change_the_result_does_not_use_leaves_it_alone(client, kept):
    url, *_ = kept
    assert told(client, url) == {}
    change(client, url, op="compute", target="double", expr="score2 * 2")
    change(client, url, op="cells", cells=[{"row": 0, "var": "score2", "value": 1}])
    change(client, url, op="sort", by=[{"var": "age", "dir": "desc"}])
    change(client, url, op="variable", name="score2", label="Second score")
    assert told(client, url) == {}


def test_each_change_that_matters_is_said_and_undo_takes_it_back(client, kept):
    url, means, counts = kept
    for o, says in (
        ({"op": "select", "expr": "age >= 30"}, {means: "the filter is now: age is 30 or more.", counts: "the filter is now: age is 30 or more."}),
        ({"op": "weight", "var": "wt"}, {means: "the weight is now wt.", counts: "the weight is now wt."}),
        ({"op": "split", "vars": ["clinic"]}, {means: "the file is now split by clinic.", counts: "the file is now split by clinic."}),
        ({"op": "base", "base": "asked"}, {counts: "percentages are now of everyone asked."}),
        ({"op": "cells", "cells": [{"row": 0, "var": "score1", "value": 1}]}, {means: "“score1” has other values."}),
        ({"op": "variable", "name": "region", "label": "Region", "values": {"1": "North", "2": "South", "3": "East", "4": "Wales"}}, {means: "“Region” has other labels."}),
        ({"op": "variable", "name": "region", "missing": [4]}, {means: "“Region” has other missing codes."}),
        ({"op": "delete_cases", "rows": [0]}, {means: "the file has 599 cases, and had 600.", counts: "the file has 599 cases, and had 600."}),
        ({"op": "delete_variables", "vars": ["gender"]}, {counts: "“gender” is no longer in the file."}),
    ):
        change(client, url, **o)
        assert told(client, url) == {k: SINCE + v for k, v in says.items()}, o
        assert client.post(f"{url}/undo").status_code == 200
        assert told(client, url) == {}, f"undone: {o}"


def test_the_same_values_with_other_cases_are_told(client, kept):
    url, means, _ = kept
    d = data("study")
    i = next(i for i in range(1, 600) if d.region[i] != d.region[0] and d.score1[i] != d.score1[0])
    change(client, url, op="cells", cells=[{"row": 0, "var": "region", "value": int(d.region[i])}, {"row": i, "var": "region", "value": int(d.region[0])}])
    assert told(client, url) == {means: SINCE + "the values are with other cases."}


def test_an_analysis_with_no_weighted_form_does_not_mind_the_weight(client):
    url = report_on(client)
    ranks = ran(client, url, "mann_whitney", vars=["score1"], by=["gender"])["id"]
    change(client, url, op="weight", var="wt")
    assert told(client, url) == {}
    change(client, url, op="weight", var="wt", kind="frequency")
    assert list(told(client, url)) == ([ranks] if client.get(url).json()["file"]["weight"] else [])


def test_run_again_keeps_the_place_and_what_the_person_wrote(client, kept):
    url, means, counts = kept
    quoted = client.get(f"{url}/output").json()["results"][1]
    chart = next(i for i, b in enumerate(quoted["blocks"]) if b["type"] == "chart")
    client.patch(f"{url}/output/{counts}", json={"note": "Mostly even."})
    client.patch(f"{url}/output/{counts}", json={"chart": chart, "edits": {"headline": "Even"}})
    client.post(f"{url}/output", json={"kind": "heading", "text": "Who"})
    change(client, url, op="select", expr="age >= 30")
    before = client.get(f"{url}/output").json()["results"]
    got = client.post(f"{url}/output/again", json={"ids": [means, counts]}).json()
    assert got["ran"] == 2 and got["skipped"] == [] and told(client, url) == {}
    after = client.get(f"{url}/output").json()["results"]
    assert after == got["results"] and [r["id"] for r in after] == [r["id"] for r in before]
    assert after[1]["note"] == "Mostly even." and after[1]["chart_edits"][str(chart)]["headline"] == "Even"
    assert after[1]["context"]["filter"] == "age >= 30"
    assert tables(after[1])[0]["rows"] == tables(ran(client, url, "frequencies", vars=["gender"]))[0]["rows"] != tables(before[1])[0]["rows"]

    client.patch(f"{url}/output/{counts}", json={"note": "Written since."})
    back = client.post(f"{url}/output/again", json={"undo": True}).json()["results"]
    assert tables(back[1])[0] == tables(before[1])[0] and back[1]["note"] == "Written since." and len(back) == 4
    assert set(told(client, url)) == {means, counts}
    assert client.post(f"{url}/output/again", json={"undo": True}).status_code == 404


def test_what_cannot_run_again_stays_and_says_why(client, kept):
    url, means, counts = kept
    change(client, url, op="delete_variables", vars=["gender"])
    got = client.post(f"{url}/output/again", json={"ids": [counts]}).json()
    assert got["ran"] == 0 and got["skipped"][0]["title"] == "Frequencies" and "gender" in got["skipped"][0]["reason"]
    assert [r["id"] for r in got["results"]] == [means, counts]
    assert client.post(f"{url}/output/again", json={"ids": []}).status_code == 400


def test_a_result_that_weights_the_file_is_not_out_of_date_for_it(client):
    url = report_on(client)
    r = ran(client, url, "rake", {"targets": [{"vars": ["gender"], "cells": [{"at": ["1"], "share": 60}, {"at": ["2"], "share": 40}]}]}, vars=["gender"])
    assert client.get(url).json()["file"]["weight"] and told(client, url) == {}, r


def test_results_kept_before_this_was_noted_still_tell_of_the_filter(client, kept, monkeypatch):
    url, means, _ = kept
    from tally_engine.fresh import changed

    item = client.get(f"{url}/output").json()["results"][0]
    item.pop("seen")
    meta = {**client.get(url).json()["file"], "filter": {"expr": "age > 3"}}
    assert changed(None, meta, item) == ["the filter is now: age is over 3"]


def told_by_order(files, frame, proc, spec):
    """What changes when the same cases stand in another order, and whether the result says it goes by the order."""
    slots, options = spec if isinstance(spec, tuple) else (spec, {})
    one, other = (Study(files, df).run(proc, options, **slots).result for df in (frame, frame.sample(frac=1, random_state=2).reset_index(drop=True)))

    def figures(x):
        return [y for v in (x.values() if isinstance(x, dict) else x) for y in figures(v)] if isinstance(x, (dict, list)) else [x]

    a, b = (figures([block for block in r["blocks"] if block["type"] == "table"]) for r in (one, other))
    close = len(a) == len(b) and all(x == y or (isinstance(x, float) and isinstance(y, float) and abs(x - y) <= 1e-5 * max(1, abs(x))) for x, y in zip(a, b))
    return not close, fresh._by_order(one)


@pytest.mark.parametrize("proc", RUNS)
def test_a_result_that_goes_by_the_order_of_the_cases_says_so(files, frame, proc):
    changes, says = told_by_order(files, frame, proc, RUNS[proc])
    assert says or not changes


def test_a_sort_is_told_only_where_it_matters(client):
    url = report_on(client)
    runs = ran(client, url, "runs_test", vars=["score1"])["id"]
    ran(client, url, "means", vars=["score1"], by=["region"])
    change(client, url, op="sort", by=[{"var": "score1", "dir": "asc"}])
    assert told(client, url) == {runs: SINCE + "the cases are in another order."}


def test_a_wide_file_is_opened_a_few_times_and_not_once_for_each_variable(tmp_path, monkeypatch):
    from tally_engine.procedures import run
    from tally_engine.storage import LocalStore

    files = datasets.Files(LocalStore(str(tmp_path)))
    df = pd.DataFrame(np.arange(6000.0).reshape(20, 300) % 7, columns=[f"q{i}" for i in range(300)])
    meta = files.adopt("wide", df.copy())
    opened, read = [], files.read_frame
    monkeypatch.setattr(files, "read_frame", lambda *a: opened.append(a) or read(*a))
    result = run("descriptives", {"slots": {"vars": list(df)}, "options": {}}, files, meta)
    fresh.note(files, meta, result)
    assert len(opened) < 12
    rows = next(b for b in result["blocks"] if b["type"] == "table")["rows"]
    assert [r["mean"] for r in rows] == pytest.approx(df.mean().tolist())
    assert len(result["seen"]["marks"]) == 300


def test_a_result_follows_a_variable_to_its_new_name(files):
    n = 90
    df = pd.DataFrame({"Q1": [["18-34", "35-54", "55 and over"][i % 3] for i in range(n)], "Q2": [float(i % 11) for i in range(n)], "Q3": [float((i * 7) % 5) for i in range(n)],
                       "Q4": [float((i * 3) % 5) for i in range(n)], "W": [1.0 + i % 3 for i in range(n)]})
    meta = files.adopt("a", df, {"Q2": {"label": "How far you came"}}, {"kind": "upload"}, dates=True)
    turn = lambda name, new: transforms.apply(files, meta["id"], "variable", {"name": name, "rename": new})["meta"]  # noqa: E731
    transforms.apply(files, meta["id"], "weight", {"var": "W"})
    meta = transforms.apply(files, meta["id"], "select", {"mode": "filter", "expr": "Q3 < 4"})["meta"]
    specs = {"means": {"slots": {"vars": ["Q2"], "by": ["Q1"]}, "options": {}},
             "reliability": {"slots": {"items": ["Q2", "Q3", "Q4"]}, "options": {"reverse": "Q3, Q4"}}}
    made = []
    for proc, spec in specs.items():
        r = run(proc, spec, files, meta)
        fresh.note(files, meta, r)
        made.append({**r, "id": proc})
    assert fresh.out_of_date(files, meta, made) == {}
    meta = turn("Q2", "Km")
    assert fresh.changed(files, meta, made[0]) == [], "it is named by its label"
    for old, new in (("Q1", "Zone"), ("Zone", "Ages"), ("Q3", "Aa"), ("W", "Weight")):
        meta = turn(old, new)
    assert meta["filter"]["expr"] == "Aa < 4" and next(v for v in meta["variables"] if v["name"] == "Ages")["called"] == ["Zone", "Q1"]
    assert fresh.changed(files, meta, made[0]) == ["Q1 is now called Ages", "Q3 is now called Aa", "W is now called Weight"]
    for r in made:
        now = fresh.by_its_names_now(r, meta)
        again = run(r["procedure"], now["spec"], files, meta)
        fresh.note(files, meta, again)
        assert fresh.changed(files, meta, again) == []
    assert now["spec"] == {"slots": {"items": ["Km", "Aa", "Q4"]}, "options": {**made[1]["spec"]["options"], "reverse": "Aa, Q4"}} and made[1]["spec"]["slots"]["items"][0] == "Q2"
    # Another variable with the old name is the one a result means, as far as anybody can tell, and one that could be either is left alone.
    assert fresh.names_now({"variables": [{"name": "Q1"}, {"name": "Ages", "called": ["Q1"]}]}, {"Q1"}) == {}
    assert fresh.names_now({"variables": [{"name": "B", "called": ["Q1"]}, {"name": "Ages", "called": ["Q1"]}]}, {"Q1"}) == {}


def test_a_filter_by_a_number_that_now_means_another_answer_is_said(files):
    df = pd.DataFrame({"Age": [["18-34", "35-54", "55 and over"][i % 3] for i in range(60)], "Km": [float(i) for i in range(60)]})
    meta = files.adopt("a", df, {}, {"kind": "upload"}, dates=True)
    do = lambda op, **o: transforms.apply(files, meta["id"], op, o)["say"]  # noqa: E731
    do("autorecode", vars=["Age"], replace=True)
    do("select", mode="filter", expr="Age = 1")
    assert "filter" not in do("compute", target="M", expr="Km / 1.6") and "filter" not in do("variable", name="Age", rename="Ages")
    assert "filter" not in do("variable", name="Ages", values={"1": "Under 35", "2": "35-54", "3": "55 and over"})
    said = do("recode", vars=["Ages"], replace=True, rules=[{"from": 1, "to": 3}, {"from": 3, "to": 1}, {"from": "else", "to": "copy"}])
    assert "The filter is still Ages = 1, and 1 in Ages is now “55 and over” and was “Under 35”, so check that it keeps the cases you want." in said
