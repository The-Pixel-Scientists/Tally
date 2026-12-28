"""One thing told twice, a trend across Wk 1 to Wk 12, and Café kept as Cafe."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms

RNG = np.random.default_rng(70)


def twice(files, meta, goal, **slots):
    return [c for c in chooser.cautions(files, meta, goal, slots) if c["kind"] == "told_twice"]


def test_a_percentage_and_what_it_was_worked_out_from(files):
    missed = RNG.integers(0, 60, 120)
    meta = files.adopt("att", pd.DataFrame({"Attendance (%)": (100 - missed / 1.9).round(1), "Sessions missed": missed, "Score": RNG.normal(50, 9, 120)}), {}, {"kind": "upload"})
    a, m = "Attendance", "Sessions_missed"
    names = {v["label"] if v.get("label") else v["name"]: v["name"] for v in meta["variables"]}
    a = names.get("Attendance (%)", a)
    one = twice(files, meta, "relate", vars=[a, m])
    assert len(one) == 1 and "one falling as the other rises" in one[0]["text"] and "one of them is enough" in one[0]["text"]
    assert twice(files, meta, "predict", outcome=[a], predictors=["Score", m]) and not twice(files, meta, "predict", outcome=["Score"], predictors=[a, m])
    assert not twice(files, meta, "relate", vars=[a, "Score"])


def shop(files, word, rows=5):
    return files.adopt("shop", pd.DataFrame({"Department": [f"D{i}" for i in range(rows)], **{f"{word} {k}": RNG.normal(400, 60, rows).round() for k in range(1, 13)}}), {}, {"kind": "upload"})


@pytest.mark.parametrize("word", ["Wk", "Week"])
def test_a_trend_across_numbered_weeks_gets_a_row_for_each(files, word):
    meta = shop(files, word)
    chosen = [v["name"] for v in meta["variables"][1:]]
    one = chooser.cautions(files, meta, "series", {"series": chosen})[0]
    assert one["kind"] == "over_time" and one["fix"]["index_name"] == "Week"
    did = transforms.apply(files, meta["id"], one["fix"]["op"], {k: v for k, v in one["fix"].items() if k != "op"})
    new = files.read_meta(did["new_file"]["id"] if isinstance(did["new_file"], dict) else did["new_file"])
    d = files.read_frame(new)
    assert len(d) == 60 and sorted(d["Week"].unique()) == list(range(1, 13))
    assert not [c for c in chooser.cautions(files, shop(files, word, 40), "repeated", {"measures": chosen}) if c["kind"] == "over_time"]            # people asked each week are laid out rightly


def test_an_accent_is_not_a_letter_lost(files):
    meta = files.adopt("uses", pd.DataFrame({"Uses": ["Swimming, Café", "Gym", "Café, Gym, Classes", "Swimming, Gym", "Classes", "Café"] * 10}), {}, {"kind": "upload"})
    transforms.apply(files, meta["id"], "split_answers", {"vars": ["Uses"]})
    assert "Uses_Cafe" in [v["name"] for v in files.read_meta(meta["id"])["variables"]]
