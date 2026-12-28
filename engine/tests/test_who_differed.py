"""Which groups differed, told in as few clauses as will do, and a score called by its name."""
from tally_engine import transforms
from tally_engine import chooser
from tally_engine.procedures import cut_apart, run
from tally_engine.procedures.compare import who_differed

import numpy as np
import pandas as pd

NAMES = ["Customer Services", "Digital", "Finance", "Operations", "People"]


def pairs(*of):
    return [{"i": i, "j": j, "p": 0.001 * (k + 1)} for k, (i, j) in enumerate(of)]


def test_one_group_against_the_rest_is_one_clause():
    assert who_differed(NAMES, pairs((0, 3), (0, 4), (0, 2), (0, 1))) == "“Customer Services” differed from each of the others."
    assert who_differed(NAMES, pairs((0, 3), (0, 1), (0, 2))) == "“Customer Services” differed from “Digital”, “Finance” and “Operations”."
    assert who_differed(NAMES, pairs((1, 3))) == "“Digital” differed from “Operations”."


def test_several_clauses_and_all_of_them():
    assert who_differed(NAMES, pairs((0, 1), (0, 2), (3, 4))) == "“Customer Services” differed from “Digital” and “Finance”; and “Operations” from “People”."
    assert who_differed(NAMES[:3], pairs((0, 1), (0, 2), (1, 2))) == "Every group differed from each of the others."
    six = [str(n) for n in range(8)]
    assert who_differed(six, pairs((0, 1), (2, 3), (4, 5), (6, 7))) == "“0” differed from “1”; “2” from “3”; “4” from “5”; and 1 more pair differed."


def test_a_score_is_called_by_its_name(files):
    rng = np.random.default_rng(4)
    df = pd.DataFrame({f"q{i}": rng.integers(1, 6, 200) for i in range(1, 5)} | {"team": rng.choice(["A", "B", "C"], 200)})
    meta = files.adopt("staff", df, {}, {"kind": "upload"})
    meta = transforms.apply(files, meta["id"], "scale", {"vars": ["q1", "q2", "q3", "q4"], "into": "engagement", "score": "mean"})["meta"]
    result = run("anova_oneway", {"slots": {"vars": ["engagement"], "by": ["team"]}, "options": {}}, files, meta)
    tables = [b for b in result["blocks"] if b["type"] == "table"]
    assert tables[0]["title"] == "engagement by team"
    assert "engagement is the mean of 4 questions." in tables[0]["footnotes"]
    assert not any("mean of 4 questions" in b.get("text", "") for b in result["blocks"])


def test_a_long_question_keeps_what_it_asks():
    stay = "Q9. On a scale of 0 to 10, how likely are you to be here in a year?"
    assert cut_apart(stay, [], 60) == "Q9. How likely are you to be here in a year?"
    assert cut_apart(stay, [], 90) == stay
    assert cut_apart("On a scale from 1 to 5, where 1 is poor, and 5 is excellent, how was the food at lunch?", []) == "How was the food at lunch?"
    assert cut_apart("To what extent do you agree or disagree that the office is clean and tidy?", []) == "The office is clean and tidy?"
    now, then = "On a scale of 1 to 5, how was the food at lunch today?", "On a scale of 1 to 10, how was the food at lunch today?"
    assert cut_apart(now, [then], 45) != cut_apart(then, [now], 45)


def test_a_rating_out_of_ten_is_told_with_a_line(files):
    rng = np.random.default_rng(5)
    x = rng.normal(0, 1, 300)
    df = pd.DataFrame({"x": x, "stay": np.clip(np.round(5.5 + 2 * x + rng.normal(0, 1.5, 300)), 1, 10), "mood": np.clip(np.round(3 + x + rng.normal(0, 1, 300)), 1, 5)})
    meta = files.adopt("staff", df, {"stay": {"measure": "ordinal"}, "mood": {"measure": "ordinal"}}, {"kind": "upload"})
    said = lambda y: [s["procedure"] for s in chooser.suggest_tried(files, meta, "predict", {"outcome": [y], "predictors": ["x"]})]
    assert said("stay")[0] == "regression_linear" and "regression_ordinal" in said("stay")
    assert said("mood")[0] == "regression_ordinal"
