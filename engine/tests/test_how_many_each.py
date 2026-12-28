"""A list of what happened, with the day of each and nothing to add up: how many there were each month is a series."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms


def leavers(files, n=300):
    r = np.random.default_rng(3)
    left = pd.Series(pd.Timestamp("2023-01-10") + pd.to_timedelta(r.integers(0, 1000, n), unit="D"))
    return files.adopt("leavers", pd.DataFrame({"staff": [f"E{i:04d}" for i in range(n)], "left": left, "started": left - pd.to_timedelta(r.integers(30, 3000, n), unit="D"), "days_off": r.gamma(2, 3, n).round(1)}), {}, {"kind": "upload"})


@pytest.mark.parametrize("slots, why", [({"series": [], "time": ["left"]}, "Nothing is chosen"), ({"time": ["left"]}, "Nothing is chosen"), ({"series": ["left"]}, "left is a date"),
                                        ({"series": ["left"], "time": ["left"]}, "left is a date"), ({"series": ["staff"], "time": ["left"]}, "staff tells one row from another")])
def test_the_rows_are_counted_for_each_month(files, slots, why):
    meta = leavers(files)
    only, = chooser.cautions(files, meta, "series", slots)
    assert only["kind"] == "how_many_each" and only["text"].startswith(why) and only["fix_label"] == "Count the rows for each month"
    op = dict(only["fix"])
    made = transforms.apply(files, meta["id"], op.pop("op"), op)["new_file"]["id"]
    got = files.read_frame(files.read_meta(made))
    assert got["N_cases"].sum() == 300 and len(got) >= 30 and only["fills"] == {"series": "N_cases", "time": "left"}
    then = chooser.suggest_tried(files, files.read_meta(made), "series", {k: [v] for k, v in only["fills"].items()})
    assert then and not then[0].get("refused")


def test_figures_and_even_readings_are_not_counted(files):
    meta = leavers(files)
    assert [c["kind"] for c in chooser.cautions(files, meta, "series", {"series": ["days_off"], "time": ["left"]})] == ["several_a_period"]
    daily = files.adopt("daily", pd.DataFrame({"day": pd.date_range("2026-01-01", periods=90), "sales": np.arange(90) % 7 + 1.5}), {}, {"kind": "upload"})
    only, = chooser.cautions(files, daily, "series", {"time": ["day"]})
    assert only["kind"] == "nothing_to_count" and "There is one row for each day" in only["text"] and "fix" not in only
    years = files.adopt("years", pd.DataFrame({"yyyy": np.repeat(np.arange(2000, 2026), 12), "tmax_degC": np.tile([5.1, 6, 9, 12, 16, 19, 21, 21, 18, 14, 9, 6], 26)}), {}, {"kind": "upload"})
    only, = chooser.cautions(files, years, "series", {"time": ["yyyy"]})
    assert only["kind"] == "nothing_to_count" and "There are 12 rows for each yyyy" in only["text"]
    # And a temperature is averaged over the year before it is added up.
    only, = chooser.cautions(files, years, "series", {"series": ["tmax_degC"], "time": ["yyyy"]})
    assert only["fix"]["measures"] == [{"var": "tmax_degC", "fn": "mean"}]


@pytest.mark.parametrize("label, most, answers", [("Goals", 6, "figures"), ("Falls", 5, "figures"), ("How many falls have you had?", 4, "answers"), ("Pain score", 6, "answers"), ("Likely to come back", 10, "answers")])
def test_goals_are_figures_and_a_score_is_an_answer(files, label, most, answers):
    r = np.random.default_rng(5)
    df = pd.DataFrame({"x": np.r_[0, most, r.integers(0, most + 1, 118)], "y": np.r_[most, 0, r.integers(0, most + 1, 118)], "team": np.tile(["A", "B", "C"], 40)})
    known = {k: {"label": label + (" at home" if k == "x" and "?" not in label else ""), "measure": "ordinal"} for k in "xy"}
    meta = files.adopt("a", df, known, {"kind": "upload"})
    why = chooser.suggest(meta, "groups", {"outcome": ["y"], "groups": ["team"]})[0]["why"]
    assert f"higher {answers}" in why and f"the order of the {answers}" in why
