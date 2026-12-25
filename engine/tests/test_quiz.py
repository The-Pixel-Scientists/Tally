"""A quiz whose answer key is a row of the file: found, marked and taken out."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, transforms
from tally_engine.datasets import Problem

KEY = {"Q1": "B", "Q2": "D", "Q3": "C", "Q4": "A"}


def quiz(rows=40, key="KEY", at=0, seed=3):
    rng = np.random.default_rng(seed)
    able = rng.normal(size=rows)
    given = {q: [right if a + rng.normal() > -0.4 else "ABCD".replace(right, "")[rng.integers(3)] for a in able] for q, right in KEY.items()}
    df = pd.DataFrame({"Student": [f"S{i}" for i in range(rows)], "Class": ["7A", "7B"] * (rows // 2), **given})
    right = pd.DataFrame([{"Student": key, "Class": None, **KEY}])
    return pd.concat([df.iloc[:at], right, df.iloc[at:]], ignore_index=True)


def finding(s, df):
    return next((f for f in quality.check(s.meta, df)["findings"] if f["id"] == "answer_key"), None)


@pytest.mark.parametrize("key,at", [("KEY", 0), ("Answer key", 40), ("Correct answers", 1)])
def test_the_key_is_found_and_the_answers_marked_by_it(study, key, at):
    df = quiz(key=key, at=at)
    df.loc[5, "Q2"] = None
    s = study(df)
    found = finding(s, df)
    assert found["fix"]["op"] == "mark_answers" and f"Row {at + 1}" in str(found)
    said = transforms.apply(s.files, s.meta["id"], "mark_answers", {})
    out = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    people = df.drop(index=at).reset_index(drop=True)
    assert len(out) == 40 and key not in set(out["Student"])
    for q, right in KEY.items():
        assert out[f"{q}_right"].tolist() == (people[q] == right).astype(float).tolist()
        assert out[q].fillna("").tolist() == people[q].fillna("").tolist(), "what was answered is kept"
    assert out["Number_right"].tolist() == sum((people[q] == r).astype(float) for q, r in KEY.items()).tolist()
    assert "1 answer left blank is marked wrong" in str(said)
    assert not any(f["id"] == "answer_key" for f in quality.check(s.files.read_meta(s.meta["id"]), out)["findings"])


def test_a_question_everybody_got_right_or_wrong_counts_too(study):
    df = quiz()
    df["Q5"], df["Q6"], df["Term"] = "A", ["D", *["A", "B"] * 20], ["Spring", *["Autumn"] * 40]
    s = study(df)
    assert "Mark the 6 questions" in str(finding(s, df))
    transforms.apply(s.files, s.meta["id"], "mark_answers", {})
    out = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    assert (out["Q5_right"] == 1).all() and (out["Q6_right"] == 0).all() and "Term_right" not in out
    assert out["Number_right"].tolist() == sum(out[f"Q{i}_right"] for i in range(1, 7)).tolist()


def test_marks_come_as_one_question_so_each_has_its_share_right(study):
    s = study(quiz())
    transforms.apply(s.files, s.meta["id"], "mark_answers", {})
    meta = s.files.read_meta(s.meta["id"])
    first = chooser.fitting(meta, "describe", {"vars": [f"{q}_right" for q in KEY]})[0]
    assert first["procedure"] == "multiple_response" and first["options"]["counted"] == "1"


def test_what_is_no_quiz_is_left_alone(study):
    df = quiz(key="S99")                     # nobody says it is the key
    assert not finding(study(df), df)
    with pytest.raises(Problem, match="right answers"):
        s = study(df)
        transforms.apply(s.files, s.meta["id"], "mark_answers", {})
    keys = pd.DataFrame({"Item": ["Key", *[f"Tool {i}" for i in range(20)]], "Colour": ["Red", "Blue", "Green"] * 7, "Price": np.arange(21.0)})
    assert not finding(study(keys), keys), "a list of things, one of them a key"


def test_a_question_good_candidates_get_wrong_has_its_key_checked(study):
    rng = np.random.default_rng(1)
    able = rng.normal(size=300)
    df = pd.DataFrame({f"q{i}": ((able if i else -able) + rng.normal(size=300) > 0).astype(float) for i in range(5)})
    out = study(df, known={n: {"values": {"0": "Wrong", "1": "Right"}} for n in df})
    said = str(out.run("reliability", items=list(df)).result["blocks"])
    assert "answer key" in said and "worded the other way" not in said
