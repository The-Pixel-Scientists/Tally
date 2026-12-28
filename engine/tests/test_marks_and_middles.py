"""The marks of three judges are measured, and an average that a few high
values pull up has the middle one said beside it."""
import numpy as np
import pandas as pd

from tally_engine import chooser
from tally_engine.procedures import run

RNG = np.random.default_rng(80)


def said(out):
    return " ".join(str(b.get("text")) for b in out["blocks"] if b["type"] == "sentence")


def judged(judges, top=10):
    good = RNG.normal(0.6 * top, 0.15 * top, 60)
    return pd.DataFrame({f"Judge_{c}": np.clip(np.round(good + RNG.normal(0, 0.1 * top, 60)), 0, top) for c in "ABC"[:judges]})


def test_marks_out_of_ten_are_measured(files):
    d = judged(3)
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    assert "how far apart" in str(chooser.suggest_tried(files, meta, "agree", {"raters": list(d.columns)})[0])
    ask = lambda **o: said(run("agreement", {"slots": {"raters": list(d.columns)}, "options": o}, files, meta))
    assert "intraclass correlation" in ask() and "Fleiss' kappa" in ask(kind="categories")


def test_a_few_answers_and_two_judges_are_still_told_by_how_often_they_agree(files):
    for d in (judged(3, top=4), judged(2)):
        meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
        assert "kappa" in said(run("agreement", {"slots": {"raters": list(d.columns)}, "options": {}}, files, meta))


def test_the_middle_one_is_said_where_the_average_is_nobodys(files):
    d = pd.DataFrame({"Income": np.round(np.exp(RNG.normal(3, 1.1, 300)), 2), "Height": RNG.normal(170, 9, 300).round(1), "Left": np.round(100 - np.exp(RNG.normal(1, 1, 300)), 2)})
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    plain = {n: said(run("descriptives", {"slots": {"vars": [n]}, "options": {}}, files, meta)) for n in d}
    assert "or less, as a few high values pull the average up" in plain["Income"] and "or more, as a few low values pull the average down" in plain["Left"]
    assert "pull the average" not in plain["Height"]
    middle = float(plain["Income"].split("Half the cases were ")[1].split(" ")[0])
    assert abs((d["Income"] <= middle).mean() - 0.5) < 0.01
