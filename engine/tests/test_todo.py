# SPDX-License-Identifier: Apache-2.0
"""Tasks not done, sales that may not come, and marks that count for more
than others: three lists whose question is not the average."""

from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, todo, transforms

TODAY = pd.Timestamp(dt.date.today())


def told(s, goal, slots, kind):
    return next((c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == kind), None)


def tasks(**more) -> pd.DataFrame:
    days = [TODAY + pd.Timedelta(days=(i - 30) * 3) for i in range(60)]
    return pd.DataFrame({"Task": [f"Task {i}" for i in range(60)], "Owner": ["Ana", "Ben", "Cat"] * 20, "Due date": days, "Status": ["Complete", "In progress", "Not started", "Cancelled"] * 15, **more})


@pytest.mark.parametrize("label, kind, answers, over", [
    ("Status", "text", ["Complete", "In progress", "Cancelled"], ["Complete", "Cancelled"]), ("Status", "text", ["Paid", "Unpaid", "Partly paid"], ["Paid"]), ("Returned", "text", ["Yes", "No"], ["Yes"]),
    ("% complete", "number", [0.0, 50.0, 100.0], [100.0]), ("Progress (%)", "number", [0.0, 0.5, 1.0], [1.0]), ("Status", "text", ["Married", "Single"], []), ("Colour", "text", ["Done", "Red"], []),
    ("Status", "text", ["Complete", "Closed"], []), ("Humidity (%)", "number", [10.0, 100.0], []), ("Status", "text", ["Not complete", "Incomplete"], [])])
def test_which_answers_say_it_is_done(label, kind, answers, over):
    assert todo.finished({"name": label, "label": label, "type": kind}, answers) == over


@pytest.mark.parametrize("goal, slots, then", [("describe", {"vars": ["Due_date"]}, {"vars": ["overdue"]}), ("groups", {"outcome": ["Due_date"], "groups": ["Owner"]}, {"outcome": ["overdue"]})])
def test_what_is_overdue_today(files, goal, slots, then):
    s, d = Study(files, tasks()), tasks()
    k = int(((d["Due date"] < TODAY) & ~d["Status"].isin(["Complete", "Cancelled"])).sum())
    c = told(s, goal, slots, "overdue")
    assert c["text"].startswith(f"{k} of these 60 have a day before today under Due date, and do not say “Complete” or “Cancelled” under Status.") and c["fills"] == then and c["fix"]["finished"] == ["Complete", "Cancelled"]
    out = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])
    assert files.read_frame(out["meta"])["overdue"].sum() == k and out["say"].startswith(f"overdue made: {k} of 60 cases were due before ")
    made = next(v for v in out["meta"]["variables"] if v["name"] == "overdue")
    assert made["label"].startswith("Overdue on ") and made["values"] == {"1": "Yes", "0": "No"}
    s.meta = out["meta"]
    assert not told(s, goal, slots, "overdue"), "made already"


def test_nothing_is_called_overdue_where_nobody_can_tell(files):
    ask = lambda d: told(Study(files, d), "describe", {"vars": ["Due_date"]}, "overdue")
    assert not ask(tasks().drop(columns="Status")), "nothing says what is done"
    assert not ask(tasks(Paid=["Yes", "No"] * 30)), "two things do"
    assert not ask(tasks().assign(**{"Due date": TODAY + pd.Timedelta(days=5)})), "none is due yet"
    assert not ask(tasks(**{"Completed on": TODAY})), "the day it was done says whether it was on time"


def test_overdue_as_of_the_day_given_and_what_it_will_not_take(files):
    s = Study(files, tasks(**{"% complete": [0, 50, 100] * 20}))
    do = lambda **o: transforms.apply(files, s.meta["id"], "overdue", {"due": "Due_date", "status": "complete", "finished": [100], **o})
    assert files.read_frame(do(on="2000-01-01", into="then")["meta"])["then"].sum() == 0
    assert files.read_frame(do(on="2999-01-01", into="one_day")["meta"])["one_day"].sum() == 40
    for wrong in ({"finished": []}, {"finished": None}, {"due": "Owner"}, {"status": "Due_date"}, {"on": "one day"}, {"finished": ["all"]}):
        with pytest.raises(transforms.Problem):
            do(**wrong)


def test_a_sale_that_may_not_come_is_not_all_counted(files):
    d = pd.DataFrame({"Deal": [f"D{i}" for i in range(40)], "Owner": ["Sam", "Jo"] * 20, "Value (£)": [1000 + 137 * i for i in range(40)], "Probability (%)": [10, 50, 90, 25] * 10})
    s = Study(files, d)
    c = told(s, "describe", {"vars": ["Value"]}, "by_its_chance")
    held = files.read_frame(s.meta)
    s.meta = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])["meta"]
    out, name = files.read_frame(s.meta), c["becomes"]
    assert out[name].sum() == pytest.approx((held["Value"] * held["Probability"]).sum() / 100)
    assert f"£{out[name].sum():,.0f}" in c["text"] and next(v for v in s.meta["variables"] if v["name"] == name)["label"] == "Expected value (£)"
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": [name], "by": ["Owner"]})[0]
    assert first["procedure"] == "means" and "adds up to" in first["why"]
    assert not told(s, "describe", {"vars": [name]}, "by_its_chance") and not told(s, "describe", {"vars": ["Value"]}, "by_its_chance"), "made already"
    assert not told(Study(files, d.rename(columns={"Probability (%)": "Discount (%)"})), "describe", {"vars": ["Value"]}, "by_its_chance")


def bids() -> pd.DataFrame:
    return pd.DataFrame([{"Bidder": b, "Assessor": a, "Criterion": c, "Weight": w, "Score": 1 + (i * 3 + j + k * 2) % 5}
                         for i, b in enumerate(["Alpha", "Beta", "Gamma"]) for j, a in enumerate(["AB", "CD", "EF"]) for k, (c, w) in enumerate([("Quality", 50), ("Price", 30), ("Social value", 20)])])


def test_quality_counts_for_half(files):
    s, d = Study(files, bids()), bids()
    c = told(s, "groups", {"outcome": ["Score"], "groups": ["Bidder"]}, "by_its_weight")
    assert "50% for “Quality” and 20% for “Social value”" in c["text"]
    s.meta = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])["meta"]
    out = files.read_frame(s.meta).groupby("Bidder")[c["becomes"]].mean()
    for b, g in d.groupby("Bidder"):
        assert out[b] == pytest.approx((g["Score"] * g["Weight"]).sum() / g["Weight"].sum())
    assert not told(s, "groups", {"outcome": ["Score"], "groups": ["Bidder"]}, "by_its_weight")
    uneven = d.drop(index=0)
    assert not told(Study(files, uneven), "groups", {"outcome": ["Score"], "groups": ["Bidder"]}, "by_its_weight"), "the average would not be the weighted one"
    assert not told(Study(files, d.assign(Weight=range(27))), "groups", {"outcome": ["Score"], "groups": ["Bidder"]}, "by_its_weight"), "a weight for each row is another thing"


def test_spending_by_quarter_is_added_up_beside_a_budget_and_question_one_is_not(files):
    d = pd.DataFrame({"Area": ["A", "B"] * 15, **{f"Q{q}": [900 + 31 * i * q for i in range(30)] for q in (1, 2, 3, 4)}, "Budget": [4000 + 90 * i for i in range(30)]})
    asked = ["Q1", "Q2", "Q3", "Q4"]
    s = Study(files, d)
    assert "add up to" in chooser.suggest_tried(files, s.meta, "describe", {"vars": asked, "by": ["Area"]})[0]["why"]
    s = Study(files, d.drop(columns="Budget"))
    assert "add up to" not in chooser.suggest_tried(files, s.meta, "describe", {"vars": asked, "by": ["Area"]})[0]["why"]


def test_next_months_list_goes_by_its_own_day(files, monkeypatch):
    """What was overdue in December, done again to January's list, is what is overdue in January."""
    from tally_engine import later

    class December(dt.date):
        @classmethod
        def today(cls):
            return dt.date(2025, 12, 1)

    rows = lambda days: pd.DataFrame({"Task": [f"T{i}" for i in range(20)], "Due date": pd.date_range("2025-11-20", periods=20), "Status": ["Done", "Open"] * 10})
    first, second, third = (files.adopt(n, rows(0), {}, {"kind": "upload"})["id"] for n in ("December", "January", "Kept"))
    with monkeypatch.context() as m:
        m.setattr(later.dt, "date", December)
        out = transforms.apply(files, first, "overdue", {"due": "Due_date", "status": "Status", "finished": ["Done"], "on": "2025-12-01", "into": "late"})
    assert files.read_frame(out["meta"])["late"].sum() == 5 and out["meta"]["steps"][-1]["o"]["today"]
    now = transforms.apply(files, second, "same_work", {"other": first})["meta"]
    assert files.read_frame(now)["late"].sum() == 10
    assert next(v for v in now["variables"] if v["name"] == "late")["label"] == f"Overdue on {TODAY.day} {TODAY:%b %Y}"
    # a day somebody chose is that day, whatever the list
    transforms.apply(files, first, "overdue", {"due": "Due_date", "status": "Status", "finished": ["Done"], "on": "2025-11-25", "into": "then"})
    now = transforms.apply(files, third, "same_work", {"other": first})["meta"]
    assert files.read_frame(now)["then"].sum() == 2 and next(v for v in now["variables"] if v["name"] == "then")["label"] == "Overdue on 25 Nov 2025"
