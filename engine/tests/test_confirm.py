"""Confirmatory factor analysis (factors.py and procedures/confirm.py), against R's lavaan
(reference/make_cfa_reference.R)."""

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import data, run_shown
from test_compare import KNOWN
from test_design import DESIGN

from tally_engine import gaps, ordered, survey, transforms
from tally_engine.datasets import Problem
from tally_engine.factors import LEVELS, Cases, Model, Shape, analyse, analyse_gaps, analyse_steps, apart, factor_scores, improvements, settle, standardised, stricter
from tally_engine.procedures import clean_groups, load_all

R = json.loads((Path(__file__).parent / "reference" / "cfa_reference.json").read_text())
Q = ["q1", "q2", "q3", "q4", "q5", "q6"]
NINE = Q + ["score1", "score2", "score3"]
THREE = Shape(9, [[0, 1, 2], [3, 4, 5], [6, 7, 8]])
ONE = Shape(6, [[0, 1, 2, 3, 4, 5]])
A = {"name": "A", "items": ["q1", "q2", "q3"]}
B = {"name": "B", "items": ["q4", "q5", "q6"]}
C = {"name": "C", "items": ["score1", "score2", "score3"]}


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def cases(names):
    return data("study")[names].dropna().to_numpy(dtype=float)


def same(r, ref, items, factors, rel=2e-5):
    """Every parameter's value, standard error and standardised value, and the measures of fit."""
    f, std = r.model, standardised(r.model)
    se = np.sqrt(np.diag(r.cov))
    for row in ref["rows"]:
        if row["op"] == "=~":
            i, j = items.index(row["rhs"]), factors.index(row["lhs"])
            name, value = ("load", i, j), f.L[i, j]
        elif row["lhs"] in factors:
            j, k = sorted((factors.index(row["lhs"]), factors.index(row["rhs"])))
            name, value = ("factor", j, k), f.P[j, k]
        else:
            i, k = sorted((items.index(row["lhs"]), items.index(row["rhs"])))
            name, value = ("error", i, k), f.E[i, k]
        assert value == pytest.approx(row["est"], rel=rel, abs=rel), row
        if name in f.at:
            assert se[f.at[name]] == pytest.approx(row["se"], rel=5 * rel), row
        if name in std:
            v, d = std[name]
            assert v == pytest.approx(row["std"], rel=rel, abs=rel), row
            assert math.sqrt(d @ r.cov @ d) == pytest.approx(row["std_se"], rel=5 * rel), row
    fit, m = ref["fit"], r.measures()
    assert (r.df, r.n, f.q) == (fit["df"], fit["ntotal"], fit["npar"])
    assert r.chi == pytest.approx(fit["chisq"], rel=1e-7) and r.base == pytest.approx(fit["baseline.chisq"], rel=1e-7)
    assert r.loglik == pytest.approx(fit["logl"], rel=1e-9) and m["srmr"] == pytest.approx(fit["srmr"], rel=rel)
    tail = ".robust" if r.robust else ""
    for ours, theirs in (("cfi", "cfi"), ("tli", "tli"), ("rmsea", "rmsea"), ("lo", "rmsea.ci.lower"), ("hi", "rmsea.ci.upper"), ("close", "rmsea.pvalue")):
        assert m[ours] == pytest.approx(fit[theirs + tail], rel=5 * rel, abs=1e-6), ours
    if r.robust:
        assert r.scale == pytest.approx(fit["chisq.scaling.factor"], rel=rel) and r.p == pytest.approx(fit["pvalue.scaled"], rel=1e-3, abs=1e-12)
    else:
        assert r.p == pytest.approx(fit["pvalue"], rel=1e-5, abs=1e-12) and m["aic"] == pytest.approx(fit["aic"]) and m["bic"] == pytest.approx(fit["bic"])


def test_normal_theory():
    same(analyse(cases(NINE), THREE, False), R["three"], NINE, ["A", "B", "C"])
    same(analyse(cases(Q), ONE, False), R["one"], Q, ["A"])


def test_a_cross_loading_and_a_pair_of_errors():
    same(analyse(cases(Q), Shape(6, [[0, 1, 2, 3], [3, 4, 5]], [(1, 2)]), False), R["cross"], Q, ["A", "B"])


def test_factors_kept_unrelated():
    same(analyse(cases(NINE), Shape(9, THREE.loads, free=False), False), R["apart"], NINE, ["A", "B", "C"])


def test_robust():
    same(analyse(cases(NINE), THREE, True), R["three_robust"], NINE, ["A", "B", "C"])
    same(analyse(cases(Q), ONE, True), R["one_robust"], Q, ["A"])


def test_with_a_survey_weight():
    """lavaan's sampling.weights, but for the n / (n - 1) the survey package
    gives a total's variance, as every weighted analysis here does."""
    d = data("study").dropna(subset=Q)
    r = analyse(d[Q].to_numpy(dtype=float), ONE, True, d["wt"].to_numpy())
    n = len(d)
    plain = analyse(d[Q].to_numpy(dtype=float), ONE, True, d["wt"].to_numpy())
    plain.cov = r.cov * (n - 1) / n
    plain.scale, plain.base_scale = r.scale * (n - 1) / n, r.base_scale * (n - 1) / n
    same(plain, R["weighted"], Q, ["A"])


def test_what_would_improve_the_fit():
    for key, shape, factors in (("mi_one", ONE, ["A"]), ("mi_two", Shape(6, [[0, 1, 2, 3], [4, 5]]), ["A", "B"])):
        ours = improvements(analyse(cases(Q), shape, False))
        for x, y in zip(ours, R[key]):
            name = (factors[x["j"]], Q[x["i"]]) if x["kind"] == "load" else (Q[x["i"]], Q[x["j"]])
            assert name == (y["lhs"], y["rhs"])
            assert x["mi"] == pytest.approx(y["mi"], rel=1e-4) and x["epc"] == pytest.approx(y["epc"], rel=1e-4) and x["std"] == pytest.approx(y["sepc.all"], rel=1e-4)


def test_the_likeliest_answer_is_kept():
    """One factor on two clusters of items has an answer near each. lavaan's
    own start stops at the less likely one (chi-square 454.9 against 402.6)."""
    X = cases(Q)
    R_ = np.corrcoef(X, rowvar=False)
    rng = np.random.default_rng(5)
    begun = [np.sign(rng.normal(size=(6, 1))) * rng.uniform(0.1, 0.9, (6, 1)) for _ in range(25)]
    found = [m.loss(R_) for m in (settle(R_, Model(ONE, x, np.eye(1), np.diag(1 - x[:, 0] ** 2), "one")) for x in begun) if m]
    r = analyse(X, ONE, False)
    sd = np.sqrt(np.diag(r.C))
    best = r.model.loss(r.C) - float(np.sum(np.log(sd)))
    assert best == pytest.approx(min(found), abs=1e-9) and max(found) > best + 0.01


def test_factor_scores_and_the_correlations_missed():
    X = cases(NINE)
    r = analyse(X, THREE, False)
    np.testing.assert_allclose(factor_scores(r.model, X - X.mean(axis=0))[:10], R["scores"], rtol=1e-4, atol=1e-5)
    sd = np.sqrt(np.diag(r.C))
    off = (r.C - r.model.S) / np.outer(sd, sd)
    assert off[0, 3] == pytest.approx(R["residual"]["first"], abs=1e-6) and off[5, 8] == pytest.approx(R["residual"]["last"], abs=1e-6)


def with_gaps():
    """Gaps made by rule, as in the R script; those in q5 and score1 go with other answers."""
    d = data("study")
    d[NINE] = d[NINE].astype(float)
    for name, where in (("q2", d["id"] % 5 == 0), ("q5", (d["q1"] >= 4) & (d["id"] % 3 == 0)), ("score1", (d["age"] > 50) & (d["id"] % 2 == 0)), ("q6", d["id"] % 7 == 1)):
        d.loc[where, name] = np.nan
    return d


def same_gaps(r, ref, items, factors):
    """lavaan's own steps stop where the figures are good to five places or so."""
    import copy
    ref = copy.deepcopy(ref)
    fit = ref["fit"]
    if "baseline.chisq.scaling.factor" in fit:
        assert r.base_scale == pytest.approx(fit["baseline.chisq.scaling.factor"], rel=1e-5)
    fit["srmr"] = fit["srmr_bentler_nomean"]            # the covariances' part, as with no gaps; lavaan's own counts the means
    if not r.robust:                                    # Tally always gives the corrected ones
        for k in ("cfi", "tli", "rmsea", "rmsea.ci.lower", "rmsea.ci.upper", "rmsea.pvalue"):
            fit[k] = fit[k + ".robust"]
    ref["rows"] = [x for x in ref["rows"] if x["op"] != "~1"]
    fit["npar"] -= len(items)
    same(r, ref, items, factors, rel=1e-4)


def test_cases_with_gaps_count_for_what_they_did_answer():
    d = with_gaps()
    for robust, tail in ((False, ""), (True, "_robust")):
        same_gaps(analyse_gaps(d[NINE].to_numpy(), THREE, robust), R["gaps" + tail], NINE, ["A", "B", "C"])
        same_gaps(analyse_gaps(d[Q].to_numpy(), ONE, robust), R["gaps_one" + tail], Q, ["A"])


def test_gaps_with_a_survey_weight():
    d = with_gaps()
    r = analyse_gaps(d[Q].to_numpy(), ONE, True, d["wt"].to_numpy())
    less = (len(d) - 1) / len(d)                        # as in test_with_a_survey_weight
    r.cov, r.scale, r.base_scale = r.cov * less, r.scale * less, r.base_scale * less
    r.whole = tuple(x * less for x in r.whole)          # lavaan takes the misfit of weighted cases n - 1 times, and of others n times
    same_gaps(r, R["gaps_weighted"], Q, ["A"])


def test_with_no_gaps_the_two_ways_agree():
    X = cases(NINE)
    for robust in (False, True):
        a, b = analyse(X, THREE, robust), analyse_gaps(X, THREE, robust)
        np.testing.assert_allclose(b.model.S, a.model.S, rtol=1e-6)
        assert (b.chi, b.base, b.loglik) == pytest.approx((a.chi, a.base, a.loglik), rel=1e-7)
        for k in ("cfi", "tli", "rmsea", "srmr"):
            assert b.measures()[k] == pytest.approx(a.measures()[k], rel=0.01, abs=0.001)


def test_what_would_improve_the_fit_and_scores_with_gaps():
    X = with_gaps()[NINE].to_numpy()
    r = analyse_gaps(X, THREE, False)
    ours = {("ABC"[x["j"]], NINE[x["i"]]) if x["kind"] == "load" else (NINE[x["i"]], NINE[x["j"]]): x for x in improvements(r)}
    for y in R["gaps_mi"]:
        x = ours[y["lhs"], y["rhs"]]
        assert (x["mi"], x["epc"], x["std"]) == pytest.approx((y["mi"], y["epc"], y["sepc.all"]), rel=1e-3)
    ours = gaps.Answers(X).filled(r.mean, r.model.S) @ r.model.L @ r.model.P
    np.testing.assert_allclose(ours[:10], R["gaps_scores"], rtol=1e-3, atol=1e-4)


TWO = Shape(6, [[0, 1, 2], [3, 4, 5]])


def in_regions(d, key):
    """The cases and each one's region, in lavaan's order."""
    d = d[d["region"].notna()] if "gaps" in key else d.dropna(subset=[*Q, "region"])
    order = [float(x) for x in R[key]["regions"]]
    return d[Q].to_numpy(dtype=float), np.array([order.index(x) for x in d["region"]])


@pytest.mark.parametrize("key", ["groups", "groups_robust", "groups_gaps", "groups_gaps_robust"])
def test_the_same_model_in_several_groups(key):
    """With each group's own figures, the same loadings, and the same
    starting points as well: the fit, the tests between them, and how far
    apart the groups' factors are."""
    ref = R[key]
    X, of = in_regions(with_gaps() if "gaps" in key else data("study"), key)
    cases = Cases(X, TWO, "robust" in key, None, of)
    fits = [cases.fit(level) for level in LEVELS]
    for level, r in zip(LEVELS, fits):
        fit = ref["fits"][level]
        tail = ".robust" if "cfi.robust" in fit else ""
        assert (r.df, r.joint.q) == (fit["df"], fit["npar"])
        assert (r.chi, r.loglik) == pytest.approx((fit["chisq"], fit["logl"]), rel=1e-7)
        assert r.scale == pytest.approx(fit.get("chisq.scaling.factor", 1.0), rel=1e-5)
        for ours, theirs in (("cfi", "cfi" + tail), ("tli", "tli" + tail), ("rmsea", "rmsea" + tail), ("hi", "rmsea.ci.upper" + tail), ("srmr", "srmr"), ("aic", "aic"), ("bic", "bic")):
            assert r.measures[ours] == pytest.approx(fit[theirs], rel=1e-4, abs=2e-5), (level, ours)
    for a, b, step in zip(fits, fits[1:], ref["steps"]):
        chi, df, p = stricter(a, b)
        assert (chi, df, p) == (pytest.approx(step["chi"], rel=1e-5), step["df"], pytest.approx(step["p"], rel=1e-5))
    last = fits[-1]
    for x in ref["middles"]:
        g, j = x["group"] - 1, "AB".index(x["lhs"])
        assert last.joint.middles[g][j] == pytest.approx(x["est"], rel=1e-3)
        assert math.sqrt(last.cov[last.joint.where[g, "middle", j], last.joint.where[g, "middle", j]]) == pytest.approx(x["se"], rel=3e-3)      # lavaan's normal errors are from the expected information


def test_what_one_item_asks_to_have_let_go():
    """lavaan cannot let go of a factor's first loading, which sets its scale; the rest agree."""
    X, of = in_regions(data("study"), "groups")
    cases = Cases(X, TWO, False, None, of)
    for level, ref in (("loadings", R["let_go"]["loadings"]), ("starts", R["let_go"]["starts"])):
        ours = {Q[x["i"]]: x["chi"] for x in apart(cases.fit(level))}
        known = {k: v for k, v in ref.items() if v is not None}
        assert len(known) == (4 if level == "loadings" else 6)
        assert {k: ours[k] for k in known} == pytest.approx(known, rel=1e-3)


def test_letting_go_of_a_loading_does_not_depend_on_which_sets_the_scale():
    X, of = in_regions(data("study"), "groups")
    a = {x["i"]: x["chi"] for x in apart(Cases(X, TWO, False, None, of).fit("loadings"))}
    b = {x["i"]: x["chi"] for x in apart(Cases(X, Shape(6, [[1, 2, 0], [5, 3, 4]]), False, None, of).fit("loadings"))}
    assert a == pytest.approx(b, rel=1e-5)


def test_weights_and_groups_together():
    """With nothing shared, a group's figures are those it has on its own."""
    d = data("study").dropna(subset=[*Q, "region"])
    of = d["region"].astype(int).to_numpy() - 1
    X, w = d[Q].to_numpy(dtype=float), d["wt"].to_numpy(dtype=float)
    r = Cases(X, TWO, True, w, of).fit()
    alone = analyse(X[of == 2], TWO, True, w[of == 2])
    f, at = r.joint.models[2], r.joint.at[2]
    np.testing.assert_allclose(f.S, alone.model.S, rtol=1e-6)
    np.testing.assert_allclose(np.sqrt(np.diag(r.cov)[at]), np.sqrt(np.diag(alone.cov)), rtol=0.01)


def test_the_dialog_compares_groups(study):
    d = data("study")
    factors = {"factors": [A, B]}

    def run(d, **more):
        return study(d, known=KNOWN).run("cfa", {**factors, **more}, items=Q, group=["region"])

    out = run(d)
    said = json.dumps(out.result["blocks"], ensure_ascii=False)
    assert "so the groups' scores can be compared" in said and "their average scores can be compared" in said
    assert [x["ok"] for x in out.table("What each step costs")["rows"]] == ["Yes", "Yes"]
    assert len(out.table("How far apart the groups are on each factor")["rows"]) == 6
    assert 'group.equal = c("loadings", "intercepts")' in out.result["code"]

    easier = d.copy()
    easier.loc[easier["region"] == 3, "q2"] += 1                    # one item answered higher, whatever the factor
    out = run(easier)
    said = json.dumps(out.result["blocks"], ensure_ascii=False)
    assert "but not the starting points" in said and "not their averages" in said
    assert out.table("Whose starting point differs most between the groups")["rows"][0]["item"] == "q2"

    mixed = d.copy()
    there = mixed["region"] == 2                                    # one item that measures nothing in one region
    mixed.loc[there, "q3"] = np.random.default_rng(1).permutation(mixed.loc[there, "q3"])
    out = run(mixed)
    assert [x["ok"] for x in out.table("What each step costs")["rows"]] == ["No", "Not reached"]
    assert out.table("Whose loading differs most between the groups")["rows"][0]["item"] == "q3"
    assert "Do not compare them" in json.dumps(out.result["blocks"])


def test_groups_the_model_does_not_suit(study):
    """One factor for two sets of items: nothing more is made of the groups than that."""
    out = study(data("study"), known=KNOWN).run("cfa", {}, items=Q, group=["region"])
    said = json.dumps(out.result["blocks"])
    assert "did not suit them even with nothing else shared" in said and "differs most" not in said and "How far apart" not in said
    each = out.table("Standardised loadings in each group")["rows"]
    assert all(sum(row[f"g{g}"] for row in each) > 0 for g in range(4))


def test_a_group_the_model_cannot_be_fitted_to_does_not_lose_the_rest(study, monkeypatch):
    d = data("study")
    d.loc[d["region"] == 2, "q2"] = d["q1"]                             # one region gives two items the same answers
    out = study(d, known=KNOWN).run("cfa", {"factors": [A, B]}, items=Q, group=["region"])
    assert "items that repeat one another: South" in json.dumps(out.table("Does the model hold in the same way for each group of Region?"))

    def lost(*a, **k):
        raise Problem("The model did not settle.")

    monkeypatch.setattr(Cases, "fit", lost)
    out = study(data("study"), known=KNOWN).run("cfa", {"factors": [A, B]}, items=Q, group=["region"])
    assert "could not be compared" in json.dumps(out.result["blocks"]) and out.table("Loadings")["rows"]


def test_the_reason_a_step_fails_is_the_measure_that_says_so(study, monkeypatch):
    fit = Cases.fit

    def looser(self, level="form"):
        r = fit(self, level)
        r.measures |= {"cfi": 0.990 - 0.004 * LEVELS.index(level), "rmsea": 0.03 + 0.02 * LEVELS.index(level)}
        return r

    monkeypatch.setattr(Cases, "fit", looser)
    said = json.dumps(study(data("study"), known=KNOWN).run("cfa", {"factors": [A, B]}, items=Q, group=["region"]).result["blocks"])
    assert "(RMSEA rose by 0.020)" in said and "CFI fell" not in said


def test_groups_too_small_are_left_out_and_said(study):
    d = data("study")
    d.loc[(d["region"] == 4) & (d["id"] % 20 != 0), "region"] = 1
    out = study(d, known=KNOWN).run("cfa", {"factors": [A, B]}, items=Q, group=["region"])
    assert "or items that repeat one another: West" in json.dumps(out.table("Does the model hold in the same way for each group of Region?"))
    d["region"] = np.where(d["id"] < 10, 2, 1)
    out = study(d, known=KNOWN).run("cfa", {"factors": [A, B]}, items=Q, group=["region"])
    assert "were not compared" in json.dumps(out.result["blocks"])
    with pytest.raises(Problem, match="one of the items"):
        study(data("study"), known=KNOWN).run("cfa", {}, items=Q, group=["q1"])


def in_steps(d):
    """q1 to q3 in three steps, q4 and q5 in two, q6 in four, as in the R script."""
    d = d.copy()
    have = d[Q].notna()
    d[Q[:3]] = np.digitize(d[Q[:3]], [2.5, 3.5])
    d[Q[3:5]] = d[Q[3:5]] > 3
    d["q6"] = d["q6"].clip(upper=4)
    d[Q] = d[Q].astype(float).where(have)
    return d


@pytest.mark.parametrize("key", ["steps", "steps_one", "steps_weighted", "steps_gaps"])
def test_answers_in_a_few_steps(key):
    """lavaan's WLSMV: the correlations underneath, how sure each is, the
    model, its errors, its test and the corrected measures of fit."""
    ref, shape = R[key], ONE if key == "steps_one" else TWO
    d = in_steps(with_gaps() if key == "steps_gaps" else data("study").dropna(subset=Q))
    r = analyse_steps(d[Q].to_numpy(), shape, d["wt"].to_numpy(dtype=float) if key == "steps_weighted" else None)
    np.testing.assert_allclose(r.C[np.triu_indices(6, 1)], ref["correlations"], atol=1e-6)
    np.testing.assert_allclose(np.diag(r.steps.noise), ref["noise"], rtol=1e-5)
    np.testing.assert_allclose(np.concatenate(r.steps.cuts), [x["est"] for x in ref["cuts"]], atol=1e-6)
    f, std, se = r.model, standardised(r.model), np.sqrt(np.diag(r.cov))
    for row in ref["rows"]:
        name = ("load", Q.index(row["rhs"]), "AB".index(row["lhs"])) if row["op"] == "=~" else ("factor", "AB".index(row["lhs"]), "AB".index(row["rhs"]))
        value = f.L[name[1:]] if name[0] == "load" else f.P[name[1:]]
        assert value == pytest.approx(row["est"], rel=1e-4), row
        if name in f.at:
            assert se[f.at[name]] == pytest.approx(row["se"], rel=1e-4), row
        if name in std:
            v, slopes = std[name]
            assert v == pytest.approx(row["std"], rel=1e-4) and math.sqrt(slopes @ r.cov @ slopes) == pytest.approx(row["std_se"], rel=1e-4, abs=1e-7), row
    fit, m = ref["fit"], r.measures()
    assert (r.df, r.n) == (fit["df"], fit["ntotal"]) and "aic" not in m
    assert m["srmr"] == pytest.approx(fit["srmr"], rel=1e-4)
    assert (r.chi, r.base) == pytest.approx((fit["chisq"], fit["baseline.chisq"]), rel=1e-6)
    assert (r.scale, r.test) == pytest.approx((fit["chisq.scaling.factor"], fit["chisq.scaled"]), rel=1e-5)
    for ours, theirs in (("cfi", "cfi"), ("tli", "tli"), ("rmsea", "rmsea"), ("lo", "rmsea.ci.lower"), ("hi", "rmsea.ci.upper"), ("close", "rmsea.pvalue")):
        assert m[ours] == pytest.approx(fit[theirs + ".robust"], rel=1e-4, abs=1e-6), ours
    X = d[Q].to_numpy()
    codes = [np.where(np.isnan(x), -1, np.searchsorted(v, np.nan_to_num(x, nan=v[0]))) for x, v in zip(X.T, r.steps.values)]
    np.testing.assert_allclose(ordered.likeliest(codes, r.steps.cuts, f.L, f.P)[:10], np.array(ref["scores"]).reshape(10, -1), atol=2e-4)


def test_what_would_improve_a_fit_to_steps_has_the_right_sign():
    """lavaan 0.6.17 gives these the wrong sign. Letting one go settles it."""
    X = in_steps(data("study").dropna(subset=Q))[Q].to_numpy()
    top = improvements(analyse_steps(X, TWO))[0]
    assert top["kind"] == "error"
    freed = analyse_steps(X, Shape(6, TWO.loads, [(top["i"], top["j"])]))
    assert freed.model.E[top["i"], top["j"]] == pytest.approx(top["epc"], rel=0.1)


def test_two_correlated_normals():
    from scipy.stats import multivariate_normal
    h, k = np.array([-1.3, 0.2, 2.0, 0.5, -2.5]), np.array([0.4, 0.2, -1.0, 0.6, -2.0])
    for rho in (-0.98, -0.5, 0.0, 0.3, 0.95, 0.998):
        ours = ordered.both_below(h, k, np.full(5, rho))
        theirs = [multivariate_normal.cdf([a, b], cov=[[1, rho], [rho, 1]], abseps=1e-12, releps=1e-12) for a, b in zip(h, k)]
        np.testing.assert_allclose(ours, theirs, atol=1e-7)


def test_one_empty_cell_of_four_is_not_a_perfect_correlation():
    X = np.array([[0, 0]] * 30 + [[0, 1]] * 25 + [[1, 1]] * 45, dtype=float)
    steps = ordered.read(X)
    assert steps.empty == 1 and steps.R[0, 1] == pytest.approx(R["bare"], abs=1e-4)


def test_the_dialog_reads_answers_as_steps(study):
    d = in_steps(with_gaps())
    s = study(d, known=KNOWN)
    said = lambda out: json.dumps(out.result["blocks"], ensure_ascii=False)
    out = s.run("cfa", {"factors": [A, B]}, items=Q)
    assert "Choose “As ordered steps”" in said(out)
    out = s.run("cfa", {"factors": [A, B], "method": "steps", "save": True, "residuals": True}, items=Q)
    assert "WLSMV" in said(out) and "Choose “As ordered steps”" not in said(out) and "AIC" not in said(out)
    assert len(out.table("Thresholds")["rows"]) == 6 and "ordered = TRUE" in out.result["code"]
    out = s.run("cfa", {"factors": [A, B], "method": "steps", "gaps": "use"}, items=Q)
    assert out.table("Test of the model")["rows"][0]["n"] == 600 and "each pair of items uses the cases that answered both" in said(out)
    with pytest.raises(Problem, match="Groups can only be compared"):
        s.run("cfa", {"method": "steps"}, items=Q, group=["region"])
    with pytest.raises(Problem, match="too many to read as ordered steps"):
        s.run("cfa", {"method": "steps"}, items=["q1", "q2", "q3", "score1"])
    d["q2"] = d["q1"].replace({0: 0, 1: 0, 2: 1})
    with pytest.raises(Problem, match="go together perfectly"):
        study(d, known=KNOWN).run("cfa", {"method": "steps"}, items=Q)


def test_yes_and_no_questions_are_items(study):
    """A question with two answers is read as nominal when a file is opened, and still belongs in a scale."""
    s = study(in_steps(data("study")), known=None)
    level = {v["name"]: v for v in s.meta["variables"]}
    assert level["q4"]["measure"] == "nominal"
    for name in ("cfa", "reliability"):
        slot = load_all()[name].slots[0]
        assert slot.takes(level["q4"]) and slot.to_dict()["two"] and not slot.takes({**level["q4"], "stats": {"distinct": 5}})


def test_two_answers_are_counted_without_the_missing_codes(study):
    """Codes no one gave do not make four regions look like two answers, and a range of missing codes does not hide a yes or no."""
    slot = load_all()["reliability"].slots[0]
    d = pd.DataFrame({"region": [1, 2, 3, 4] * 10, "yes": [0, 1, 0, 1, 97, 1, 0, 98] * 5, "many": range(40)})
    s = study(d, known={"region": {"measure": "nominal", "missing": [8, 9]}, "yes": {"measure": "nominal", "missing_range": [97, 99]}, "many": {"measure": "nominal"}})
    of = lambda n: next(v for v in s.files.read_meta(s.meta["id"])["variables"] if v["name"] == n)
    assert (of("region")["stats"]["answers"], of("yes")["stats"]["answers"], of("many")["stats"]["answers"]) == (4, 2, 40)
    assert not slot.takes(of("region")) and slot.takes(of("yes"))
    # and it is counted again when only the description changes
    transforms.apply(s.files, s.meta["id"], "variable", {"name": "yes", "missing_range": None})
    assert of("yes")["stats"]["answers"] == 4 and not slot.takes(of("yes"))
    transforms.apply(s.files, s.meta["id"], "variable", {"name": "yes", "missing": [97, 98]})
    assert slot.takes(of("yes"))
    # a file saved before the answers were counted
    old = {**of("region"), "stats": {"valid": 40, "distinct": 4}}
    assert not slot.takes(old) and slot.takes({**old, "missing": [], "stats": {"valid": 40, "distinct": 2}})


def test_scores_when_an_item_has_next_to_no_error():
    """An item that all but gives the factor away puts a case many standard deviations from the step it chose. Checked
    against a plain search over a fine grid."""
    from scipy.stats import norm
    L, cuts = np.array([[np.sqrt(1 - 1e-4)], [0.7], [0.6]]), [np.array([0.5, 1.2]), np.array([-0.3, 0.4]), np.array([0.1])]
    codes = np.array([[0, 2, 1], [1, 0, 0], [2, 0, 0], [2, 2, 1], [-1, 1, 0], [1, -1, -1]])
    ours = ordered.likeliest(list(codes.T), cuts, L, np.eye(1))[:, 0]
    grid = np.linspace(-4, 4, 160_001)
    for case, score in zip(codes, ours):
        fit = -grid ** 2 / 2
        for k, load, cut in zip(case, L[:, 0], cuts):
            if k >= 0:
                edge, sd = np.concatenate([[-np.inf], cut, [np.inf]]), np.sqrt(1 - load ** 2)
                u, low = (edge[k + 1] - load * grid) / sd, (edge[k] - load * grid) / sd
                u, low = np.where(low > 0, -low, u), np.where(low > 0, -u, low)
                fit += norm.logcdf(u) + np.log1p(-np.exp(norm.logcdf(low) - norm.logcdf(u)))
        assert score == pytest.approx(grid[fit.argmax()], abs=1e-4)
    assert 0.5 < ours[1] < 1.2 < ours[2]
    # with no error of its own left, or less than none, there are no such scores
    assert ordered.likeliest(list(codes.T), cuts, np.array([[1.02], [0.7], [0.6]]), np.eye(1)) is None


def test_scores_are_not_saved_when_the_model_does_not_settle_them(study, monkeypatch):
    s = study(in_steps(data("study")), known=KNOWN)
    had = {v["name"] for v in s.meta["variables"]}
    monkeypatch.setattr(ordered, "likeliest", lambda *a: None)
    out = s.run_keeping("cfa", {"method": "steps", "save": True}, items=Q)
    assert "The factor scores were not saved" in json.dumps(out.result)
    assert {v["name"] for v in s.files.read_meta(s.meta["id"])["variables"]} == had


def test_the_dialog_can_count_cases_with_gaps(study):
    d = with_gaps()
    d.loc[d.index[:3], NINE] = np.nan
    s = study(d, known=KNOWN)
    groups = [A, B, C]
    out = s.run("cfa", {"factors": groups}, items=NINE)
    notes = json.dumps(out.table("Test of the model"), ensure_ascii=False)
    assert "left out for lack of an answer to every item. To count the" in notes and "answered some" in notes
    out = s.run("cfa", {"factors": groups, "gaps": "use", "save": True}, items=NINE)
    test = out.table("Test of the model")
    assert test["rows"][0]["n"] == 597 and "3 cases were left out for lack of any answer." in json.dumps(test)
    assert "Zhang and Savalei" in json.dumps(out.table("Measures of fit"))
    assert "how=\"all\"" in out.result["code"]


def test_items_never_answered_together_are_refused(study):
    d = data("study")
    d["q1"], d["q4"] = d["q1"].astype(float), d["q4"].astype(float)
    d.loc[d["id"] % 2 == 0, "q1"] = np.nan
    d.loc[d["id"] % 2 == 1, "q4"] = np.nan
    with pytest.raises(Problem, match="answered both q1 and q4"):
        study(d, known=KNOWN).run("cfa", {"gaps": "use"}, items=Q)


def test_strata_and_clusters(study):
    """The errors with the survey package's covariance of the scores' totals."""
    out = study(data("study"), known=KNOWN, weight="wt", design=DESIGN).run("cfa", {}, items=Q)
    ref = R["design"]["se"]                       # five loadings, six error variances, the factor's variance
    assert [x["se"] for x in out.table("Loadings")["rows"][1:]] == pytest.approx(ref[:5], rel=1e-4)
    assert out.table("The factors")["rows"][0]["se"] == pytest.approx(ref[-1], rel=1e-4)
    assert not any("AIC" in x["name"] for x in out.table("Measures of fit")["rows"])


def test_the_analysis(s):
    out = s.run("cfa", {"factors": [{"name": "A", "items": ["q1", "q2", "q3"]}, {"name": "B", "items": ["q4", "q5", "q6"]}, {"name": "C", "items": ["score1", "score2", "score3"]}],
                        "residuals": True}, items=["q1", "q2", "q3", "q4", "q5", "q6", "score1", "score2", "score3"])
    test = out.table("Test of the model")["rows"][0]
    fit = R["three_robust"]["fit"]
    assert test["chi"] == pytest.approx(fit["chisq.scaled"], rel=1e-6) and test["df"] == 24 and test["scale"] == pytest.approx(fit["chisq.scaling.factor"], rel=1e-6)
    rows = out.table("Loadings")["rows"]
    want = [x for x in R["three_robust"]["rows"] if x["op"] == "=~"]
    for a, b in zip(rows, want, strict=True):
        assert (a["b"], a["std"], a["lo"], a["hi"]) == pytest.approx((b["est"], b["std"], b["std_lo"], b["std_hi"]), rel=1e-4)
    assert [x["factor"] for x in rows] == ["A", "", "", "B", "", "", "C", "", ""] and "se" not in rows[0]
    links = [x for x in R["three_robust"]["rows"] if x["op"] == "~~" and x["lhs"] != x["rhs"]]
    assert [x["std"] for x in out.table("Correlations between factors")["rows"]] == pytest.approx([x["std"] for x in links], rel=1e-4)
    chart = next(c for c in out.charts() if c["kind"] == "factors")
    assert [f["name"] for f in chart["factors"]] == ["A", "B", "C"] and len(chart["links"]) == 3
    assert any(c["kind"] == "heat" for c in out.charts())
    assert "3 factors fitted the answers well" in out.sentences()[0]
    assert out.plain() == ["The answers fit the idea that these 9 items measure 3 things. Every item goes clearly with its factor."]


def test_one_factor_when_none_is_named(s):
    out = s.run("cfa", {}, items=Q)
    assert len(out.table("Loadings")["rows"]) == 6
    assert any("fits poorly" in n for n in out.notices())
    assert out.plain() == ["The answers do not fit the idea that these 6 items measure one thing."]
    top = out.table("What would improve")["rows"][0]
    assert top["mi"] > 3.84


def test_a_factor_is_scaled_by_an_item_of_its_own(s):
    out = s.run("cfa", {"factors": [A, {"name": "B", "items": ["q3", "q4", "q5", "q6"]}]}, items=Q)
    rows = out.table("Loadings")["rows"]
    assert [x["item"] for x in rows] == ["q1", "q2", "q3", "q4", "q5", "q6", "q3"]
    assert rows[3]["b"] == 1 and "se" not in rows[3] and "se" in rows[6]


def test_a_model_with_nothing_left_to_test(s):
    out = s.run("cfa", {"method": "ml"}, items=["q1", "q2", "q3"])
    assert out.table("Test of the model")["rows"][0]["p"] is None
    with pytest.raises(AssertionError):
        out.table("Measures of fit")


def test_scores_are_saved(s):
    kept = s.run_keeping("cfa", {"factors": [A, B], "save": True}, items=Q)
    frame = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    saved = frame[kept.result["saved"]]
    r = analyse(cases(Q), Shape(6, [[0, 1, 2], [3, 4, 5]]), True)
    X = cases(Q)
    np.testing.assert_allclose(saved.dropna().to_numpy(), factor_scores(r.model, X - X.mean(axis=0)), rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize(("options", "words"), [
    ({"factors": [A, {"name": "B", "items": ["q4", "q5"]}]}, "q6 is in no factor"),
    ({"factors": [A, {**B, "name": "a"}]}, "same name"),
    ({"factors": [A, {"name": "B", "items": ["q4"]}, {"name": "D", "items": ["q5", "q6"]}]}, "at least two items"),
    ({"factors": [{"name": "A", "items": Q}, {"name": "B", "items": Q}]}, "cannot tell this model's parts"),
    ({"factors": [{"name": x, "items": Q} for x in "ABC"]}, "more to work out"),
    ({"errors": "q1 q2 q3"}, "not a pair"),
    ({"errors": "q1 with q9"}, "not one of the items"),
])
def test_what_cannot_be_fitted_is_said_plainly(s, options, words):
    with pytest.raises(Exception, match=words):
        s.run("cfa", options, items=Q)


def test_factors_are_read_as_given_or_refused(s):
    raw = [{"name": " Trust  in others ", "items": ["q1", "q1"]}, {"items": ["q2"]}]
    assert clean_groups("Factors", raw, ["q1", "q2"]) == [{"name": "Trust in others", "items": ["q1"]}, {"name": "", "items": ["q2"]}]
    assert clean_groups("Factors", None, ["q1"]) is None and clean_groups("Factors", [], ["q1"]) is None
    for wrong in ({"Trust": ["q1", "q2"], "Worry": ["q3", "q4"]}, ["q1", "q2"], [["q1", "q2"], ["q3"]], [{"name": "Trust", "variables": ["q1"]}], [{"items": "q1"}], "q1 q2"):
        with pytest.raises(Exception, match=r'such as \[\{"name": "Trust", "items": \["q1", "q2", "q3"\]\}, .*\}\]\.$'):
            s.run("cfa", {"factors": wrong}, items=Q)
    with pytest.raises(Exception, match="q9 is under “Trust” in “Which items measure which factor”, but is not one of the variables chosen"):
        s.run("cfa", {"factors": [{"name": "Trust", "items": ["q1", "q9"]}, B]}, items=Q)


def test_items_in_very_different_units_fit_the_same():
    X = cases(Q)
    here, there = analyse(X, ONE, True), analyse(X * np.array([1e-3, 1, 1, 1, 1, 1e6]), ONE, True)
    assert there.chi == pytest.approx(here.chi, rel=1e-6)
    assert [v for v, _ in standardised(there.model).values()] == pytest.approx([v for v, _ in standardised(here.model).values()], rel=1e-5)
    X = with_gaps()[Q].to_numpy()
    here, there = analyse_gaps(X, ONE, True), analyse_gaps(X * np.array([1e-3, 1, 1, 1, 1, 1e6]) + 1e4, ONE, True)
    assert (there.chi, there.scale, *there.whole) == pytest.approx((here.chi, here.scale, *here.whole), rel=1e-5)


@pytest.mark.parametrize("weight", [None, "wt"])
def test_the_code_shown_for_cases_with_gaps(study, weight):
    d = with_gaps()
    out = study(d, known=KNOWN, weight=weight).run("cfa", {"factors": [A, B], "gaps": "use"}, items=Q)
    space = run_shown(out.result["code"], d)
    x, sd = space["x"], space["sd"]
    ours = [abs(row["std"]) for row in out.table("Loadings")["rows"]]
    assert [abs(v / sd[i]) for (i, j), v in zip(space["loads"], x)] == pytest.approx(ours, abs=1e-3)


@pytest.mark.parametrize("weight", [None, "wt"])
def test_the_code_shown_gives_the_same_loadings(study, capsys, weight):
    out = study(data("study"), known=KNOWN, weight=weight).run("cfa", {"factors": [A, B], "errors": "q2 with q3"}, items=Q)
    space = run_shown(out.result["code"], data("study"))
    test = out.table("Test of the model")["rows"][0]
    assert space["n"] * space["fit"].fun == pytest.approx(test["chi"] * test["scale"], rel=1e-4)
    assert np.abs(space["fit"].x[:6]) == pytest.approx([abs(x["std"]) for x in out.table("Loadings")["rows"]], abs=1e-3)


def test_which_item_differs_does_not_turn_on_its_units():
    """One item in pence and one as a share of a thousand: the groups' items
    were tested against figures lost in the rounding, and in the wrong order."""
    rng = np.random.default_rng(1)
    trait, group = rng.normal(size=600), np.repeat([0, 1], 300)
    X = np.array([trait * size + 0.8 * rng.normal(size=600) for size in (1, 0.8, 0.9, 0.7, 1.1)]).T
    X[300:, 4] += 0.5 * trait[300:]
    shape = Shape(5, [[0, 1, 2, 3, 4]], [], True)

    def asks(units, level):
        r = Cases(X * units, shape, True, None, group).fit(level)
        found = apart(r)
        return [x["i"] for x in found], [x["chi"] for x in found]

    for level in ("loadings", "starts"):
        (order, chi), (same, figures) = asks(1, level), asks([1, 1e5, 1, 1e-4, 1], level)
        assert same == order and figures == pytest.approx(chi, rel=1e-6)
    assert asks(1, "loadings")[0][0] == 4
