# SPDX-License-Identifier: Apache-2.0
"""Which ones they are: a line for each case, in the order asked for, with
nothing of any of them told to a connected assistant."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from conftest import Study, data, run_shown
from test_compare import KNOWN
from test_todo import tasks

from tally_engine import assistant, chooser, transforms
from tally_engine.datasets import Problem


def rows(result):
    t = result.tables()[0]
    return t["columns"], [[r[c["key"]] for c in t["columns"]] for r in t["rows"]]


def test_the_ones_that_say_yes_in_the_order_asked(study):
    s = study(data("study"), known=KNOWN)
    df = data("study")
    r = s.run("case_list", {"order": "down", "most": 500}, vars=["age", "region"], only=["satisfied"], sort=["score1"])
    want = df[df["satisfied"] == 1].sort_values("score1", ascending=False, kind="stable")
    cols, got = rows(r)
    assert [c["label"] for c in cols][0] == "Case" and [x[0] for x in got] == [i + 1 for i in want.index]
    assert [x[1] for x in got] == [None if pd.isna(x) else x for x in want["age"]]
    assert r.sentences()[0].startswith(f"{len(want)} of the {len(df)} cases (") and "%) say “" in r.sentences()[0]


def shelves(n=60):
    return pd.DataFrame({"Item": [f"Item {i}" for i in range(n)], "Order number": range(10482, 10482 + n), "Orders": [i * 100 for i in range(n)], "Cost (£)": [i * 2.5 for i in range(n)],
                         "Need": ["High", "Low", "Medium"] * (n // 3), "Low stock": ["Yes", "No", "No"] * (n // 3), "Came": pd.date_range("2026-01-01", periods=n), "Seen": pd.date_range("2026-01-01 09:30", periods=n)})


def test_each_is_written_as_a_reader_would(files):
    s = Study(files, shelves())
    names = [v["name"] for v in s.meta["variables"]]
    cols, got = rows(s.run("case_list", {"most": 3}, vars=names))
    assert [c["format"] for c in cols] == ["year", "text", "year", "int", "num2", "text", "text", "text", "text"]
    assert got[1] == [2, "Item 1", 10483, 100, 2.5, "Low", "No", "2 Jan 2026", "2 Jan 2026 09:30"]


@pytest.mark.parametrize("sort, order, first", [("Item", "up", ["Item 0", "Item 1", "Item 2", "Item 3"]), ("Item", "down", ["Item 59", "Item 58", "Item 57", "Item 56"]),
                                                ("Need", "up", ["Item 1", "Item 4", "Item 7", "Item 10"]), ("Need", "down", ["Item 0", "Item 3", "Item 6", "Item 9"]), ("Came", "down", ["Item 59", "Item 58", "Item 57", "Item 56"])])
def test_words_go_in_the_order_they_mean(files, sort, order, first):
    r = Study(files, shelves()).run("case_list", {"most": 4, "order": order}, vars=["Item"], sort=[sort])
    assert [x[1] for x in rows(r)[1]] == first and r.notices()[0].startswith(f"The first 4 of 60 are listed, in the order of {sort}.")


def test_the_lines_of_python_list_the_same(files):
    df = shelves()
    s = Study(files, df)
    names = {v["label"] or v["name"]: v["name"] for v in s.meta["variables"]}
    held = df.rename(columns=names)
    for sort in ("Item", "Need", "Came"):
        r = s.run("case_list", {"most": 5, "order": "down"}, vars=["Item"], only=["Low_stock"], sort=[sort])
        said = run_shown(r.result["code"], held.copy())
        assert [x for x in str(said).split() if x.isdigit() and x != "0"], said
        assert "Item 5" not in r.result["code"], "no case's name is in the lines"


def test_none_and_what_is_no_yes_or_no(files):
    s = Study(files, shelves().assign(**{"Low stock": ["No"] * 60}))
    r = s.run("case_list", vars=["Item"], only=["Low_stock"])
    assert r.sentences() == ["None of the 60 cases say “Yes” to Low stock, so there is nothing to list."] and not r.tables()
    with pytest.raises(Problem, match="Need is not a yes or no"):
        s.run("case_list", vars=["Item"], only=["Need"])


def test_it_says_so_when_it_names_people(files):
    who = [f"{a} {b}" for a in ("Ana", "Ben", "Cat", "Dev", "Eve", "Fay") for b in ("Smith", "Hall", "Wood", "Khan", "Lowe", "Pike", "Reid", "Shaw", "Todd", "Vane")]
    s = Study(files, shelves().assign(**{"Full name": who, "Date of birth": pd.date_range("1960-01-01", periods=60, freq="150D")}))
    warns = s.run("case_list", vars=["Item", "Full_name", "Date_of_birth"]).notices()
    assert any("This lists people one by one, with Full name and Date of birth." in w for w in warns)
    assert not any("people" in w for w in s.run("case_list", vars=["Item", "Need"]).notices())


def test_an_assistant_is_told_how_many_and_never_which(files):
    s = Study(files, shelves())
    result = s.run("case_list", {"order": "down"}, vars=["Item", "Order_number", "Came"], only=["Low_stock"], sort=["Item"]).result
    given = json.dumps(assistant.summary_of(result), ensure_ascii=False)
    assert "20 of the 60 cases (33%) say “Yes” to Low stock" in given and "lists single cases, so it is not shared" in given
    assert not any(x in given for x in ("Item 5", "10539", "Jan 2026", "Feb 2026", '"rows"'))


@pytest.mark.parametrize("by", [[], ["Owner"]])
def test_the_guide_offers_it_once_they_are_counted(files, by):
    s = Study(files, tasks())
    fix = next(c for c in chooser.cautions(files, s.meta, "describe", {"vars": ["Due_date"]}) if c["kind"] == "overdue")["fix"]
    assert "case_list" not in [x["procedure"] for x in chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Status"], "by": by})]
    s.meta = transforms.apply(files, s.meta["id"], fix["op"], fix)["meta"]
    under = lambda proc, options=None, **slots: [x["run"] for x in s.run(proc, options, **slots).result.get("next") or [] if x["label"] == "List which ones they are"]
    counted = ("crosstabs", {"rows": ["overdue"], "cols": by}) if by else ("frequencies", {"vars": ["overdue"]})
    assert not under(counted[0], {"hide": 5}, **counted[1]), "a count that is kept from readers is not listed for them either"
    assert not under("frequencies", vars=["Status"])
    k = int(np.nansum(files.read_frame(s.meta)["overdue"]))
    found = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["overdue"], "by": by})
    second = found[1]
    assert found[0]["procedure"] != "case_list" and second["procedure"] == "case_list" and second["why"] == f"Lists the {k}, a line for each, so you can see which they are."
    assert second["slots"] == {"vars": ["Task", "Owner", "Due_date", "Status"], "only": ["overdue"], "sort": ["Due_date"]}
    if by:
        also = next(x for x in chooser.suggest_tried(files, s.meta, "groups", {"outcome": ["overdue"], "groups": by}) if x["procedure"] == "case_list")
        assert also["slots"] == second["slots"] and "refused" not in also
    assert under(counted[0], **counted[1]) == [{k: second[k] for k in ("procedure", "options", "slots")}]
    r = s.run("case_list", second["options"], **second["slots"])
    assert len(r.tables()[0]["rows"]) == k and r.sentences()[0].startswith(f"{k} of the 60 cases (") and "%) say “Yes” to Overdue on " in r.sentences()[0]
