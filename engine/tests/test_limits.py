# SPDX-License-Identifier: Apache-2.0
"""What each has beside what it may have: stock and its reorder level, a
speed and the limit, and money owed beside how many days late it is."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, limits, transforms
from tally_engine.textfiles import a_count, amounts_to_add


def shelves() -> pd.DataFrame:
    return pd.DataFrame({"Item": [f"Item {i}" for i in range(60)], "Category": ["Paper", "Ink", "Pens"] * 20, "In stock": [i * 7 % 90 for i in range(60)], "Reorder level": [20, 10, 40, 5] * 15})


def debts(late=None) -> pd.DataFrame:
    late = late if late is not None else [max(0, i * 11 % 150 - 30) for i in range(80)]
    return pd.DataFrame({"Customer": [f"{c} Ltd" for c in "ABCDEFGH"] * 10, "Days overdue": late, "Amount outstanding (£)": [100 + i * 3.5 for i in range(len(late))]})


def told(s, goal, slots, kind):
    return next((c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == kind), None)


@pytest.mark.parametrize("name, limit, side", [
    ("In stock", "Reorder level", "below"), ("Qty", "Re-order point", "below"), ("Stock on hand", "Minimum stock", "below"), ("Speed (mph)", "Speed limit (mph)", "above"), ("Nitrate mg/l", "Nitrate legal limit", "above"),
    ("Reading", "Limit", "above"), ("Booked", "Capacity", "above"), ("In stock", "Maximum stock", "above"),
    ("Max temp", "Min temp", ""), ("In stock", "Unit cost", ""), ("Score", "Time limit", ""), ("Lead", "Detection limit", ""), ("Age", "Reorder level", ""), ("Speed", "Nitrate limit", ""), ("Lead", "Lower confidence limit", "")])
def test_which_numbers_are_the_limit_of_which(name, limit, side):
    v, w = ({"name": n, "label": n, "type": "number"} for n in (name, limit))
    assert (limits.limit_of(v, [v, w]) or ("", ""))[1] == side
    assert limits.limit_of(w, [v, w]) is None, "a limit has none of its own"


@pytest.mark.parametrize("goal, slots, then", [
    ("describe", {"vars": ["In_stock"]}, ("vars", None)), ("describe", {"vars": ["In_stock", "Reorder_level"]}, ("vars", None)),
    ("groups", {"outcome": ["In_stock"], "groups": ["Category"]}, ("outcome", None)), ("repeated", {"measures": ["In_stock", "Reorder_level"]}, ("vars", "describe"))])
def test_what_is_at_its_reorder_level_is_offered(files, goal, slots, then):
    s = Study(files, shelves())
    c, d = told(s, goal, slots, "against_its_limit"), shelves()
    k = int((d["In stock"] <= d["Reorder level"]).sum())
    assert f"{k} of these 60 are at or below it" in c["text"] and c["fills"] == {then[0]: [c["becomes"]]} and c.get("goal") == then[1]
    out = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])
    made = next(v for v in out["meta"]["variables"] if v["name"] == c["becomes"])
    assert out["say"] == f"{c['becomes']} made: {k} of 60 cases have In stock at or below Reorder level."
    assert made["label"] == "In stock at or below Reorder level" and made["values"] == {"1": "Yes", "0": "No"}
    assert files.read_frame(out["meta"])[c["becomes"]].sum() == k
    s.meta = out["meta"]
    assert not told(s, goal, slots, "against_its_limit"), "made already"


def test_no_limit_is_spoken_of_where_nothing_or_everything_is_past_it(files):
    s = Study(files, shelves().assign(**{"In stock": [100 + i for i in range(60)]}))
    assert not told(s, "describe", {"vars": ["In_stock"]}, "against_its_limit")
    s = Study(files, shelves())
    assert not told(s, "describe", {"vars": ["In_stock", "Item"]}, "against_its_limit"), "something else is asked about too"


def test_a_limit_with_gaps_and_every_way_past_it(files):
    s = Study(files, pd.DataFrame({"Speed": [28.0, 30, 31, np.nan, 45], "Speed limit": [30.0, 30, 30, 30, np.nan]}))
    past = lambda how: transforms.apply(files, s.meta["id"], "past_limit", {"var": "Speed", "limit": "Speed_limit", "how": how, "into": how})
    out = past("above")
    assert out["say"].endswith("1 of 3 cases has Speed above Speed limit. 2 cases without both are left out.")
    assert files.read_frame(out["meta"])["above"].tolist()[:3] == [0, 0, 1] and files.read_frame(out["meta"])["above"].isna().sum() == 2
    assert [int(files.read_frame(past(h)["meta"])[h].sum()) for h in ("at_or_above", "below", "at_or_below")] == [2, 1, 2]
    for wrong in ({"var": "Speed"}, {"var": "Speed", "limit": "Speed"}, {"var": "Speed", "limit": "Speed_limit", "how": "near"}):
        with pytest.raises(transforms.Problem):
            transforms.apply(files, s.meta["id"], "past_limit", wrong)


@pytest.mark.parametrize("asked", ["Amount_outstanding", "Days_overdue"])
def test_debts_are_added_up_by_how_late_they_are(files, asked):
    s = Study(files, debts())
    c = told(s, "describe", {"vars": [asked]}, "how_overdue")
    assert c["fills"] == {"vars": ["Amount_outstanding"], "by": ["Days_overdue_banded"]}
    s.meta = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])["meta"]
    bands = next(v for v in s.meta["variables"] if v["name"] == "Days_overdue_banded")
    assert list(bands["values"].values()) == ["0", "1 to 30", "31 to 60", "61 to 90", "91 or more"]
    first = chooser.suggest_tried(files, s.meta, "describe", c["fills"])[0]
    assert first["procedure"] == "means" and "adds up to" in first["why"]
    assert not told(s, "describe", {"vars": [asked]}, "how_overdue"), "banded already"


def test_no_bands_where_nothing_is_very_late_or_nothing_is_owed(files):
    assert not told(Study(files, debts([i % 25 for i in range(80)])), "describe", {"vars": ["Amount_outstanding"]}, "how_overdue")
    s = Study(files, debts().rename(columns={"Amount outstanding (£)": "Fine (£)"}))
    assert not told(s, "describe", {"vars": ["Days_overdue"]}, "how_overdue")


def test_hours_in_a_log_are_added_up_and_those_of_a_contract_are_not(files):
    d = pd.DataFrame({"Volunteer": [f"Vol {i % 15}" for i in range(60)], "Date": pd.date_range("2026-01-05", periods=60, freq="2D"), "Hours": [1.5, 2, 2.5, 3, 4, 6] * 10})
    s = Study(files, d)
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Hours"]})[0]
    assert "added up" in first["why"]
    staff = Study(files, d.rename(columns={"Volunteer": "Employee", "Date": "Started"}).assign(Employee=[f"E{i}" for i in range(60)]))
    assert "added up" not in chooser.suggest_tried(files, staff.meta, "describe", {"vars": ["Hours"]})[0]["why"]


def test_parcels_and_goals_are_counts(files):
    for said in ("Parcels", "Home goals", "Goals scored", "Vouchers issued", "Meals"):
        assert a_count(said), said
    assert amounts_to_add("Travel claimed (£)") and amounts_to_add("Home goals") and not a_count("Goals of the project")
    s = Study(files, pd.DataFrame({"Parcels": [1, 2, 3] * 20}))
    assert s.meta["variables"][0]["measure"] == "scale"


def test_most_of_them_nothing_is_said_as_that(files):
    s = Study(files, pd.DataFrame({"Travel claimed (£)": [0.0] * 40 + [2.5, 3, 4, 8, 12, 15, 20, 22, 25, 30]}))
    assert "At least half the cases were £0.00, and a few high values pull the average up." in s.run("descriptives", vars=["Travel_claimed"]).plain()[0]


@pytest.mark.parametrize("took, target, is_it", [("Days taken", "Target days", True), ("Response time (mins)", "Target time (mins)", True), ("Hours to fix", "SLA hours", True), ("Turnaround days", "Days allowed", True),
                                                 ("Days taken", "Target hours", False), ("Days off", "Target days", False), ("Target days", "Days taken", False), ("Days taken", "Target", False)])
def test_how_long_it_took_beside_how_long_it_may(took, target, is_it):
    assert bool(limits.is_a_limit(target) and limits.of_this(took, target)) is is_it


def test_the_repairs_that_took_longer_than_their_target(files):
    s = Study(files, pd.DataFrame({"Priority": ["Urgent", "Routine"] * 20, "Days taken": [(i * 7) % 40 for i in range(40)], "Target days": [5, 28] * 20}))
    (said,) = [c for c in chooser.cautions(files, s.meta, "groups", {"outcome": ["Days_taken"], "groups": ["Priority"]}) if c["kind"] == "against_its_limit"]
    assert said["fix_label"] == "See which are above it" and "Days taken has Target days beside it" in said["text"]
