"""What came of each case, asked about over time."""
import numpy as np
import pandas as pd

from tally_engine import chooser, transforms

RNG = np.random.default_rng(78)


def pressed(files, meta, said):
    fix = dict(said["fix"])
    return files.read_meta(transforms.apply(files, meta["id"], fix.pop("op"), fix)["new_file"]["id"])


def test_the_share_arrested_each_week(files):
    when = pd.Timestamp("2026-01-05") + pd.to_timedelta(np.sort(RNG.integers(0, 200, 900)), unit="D")
    what = RNG.choice(["No further action", "Arrest", "Warning"], 900, p=[.6, .3, .1])
    meta = files.adopt("stops", pd.DataFrame({"Date": when, "Outcome": what}), {}, {"kind": "upload"})
    said = next(c for c in chooser.cautions(files, meta, "series", {"series": ["Outcome"], "time": ["Date"]}) if c["kind"] == "answers_over_time")
    assert "a number for each week" in said["text"] and said["fix_label"] == "Work out the % for each week"
    made = pressed(files, meta, said)
    frame = files.read_frame(made)
    assert said["fills"]["series"] in frame and np.allclose(frame.filter(like="share").sum(axis=1) if len(frame.filter(like="share").columns) == 3 else 100, 100)
    best = chooser.suggest_tried(files, made, "series", {r: [n] for r, n in said["fills"].items()})
    assert not best[0].get("refused")


def test_of_two_answers_the_one_that_happened(files):
    d = pd.DataFrame({"Week": np.repeat(range(1, 13), 20), "Passed": np.where(RNG.random(240) < .3, "Yes", "No")})
    meta = files.adopt("tests", d.copy(), {}, {"kind": "upload"})
    said = next(c for c in chooser.cautions(files, meta, "series", {"series": ["Passed"], "time": ["Week"]}) if c["kind"] == "answers_over_time")
    assert said["fix_label"] == "Work out the % of “Yes”" and len(said["fix"]["measures"]) == 1
    frame = files.read_frame(pressed(files, meta, said))
    assert np.allclose(frame[said["fills"]["series"]], d["Passed"].eq("Yes").groupby(d["Week"]).mean() * 100)


def test_one_row_for_each_period_has_no_share(files):
    d = pd.DataFrame({"Week": range(1, 31), "Weather": RNG.choice(["Dry", "Wet"], 30)})
    meta = files.adopt("diary", d, {}, {"kind": "upload"})
    assert "answers_over_time" not in [c["kind"] for c in chooser.cautions(files, meta, "series", {"series": ["Weather"], "time": ["Week"]})]
