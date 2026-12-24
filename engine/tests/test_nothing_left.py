"""Files with nothing in them for an analysis to use: it says so in words,
and never stops with an error of its own (found by giving every analysis
random slots of an awkward file)."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study

from tally_engine import fresh
from tally_engine.datasets import Problem
from tally_engine.factors import possible

NOBODY = "No case has a value for all of these"


@pytest.mark.parametrize("analysis, slots", [
    ("cochran_q", {"measures": ["a", "b", "c"]}),
    ("mcnemar", {"first": ["a"], "second": ["c"]}),
    ("kaplan_meier", {"time": ["x"], "event": ["a"], "by": ["c"]}),
    ("cox", {"time": ["x"], "event": ["a"], "factors": ["c"]}),
    ("moderation", {"x": ["x"], "w": ["a"], "y": ["c"]}),
    ("gee", {"dependent": ["c"], "covariates": ["x"], "cluster": ["b"]}),
    ("glm", {"dependent": ["c"], "covariates": ["x"]}),
])
def test_nobody_has_an_answer_to_them_all(files, analysis, slots):
    d = pd.DataFrame({"a": [0, 1] * 10, "b": [1, 1, 0, 0] * 5, "c": np.nan, "x": np.arange(20) + 1.0})
    with pytest.raises(Problem, match=NOBODY):
        Study(files, d).run(analysis, **slots)


def test_a_tree_of_categories_with_few_cases_each(files):
    x = np.arange(24.0)
    with pytest.raises(Problem, match="a y of its own"):
        Study(files, pd.DataFrame({"x": x[:12], "y": x[:12]})).run("tree", {"kind": "class"}, dependent=["y"], covariates=["x"])
    out = Study(files, pd.DataFrame({"x": x, "y": x // 3})).run("tree", {"kind": "class", "leaf": 1}, dependent=["y"], covariates=["x"])
    assert "3-fold" in out.table("Accuracy")["rows"][1]["what"]


def test_something_that_varies_by_less_than_nothing_has_no_standardised_value():
    possible(np.array([1.0, 2.0]), np.array([0.5]))
    with pytest.raises(Problem, match="a variance below nought, which cannot be"):
        possible(np.array([1.0, 2.0]), np.array([0.5, -0.1]))


def test_what_needs_no_file_says_nothing_of_the_one_that_is_open(files):
    """A sample size is worked out from what was typed: the open file is not its source, and a filter does not date it."""
    s = Study(files, pd.DataFrame({"x": [1.0, 2, 3]}), filter={"expr": "x > 1"}, split=["x"])
    out = s.run("power")
    assert out.charts() and all("source" not in (c.get("footer") or {}) and "subtitle" not in c for c in out.charts())
    result = {**out.result, "id": "r1"}
    files.write_meta({**files.read_meta(s.meta["id"]), "filter": None})
    assert fresh.out_of_date(files, files.read_meta(s.meta["id"]), [result]) == {}
