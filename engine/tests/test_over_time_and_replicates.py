"""A measure beside its date is a series; three titres are one figure; arrival to departure is a stay."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, ratings, transforms

RNG = np.random.default_rng(68)
DAY = pd.Timestamp("2026-01-05")


def test_a_measure_against_its_date_is_looked_at_over_time(files):
    meta = files.adopt("runs", pd.DataFrame({"Date": [DAY + pd.Timedelta(days=2 * i) for i in range(60)], "Pace": RNG.normal(5, .3, 60)}), {}, {"kind": "upload"})
    for vars_ in (["Date", "Pace"], ["Pace", "Date"]):
        one = chooser.cautions(files, meta, "relate", {"vars": vars_})[0]
        assert (one["goal"], one["fills"]) == ("series", {"series": ["Pace"], "time": ["Date"]}) and "fix" not in one
        assert one["or"]["fix"]["op"] == "date_groups"


def titres(files, noise=0.05):
    sample = np.repeat([16.2, 17.1, 15.0, 3.1], 5) + RNG.normal(0, .3, 20)
    f = pd.DataFrame({"Sample": np.repeat(list("ABCD"), 5), "Rough titre (cm3)": sample + 1.2, **{f"Titre {k} (cm3)": sample + RNG.normal(0, noise, 20) for k in (1, 2, 3)}})
    return files.adopt("titres", f, {}, {"kind": "upload"})


@pytest.mark.parametrize("chosen", [["Titre_1_cm3"], ["Titre_1_cm3", "Titre_2_cm3", "Titre_3_cm3"]])
def test_three_titres_are_averaged_before_samples_are_compared(files, chosen):
    meta = titres(files)
    one = next(c for c in chooser.cautions(files, meta, "groups", {"outcome": chosen, "groups": ["Sample"]}) if c["kind"] == "taken_again")
    assert one["fix"]["sets"] == {"Titre": ["Titre_1_cm3", "Titre_2_cm3", "Titre_3_cm3"]} and one["fills"] == {"outcome": ["Titre"]}
    transforms.apply(files, meta["id"], "averages", {"sets": one["fix"]["sets"]})
    meta = files.read_meta(meta["id"])
    for now in ({"outcome": ["Titre"]}, {"outcome": chosen}):               # said once
        assert not [c for c in chooser.cautions(files, meta, "groups", {**now, "groups": ["Sample"]}) if c["kind"] == "taken_again"]


def test_three_marks_that_differ_are_not_one_figure(files):
    meta = titres(files, noise=8)
    assert not [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["Titre_1_cm3"], "groups": ["Sample"]}) if c["kind"] == "taken_again"]


@pytest.mark.parametrize("word, words, found", [
    ("Titre 1 (cm3)", ["Titre 1 (cm3)", "Titre 2 (cm3)", "Rough titre (cm3)"], ("Titre", [0, 1])), ("OD_rep2", ["OD_rep1", "OD_rep2", "OD_rep3"], ("OD", [0, 1, 2])),
    ("Week 1", ["Week 1", "Week 2"], None), ("Item 1", ["Item 1", "Item 2"], None), ("Titre 1", ["Titre 1", "Titre 3"], None), ("Titre 1 (cm3)", ["Titre 1 (cm3)", "Titre 2 (ml)"], None)])
def test_what_a_reading_is_one_of(word, words, found):
    assert ratings.of_the_same(word, words) == found


def test_a_stay_is_from_arrival_to_departure_and_not_from_the_booking(files):
    came = [DAY + pd.Timedelta(days=i) for i in range(30)]
    meta = files.adopt("hotel", pd.DataFrame({"Booked on": [d - pd.Timedelta(days=20 + i % 7) for i, d in enumerate(came)], "Arrival": came, "Departure": [d + pd.Timedelta(days=1 + i % 4) for i, d in enumerate(came)]}), {}, {"kind": "upload"})
    found = {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert found["how_long_it_took"]["fix"]["args"]["start"] == "Arrival"
