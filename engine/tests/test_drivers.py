"""Key drivers (procedures/drivers.py, #382): R squared shared out among
overlapping predictors, held to R (reference/make_drivers_reference.R)."""

import itertools
import json
import math

import numpy as np
import pandas as pd
import pytest
from conftest import HERE, data
from test_compare import KNOWN, close
from test_design import DESIGN

from tally_engine.datasets import Problem
from tally_engine.procedures.describe import logit_ci
from tally_engine.procedures.drivers import every_model, shares

R = json.loads((HERE / "reference" / "drivers_reference.json").read_text())
LABELS = {"age": "age", "score2": "score2", "score3": "score3", "regionf": "Region"}


def table(out):
    return {r["predictor"]: r for r in out.table("What explains")["rows"]}


def matches_r(out, r):
    rows = table(out)
    close(rows["All of them"]["part"], r["r2"])
    for name, part, share, se in zip(R["predictors"], r["part"], r["share"], r["se"]):
        row = rows[LABELS[name]]
        close(row["part"], part)
        close(row["share"], 100 * share)
        # the interval, put back on the logit scale it was made on: twice t times the standard error
        lo, hi = (math.log(x / (100 - x)) for x in (row["lo"], row["hi"]))
        assert (hi - lo) / (2 * 1.975) * share * (1 - share) == pytest.approx(se, rel=0.03)


def test_the_parts_are_r_s(study):
    out = study(data("study"), known=KNOWN).run("key_drivers", dependent=["score1"], covariates=["age", "score2", "score3"], factors=["region"])
    matches_r(out, R["plain"])
    rows = table(out)
    d = data("study")[["score1", "age", "score2", "score3", "region"]].dropna()
    close(rows["score2"]["alone"], np.corrcoef(d.score1, d.score2)[0, 1] ** 2)
    close(rows["score2"]["r"], np.corrcoef(d.score1, d.score2)[0, 1])
    assert rows["Region"]["r"] is None
    said = " ".join(out.sentences())
    assert "Together the 4 predictors explained 74.1% of the variation in score1. “score2” went furthest, with 59.3% of that" in said
    assert "not what would change it" in " ".join(out.notices())


def test_a_weight_and_a_design_are_followed(study):
    slots = {"dependent": ["score1"], "covariates": ["age", "score2", "score3"], "factors": ["region"]}
    matches_r(study(data("study"), known=KNOWN, weight="wt").run("key_drivers", **slots), R["weighted"])
    matches_r(study(data("study"), known=KNOWN, weight="wt", design=DESIGN).run("key_drivers", **slots), R["design"])


def test_what_the_last_one_adds_is_what_linear_regression_loses(study):
    d = data("study")
    s = study(d, known=KNOWN)
    rows = table(s.run("key_drivers", dependent=["score1"], covariates=["age", "score2", "score3"]))
    d = d[["score1", "age", "score2", "score3"]].dropna()

    def r2(names):
        X = np.column_stack([np.ones(len(d)), d[names]])
        return 1 - np.linalg.lstsq(X, d.score1, rcond=None)[1][0] / ((d.score1 - d.score1.mean()) ** 2).sum()
    for n in ("age", "score2", "score3"):
        close(rows[n]["last"], r2(["age", "score2", "score3"]) - r2([m for m in ("age", "score2", "score3") if m != n]))


def test_every_set_of_predictors_is_the_regression_on_it():
    rng = np.random.default_rng(2)
    Z = rng.normal(size=(80, 7)) @ rng.normal(size=(7, 7))
    S, groups = np.cov(Z, rowvar=False), [[2, 3], [0], [1], [4, 5]]
    left, C = every_model(S, groups)
    for m in range(16):
        cols = [c for j, g in enumerate(groups) if m >> j & 1 for c in g]
        b = np.linalg.solve(S[np.ix_(cols, cols)], S[cols, 6]) if cols else []
        want = np.zeros(7)
        want[6], want[cols] = 1.0, -np.asarray(b)
        assert C[m] == pytest.approx(want)
        assert left[m] == pytest.approx(want @ S @ want)
    got = shares(S, groups)
    assert got["each"].sum() == pytest.approx(got["r2"])
    assert [(G * S).sum() / S[6, 6] for G in got["G"]] == pytest.approx(list(got["each"]))
    # the average over every order, one order at a time
    r2 = 1 - left / S[6, 6]
    each = np.zeros(4)
    for order in itertools.permutations(range(4)):
        m = 0
        for j in order:
            each[j] += (r2[m | 1 << j] - r2[m]) / 24
            m |= 1 << j
    assert got["each"] == pytest.approx(each)


def test_two_that_say_the_same_share_alike_and_are_not_put_in_order(study):
    rng = np.random.default_rng(5)
    both = rng.normal(size=300)
    d = pd.DataFrame({"a": both + rng.normal(0, 0.3, 300), "b": both + rng.normal(0, 0.3, 300), "c": rng.normal(size=300)})
    d["y"] = both + rng.normal(size=300)
    out = study(d).run("key_drivers", dependent=["y"], covariates=["a", "b", "c"])
    rows = table(out)
    assert abs(rows["a"]["share"] - rows["b"]["share"]) < 12 and rows["c"]["share"] < 3
    assert "too close to say which comes first" in " ".join(out.sentences())


def test_it_says_when_there_is_nothing_to_share_out(study):
    rng = np.random.default_rng(3)
    d = pd.DataFrame(rng.normal(size=(200, 4)), columns=list("abcy"))
    assert "next to nothing" in " ".join(study(d).run("key_drivers", dependent=["y"], covariates=["a", "b", "c"]).notices())


def test_too_few_cases_for_the_predictors_are_no_finding(study):
    """As many columns as cases less one explain anything at all, noise included."""
    rng = np.random.default_rng(1)
    d = pd.DataFrame(rng.normal(size=(24, 11)), columns=["y", *"abcdefghij"])
    with pytest.raises(Problem, match="more things in the model than cases"):
        study(d[:11]).run("key_drivers", dependent=["y"], covariates=list("abcdefghij"))
    said = " ".join(study(d).run("key_drivers", dependent=["y"], covariates=list("abcdefghij")).notices())
    assert "24 cases are few for so many predictors: on answers given at random they would explain about 43% between them" in said and "next to nothing" not in said


def test_a_share_of_next_to_nothing_still_has_an_interval():
    assert logit_ci(1e-9, 1e-3, 100) == pytest.approx((0.0, 1.0)) and logit_ci(1 - 1e-9, 1e-3, 100) == pytest.approx((0.0, 1.0))


def test_it_refuses_what_it_cannot_do_in_words(study):
    d = data("study")
    s = study(d, known=KNOWN)
    for slots, words in (({"covariates": ["age"]}, "at least two"), ({"covariates": ["age", "score1"]}, "both the outcome and a predictor"), ({"covariates": ["age", "gender"], "factors": ["gender"]}, "both predictor boxes")):
        with pytest.raises(Problem, match=words):
            s.run("key_drivers", dependent=["score1"], **slots)
    rng = np.random.default_rng(1)
    many = pd.DataFrame(rng.normal(size=(100, 17)), columns=[f"v{i}" for i in range(17)])
    with pytest.raises(Problem, match="up to 15 predictors"):
        study(many.assign(g=1.0 * (many.v1 > 0))).run("key_drivers", dependent=["v0"], covariates=[f"v{i}" for i in range(1, 16)], factors=["g"])
