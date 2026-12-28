"""Right or wrong in many trials by a few people: a percentage for each of them, and not a row for each trial."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, transforms

RNG = np.random.default_rng(3)


def trials(files, right="correct", wrong="error", people=20, goes=8, **more):
    rows = [(p, c, right if RNG.random() < share else wrong) for p in range(1, people + 1) for c, share in (("easy", .95), ("hard", .7)) for _ in range(goes)]
    return files.adopt("trials", pd.DataFrame(rows, columns=["participant", "condition", "accuracy"]), {}, {"kind": "upload"})


@pytest.mark.parametrize("right, wrong, called", [("correct", "error", "correct"), ("Yes", "No", "Yes"), (1.0, 0.0, "1")])
def test_each_has_a_percentage(files, right, wrong, called):
    meta = trials(files, right, wrong)
    one = next(c for c in chooser.cautions(files, meta, "groups", {"outcome": ["accuracy"], "groups": ["condition"]}) if c["kind"] == "several_each")
    assert "320 rows come from only 20" in one["text"] and f"percentage of “{called}”" in one["text"]
    made = transforms.apply(files, meta["id"], "aggregate", {k: v for k, v in one["fix"].items() if k != "op"})
    new = files.read_meta(made["new_file"]["id"])
    df = files.read_frame(new)
    held = files.read_frame(meta)
    assert next(v["label"] for v in new["variables"] if v["name"] == one["fills"]["outcome"][0]) == {"correct": "% correct"}.get(called, f"accuracy: % {called}")
    assert len(df) == 40 and one["fills"]["outcome"][0] in df
    first = held[(held["participant"] == 1) & (held["condition"] == "easy")]["accuracy"].eq(right).mean() * 100
    assert df[one["fills"]["outcome"][0]].iloc[0] == pytest.approx(first)
    again = chooser.cautions(files, new, "groups", one["fills"])
    assert any(c["kind"] == "same_people" for c in again)              # and then each with themselves


def test_three_answers_are_warned_of_and_no_more(files):
    f = pd.DataFrame({"participant": np.repeat(np.arange(1, 21), 12), "condition": ["easy", "hard"] * 120, "answer": RNG.choice(["left", "right side", "neither"], 240)})
    meta = files.adopt("three", f, {}, {"kind": "upload"})
    one = next(c for c in chooser.cautions(files, meta, "groups", {"outcome": ["answer"], "groups": ["condition"]}) if c["kind"] == "several_each")
    assert "fix" not in one and "only 20" in one["text"]


def test_the_answer_is_found_as_it_was_typed(files):
    f = pd.DataFrame({"g": ["a", "a", "b", "b"], "x": ["Yes", "No", "Yes", "Yes "], "n": [1.0, 2.0, 2.0, None]})
    meta = files.adopt("s", f, {"n": {"values": {"1": "Agree", "2": "Disagree", "3": "Neither"}}}, {"kind": "upload"})
    df = files.read_frame(meta)

    def share(var, said):
        made = transforms.aggregate(meta, df, {"by": ["g"], "measures": [{"var": var, "fn": "share", "is": said}]})["new_file"]
        return made["df"].iloc[:, -1].tolist(), list(made["known"].values())[-1]["label"]

    assert share("n", "agree") == share("n", "1") == share("n", 1.0) == ([50.0, 0.0], "n: % Agree")
    assert share("n", "3") == share("n", "neither ") == ([0.0, 0.0], "n: % Neither")
    assert share("x", "yes")[0][0] == 50.0
    with pytest.raises(Exception, match="No case has the answer “Maybe” to x. Its answers are"):
        share("x", "Maybe")
    with pytest.raises(Exception, match="Say which answer to x"):
        share("x", " ")


def test_a_share_with_a_weight_and_with_gaps(files):
    f = pd.DataFrame({"g": ["a", "a", "a", "b", "b"], "x": ["y", "n", None, "y", "y"], "w": [3.0, 1.0, 9.0, 1.0, 1.0]})
    meta = files.adopt("s", f, {}, {"kind": "upload"})
    o = {"by": ["g"], "measures": [{"var": "x", "fn": "share", "is": "y"}]}
    plain = transforms.aggregate(meta, files.read_frame(meta), o)["new_file"]
    assert plain["df"]["x_y_pct"].tolist() == [50.0, 100.0] and plain["known"]["x_y_pct"]["label"] == "x: % y"
    transforms.apply(files, meta["id"], "weight", {"var": "w", "kind": "survey"})
    meta = files.read_meta(meta["id"])
    assert transforms.aggregate(meta, files.read_frame(meta), o)["new_file"]["df"]["x_y_pct"].tolist() == [75.0, 100.0]
