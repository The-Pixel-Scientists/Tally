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


def test_most_cases_lost_to_gaps_here_and_there_is_said(files):
    """Each of the five is answered by six in ten, and all of them by one in twelve."""
    rng = np.random.default_rng(3)
    f = pd.DataFrame(rng.normal(50, 10, (600, 5)).round(1), columns=["y", "a", "b", "c", "d"])
    study = Study(files, f.mask(rng.random(f.shape) < 0.4))
    out = study.run("regression_linear", dependent=["y"], covariates=["a", "b", "c", "d"])
    said = next(n for n in out.notices() if n.startswith("Only "))
    n = len(study.frame.dropna()) if hasattr(study, "frame") else None
    assert "cases have an answer to all 5 of the variables here, so the rest are left out." in said and (n is None or f"Only {n} of" in said)


def test_the_variable_most_to_blame_is_named(files):
    rng = np.random.default_rng(3)
    f = pd.DataFrame(rng.normal(50, 10, (600, 4)).round(1), columns=["y", "a", "b", "second_visit"])
    f.loc[f.index % 5 > 0, "second_visit"] = np.nan
    study = Study(files, f)
    out = study.run("regression_linear", dependent=["y"], covariates=["a", "b", "second_visit"])
    assert "Only 120 of 600 cases have an answer to all 4 of the variables here, so the rest are left out. Without second_visit, 600 could be used." in out.notices()
    assert not any(n.startswith("Only ") for n in study.run("regression_linear", dependent=["y"], covariates=["a", "b"]).notices())
    assert not any(n.startswith("Only ") for n in study.run("correlations", vars=["y", "a", "b", "second_visit"]).notices())       # each pair by itself


def test_a_weighted_mean_says_how_many_cases_it_rests_on(files):
    rng = np.random.default_rng(3)
    f = pd.DataFrame({"score": rng.normal(50, 10, 80).round(1), "after": rng.normal(53, 10, 80).round(1), "wt": rng.uniform(0.5, 2, 80).round(2)})
    study = Study(files, f, weight="wt")
    one, two = study.run("ttest_one", {"value": 50}, vars=["score"]), study.run("ttest_paired", first=["score"], second=["after"])
    assert "; 80 cases were used." in str(one.tables()[0]) and "t(79) = " in one.sentences()[0] and "t(79) = " in two.sentences()[0]
