# SPDX-License-Identifier: Apache-2.0
"""Money a list has the parts of and not the sum: tickets and their price,
hours and their rate, and what an event took beside what it cost."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, made_of, transforms
from tally_engine.textfiles import a_count, amounts_to_add


def told(s, goal, slots, kind):
    return next((c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == kind), None)


def columns(*names, of="Event"):
    return [{"name": of, "label": of, "type": "text"}, *({"name": n, "label": n, "type": "number"} for n in names)]


@pytest.mark.parametrize("names, label", [
    (("Unit price (£)", "Quantity"), "Amount (£)"), (("Price each", "Qty"), "Amount"), (("Unit cost (£)", "In stock"), "Stock value (£)"), (("Hourly rate (£)", "Hours worked"), "Cost of the hours (£)"),
    (("Rate per day (£)", "Days"), "Amount (£)"), (("Ticket price (£)", "Tickets sold"), "Amount (£)"),
    (("Unit price (£)", "Quantity", "Total (£)"), None), (("Unit price (£)", "Quantity", "Line total"), None), (("Price (£)", "Beds"), None), (("Unit price (£)", "Quantity", "In stock"), None),
    (("Hourly rate (£)", "Contracted hours"), None), (("Price index", "Quantity"), None), (("Heart rate", "Hours"), None)])
def test_what_is_so_many_at_so_much(names, label):
    assert (made_of.so_many_at_so_much(columns(*names)) or {}).get("label") == label


@pytest.mark.parametrize("names, label", [
    (("Income (£)", "Costs (£)"), "Income less costs (£)"), (("Ticket sales (£)", "Expenditure (£)"), "Ticket sales less expenditure (£)"), (("Revenue", "Cost of sales"), "Revenue less cost of sales"),
    (("Income (£)", "Costs ($)"), None), (("Income (£)", "Costs (£)", "Profit (£)"), None), (("Household income (£)", "Costs (£)"), None), (("Income (£)", "Age"), None)])
def test_what_came_in_beside_what_went_out(names, label):
    assert (made_of.in_and_out(columns(*names)) or {}).get("label") == label


def test_the_incomes_of_a_survey_are_no_parts_of_a_sum():
    """School districts, card holders and cigarettes by the state: three files R comes with."""
    assert made_of.in_and_out(columns("income", "expenditure", of="county")) is None and made_of.so_many_at_so_much(columns("price", "packs", of="state")) is None
    assert made_of.in_and_out(columns("Income (£)", "Expenditure (£)", of="county")) and made_of.so_many_at_so_much(columns("Price (£)", "Packs", of="state"))


def orders() -> pd.DataFrame:
    return pd.DataFrame({"Order": [f"T{i}" for i in range(60)], "Type": ["Adult", "Child", "Senior"] * 20, "Unit price (£)": [12.5, 6, 9] * 20, "Quantity": [1 + i % 5 for i in range(60)]})


def test_tickets_at_their_price_come_to_an_amount(files):
    s, d = Study(files, orders()), orders()
    whole = float((d["Unit price (£)"] * d["Quantity"]).sum())
    c = told(s, "describe", {"vars": ["Unit_price"], "by": ["Type"]}, "what_it_comes_to")
    assert f"£{whole:,.0f} in all" in c["text"] and c["fills"] == {"vars": ["Amount"]}
    s.meta = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])["meta"]
    assert files.read_frame(s.meta)["Amount"].sum() == pytest.approx(whole)
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Amount"], "by": ["Type"]})[0]
    assert first["procedure"] == "means" and "adds up to" in first["why"]
    assert not told(s, "describe", {"vars": ["Unit_price"]}, "what_it_comes_to"), "it is there now"


def test_nothing_is_said_where_only_the_number_is_asked_about(files):
    s = Study(files, orders())
    assert not told(s, "describe", {"vars": ["Quantity"]}, "what_it_comes_to")
    assert not told(s, "groups", {"outcome": ["Unit_price"], "groups": ["Type"]}, "what_it_comes_to")


@pytest.mark.parametrize("goal, slots, fills", [
    ("describe", {"vars": ["Income", "Costs"]}, {"vars": ["Income_less_costs"]}), ("groups", {"outcome": ["Income"], "groups": ["Kind"]}, {"outcome": ["Income_less_costs"]}),
    ("repeated", {"measures": ["Income", "Costs"]}, {"vars": ["Income_less_costs"]})])
def test_what_each_event_made(files, goal, slots, fills):
    d = pd.DataFrame({"Event": [f"E{i}" for i in range(30)], "Kind": ["Quiz", "Run"] * 15, "Income (£)": [500 + 31 * i for i in range(30)], "Costs (£)": [900 - 11 * i for i in range(30)]})
    s = Study(files, d)
    c, left = told(s, goal, slots, "what_was_left"), d["Income (£)"] - d["Costs (£)"]
    assert f"£{left.sum():,.0f} over these 30, and {(left < 0).sum()} of them cost more than they took" in c["text"] and c["fills"] == fills
    s.meta = transforms.apply(files, s.meta["id"], c["fix"]["op"], c["fix"])["meta"]
    assert next(v for v in s.meta["variables"] if v["name"] == "Income_less_costs")["label"] == "Income less costs (£)"
    said = " ".join(s.run("means", {"total": True}, vars=["Income_less_costs"], by=["Kind"]).plain())
    assert f"£{left.sum():,.0f}" in said
    assert not told(s, goal, slots, "what_was_left")


def test_the_income_of_an_event_is_added_up_and_that_of_a_person_is_not(files):
    d = pd.DataFrame({"Kind": ["Quiz", "Run"] * 15, "Income (£)": [500 + 31 * i for i in range(30)], "Costs (£)": [900 - 11 * i for i in range(30)]})
    why = lambda d: chooser.suggest_tried(files, Study(files, d).meta, "describe", {"vars": ["Income"], "by": ["Kind"]})[0]["why"]
    assert "adds up to" in why(d) and "adds up to" not in why(d.drop(columns="Costs (£)"))


def test_emails_and_posts_are_counts():
    for said in ("Sent", "Opened", "Surveys returned", "Likes", "Unsubscribed"):
        assert amounts_to_add(said), said
    assert a_count("Shares") and not amounts_to_add("Share") and not amounts_to_add("Bounce rate") and not amounts_to_add("How open are you")


def test_the_emails_opened_are_not_told_they_stand_for_cases(files):
    d = pd.DataFrame({"Campaign": [f"News {i}" for i in range(20)], "Audience": ["Donors", "Members"] * 10, "Sent": [900 + 37 * i for i in range(20)], "Opened": [300 + 11 * i for i in range(20)], "Clicked": [40 + 3 * i for i in range(20)]})
    s = Study(files, d)
    assert not told(s, "describe", {"vars": ["Opened"]}, "counted_up") and not told(s, "describe", {"vars": ["Sent", "Opened"]}, "counted_up")
    assert told(s, "describe", {"vars": ["Audience"]}, "counted_up")
    twice = [c["text"] for c in chooser.cautions(files, s.meta, "describe", {"vars": ["Sent", "Opened"], "by": ["Audience"]})]
    assert len(twice) == len(set(twice)), "said once, however many are asked about"
