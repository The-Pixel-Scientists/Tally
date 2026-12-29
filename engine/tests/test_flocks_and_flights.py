# SPDX-License-Identifier: Apache-2.0
"""What six files of the kind people keep turned up: a lambing record, a
stroke audit, driving tests, a pilot's logbook, prescribing and the
brightness of a star."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import amounts, chooser, dated, quality, textfiles, transforms
from tally_engine.procedures import series
from tally_engine.ratings import in_order
from tally_engine.results import as_said


def finding(files, df: pd.DataFrame, which: str) -> dict | None:
    meta = files.adopt("t", df, {}, {"kind": "upload"}, dates=True)
    return next((f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == which), None)


@pytest.mark.parametrize("said", ["Shearling,2 crop,3 crop,4 crop,Broken mouthed", "Empty,Single,Twin,Triplet,Quad", "Calf,Heifer,Cow", "Chick,Juvenile,Adult", "Fry,Parr,Smolt,Grilse,Salmon", "Seedling,Sapling,Pole,Mature",
                                  "First,Second,Third,Fourth or later", "Solo,Duo,Trio,Quartet", "U11,U13,U15,Seniors", "Under 11,Under 13,Senior"])
def test_how_old_and_how_many_by_name_run_in_an_order(said):
    steps = said.split(",")
    found = in_order(tuple(sorted(steps)))
    assert found and list(found.steps) == steps and found.ranked


def test_rooms_and_marriages_are_in_no_order():
    assert in_order(("Double", "Single", "King")) is None and in_order(("Divorced", "Married", "Single")) is None


def test_the_ages_of_sheep_are_not_amounts(files):
    assert finding(files, pd.DataFrame({"Age": ["Shearling", "2 crop", "3 crop", "4 crop", "Broken mouthed"] * 12, "Lambs": [1, 2] * 30}), "amounts_as_text") is None


def test_a_flight_of_52_minutes_is_no_time_of_day(files):
    minutes = [52, 84, 65, 190, 45, 130] * 10
    df = pd.DataFrame({"Date": pd.date_range("2026-01-03", periods=60, freq="3D"), "Block time": [f"{m // 60}:{m % 60:02}" for m in minutes], "Fuel": np.array(minutes) / 9})
    s = Study(files, df.copy())
    assert dated.moment(s.meta["variables"], lambda n: files.read_frame(s.meta)[n]) is None
    (c,) = chooser.cautions(files, s.meta, "relate", {"vars": [s.meta["variables"][1]["name"], "Fuel"]})
    assert c["kind"] == "how_long_it_was" and c["fix"]["unit"] == "hours" and c["or"]["fix"]["unit"] == "minutes"
    # Trains leave through the day, and go with their date.
    left = df.assign(Date=np.repeat(df["Date"].to_numpy()[:30], 2), **{"Block time": [f"{6 + k % 15}:{k % 50 + 10}" for k in range(60)]}).rename(columns={"Block time": "Time"})
    s = Study(files, left)
    assert dated.moment(s.meta["variables"], lambda n: files.read_frame(s.meta)[n]) == {"date": "Date", "time": "Time"}


def test_a_day_and_month_in_figures_whatever_the_heading():
    said = [f"{d:%d/%m}" for d in pd.date_range("2026-03-20", periods=30)]
    read, year = textfiles.days_of_no_year(pd.Series(said, name="Lambed"), today=dt.date(2026, 12, 28))
    assert year == 2026 and read.min() == pd.Timestamp("2026-03-20") and read.max() == pd.Timestamp("2026-04-18")
    for other in ([f"{k}/{k + 3}" for k in range(4, 30)], [f"{k:02}/{k + 1:02}" for k in range(1, 12)], ["12/10", "9/10", "7/10", "10/10", "8/10", "6/10"]):          # marks, and years from one to the next
        assert textfiles.days_of_no_year(pd.Series(other, name="Lambed")) is None


def test_a_gap_that_is_there_because_it_did_not_apply_says_so(files):
    treated = ["Yes", "No", "No", "No", "No"] * 20
    df = pd.DataFrame({"Treated": treated, "Site": ["A", "B"] * 50, "Minutes": [str(30 + k) if t == "Yes" else "" for k, t in enumerate(treated)], "Notes score": [k if k % 3 == 0 else None for k in range(100)]})
    one = finding(files, df, "mostly_missing")
    notes = {v["name"]: v["note"] for v in one["vars"]}
    assert notes["Minutes"] == "80% missing: given only where Treated is Yes" and notes["Notes_score"] == "66% missing"
    assert "1 variable has an answer for the cases that another variable points to" in one["detail"]


def test_a_code_that_says_who_was_asked_is_told_whole(files):
    one = finding(files, pd.DataFrame({"Kind": [1, 2, 3, 3] * 20, "Dose": [5.5 + k if k % 4 == 0 else None for k in range(80)]}), "mostly_missing")
    assert one["vars"][0]["note"] == "75% missing: given only where Kind is 1"


def test_readings_that_keep_no_step_are_said_to_be_uneven(files):
    apart = np.random.default_rng(3).gamma(1, 6, 60).round() + 1
    when = pd.Timestamp("2026-01-01") + pd.to_timedelta(np.cumsum(apart), unit="D")
    df = pd.DataFrame({"when": when, "mag": 8 + np.sin(np.arange(60) / 6)})
    study = Study(files, df.copy())
    told = [n for n in study.run("smoothing", series=["mag"], time=["when"]).notices() if "not evenly apart" in n]
    assert len(told) == 1 and " of the last, and a tenth after " in told[0]
    assert not any("evenly" in n for n in study.run("control_chart", series=["mag"], time=["when"]).notices())          # only the order of them matters there
    weekly = Study(files, df.assign(when=pd.date_range("2026-01-05", periods=60, freq="7D")))
    assert not any("evenly" in n for n in weekly.run("smoothing", series=["mag"], time=["when"]).notices())


def test_years_left_out_of_a_run_of_them_are_counted():
    assert series.unevenly_apart(pd.Series([y for y in range(1950, 2020) if y not in (1952, 1960, 1961)])).startswith("3 steps between the first and the last have no figure")
    assert series.unevenly_apart(pd.Series(range(1950, 2020))) is None and series.unevenly_apart(pd.Series(np.arange(40) * 0.1)) is None


def test_long_numbers_that_count_time_are_written_out():
    assert series.future_labels(["2461000.5", "2461001.5", "2461005.5", "2461006.5"], 2) == ["2461007.5", "2461008.5"]
    assert series.future_labels(["0.1", "0.2", "0.3"], 2) == ["0.4", "0.5"] and series.future_labels(["1999", "2000"], 1) == ["2001"]


def test_a_percent_sign_at_the_end_of_a_heading_goes_with_its_figures():
    name, say = as_said("Attendance %")
    assert (name, say(91.3)) == ("Attendance %", "91.30%") and as_said("Would you pay 5%")[1](2) == "2.00"


def test_grades_split_in_three_are_numbered_in_their_order(files):
    s = Study(files, pd.DataFrame({"Predicted": [f"{g}{x}" for g in range(3, 9) for x in "-=+"] * 5, "Target": [g for g in range(3, 9) for _ in range(3)] * 5}))
    (c,) = chooser.cautions(files, s.meta, "relate", {"vars": ["Predicted", "Target"]})
    assert c["kind"] == "order_unused" and "from the lowest, 3-, to the highest, 8+" in c["text"]
    made = transforms.apply(files, s.meta["id"], c["fix"].pop("op"), c["fix"])["meta"]
    assert files.read_frame(made)["Predicted"].tolist() == list(range(1, 19)) * 5
    assert "order_unused" not in {c["kind"] for c in chooser.cautions(files, made, "relate", {"vars": ["Predicted", "Target"]})}


def test_a_lens_of_no_power_is_nought(files):
    one = finding(files, pd.DataFrame({"Eye": ["R", "L"] * 30, "Sphere": ["plano", "-0.25", "-0.50", "-1.75", "+0.50", "plano"] * 10}), "numbers_as_text")
    assert "“plano” read as 0" in one["vars"][0]["note"]


def test_minutes_and_seconds_are_no_height():
    assert amounts.read(["20'31\"", "8'05\"", "12'44\"", "15'10\""], "Op time") == ({"20'31\"": pytest.approx(20.517, abs=1e-3), "8'05\"": pytest.approx(8.083, abs=1e-3), "12'44\"": pytest.approx(12.733, abs=1e-3), "15'10\"": pytest.approx(15.167, abs=1e-3)}, "minutes")
    assert amounts.read(["5'11\"", "6'2\"", "5'4\""], "Height at the time") == ({"5'11\"": 71.0, "6'2\"": 74.0, "5'4\"": 64.0}, "inches")


@pytest.mark.parametrize("said, first", [(["01/06/26 0600", "13/06/26 2359", "14/06/26 0617"], "2026-06-01 06:00"), (["01/06/2026 06:00hrs", "13/06/2026 14:00 hrs"], "2026-06-01 06:00"), (["3 Jan 2026 0730", "4 Jan 2026 1730"], "2026-01-03 07:30")])
def test_a_time_of_four_figures_after_the_date(said, first):
    when, _, lost = textfiles.dates(pd.Series(said))
    assert when.iloc[0] == pd.Timestamp(first) and not lost and when.notna().all()


def test_four_figures_that_are_no_time_after_a_date():
    assert textfiles.dates(pd.Series(["01/06/26 2460", "13/06/26 0777", "14/06/26 9999"]))[0] is None


def test_more_units_are_told_with_their_figures():
    assert as_said("Yield 2025 (t/ha)")[1](5.1) == "5.10\u00a0t/ha" and as_said("Surface Ra (µm)")[0] == "Surface Ra" and as_said("Attitude (A)")[0] == "Attitude (A)"
