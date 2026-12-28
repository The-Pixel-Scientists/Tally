"""What people keep of polls, galas, houses and the gym: periods with a day alone among them, a tie, and units left off some."""

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import amounts, chooser, quality, textfiles, transforms

FIELDWORK = ["4 Jan 2025", "7\u20139 Jan 2025", "12\u201314 Jan 2025", "31 Jan \u2013 2 Feb 2025", "8 Feb 2025", "30 Dec 2025 \u2013 1 Jan 2026"]


def test_a_day_alone_among_periods_is_a_period_of_a_day():
    read = textfiles.two_dates(FIELDWORK)
    assert [f"{a:%d%m}{b:%d%m}" for a, b in read.values()] == ["04010401", "07010901", "12011401", "31010202", "08020802", "30120101"]
    assert textfiles.two_dates([f"{i} Jan 2025" for i in range(1, 9)] + ["7\u20139 Jan 2025"]) is None           # dates, and one that is not
    assert textfiles.two_dates([f"{i} Jan 2025" for i in range(1, 9)]) is None


def test_the_dates_made_already_are_the_ones_to_use(files):
    meta = files.adopt("polls", pd.DataFrame({"Fieldwork": FIELDWORK, "Lab": [30.0, 29, 31, 28, 27, 26]}), {}, {"kind": "upload"})
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "period_dates")
    assert found["vars"][0]["note"] == "such as \u201c7\u20139 Jan 2025\u201d, from 7 January 2025 to 9 January 2025"
    meta = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["meta"]
    (said,) = chooser.cautions(files, meta, "series", {"series": ["Lab"], "time": ["Fieldwork"]})
    assert said["becomes"] == "Fieldwork_from" and "fix" not in said and said["fix_label"] == "Use Fieldwork (from)"


@pytest.mark.parametrize("typed, heading, read", [
    (["Tie", "1", "2", "3", "4", "5"], "Lead", {"Tie": 0.0}),
    (["Tie", "1", "2", "3", "4", "5"], "Colour", {}),
    (["7", "8", "8.5", "9", "7-8"], "RPE", {"7-8": 7.5}),
    (["0", "1", "2", "3-4"], "Drinks", {})])
def test_a_tie_and_an_effort_between_two(typed, heading, read):
    assert amounts.roughly(typed, heading) == read


def test_an_area_with_its_unit_left_off_some():
    typed = ["1,020 sq ft", "850", "900 sqft", "1,100"]
    assert amounts.as_written(typed, "Sq ft") == ({"1,020 sq ft": 1020.0, "850": 850.0, "900 sqft": 900.0, "1,100": 1100.0}, "sq ft")
    assert amounts.as_written(["40 kWh", "38 kWh", "45 kWh", "41", "39"], "Used")[0]["41"] == 41.0
    assert "850" not in (amounts.as_written(typed, "Area (m\u00b2)") or ({},))[0]                     # the heading says another


def test_what_became_of_each_followed_over_time_however_evenly_they_came(files):
    rng = np.random.default_rng(5)
    d = pd.DataFrame({"Date": pd.Timestamp("2026-03-01") + pd.to_timedelta(np.arange(300) * 150, unit="min"), "Outcome": rng.choice(["No further action", "Arrest", "Warning"], 300)})
    meta = files.adopt("stops", d, {}, {"kind": "upload"})
    said = next(c for c in chooser.cautions(files, meta, "series", {"series": ["Outcome"], "time": ["Date"]}) if c["kind"] == "answers_over_time")
    assert said["fix_label"] == "Work out the % for each day" and said["fix"]["every"] == "day"


def test_points_of_a_gala_are_added_up_for_each_club(files):
    d = pd.DataFrame({"Club": ["Otters", "Marlins", "Dolphins"] * 20, "Pts": [float(x % 7) for x in range(60)]})
    meta = files.adopt("gala", d, {}, {"kind": "upload"})
    assert meta["variables"][1]["measure"] == "scale"
    first = chooser.suggest_tried(files, meta, "describe", {"vars": ["Pts"], "by": ["Club"]})[0]
    assert first["title"] == "Totals and means" and first["options"]["total"]


def test_the_unit_that_several_lines_share_is_told_once(files):
    at = pd.date_range("2025-01-01", periods=10, freq="MS")
    d = pd.DataFrame({"Month": at, "Lab": np.linspace(30, 21, 10), "Ref": np.linspace(20, 29, 10), "Turnout": np.linspace(50, 60, 10)})
    known = {"Lab": {"label": "Lab (%)"}, "Ref": {"label": "Ref (%)"}}
    s = Study(files, d.copy(), known=known)
    out = s.run("chart", show=["Lab", "Ref"], along=["Month"])
    (drawn,) = out.charts()
    assert [x["name"] for x in drawn["series"]] == ["Lab", "Ref"] and drawn["y_label"] == "%" and drawn["headline"] == "Lab and Ref (%) by Month"
    assert out.plain()[0] == "The figure went up most for “Ref”, which rose from 20.00% in January 2025 to 29.00% in October 2025. It went down most for “Lab”, which fell from 30.00% in January 2025 to 21.00% in October 2025."
    (drawn,) = s.run("chart", show=["Lab", "Turnout"], along=["Month"]).charts()
    assert [x["name"] for x in drawn["series"]] == ["Lab (%)", "Turnout"]
