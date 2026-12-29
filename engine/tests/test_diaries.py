"""Files that people keep by hand: blood pressure each morning and evening, noise at a junction, a parkrun, a food bank and a vet."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study
from tally_engine import chooser, quality, ticks
from tally_engine.procedures import series


def mornings_and_evenings(days=30, first=0, seed=1):
    rng = np.random.default_rng(seed)
    at = [pd.Timestamp("2026-03-01") + pd.Timedelta(days=d, minutes=m + int(rng.integers(-30, 40))) for d in range(days) for m in (450, 1170)][first:]
    return pd.Series(at)


def test_a_reading_each_morning_and_evening_has_a_season_of_two():
    when = mornings_and_evenings()
    assert series.night_and_morning(when) and series.season_by(when, "date") == ("reading", 2)
    assert series.season_by(mornings_and_evenings(first=1), "date") == ("reading", 2)
    # one missed, and the mornings after it would be taken for evenings
    assert not series.night_and_morning(when.drop(7)) and not series.night_and_morning(when[~when.dt.day.eq(9)])
    # both in the morning, or a single one a day
    assert not series.night_and_morning(when - pd.Timedelta(hours=8)) and not series.night_and_morning(when[::2])


@pytest.mark.parametrize("first, turns", [(0, ["Morning", "Evening"]), (1, ["Evening", "Morning"])])
def test_the_evening_is_called_the_evening(files, first, turns):
    when = mornings_and_evenings(first=first)
    bp = np.where(when.dt.hour < 12, 142, 131) + np.random.default_rng(2).normal(0, 3, len(when))
    s = Study(files, pd.DataFrame({"When": when, "Systolic": bp.round()}))
    got = s.run("decomposition", series=["Systolic"], time=["When"])
    assert [next(iter(r.values())) for r in got.table("Seasonal pattern")["rows"]] == turns
    assert "highest in the morning" in " ".join(got.sentences())
    ahead = [r["period"] for r in s.run("smoothing", series=["Systolic"], time=["When"]).table("Forecast")["rows"]]
    assert ahead[0].startswith("31 March 2026, 07:") and ahead[1].startswith("31 March 2026, 19:") and ahead[2].startswith("1 April 2026, 07:")


def test_the_noise_of_a_place_is_taken_by_its_energy(files):
    df = pd.DataFrame({"Site": ["Junction"] * 4 + ["Park"] * 4, "LAeq (dB)": [60.0, 60, 60, 80, 45, 45, 45, 45], "Hearing threshold (dB)": [60.0, 60, 60, 80, 45, 45, 45, 45]})
    s = Study(files, df)
    laeq, ear = (v["name"] for v in s.meta["variables"][1:])
    # 10 log10 of the mean of 10^6, 10^6, 10^6 and 10^8
    for proc, slots in (("means", {"vars": [laeq], "by": ["Site"]}), ("anova_oneway", {"vars": [laeq], "by": ["Site"]})):
        said = " ".join(map(str, s.run(proc, **slots).notices()))
        assert "Junction comes to 74.1 dB and Park comes to 45.0 dB" in said, proc
    assert "LAeq comes to 71.1 dB" in " ".join(map(str, s.run("descriptives", vars=[laeq]).notices()))
    assert "energy" not in " ".join(map(str, s.run("descriptives", vars=[ear]).notices()))


def test_a_place_is_only_the_order_of_the_times(files):
    rng = np.random.default_rng(4)
    t = np.sort(rng.normal(28, 5, 60).round(1))
    s = Study(files, pd.DataFrame({"Position": np.arange(1, 61), "Time": t, "Age": rng.integers(18, 70, 60), "Rank of club": rng.permutation(60) + 1}))
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["Position", "Time"]})
    assert one["kind"] == "the_order_of_it" and "fills" not in one
    (one,) = chooser.cautions(s.files, s.meta, "predict", {"outcome": ["Time"], "predictors": ["Position", "Age"]})
    assert one["kind"] == "the_order_of_it" and one["fills"] == {"predictors": ["Age"]}
    assert not any(c["kind"] == "the_order_of_it" for c in chooser.cautions(s.files, s.meta, "relate", {"vars": ["Rank_of_club", "Time"]}))


def test_two_reasons_in_one_cell_though_the_rest_are_never_given_together():
    each = {"Low income": 30, "Benefit delay": 28, "Debt": 25, "Low income; Debt": 27, "Illness": 30}
    assert ticks.separator_in(list(each), list(each.values())) == ";"
    # a clause after a semicolon is no answer of its own
    said = {"Low income": 30, "Benefit delay": 28, "Debt": 25, "Low income; see notes": 27, "Illness": 30}
    assert ticks.separator_in(list(said), list(said.values())) is None


def test_what_a_dog_weighs_is_no_survey_weight(files):
    rng = np.random.default_rng(5)

    def ids(df):
        meta = files.adopt("Vet", df, {}, {"kind": "upload"})
        return {f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]}

    before = rng.normal(24, 6, 90).round(1)
    assert "weight_not_set" not in ids(pd.DataFrame({"Weight before": before, "Weight after 12 wks": (before - 1.5).round(1), "Diet": rng.choice(["Light", "Standard"], 90)}))
    assert "weight_not_set" in ids(pd.DataFrame({"Q1": rng.choice(["Yes", "No"], 90), "Final weight": rng.lognormal(0, 0.3, 90).round(3)}))


def test_votes_are_added_up_by_party(files):
    rng = np.random.default_rng(6)
    parties = {p: rng.integers(200, 2500, 16) for p in ("Labour", "Conservative", "Green")}
    s = Study(files, pd.DataFrame({"Ward": [f"Ward {c}" for c in "ABCDEFGHIJKLMNOP"], "Electorate": rng.integers(6000, 11000, 16), **parties, "Turnout %": rng.uniform(24, 50, 16).round(1)}))
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": list(parties)})[0]
    assert first["procedure"] == "descriptives" and first["options"]["parts"] and "votes" in first["why"]
    assert not chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Electorate", "Green"]})[0]["options"].get("parts")


def test_the_sample_a_taster_liked_best_is_one_of_the_samples(files):
    rng = np.random.default_rng(7)
    best = {"Sample 214": rng.integers(1, 10, 40), "Sample 507": rng.integers(1, 10, 40), "Preferred": rng.choice([214, 507], 40)}
    meta = files.adopt("Tasting", pd.DataFrame(best), {}, {"kind": "upload"})
    assert (meta["variables"][2]["measure"], meta["variables"][2]["values"]) == ("nominal", {"214": "Sample 214", "507": "Sample 507"})
    # and so in a longer file, of which only a few columns are read at a time
    notes = {f"Note {c}": rng.normal(0, 1, 40).round(3) for c in "abcdefg"}
    meta = files.adopt("Tasting", pd.DataFrame({**notes, **best}), {}, {"kind": "upload"})
    assert meta["variables"][-1]["values"] == {"214": "Sample 214", "507": "Sample 507"}
    # a year is a year, whatever the columns are headed
    meta = files.adopt("Years", pd.DataFrame({"Sales 2021": rng.integers(1, 90, 40), "Sales 2022": rng.integers(1, 90, 40), "Opened": rng.choice([2021, 2022], 40)}), {}, {"kind": "upload"})
    assert not meta["variables"][2]["values"]
