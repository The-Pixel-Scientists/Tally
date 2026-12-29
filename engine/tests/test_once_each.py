# SPDX-License-Identifier: Apache-2.0
"""What an application asked for is on the row of each of the three people
who marked it, and was added up three times over without a word."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms
from tally_engine.datasets import Problem


def marks(**more) -> pd.DataFrame:
    rows = [(f"APP{a:03}", ["North", "South", "Wales"][a % 3], f"Panel {'ABCD'[(a + r) % 4]}", 10 + (a * 7) % 13 + r, 5000.0 + 500 * (a % 11)) for a in range(30) for r in range(3)]
    return pd.DataFrame(rows, columns=["Application", "Region", "Reviewer", "Total score", "Amount asked for (£)"]).assign(**more)


def told(s: Study, goal="describe", kind="on_every_row", **slots) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == kind]


def test_the_money_is_counted_once_for_each_application(files):
    s, d = Study(files, marks()), marks()
    asked = s.meta["variables"][4]["name"]
    once = d.drop_duplicates("Application")["Amount asked for (£)"]
    (said,) = told(s, vars=[asked], by=["Region"])
    assert f"£{3 * once.sum():,.0f} over 90 rows, where the 30 of them come to £{once.sum():,.0f}" in said["text"]
    assert told(s, "groups", outcome=[asked], groups=["Region"])[0]["becomes"] == said["becomes"]
    s.meta = transforms.apply(files, s.meta["id"], "once_for_each", {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    assert s.meta["variables"][-1]["label"] == "Amount asked for, once for each Application (£)"
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": [said["becomes"]], "by": ["Region"]})[0]
    assert first["procedure"] == "means", "it is added up like any amount"
    assert f"comes to £{once.sum():,.0f} over 30 cases" in s.run("means", {"total": True}, vars=[said["becomes"]], by=["Region"]).plain()[0]
    assert not told(s, vars=[said["becomes"]], by=["Region"])


def test_no_way_on_where_one_application_is_in_several_groups(files):
    s = Study(files, marks())
    (said,) = told(s, vars=[s.meta["variables"][4]["name"]], by=["Reviewer"])
    assert "fix" not in said and "more than one group of Reviewer" in said["text"]


def test_the_total_of_an_order_on_each_line_of_it(files):
    d = pd.DataFrame([(1000 + o, f"Thing {(o + k) % 7}", 1.5 * k + 1, 10.0 + o) for o in range(20) for k in range(1 + o % 3)], columns=["Order no", "Product", "Line price", "Order total"])
    s = Study(files, d)
    assert told(s, vars=["Order_total"])[0]["fix"]["by"] == "Order_no"
    assert not told(s, vars=["Line_price"])


@pytest.mark.parametrize("d", [
    pd.DataFrame([(f"Member {m}", f"2026-{k + 1:02}-01", 10.0 + m) for m in range(20) for k in range(6)], columns=["Member", "Date", "Amount paid"]),            # the same each month, and all of it money
    pd.DataFrame([(f"Thing {m % 8}", m, 10.0 + m % 8) for m in range(80)], columns=["Product", "Till", "Sales"]),                                               # a price
    pd.DataFrame([(f"INV{m}", f"Instalment {k + 1}", 10.0 + m) for m in range(20) for k in range(3)], columns=["Invoice", "Instalment", "Amount"]),
    pd.DataFrame([(f"INV{m}", f"Line {k + 1}", 10.0) for m in range(20) for k in range(3)], columns=["Invoice", "Item", "Amount"]),                             # the one charge for everything
], ids=["each month", "a price", "in instalments", "one charge"])
def test_the_same_amount_over_again_that_counts_each_time(files, d):
    s = Study(files, d)
    assert not told(s, vars=[s.meta["variables"][2]["name"]])


def test_marks_from_three_people_are_not_ninety_applications(files):
    s = Study(files, marks())
    (said,) = told(s, "groups", kind="several_each", outcome=["Total_score"], groups=["Region"])
    assert "come from only 30" in said["text"]
    alone = Study(files, marks().drop(columns="Reviewer"))
    assert not told(alone, "groups", kind="several_each", outcome=["Total_score"], groups=["Region"]), "nothing says who gave the marks"


def test_what_is_no_one_figure_for_each(files):
    s = Study(files, marks())
    with pytest.raises(Problem, match="not the same on every row"):
        transforms.apply(files, s.meta["id"], "once_for_each", {"var": "Total_score", "by": "Application"})
    with pytest.raises(Problem, match="only a number can be added up"):
        transforms.apply(files, s.meta["id"], "once_for_each", {"var": "Region", "by": "Application"})


def test_thirty_applications_are_one_table_with_the_best_first(files):
    s = Study(files, marks())
    first, second = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Total_score"], "by": ["Application"]})[:2]
    assert (first["procedure"], second["procedure"]) == ("means", "explore"), "and not a histogram for each of them to scroll past"
    assert first["options"]["order"] == "mean" and "30 groups of Application, highest first" in first["why"]
    assert chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Total_score"], "by": ["Reviewer"]})[0]["procedure"] == "explore"


def test_what_a_stock_list_is_worth_is_added_up(files):
    s = Study(files, pd.DataFrame({"Item": [f"Thing {i}" for i in range(30)], "Category": ["Kitchen", "Office"] * 15, "Stock value": [3.5 + i for i in range(30)]}))
    assert chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Stock_value"], "by": ["Category"]})[0]["options"]["total"] is True


@pytest.mark.parametrize("heading, adds", [("Received (£)", True), ("Amount outstanding (£)", True), ("Hot meals", True), ("Packed lunches", True), ("Received", False), ("Meals per day", False), ("Date received", False), ("Cost per meal (£)", False)])
def test_what_a_heading_says_is_added_up(heading, adds):
    from tally_engine.textfiles import amounts_to_add
    assert amounts_to_add(heading) is adds
