# SPDX-License-Identifier: Apache-2.0
"""Predicted values and residuals saved from the regressions (#404), against R."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import data

REF = json.loads((Path(__file__).parent / "reference" / "predicted_reference.json").read_text(encoding="utf-8"))
AGE_GENDER = {"covariates": ["age"], "factors": ["gender"]}


@pytest.mark.parametrize("which, proc, options, slots, weight, close", [
    ("linear", "regression_linear", {}, {"dependent": ["score1"], **AGE_GENDER}, None, 1e-9),
    ("weighted", "regression_linear", {}, {"dependent": ["score1"], **AGE_GENDER}, "wt", 1e-9),
    ("fixed", "regression_linear", {}, {"dependent": ["score1"], **AGE_GENDER, "fixed": ["clinic"]}, None, 1e-9),
    ("logistic", "regression_logistic", {}, {"dependent": ["satisfied"], "covariates": ["age"], "factors": ["region"]}, None, 1e-8),
    ("poisson", "glm", {"family": "poisson"}, {"dependent": ["visits"], **AGE_GENDER}, None, 1e-8),
    ("rate", "glm", {"family": "poisson"}, {"dependent": ["visits"], "factors": ["gender"], "exposure": ["age"]}, None, 1e-8),
    ("negbin", "glm", {"family": "negbin"}, {"dependent": ["visits"], **AGE_GENDER}, None, 1e-5),
    ("mixed", "mixed", {}, {"dependent": ["score1"], **AGE_GENDER, "cluster": ["clinic"]}, None, 1e-5),
    ("mixed_slope", "mixed", {}, {"dependent": ["score2"], "covariates": ["age"], "cluster": ["clinic"], "slope": ["age"]}, None, 1e-4),
])
def test_they_are_what_r_gives(study, which, proc, options, slots, weight, close):
    s = study(data("study"), weight=weight)
    want = dict(REF[which])
    out = s.run_keeping(proc, {"save": True, **options}, **slots)
    df = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    n, rows = want.pop("n"), want.pop("row")
    assert list(df.columns[-len(want):]) == list(want)
    for name, values in want.items():
        assert df[name].notna().sum() == n
        got = df[name].iloc[rows].to_numpy()
        assert got == pytest.approx(values, rel=close, abs=close * max(np.abs(values)))
    assert "Saved to the file as " + ", ".join(want) in json.dumps(out.result, ensure_ascii=False)


def test_cases_left_out_are_missing_and_counted(study):
    df = pd.DataFrame({"y": [3.0, 4, 6, 5, 8, 7, 9, 10], "x": [1.0, 2, 3, None, 5, 6, 7, 8], "on": [1.0] * 6 + [0, 0]})
    s = study(df, known={"y": {"label": "Income"}}, filter={"expr": "on = 1"})
    out = s.run_keeping("regression_linear", {"save": True}, dependent=["y"], covariates=["x"])
    meta = s.files.read_meta(s.meta["id"])
    got = s.files.read_frame(meta)
    assert got["Predicted"].isna().tolist() == [False, False, False, True, False, False, True, True]
    assert (got["Predicted"] + got["Residual"]).dropna().tolist() == pytest.approx([3, 4, 6, 8, 7])
    assert "3 of the file's 8 cases were not in the analysis and are missing there." in json.dumps(out.result, ensure_ascii=False)
    labels = {v["name"]: v["label"] for v in meta["variables"]}
    assert (labels["Predicted"], labels["Residual"]) == ("Predicted Income", "Residual: Income, less what was predicted")
    s.meta = meta                                   # once more, beside the first
    s.run_keeping("regression_linear", {"save": True}, dependent=["y"], covariates=["x"])
    assert len(s.files.read_meta(s.meta["id"])["variables"]) == 11


def test_only_what_the_model_has_is_saved(study):
    s = study(data("study"), weight="wt")
    s.run_keeping("regression_linear", {"save": True}, dependent=["score1"], covariates=["age"])
    assert [v["name"] for v in s.files.read_meta(s.meta["id"])["variables"]][-2:] == ["Predicted", "Residual"]
    s = study(data("study"))
    s.run_keeping("regression_logistic", {"save": True}, dependent=["satisfied"], covariates=["age"])
    got = s.files.read_meta(s.meta["id"])["variables"][-2]
    assert got["label"].startswith("Predicted chance that ") and 0 < got["stats"]["min"] < got["stats"]["max"] < 1
