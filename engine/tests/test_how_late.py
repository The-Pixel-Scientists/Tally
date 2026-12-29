"""A target date and the day it came; a sleep diary; midnight as 24:00; a rating by the day it was given."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import amounts, chooser, dated, quality, transforms

DAY = pd.Timestamp("2026-01-05")


def ids(files, meta):
    return {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}


def applications(files):
    asked = [DAY + pd.Timedelta(days=i) for i in range(40)]
    due = [d + pd.Timedelta(days=56) for d in asked]
    came = [d + pd.Timedelta(days=int(i % 9) - 4) if i % 10 else pd.NaT for i, d in enumerate(due)]
    return files.adopt("plans", pd.DataFrame({"Valid from": asked, "Target date": due, "Decision date": came}), {}, {"kind": "upload"})


def test_early_is_below_nought_and_no_slip(files):
    meta = applications(files)
    found = ids(files, meta)
    assert found["how_late"]["ways"][0]["args"]["into"] == "days_after_Target_date" and "how_long_it_took" in found
    out = transforms.apply(files, meta["id"], "time_between", found["how_late"]["ways"][0]["args"])
    meta = files.read_meta(meta["id"])
    late = files.read_frame(meta)["days_after_Target_date"]
    assert late.dropna().tolist() == [i % 9 - 4 for i in range(40) if i % 10] and late.isna().sum() == 4
    assert next(v["label"] for v in meta["variables"] if v["name"] == "days_after_Target_date") == "Days after Target date"
    assert "check those dates" not in out["say"] and "below 0" in out["say"]
    after = ids(files, meta)
    assert "how_late" not in after and "how_long_it_took" in after              # one worked out does not hide the other


@pytest.mark.parametrize("chosen", [["Decision_date", "Target_date"], ["Target_date", "Decision_date"]])
def test_the_two_dates_set_against_each_other_are_how_late_it_was(files, chosen):
    meta = applications(files)
    one = chooser.cautions(files, meta, "relate", {"vars": chosen})[0]
    assert (one["fix"]["start"], one["fix"]["end"]) == ("Target_date", "Decision_date") and one["fills"] == {"vars": ["days_after_Target_date"]}


def test_what_began_and_ended_the_wrong_way_round_is_still_a_slip(files):
    meta = files.adopt("s", pd.DataFrame({"Opened": [DAY, DAY], "Closed": [DAY + pd.Timedelta(days=3), DAY - pd.Timedelta(days=3)]}), {}, {"kind": "upload"})
    assert "check those dates" in transforms.apply(files, meta["id"], "time_between", {"start": "Opened", "end": "Closed", "open": "leave"})["say"]
    assert not dated.against_a_target("Opened", "Due") and not dated.against_a_target("Due", "Expected")


def test_bed_and_getting_up_are_a_night(files):
    beds, ups = [f"{(22 + i % 3) % 24:02d}:{i:02d}" for i in range(30)], [f"06:{i:02d}" for i in range(30)]
    meta = files.adopt("sleep", pd.DataFrame({"Went to bed": beds, "Got up": ups}), {}, {"kind": "upload"})
    fix = ids(files, meta)["start_and_finish"]["fix"]["args"]
    assert (fix["start"], fix["end"]) == ("Went_to_bed", "Got_up")


def test_a_logger_that_writes_midnight_as_24(files):
    hours = [f"{h:02d}:00" for h in range(1, 25)]
    assert amounts.read(hours, "Time") is None and amounts.read(["72:05", "30:10", "12:00"], "Time") is not None
    meta = files.adopt("no2", pd.DataFrame({"Date": np.repeat([DAY + pd.Timedelta(days=i) for i in range(20)], 24), "Time": hours * 20, "NO2 (µg/m³)": np.arange(480) % 37 + 0.5}), {}, {"kind": "upload"})
    found = ids(files, meta)
    assert "date_in_parts" in found and "amounts_as_text" not in found


@pytest.mark.parametrize("label, averaged", [("High Street NO2 (µg/m³)", True), ("Lead (mg/kg)", True), ("Noise (dB)", True), ("Sales (£)", False), ("Visits", False)])
def test_a_concentration_is_averaged(label, averaged):
    assert chooser.to_average({"name": "x", "label": label, "type": "number", "measure": "scale"}) is averaged


def test_a_rating_by_date_offers_its_numbers(files):
    words = ["1 - Very dissatisfied", "2 - Dissatisfied", "3 - Neutral", "4 - Satisfied", "5 - Very satisfied"]
    meta = files.adopt("csat", pd.DataFrame({"Date": [DAY + pd.Timedelta(days=i) for i in range(60)], "Satisfaction": [words[i * 7 % 5] for i in range(60)]}), {}, {"kind": "upload"})
    one = next(c for c in chooser.cautions(files, meta, "series", {"series": ["Satisfaction"], "time": ["Date"]}) if c["kind"] == "ratings_as_words")
    assert one["fix"]["op"] == "autorecode"


def test_on_time_is_a_yes_or_a_no(files):
    """What most people ask of a target date is how many met it."""
    meta = applications(files)
    way = ids(files, meta)["how_late"]["ways"][1]
    out = transforms.apply(files, meta["id"], way["op"], {**way["args"], "on": "2000-01-01"})
    met, came = files.read_frame(out["meta"])["Decision_date_on_time"], [i for i in range(40) if i % 10]
    assert met.dropna().tolist() == [float(i % 9 - 4 <= 0) for i in came] and "4 cases still to come are left out" in out["say"]
    assert out["meta"]["variables"][-1]["label"] == "Decision date by Target date" and "how_late" not in ids(files, out["meta"])
    past = transforms.apply(files, meta["id"], "on_time", {**way["args"], "on": "2099-01-01", "into": "met"})
    assert int((files.read_frame(past["meta"])["met"] == 0).sum()) == int((met == 0).sum()) + 4 and "count as late" in past["say"]


@pytest.mark.parametrize("goal, slots, fills", [
    ("describe", {"vars": ["Decision_date"]}, None),
    ("describe", {"vars": ["Target_date", "Decision_date"]}, {"vars": ["Decision_date_on_time"]}),
    ("groups", {"outcome": ["Decision_date"], "groups": ["Officer"]}, {"outcome": ["Decision_date_on_time"]})])
def test_the_guide_offers_on_time_beside_how_late(files, goal, slots, fills):
    meta = applications(files)
    meta = files.adopt("plans2", files.read_frame(meta).assign(Officer=["A", "B"] * 20), {}, {"kind": "upload"})
    (way,) = chooser.cautions(files, meta, goal, slots)[0]["ways"]
    assert way["fix_label"] == "On time, yes or no" and way["becomes"] == "Decision_date_on_time" and way.get("fills") == fills


def test_the_day_it_was_asked_for_is_not_on_time(files):
    meta = applications(files)
    assert not any("ways" in c for c in chooser.cautions(files, meta, "describe", {"vars": ["Valid_from"]}))
