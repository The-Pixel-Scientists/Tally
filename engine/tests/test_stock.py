# SPDX-License-Identifier: Apache-2.0
"""How many there were at a time, from the day each began and the day it ended."""
import numpy as np
import pandas as pd
import pytest

from conftest import run_shown
from tally_engine import chooser, procedures
from tally_engine.datasets import Problem

JOINED = ["2023-01-10", "2023-02-01", "2023-02-20", "2023-04-01", "2023-05-05", "2023-05-31", None]
LEFT = [None, "2023-03-31", "2023-04-02", None, "2023-05-20", None, None]


@pytest.fixture
def club(files):
    df = pd.DataFrame({"Date joined": pd.to_datetime(JOINED), "Date left": pd.to_datetime(LEFT), "Kind": ["Adult", "Child"] * 3 + ["Adult"]})
    return files, files.adopt("Club", df, {}, {"kind": "upload"}, dates=True)


def run(club, options=None, **slots):
    files, meta = club
    return procedures.run("how_many_at_a_time", {"slots": {"start": ["Date_joined"], "end": ["Date_left"], "by": [], **slots}, "options": options or {}}, files, meta)


def tables(result):
    return [b for b in result["blocks"] if b["type"] == "table"]


def words(result):
    return " ".join(b.get("text", "") for b in result["blocks"])


def test_the_start_and_the_end_of_each_month_agree(club):
    result = run(club, {"every": "month"})
    rows = tables(result)[0]["rows"]
    assert [(r["when"], r["start"], r["came"], r["went"], r["end"]) for r in rows] == [
        ("Jan 2023", 0, 1, 0, 1), ("Feb 2023", 1, 2, 0, 3), ("Mar 2023", 3, 0, 1, 2), ("Apr 2023", 2, 1, 1, 2), ("May 2023", 2, 2, 1, 3)]
    assert "1 case has no Date joined, and is left out" in words(result)
    assert "There were 3 at the end of May 2023" in words(result)


def test_by_groups_they_add_up_to_the_whole(club):
    first, second = tables(run(club, {"every": "month"}, by=["Kind"]))
    assert [r["g0"] + r["g1"] for r in second["rows"]] == [r["end"] for r in first["rows"]]


def test_an_end_before_its_beginning_is_told_and_left_out(files):
    df = pd.DataFrame({"Opened": pd.to_datetime(["2024-01-05", "2024-02-05", "2024-03-05"]), "Closed": pd.to_datetime(["2024-01-01", "2024-02-25", None])})
    meta = files.adopt("Cases", df, {}, {"kind": "upload"}, dates=True)
    result = procedures.run("how_many_at_a_time", {"slots": {"start": ["Opened"], "end": ["Closed"]}, "options": {"every": "month"}}, files, meta)
    assert "1 case ends before it begins" in words(result) and [r["end"] for r in tables(result)[0]["rows"]] == [0, 1]


def test_turnover_is_of_whole_years_with_enough_in_them(files):
    rng = np.random.default_rng(1)
    began = pd.Timestamp("2018-01-01") + pd.to_timedelta(rng.integers(0, 2300, 300), "D")
    ended = (began + pd.to_timedelta(rng.integers(30, 3000, 300), "D")).to_series(index=range(300))
    ended = ended.where(ended < pd.Timestamp("2024-06-30"))
    meta = files.adopt("Staff", pd.DataFrame({"Start date": began, "Leaving date": ended}), {}, {"kind": "upload"}, dates=True)
    names = [v["name"] for v in meta["variables"]]
    result = procedures.run("how_many_at_a_time", {"slots": {"start": names[:1], "end": names[1:]}, "options": {"every": "year"}}, files, meta)
    rows = tables(result)[0]["rows"]
    assert rows[-1]["rate"] is None and rows[-1]["when"] == "2024"          # half a year is no year
    assert rows[3]["rate"] == pytest.approx(200 * rows[3]["went"] / (rows[3]["start"] + rows[3]["end"]))
    assert "a turnover of" in words(result)


def test_an_end_still_to_come_is_no_end_yet(files):
    soon = pd.Timestamp.now().normalize() + pd.Timedelta(days=400)
    df = pd.DataFrame({"Lease start": pd.to_datetime(["2022-01-05", "2022-05-05", "2023-03-05"]), "Lease end": [soon, pd.Timestamp("2023-01-10"), soon]})
    meta = files.adopt("Leases", df, {}, {"kind": "upload"}, dates=True)
    names = [v["name"] for v in meta["variables"]]
    result = procedures.run("how_many_at_a_time", {"slots": {"start": names[:1], "end": names[1:]}, "options": {"every": "quarter"}}, files, meta)
    assert tables(result)[0]["rows"][-1]["when"] == "Jan to Mar 2023" and "There were 2 on 5 Mar 2023" in words(result)


def test_the_lines_shown_count_the_same(club, capsys):
    files, meta = club
    run_shown(run(club, {"every": "month"})["code"], files.read_frame(meta))
    assert [line.split()[-1] for line in capsys.readouterr().out.splitlines()] == ["1", "3", "2", "2", "3"]


def test_what_cannot_be_counted_is_said(club):
    with pytest.raises(Problem, match="both the beginning and the end"):
        run(club, end=["Date_joined"])


def test_the_guide_offers_it_for_the_two_dates_in_either_order(club):
    files, meta = club
    for pair in (["Date_joined", "Date_left"], ["Date_left", "Date_joined"]):
        first = chooser.suggest_tried(files, meta, "describe", {"vars": pair, "by": ["Kind"]})[0]
        assert first["procedure"] == "how_many_at_a_time" and first["slots"] == {"start": ["Date_joined"], "end": ["Date_left"], "by": ["Kind"]}
    said = chooser.cautions(files, meta, "describe", {"vars": ["Date_joined", "Date_left"]})
    assert said[0]["kind"] == "how_long_instead" and said[0]["fix"]["op"] == "time_between"


def test_r_counts_the_same():
    import json
    import re

    import rsketch_cases as cases

    kept = json.loads((cases.HERE / "r_sketches.json").read_text(encoding="utf-8"))
    for name in ("how_many_at_a_time", "how many at a time, by the year", "how many at a time, all still there"):
        said = [int(m[1]) for m in re.finditer(r"^\d+\s+\d{4}-\d\d-\d\d\s+(\d+)$", kept[name]["said"], re.M)]
        assert said == [r["end"] for r in tables(cases.result(name))[0]["rows"]] and len(said) > 2
