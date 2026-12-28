"""A link between two amounts that both go up and down within each person,
and one thing in two units that takes only a few values."""
import numpy as np
import pandas as pd

from tally_engine import chooser
from tally_engine.procedures import run

RNG = np.random.default_rng(79)


def cautions(files, d, goal, **slots):
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    return meta, chooser.cautions(files, meta, goal, slots)


def diary(people=20, days=12):
    """The more somebody sleeps the better their mood is, but those who sleep least are the cheerful ones."""
    who = np.repeat(np.arange(1, people + 1), days)
    usual = np.repeat(np.linspace(5, 9, people), days)
    sleep = usual + RNG.normal(0, 0.6, len(who))
    return pd.DataFrame({"participant": who, "sleep_hours": sleep.round(2), "mood": (90 - 8 * usual + 5 * (sleep - usual) + RNG.normal(0, 1, len(who))).round(2)})


def test_a_link_within_each_person_is_asked_of_a_model(files):
    meta, said = cautions(files, diary(), "relate", vars=["sleep_hours", "mood"])
    one = next(c for c in said if c["kind"] == "several_each")
    assert one["goal"] == "predict" and one["fills"] == {"outcome": ["mood"], "predictors": ["sleep_hours"], "cluster": ["participant"]}
    assert "240 rows come from only 20" in one["text"]
    best = chooser.suggest_tried(files, meta, "predict", one["fills"])[0]
    assert best["procedure"] == "mixed"
    out = run("mixed", {"slots": best["slots"], "options": best.get("options") or {}}, files, meta)
    rows = [r for b in out["blocks"] if b["type"] == "table" for r in b["rows"] if "sleep" in str(r)]
    assert rows and "240" in str(out["blocks"])


def test_the_order_of_the_trials_is_not_the_outcome(files):
    d = diary().rename(columns={"sleep_hours": "rt"}).drop(columns="mood")
    d["trial"] = d.groupby("participant").cumcount() + 1
    _, said = cautions(files, d, "relate", vars=["rt", "trial"])
    assert next(c for c in said if c["kind"] == "several_each")["fills"]["outcome"] == ["rt"]


def test_one_row_each_says_nothing(files):
    d = pd.DataFrame({"participant": range(1, 101), "sleep_hours": RNG.normal(7, 1, 100).round(2), "mood": RNG.normal(50, 9, 100).round(1)})
    _, said = cautions(files, d, "relate", vars=["sleep_hours", "mood"])
    assert not [c for c in said if c["kind"] == "several_each"]


def test_fte_and_contracted_hours_are_one_thing(files):
    fte = RNG.choice([0.5, 0.6, 0.8, 1.0], 60)
    d = pd.DataFrame({"FTE": fte, "Contracted": 37.5 * fte, "Overtime": RNG.normal(3, 1, 60).round(1)})
    _, said = cautions(files, d, "relate", vars=["FTE", "Contracted"])
    assert "told_twice" in {c["kind"] for c in said}
    _, said = cautions(files, d, "relate", vars=["FTE", "Overtime"])
    assert "told_twice" not in {c["kind"] for c in said}


def test_average_handling_time_is_not_added_up(files):
    n = 150
    d = pd.DataFrame({"Opened": pd.Timestamp("2026-02-02") + pd.to_timedelta(np.sort(RNG.choice(30_000, n, replace=False)), unit="min"), "AHT": RNG.uniform(2, 19, n).round(2), "Sales": RNG.uniform(20, 190, n).round(2)})
    for name, fn in (("AHT", "mean"), ("Sales", "sum")):
        _, said = cautions(files, d, "series", series=[name], time=["Opened"])
        one = next(c for c in said if c["kind"] == "several_a_period")
        assert one["fix"]["measures"] == [{"var": name, "fn": fn}]


def test_a_runner_with_many_runs(files):
    d = pd.DataFrame({"Runner": np.repeat(["Jo", "Max", "Sal", "Ray", "Kit", "Liv"], 20), "Distance": RNG.normal(10, 2, 120).round(2), "Pace": RNG.normal(5, 0.4, 120).round(2)})
    _, said = cautions(files, d, "relate", vars=["Distance", "Pace"])
    assert next(c for c in said if c["kind"] == "several_each")["fills"]["cluster"] == ["Runner"]
