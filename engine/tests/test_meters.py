# SPDX-License-Identifier: Apache-2.0
"""Readings that only go up, of several meters in one file, and the readings
at the two ends of a journey."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms
from tally_engine.datasets import Problem
from tally_engine.meters import named_since, two_ends


def meters(changed: bool = False) -> tuple[pd.DataFrame, dict]:
    """Four buildings read at the end of each month, and what each used."""
    rng = np.random.default_rng(3)
    used = {b: rng.integers(size, 2 * size, 14) for b, size in (("Town Hall", 3000), ("Library", 1400), ("Leisure Centre", 9000), ("Depot", 600))}
    rows = []
    for b, start in zip(used, (41_200, 88_310, 120_455, 5_020)):
        read = start + np.concatenate([[0], used[b].cumsum()])
        if changed and b == "Depot":
            read[8:] -= read[8]                 # a new meter, from 0
        rows += [{"Site": b, "Read on": d, "Meter reading (kWh)": x} for d, x in zip(pd.date_range("2025-01-31", periods=15, freq="ME"), read)]
    return pd.DataFrame(rows).sample(frac=1, random_state=2).reset_index(drop=True), used


def told(s: Study, goal: str, slots: dict) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] in ("only_climbs", "between_two")]


def do(s: Study, fix: dict) -> str:
    done = transforms.apply(s.files, s.meta["id"], fix["op"], {k: v for k, v in fix.items() if k != "op"})
    s.meta = done["meta"]
    return done["say"]


@pytest.mark.parametrize("goal, slots", [("describe", {"vars": ["R"], "by": ["Site"]}), ("groups", {"outcome": ["R"], "groups": ["Site"]}), ("series", {"series": ["R"], "time": ["D"]})])
def test_each_building_has_a_meter_of_its_own(files, goal, slots):
    """Added together, four buildings' readings came to millions of kWh that nobody used."""
    f, used = meters()
    s = Study(files, f)
    site, when, reading = (v["name"] for v in s.meta["variables"])
    slots = {k: [{"R": reading, "D": when}.get(n, n) for n in v] for k, v in slots.items()}
    (said,) = told(s, goal, slots)
    assert "only ever goes up for each Site, as a meter does" in said["text"] and said["fix"]["by"] == site
    assert "4 readings with none before have no figure" in do(s, said["fix"])
    made = s.files.read_frame(s.meta).groupby("Site")[said["becomes"]].sum()
    assert made.to_dict() == {b: x.sum() for b, x in used.items()}
    assert s.meta["variables"][-1]["label"] == "Used between readings (kWh)"
    assert not told(s, goal, {k: [said["becomes"] if n == reading else n for n in v] for k, v in slots.items()})
    assert "adds up to" in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [said["becomes"]], "by": [site]})[0]["why"]


def test_readings_are_not_offered_to_be_added_up(files):
    s = Study(files, meters()[0])
    site, _, reading = (v["name"] for v in s.meta["variables"])
    assert not any("adds up" in x["why"] for x in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [reading], "by": [site]}))


def test_a_new_meter_starts_again_and_has_no_figure_for_that_month(files):
    f, used = meters(changed=True)
    s = Study(files, f)
    (said,) = told(s, "describe", {"vars": [s.meta["variables"][2]["name"]]})
    assert "1 reading is lower than the one before, as when a meter is changed, and has none either." in do(s, said["fix"])
    d = s.files.read_frame(s.meta).query("Site == 'Depot'")[said["becomes"]]
    assert d.sum() == used["Depot"].sum() - used["Depot"][7] and d.min() > 0


def test_a_running_total_by_day_and_country(files):
    """total_cases, as published figures have it, and beside it new cases, which are for adding up."""
    rng = np.random.default_rng(1)
    new = rng.poisson(20, (3, 40))
    f = pd.DataFrame([{"country": c, "date": d, "new_cases": n, "total_cases": t} for c, row in zip("ABC", new) for d, n, t in zip(pd.date_range("2026-01-01", periods=40), row, row.cumsum())])
    s = Study(files, f)
    (said,) = told(s, "describe", {"vars": ["total_cases"], "by": ["country"]})
    assert "as a running total does" in said["text"]
    assert not told(s, "describe", {"vars": ["new_cases"], "by": ["country"]})
    # What was sold in each shop, by month, in a good year: it grew and is still for adding up.
    grew = pd.DataFrame([{"shop": c, "month": d, "total": t} for c in "AB" for d, t in zip(pd.date_range("2026-01-01", periods=6, freq="MS"), 100 + 10 * np.arange(6))])
    assert not told(g := Study(files, grew), "describe", {"vars": ["total"], "by": ["shop"]}), g.meta["name"]


def test_what_was_driven_is_between_the_readings(files):
    rng = np.random.default_rng(5)
    start = 20_000 + np.cumsum(rng.integers(50, 300, 60))
    went = rng.integers(4, 180, 60)
    s = Study(files, pd.DataFrame({"Name": rng.choice(["Ann", "Bob", "Cy"], 60), "Start mileage": start, "End mileage": start + went, "Claim (£)": went * 0.45}))
    name, first, last, claim = (v["name"] for v in s.meta["variables"])
    assert "adds up" not in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [last], "by": [name]})[0]["why"]
    (said,) = told(s, "describe", {"vars": [first, last, claim], "by": [name]})
    assert said["kind"] == "between_two" and said["fills"] == {"vars": [said["becomes"], claim]}
    do(s, said["fix"])
    assert list(s.files.read_frame(s.meta)[said["becomes"]]) == list(went)
    for n in (said["becomes"], claim):
        assert "adds up to" in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [n], "by": [name]})[0]["why"]
    (said,) = told(Study(files, s.files.read_frame(s.meta).iloc[:, :4]), "repeated", {"measures": [first, last]})
    assert said["goal"] == "describe"


def test_scores_at_the_start_and_the_end_are_not_readings():
    v = lambda label: {"name": label.replace(" ", "_"), "label": label, "type": "number", "measure": "scale"}
    assert not two_ends([v("Start score"), v("End score")]) and not two_ends([v("Start mileage"), v("End reading")])
    assert [what for *_, what in two_ends([v("Previous reading"), v("Current reading")])] == ["reading"]


def test_what_lies_between_readings_is_called():
    assert [named_since(x) for x in ("Gas meter reading (m3)", "Odometer", "Total cases", "Water")] == \
        ["Gas used between readings (m3)", "Driven between readings", "Total cases since the one before", "Water used between readings"]


def test_what_a_reading_needs(files):
    s = Study(files, pd.DataFrame({"r": [1.0, 2.0, 3.0], "d": pd.date_range("2026-01-01", periods=3), "k": ["a", "b", "c"]}))
    for o, why in (({"var": "k", "time": "d"}, "a reading is a number"), ({"var": "r", "time": "k"}, "which reading came first"), ({"var": "r", "time": "r"}, "different variable"),
                   ({"var": "r", "time": "d", "by": "k"}, "has one before it of the same k")):
        with pytest.raises(Problem, match=why):
            transforms.apply(s.files, s.meta["id"], "since_last", o)
