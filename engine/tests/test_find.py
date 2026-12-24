# SPDX-License-Identifier: Apache-2.0
"""Find in the data (#403), held against reading every cell."""

import numpy as np
import pandas as pd
import pytest
from test_engine import client  # noqa: F401  (client is a fixture)

from tally_engine import find, transforms
from tally_engine.datasets import Problem, json_value


@pytest.fixture
def held(study):
    rng = np.random.default_rng(3)
    n = 400
    df = pd.DataFrame({
        "id": 80000.0 + np.arange(n), "town": rng.choice(["Leeds", "York", "New York", None], n), "agree": rng.choice([1.0, 2.0, 3.0, np.nan], n),
        "score": rng.normal(5, 1, n).round(3), "seen": pd.to_datetime("2026-01-01") + pd.to_timedelta(rng.integers(0, 60, n), "D")})
    return study(df, known={"agree": {"values": {"1": "Disagree", "2": "Neither", "3": "Agree"}}, "score": {"decimals": 1}})


def by_hand(s, text, order=None):
    """Every cell that shows or holds it, read one by one."""
    df, out = s.files.read_frame(s.meta), []
    order = range(len(df)) if order is None else order
    for r, at in enumerate(order):
        for c, v in enumerate(s.meta["variables"]):
            x = json_value(df.iloc[at, c])
            if x is None:
                continue
            words = [str(x)] if v["type"] != "number" else []
            words += [v["values"][k] for k in v["values"] if v["type"] == "number" and float(k) == x]
            hit = any(text.lower() in w.lower() for w in words)
            if v["type"] == "number":
                try:
                    hit = hit or x == float(text) or f"{x:.{v['decimals']}f}" == f"{float(text):.{v['decimals']}f}" and round(float(text), v["decimals"]) == float(text)
                except ValueError:
                    pass
            if hit:
                out.append((r, c))
    return out


def walk(s, text, go="next", **o):
    """From one find to the next until it comes round, starting before the first or after the last."""
    got, at = [], {"row": 0, "column": 0} if go == "next" else {"row": s.meta["rows"] - 1, "column": len(s.meta["variables"]) - 1}
    r = find.find(s.files, s.meta, {"text": text, "from": at, "go": "here" if go == "next" else "back", **o})
    while r["total"] and len(got) < r["total"]:
        got.append((r["row"], r["column"]))
        assert r["nth"] == (len(got) if go == "next" else r["total"] - len(got) + 1)
        r = find.find(s.files, s.meta, {"text": text, "from": {"row": r["row"], "column": r["column"]}, "go": go, **o})
    assert not r["total"] or (r["round"] and (r["row"], r["column"]) == got[0])
    return got


@pytest.mark.parametrize("text", ["york", "Agree", "disagree", "2", "80123", "4.9", "2026-01-1", "5", "nobody", "e"])
def test_next_goes_through_every_place_in_the_order_shown(held, text):
    want = by_hand(held, text)
    assert walk(held, text) == want
    if want and (held.meta["rows"] - 1, 4) not in want:
        assert walk(held, text, go="back") == want[::-1]


def test_a_sorted_view_is_searched_in_its_order(held):
    order = held.files.case_order(held.meta, "score", True)
    assert walk(held, "york", sort=3, desc=True) == by_hand(held, "york", order)
    got = find.find(held.files, held.meta, {"text": "80123", "sort": 3, "desc": True, "go": "here"})
    assert (got["case"], int(order[got["row"]])) == (124, 123)
    assert find.find(held.files, held.meta, {"text": "#124", "sort": 3, "desc": True})["row"] == got["row"]


def test_one_variable_a_case_number_and_what_is_not_there(held):
    ask = lambda **o: find.find(held.files, held.meta, o)
    assert {c for _, c in walk(held, "2", column=2)} == {2}
    assert ask(text="#400", **{"from": {"row": 5, "column": 3}}) == {"row": 399, "column": 3, "case": 400}
    assert ask(text="nobody") == {"total": 0}
    for o, words in (({"text": " "}, "Type what"), ({"text": "#"}, "Type what"), ({"text": "#401"}, "the last is 400"), ({"text": "a", "column": 9}, "to look in"), ({"text": "a", "sort": -1}, "to sort by")):
        with pytest.raises(Problem, match=words):
            ask(**o)


def test_a_change_to_the_data_or_its_labels_is_looked_at_again(held):
    fid = held.meta["id"]
    look = lambda text: find.find(held.files, held.files.read_meta(fid), {"text": text, "go": "here"})
    near = round(float(held.files.read_frame(held.meta)["score"].iloc[0]), 1)
    assert look(str(near))["total"] > 1
    transforms.apply(held.files, fid, "syntax", {"text": "FORMATS score (F8.3)."})
    exact = held.files.read_frame(held.files.read_meta(fid))
    assert look(str(near))["total"] == int((exact.score == near).sum()), "shown to three decimals, 4.912 no longer reads as 4.9"
    before = look("Agree")["total"]
    transforms.apply(held.files, fid, "variable", {"name": "agree", "values": {"1": "No", "2": "Neither", "3": "Yes"}})
    assert before and look("Agree")["total"] == 0
    transforms.apply(held.files, fid, "cells", {"cells": [{"row": 7, "var": "town", "value": "Agreeton"}]})
    assert (look("Agree")["row"], look("Agree")["total"]) == (7, 1)


def test_too_many_places_are_said_not_kept(held, monkeypatch):
    monkeypatch.setattr(find, "MOST", 50)
    with pytest.raises(Problem, match="more than 50 places"):
        find.find(held.files, held.meta, {"text": "e"})


def test_over_the_wire(client):
    fid = client.post("/files/paste", json={"text": "town,n\nLeeds,1\nYork,2\n", "name": "towns"}).json()["file"]["id"]
    r = client.post(f"/files/{fid}/find", json={"text": "york", "from": {"row": 0, "column": "x"}})
    assert (r.status_code, r.json()) == (200, {"row": 1, "column": 0, "case": 2, "total": 1, "nth": 1, "round": False})
    assert client.post(f"/files/{fid}/find", json={"text": ""}).status_code == 400
