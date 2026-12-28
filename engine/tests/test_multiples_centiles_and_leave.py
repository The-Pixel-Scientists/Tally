"""Rain of nil and a trace, 3.4x, ages of 5;09, centiles, days of leave beside
hours worked, and answers of Yes - some and Yes - a lot."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import amounts, quality, ratings, ticks, transforms

RNG = np.random.default_rng(79)


def finding(files, name, column, kind="amounts_as_text"):
    meta = files.adopt("f", pd.DataFrame({name: column}), {}, {"kind": "upload"}, dates=True)
    said = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == kind]
    return meta, said[0] if said else None


def test_nil_is_no_rain_and_a_trace_is_less_than_the_least(files):
    rain = RNG.choice(["2.4mm", "0.6mm", "11mm", "trace", "nil"], 60).tolist()
    meta, said = finding(files, "Rainfall", rain)
    assert said
    transforms.apply(files, meta["id"], said["fix"]["op"], said["fix"]["args"])
    got = files.read_frame(files.read_meta(meta["id"]))["Rainfall"]
    want = {"2.4mm": 2.4, "0.6mm": 0.6, "11mm": 11.0, "trace": 0.3, "nil": 0.0}
    assert got.tolist() == pytest.approx([want[r] for r in rain])
    assert "“nil” read as 0" in str(said) and "trace” as near as can be" in str(said)


def test_nil_elsewhere_is_left_as_it_was():
    table, _ = amounts.as_written(["2.4mm", "0.6mm", "11mm", "trace"], "Crack width")
    assert "trace" not in table


@pytest.mark.parametrize("said, number", [("3.4x", 3.4), ("10x", 10.0), ("0.8 ×", 0.8)])
def test_so_many_times(said, number):
    table, unit = amounts.as_written([said, "1.2x", "2.5x", "4.1x"], "ROAS")
    assert table[said] == number and unit == "times"


def test_ages_of_years_and_months_after_a_semicolon():
    ages = ["5;09", "6;00", "4;11", "5;03", "5;03.14"]
    table, unit = amounts.as_written(ages, "CA")
    assert unit == "months" and [table[a] for a in ages] == [69, 72, 59, 63, 63]
    assert ticks.separator_in(ages, [1] * 5) is None


def test_choices_after_a_semicolon_are_still_choices():
    chosen = ["1;3", "2;5", "1;2;5", "4", "3;4"] * 4
    assert ticks.separator_in(chosen, [1] * len(chosen)) == ";"


def test_centiles():
    said = ["<1st", "2nd", "16th", "25th", "99.6th", "0.4th", ">99th"]
    table, _ = amounts.as_written(said, "Weight centile")
    assert [table[s] for s in said] == [0.5, 2, 16, 25, 99.6, 0.4, 99]
    assert not amounts.as_written(["1st", "2nd", "3rd", "4th"], "Finishing order")


def test_days_of_leave_do_not_turn_hours_worked_into_days(files):
    n = 40
    d = pd.DataFrame({"Worked": [f"{RNG.integers(18, 42)}:{RNG.integers(10, 60)}" for _ in range(n)], "Annual leave left": [f"{k} days" for k in RNG.integers(1, 28, n)]})
    worked = d["Worked"].tolist()
    meta = files.adopt("f", d, {}, {"kind": "upload"}, dates=True)
    said = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "amounts_as_text")
    transforms.apply(files, meta["id"], said["fix"]["op"], said["fix"]["args"])
    got = files.read_frame(files.read_meta(meta["id"]))["Worked"]
    assert got.tolist() == pytest.approx([int(w[:2]) + int(w[3:]) / 60 for w in worked])


@pytest.mark.parametrize("steps", [
    ("No", "Yes - some", "Yes - a lot"), ("No", "Yes – to some extent", "Yes – definitely"), ("No", "Yes, mild", "Yes, moderate", "Yes, severe"), ("No", "A bit", "A lot"),
])
def test_yes_and_how_much_is_in_order(steps):
    assert ratings.in_order(tuple(reversed(steps))).steps == steps


def test_yes_and_which_is_not():
    assert ratings.in_order(("No", "Yes - email", "Yes - phone")) is None
    assert ratings.in_order(("No", "Yes - current", "Yes - previous")) is None


def test_a_flag_beside_a_reading_past_the_limit():
    table, _ = amounts.as_written(["1.2", "4", "5", "6 H", "9 H", "<1", ">200 H"], "CRP")
    assert (table["6 H"], table["<1"], table[">200 H"]) == (6, 0.5, 200) and amounts.a_guess("<1", "CRP")


def test_pregnancies_and_births(files):
    said = RNG.choice(["G1P0", "G2P1", "G3P1+1", "G4 P2"], 40).tolist()
    meta, one = finding(files, "G/P", said, "two_readings")
    out = transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])
    made = [v for v in files.read_meta(meta["id"])["variables"] if v["type"] == "number"]
    got = files.read_frame(files.read_meta(meta["id"]), [v["name"] for v in made])
    assert out and [v["label"] for v in made] == ["Pregnancies", "Births"]
    assert got.iloc[:, 0].tolist() == [int(s[1]) for s in said] and got.iloc[:, 1].tolist() == [int(s.replace(" ", "")[3]) for s in said]


@pytest.mark.parametrize("form, days", [("%a", 21), ("%A", 21)])
def test_the_day_of_the_week_says_the_year(files, form, days):
    at = pd.date_range("2021-11-03", periods=days)
    d = pd.DataFrame({"Date": at.strftime("%d %b"), "Day": at.strftime(form), "Steps": RNG.integers(2000, 9000, days)})
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    one = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "dates_no_year")
    assert one["fix"]["args"]["year"] == 2021 and "when the days were those in Day" in str(one) and "right days of the week" in str(one)
    d["Day"] = RNG.permutation(d["Day"])                    # not the days of these dates in any year
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    one = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "dates_no_year")
    assert "when the days were" not in str(one)


def test_how_long_a_run_took_is_no_time_of_day(files):
    n = 40
    took = [f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" for s in RNG.integers(1500, 7000, n)]
    at = [f"{h:02d}:{m:02d}" for h, m in zip(RNG.integers(6, 22, n), RNG.integers(0, 60, n))]
    for column, told in ((took, False), (at, True)):
        d = pd.DataFrame({"Date": np.repeat(pd.date_range("2026-01-01", periods=n // 2), 2), "Time": column, "Distance": RNG.integers(3, 20, n)})
        meta = files.adopt("f", d, {}, {"kind": "upload"}, dates=True)
        assert ("date_in_parts" in {f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]}) == told


def test_no_bags_is_none_of_them(files):
    said = RNG.choice(["½ bag", "1 bag", "2 bags", "none"], 40).tolist()
    meta, one = finding(files, "Compost", said)
    assert "“none” read as 0" in str(one)
    transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])
    assert files.read_frame(files.read_meta(meta["id"]))["Compost"].tolist() == [{"½ bag": 0.5, "1 bag": 1, "2 bags": 2, "none": 0}[s] for s in said]
    assert not amounts.of_things("kg") and not amounts.of_things("miles") and not amounts.of_things("hours")
