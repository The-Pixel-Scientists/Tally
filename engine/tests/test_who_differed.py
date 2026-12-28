"""Which groups differed, told in as few clauses as will do, and a score called by its name."""
from tally_engine import transforms
from tally_engine.procedures import run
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
