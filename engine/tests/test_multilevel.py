# SPDX-License-Identifier: Apache-2.0
"""Mixed models of a yes-or-no answer and of counts, against R's lme4 and
glmmTMB and, where an effect varies, a likelihood written out in R."""

import contextlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data, run_shown
from tally_engine import multilevel
from tally_engine.datasets import Problem

REF = json.loads((Path(__file__).parent / "reference" / "clustered_reference.json").read_text(encoding="utf-8"))
OUTCOME = {"logit": "passed", "poisson": "absences", "negbin": "late"}
MODEL = {"covariates": ["hours"], "factors": ["kind"], "cluster": ["school"]}


@pytest.fixture
def schools(files):
    return Study(files, data("clustered"))


def figures(out):
    rows, parts = sorted(out.table("Fixed effects")["rows"], key=lambda r: ["(Intercept)", "hours", "kind: 2", "kind: 3"].index(r["term"])), {r["part"]: r for r in out.table("Variance components")["rows"]}
    ll = next(f for f in out.table("Variance components")["footnotes"] if "Log likelihood" in f)
    return [r["b"] for r in rows], [r["se"] for r in rows], parts, float(ll.split("Log likelihood = ")[1].rstrip("."))


@pytest.mark.parametrize("kind", ["logit", "poisson", "negbin"])
def test_a_varying_level_is_lme4s(schools, kind):
    want = REF[kind]
    b, se, parts, ll = figures(schools.run("mixed", {"family": kind}, dependent=[OUTCOME[kind]], **MODEL))
    # glmmTMB puts one point in each school where Tally puts 25, so the counts with extra spread come near and no more.
    near = 1e-4 if kind != "negbin" else 5e-3
    assert b == pytest.approx(want["b"], rel=near, abs=near / 10)
    assert se == pytest.approx(want["se"], rel=near)
    assert parts["Between clusters: intercept"]["var"] == pytest.approx(want["between"], rel=near * 3)
    assert ll == pytest.approx(want["ll"], abs=0.02 if kind != "negbin" else 0.2)
    if kind == "negbin":
        assert parts["Extra spread of the counts (theta)"]["var"] == pytest.approx(want["theta"], rel=1e-2)


@pytest.mark.parametrize("kind", ["logit", "poisson"])
def test_a_varying_effect_is_the_exact_likelihoods(schools, kind):
    want = REF[kind + "_slope"]
    b, se, parts, ll = figures(schools.run("mixed", {"family": kind}, dependent=[OUTCOME[kind]], **MODEL, slope=["hours"]))
    level, both, _, effect = want["between"]
    assert b == pytest.approx(want["b"], rel=1e-3) and se == pytest.approx(want["se"], rel=2e-3)
    assert parts["Between clusters: intercept"]["var"] == pytest.approx(level, rel=3e-3)
    assert parts["Between clusters: effect of hours"]["var"] == pytest.approx(effect, rel=3e-3)
    assert parts["Correlation of intercept and effect"]["var"] == pytest.approx(both / (level * effect) ** 0.5, rel=3e-3)
    assert ll == pytest.approx(want["ll"], abs=0.01)


@pytest.mark.parametrize("kind", ["logit", "poisson"])
def test_what_it_saves_is_lme4s_fitted(schools, kind):
    want = REF[kind]
    schools.run_keeping("mixed", {"family": kind, "save": True}, dependent=[OUTCOME[kind]], **MODEL)
    meta = schools.files.read_meta(schools.meta["id"])
    got = schools.files.read_frame(meta)
    assert got["Predicted"].iloc[want["row"]].tolist() == pytest.approx(want["fitted"], rel=2e-4)
    assert (got["Predicted"] + got["Residual"]).to_numpy() == pytest.approx(got[OUTCOME[kind]].to_numpy())
    assert meta["variables"][-2]["label"] == {"logit": "Predicted chance that passed is 1", "poisson": "Predicted absences"}[kind]


@pytest.mark.parametrize("kind", multilevel.KINDS)
def test_its_slopes_and_information_are_its_likelihoods(kind):
    """What the search climbs by, held against differences of the likelihood itself."""
    r = np.random.default_rng(3)
    codes, x = r.integers(0, 15, 300), r.normal(size=300)
    y = (r.integers(0, 2, 300) if kind == "logit" else r.negative_binomial(1.5, 0.4, 300)).astype(float)
    c = multilevel._Clusters(codes)
    X = np.column_stack([np.ones(300), x])
    model = multilevel._Model(kind, y[c.order], X[c.order], X[c.order], c, 21)
    at = np.array([0.3, 0.2, 0.6, 0.1, 0.4] + ([0.5] if kind == "negbin" else []))
    _, slope, info = model(at, True)
    steps = 1e-4 * np.eye(len(at))
    assert slope == pytest.approx([(model(at + h) - model(at - h)) / 2e-4 for h in steps], abs=1e-4)
    assert info == pytest.approx(-np.array([(model(at + h, True)[1] - model(at - h, True)[1]) / 2e-4 for h in steps]), abs=1e-3)


def test_more_points_and_smaller_blocks_change_nothing(schools, monkeypatch):
    d = data("clustered")
    X = np.column_stack([np.ones(len(d)), d["hours"]])
    codes, y = pd.factorize(d["school"])[0], d["passed"].to_numpy(dtype=float)
    for slope in (None, d["hours"].to_numpy()):
        one = multilevel.fit_clustered("logit", y, X, codes, slope)
        two = multilevel.fit_clustered("logit", y, X, codes, slope, points=41 if slope is None else 19)
        assert one.beta == pytest.approx(two.beta, rel=1e-5) and one.llf == pytest.approx(two.llf, abs=1e-5) and one.between == pytest.approx(two.between, rel=1e-4)
        monkeypatch.setattr(multilevel, "BLOCK", 3000)
        small = multilevel.fit_clustered("logit", y, X, codes, slope)
        monkeypatch.undo()
        assert small.beta == pytest.approx(one.beta, rel=1e-9) and small.cov == pytest.approx(one.cov, rel=1e-7)


def test_the_units_of_a_predictor_do_not_matter(files):
    d = data("clustered")
    plain = Study(files, d).run("mixed", {"family": "logit"}, dependent=["passed"], covariates=["hours"], cluster=["school"], slope=["hours"])
    far = Study(files, d.assign(hours=d["hours"] * 1000 + 50000)).run("mixed", {"family": "logit"}, dependent=["passed"], covariates=["hours"], cluster=["school"], slope=["hours"])
    a, b = plain.table("Fixed effects")["rows"][1], far.table("Fixed effects")["rows"][1]
    assert (b["b"] * 1000, b["stat"], b["p"]) == pytest.approx((a["b"], a["stat"], a["p"]), rel=1e-6)


def test_the_kind_that_suits_the_outcome(files):
    d = data("clustered").assign(said=lambda d: np.where(d["passed"] == 1, "Yes", "No"))
    s = Study(files, d, known={"passed": {"measure": "nominal", "values": {"0": "Failed", "1": "Passed"}}, "absences": {"measure": "scale"}})
    out = s.run("mixed", dependent=["passed"], **MODEL)
    assert out.result["title"] == "Logistic mixed model" and "Predicting passed = Passed." in out.table("Fixed effects")["footnotes"]
    words = s.run("mixed", dependent=["said"], **MODEL)
    assert words.table("Fixed effects")["rows"][1]["b"] == pytest.approx(out.table("Fixed effects")["rows"][1]["b"])
    turned = s.run("mixed", {"event": "Failed"}, dependent=["passed"], **MODEL)
    assert turned.table("Fixed effects")["rows"][1]["b"] == pytest.approx(-out.table("Fixed effects")["rows"][1]["b"], rel=1e-6)
    assert s.run("mixed", dependent=["absences"], **MODEL).result["title"] == "Linear mixed model"
    with pytest.raises(Problem, match="holds words, so it can only be modelled as yes or no"):
        s.run("mixed", {"family": "poisson"}, dependent=["said"], **MODEL)
    with pytest.raises(Problem, match="is not a count"):
        s.run("mixed", {"family": "poisson"}, dependent=["hours"], covariates=["absences"], cluster=["school"])
    two = Study(files, data("clustered"), known={"passed": {"measure": "scale"}}).run("mixed", dependent=["passed"], **MODEL)
    assert two.result["title"] == "Linear mixed model" and any("choose Yes or no under Kind of outcome" in n for n in two.notices())


def test_clusters_that_do_not_differ(files):
    r = np.random.default_rng(8)
    d = pd.DataFrame({"y": np.tile([0, 1], 200), "x": r.normal(size=400), "g": np.repeat(np.arange(40), 10)})
    out = Study(files, d).run("mixed", {"family": "logit"}, dependent=["y"], covariates=["x"], cluster=["g"])
    alone = Study(files, d).run("regression_logistic", dependent=["y"], covariates=["x"])
    assert out.table("Variance components")["rows"][0]["var"] == 0 and any("put at nought" in n for n in out.notices())
    for mine, its in zip(out.table("Fixed effects")["rows"], alone.table("Coefficients")["rows"]):
        assert (mine["b"], mine["se"]) == pytest.approx((its["b"], its["se"]), rel=1e-5)


def test_counts_with_and_without_extra_spread(files, schools):
    assert any("Choose the count with extra spread" in n for n in schools.run("mixed", {"family": "poisson"}, dependent=["late"], **MODEL).notices())
    r = np.random.default_rng(2)
    d = pd.DataFrame({"y": r.binomial(6, 0.5, 600), "x": r.normal(size=600), "g": np.repeat(np.arange(30), 20)})      # spread less than Poisson's
    out = Study(files, d).run("mixed", {"family": "negbin"}, dependent=["y"], covariates=["x"], cluster=["g"])
    same = Study(files, d).run("mixed", {"family": "poisson"}, dependent=["y"], covariates=["x"], cluster=["g"])
    assert any("this is the Poisson model" in n for n in out.notices()) and out.table("Fixed effects")["rows"] == same.table("Fixed effects")["rows"]


def test_an_outcome_a_predictor_gives_away_is_refused(files):
    r = np.random.default_rng(5)
    x = r.normal(size=300)
    d = pd.DataFrame({"y": (x > 0).astype(int), "x": x, "g": r.integers(0, 12, 300)})
    with pytest.raises(Problem, match="separate the outcome"):
        Study(files, d).run("mixed", {"family": "logit"}, dependent=["y"], covariates=["x"], cluster=["g"])


@pytest.mark.parametrize("kind, slope", [("logit", None), ("poisson", None), ("negbin", None), ("logit", "hours")])
def test_the_python_it_shows_gives_its_figures(schools, kind, slope):
    out = schools.run("mixed", {"family": kind}, dependent=[OUTCOME[kind]], **MODEL, slope=[slope] if slope else [])
    assert "# In R: " + ("glmmTMB" if kind == "negbin" else "lme4") in out.result["code"]
    with contextlib.redirect_stdout(io.StringIO()):
        left = run_shown(out.result["code"], data("clustered"))
    b, _, _, ll = figures(out)
    terms = left["X"].design_info.column_names
    assert [left["B"][terms.index(t)] for t in ("Intercept", "hours", "C(kind)[T.2]", "C(kind)[T.3]")] == pytest.approx(b, rel=2e-3, abs=1e-4)
    assert -left["fit"].fun == pytest.approx(ll, abs=0.01)
