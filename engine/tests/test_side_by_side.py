"""A column for each group, one under the other, as graphing programs want them; and males and females down a list of ages."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, transforms

LIGHT = {"Control": [21.1, 25.1, 24.7, 19.5, 20.2], "Low light": [24.0, 22.8, 26.1, np.nan, np.nan], "High light": [27.7, 25.9, 30.1, 28.4, np.nan]}


def opened(files, df):
    return files.adopt("Plants", pd.DataFrame(df), {}, {"kind": "upload"})


def found(files, meta, which="groups_in_columns"):
    return next((f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == which), None)


def test_each_group_has_a_column(files):
    meta = opened(files, LIGHT)
    one = found(files, meta)
    assert "Control (5), Low light (3) and High light (4) each hold a list of readings" in one["detail"]
    made = transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])
    new = files.read_meta(made["new_file"]["id"])
    group, reading = new["variables"]
    assert (group["name"], group["measure"], group["values"]) == ("Group", "nominal", {"1": "Control", "2": "Low light", "3": "High light"}) and (reading["name"], reading["measure"]) == ("Reading", "scale")
    df = files.read_frame(new)
    assert df.groupby("Group")["Reading"].apply(list).tolist() == [LIGHT["Control"], LIGHT["Low light"][:3], LIGHT["High light"][:4]]
    assert found(files, new) is None


@pytest.mark.parametrize("goal, slots", [("repeated", {"measures": ["Control", "Low_light"]}), ("groups", {"outcome": ["Control"], "groups": []})])
def test_the_guide_puts_them_under_each_other(files, goal, slots):
    meta = opened(files, LIGHT)
    (one,) = chooser.cautions(files, meta, goal, slots)
    assert one["kind"] == "groups_in_columns" and one["goal"] == "groups"
    fix = dict(one["fix"])
    new = files.read_meta(transforms.apply(files, meta["id"], fix.pop("op"), fix)["new_file"]["id"])
    assert chooser.suggest_tried(files, new, "groups", one["fills"])[0]["procedure"] in ("anova_oneway", "kruskal_wallis")


@pytest.mark.parametrize("df", [
    {"Height (cm)": [170.5, 181, 165, 177], "Weight (kg)": [70.5, 81, 65, np.nan]},                           # two measures of the same people
    {"Viscosity": [14.7, 27.5, 42, 75.7], "Wt": [20, 20, 20, 50], "Time": [35.6, 54.3, 75.6, 17.6]},
    {"Before": [21.1, 25.1, 24.7, 19.5], "After": [24.0, 22.8, 26.1, 23.3]},
    {"Control": [21.1, np.nan, 24.7, 19.5], "Treated": [24.0, 22.8, 26.1, 23.3]},                              # a gap part of the way down
    {"Control": [21.1, 25.1, 24.7, 19.5], "Treated": [24.0, 22.8, 26.1, 23.3], "Plant": ["a", "b", "c", "d"]},  # each row has a name
])
def test_measures_of_the_same_things_are_left_alone(files, df):
    assert found(files, opened(files, df)) is None


def test_males_and_females_are_counted(files):
    meta = opened(files, {"Age band": ["0-17", "18-64", "65+"], "Males": [1200, 3400, 600], "Females": [1150, 3500, 810]})
    one = found(files, meta, "counted_up")
    new = files.read_meta(transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])["new_file"]["id"])
    assert [v.get("label") for v in new["variables"]][1:] == ["Sex", "How many"] and new["weight"]
    # how long they live is no count of them
    assert found(files, opened(files, {"Country": ["Chile", "Peru", "Cuba"], "Males": [77, 74, 76], "Females": [82, 79, 80]}), "counted_up") is None
