"""Readings of several patients on every round, or of several shops each
month: a line for each, by the hour where they are over a few days."""
import numpy as np
import pandas as pd

from conftest import run_shown
from tally_engine import chooser
from tally_engine.procedures import run


def _rounds(rng, patients=5, rounds=12):
    rows = [(pd.Timestamp(2026, 3, 2, 6) + pd.Timedelta(hours=4 * r, minutes=int(rng.integers(0, 30))), f"Bed {p + 1}", ["A", "V", "P"][int(rng.integers(0, 3))], 80.0 + r * (p + 1)) for r in range(rounds) for p in range(patients)]
    return pd.DataFrame(rows, columns=["When", "Patient", "Awake", "Pulse"])


def _chart(files, meta, series, time):
    return next(s for s in chooser.suggest_tried(files, meta, "series", {"series": [series], "time": [time]}) if s["procedure"] == "chart")


def test_each_patient_has_a_line_by_the_hour(files):
    d = _rounds(np.random.default_rng(1))
    meta = files.adopt("ward", d.copy(), {}, {"kind": "upload"}, dates=True)
    said = _chart(files, meta, "Pulse", "When")
    assert said["slots"]["colour"] == ["Patient"] and "Patient" in said["why"]
    out = run("chart", {"slots": said["slots"], "options": said["options"]}, files, meta)
    chart = next(b["chart"] for b in out["blocks"] if b["type"] == "chart")
    assert chart["x"][:2] == ["2026-03-02 06:00", "2026-03-02 10:00"] and len(chart["x"]) == 12
    assert [s["name"] for s in chart["series"]] == [f"Bed {i}" for i in range(1, 6)]
    assert "rose from 80.00 on 2 March 2026, 06:00 to 135.00" in next(b["text"] for b in out["blocks"] if b["type"] == "sentence")
    shown = run_shown(out["code"], d)["figures"]
    assert shown[("2026-03-02 10:00", "Bed 1")] == 81


def test_a_thing_that_comes_by_chance_has_no_line(files):
    d = _rounds(np.random.default_rng(2)).drop(columns="Patient")
    meta = files.adopt("ward", d, {}, {"kind": "upload"}, dates=True)
    assert _chart(files, meta, "Pulse", "When")["slots"]["colour"] == []


def test_three_shops_each_month(files):
    d = pd.DataFrame([(pd.Timestamp(2024 + m // 12, m % 12 + 1, 1), s, 100.0 + m * k) for m in range(24) for k, s in enumerate(("Leeds", "York", "Hull"))], columns=["Month", "Shop", "Takings"])
    meta = files.adopt("shops", d, {}, {"kind": "upload"}, dates=True)
    assert _chart(files, meta, "Takings", "Month")["slots"]["colour"] == ["Shop"]


def test_rounds_a_few_minutes_early_are_put_together(files):
    from tally_engine.procedures.chart import _by_the_hour
    when = pd.Series([pd.Timestamp(2026, 3, 2 + r // 6, 4 * (r % 6)) + pd.Timedelta(minutes=(p * 37) % 120) for r in range(12) for p in range(4)])
    at, hours = _by_the_hour(when, pd.Series(list("abcd") * 12))
    assert hours == 2 and at.nunique() == 12
    assert _by_the_hour(pd.Series(pd.date_range("2026-01-01", periods=30, freq="D")), None) is None
