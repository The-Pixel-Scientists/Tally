# SPDX-License-Identifier: Apache-2.0
"""How long from one date to another, and whether the second has come
(transforms.time_between), from the menu and from Basic's guide."""

import json

import numpy as np
import pandas as pd
import pytest

from conftest import Study
from tally_engine import chooser, quality, transforms
from tally_engine.chooser import cautions, suggest
from tally_engine.datasets import Problem
from tally_engine.transforms import apply

OPENED = ["2025-01-01", "2025-01-10", "2025-02-01", "2025-03-01", None, "2025-03-05"]
CLOSED = ["2025-01-31", None, "2025-01-20", "2025-03-01", "2025-02-02", "2025-04-10"]


@pytest.fixture
def cases(study):
    return study(pd.DataFrame({"opened": pd.to_datetime(OPENED), "closed": pd.to_datetime(CLOSED), "team": list("NSNSNS")})).meta


def made(files, meta, **o):
    done = apply(files, meta["id"], "time_between", {"start": "opened", "end": "closed", **o})
    return files.read_frame(done["meta"]), {v["name"]: v for v in done["meta"]["variables"]}, done["say"]


def test_a_case_still_open_counts_as_far_as_the_last_date_there_is(files, cases):
    df, known, say = made(files, cases)
    np.testing.assert_array_equal(df["days_to_closed"], [30, 90, np.nan, 0, np.nan, 36])
    np.testing.assert_array_equal(df["closed_yet"], [1, 0, 1, 1, 1, 1])
    assert known["days_to_closed"]["measure"] == "scale" and known["closed_yet"]["values"] == {"1": "Yes", "0": "Not yet"}
    assert "0 to 90." in say and "1 case has no closed, so it is counted as far as 10 Apr 2025, the last date there is" in say
    assert "1 case has no time, because closed comes before opened: check those dates." in say


def test_a_day_to_count_to_leaves_what_came_after_it_open(files, cases):
    df, _, say = made(files, cases, until="2025-03-31", unit="weeks", into="w", into_event="done")
    np.testing.assert_allclose(df["w"], [4.29, 11.43, np.nan, 0, np.nan, 3.71])
    np.testing.assert_array_equal(df["done"], [1, 0, 1, 1, 1, 0])
    assert "2 cases have no closed by 31 Mar 2025" in say


def test_a_case_with_no_second_date_can_be_left_out(files, cases):
    df, known, say = made(files, cases, open="leave")
    np.testing.assert_array_equal(df["days_to_closed"], [30, np.nan, np.nan, 0, np.nan, 36])
    assert "closed_yet" not in known and "1 case has no closed, and so no time." in say


def test_a_year_typed_wrong_is_not_when_the_file_was_made(files, study):
    s = study(pd.DataFrame({"opened": pd.to_datetime(["2025-01-01"] * 3), "closed": pd.to_datetime(["2025-01-05", "2205-01-05", None])}))
    df, *_ = made(files, s.meta)
    assert df["days_to_closed"].iloc[2] == 4


def test_an_evening_to_the_next_morning_is_a_day_or_so_many_hours(files, study):
    s = study(pd.DataFrame({"opened": pd.to_datetime(["2025-01-06 22:00", "2025-01-06 08:00"]), "closed": pd.to_datetime(["2025-01-07 07:30", "2025-01-06 17:00"])}))
    assert made(files, s.meta)[0]["days_to_closed"].tolist() == [1, 0]
    assert made(files, s.meta, unit="hours", into="h", into_event="e")[0]["h"].tolist() == [9.5, 9]


@pytest.mark.parametrize("o, why", [({"end": "opened"}, "two different"), ({"end": "team"}, "two dates"), ({"unit": "fortnights"}, "hours, days"), ({"unit": "hours"}, "no time of day"),
                                    ({"until": "soon"}, "2025-06-30"), ({"into": "x", "into_event": "x"}, "different names"), ({"start": "closed", "end": "opened", "until": "2024-01-01"}, "Swap|before")])
def test_what_cannot_be_worked_out_says_why(files, cases, o, why):
    with pytest.raises(Problem, match=why):
        made(files, cases, **o)


def test_basic_offers_it_where_a_length_of_time_is_needed(files, study):
    """Most people have two dates and not a time, and were left there."""
    r = np.random.default_rng(1)
    opened = pd.Timestamp("2024-01-01") + pd.to_timedelta(r.integers(0, 300, 120), "D")
    closed = pd.Series(opened + pd.to_timedelta(r.integers(1, 90, 120), "D")).where(r.random(120) < 0.8)
    s = study(pd.DataFrame({"born": pd.Timestamp("1980-01-01") + pd.to_timedelta(r.integers(0, 9000, 120), "D"), "opened": opened, "closed": closed, "state": np.where(closed.isna(), "Open", "Closed"), "team": r.choice(["N", "S"], 120)}))
    for slots, fills in (({"time": ["opened"], "event": ["closed"]}, {"time": "days_to_closed", "event": "closed_yet"}), ({"time": ["closed"], "event": ["state"]}, {"time": "days_to_closed"}),
                         ({"time": ["closed"], "event": ["opened"]}, {"time": "days_to_closed", "event": "closed_yet"})):
        got = cautions(files, s.meta, "survival", slots)
        assert len(got) == 1, got
        (c,) = got
        assert c["kind"] == "dates_to_time" and c["fills"] == fills and (c["fix"]["start"], c["fix"]["end"]) == ("opened", "closed") and "no closed yet, and count as not over" in c["text"]
    meta = apply(files, s.meta["id"], c["fix"]["op"], json.loads(json.dumps({k: v for k, v in c["fix"].items() if k != "op"})))["meta"]
    now = {role: [name] for role, name in c["fills"].items()} | {"by": ["team"]}
    assert not cautions(files, meta, "survival", now) and suggest(meta, "survival", now)[0]["procedure"] == "kaplan_meier"
    said = study(files.read_frame(meta), known={v["name"]: v for v in meta["variables"]}).run("kaplan_meier", time=now["time"], event=now["event"], by=["team"]).plain()[0]
    assert said.startswith("After ") and " days, half of “" in said and "had had the event (“closed: has it come?” is “Yes”); for “" in said
    (c,) = cautions(files, meta, "survival", {"time": ["days_to_closed"], "event": ["closed"]})
    assert "whether it happened" in c["text"] and "fix" not in c


def test_one_date_alone_cannot_make_a_time(files, study):
    s = study(pd.DataFrame({"opened": pd.to_datetime(["2025-01-01", "2025-01-09"] * 20), "state": ["Open", "Closed"] * 20}))
    (c,) = cautions(files, s.meta, "survival", {"time": ["opened"], "event": ["state"]})
    assert "no second date" in c["text"] and "fix" not in c


def test_hours_are_counted_to_the_end_of_the_day_named(files, study):
    s = study(pd.DataFrame({"opened": pd.to_datetime(["2025-06-30 09:00", "2025-06-29 22:00", "2025-06-30 12:00"]), "closed": pd.to_datetime(["2025-06-30 14:00", None, "2025-07-01 01:00"])}))
    df, _, say = made(files, s.meta, unit="hours", until="2025-06-30", into="h", into_event="e")
    assert df["h"].tolist() == [5, 26, 12] and df["e"].tolist() == [1, 0, 0] and "by 30 Jun 2025" in say
    df, *_ = made(files, s.meta, unit="hours", until="2025-06-30 13:00", into="h2", into_event="e2")
    assert df["h2"].tolist() == [4, 15, 1] and df["e2"].tolist() == [0, 0, 0]


def test_a_time_sheet_has_the_hours_of_each_day_and_of_the_week(files):
    days = {"Employee": [f"E{i}" for i in range(6)]}
    for k, day in enumerate(("Mon", "Tue", "Wed")):
        days |= {f"{day} In": ["8:00", "9:00", "8:30", "22:00", "9:15", None if day == "Wed" else "9:00"], f"{day} Out": ["16:00", "17:30", "16:30", "06:00", "17:00", None if day == "Wed" else "17:00"]}
    s = Study(files, pd.DataFrame(days))
    found, = [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "start_and_finish"]
    assert "Mon, Tue and Wed" in found["detail"] and found["fix"]["label"] == "Work out the hours of all 3"
    made = transforms.time_between(s.meta, files.read_frame(s.meta), found["fix"]["args"])
    assert made["df"]["Mon_hours"].tolist() == [8, 8.5, 8, 8, 7.75, 8] and made["df"]["Hours_worked"].tolist() == [24, 25.5, 24, 24, 23.25, 16]
    s2 = Study(files, made["df"], known=made["known"])
    done = apply(files, s.meta["id"], "time_between", found["fix"]["args"])["meta"]          # as the button does it, on the columns it names alone
    assert {"Mon_hours", "Tue_hours", "Wed_hours", "Hours_worked"} <= {v["name"] for v in done["variables"]}
    assert not [f for f in quality.check(s2.meta, files.read_frame(s2.meta))["findings"] if f["id"] == "start_and_finish"], "done already"


def test_once_the_wait_is_worked_out_the_whole_stay_is_offered(files):
    s = Study(files, pd.DataFrame({"Arrival": ["8:00", "9:10", "10:20", "11:00"], "Seen": ["8:50", "10:30", "10:45", "12:10"], "Left": ["10:00", "12:10", "11:40", "14:30"]}))
    asked = []
    for _ in range(3):
        found = [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "start_and_finish"]
        if not found:
            break
        asked.append((found[0]["fix"]["args"]["start"], found[0]["fix"]["args"]["end"]))
        s.meta = apply(files, s.meta["id"], "time_between", found[0]["fix"]["args"])["meta"]
    assert asked == [("Arrival", "Seen"), ("Arrival", "Left")]


def test_a_break_is_taken_off_and_a_plan_is_not_added_to_what_happened(files):
    at = {"Shift start": ["8:00", "9:00", "8:30"], "Shift end": ["16:00", "17:30", "16:30"], "Break start": ["12:00", "12:30", "12:00"], "Break end": ["12:30", "13:30", "12:15"]}
    s = Study(files, pd.DataFrame(at))
    names = list(files.read_frame(s.meta).columns)
    made = transforms.time_between(s.meta, files.read_frame(s.meta), {"shifts": [names[:2], names[2:]]})
    assert made["df"]["Hours_worked"].tolist() == [7.5, 7.5, 7.75]
    planned = {k.replace("Shift", "Planned").replace("Break", "Actual"): v for k, v in at.items()}
    s = Study(files, pd.DataFrame(planned))
    names = list(files.read_frame(s.meta).columns)
    assert "Hours_worked" not in transforms.time_between(s.meta, files.read_frame(s.meta), {"shifts": [names[:2], names[2:]]})["df"]


def absences(**more):
    """Off on a Monday alone, from a Friday to the Monday after, for two weeks and until nobody knows when."""
    first = pd.to_datetime(["2026-03-02", "2026-03-06", "2026-03-09", "2026-03-10", "2026-03-11", "2026-03-16"])
    last = pd.to_datetime(["2026-03-02", "2026-03-09", "2026-03-20", "2026-03-12", None, "2026-03-17"])
    return pd.DataFrame({"First day off": first, "Last day off": last, "Team": ["Shop", "Office"] * 3, **more})


def test_time_off_counts_both_its_first_day_and_its_last(files):
    meta = files.adopt("Absence", absences(), {}, {"kind": "upload"}, dates=True)
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "how_long_it_took")
    assert found["fix"]["args"]["days"] == "weekdays" and "the first and the last with them" in found["detail"]
    done = apply(files, meta["id"], "time_between", found["fix"]["args"])
    off = files.read_frame(done["meta"])["days_off"]
    assert off.tolist()[:4] == [1, 2, 10, 3] and pd.isna(off[4]) and off[5] == 2
    assert "Public holidays" in done["say"]
    v = next(v for v in done["meta"]["variables"] if v["name"] == "days_off")
    assert v["label"] == "Days off (weekdays)" and chooser.adds_up(v)
    first = chooser.suggest_tried(files, done["meta"], "describe", {"vars": ["days_off"], "by": ["Team"]})[0]
    assert first["procedure"] == "means" and first["options"]["total"]


def test_time_off_that_runs_over_weekends_counts_every_day(files):
    df = pd.DataFrame({"Leave start": pd.date_range("2026-03-02", periods=14), "Leave end": pd.date_range("2026-03-04", periods=14) + pd.to_timedelta([i % 3 for i in range(14)], "D")})
    meta = files.adopt("Leave", df, {}, {"kind": "upload"}, dates=True)
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "how_long_it_took")
    assert found["fix"]["args"]["days"] == "all"
    assert files.read_frame(apply(files, meta["id"], "time_between", found["fix"]["args"])["meta"])["days_off"].tolist()[:3] == [3, 4, 5]


def test_days_as_they_were_are_still_from_one_to_the_other(files):
    meta = files.adopt("Absence", absences(), {}, {"kind": "upload"}, dates=True)
    names = [v["name"] for v in meta["variables"]][:2]
    done = apply(files, meta["id"], "time_between", {"start": names[0], "end": names[1], "unit": "days", "open": "leave"})
    assert files.read_frame(done["meta"])[f"days_to_{names[1]}"].tolist()[:2] == [0, 3]
    assert "the same day for both, and so 0 days" in done["say"]
    with pytest.raises(Problem, match="weekdays only"):
        apply(files, meta["id"], "time_between", {"start": names[0], "end": names[1], "unit": "days", "days": "some"})


@pytest.mark.parametrize("who, start, end, made", [("Volunteer", "Start", "Finish", "hours_volunteered"), ("Employee name", "Clock in", "Clock out", "hours_worked"), ("Runner", "Start", "Finish", "hours_to_Finish")])
def test_the_hours_of_those_who_worked_are_to_be_added_up(files, who, start, end, made):
    df = pd.DataFrame({who: ["Ann Lee", "Bo Khan", "Cy Roy"] * 8, start: ["09:00", "10:00", "13:30", "09:30"] * 6, end: ["12:00", "12:30", "17:00", "15:30"] * 6})
    meta = files.adopt("Log", df, {}, {"kind": "upload"}, dates=True)
    a, b, c = (v["name"] for v in meta["variables"])
    meta = apply(files, meta["id"], "time_between", {"start": b, "end": c})["meta"]
    assert meta["variables"][-1]["name"] == made
    first = chooser.suggest_tried(files, meta, "describe", {"vars": [made], "by": [a]})[0]
    assert bool(first["options"].get("total")) == (who != "Runner")


def test_the_miles_of_each_trip_are_measured():
    from tally_engine.datasets import guess_measure

    assert guess_measure(pd.Series([2.0, 4, 6, 11] * 10), "number", 0, said="Travel (miles)") == "scale"
