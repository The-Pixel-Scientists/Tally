# SPDX-License-Identifier: Apache-2.0
"""A series that leaves out days, months or hours, and the copy that fills
them in (transforms.fill_periods, chooser.periods_left_out)."""

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms
from tally_engine.datasets import Problem


def fill(files, meta, **o):
    done = transforms.apply(files, meta["id"], "fill_periods", o)
    made = files.read_meta(done["new_file"]["id"])
    return files.read_frame(made), made, done["say"]


@pytest.mark.parametrize("freq", ["D", "B", "W", "W-WED", "MS", "ME", "SMS", "QS", "QE", "YS", "h", "30min", "15min", "5min"])
def test_the_dates_put_back_are_the_ones_taken_out(files, freq):
    rng = np.random.default_rng(len(freq))
    when = pd.date_range("2021-01-01" if freq in ("D", "B") else "2020-06-03", periods=60, freq=freq)
    df = pd.DataFrame({"when": when, "y": np.arange(60.0) * 3 + 1})
    gone = rng.choice(np.arange(1, 59), 7, replace=False)
    s = Study(files, df.drop(gone).reset_index(drop=True))
    if freq == "SMS":               # the 1st and the 15th keep no even step
        with pytest.raises(Problem, match="no even step"):
            fill(files, s.meta, time="when", vars=["y"])
        return
    got, made, say = fill(files, s.meta, time="when", vars=["y"])
    assert list(pd.to_datetime(got["when"])) == list(when) and "7 figures filled in" in say
    assert np.flatnonzero(got["Filled_in"] == 1).tolist() == sorted(gone.tolist())
    if freq not in ("B", "MS", "ME", "QS", "QE", "YS"):         # a straight line in time, and those are not evenly apart
        assert np.allclose(got["y"], df["y"])
    assert next(v for v in made["variables"] if v["name"] == "Filled_in")["values"]["1"] == "Yes"
    assert len(files.read_frame(s.meta)) == 53


def test_a_series_with_gaps_is_offered_a_copy_without_them(files):
    when = pd.date_range("2025-03-01", periods=24 * 12, freq="h")
    y = 10 + 5 * np.sin(np.arange(len(when)) / 24 * 2 * np.pi)
    s = Study(files, pd.DataFrame({"when": when, "kWh": y, "site": "A"}).drop([30, 31, 32, 100]).reset_index(drop=True))
    slots = {"series": ["kWh"], "time": ["when"]}
    (c,) = chooser.cautions(files, s.meta, "series", slots)
    assert c["kind"] == "periods_left_out" and c["text"].startswith("There is a figure for every hour but 4, the last of them 5 March 2025, 04:00, and")
    for second in (False, True):
        fix = {**c, **(c["or"] if second else {})}
        done = transforms.apply(files, s.meta["id"], fix["fix"]["op"], fix["fix"])
        made = files.read_meta(done["new_file"]["id"])
        got = files.read_frame(made)
        assert len(got) == len(when) and (got["kWh"].iloc[[30, 31, 32, 100]] == 0).all() == second
        assert chooser.cautions(files, made, "series", slots) == []
        assert chooser.suggest_tried(files, made, "series", slots)[0]["options"]["period"] == 24
    whole = Study(files, pd.DataFrame({"when": when, "kWh": y}))
    assert chooser.cautions(files, whole.meta, "series", slots) == []


def test_a_bank_statement_stays_newest_first_and_blanks_inside_are_filled(files):
    when = pd.date_range("2024-01-01", periods=30, freq="D")[::-1]
    y = np.arange(30.0)
    y[[0, 7]], y[9] = np.nan, -99
    s = Study(files, pd.DataFrame({"when": when, "y": y}).drop([20]).reset_index(drop=True), known={"y": {"missing": [-99]}})
    got, _, say = fill(files, s.meta, time="when", vars=["y"])
    assert list(pd.to_datetime(got["when"])) == list(when) and "3 figures" in say
    assert np.isnan(got["y"].iloc[0]) and got["y"].iloc[1:].tolist() == list(np.arange(1.0, 30))


def test_what_cannot_be_filled_says_why(files):
    when = pd.date_range("2024-01-01", periods=30, freq="D")
    s = Study(files, pd.DataFrame({"when": when, "y": np.arange(30.0), "word": "a", "twice": [*when[:-1], when[0]]}))
    for o, why in (({"time": "when", "vars": ["y"]}, "nothing to fill in"), ({"time": "y", "vars": ["y"]}, "not a date"), ({"time": "when", "vars": ["word"]}, "Choose the numbers"),
                   ({"time": "twice", "vars": ["y"]}, "more than one case"), ({"time": "when", "vars": ["y"], "how": "guess"}, "either side")):
        with pytest.raises(Problem, match=why):
            fill(files, s.meta, **o)


@pytest.mark.parametrize("said", ["%B %Y", "%b %Y", "%b-%y", "%m/%Y", "quarter"])
def test_months_and_quarters_in_words_are_put_back_in_the_same_words(files, said):
    when = pd.period_range("2019-04", periods=36, freq="Q" if said == "quarter" else "M")
    words = [f"{p.year} Q{p.quarter}" if said == "quarter" else p.strftime(said) for p in when]
    df = pd.DataFrame({"when": words, "y": 100.0 + np.arange(36)})
    s = Study(files, df.drop([12, 13, 20]).reset_index(drop=True))
    slots = {"series": ["y"], "time": ["when"]}
    (c,) = chooser.cautions(files, s.meta, "series", slots)
    assert f"but 3, the last of them {words[20]}, and" in c["text"]
    assert "3 " in next(b["text"] for b in s.run("decomposition", {"period": 4}, **slots).result["blocks"] if "no figure in the file" in b.get("text", ""))
    got, _, _ = fill(files, s.meta, **{k: v for k, v in c["fix"].items() if k != "op"})
    assert got["when"].tolist() == words and np.allclose(got["y"], df["y"], atol=0.2)


def test_the_cases_that_are_not_in_the_copy_are_said(files):
    d = pd.DataFrame({"when": [*pd.date_range("2025-01-01", periods=20), None], "y": np.arange(21.0)}).drop(5).reset_index(drop=True)
    s = Study(files, d)
    assert "It is without 1 case with nothing in when." in fill(files, s.meta, time="when", vars=["y"])[2]
    assert "without" not in fill(files, Study(files, d.dropna()).meta, time="when", vars=["y"])[2]
