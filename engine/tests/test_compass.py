"""Directions: degrees that go round, and the points of the compass in their order."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms
from tally_engine.ratings import round_the_compass, sort_words


@pytest.mark.parametrize("words, order", [
    (["E", "N", "NE", "NW", "S", "SE", "SW", "W"], ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]),
    (["Calm", "SSW", "N", "WNW", "ENE"], ["N", "ENE", "SSW", "WNW", "Calm"]),
    (["South", "North", "South West", "north-east"], ["North", "north-east", "South", "South West"]),
])
def test_the_points_go_round_from_north(words, order):
    assert sort_words(words) == order


@pytest.mark.parametrize("words", [["North", "South", "East", "West"], ["N", "S"], ["N", "E", "S", "Midlands"], ["Yes", "No", "Maybe"]])
def test_regions_and_other_words_do_not(words):
    assert round_the_compass(words) is None


def weather(files, called="Wind direction (°)", low=0):
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"wind": [low, 350, 10, 22.5, 90, 181, 359, 270] + rng.integers(0, 360, 92).tolist(), "rain": rng.gamma(2, 2, 100).round(1), "site": ["A", "B"] * 50})
    return df, files.adopt("Weather", df.copy(), {"wind": {"label": called}}, {"kind": "upload"})


@pytest.mark.parametrize("goal, slots", [("describe", {"vars": ["wind"]}), ("groups", {"outcome": ["rain"], "groups": ["wind"]}), ("relate", {"vars": ["wind", "rain"]}), ("predict", {"outcome": ["rain"], "predictors": ["wind", "site"]})])
def test_the_guide_says_that_degrees_go_round(files, goal, slots):
    df, meta = weather(files, low=-1)
    (one,) = [c for c in chooser.cautions(files, meta, goal, slots) if c["kind"] == "an_angle"]
    assert one["text"].startswith("Wind direction goes round the compass") and [n for chosen in one["fills"].values() for n in chosen].count("wind_compass") == 1
    fix = dict(one["fix"])
    after = transforms.apply(files, meta["id"], fix.pop("op"), fix)["meta"]
    made = files.read_frame(after)["wind_compass"].tolist()
    assert made[:8] == ["Variable", "N", "N", "N", "E", "S", "N", "W"]
    assert made[8:] == [["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((d + 22.5) // 45) % 8] for d in df["wind"][8:]]
    v = next(v for v in after["variables"] if v["name"] == "wind_compass")
    assert v["label"] == "Wind direction (compass)" and v["measure"] == "nominal"
    # asked again with the degrees, the points are there already
    (again,) = [c for c in chooser.cautions(files, after, goal, slots) if c["kind"] == "an_angle"]
    assert "fix" not in again and again["fills"] == one["fills"]


def test_other_numbers_are_left_alone(files):
    df, meta = weather(files, called="Visitors")
    assert not any(c["kind"] == "an_angle" for c in chooser.cautions(files, meta, "describe", {"vars": ["wind"]}))
