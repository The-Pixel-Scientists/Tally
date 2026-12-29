# SPDX-License-Identifier: Apache-2.0
"""Amounts typed with their units (amounts.py): read as a person reads them,
all in one unit, and nothing that is not an amount."""

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from conftest import Study
from tally_engine import amounts, chooser, datasets, quality, textfiles, transforms


@pytest.mark.parametrize("typed, numbers, unit", [
    (["00:16:06", "1:02:30", "0:45:00"], [16.1, 62.5, 45], "minutes"),
    (["72:05", "8:30", "45:12"], [72 + 5 / 60, 8.5, 45.2], "minutes"),
    (["1h 20m", "2 hours", "45 mins", "1 hour and 5 minutes"], [80, 120, 45, 65], "minutes"),
    (["27 mins", "5 min", "90 minutes"], [27, 5, 90], "minutes"),
    (["2 years 3 months", "18 months", "4 yrs"], [27, 18, 48], "months"),
    (["3 days", "1 day", "12 days"], [3, 1, 12], "days"),
    (["2 days 6 hours", "5 days", "9 days 12h"], [2.25, 5, 9.5], "days"),
    (["7/10", "10/10", "3 / 10"], [7, 10, 3], "out of 10"),
    (["1", ".62**", "-.41**", "-.12", ".25*"], [1, 0.62, -0.41, -0.12, 0.25], ""),
    (["12.4 km", "7 mi", "1500m", "800m"], [12.4, 11.27, 1.5, 0.8], "km"),
    (["12.4†", "13", "11.8", "12.1*"], [12.4, 13, 11.8, 12.1], ""),
    (["3*", "4*", "5*"], [3, 4, 5], "stars"),
    (["+0:37", "+1:14", "+1:03:55"], [37 / 60, 1 + 14 / 60, 63 + 55 / 60], "minutes"),
    (["7 out of 10", "2 out of 10", "3/10"], [7, 2, 3], "out of 10"),
    (["£1.2k", "£900", "£2.5m"], [1200, 900, 2_500_000], ""),
    (["15k", "2.5k", "900"], [15_000, 2500, 900], ""),
    (["5'11\"", "6'", "5’ 4”"], [71, 72, 64], "inches"),
    (["11 st 4 lb", "9 stone", "12st 10lbs"], [158, 126, 178], "pounds"),
    (["12 kg", "9.5kg", "1,200 kg"], [12, 9.5, 1200], "kg"),
    (["5 stars", "1 star", "3 stars"], [5, 1, 3], "stars"),
    (["5m", "12m", "7.5m"], [5, 12, 7.5], "m"),
    (["−3 °C", "4 °C", "11.5 °C"], [-3, 4, 11.5], "°C"),
])
def test_an_amount_is_read_as_it_is_said(typed, numbers, unit):
    table, said = amounts.read(typed)
    assert [table[t] for t in typed] == pytest.approx(numbers) and said == unit


@pytest.mark.parametrize("typed", [
    ["14:05:33", "09:12:01", "18:44:10"],                       # times of day
    ["14:05", "09:12", "18:44"],
    ["18-24", "25-34", "35-44", "45+"],
    ["1st", "2nd", "3rd", "4th"],
    ["7B", "8B", "9B"],
    ["HU1 2AB", "LS2 9JT", "YO1 7HH"],
    ["3 March", "4 March", "5 March"],
    ["1/2", "3/4", "5/8"],
    ["1 or more", "2 or more", "3 or more"],
    ["10 and under", "11 and under", "12 and under"],
    ["Week 1", "Week 2", "Week 3"],
    ["5 stars", "5 star"],                                      # one amount
    ["2 High Street", "7 Station Road", "9 Church Lane"],
    ["30", "45", "1 hour"],                                     # those are minutes, and nothing says so
    ["1", "2", "2 weeks", "3 days"],
    ["1 month", "10 days", "2 years"],                          # a month is no fixed number of days
])
def test_what_is_no_amount_is_left_alone(typed):
    found = amounts.read(typed)
    assert found is None or len(found[0]) < 0.9 * len(typed)


@pytest.mark.parametrize("heading, typed, unit", [
    ("weekly_hours", ["37.5", "40", "20", "16 hrs"], "hours"),
    ("How long have you worked here? (years)", ["2", "7", "12", "3 yrs"], "years"),
    ("Weight in kilograms", ["61", "74", "82 kg"], "kg"),
    ("How long is your visit?", ["2 days", "3 days", "5 days", "4", "7"], "days"),
    ("Water drunk each day (litres)", ["1", "1.5", "2", "3", "2 litres"], "litres"),
    ("Weight in kg at 6 weeks", ["9 lb", "10 lb", "11 lb", "5", "6"], None),
    ("How many days or weeks were you away?", ["1", "2", "3", "5", "2 weeks"], None),
    ("How long have you lived here?", ["1", "2", "3", "5", "10", "6 months"], None),
    ("How long have you lived here?", ["2", "3", "5", "10", "4 months", "6 months"], None),
])
def test_numbers_with_no_unit_take_one_only_where_the_heading_or_most_answers_say(heading, typed, unit):
    found = amounts.read(typed, heading)
    if unit is None:
        assert found is None or len(found[0]) < 0.9 * len(typed)
    else:
        assert found[1] == unit and [found[0][t] for t in typed] == pytest.approx([float(t.split()[0]) for t in typed])


def test_the_label_says_the_unit_once():
    assert amounts.named("Time taken", "minutes") == "Time taken (minutes)"
    assert amounts.named("Time taken (mins)", "minutes") == "Time taken (mins)"
    assert amounts.named("Score /10", "out of 10") == "Score /10" and amounts.named("Score", "out of 10") == "Score (out of 10)"
    assert amounts.named("Pay", "") == "Pay" and amounts.named("Weight in kg", "kg") == "Weight in kg"


def test_the_data_check_offers_it_and_the_guide_too(files):
    n = 40
    df = pd.DataFrame({"Time taken": [f"00:{10 + i:02d}:30" for i in range(n)], "Score": [f"{1 + i % 10}/10" for i in range(n)], "Team": ["Red", "Blue"] * 20})
    df.loc[3, "Time taken"] = "N/A"
    s = Study(files, df)
    found = {f["id"]: f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"]}
    assert [v["note"] for v in found["amounts_as_text"]["vars"]] == ["such as “00:10:30”, read as 10.5 minutes", "such as “1/10”, read as 1 out of 10"]
    (c,) = chooser.cautions(files, s.meta, "groups", {"outcome": ["Time_taken"], "groups": ["Team"]})
    assert c["kind"] == "numbers_as_text"
    done = transforms.apply(files, s.meta["id"], c["fix"]["op"], {"vars": ["Time_taken", "Score"]})
    got, info = files.read_frame(done["meta"]), {v["name"]: v for v in done["meta"]["variables"]}
    assert got["Time_taken"].iloc[0] == 10.5 and got["Time_taken"].isna().sum() == 1 and got["Score"].iloc[9] == 10
    assert info["Time_taken"]["label"] == "Time taken (minutes)" and info["Score"]["label"] == "Score (out of 10)" and info["Time_taken"]["type"] == "number"
    assert not {"amounts_as_text", "numbers_as_text"} & {f["id"] for f in quality.check(done["meta"], got)["findings"]}


@pytest.mark.parametrize("typed, first, way", [
    (["13/03/24", "01/11/23", "28/02/29"], "2024-03-13", "day"),
    (["3/13/24", "11/1/2023", "2/28/98"], "2024-03-13", "month"),
    (["03/04/24", "05/06/24", "07/08/24"], "2024-04-03", "either"),
    (["13.3.24", "1.11.23", "28.2.24"], "2024-03-13", "day"),
    ([f"15/{m:02d}/24" for m in range(1, 13)], "2024-01-15", "day"),
    (["13-03-24", "21-04-24", "02-05-24", "28-06-24"], "2024-03-13", "day"),
])
def test_dates_with_two_figures_for_the_year(typed, first, way):
    got, how, _ = textfiles.dates(pd.Series(typed))
    assert got is not None and got.iloc[0] == pd.Timestamp(first) and how == way


@pytest.mark.parametrize("typed", [
    ["24/03/13", "24/03/14", "24/04/15", "23/01/26"],           # the year first, or the 24th of March in 2013 and in 2014
    ["25/12/19", "25/12/20", "25/12/21", "25/12/22"],           # four days, or four Christmases
    [f"{y}-{m:02d}-01" for y in (23, 24) for m in range(1, 13)],                    # and the first of every month
    [f"{y}/{m:02d}/01" for y in (23, 24) for m in range(1, 13)],
    [f"{y}-{m:02d}-15" for y in (23, 24) for m in range(1, 13)],
    ["23-03-31", "23-06-30", "23-09-30", "23-12-31", "24-03-31"],                   # the end of each quarter
    ["1.2.10", "1.2.11", "2.1.10", "2.3.12"],                   # numbers of headings
])
def test_what_may_not_be_a_date_stays_as_it_is(typed):
    assert textfiles.dates(pd.Series(typed))[0] is None


def test_lengths_of_time_in_a_workbook_are_numbers(files, tmp_path):
    """Excel's [h]:mm:ss came in as the text "0 days 01:07:00"."""
    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["Call length", "Leave", "Team"])
    for i in range(6):
        book.active.append([dt.timedelta(minutes=67 * i, seconds=30) if i != 2 else None, dt.timedelta(days=i + 1), "AB"[i % 2]])
    for r in book.active.iter_rows(min_row=2):
        r[0].number_format = r[1].number_format = "[h]:mm:ss"
    book.save(tmp_path / "calls.xlsx")
    df, known, details = datasets.read_upload(str(tmp_path / "calls.xlsx"), "calls.xlsx")
    frame, variables = datasets.adopt_frame(df.copy(), known)
    meta = files.adopt("calls", df, known, {"kind": "upload", **details}, dates=True)
    for described in (variables, meta["variables"]):
        assert [(v["name"], v["type"], v.get("label")) for v in described] == [("Call_length", "number", "Call length (minutes)"), ("Leave", "number", "Leave (days)"), ("Team", "text", "")]
    assert frame["Call_length"].iloc[1] == 67.5 and files.read_frame(meta)["Leave"].tolist() == [1, 2, 3, 4, 5, 6]


def test_a_few_amounts_in_thousands_among_plain_ones_are_kept(files):
    """The button said it would read them all, and lost each one with a k."""
    paid = [f"£{n}" for n in range(500, 530)] + [f"£1.{n}k" for n in range(1, 10)] + ["£2k"]
    s = Study(files, pd.DataFrame({"Paid": paid}))
    made = transforms.as_numbers(s.meta, files.read_frame(s.meta), {"vars": ["Paid"]})
    assert made["df"]["Paid"].notna().all() and made["df"]["Paid"].max() == 2000 and "missing" not in made["say"]


def test_readings_past_a_limit_are_numbers_and_not_left_out(files):
    """The lowest and the highest cases were the ones that became missing."""
    df = pd.DataFrame({"Lead": ["<0.5"] * 9 + [f"{x / 10:.1f}" for x in range(5, 36)], "CRP": [">200"] * 2 + [str(n) for n in range(38)],
                       "Age": ["<18", "Under 18", "90+", "90 or over"] + [str(n) for n in range(20, 56)], "Children": ["None", "1", "2", "3 or more"] * 10,
                       "Rooms": ["1", "2", "3", ">3"] * 10, "How many cats?": ["None", "1", "2", "3"] * 10, "Marks": ["None", "1", "2", "3"] * 10})
    s = Study(files, df)
    found = {f["id"]: f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"]}
    notes = {v["name"]: v["note"] for v in found["past_limits"]["vars"]}
    assert set(notes) == {"Lead", "CRP", "Age"} and notes["Lead"] == "“<0.5” read as 0.25 (9 cases, 22%)" and "“<18” read as 18" in notes["Age"]
    assert [v["name"] for v in found["numbers_as_text"]["vars"]] == ["How_many_cats", "Marks"], "none of them is a number, and none of the marks is nobody's guess"
    assert "no_answer_text" not in found
    made = transforms.as_numbers(s.meta, files.read_frame(s.meta), {"vars": ["Lead", "CRP", "Age", "How_many_cats"]})
    got = made["df"]
    assert got["Lead"].iloc[0] == 0.25 and got["CRP"].iloc[0] == 200 and got["Age"].tolist()[:4] == [18, 18, 90, 90] and got["How_many_cats"].iloc[0] == 0
    assert got[["Lead", "CRP", "Age", "How_many_cats"]].notna().all().all() and "9 below a limit now half of it" in made["say"] and "missing" not in made["say"]
    assert transforms.as_numbers(s.meta, files.read_frame(s.meta), {"vars": ["Marks"]})["df"]["Marks"].isna().sum() == 10


@pytest.mark.parametrize("heading, typed, numbers, unit", [
    ("Years at this address", ["1", "2", "3", "5", "10", "6 months"], [1, 2, 3, 5, 10, 0.5], "years"),       # and no month is made of ten years
    ("How long in post (years)", ["1", "4", "18 months", "2 years 6 months", "9"], [1, 4, 1.5, 2.5, 9], "years"),
    ("Hours worked each week", ["16", "20", "37.5", "30 mins"], [16, 20, 37.5, 0.5], "hours"),
    ("In a typical week, how many hours do you care for someone?", ["10", "35", "90 minutes"], [10, 35, 1.5], "hours"),
    ("Age", ["4", "7", "9", "11", "9 months"], [4, 7, 9, 11, 0.75], "years"),
    ("Age of second child", ["4", "7", "9", "9 months"], [4, 7, 9, 0.75], "years"),
    ("Age in months", ["14", "9", "20", "2 years"], [14, 9, 20, 24], "months"),
    ("Time taken (minutes)", ["40", "25", "1h 20m", "1 hour"], [40, 25, 80, 60], "minutes"),
])
def test_a_heading_that_asks_for_a_unit_of_time_gets_all_in_it(heading, typed, numbers, unit):
    table, said = amounts.read(typed, heading)
    assert said == unit and [table[t] for t in typed] == pytest.approx(numbers)


@pytest.mark.parametrize("said, hours", [("09:05", 9 + 5 / 60), ("17:45:00", 17.75), ("5:30 pm", 17.5), ("5.30pm", 17.5), ("12:15 a.m.", 0.25), ("12 pm", 12), ("9am", 9), ("noon", 12), ("Midnight", 0), ("24:00", 0),
                                         ("9", None), ("9.30", None), ("25:00", None), ("13 pm", None), ("late", None), ("9:75", None)])
def test_a_time_of_day_is_hours_after_midnight(said, hours):
    assert amounts.time_of_day(said) == (hours if hours is None else pytest.approx(hours))


def test_a_wait_is_in_minutes_and_may_be_below_nothing(study):
    """In a clinic most are seen within the hour, and one seen a little early did not wait 23 hours."""
    from tally_engine import chooser

    s = study(pd.DataFrame({"Due": ["10:00", "10:15", "10:30", "23:50"] * 5, "Arrived": ["09:55", "10:15", "10:33", "00:05"] * 5, "Seen": ["10:20", "10:25", "11:10", "00:30"] * 5, "GP": ["Shah", "Jones"] * 10}))
    df = s.files.read_frame(s.meta)
    late = transforms.time_between(s.meta, df, {"start": "Due", "end": "Arrived", "unit": "days"})
    assert late["df"]["minutes_to_Arrived"].tolist()[:4] == [-5, 0, 3, 15] and "5 cases have Arrived a little before Due, so those are below 0. 5 cases end earlier" in late["say"]
    assert transforms.time_between(s.meta, df, {"start": "Arrived", "end": "Seen", "unit": "hours"})["df"]["hours_to_Seen"].tolist()[:2] == [0.42, 0.17]
    (said,) = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Seen"], "groups": ["GP"]}) if c["kind"] == "clock_hours"]
    assert said["fix"] == {"op": "time_between", "start": "Arrived", "end": "Seen", "unit": "minutes", "into": "minutes_to_Seen"} and said["becomes"] == "minutes_to_Seen"
    found = {f["id"]: f for f in quality.check(s.meta, df)["findings"]}["start_and_finish"]
    assert [v["name"] for v in found["vars"]] == ["Arrived", "Seen"]


def test_a_journey_starts_when_it_departs_and_a_stay_when_they_arrive():
    said = lambda *names: amounts.start_and_finish({n: n for n in names})
    assert said("Depart", "Arrive") == ("Depart", "Arrive") and said("Arrived", "Left") == ("Arrived", "Left") and said("Left_home", "Got there") == ("Left_home", "Got there")
    assert said("Arrival time", "Seen", "Departure time") == ("Arrival time", "Seen") and said("Arrive") is None


def test_dates_that_hold_a_time_can_be_counted_in_minutes(study):
    at = pd.Timestamp("2026-01-05 10:00")
    s = study(pd.DataFrame({"Logged": [at, at, at], "Answered": [at + pd.Timedelta(minutes=m) for m in (3, 40, 95)]}))
    made = transforms.time_between(s.meta, s.files.read_frame(s.meta), {"start": "Logged", "end": "Answered", "unit": "minutes", "open": "leave"})
    assert made["df"]["minutes_to_Answered"].tolist() == [3, 40, 95]


def test_birds_that_were_there_and_not_counted(study):
    """c.20, 10+ and X among the counts of a survey, and a studio among flats."""
    counts = ["1", "2", "3", "4", "7", "12", "15", "c20", "10+", "present", "X"] * 4
    s = study(pd.DataFrame({"Count": counts, "Beds": ["1", "2", "3", "Studio"] * 11}))
    df = s.files.read_frame(s.meta)
    found = {v["name"]: f for f in quality.check(s.meta, df)["findings"] for v in f["vars"]}
    assert found["Count"]["id"] == "typed_by_hand" and found["Beds"]["id"] == "numbers_as_text"
    made = transforms.as_numbers(s.meta, df, {"vars": ["Count", "Beds"]})["df"]
    assert made["Count"].fillna(-1).tolist()[:11] == [1, 2, 3, 4, 7, 12, 15, 20, 10, -1, -1] and made["Beds"].tolist()[:4] == [1, 2, 3, 0]


def test_the_hours_between_two_times_of_day(study):
    """A timesheet's Start and Finish, and a sleep diary's nights, had no way to a length of time."""
    s = study(pd.DataFrame({"Start": ["9:05", "8:30 am", "22:15", None, "7:00", "10 pm"], "Finish": ["5:30 pm", "12 noon", "07:00", "17:00", "7:00", "6am"], "Day": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]}))
    df = s.files.read_frame(s.meta)
    df["Finish"] = df["Finish"].replace({"12 noon": "noon"})
    made = transforms.time_between(s.meta, df, {"start": "Start", "end": "Finish", "unit": "days", "open": "so_far"})
    assert made["df"]["hours_to_Finish"].fillna(-1).tolist() == [8.42, 3.5, 8.75, -1, 0, 8] and made["known"]["hours_to_Finish"]["label"] == "Time from Start to Finish (hours)"
    assert "2 cases end earlier on the clock than they start, so they are taken to end the next day." in made["say"]
    with pytest.raises(datasets.Problem, match="two times of day such as 09:05 and 5:30 pm. Day holds answers such as “Mon”"):
        transforms.time_between(s.meta, df, {"start": "Start", "end": "Day"})


def test_a_blood_pressure_is_two_readings(study):
    typed = ["120/80", "135/85", "118 / 76", "142/91 mmHg", None, "refused", "150/95", "128/79", "131/84", "125/70", "122/81", "119/77"]
    s = study(pd.DataFrame({"BP": typed, "due": ["25/12", "14/11", "30/10"] * 4, "mark": ["55/60", "42/60", "58/60"] * 4, "NHS_no": [f"943 476 {5900 + i}" for i in range(12)], "ring": [f"07700 9001{i}" for i in range(10, 22)], "far": ["1 200", "13 450", "2 000 000"] * 4}))
    df = s.files.read_frame(s.meta)
    found = {f["id"]: f for f in quality.check(s.meta, df)["findings"]}
    assert [v["name"] for v in found["two_readings"]["vars"]] == ["BP"] and "120 systolic and 80 diastolic" in found["two_readings"]["vars"][0]["note"]
    # Three, three and four figures are a number somebody is known by, and "1 200" is how some write 1,200.
    assert [v["name"] for v in found["numbers_as_text"]["vars"]] == ["far"]
    fix = found["two_readings"]["fix"]
    meta = transforms.apply(s.files, s.meta["id"], fix["op"], fix["args"])["meta"]
    after = s.files.read_frame(meta)
    assert [v["name"] for v in meta["variables"]][:3] == ["BP", "BP_systolic", "BP_diastolic"] and next(v["label"] for v in meta["variables"] if v["name"] == "BP_diastolic") == "BP (diastolic)"
    assert after["BP_systolic"].fillna(0).tolist() == [120, 135, 118, 142, 0, 0, 150, 128, 131, 125, 122, 119] and after["BP_diastolic"].iloc[3] == 91
    assert "two_readings" not in {f["id"] for f in quality.check(meta, after)["findings"]}
    with pytest.raises(datasets.Problem, match="not all two numbers"):
        transforms.split_pair(s.meta, df, {"vars": ["due"]})


def test_hours_worked_and_shifts_are_lengths_of_time():
    read = amounts.read(["1:30", "0:45", "2:06", "10:00"], "Overtime")
    assert read[1] == "hours" and read[0] == pytest.approx({"1:30": 1.5, "0:45": 0.75, "2:06": 2.1, "10:00": 10})
    assert amounts.read(["01:30:00", "00:45:00", "02:06:00"], "Hours_worked")[0]["01:30:00"] == 1.5
    # A call of 3:45 is as likely to be minutes, and 8:30 under Start or Opening hours is a time of day.
    for label in ("Duration", "Start", "Opening hours", "Hours from", "Appointment"):
        assert amounts.read(["1:30", "0:45", "2:06", "10:00"], label) is None
    shifts, unit = amounts.read(["09:00-17:00", "22:00 – 06:00", "9am to 12.30pm", "7:15 - noon", "off"], "Shift")
    assert unit == "hours" and shifts == {"09:00-17:00": 8, "22:00 – 06:00": 8, "9am to 12.30pm": 3.5, "7:15 - noon": 4.75}
    assert amounts.read(["9-5", "8-4", "10-3", "9-12"], "Shift") is None


def test_a_start_and_a_finish_are_offered_as_hours(study):
    s = study(pd.DataFrame({"Start time": ["09:05", "8:30 am", "22:00", "07:15"] * 3, "Finish time": ["17:35", "1.30pm", "06:00", "noon"] * 3, "Lunch": ["12:00", "13:00", "02:00", "11:00"] * 3}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert [v["name"] for v in found["start_and_finish"]["vars"]] == ["Start_time", "Finish_time"]
    fix = found["start_and_finish"]["fix"]
    meta = transforms.apply(s.files, s.meta["id"], fix["op"], fix["args"])["meta"]
    after = s.files.read_frame(meta)
    assert after["hours_to_Finish_time"].tolist()[:4] == [8.5, 5, 8, 4.75]
    assert "start_and_finish" not in {f["id"] for f in quality.check(meta, after)["findings"]}
    assert amounts.start_and_finish({"a": "Lunch", "b": "Finish"}) is None and amounts.start_and_finish({"a": "Finish", "b": "Start"}) is None


def test_a_shift_with_no_am_or_pm_is_the_shorter_way_round():
    """9:00-5:30 is a day's work and not twenty and a half hours."""
    read = lambda *shifts: amounts.read(list(shifts), "Shift")[0]
    assert read("9:00-5:30", "10:00-2:00", "11:00-1:00") == {"9:00-5:30": 8.5, "10:00-2:00": 4, "11:00-1:00": 2}
    assert read("1:00-5:00pm", "9:00-5:30pm", "11:00-2:00 pm", "9am-4:30") == {"1:00-5:00pm": 4, "9:00-5:30pm": 8.5, "11:00-2:00 pm": 3, "9am-4:30": 7.5}
    # One time past twelve, or a leading nought, and the column is on the 24-hour clock.
    assert read("9:00-17:30", "21:00-5:00", "10:00-6:00") == {"9:00-17:30": 8.5, "21:00-5:00": 8, "10:00-6:00": 20}
    assert read("10pm-6am", "9am-4pm", "8pm-9am") == {"10pm-6am": 8, "9am-4pm": 7, "8pm-9am": 13}


def test_a_start_and_finish_with_no_am_or_pm(study):
    s = study(pd.DataFrame({"start": ["9:00", "8:30", "10:00"], "finish": ["5:30", "12:30", "2:00"]}))
    said = transforms.time_between(s.meta, s.files.read_frame(s.meta), {"start": "start", "end": "finish"})
    assert said["df"]["hours_to_finish"].tolist() == [8.5, 4, 4] and "2 cases have no am or pm" in said["say"]


def test_stars_are_counted():
    assert amounts.read(["★★★★★", "★★★", "★★★★", ""], "Rating") == ({"★★★★★": 5, "★★★": 3, "★★★★": 4}, "stars")
    assert amounts.read(["★★★☆☆", "★☆☆☆☆", "★★★★☆"], "Rating") == ({"★★★☆☆": 3, "★☆☆☆☆": 1, "★★★★☆": 4}, "out of 5")
    assert amounts.read(["⭐️⭐️", "⭐️", "⭐️⭐️⭐️"], "Rating")[0]["⭐️⭐️⭐️"] == 3 and amounts.read(["*", "**", "***"], "p") is None


def test_a_pace_is_minutes_and_10k_is_a_distance():
    got, unit = amounts.read(["5:36/km", "6:05/km", "4:59 min/km", "7:30 per km"], "Pace")
    assert unit == "minutes per km" and got["5:36/km"] == pytest.approx(5.6) and got["7:30 per km"] == 7.5
    got, unit = amounts.read(["5:36", "6:05", "4:59"], "Average pace")
    assert unit == "minutes" and got["6:05"] == pytest.approx(6 + 5 / 60)
    assert amounts.read(["5:36/km", "9:05/mile", "4:59/km", "8:30/mi"], "Pace") is None, "they are not one unit"
    assert amounts.read(["9:05", "10:30", "11:15"], "Arrived") is None
    got, unit = amounts.read(["10k", "5k", "21.1 k", "42k"], "Distance run")
    assert (got["21.1 k"], unit) == (21.1, "km")
    got, unit = amounts.read(["10k", "25k", "31k"], "Salary")
    assert got["25k"] == 25_000
    got, unit = amounts.read(["12 mi", "5 mi", "3 mi"], "Distance")
    assert (got["5 mi"], unit) == (5, "mi")


def test_what_a_run_cost_or_raised_is_money_and_no_distance():
    for heading in ("Cost to run", "Amount raised, charity run", "Budget for the race"):
        got, unit = amounts.read(["10k", "15k", "25k"], heading)
        assert got["25k"] == 25_000 and unit != "km", heading
    got, _ = amounts.read(["£900", "£1.2k", "£750"], "Charity run")
    assert got["£1.2k"] == 1200


def test_a_score_is_two_numbers_where_the_heading_says_it_is_one():
    scores = ["2-1", "0-0", "3 - 2", "1\u20134"]
    assert amounts.two_readings(scores, "Full time")["1\u20134"] == (1.0, 4.0) and amounts.two_names("HT") == ("first", "second")
    assert amounts.two_readings(scores, "Age group") is None and amounts.two_readings(["12:30", "15:00", "17:45"], "Result at") is None
    assert amounts.two_names("Blood pressure result") == ("systolic", "diastolic") and amounts.two_readings(["120/80", "135/85", "118/76"], "Blood pressure result")["120/80"] == (120.0, 80.0)


def test_weights_and_heights_in_the_units_people_think_in_come_to_one():
    assert amounts.read(["72 kg", "80kg", "65 kilos", "11 st 4 lb", "12st"], "Weight") == ({"72 kg": 72.0, "80kg": 80.0, "65 kilos": 65.0, "11 st 4 lb": 71.67, "12st": 76.2}, "kg")
    assert amounts.read(["180cm", "170 cm", "165 cm", "1.75 m", "5'11\"", "5 ft 4"], "Height") == ({"180cm": 180.0, "170 cm": 170.0, "165 cm": 165.0, "1.75 m": 175.0, "5'11\"": 180.34, "5 ft 4": 162.56}, "cm")
    assert amounts.read(["19 miles", "2 mi", "4 miles", "7 mi."], "Travel") == ({"19 miles": 19.0, "2 mi": 2.0, "4 miles": 4.0, "7 mi.": 7.0}, "miles")
    assert amounts.read(["3 km", "4 km", "7 km", "5m"], "How far")[0] == {"3 km": 3.0, "4 km": 4.0, "7 km": 7.0}             # 5 metres, or 5 miles
    assert amounts.read(["1st", "2nd", "3rd", "4th"], "Place") is None


def test_a_laboratorys_words_for_past_the_limit():
    from tally_engine.quality import past_limits

    figures = [str(i) for i in range(3, 20)]
    assert past_limits([*figures, "<1", ">2420", "TNTC", "ND"], "E. coli") == {"<1": (0.5, True), ">2420": (2420.0, False), "ND": (0.5, True), "TNTC": (2420.0, False)}
    assert past_limits([*figures, "Not detected"], "Lead") == {"Not detected": (1.5, True)}, "half the lowest reading, where no limit is given"
    assert past_limits([*figures, "ND"], "Lead") == {}, "it may be short for no data"
    assert past_limits(["1", "2", "3", "trace"], "Protein") == {}
    assert past_limits(["0.4", "0", "12.6", "tr"], "Rain mm") == {"tr": (0.2, True)}


def test_numbers_typed_as_people_say_them():
    drinks = ["1", "2", "3", "4", "8", "about 6", "10-15", "2 or 3", "ten", "20ish", "c. 50", "~7", "4 units", "a couple", "20+", "approx. 12", "it varies"]
    assert amounts.roughly(drinks, "How many units of alcohol do you drink a week?") == {
        "about 6": 6, "10-15": 12.5, "2 or 3": 2.5, "ten": 10, "20ish": 20, "c. 50": 50, "~7": 7, "4 units": 4, "a couple": 2, "20+": 20, "approx. 12": 12}
    ages = ["18", "24", "33", "41", "56", "45 years", "mid 30s", "late 20's", "60s", "52 years old", "over 65"]
    assert amounts.roughly(ages, "How_old_are_you") == {"45 years": 45, "mid 30s": 35, "late 20's": 28, "60s": 65, "52 years old": 52, "over 65": 65}


@pytest.mark.parametrize("typed, heading", [
    (["1", "2", "3", "4", "5", "1-2", "2-3", "3-4", "4-5"], "Hours"),                       # bands
    (["1", "2", "3", "4", "5", "6+"], "Children"),                                           # an open end, and nothing about it
    (["117", "118", "119", "120", "121", "c168"], "station"),                                # a name for a place
    (["1", "2", "3", "4", "5", "6", "3-4"], "issue"),                                        # one number of a journal
    (["10", "20", "about 6"], "Units")])
def test_what_is_not_a_number_said_roughly(typed, heading):
    assert amounts.roughly(typed, heading) == {}


def test_the_data_check_offers_numbers_typed_by_hand(study):
    typed = [str(n % 24) for n in range(60)] + ["none", "about 6", "10-15", "2 or 3", "20+", "it varies"]
    s = study(pd.DataFrame({"How many units of alcohol do you drink a week?": typed}))
    found = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "typed_by_hand")
    assert "“about 6” read as 6" in found["vars"][0]["note"] and "with “it varies” missing" in found["vars"][0]["note"]
    done = transforms.apply(s.files, s.meta["id"], found["fix"]["op"], found["fix"]["args"])
    assert "3 answers typed as people say them" in done["say"]
    assert s.files.read_frame(done["meta"]).iloc[60:, 0].fillna(-1).tolist() == [0, 6, 12.5, 2.5, 20, -1]


def test_pay_by_the_year_or_the_hour():
    assert amounts.read(["£30k", "32,000", "40000 pa", "25000"], "Household income") == ({"£30k": 30000, "32,000": 32000, "40000 pa": 40000, "25000": 25000}, "a year")
    assert amounts.read(["£12.50 per hour", "£13 ph", "£9.20/hr"], "Pay") == ({"£12.50 per hour": 12.5, "£13 ph": 13, "£9.20/hr": 9.2}, "an hour")
    assert amounts.read(["£12.50 per hour", "£13 per hour", "£14 per hour", "£24,000 pa"], "Pay") is None               # neither can be told in the other
    assert amounts.read(["3 a week", "4 a week", "5 a week"], "Visits") is None


def test_a_reading_age_is_years_and_months():
    assert amounts.read(["10:11", "9:03", "12:4"], "Reading age") == ({"10:11": 131, "9:03": 111, "12:4": 148}, "months")


def test_an_overspend_in_brackets_is_below_nought():
    numbers, sign = textfiles._figures(pd.Series(["14%", "(4%)", "(12.5%)", "0%"], dtype="str"))
    assert numbers.tolist() == [14, -4, -12.5, 0] and sign == "%"


def test_a_heading_that_names_two_numbers():
    assert amounts.two_readings(["6/5", "20/-1", "11/2"], "Temp max/min") == {"6/5": (6, 5), "20/-1": (20, -1), "11/2": (11, 2)}
    assert [amounts.half_named("x", label, what) for label, what in (("SBP/DBP", "SBP"), ("Temp max/min", "min"), ("High/Low", "low"), ("BP", "systolic"), ("Score", "home"), ("OR (95% CI)", "low"))] \
        == ["SBP", "Temp_min", "Low", "x_systolic", "x_home", "x_low"]
    assert amounts.two_names("Temp max/min") == ("max", "min") and amounts.one_of_the_two("Temp max/min", "min") == "Temp min"
    assert amounts.two_readings(["30 x 40", "20x25cm", "11 x 2"], "Size (L x W)")["20x25cm"] == (20, 25) and amounts.two_names("Size (L x W)") == ("length", "width")
    assert amounts.two_readings(["3/10", "4/8", "5/12"], "Exercise") is None is amounts.two_readings(["3/10", "4/8", "5/12"], "Day/month")
    assert amounts.two_readings(["0x53", "0x40", "0x13"], "code") is None                 # how a computer writes a number
    assert amounts.two_names("BP systolic/diastolic") == ("systolic", "diastolic")


def test_a_score_beside_home_and_away_is_theirs(study):
    s = study(pd.DataFrame({"Home": ["Leeds", "York", "Hull"] * 4, "Score": ["2-1", "0-0", "3-2", "1-4"] * 3, "Away": ["York", "Hull", "Leeds"] * 4}))
    meta = transforms.apply(s.files, s.meta["id"], "split_pair", {"vars": ["Score"]})["meta"]
    assert [v["name"] for v in meta["variables"]] == ["Home", "Score", "Score_home", "Score_away", "Away"]


def test_a_half_typed_as_one_character_is_a_number():
    assert [quality._as_number(a) for a in ("1½", "½", "£2¼", "½ price")] == [1.5, 0.5, 2.25, None]
    assert amounts.read(["1½ hours", "2 hours", "¾ hour"], "Time") == ({"1½ hours": 1.5, "2 hours": 2, "¾ hour": 0.75}, "hours")


def test_a_part_of_different_numbers_is_a_share():
    assert amounts.read(["5/7", "9/12", "3/4", "0/6"], "Attended") == ({"5/7": 71.43, "9/12": 75, "3/4": 75, "0/6": 0}, "%")
    assert amounts.read(["5/10", "9/10", "3/10"], "Score")[1] == "out of 10"
    assert amounts.read(["5/7", "9/12", "3/4"], "When") is None is amounts.read(["12/5", "9/12", "3/4"], "Attended")          # dates, or two numbers


def test_lengths_of_time_in_a_file_are_all_in_one_unit(study):
    s = study(pd.DataFrame({"Estimate": ["2d 4h", "30m", "3h", "1d"] * 5, "Spent": ["1h 20m", "4h", "2d", "3h 5m"] * 5, "Break (mins)": ["1h", "20m", "25 mins", "10m"] * 5, "Load": ["2 secs", "3 secs", "4s", "1 sec"] * 5}))
    found = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "amounts_as_text")
    assert "read as 1.33 working hours" in next(v["note"] for v in found["vars"] if v["name"] == "Spent")
    meta = transforms.apply(s.files, s.meta["id"], found["fix"]["op"], found["fix"]["args"])["meta"]
    after = s.files.read_frame(meta)
    assert [v["label"] for v in meta["variables"]] == ["Estimate (working hours)", "Spent (working hours)", "Break (mins)", "Load (seconds)"]
    assert after["Spent"].tolist()[:4] == [1.3333, 4, 16, 3.0833] and after.iloc[:4, 2].tolist() == [60, 20, 25, 10] and after["Load"].tolist()[:4] == [2, 3, 4, 1]


def test_grams_beside_kilograms_are_in_what_the_heading_says():
    assert amounts.read(["3.2", "203g", "1.3kg", "655g", "4.1"], "Yield (kg)") == ({"3.2": 3.2, "203g": 0.203, "1.3kg": 1.3, "655g": 0.655, "4.1": 4.1}, "kg")
    read = amounts.read(["9 lb", "10 lb", "11 lb", "5", "6"], "Weight in kg")
    assert read is None or "5" not in read[0]                      # may be pounds


def test_units_a_week_however_they_are_said():
    plain = [f"{n} units/week" for n in (2, 3, 5, 8, 10)]
    table, unit = amounts.read([*plain, "14 units", "4 units per week", "10-15 units/week", "20+ units", "0"], "Alcohol")
    assert unit == "units per week" and (table["14 units"], table["4 units per week"], table["10-15 units/week"], table["20+ units"], table["0"]) == (14, 4, 12.5, 20, 0)
    assert amounts.a_guess("10-15 units/week") and not amounts.a_guess("5 units/week") and not amounts.a_guess("09:00-17:30")
    assert amounts.read(["1 person found this helpful", "7 people found this helpful", "20 people found this helpful"], "Votes")[1] == "people found this helpful"


def test_times_of_day_run_on_past_midnight():
    assert amounts.hours_on(["22:30", "23:45", "00:30"]) == {"22:30": 22.5, "23:45": 23.75, "00:30": 24.5}
    assert amounts.hours_on(["09:00", "17:30", "0710"]) == {"09:00": 9, "17:30": 17.5, "0710": 7 + 10 / 60}
    assert amounts.hours_on(["09:00", "late"]) == {}
    assert amounts.start_and_finish({"a": "What time did you go to bed?", "b": "What time did you wake up?"}) == ("a", "b")


def test_ages_from_weeks_to_years():
    table, unit = amounts.read(["12 wks", "3m", "2y 6m", "8y"], "Age")
    assert unit == "years" and (table["12 wks"], table["3m"], table["2y 6m"], table["8y"]) == (0.23, 0.25, 2.5, 8)
    assert amounts.read(["12 wks", "3m", "10 weeks", "14 wks"], "Age of kitten") == ({"12 wks": 2.76, "3m": 3, "10 weeks": 2.3, "14 wks": 3.22}, "months")
    assert amounts.read(["2 years", "3 hours", "4 hours", "5 hours"], "Wait") is None or "2 years" not in amounts.read(["2 years", "3 hours", "4 hours", "5 hours"], "Wait")[0]


def test_a_billion_is_said_with_a_b():
    assert amounts.read(["$846K", "$1.80B", "$44.5M", "$2B"], "Box office")[0] == {"$846K": 846e3, "$1.80B": 1.8e9, "$44.5M": 44.5e6, "$2B": 2e9}


@pytest.mark.parametrize("answers, nought", [
    (["£2.50", "Free", "£3.00"], {"Free"}), (["-4", "E", "+3", "-1"], {"E"}), (["A", "E", "+3", "4"], set()), (["2", "Free", "3"], set()), (["1", "2", "3", "E"], set()),
])
def test_words_for_nought(answers, nought):
    assert quality.words_for_nought(answers) == nought


def test_degrees_and_so_many_of_so_many():
    assert amounts.read(["96°", "108°", "99.5°"], "Knee flexion")[1] == "degrees"
    assert amounts.read(["12.7C", "-7.8C", "16.1C"], "Max temp") == ({"12.7C": 12.7, "-7.8C": -7.8, "16.1C": 16.1}, "°C")
    assert amounts.read(["5C", "6C", "7C"], "Class") is None
    assert amounts.read(["5 of 6", "4 of 6", "1 of 6"], "Sessions")[1] == "out of 6"
    rain = ["tr", "0", "0.4", "1.2", "5.6", "3.3", "2.2", "7", "8", "9.1", "10", "11"]
    assert quality.past_limits(rain, "Rain (mm)") == {"tr": (0.2, True)} and not quality.past_limits(rain, "Score")


def test_an_amount_with_the_code_of_its_currency():
    from tally_engine import textfiles
    read = lambda *a: textfiles._figures(pd.Series(a))
    assert [read("GBP 18.00", "GBP 1,200.00", "GBP 3.50")[0].tolist(), read("GBP 18.00", "GBP 1,200.00", "GBP 3.50")[1]] == [[18, 1200, 3.5], "£"]
    assert read("18.00 USD", "-3.10 USD", "2 USD")[0].tolist() == [18, -3.1, 2] and read("AUD 3", "AUD 4", "AUD 5")[1] == "AUD" and read("₹300", "₹1,200", "₹400")[1] == "₹"
    assert read("ABC 123", "ABC 124", "ABC 125") is None and read("GBP 5", "EUR 5", "GBP 6") is None and read("EUR 5,500", "EUR 1,200", "EUR 1,100") is None
    assert amounts.currencies(["GBP 5", "6.00 EUR"]) == {"GBP 5": "£", "6.00 EUR": "€"}


@pytest.mark.parametrize("label, said, found, names", [
    ("Set 1", ["60kg x 5", "62.5 kg x 8", "80kg × 3"], [(60, 5), (62.5, 8), (80, 3)], ("load in kg", "times")),
    ("Weight x reps", ["60kg x 5", "62.5kg x 8", "80kg x 3"], [(60, 5), (62.5, 8), (80, 3)], ("weight in kg", "reps")),
    ("Plan", ["3 x 10 @ 60kg", "5x5x80kg", "4 x 8 @ 70kg"], [(3, 10, 60), (5, 5, 80), (4, 8, 70)], ("sets", "reps", "load in kg")),
    ("Dimensions (L x W x H)", ["30 x 40 x 15cm", "20 x 25 x 9cm", "31 x 12 x 7cm"], [(30, 40, 15), (20, 25, 9), (31, 12, 7)], ("length in cm", "width in cm", "height in cm")),
    ("Size (cm)", ["30cm x 40cm", "20cm by 25cm", "31cm x 12cm"], [(30, 40), (20, 25), (31, 12)], ("first number", "second number")),
    ("Set 1", ["60kg x 5", "130lb x 8", "80kg x 3"], None, None),                 # not one measure
    ("Dose", ["2 x 500mg", "1 x 250mg", "2 x 250mg"], [(2, 500), (1, 250), (2, 250)], ("first number", "second number in mg")),
])
def test_numbers_with_a_times_sign_between_them(label, said, found, names):
    assert amounts.two_readings(said, label) == (found and dict(zip(said, found)))
    assert names is None or amounts.two_names(label, (), said) == names
    if names and "Dim" in label:
        from tally_engine import ticks
        assert amounts.one_of_the_two(label, names[0]) == "Dimensions (length in cm)" and ticks.so_many(said) is None


def test_a_reading_age_of_eight_years_and_ten_months(tmp_path):
    """8.10 in a school's file was read as 8.1, the same as eight years and one month."""
    (tmp_path / "ages.csv").write_text("Child,Reading age,Score\n" + "".join(f"{i},{a},{a}\n" for i, a in enumerate(["8.10", "8.1", "7.11", "9", "10.4", "6.2"])))
    df, known, details = datasets.read_upload(str(tmp_path / "ages.csv"), "ages.csv")
    assert df.iloc[:, 1].tolist() == ["8.10", "8.1", "7.11", "9", "10.4", "6.2"] and df.iloc[0, 2] == 8.1
    assert amounts.read(df.iloc[:, 1].tolist(), "Reading age") == ({"8.10": 106, "8.1": 97, "7.11": 95, "9": 108, "10.4": 124, "6.2": 74}, "months")
    assert amounts.read(["8.1", "7.4", "9.9"], "Reading age") is None


def test_what_a_computer_writes_and_two_scales_of_heat():
    assert amounts.read(["PT34M56S", "PT1H2M", "PT45S", "PT12M"], "Took") == (pytest.approx({"PT34M56S": 34 + 56 / 60, "PT1H2M": 62, "PT45S": 0.75, "PT12M": 12}), "minutes")
    assert amounts.read(["18C", "21C", "65F", "19C"], "Temp max") == ({"18C": 18, "21C": 21, "65F": 18.33, "19C": 19}, "°C")
    assert amounts.read(["98.6°F", "39°C", "99.1°F"], "Reading") == ({"98.6°F": 98.6, "39°C": 102.2, "99.1°F": 99.1}, "°F")
    assert amounts.read(["18C", "21C", "65F", "19C"], "Seat") is None


@pytest.mark.parametrize("label, said, found, unit", [
    ("Views", ["3.3K", "163", "1.2M"], [3300, 163, 1.2e6], ""),
    ("Population (2021)", ["1.2M", "60M", "4.5 million"], [1.2e6, 60e6, 4.5e6], ""),
    ("Jump", ["1.2m", "4m", "6m"], [1.2, 4, 6], "m"),
    ("WBC", ["14.5 x10^9/L", "4.1 x10⁹/L", "9 ×10*9/L"], [14.5, 4.1, 9], "×10⁹/L"),
    ("RBC", ["4.5 10^12/L", "5.1 10^12/L", "4.9 10^12/L"], [4.5, 5.1, 4.9], "×10¹²/L"),
    ("Mileage", ["55k", "12,300 miles", "43210"], [55e3, 12300, 43210], "miles"),
    ("Engine", ["1.3L", "2L", "1.6L"], [1.3, 2, 1.6], "L"),
    ("Size", ["330ml", "440ml", "1 pint", "75cl"], [330, 440, 568.26, 750], "ml"),
    ("O2 sats", ["99% RA", "97% RA", "90% RA"], [99, 97, 90], "% RA"),
])
def test_views_in_thousands_and_blood_counts(label, said, found, unit):
    table, now = amounts.read(said, label)
    assert [table[a] for a in said] == pytest.approx(found) and now == unit


def test_a_match_report_a_pressure_typed_backwards_and_out_of_stock():
    assert amounts.read(["1,522'", "900'", "88'"], "Mins")[0] == {"1,522'": 1522, "900'": 900, "88'": 88}
    typed = [f"{120 + i}/{70 + i % 9}" for i in range(30)]
    assert amounts.two_readings([*typed, "80/120"], "BP")["80/120"] == (80, 120) and amounts.two_readings([*typed, "80/120"], "Ref") is None
    assert not quality.words_for_nought(["12", "4", "SOLD OUT", "9"], "Tickets sold")
    assert quality.words_for_nought(["12", "4", "OOS", "9"], "Qty") == {"OOS"} and not quality.words_for_nought(["12", "4", "OOS", "9"], "Shelf")


def test_results_that_a_laboratory_marked():
    said = ["4.1", "4.4", "5.0", "4.8", "5.2 H", "5.9 (H)", "3.1 L"]
    assert amounts.read(said, "Potassium") == ({"4.1": 4.1, "4.4": 4.4, "5.0": 5, "4.8": 4.8, "5.2 H": 5.2, "5.9 (H)": 5.9, "3.1 L": 3.1}, "")
    assert amounts.read(["12", "14", "20", "2 H", "3 H"], "Room") is None               # what is marked high is not


@pytest.mark.parametrize("label, said, found, names", [
    ("GF:GA", ["24:13", "10:29", "33:17"], {"24:13": (24, 13), "10:29": (10, 29), "33:17": (33, 17)}, ("GF", "GA")),
    ("Win:Loss", ["12:3", "9:14", "1:0"], {"12:3": (12, 3), "9:14": (9, 14), "1:0": (1, 0)}, ("win", "loss")),
    ("Time (mins:secs)", ["24:13", "10:29", "33:17"], None, None),
])
def test_a_heading_with_a_colon(label, said, found, names):
    assert amounts.two_readings(said, label) == found and (names is None or amounts.two_names(label) == names)


@pytest.mark.parametrize("said, found, names", [
    (["4.04 (399 ratings)", "4.41 (298 ratings)", "4.1 (1 rating)"], [(4.04, 399), (4.41, 298), (4.1, 1)], ("figure", "ratings")),
    (["1,204 (3.1%)", "888 (1.1%)", "12 (2%)"], [(1204, 3.1), (888, 1.1), (12, 2)], ("number", "percent")),
    (["5.3 (1.2)", "4.4 (0.9)", "-0.3 (1.1)"], [(5.3, 1.2), (4.4, 0.9), (-0.3, 1.1)], ("figure", "bracketed")),
    (["0207 (946)", "0121 (344)", "033 (22)"], None, None),                    # to ring, and not to add up
    (["12 (3 months)", "14 (2 months)", "15 (4 months)"], None, None),
])
def test_a_number_and_another_in_brackets(said, found, names):
    assert amounts.two_readings(said, "x") == (found and dict(zip(said, found)))
    assert names is None or amounts.two_names("x", (), said) == names


def test_stones_with_nothing_after_the_pounds():
    assert amounts.read(["11st 4", "9st 0", "10st 13"], "Weight") == ({"11st 4": 158, "9st 0": 126, "10st 13": 153}, "pounds")


@pytest.mark.parametrize("said, figures", [
    ("half an hour", "30 minutes"), ("an hour and a half", "1.5 hour"), ("two and a half hours", "2.5 hours"), ("1hr 15", "1hr 15 minutes"), ("2h30", "2h 30 minutes"),
    ("three quarters of an hour", "45 minutes"), ("a couple of hours", "2 hours"), ("half a day", "0.5 day"), ("a cat and a half", "a cat and a half"), ("an apple", "an apple"),
])
def test_a_time_in_words(said, figures):
    assert amounts.times_as_figures(said) == figures


def test_how_long_the_way_people_say_it():
    said = {"45 mins": 45, "1 hour": 60, "an hour and a half": 90, "30-40 mins": 35, "1hr 15": 75, "20": 20, "half an hour": 30, "1-2 hours": 90, "about an hour": 60}
    assert amounts.read(list(said), "How long is your commute?") == (said, "minutes")
    assert amounts.read(["1 hour", "2 hours", "45 mins", "2"], "x")[0]["2"] == 120                       # nobody means two minutes
    assert "9" not in amounts.read(["3 hours", "8 hours", "45 mins", "5 mins", "9"], "x")[0]              # and nine may be either


def test_ticks_that_are_counted():
    assert amounts.read(["✓", "✓✓", "✓✓✓"], "Homework") == ({"✓": 1, "✓✓": 2, "✓✓✓": 3}, "ticks") and amounts.read(["✓", "✗"], "Done") is None


def test_a_place_on_the_earth_is_in_degrees():
    assert amounts.read(["53.5299° N", "53.1° N", "2.5° S"], "Lat") == ({"53.5299° N": 53.5299, "53.1° N": 53.1, "2.5° S": -2.5}, "degrees")
    assert amounts.read(["51°30'26\"N", "51° 30' N", "52°10'N", "53° 1.5' S"], "Lat")[0]["51°30'26\"N"] == 51.507222
    assert amounts.read(["0.1437 W", "1.5 E", "2.2W"], "Long")[0]["2.2W"] == -2.2
    assert amounts.read(["5E", "6N", "7W", "5N"], "Class") is None, "classes, and no places"
    assert amounts.read(["91.5° N", "53.1° N", "52.5° N"], "Lat") is None


def test_hours_of_sleep_by_hand_with_few_different_numbers():
    near = amounts.roughly(["6-7", "6 or 7", "5", "9ish", "seven", "8", "7", "7.5", "8 hours"], "How many hours do you sleep on a typical night?")
    assert near == {"6-7": 6.5, "6 or 7": 6.5, "9ish": 9, "seven": 7, "8 hours": 8}
    assert not amounts.roughly(["1-2", "3-4", "5", "6-7", "8"], "Hours"), "bands"


def test_blood_pressures_are_known_by_their_size():
    from tally_engine.amounts import two_names

    assert two_names("Before", (), ["140/90", "150/95", "128/76"]) == ("systolic", "diastolic")
    assert two_names("Pair", (), ["14/9", "15/20", "12/7"]) == ("first number", "second number")


def test_prices_typed_with_their_sign_and_a_range():
    assert amounts.roughly(["£25-30", "£12", "£80+", "£18", "£40", "£15"], "Price") == {"£25-30": 27.5, "£80+": 80}
    assert amounts.roughly(["£0-10", "£11-20", "£21-30", "£31+"], "Price") == {}


def test_the_two_halves_of_n_and_percent_are_named_by_their_heading():
    from tally_engine.amounts import one_of_the_two

    assert [one_of_the_two("Drug n (%)", w) for w in ("number", "percent")] == ["Drug n", "Drug (%)"]
    assert [one_of_the_two("Age mean (SD)", w) for w in ("figure", "bracketed")] == ["Age mean", "Age SD"]
    assert one_of_the_two("Rating", "reviews") == "Rating (reviews)"


@pytest.mark.parametrize("label,said,want,unit", [
    ("Rate", ["£95 pn", "£110/night", "£140 per night"], [95, 110, 140], "a night"),
    ("Cost", ["£20 pp", "£25 pp", "£30 per person"], [20, 25, 30], "a person"),
    ("Rent", ["£1,550 a month", "£610/mo", "£700 pcm"], [1550, 610, 700], "a month"),
    ("Energy", ["1155kJ / 276kcal", "653kJ / 156kcal", "1540kJ / 368kcal"], [276, 156, 368], "kcal"),
    ("Route", ["5 miles (8 km)", "10 miles (16.1 km)", "3 miles (4.8 km)"], [8, 16.1, 4.8], "km"),
    ("Temp", ["98.6F / 37C", "100.4F / 38C", "102.2F / 39C"], [37, 38, 39], "°C"),
    ("VA before", ["6/6", "6/12", "6/9+2", "6/60", "CF"], [0, 0.3, 0.14, 1, 1.9], "logMAR"),
    ("Vision", ["20/20", "20/40", "20/200"], [0, 0.3, 1], "logMAR"),
    ("Science", ["7-6", "5-5", "4-4", "6-5", "9-8", "U"], [6.5, 5, 4, 5.5, 8.5, 0], ""),
])
def test_said_in_two_units_or_for_each(label, said, want, unit):
    table, found = amounts.read(said, label)
    assert [table[a] for a in said] == want and found == unit


@pytest.mark.parametrize("label,said", [("Dose", ["5g / 100ml", "7g / 100ml", "9g / 100ml", "5g / 50ml"]), ("Score", ["2-1", "1-1", "1-0", "3-2", "2-2", "3-1"]), ("Seen", ["6/6", "7/9", "8/12", "9/6"]), ("Length", ["6/6", "6/9"])])
def test_what_is_not_one_amount(label, said):
    assert amounts.read(said, label) is None


def test_a_gcse_with_a_u_is_nought(files):
    s = Study(files, pd.DataFrame({"Maths": ["9", "8", "7", "5", "4", "3", "U", "X"] * 5, "Rating": ["1", "2", "3", "4", "5", "4", "3", "U"] * 5}))
    found = {v["name"]: v["note"] for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "numbers_as_text" for v in f["vars"]}
    assert "“U” read as 0" in found["Maths"] and "read as 0" not in found.get("Rating", "")


def test_two_readings_made_already_are_used_again(files):
    s = Study(files, pd.DataFrame({"BP": [f"{120 + i % 30}/{70 + i % 20}" for i in range(40)]}))
    told = lambda meta: next(c for c in chooser.cautions(files, meta, "describe", {"vars": ["BP"]}) if c["kind"] == "two_readings")
    first = told(s.meta)
    meta = transforms.apply(files, s.meta["id"], first["fix"]["op"], first["fix"])["meta"]
    again = told(meta)
    assert "fix" not in again and again["becomes"] == first["becomes"] == "BP_systolic"


def test_out_of_stock_is_none_in_stock():
    assert quality.words_for_nought(["12", "40", "OOS"], "In stock In_stock") == {"OOS"} and textfiles.a_count("Stock level") and not textfiles.a_count("Out of stock")


def test_mileage_in_kilometres_is_not_called_miles():
    assert amounts.read(["55k", "43210", "12k"], "Mileage (km)")[1] == "km"
    assert amounts.read(["55k", "43210", "12k"], "Mileage")[1] == "miles"


def test_grams_and_their_share():
    said = [f"{40 + i}g ({10 + i % 15}%)" for i in range(30)]
    assert amounts.two_readings(said, "Protein")["40g (10%)"] == (40, 10)
    assert amounts.two_names("Protein", (), said) == ("g", "percent")


def test_how_late_a_train_was():
    table, unit = amounts.read(["On time", "12 late", "+5", "3 early", "Cancelled"], "Delay")
    assert unit == "minutes" and table == {"On time": 0, "12 late": 12, "+5": 5, "3 early": -3}


def test_weeks_and_days_as_midwives_write_them():
    assert amounts.read(["37+6", "41+5", "38+0"], "Gestation") == ({"37+6": 37 + 6 / 7, "41+5": 41 + 5 / 7, "38+0": 38.0}, "weeks")
    assert amounts.read(["37/40", "38+2/40", "41"], "GA at birth") == ({"37/40": 37.0, "38+2/40": 38 + 2 / 7, "41": 41.0}, "weeks")
    assert amounts.read(["37w6d", "38w", "40w1d"], "Gestation")[1] == "weeks"
    assert not amounts.a_guess("37+6") and amounts.a_guess("20+")
    assert amounts.read(["1+1", "2+0", "0+3"], "Parity") is None


def test_full_time_among_the_parts_of_one_and_time_added_on():
    assert amounts.read(["1.0", "0.6", "FT", "0.8"], "FTE") == ({"1.0": 1.0, "0.6": 0.6, "FT": 1.0, "0.8": 0.8}, "")
    assert amounts.read(["FT", "PT", "Bank"], "Contract") is None
    assert amounts.read(["45+2'", "12'", "90+3'"], "Minute") == ({"45+2'": 47.0, "12'": 12.0, "90+3'": 93.0}, "minutes")


def test_how_long_ago_as_a_web_page_tells_it():
    said, unit = amounts.read(["Yesterday", "3 days ago", "2 weeks ago", "Today", "a week ago", "12 hours ago"], "Last visit")
    assert unit == "days ago" and said == {"Yesterday": 1.0, "3 days ago": 3.0, "2 weeks ago": 14.0, "Today": 0.0, "a week ago": 7.0, "12 hours ago": 0.5}


def test_a_waist_in_inches_with_the_mark_alone():
    assert amounts.read(['34"', "36\u201d", '40"'], "Waist") == ({'34"': 34.0, "36\u201d": 36.0, '40"': 40.0}, "inches")
    assert amounts.read(["5'11\"", "6'0\"", "5'4\""], "Height")[0]["6'0\""] == 72.0


def test_when_a_thing_was_made_as_a_museum_has_it():
    said, unit = amounts.read(["c.1850", "1780-1800", "19th C", "early 18th century", "1902", "Undated", "1860s"], "Made")
    assert unit == "" and said == {"c.1850": 1850.0, "1780-1800": 1790.0, "19th C": 1850.0, "early 18th century": 1715.0, "1902": 1902.0, "1860s": 1865.0}
    assert amounts.a_guess("19th C") and amounts.a_guess("c.1850") and not amounts.a_guess("1902")
    assert amounts.read(["1901", "1902", "1903"], "Year") is None
    assert amounts.multiplied(["H 13 x W 20 cm", "H 5 x W 30 cm", "H 40 x W 6 cm"], "Dimensions")[1] == ("height in cm", "width in cm")


def test_an_hour_and_more_beside_minutes_and_a_price_for_what():
    said, unit = amounts.read(["20", "45", "70", "15", "33", "1hr 15", "45-60"], "Door to door")
    assert unit == "minutes" and said["1hr 15"] == 75.0 and said["45-60"] == 52.5 and said["20"] == 20.0
    assert amounts.read(["1", "2", "3", "4", "5", "1hr 15"], "Door to door") is None              # hours, as likely as not
    assert amounts.read(["£75.00 B&B", "£95.00 B&B", "£66.00 B&B"], "Rate") == ({"£75.00 B&B": 75.0, "£95.00 B&B": 95.0, "£66.00 B&B": 66.0}, "")
    assert amounts.read(["£75 B&B", "£95 half board", "£66 B&B"], "Rate") is None


def test_a_price_as_an_estate_agent_has_it(files):
    said, unit = amounts.read(["OIEO £250,000", "Guide price £180,000", "£1.25m", "Offers in the region of £300,000", "£95,000"], "Asking price")
    assert unit == "" and list(said.values()) == [250000.0, 180000.0, 1250000.0, 300000.0, 95000.0]
    s = pd.Series(["OIEO £250,000", "POA", "£95,000", "Guide £110,000", "POA", "£120,000"])
    assert quality.as_amounts(s, "Asking price")[0].tolist()[0] == 250000.0 and quality.as_amounts(s, "Asking price")[0].isna().sum() == 2
    assert amounts.read(["£2.50", "From £3.00", "£4.10 pp"], "Price")[0]["From £3.00"] == 3.0


def test_how_long_a_call_took_is_in_minutes_and_seconds():
    said, unit = amounts.read(["05:32", "06:04", "04:59"], "AHT")
    assert unit == "minutes" and said["05:32"] == pytest.approx(5 + 32 / 60)
    assert amounts.read(["05:32", "06:04", "04:59"], "Time to answer")[1] == "minutes"


def test_no_downtime_is_none_of_it_and_no_reason_is_no_answer():
    assert quality.none_is_nought(["none", "20m", "1h 5m", "45 mins"], "Downtime")
    assert quality.none_is_nought(["none", "20", "5", "45", "0"], "Overtime")
    assert not quality.none_is_nought(["none", "Jam", "Changeover", "No operator"], "Reason for downtime")
    assert not quality.none_is_nought(["none", "20m", "1h 5m", "45 mins"], "Journey")
    assert amounts.roughly(["2 pairs", "c. 200", "14", "9", "3", "11", "60", "200+"], "Count")["2 pairs"] == 4.0


def test_apgar_scores_are_at_one_minute_and_at_five():
    typed = ["8/10", "7/9", "9/10", "6/8", "5/9"]
    assert amounts.two_readings(typed, "Apgar 1/5")["7/9"] == (7.0, 9.0) and amounts.two_names("Apgar 1/5", (), typed) == ("1min", "5min")
    assert amounts.one_of_the_two("Apgar 1/5", "5min") == "Apgar at 5 minutes"
    assert amounts.two_readings(["8/10", "7/10", "9/10", "6/10"], "Quiz") is None               # a mark


def test_odds_are_what_is_won_for_every_one_staked():
    said, unit = amounts.read(["5/2", "Evens", "4/6", "10/1", "6/4f"], "Odds")
    assert unit == "to 1" and said["5/2"] == 2.5 and said["Evens"] == 1.0 and said["6/4f"] == 1.5
    assert amounts.read(["5/2", "11/4", "4/6"], "Odds ratio") is None


def test_sizes_are_of_one_country():
    said, unit = amounts.read(["UK 7", "UK 6.5", "9", "5½"], "Shoe size")
    assert unit == "UK size" and list(said.values()) == [7.0, 6.5, 9.0, 5.5]
    assert amounts.read(["UK 7", "EU 42", "9"], "Shoe size") is None


def test_a_party_is_everyone_in_it():
    said = amounts.roughly(["2", "2+1", "1+1", "4", "2 adults 1 child", "3", "6", "5"], "Party size")
    assert said["2+1"] == 3.0 and said["2 adults 1 child"] == 3.0 and "4" not in said             # a number already


def test_a_year_built_is_a_number_once_and_not_twice(files):
    df = pd.DataFrame({"Year_built": ["c1975", "1988", "2001", "1994", "c1960", "2010", "1999", "1983"] * 3})
    meta = Study(files, df).meta
    said = [x["id"] for x in quality.check(meta, files.read_frame(meta))["findings"]]
    assert "amounts_as_text" in said and "years_typed" not in said


@pytest.mark.parametrize("typed,numbers,unit", [
    (["512MB", "1.2GB", "3 GB", "200MB", "90MB"], [512, 1200, 3000, 200, 90], "MB"),
    (["0.4ha", "1.2 ha", "450 sqm", "0.05ha"], [0.4, 1.2, 0.045, 0.05], "ha"),
    (["500 kW", "1.2 MW", "3 MW"], [0.5, 1.2, 3], "MW"),
    (["1.6L", "1598cc", "2.0L", "1.4L"], [1.6, 1.6, 2, 1.4], "l"),
    (["20 mcg", "1 mg", "50 ug"], [20, 1000, 50], "mcg"),
    (["3 bar", "40 psi", "2.5 bar"], [3, 2.76, 2.5], "bar"),
    (["20 ppm", "300 ppb", "4 ppm"], [20, 0.3, 4], "ppm"),
    (["450 sqm", "1200 m2", "300 m²"], [450, 1200, 300], "sqm"),
    (["27.3 kg/m2", "31 kg/m2", "22.1 kg/m2"], [27.3, 31, 22.1], "kg/m²"),
])
def test_two_units_of_one_kind_are_made_one(typed, numbers, unit):
    said, unit_ = amounts.read(typed, "Reading")
    assert unit_ == unit and [said[t] for t in typed] == pytest.approx(numbers)


def test_a_thousandth_of_a_watt_is_no_million_of_them():
    assert amounts.read(["5 mW", "2 W", "3 W"], "Laser") is None and amounts.read(["4 W", "3 L", "2 W"], "Record") is None


def test_a_call_at_ten_past_nine_did_not_last_nine_minutes():
    assert amounts.read(["09:10", "14:20", "22:15"], "Call time") is None
    assert amounts.read(["9:10", "14:20", "22:15"], "Response")[1] == "minutes"


def test_a_number_in_brackets_may_be_a_label_and_a_loss_is_not(files):
    df = pd.DataFrame({"Context": ["(103)", "(107)", "(112)", "(103)"] * 5, "Change": ["(103)", "1,107", "12", "(9)"] * 5, "Gold": ["<0.01", "0.5", "NSS", "1.2", "0.7", "0.9", "2.1", "0.4", "0.3", "0.8", "1.1", "1.3", "1.4", "1.6", "1.7", "1.8", "1.9", "2.2", "2.3", "2.4"]})
    meta = Study(files, df).meta
    said = {v["name"]: x["id"] for x in quality.check(meta, files.read_frame(meta))["findings"] for v in x["vars"]}
    assert "Context" not in said and said["Change"] == "numbers_as_text" and "Gold" in said


def test_years_before_the_first_are_below_nought():
    said, unit = amounts.read(["c. 200 BC", "AD 43-410", "1st C", "Medieval", "AD 150", "50 BC-AD 50", "2nd C BC", "300-200 BC", "Late C3"], "Date")
    assert list(said.values()) == [-200.0, 226.5, 50.0, 150.0, 0.0, -150.0, -250.0, 285.0] and unit == "AD, with BC below 0"
    assert amounts.read(["Early 2nd C AD", "AD 43", "Late 1st century AD"], "Period") == ({"Early 2nd C AD": 115.0, "AD 43": 43.0, "Late 1st century AD": 85.0}, "AD")
    assert amounts.read(["2 BC", "4 AD", "3 CE"], "Grade") is None


def test_a_day_of_work_is_eight_hours():
    said, unit = amounts.read(["3h", "1d", "2d 4h", "1w", "30m"], "Original Estimate")
    assert unit == "working hours" and list(said.values()) == [3.0, 8.0, 20.0, 40.0, 0.5]
    assert amounts.read(["2h", "1d 14h", "3d"], "Time spent")[1] == "hours" and amounts.read(["2h", "1d 4h", "3d"], "Stay")[0]["3d"] == 72.0


def test_the_same_rate_after_each_and_marks_with_and_without_their_total():
    assert amounts.read(["80 @ 45p", "33 @ 45p", "12 @ 45p"], "Miles") == ({"80 @ 45p": 80.0, "33 @ 45p": 33.0, "12 @ 45p": 12.0}, "")
    assert amounts.two_readings(["80 @ 45p", "33 @ 45p", "12 @ 45p"], "Miles") is None and amounts.two_readings(["80 @ 45p", "33 @ 25p", "12 @ 45p"], "Miles")
    assert amounts.read(["7", "8/10", "9", "6/10", "5"], "Quality") == ({"7": 7.0, "8/10": 8.0, "9": 9.0, "6/10": 6.0, "5": 5.0}, "out of 10")
    assert amounts.read(["7", "8/10", "9", "6/10", "16"], "Quality") is None or "16" not in amounts.read(["7", "8/10", "9", "6/10", "16"], "Quality")[0]
    assert amounts.read(["130.4p", "129.9p", "141.2p"], "Unleaded") == ({"130.4p": 130.4, "129.9p": 129.9, "141.2p": 141.2}, "pence")
    assert amounts.read(["130p", "129p", "141p"], "Extent") is None                # pages


def test_minutes_beside_working_hours_are_told_in_hours(study):
    s = study(pd.DataFrame({"Estimate": ["2d 4h", "30m", "3h", "1d"] * 5, "Spent": ["1h 20m", "45m", "20m", "30m"] * 5}))
    found = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "amounts_as_text")
    meta = transforms.apply(s.files, s.meta["id"], found["fix"]["op"], found["fix"]["args"])["meta"]
    assert [v["label"] for v in meta["variables"]] == ["Estimate (working hours)", "Spent (hours)"] and s.files.read_frame(meta)["Spent"].tolist()[:2] == [1.3333, 0.75]


def test_half_an_hour_in_figures():
    assert amounts.read(["35 min", "1/2 hr", "1 1/2 hours", "3/4 hour"], "Bake time") == ({"35 min": 35.0, "1/2 hr": 30.0, "1 1/2 hours": 90.0, "3/4 hour": 45.0}, "minutes")
    assert amounts.read(["1/2 day", "1 day", "2 days"], "Off")[0]["1/2 day"] == 0.5 and amounts.read(["1/2", "3/4"], "Part") is None


def test_pounds_and_ounces_at_birth_and_on_the_scales():
    table, unit = amounts.read(["7lb 3oz", "8lb", "6 lbs 12 oz", "9lb 1", "12oz"], "Birth weight")
    assert unit == "pounds" and [round(x, 4) for x in table.values()] == [7.1875, 8, 6.75, 9.0625, 0.75]
    table, unit = amounts.read(["7-3", "8-0", "6/12", "9-15"], "Weight (lb oz)")
    assert unit == "pounds" and table["6/12"] == 6.75 and not amounts.a_guess("7-15", "Weight (lb oz)") and amounts.a_guess("7-15", "Units")
    assert amounts.read(["5-11", "6-0", "5-4"], "Height (ft in)") == ({"5-11": 71, "6-0": 72, "5-4": 64}, "inches")
    assert amounts.read(["7lb 3oz", "3.2 kg", "3.5kg", "2.9kg"], "Birth weight")[1] == "kg"
    assert amounts.named("Weight (lb oz)", "pounds") == "Weight (pounds)" and amounts.named("Birth weight", "pounds") == "Birth weight (pounds)"
    assert amounts.read(["7-3", "8-0", "6-12", "9-15"], "Score") is None


def test_credit_is_the_other_way_round_from_the_rest():
    assert amounts.read(["£60.34", "£12.20 CR", "-£3.40", "£40"], "Bill") == ({"£60.34": 60.34, "£12.20 CR": -12.2, "-£3.40": -3.4, "£40": 40}, "£")
    assert list(amounts.read(["£500.00 CR", "£20.00 DR", "£60.10 CR"], "Balance")[0].values()) == [500, -20, 60.1]
    assert list(amounts.read(["£500", "£20.00 DR", "£60.10"], "Balance")[0].values()) == [500, -20, 60.1]


def test_months_and_weeks_as_a_clinic_writes_them():
    assert amounts.read(["3/12", "6/12", "24/12"], "Recall") == ({"3/12": 3, "6/12": 6, "24/12": 24}, "months")
    assert amounts.read(["2/52", "6/52", "1/12"], "Follow up")[0] == {"2/52": 2, "6/52": 6, "1/12": 4.35}
    assert amounts.read(["3/12", "6/12", "9/12"], "Score") == ({"3/12": 3, "6/12": 6, "9/12": 9}, "out of 12")


def test_quid_and_places():
    assert amounts.roughly(["12 quid", "£9", "£15.50", "about £15", "£22"], "Spend") == {"12 quid": 12, "about £15": 15}
    ends = {1: "st", 2: "nd", 3: "rd"}
    runners = [f"{i}{ends.get(i, 'th')}" for i in range(1, 15)]
    assert amounts.read([*runners, "=15th", "DNF"], "Finished")[0]["=15th"] == 15 and amounts.read(runners[:5], "Ranked") is None
    from tally_engine.ratings import in_order
    assert in_order(("2nd", "1st", "3rd")).steps == ("1st", "2nd", "3rd")


def test_less_than_a_year_beside_years():
    years = ["12", "4 yrs", "<1", "<1 yr", "20 yrs", "3", "5", "6", "9 yrs", "11"]
    table, unit = amounts.read(years, "Years exposed")
    assert unit == "years" and table["<1"] == table["<1 yr"] == 0.5 and table["12"] == 12 and amounts.a_guess("<1 yr")
    assert amounts.read(["<18 yrs", *[f"{n} yrs" for n in range(20, 30)]], "Age")[0]["<18 yrs"] == 18
    assert amounts.read(["Under 5", "5-10", "11-16", "17+"], "Age") is None, "bands"


def test_the_heading_said_again_in_front_of_the_number():
    table, unit = amounts.read(["300ml", "EBL 450", "~400ml", "150ml", "500ml", "EBL 200", "700ml"], "Blood loss")
    assert unit == "ml" and (table["EBL 450"], table["~400ml"]) == (450, 400)
    assert amounts.read(["Age 45", "46", "50 years", "60 yrs"], "Age")[0]["Age 45"] == 45
    assert amounts.read(["Peg 3", "Peg 4", "Peg 9"], "Peg") is None and amounts.read(["Room 3", "7", "Hall 2"], "Where") is None
    assert amounts.read(["13st", "11 stone", "9st"], "Target weight") == ({"13st": 182, "11 stone": 154, "9st": 126}, "pounds")


def test_no_change_among_gains_and_losses_is_nought():
    assert quality.words_for_nought(["+1", "-1", "=", "0", "+2"], "+/-") == {"="} and quality.words_for_nought(["-2.5", "+1", "STS"], "This week") == {"STS"}
    assert quality.words_for_nought(["1", "2", "same"], "This week") == set()


def test_a_remark_after_an_amount_is_left_out():
    sold = ["247", "152", "275", "68", "165", "252 (SOLD OUT)", "238 (sold out)", "sold out"]
    table, unit = amounts.read(sold, "Tickets")
    assert unit == "" and table["252 (SOLD OUT)"] == 252 and table["247"] == 247 and "sold out" not in table
    assert amounts.read(["£400", "£100", "£300", "£50 + rider", "£1k"], "Guarantee")[0]["£50 + rider"] == 50
    table, unit = amounts.read(["20 mins", "35 mins", "1hr", "1 hr 40", "45 min each way", "25 minutes (bus)"], "Time door to door")
    assert unit == "minutes" and (table["45 min each way"], table["25 minutes (bus)"]) == (45, 25)
    long = [f"£{n}{' + VAT' if n % 9 == 0 else ''}" for n in range(1, 9000)]
    assert len(amounts.read(long, "Fee")[0]) == len(long) and amounts.read([f"Flat {n} (rear)" for n in range(9000)], "Where") is None
    for said in ("5 (million)", "5 (kg)", "15 (3 late)"):
        assert amounts.read(["12", "14", "30", "22", said], "Size") is None or said not in amounts.read(["12", "14", "30", "22", said], "Size")[0], said
    assert amounts.read(["1 (a)", "2 (b)", "3 (c)", "4 (d)"], "Item") is None, "every one has its remark"


def test_the_data_check_says_what_became_of_a_remark(study):
    s = study(pd.DataFrame({"Tickets": ["247", "152", "275", "68", "165", "252 (sold out)", "238 (sold out)", "90", "110", "131"] * 3}))
    found = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if any(v["name"] == "Tickets" for v in f["vars"]))
    assert "“252 (sold out)” as “252”" in found["vars"][0]["note"]


def test_late_is_in_what_the_heading_says():
    typed = ["27", "46", "on time", "12", "33"]
    assert [amounts.read(typed, h)[1] for h in ("Days late", "Late (days)", "Hours late", "Late", "Mins late")] == ["days", "days", "hours", "minutes", "minutes"]


def test_a_fahrenheit_among_celsius():
    table, unit = amounts.read(["36.4", "37.2", "35.9", "36.8", "99.1F"], "Temp")
    assert unit == "°C" and table["99.1F"] == 37.28
    assert amounts.read(["98.4", "99.4", "97.4", "36.5C"], "Temp")[1] == "°F"
    assert amounts.read(["18", "20", "95", "99F"], "Oven") is None


def test_mixed_fractions():
    assert amounts.read(["1 1/2", "3/4", "250", "2", "½", "1"], "Qty")[0] == {"1 1/2": 1.5, "3/4": 0.75, "250": 250, "2": 2, "½": 0.5, "1": 1}
    assert amounts.read(['1-1/2"', '2"', '3/4"', '1 1/4"'], "Pipe") == ({'1-1/2"': 1.5, '2"': 2, '3/4"': 0.75, '1 1/4"': 1.25}, "inches")
    assert amounts.read(["1/2", "3/4", "2/4"], "Score") is None          # one of two, or a date


def test_a_jump_in_metres_and_centimetres():
    assert amounts.read(["3m 29cm", "2m 5cm", "1m 90cm", "85cm", "3m"], "Long jump") == ({"3m 29cm": 329, "2m 5cm": 205, "1m 90cm": 190, "85cm": 85, "3m": 300}, "cm")
    assert amounts.read(["5m 30s", "4m 10s", "6m 2s"], "Lap")[1] in ("minutes", "seconds")


def test_euros_and_miles_in_words():
    assert amounts.currencies(["£5", "25 euros", "€3"]) == {"£5": "£", "25 euros": "€", "€3": "€"}
    assert amounts.read(["2 miles", "5 miles", "half a mile", "a mile and a half"], "Distance")[0] == {"2 miles": 2, "5 miles": 5, "half a mile": 0.5, "a mile and a half": 1.5}


@pytest.mark.parametrize("answers, first", [
    (["1st", "=2nd", "4th"], [1, 2, 4]), (["1", "2=", "4", "5"], [1, 2, 4, 5]), (["1", "T2", "4", "T5"], [1, 2, 4, 5]), ([f"{i}th" for i in range(4, 14)], [4, 5, 6]),
    (["1st", "2nd", "3rd", "4th"], None),                   # choices, which stay words in order
    (["T1", "T2", "T3", "T4"], None), (["1", "2", "3"], None),          # treatments, and numbers already
])
def test_where_each_came(answers, first):
    got = amounts.read(answers, "Pos")
    assert (got and list(got[0].values())[: len(first)]) == first


def test_pay_as_a_job_advert_has_it():
    plain = ["£31,000", "£35,000", "£29,500", "£40,000", "£27,000"]
    said = {"£28-32k": 30000, "£28k-£32k": 30000, "£30k pro rata": 30000, "£28,000 to £31,000": 29500, "£25k + bonus": 25000, "£22,000 p.a.": 22000, "£800-1k": 900}
    assert amounts.roughly([*plain, *list(said)[:2], "Competitive"], "Salary") == dict(list(said.items())[:2])
    for a, x in said.items():
        assert amounts.roughly([*plain, a], "Salary") == {a: x}


@pytest.mark.parametrize("heading, names", [("Cards (Y/R)", ("Y", "R")), ("Pupils M/F", ("M", "F")), ("Agreed Y/N", None), ("Date (D/M)", None), ("Time H/M", None)])
def test_two_numbers_under_two_letters(heading, names):
    said = ["3/1", "0/0", "2/0", "1/1", "4/0", "3/2", "12/15"]
    found = amounts.two_readings(said, heading)
    assert (found and found["12/15"]) == (names and (12.0, 15.0)) and (names is None or amounts.two_names(heading, (), said) == names)


def test_what_a_job_pays_is_the_middle_of_what_it_offers():
    said = [f"£{a},000 - £{a + 4},000 a year" for a in range(22, 50)] + ["£45k", "£30-35k per annum", "£13.50 an hour", "£2,000 a month", "£20 - £22 per hour"]
    read, unit = amounts.read(said, "Salary")
    assert unit == "a year" and read["£22,000 - £26,000 a year"] == 24000 and read["£45k"] == 45000 and read["£30-35k per annum"] == 32500
    assert read["£13.50 an hour"] == 13.5 * amounts.HOURS_IN_A_YEAR and read["£2,000 a month"] == 24000 and read["£20 - £22 per hour"] == 21 * amounts.HOURS_IN_A_YEAR
    by_hour, unit = amounts.read([f"£{a} - £{a + 3} per hour" for a in range(11, 25)] + ["£12.50 an hour"], "Pay")
    assert unit == "an hour" and by_hour["£11 - £14 per hour"] == 12.5
    bands = ["£20,000 - £29,999", "£30,000 - £39,999", "£40,000 - £49,999", "£50,000 - £59,999"]
    assert amounts.read(bands, "Salary") is None, "bands to choose from are groups"


def test_what_became_of_a_case_is_kept_beside_the_figures(files):
    """Declined, for half of the grants, is an answer too: reading £6,000 as a number must not lose it."""
    n = 60
    d = pd.DataFrame({"Amount awarded": [("Declined", "£6,000", "£12,500", "Withdrawn", f"£{i * 100 + 1000:,}")[i % 5] for i in range(n)],
                      "Arrived": [("On time", f"{i % 9 + 1} min late", "On time", "2 mins early", "Cancelled" if i < 20 else "On time")[i % 5] for i in range(n)],
                      "Cost": ["TBC" if i < 4 else f"£{i * 3}.50" for i in range(n)]})
    meta = files.adopt("asked", d.copy(), {}, {"kind": "upload"}, dates=True)
    found = {v["name"]: (f, v) for f in quality.check(meta, files.read_frame(meta))["findings"] for v in f["vars"]}
    award, arrived = [v["name"] for v in meta["variables"]][:2]
    assert found[award][0]["id"] == "numbers_as_text" and "kept in a second variable" in found[award][1]["note"]
    out = files.read_frame(transforms.apply(files, meta["id"], "as_numbers", {"vars": [award]})["meta"])
    assert out[f"{award}_or_not"].value_counts().to_dict() == {"Has a figure": 36, "Declined": 12, "Withdrawn": 12} and out[award].notna().sum() == 36
    late = quality.as_amounts(d["Arrived"], "Arrived")
    assert late[1] == "minutes late" and late[0].min() == -2 and late[0].isna().sum() == 4 and (late[0] == 0).sum() > 20
    assert quality.words_that_tell({"TBC": 4, "refused": 9}, 60) == [] == quality.words_that_tell({"abs": 40}, 60) and quality.words_that_tell({"Declined": 1, "Lost": 30}, 60) == []
    assert quality.as_amounts(pd.Series(np.repeat(["1time", "2times", "4times", "drugD", "drugE"], 10))) is None


def test_a_horse_of_15_2_is_fifteen_hands_and_two_inches():
    got, unit = amounts.read([f"{h}.{i}hh" for h in range(13, 17) for i in range(4)] + ["17hh"], "Height")
    assert (got["15.2hh"], got["14.3hh"], got["17hh"], unit) == (15.5, 14.75, 17.0, "hands")


def test_a_heading_that_begins_with_the_letter_of_a_unit_does_not_name_it():
    assert [amounts.named(h, "m") for h in ("Max depth", "Depth (m)", "Depth m")] == ["Max depth (m)", "Depth (m)", "Depth m"]
    assert amounts.named("Green waste", "g") == "Green waste (g)" and amounts.named("Weight in kgs", "kg") == "Weight in kgs"


def test_minutes_of_a_dive():
    assert amounts.read(["44'", "38'", "51'"], "Dive time")[0]["44'"] == 44 and amounts.read(["5'", "6'", "7'"], "Height") != amounts.read(["5'", "6'", "7'"], "Dive time")
