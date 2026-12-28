"""A burial register, measures headed alike but for a figure, and a place that is no count."""
import numpy as np
import pandas as pd

from tally_engine import chooser, quality

RNG = np.random.default_rng(75)


def test_ages_of_a_burial_register(files):
    """Years with no unit, beside months, weeks and days. "Infant" says no age."""
    ages = [str(x) for x in RNG.integers(1, 90, 160)] + ["3 months", "11 months", "6 weeks", "1 weeks", "10 days", "4 days", "6 mos"] * 5 + ["Infant"] * 4
    when = pd.date_range("1851-01-04", periods=len(ages), freq="4D").strftime("%d/%m/%Y")
    d = pd.DataFrame({"Buried": when, "Age": ages})
    meta = files.adopt("burials", d, {}, {"kind": "upload"}, dates=True)
    found = quality.check(meta, files.read_frame(meta))["findings"]
    assert "odd_dates" not in [f["id"] for f in found]                 # all of it is as old as that
    ages_read = next(f for f in found if f["id"] == "amounts_as_text")
    assert "read as 0.25 years" in ages_read["vars"][0]["note"] and "“Infant” missing" in ages_read["vars"][0]["note"]
    from tally_engine import transforms
    transforms.apply(files, meta["id"], ages_read["fix"]["op"], ages_read["fix"]["args"])
    read = files.read_frame(files.read_meta(meta["id"]))["Age"]
    assert read.isna().sum() == 4 and read.max() < 90
    assert sorted(set(read[read < 1].round(3))) == [0.011, 0.019, 0.027, 0.115, 0.25, 0.5, 0.917]


def test_a_few_dates_before_1900_are_still_odd(files):
    d = pd.DataFrame({"Born": ["01/01/1753"] * 30 + list(pd.date_range("1960-01-01", periods=20, freq="90D").strftime("%d/%m/%Y"))})
    meta = files.adopt("b", d, {}, {"kind": "upload"}, dates=True)
    assert "odd_dates" in [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]]


def test_hearing_at_each_pitch_is_a_number_at_all_of_them(files):
    n = 60
    d = pd.DataFrame({**{f"R {f} Hz": 5 * RNG.integers(0, k, n) for f, k in ((250, 5), (500, 6), (1000, 7), (2000, 14), (4000, 17), (8000, 18))},
                      **{f"Q{i}": RNG.integers(1, 6, n) for i in range(1, 5)}, "Q5": RNG.integers(0, 101, n)})
    levels = {v["name"]: v["measure"] for v in files.adopt("h", d, {}, {"kind": "upload"})["variables"]}
    assert {levels[f"R_{f}_Hz"] for f in (250, 500, 1000, 2000, 4000, 8000)} == {"scale"}
    assert {levels[f"Q{i}"] for i in range(1, 5)} == {"ordinal"} and levels["Q5"] == "scale"           # ratings beside a slider stay as they were


def test_a_place_is_no_count(files):
    d = pd.DataFrame({"Team": [f"Team {i % 8}" for i in range(96)], "Total": RNG.integers(20, 70, 96), "Position": [1 + (i * 5 // 3) % 8 for i in range(96)]})
    meta = files.adopt("quiz", d, {}, {"kind": "upload"})
    best = chooser.suggest_tried(files, meta, "groups", {"outcome": ["Position"], "groups": ["Team"]})
    assert best[0]["procedure"] == "kruskal_wallis" and "rates" not in [s["procedure"] for s in best]
