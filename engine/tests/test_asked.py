# SPDX-License-Identifier: Apache-2.0
"""A gap that is there because the question was only put to some people."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import gaps
from tally_engine.asked import only_where
from tally_engine.procedures import missing

R = np.random.default_rng(8)


@pytest.fixture
def stroke(files) -> Study:
    n = 120
    treated = np.array(["Yes", "No", "No"] * 40)
    return Study(files, pd.DataFrame({"Treated": treated, "Site": ["A", "B"] * 60, "Minutes": np.where(treated == "Yes", R.normal(50, 9, n).round(), np.nan), "Age": R.normal(70, 9, n).round(),
                                      "Score": np.where(R.random(n) < 0.3, np.nan, R.normal(20, 4, n).round(1))}))


def test_filling_in_what_did_not_apply_is_warned_of(stroke):
    told = [n for n in stroke.run("multiple_imputation", {"m": 3}, vars=["Minutes", "Age", "Score"]).notices() if "given only where" in n]
    assert len(told) == 1 and told[0].startswith("Minutes is given only where Treated is Yes. For the other 80 cases nothing went missing")
    assert not any("given only" in n for n in stroke.run("multiple_imputation", {"m": 3}, vars=["Age", "Score"]).notices())


def test_the_look_at_what_is_missing_says_which_gaps_are_none(stroke):
    told = [p for p in stroke.run("missing_analysis", vars=["Minutes", "Age", "Score"]).notices() if "given only where" in p]
    assert told == ["Minutes is given only where Treated is Yes, so for the other 80 cases nothing went missing: it did not apply."]


def test_a_model_of_few_of_the_cases_says_whom_it_is_of(stroke):
    out = stroke.run("regression_linear", dependent=["Score"], covariates=["Minutes", "Age"])
    assert any("Minutes is given only where Treated is Yes, so this is about those cases." in n for n in out.notices())


def test_what_decides_may_be_two_answers_or_a_code_and_never_chance():
    kind = np.array([1.0, 2.0, 3.0, 4.0] * 20)
    df = pd.DataFrame({"Kind": kind, "Dose": np.where(kind < 3, 5.0, np.nan), "Some": np.where(np.arange(80) % 3 == 0, 1.0, np.nan), "Few": np.where(np.arange(80) == 4, 1.0, np.nan)})
    variables = {n: {"name": n, "type": "number", "stats": {"distinct": int(df[n].nunique())}, **({"values": {"1": "Tablet", "2": "Liquid"}} if n == "Kind" else {})} for n in df}
    found = only_where(lambda names: df[names], variables, ["Dose", "Some", "Few"])
    assert list(found) == ["Dose"] and str(found["Dose"]) == "Kind is Tablet or Liquid" and found["Dose"].spared == 40


def test_means_and_covariances_with_gaps_are_the_likeliest_ones():
    p = 5
    X = R.normal(size=(900, p)) @ (R.normal(size=(p, p)) + np.eye(p)).T * [0.001, 1, 50, 3000, 7] + [5, 0, -80, 1e5, 2]
    X[R.random(X.shape) < 0.35] = np.nan
    X = X[~np.isnan(X).all(axis=1)]
    mu, sigma = missing.em_mvn(X)
    mean, S, _ = gaps.Answers(X / np.nanstd(X, axis=0)).free()          # by another way
    sd = np.nanstd(X, axis=0)
    assert np.allclose(mu / sd, mean, atol=1e-7) and np.allclose(sigma / np.outer(sd, sd), S, atol=1e-7)


def test_a_test_that_would_take_many_minutes_is_left_out_and_says_so(stroke, monkeypatch):
    monkeypatch.setattr(missing, "MOST_WORK", 30)
    out = stroke.run("missing_analysis", vars=["Minutes", "Age", "Score"])
    assert any(n.startswith("Little's test is left out. The gaps in these 3 variables fall in 4 different patterns") for n in out.notices()) and "Little's MCAR test" not in str(out.blocks if hasattr(out, "blocks") else "")
