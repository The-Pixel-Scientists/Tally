"""What is said of a dozen cases: that nothing was shown, and not that nothing is there."""
import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine.procedures import a_question


@pytest.fixture
def dozen(files):
    rng = np.random.default_rng(8)
    f = pd.DataFrame({"way": ["Bus", "Car", "Walk", "Bus", "Car", "Walk", "Bus", "Bus", "Car", "Walk", "Bus", "Car"], "score": [51.0, 62, 47, 58, 66, 49, 71, 55, 53, 60, 57, 64],
                      "passed": [0.0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 0, 1], "age": rng.integers(20, 70, 12).astype(float), "sex": ["F", "M"] * 6})
    return Study(files, f, passed="nominal", way="nominal", sex="nominal", age="scale", score="scale")


def test_an_even_split_is_not_claimed(dozen):
    said = dozen.run("chisquare_gof", vars=["way"])
    assert "showed no significant departure from occurring equally often, χ²(2, N = 12)" in said.sentences()[0]
    assert said.charts()[0]["headline"] == "No clear sign that the answers to way are not equally common"


def test_a_score_that_may_be_no_better_than_chance_is_not_called_good(dozen):
    said = dozen.run("roc", state=["passed"], tests=["score"])
    assert "was not shown to pick out “1” any better than chance would, AUC = 0.7" in said.sentences()[0]
    assert "accuracy" not in said.sentences()[0] + said.charts()[0]["headline"]
    assert any("lead over tossing a coin could" in p for p in said.plain())


def test_none_of_them_is_said_in_words(dozen):
    said = dozen.run("summary_table", by=["sex"], vars=["age", "way"])
    assert "did not differ significantly on any of the 2 compared." in said.sentences()[0]


@pytest.mark.parametrize("label, asked", [("The staff listened carefully to what I had to say", True), ("Overall the service met my expectations", True), ("Generally my manager listens to me", True),
                                          ("The share allocated to housing", False), ("The number completed", False), ("Overall satisfaction", False), ("The percentage treated within four hours", False)])
def test_a_statement_is_told_from_a_name(label, asked):
    assert a_question(label) is asked
