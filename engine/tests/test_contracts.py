# SPDX-License-Identifier: Apache-2.0
"""A register of contracts, a fleet of vans, planning applications and a
running log: what is wanted of a day something ends, of an amount for a year,
of a decision with conditions, and of a mileage."""

from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, expiry, transforms
from tally_engine.datasets import Problem

TODAY = pd.Timestamp(dt.date.today())


def told(s, goal, slots, kind):
    return next((c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == kind), None)


def contracts(shift: int = 0, **more) -> pd.DataFrame:
    n = 60
    return pd.DataFrame({"Contract ref": [f"C{1000 + i}" for i in range(n)], "Supplier": [f"Firm {'ABCDEFGHIJ'[i % 10]}" for i in range(n)], "Category": ["IT", "Waste", "Food"] * 20,
                         "Start date": [TODAY - pd.Timedelta(days=900 - i) for i in range(n)], "End date": [TODAY + pd.Timedelta(days=shift + (i - 30) * 20) for i in range(n)],
                         "Annual value (£)": [1000.0 * (i + 1) for i in range(n)], **more})


def test_contracts_that_end_in_the_next_three_months_and_which(files):
    s, d = Study(files, contracts()), contracts()
    c = told(s, "describe", {"vars": ["End_date"], "by": ["Category"]}, "in_date")
    assert c["text"].startswith("End date is the day each comes to an end.") and c["fix_label"] == "Work out which are still running"
    k = int(d["End date"].between(TODAY, TODAY + pd.DateOffset(months=3)).sum())
    way = c["ways"][0]
    assert way["fix_label"] == f"See the {k} that run out in the next 3 months" and way["fills"] == {"vars": ["End_date_soon"], "by": ["Category"]}
    out = transforms.apply(files, s.meta["id"], way["fix"]["op"], way["fix"])
    assert files.read_frame(out["meta"])["End_date_soon"].sum() == k and out["say"].startswith(f"End_date_soon made: {k} of 60 cases with a date run out from ")
    assert out["meta"]["variables"][-1]["label"].startswith("Ends from ")
    assert way["goal"] == "describe"
    found = chooser.suggest_tried(files, out["meta"], way["goal"], way["fills"])
    listed = found[0]
    assert listed["procedure"] == "case_list" and listed["best"] and [x["procedure"] for x in found if x["best"]] == ["case_list"], "the button said “See the ones”, so the list comes first"
    assert found[1]["procedure"] == "crosstabs", "and how many is still there to ask for"
    assert listed["slots"] == {"vars": ["Contract_ref", "Supplier", "Category", "End_date"], "only": ["End_date_soon"], "sort": ["End_date"]}
    made = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])["meta"]
    name = c["fix"]["into"][0]
    assert next(v for v in made["variables"] if v["name"] == name)["label"].startswith("Still running on ")
    over = next(x for x in chooser.suggest_tried(files, made, "describe", {"vars": [name]}) if x["procedure"] == "case_list")
    assert over["options"]["say"] == "no" and over["why"].startswith("Lists the 30 that are not, ")
    s.meta = made
    r = s.run("case_list", over["options"], **over["slots"])
    assert len(r.tables()[0]["rows"]) == 30 and "say “No” to Still running on " in r.sentences()[0]


def test_the_ones_that_run_out_are_listed_from_a_comparison_too(files):
    s = Study(files, contracts())
    way = told(s, "groups", {"outcome": ["End_date"], "groups": ["Category"]}, "in_date")["ways"][0]
    assert way["goal"] == "describe" and way["fills"] == {"vars": ["End_date_soon"], "by": ["Category"]}
    made = transforms.apply(files, s.meta["id"], way["fix"]["op"], way["fix"])["meta"]
    assert chooser.suggest_tried(files, made, way["goal"], way["fills"])[0]["procedure"] == "case_list"
    compared = chooser.suggest_tried(files, made, "groups", {"outcome": ["End_date_soon"], "groups": ["Category"]})
    assert compared[0]["procedure"] != "case_list", "somebody who asks how groups differ is still told that first"


def test_all_to_come_and_all_gone(files):
    c = told(Study(files, contracts(700)), "describe", {"vars": ["End_date"]}, "in_date")
    assert c is None, "none ends within three months either"
    c = told(Study(files, contracts(610)), "describe", {"vars": ["End_date"]}, "in_date")
    assert "and none has yet" in c["text"] and c["fix"]["op"] == "ends_within"
    assert not told(Study(files, contracts(-900)), "describe", {"vars": ["End_date"]}, "in_date")


@pytest.mark.parametrize("headings, ends", [
    (["Contract ref", "End date"], True), (["Lease end"], True), (["Supplier", "Finish date"], True), (["Project", "End date"], False), (["Contract type", "End date"], False),
    (["Employee", "Contract no", "End date"], False), (["Patient", "Start date", "End date"], False)])
def test_whose_end_it_is(headings, ends):
    among = [{"name": h, "label": h, "type": "date" if "nd" in h.lower().split()[-1] or "date" in h else "text"} for h in headings]
    assert expiry.comes_to_an_end(among[-1], among) == ends


@pytest.mark.parametrize("label, said", [("End date", "Ends from A to B"), ("Contract end date", "Contract ends from A to B"), ("MOT due", "MOT runs out from A to B"), ("Expiry date", "Runs out from A to B")])
def test_what_the_months_to_come_are_called(label, said):
    assert expiry.soon_named(label, "A", "B") == said


def test_what_is_paid_for_a_year_leaves_out_what_has_ended(files):
    s, d = Study(files, contracts()), contracts()
    c = told(s, "describe", {"vars": ["Annual_value"], "by": ["Category"]}, "already_ended")
    gone = d["End date"] < TODAY
    assert c["text"].startswith(f"30 of these 60 had ended before today, by End date, and £{d['Annual value (£)'][gone].sum():,.0f} of what Annual value adds up to is theirs.")
    s.meta = transforms.apply(files, s.meta["id"], "select", {"expr": c["fix"]["expr"]})["meta"]
    assert f"Added together, that is £{d['Annual value (£)'][~gone].sum():,.0f}." in s.run("descriptives", {"stats": ["mean", "sum"]}, vars=["Annual_value"]).plain()[0]
    assert not told(s, "describe", {"vars": ["Annual_value"]}, "already_ended"), "left out already"
    assert not told(Study(files, contracts().rename(columns={"Annual value (£)": "Total value (£)"})), "describe", {"vars": ["Total_value"]}, "already_ended"), "what a contract came to in all is spent"


def test_months_ahead_and_what_it_will_not_take(files):
    s = Study(files, contracts())
    for o, why in (({"var": "Supplier"}, "not a date"), ({"var": "End_date", "months": 0.5}, "between 1 and 120"), ({"var": "End_date", "months": "soon"}, "between 1 and 120"), ({"var": "End_date", "on": "soon"}, "as a date")):
        with pytest.raises(Problem, match=why):
            transforms.apply(files, s.meta["id"], "ends_within", o)


def test_approved_with_conditions_is_approved_and_pending_is_no_decision(files):
    d = pd.DataFrame({"Decision": (["Approved"] * 3 + ["Approved with conditions"] * 2 + ["Refused"] * 2 + ["Pending"]) * 20, "Ward": ["North", "South"] * 80})
    s = Study(files, d)
    c = told(s, "groups", {"outcome": ["Decision"], "groups": ["Ward"]}, "one_answer")
    assert c["fix_label"] == "“Approved”, with conditions or without, yes or no" and "“Pending” is not decided yet, and is left out." in c["text"]
    assert [w["fix_label"] for w in c["ways"]] == ["“Approved with conditions”, yes or no", "“Refused”, yes or no"]
    out = transforms.apply(files, s.meta["id"], "recode", {k: v for k, v in c["fix"].items() if k != "op"})["meta"]
    got = files.read_frame(out)[c["becomes"]]
    assert got.value_counts().to_dict() == {"Yes": 100, "No": 40} and got.isna().sum() == 20
    assert "Refused" not in str(told(s, "groups", {"outcome": ["Ward"], "groups": ["Decision"]}, "not_a_group")), "what was decided, and nobody who would not say"
    # Pending beside colours is an answer like any other.
    s = Study(files, d.assign(Decision=d["Decision"].replace({"Approved": "Red", "Approved with conditions": "Blue", "Refused": "Green"})))
    assert len(told(s, "groups", {"outcome": ["Decision"], "groups": ["Ward"]}, "one_answer")["ways"]) == 3


def test_a_van_s_mileage_is_not_added_up_and_a_runner_s_distance_is(files):
    n = 40
    van = pd.DataFrame({"Registration": [f"AB{i:02d} CDE" for i in range(n)], "Mileage": [20_000 + 971 * i for i in range(n)], "MOT due": [TODAY + pd.Timedelta(days=9 * i) for i in range(n)]})
    first = lambda d, name: chooser.suggest_tried(files, Study(files, d).meta, "describe", {"vars": [name]})[0]["why"]
    assert "added up" not in first(van, "Mileage") and "added up" in first(van.drop(columns=["Registration", "MOT due"]).assign(Driver="A"), "Mileage")
    runs = pd.DataFrame({"Date": [TODAY - pd.Timedelta(days=3 * i) for i in range(n)], "Distance (km)": [5 + i / 10 for i in range(n)]})
    assert "added up" in first(runs, "Distance_km") and "added up" not in first(runs.drop(columns="Date").assign(Home="A"), "Distance_km")
