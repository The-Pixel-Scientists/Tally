"""A length of time in minutes is said in minutes and seconds, as 5.75
minutes is too easily read as 5:75. The tables keep the figure as it is."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import results


@pytest.mark.parametrize("label, x, said", [
    ("Time (minutes)", 55.9154, "55 min 55 s"),
    ("Time (mins)", 60.0, "60 min"),
    ("Time (minutes)", 59.999, "60 min"),
    ("Time (minutes)", 1320.5, "1,320 min 30 s"),
    ("Wait (min)", 0.75, "45 s"),
    ("Wait (min)", 0.0412, "2.5 s"),
    ("Wait (min)", -2.25, "-2 min 15 s"),
    ("Pace (min/km)", 5.7485, "5:45 min/km"),
    ("Pace (min/mile)", 8.0, "8:00 min/mile"),
    ("Pace (min/km)", np.float64(5.999), "6:00 min/km"),
    ("Time (hours)", 7.5, "7.50 hours"),
    ("Time (seconds)", 71.768, "1 min 11.77 s"),
    ("Time (seconds)", 59.5, "59.50 seconds"),
    ("Time (seconds)", 60.0, "60.00 seconds"),
    ("Time (seconds)", 120.0, "2 min"),
    ("Time (secs)", 119.999, "2 min"),
    ("Time (seconds)", 0.35, "0.35 seconds"),
    ("Height (inches)", 67.32, "5 ft 7.3 in"),
    ("Height (inches)", 72.0, "6 ft"),
    ("Height (inches)", 3.2, "3.20 inches"),
    ("Sleep (hours)", 7.07, "7 h 4 min"),
    ("Journey time (hrs)", 0.5, "30 min"),
    ("Time taken (hours)", 5.999, "6 h"),
    ("Sleep (hours)", 60.5, "60.50 hours"),
    ("Volunteering (hours)", 7.88, "7.88 hours"),
    ("Reading age (months)", 103.25, "8 years 7 months"),
    ("Reading age (months)", 97.4, "8 years 1 month"),
    ("Age (months)", 96.0, "8 years"),
    ("Age (months)", 13.5, "13.50 months"),
    ("Contract (months)", 72.0, "72.00 months"),
    ("Rainfall (inches)", 31.5, "31.50 inches"),
])
def test_minutes_and_seconds(label, x, said):
    assert results.as_said(label)[1](x).replace("\u00a0", " ") == said


def test_words_put_in_place_of_a_figure_are_left_alone():
    assert results.so_much_more("Time (minutes)", "38").replace("\u00a0", " ") == "38 minutes more of Time"
    assert results.as_said("Time (minutes)", lambda _: "about 4")[1](4.25).replace("\u00a0", " ") == "about 4 minutes"
    names, fig = results.all_said(["Before (minutes)", "After (minutes)"])
    assert names == ["Before", "After"] and fig(4.5).replace("\u00a0", " ") == "4 min 30 s"


def test_the_sentence_has_them_and_the_table_the_figure(study):
    from tally_engine.procedures import run

    s = study(pd.DataFrame({"Time": [20.5, 21.0, 25.25, 30.75] * 5, "Pace": [4.5, 5.25, 5.75, 6.0] * 5}), known={"Time": {"label": "Time (minutes)"}, "Pace": {"label": "Average pace (min/km)"}})
    said = next(b["text"] for b in run("descriptives", {"slots": {"vars": ["Time"]}, "options": {}}, s.files, s.meta)["blocks"] if b["type"] == "sentence").replace("\u00a0", " ")
    assert said.startswith("On average, Time was 24 min 23 s")
    one = run("descriptives", {"slots": {"vars": ["Pace"]}, "options": {}}, s.files, s.meta)
    assert next(b["text"] for b in one["blocks"] if b["type"] == "sentence").replace("\u00a0", " ").startswith("Average pace was 5:23 min/km")
    assert next(b for b in one["blocks"] if b["type"] == "table")["rows"][0]["mean"] == pytest.approx(5.375)
