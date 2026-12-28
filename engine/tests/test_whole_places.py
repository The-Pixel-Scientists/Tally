"""Quadrats in meadows and pupils in schools, where a whole meadow or a whole
school is in one of the groups compared: nine meadows are not 180 separate
cases."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms


def quadrats(between: float, seed=5) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i, name in enumerate(["Ash Meadow", "Long Field", "Mill Bank", "Fox Covert", "Upper Down", "Hay Holm", "Bell Croft", "Verge", "Priory Park"]):
        here = r.normal(0, between)
        rows += [[name, q, ("Grazed", "Ungrazed", "Mown")[i // 3], round(r.normal(6.4, .5), 1), int(max(0, round(12 + here + r.normal(0, 2)))), "Yes" if r.normal(here / 2) > 0 else "No"] for q in range(1, 21)]
    return pd.DataFrame(rows, columns=["Site", "Quadrat", "Management", "Soil_pH", "Species", "Rattle"])


def of(files, df, goal, **slots):
    meta = files.adopt("quadrats", df.copy(), {}, {"kind": "upload"})
    return meta, next((c for c in chooser.cautions(files, meta, goal, slots) if c["kind"] == "several_each"), None)


def test_whole_meadows_under_one_treatment_are_as_many_cases_as_there_are_meadows(files):
    df = quadrats(4)
    meta, told = of(files, df, "groups", outcome=["Species"], groups=["Management"])
    assert told["text"].startswith("Each Site is in one group of Management, so what is compared is 9 of them and not 180 separate cases: those of the same Site are alike. ")
    assert "Tally can average each one’s Species first, in a new file" in told["text"]
    made = transforms.apply(files, meta["id"], told["fix"]["op"], {k: v for k, v in told["fix"].items() if k != "op"})["new_file"]
    got = files.read_frame(files.read_meta(made["id"]))
    assert len(got) == 9 and set(told["fills"]["outcome"]) <= set(got.columns)
    assert got.set_index("Site")[told["fills"]["outcome"][0]].loc["Verge"] == pytest.approx(df[df["Site"] == "Verge"]["Species"].mean())


def test_a_yes_or_no_is_a_percentage_of_each_meadow(files):
    _, told = of(files, quadrats(4), "groups", outcome=["Rattle"], groups=["Management"])
    assert "work out each one’s percentage of “Yes” first" in told["text"]


def test_a_model_is_offered_the_meadow_to_allow_for(files):
    _, told = of(files, quadrats(4), "predict", outcome=["Species"], predictors=["Management", "Soil_pH"])
    assert told["fills"] == {"cluster": ["Site"]} and told["fix_label"] == "Allow for Site"


def test_meadows_no_more_alike_than_any_others_are_left_alone(files):
    assert of(files, quadrats(0), "groups", outcome=["Species"], groups=["Management"])[1] is None


def test_a_treatment_found_in_every_meadow_is_compared_within_them(files):
    df = quadrats(4)
    df["Management"] = np.where(df["Quadrat"] % 2 == 0, "Mown", "Grazed")
    assert of(files, df, "groups", outcome=["Species"], groups=["Management"])[1] is None


def test_towns_are_what_a_region_is_made_of(files):
    df = quadrats(4).rename(columns={"Management": "Region"})
    assert of(files, df, "groups", outcome=["Species"], groups=["Region"])[1] is None
