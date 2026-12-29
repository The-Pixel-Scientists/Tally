# SPDX-License-Identifier: Apache-2.0
"""Things that people put in order, with the whole order in one cell."""

import random

import pandas as pd

from tally_engine import chooser, placed, quality, transforms

THINGS = ["Longer hours", "More classes", "Better parking", "Lower prices"]


def forms(n=60, seed=3):
    """As Microsoft Forms has it: Better parking first more often than not."""
    rng = random.Random(seed)
    pull = dict(zip(THINGS, (1.0, 0.0, 2.0, 0.6)))
    return [";".join(sorted(THINGS, key=lambda t: -pull[t] - rng.gauss(0, 1))) + ";" for _ in range(n)]


def opened(files, **columns):
    meta = files.adopt("a form", pd.DataFrame(columns), None, {"kind": "upload"}, dates=True)
    return meta


def test_each_thing_is_given_its_place(files):
    cells = [*forms(), None]
    meta = opened(files, Q=cells, Age=[30, 40, 50] * 20 + [60])
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["level"] == "fix"]
    assert [f["id"] for f in found] == ["order_in_a_cell"]
    done = transforms.apply(files, meta["id"], found[0]["fix"]["op"], found[0]["fix"]["args"])
    df = files.read_frame(done["meta"])
    places = {v["label"].split(": ")[1]: df[v["name"]] for v in done["meta"]["variables"] if ": " in (v.get("label") or "")}
    assert set(places) == set(THINGS)
    for thing, got in places.items():
        assert got[:60].tolist() == [c.split(";").index(thing) + 1 for c in cells[:60]] and pd.isna(got[60])
    assert next(iter(places)) == "Better parking"            # the nearest to the top goes first
    assert "1 case with no order" in done["say"]
    # Told once: not again of the question it was made from.
    assert not [f for f in quality.check(done["meta"], df)["findings"] if f["level"] == "fix"]


def test_the_guide_goes_on_with_the_places(files):
    meta = opened(files, Q=forms())
    [said] = [c for c in chooser.cautions(files, meta, "describe", {"vars": ["Q"]}) if c["kind"] == "order_in_a_cell"]
    done = transforms.apply(files, meta["id"], said["fix"]["op"], {"vars": said["fix"]["vars"]})["meta"]
    best = chooser.suggest_tried(files, done, "describe", said["fills"])[0]
    assert best["procedure"] == "question_grid" and best["options"] == {"places": True}


def test_what_is_no_order_is_left(files):
    ticked = ["Bus;Train", "Bus", "Train;Car", "Bus;Train;Car", "Car"]                 # as many as they liked
    assert placed.in_an_order(ticked, [5, 9, 4, 3, 8]) is None
    assert placed.in_an_order(["Bus;Train;Car", "Car;Bus;Train"], [40, 1]) is None      # everybody ticked all of them
    assert placed.in_an_order(["1,2,3", "3,1,2", "2,1,3", "3,2,1"], [2, 2, 2, 2]) is None  # places, or the numbers of things
    assert placed.in_an_order(["Leeds, West Yorkshire, UK", "York, North Yorkshire, UK", "Hull, East Yorkshire, UK"], [4, 4, 4]) is None


def test_everything_picked_is_described_before_anybody_is_called_careless(files):
    agree = {str(i): w for i, w in enumerate(("Never", "Rarely", "Often", "Always"), 1)}
    rng = random.Random(1)
    df = pd.DataFrame({f"q{i}": [rng.randint(1, 4) for _ in range(80)] for i in range(7)} | {"Region": ["North", "South"] * 40, "Rank these: Tea": [1, 2] * 40})
    meta = files.adopt("a survey", df, {f"q{i}": {"values": agree, "measure": "ordinal"} for i in range(7)}, {"kind": "upload"}, dates=True)
    found = chooser.suggest_tried(files, meta, "describe", {"vars": [v["name"] for v in meta["variables"]]})
    assert found[0]["procedure"] in ("frequencies", "summary_table")
    [last] = [s for s in found if s["procedure"] == "careless"]
    assert last["slots"]["vars"] == [f"q{i}" for i in range(7)]
