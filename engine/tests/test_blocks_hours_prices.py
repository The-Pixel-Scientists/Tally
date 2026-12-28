"""A trial laid out in blocks, appointments by the hour, and £ to £££ in their order."""
import numpy as np
import pandas as pd
import pytest
from conftest import run_shown

from tally_engine import chooser, quality, ratings, transforms
from tally_engine.procedures import run
from tally_engine.datasets import Problem

RNG = np.random.default_rng(69)


def wheat(files, block=lambda b: f"Block {b}", each=1, name="Rep"):
    rows = [{name: block(b), "Variety": v, "Nitrogen": n, "Yield": 6 + n / 80 + (v == "Graham") * .4 + b * .9 + RNG.normal(0, .3)} for b in range(1, 5) for v in ("Skyfall", "Graham", "Zyatt") for n in (0, 100, 200) for _ in range(each)]
    return files.adopt("wheat", pd.DataFrame(rows), {}, {"kind": "upload"})


def table(out, title):
    return next(b for b in out["blocks"] if b["type"] == "table" and b["title"].startswith(title))


def told(files, meta, **slots):
    return [c for c in chooser.cautions(files, meta, "groups", slots) if c["kind"] == "in_blocks"]


@pytest.mark.parametrize("block", [lambda b: f"Block {b}", lambda b: b])           # named, and numbered 1 to 4
def test_the_blocks_of_a_trial_are_held_steady(files, block):
    meta = wheat(files, block)
    asked = {"outcome": ["Yield"], "groups": ["Variety"]}
    one = told(files, meta, **asked)[0]
    assert one["fills"] == {"allow": ["Rep"]} and "every group of Variety" in one["text"]
    assert not told(files, meta, **asked, **one["fills"])
    best = chooser.suggest_tried(files, meta, "groups", {**asked, **one["fills"]})[0]
    assert best["procedure"] == "anova_factorial" and best["slots"]["factors"] == ["Variety"] and best["slots"]["blocks"] == ["Rep"]


def test_two_treatments_keep_how_they_work_together_beside_blocks(files):
    meta = wheat(files)
    slots = {"dependent": ["Yield"], "factors": ["Variety", "Nitrogen"], "covariates": [], "blocks": ["Rep"]}
    out = run("anova_factorial", {"slots": slots}, files, meta)
    rows = {r["source"]: r for r in table(out, "Tests of between")["rows"]}
    assert list(rows)[:4] == ["Variety", "Nitrogen", "Rep", "Variety × Nitrogen"] and rows["Error"]["df"] == 36 - 1 - 2 - 2 - 4 - 3
    shown = run_shown(out["code"], files.read_frame(meta))["model"]
    import statsmodels.api as sm
    theirs = sm.stats.anova_lm(shown, typ=3)
    assert rows["Variety × Nitrogen"]["F"] == pytest.approx(theirs.loc["C(Variety, Sum):C(Nitrogen, Sum)", "F"]) and rows["Variety"]["F"] == pytest.approx(theirs.loc["C(Variety, Sum)", "F"])
    said = " ".join(b["text"] for b in out["blocks"] if b["type"] == "sentence")
    assert "with Rep held steady" in said and "effect of Rep" not in said
    assert not [b for b in out["blocks"] if b["type"] == "notice" and "fewer than 10" in b["text"]]


def test_a_block_cannot_be_a_factor_as_well(files):
    with pytest.raises(Problem, match="two places"):
        run("anova_factorial", {"slots": {"dependent": ["Yield"], "factors": ["Rep"], "blocks": ["Rep"]}}, files, wheat(files))


def test_no_blocks_are_seen_where_there_are_none(files):
    assert not told(files, wheat(files, name="Farm"), outcome=["Yield"], groups=["Variety"])
    meta = wheat(files)
    assert not told(files, meta, outcome=["Yield"], groups=["Rep"]) and not told(files, meta, outcome=["Variety"], groups=["Nitrogen"])
    f = files.read_frame(meta).iloc[3:]
    assert not told(files, files.adopt("torn", f, {}, {"kind": "upload"}), outcome=["Yield"], groups=["Variety"])


def test_appointments_go_by_the_hour(files):
    at = [f"{h % 12 or 12:02d}:{m:02d} {'PM' if h > 11 else 'AM'}" for h in range(9, 17) for m in range(0, 60, 10)]
    meta = files.adopt("gp", pd.DataFrame({"Appt time": at * 5, "Outcome": RNG.choice(["Attended", "DNA"], 240)}), {}, {"kind": "upload"})
    one = chooser.cautions(files, meta, "groups", {"outcome": ["Outcome"], "groups": ["Appt_time"]})[0]
    assert one["kind"] == "times_apart" and one["fix"]["by"] == "hour"
    did = transforms.apply(files, meta["id"], one["fix"]["op"], {k: v for k, v in one["fix"].items() if k != "op"})
    meta = files.read_meta(meta["id"])
    made = files.read_frame(meta)[one["becomes"]]
    assert sorted(made.unique()) == list(range(9, 17)) and "in 8 groups" in did["say"]
    var = next(v for v in meta["variables"] if v["name"] == one["becomes"])
    assert var["values"]["14"] == "14:00 to 14:59"


def test_an_hour_from_words_with_no_time_is_missing(files):
    meta = files.adopt("late", pd.DataFrame({"Seen": ["09:10", "10:45", "late", "24:00"]}), {}, {"kind": "upload"})
    said = transforms.apply(files, meta["id"], "date_groups", {"var": "Seen", "by": "hour"})["say"]
    assert "1 answer with no time in it is missing" in said and files.read_frame(files.read_meta(meta["id"]))["Seen_hour"].tolist()[3] == 0


@pytest.mark.parametrize("words, steps", [(["£", "£££", "££"], ("£", "££", "£££")), (["$$", "$"], ("$", "$$")), (["mod", "low", "high"], ("low", "mod", "high")), (["Gold", "Commended", "Bronze", "Silver"], ("Commended", "Bronze", "Silver", "Gold"))])
def test_orders_that_were_not_known(words, steps):
    assert ratings.in_order(tuple(words)).steps == steps


def test_pounds_and_dollars_have_no_order_between_them():
    assert ratings.in_order(("£", "$")) is None


@pytest.mark.parametrize("extra, offered", [({"Mins": 11}, True), ({"Days waited": 7}, False)])
def test_the_wait_for_an_appointment(files, extra, offered):
    booked = [pd.Timestamp("2026-03-02") + pd.Timedelta(days=i % 40) for i in range(80)]
    meta = files.adopt("gp", pd.DataFrame({"Date booked": booked, "Appt date": [d + pd.Timedelta(days=i % 13) for i, d in enumerate(booked)], **{k: [v + i % 5 for i in range(80)] for k, v in extra.items()}}), {}, {"kind": "upload"})
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "how_long_it_took"]
    assert [(f["fix"]["args"]["start"], f["fix"]["args"]["end"]) for f in found] == ([("Date_booked", "Appt_date")] if offered else [])


def test_amounts_run_along_the_foot_of_the_chart(files):
    out = run("anova_factorial", {"slots": {"dependent": ["Yield"], "factors": ["Variety", "Nitrogen"]}}, files, wheat(files))
    chart = next(b for b in out["blocks"] if b["type"] == "chart")["chart"]
    assert "Nitrogen on Yield" in chart["headline"] and [str(x) for x in chart["categories"]] == ["0", "100", "200"]
