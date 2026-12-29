"""Closed within the hours each ticket was given, a target weight reached,
and what is still to pay added up."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms
from tally_engine.datasets import Problem


def desk():
    opened = pd.Timestamp("2026-09-01 09:00") + pd.to_timedelta(np.arange(30) * 7, unit="h")
    took = np.array([2.0, 5, 9, 30, 3, 80] * 5)
    closed = pd.Series(opened + pd.to_timedelta(took, unit="h"))
    closed[[5, 29]] = pd.NaT
    return pd.DataFrame({"Opened": opened, "Closed": closed, "Priority": ["High", "High", "High", "Low", "Low", "Low"] * 5, "SLA": [8.0, 8, 8, 72, 72, 72] * 5})


def kinds(s, goal, slots):
    return {c["kind"]: c for c in chooser.cautions(s.files, s.meta, goal, slots)}


def test_closed_in_the_hours_it_was_given(study):
    s = study(desk(), known={"SLA": {"label": "SLA (hours)"}})
    way = kinds(s, "groups", {"outcome": ["Closed"], "groups": ["Priority"]})["dates_to_time"]["ways"][0]
    assert way["fix_label"] == "Within SLA, yes or no" and (way["fix"]["within"], way["fix"]["unit"]) == ("SLA", "hours")
    assert "in the time it was allowed" in kinds(s, "describe", {"vars": ["Closed"]})["dates_apart"]["text"]
    fix = {k: v for k, v in way["fix"].items() if k != "op"} | {"on": "2026-09-12T00:00"}
    got = transforms.apply(s.files, s.meta["id"], "on_time", fix)
    new = got["meta"]["variables"][-1]
    d = desk()
    late = d["Closed"] - d["Opened"] > pd.to_timedelta(d["SLA"], unit="h")
    held = s.files.read_frame(got["meta"])[new["name"]]
    assert new["label"] == "Closed within SLA" and held.isna().sum() == 1, "the last one had its 72 hours still to run"
    assert held[5] == 0 and (held.drop([5, 29]) == (~late.drop([5, 29]))).all()
    assert got["say"].endswith("1 case with no Closed was already past SLA on 12 Sep 2026, and counts as late. 1 case still to come is left out.")


def test_days_allowed_take_in_the_whole_of_the_last_day(study):
    d = pd.DataFrame({"Received": pd.to_datetime(["2026-03-02"] * 4), "Answered": pd.to_datetime(["2026-03-12 16:00", "2026-03-13 09:00", "2026-03-03", None], format="ISO8601"), "Target_days": [10.0] * 4})
    s = study(d)
    got = transforms.apply(s.files, s.meta["id"], "on_time", {"due": "Received", "came": "Answered", "within": "Target_days", "unit": "days", "on": "2026-03-12"})
    assert s.files.read_frame(got["meta"])["Answered_on_time"].tolist()[:3] == [1, 0, 1] and "the day itself included" in got["say"]
    with pytest.raises(Problem, match="how long each had"):
        transforms.apply(s.files, got["meta"]["id"], "on_time", {"due": "Received", "came": "Answered", "within": "Target_days"})


def club(up=False):
    start = np.array([80.0, 92, 101, 77, 88, 95, 84, 90])
    sign = 1 if up else -1
    return pd.DataFrame({"Start_weight": start, "Current_weight": start + sign * np.array([1.0, 9, 4, 6, 2, 12, 3, 5]), "Target_weight": start + sign * 6})


@pytest.mark.parametrize("up, how", [(False, "at_or_below"), (True, "at_or_above")])
def test_who_has_reached_their_own_target(study, up, how):
    s = study(club(up))
    c = kinds(s, "repeated", {"measures": ["Start_weight", "Current_weight"]})["got_there"]
    assert c["text"].startswith("3 of these 8 have reached Target weight") and c["fix"]["how"] == how
    got = transforms.apply(s.files, s.meta["id"], "past_limit", {k: v for k, v in c["fix"].items() if k != "op"})["meta"]
    assert s.files.read_frame(got)[c["fix"]["into"]].sum() == 3
    assert "got_there" in kinds(s, "describe", {"vars": ["Current_weight"]}) and "got_there" not in kinds(s, "describe", {"vars": ["Start_weight"]})
    mixed = club().assign(Target_weight=lambda d: d["Start_weight"] + [6, -6] * 4)
    assert "got_there" not in kinds(study(mixed), "describe", {"vars": ["Current_weight"]}), "no one way is the right one"


def test_what_is_still_to_pay_adds_up_and_the_balance_of_an_account_does_not(study):
    money = {n: {"label": f"{n} (£)"} for n in ("Cost", "Paid", "Balance")}
    d = pd.DataFrame({"Cost": [85.0] * 8, "Paid": [0.0, 20, 85, 40, 60, 85, 0, 85]}).assign(Balance=lambda x: x["Cost"] - x["Paid"])
    adds = lambda s, *n: chooser.all_that_add_up({v["name"]: v for v in s.meta["variables"]}, list(n))  # noqa: E731
    assert adds(study(d, known=money), "Balance") == ["Balance"]
    assert adds(study(d.assign(Date=pd.date_range("2026-01-01", periods=8)), known=money), "Balance") == []
    assert adds(study(d.drop(columns="Cost"), known=money), "Balance") == []
    honey = study(pd.DataFrame({"Honey": [0.0, 2.5, 4.1, 6] * 5, "Weight": [1.5, 2.5, 4.1, 6] * 5}), known={"Honey": {"label": "Honey taken (kg)"}, "Weight": {"label": "Weight (kg)"}})
    assert adds(honey, "Honey", "Weight") == ["Honey"]
