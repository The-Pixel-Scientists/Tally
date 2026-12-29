"""Bookings beside the places there are: how full each was, and not which
had the biggest room. And bills, which add up as any other cost does."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser
from tally_engine.procedures import run


def classes(booked="Booked", room="Capacity", **more):
    rng = np.random.default_rng(3)
    kind = np.array(["Yoga", "Spin", "Pilates", "HIIT"] * 30)
    size = np.array([16, 20, 12, 24] * 30)
    return pd.DataFrame({"Class": kind, room: size, booked: rng.binomial(size, np.where(kind == "Pilates", 0.95, 0.6)), **more})


@pytest.mark.parametrize("booked, room", [("Booked", "Capacity"), ("Tickets sold", "Seats"), ("Attendance", "Venue capacity"), ("Number of places taken", "Places available"), ("Occupied", "Beds")])
def test_what_was_booked_is_set_against_the_places(study, booked, room):
    s = study(classes(booked, room))
    first = chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": [booked.replace(" ", "_")], "groups": ["Class"]})[0]
    assert first["procedure"] == "rates" and first["slots"] == {"events": [booked.replace(" ", "_")], "base": [room.replace(" ", "_")], "by": ["Class"]}
    said = next(b["text"] for b in run("rates", {"slots": first["slots"], "options": first["options"]}, s.files, s.meta)["blocks"] if b.get("text"))
    assert said.startswith(f"Pilates had the highest rate of {booked}, 9") and "%, and" in said


def test_those_who_came_are_out_of_those_who_booked(study):
    d = classes()
    s = study(d.assign(Attended=np.maximum(0, d["Booked"] - 1)))
    first = chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["Attended"], "groups": ["Class"]})[0]
    assert first["slots"]["base"] == ["Booked"]


def test_more_booked_than_there_is_room_for_and_falls_in_beds(study):
    d = classes()
    d.loc[3, "Booked"] = 30
    s = study(d)
    assert chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["Booked"], "groups": ["Class"]})[0]["procedure"] != "rates"
    s = study(pd.DataFrame({"Ward": ["A", "B"] * 20, "Beds": [20, 28] * 20, "Falls": [1, 2, 0, 4] * 10}))
    said = next(b["text"] for b in run("rates", {"slots": {"events": ["Falls"], "base": ["Beds"], "by": ["Ward"]}, "options": {}}, s.files, s.meta)["blocks"] if b.get("text"))
    assert "%" not in said


def test_bills_add_up(study):
    d = pd.DataFrame({"Bill": [150.5, 160.25, 99.0, 210.4] * 6, "Average_bill": [150.5, 160.25, 99.0, 210.4] * 6, "Bill_payer_age": [30.0, 41, 55, 62] * 6})
    s = study(d, known={"Bill": {"label": "Electricity bill (£)"}, "Average_bill": {"label": "Average bill (£)"}})
    assert chooser.all_that_add_up({v["name"]: v for v in s.meta["variables"]}, list(d)) == ["Bill"]
