"""Path models (pathways.py and procedures/paths.py), against R's lavaan
(reference/make_paths_reference.R)."""

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import data, run_shown
from test_compare import KNOWN

from tally_engine.datasets import Problem
from tally_engine.factors import analyse, analyse_gaps
from tally_engine.pathways import Flow, Web, effects, improvements, order_of, routes, standardised
from tally_engine.procedures.paths import circle

R = json.loads((Path(__file__).parent / "reference" / "paths_reference.json").read_text())
CHAIN = ["score1", "score2", "score3", "age", "q1"]
#               score1 and 2 and 3 and age and q1 as they are
chain = Web(5, [[0], [1], [2], [3], [4]], real=0, paths=[(0, 3), (0, 4), (1, 0), (1, 3), (2, 1)], ties=[(3, 4)])
ITEMS = ["q1", "q2", "q3", "q4", "q5", "q6", "age", "score1", "score2"]
whole = Web(9, [[0, 1, 2], [3, 4, 5], [6], [7], [8]], pairs=[(1, 4)], real=2, paths=[(1, 0), (1, 2), (3, 1), (3, 2), (4, 1)], ties=[(0, 2), (3, 4)])
WHOLE = ["A", "B", "age", "score1", "score2"]


def cases(names, drop=True):
    d = data("study")
    return (d.dropna(subset=names) if drop else d)[names].to_numpy(dtype=float)


def same(r, ref, items, things, rel=3e-5):
    """Every parameter's value, standard error and standardised value, and the measures of fit."""
    f, std, se = r.model, standardised(r.model), np.sqrt(np.diag(r.cov))
    seen = set()
    for row in ref["rows"]:
        a, b = row["lhs"], row["rhs"]
        if row["op"] == "=~":
            name, value = ("load", items.index(b), things.index(a)), f.L[items.index(b), things.index(a)]
        elif row["op"] == "~":
            name, value = ("path", things.index(a), things.index(b)), f.B[things.index(a), things.index(b)]
        elif a in things and b in things:
            j, k = sorted((things.index(a), things.index(b)))
            name, value = ("factor", j, k), f.P[j, k]
        else:
            i, k = sorted((items.index(a), items.index(b)))
            name, value = ("error", i, k), f.E[i, k]
        assert value == pytest.approx(row["est"], rel=rel, abs=rel), row
        if name in f.at:
            seen.add(name)
            assert se[f.at[name]] == pytest.approx(row["se"], rel=5 * rel), row
        if name in std:
            v, d = std[name]
            assert v == pytest.approx(row["std"], rel=rel, abs=rel), row
            assert math.sqrt(d @ r.cov @ d) == pytest.approx(row["std_se"], rel=5 * rel), row
    assert seen == set(f.names)
    fit, m = ref["fit"], r.measures()
    assert (r.df, r.n) == (fit["df"], fit["ntotal"])
    assert r.chi == pytest.approx(fit["chisq"], rel=1e-6) and r.base == pytest.approx(fit["baseline.chisq"], rel=1e-6)
    assert r.loglik == pytest.approx(fit["logl"], rel=1e-9)
    tail = ".robust" if r.robust else ""
    for ours, theirs in (("cfi", "cfi"), ("tli", "tli"), ("rmsea", "rmsea"), ("lo", "rmsea.ci.lower"), ("hi", "rmsea.ci.upper"), ("close", "rmsea.pvalue")):
        assert m[ours] == pytest.approx(fit[theirs + tail], rel=5 * rel, abs=1e-5), ours
    if r.robust:
        assert r.scale == pytest.approx(fit["chisq.scaling.factor"], rel=rel) and r.p == pytest.approx(fit["pvalue.scaled"], rel=1e-3, abs=1e-12)
    else:
        assert r.p == pytest.approx(fit["pvalue"], rel=1e-5, abs=1e-12) and m["aic"] == pytest.approx(fit["aic"]) and m["bic"] == pytest.approx(fit["bic"])
        assert f.q == fit["npar"] and m["srmr"] == pytest.approx(fit["srmr"], rel=rel)


@pytest.mark.parametrize("robust", [False, True])
def test_variables_as_they_are(robust):
    same(analyse(cases(CHAIN), chain, robust), R["chain_robust" if robust else "chain"], CHAIN, CHAIN)


@pytest.mark.parametrize("robust", [False, True])
def test_factors_that_lead_to_one_another(robust):
    same(analyse(cases(ITEMS), whole, robust), R["whole_robust" if robust else "whole"], ITEMS, WHOLE)


def test_with_a_survey_weight():
    """lavaan takes the scores' plain sum of squares; Tally the n / (n - 1) that survey
    gives a total's variance, as every weighted analysis here does."""
    d = data("study").dropna(subset=ITEMS)
    r, less = analyse(d[ITEMS].to_numpy(dtype=float), whole, True, d["wt"].to_numpy()), (len(d) - 1) / len(d)
    r.cov, r.scale, r.base_scale = r.cov * less, r.scale * less, r.base_scale * less
    same(r, R["whole_weighted"], ITEMS, WHOLE)


def test_cases_with_gaps_count_for_what_they_did_answer():
    d = data("study")
    gone = {"q2": d.id % 5 == 0, "q5": (d.q1 >= 4) & (d.id % 3 == 0), "score1": (d.age > 50) & (d.id % 2 == 0), "age": d.id % 7 == 1}
    was = {k: v.copy() for k, v in gone.items()}
    for name, where in was.items():
        d.loc[where, name] = np.nan
    X = d[ITEMS].dropna(how="all").to_numpy(dtype=float)
    r, ref = analyse_gaps(X, whole, True), R["gaps"]
    f, se = r.model, np.sqrt(np.diag(r.cov))
    for row in ref["rows"]:
        if row["op"] == "~":
            j, k = WHOLE.index(row["lhs"]), WHOLE.index(row["rhs"])
            assert f.B[j, k] == pytest.approx(row["est"], rel=1e-4) and se[f.at[("path", j, k)]] == pytest.approx(row["se"], rel=3e-4), row
    assert r.n == ref["fit"]["ntotal"] and r.df == ref["fit"]["df"]
    assert r.chi == pytest.approx(ref["fit"]["chisq"], rel=1e-5) and r.scale == pytest.approx(ref["fit"]["chisq.scaling.factor"], rel=1e-4)
    assert r.measures()["cfi"] == pytest.approx(ref["fit"]["cfi.robust"], abs=2e-4) and r.measures()["rmsea"] == pytest.approx(ref["fit"]["rmsea.robust"], abs=2e-4)


def test_the_curvature_is_the_slopes_own():
    """Every second slope against the difference of two first ones, away from the answer."""
    C = np.cov(cases(ITEMS).T)
    C /= np.outer(np.sqrt(np.diag(C)), np.sqrt(np.diag(C)))
    rng = np.random.default_rng(3)
    f = analyse(cases(ITEMS), whole, False).model
    sd = np.sqrt(np.diag(f.S))
    at = Flow(whole, f.L * sd[[0, 3, 6, 7, 8]] / sd[:, None], f.P / np.outer(sd[[0, 3, 6, 7, 8]], sd[[0, 3, 6, 7, 8]]), f.E / np.outer(sd, sd), f.B * sd[[0, 3, 6, 7, 8]] / sd[[0, 3, 6, 7, 8]][:, None])
    at = at.moved(rng.normal(0, 0.03, at.q))
    _, inv, W = at.slopes(C)
    H, h = at.curvature(inv, W), 1e-6
    for a in range(at.q):
        step = np.zeros(at.q)
        step[a] = h
        near = (at.moved(step).slopes(C)[0] - at.moved(-step).slopes(C)[0]) / (2 * h)
        assert H[a] == pytest.approx(near, abs=1e-6), at.names[a]


def test_what_would_improve_the_fit():
    for shape, items, things, ref in ((chain, CHAIN, CHAIN, R["mi_chain"]), (whole, ITEMS, WHOLE, R["mi_whole"])):
        ours = {(x["kind"], x["i"], x["j"]): x for x in improvements(analyse(cases(items), shape, False))}
        met = 0
        for row in ref:
            a, b = row["lhs"], row["rhs"]
            key = ("load", items.index(b), things.index(a)) if row["op"] == "=~" and b in items else ("path", things.index(a), things.index(b)) if row["op"] == "~" else ("error", *sorted((items.index(a), items.index(b)))) if a in items and b in items and a not in things and b not in things else None
            if key in ours and (key[0] != "error" or key[1] < 6 and key[2] < 6):
                met += 1
                x = ours[key]
                assert x["mi"] == pytest.approx(row["mi"], rel=1e-3) and x["epc"] == pytest.approx(row["epc"], rel=1e-3) and x["std"] == pytest.approx(row["sepc.all"], rel=1e-3), row
        assert met >= (3 if shape is chain else 19)


def test_indirect_and_total_effects():
    found, every = effects(analyse(cases(ITEMS), whole, True))
    assert every
    ref = {x["lhs"]: x for x in R["effects"]}
    ours = {(WHOLE[x.start], WHOLE[x.end], x.way): x for x in found}
    through, total, from_a = ours[("age", "score1", (2, 1, 3))], ours[("age", "score1", "total")], ours[("A", "score1", (0, 1, 3))]
    for x, name in ((through, "through"), (total, "total"), (from_a, "from_A")):
        assert x.b == pytest.approx(ref[name]["est"], rel=1e-4, abs=1e-7) and x.se == pytest.approx(ref[name]["se"], rel=0.15)        # lavaan's is the delta method's
    for x, name in ((through, "through"), (from_a, "from_A")):
        assert [x.lo, x.hi] == pytest.approx(R["middle"][name], abs=0.03 * x.se)
    assert ("age", "score1", "indirect") not in ours            # one route, so it is the whole of it
    assert ("A", "score1", "total") not in ours                 # and with no path straight there, the total too


def test_routes_and_circles():
    web = Web(5, [[i] for i in range(5)], paths=[(1, 0), (2, 0), (3, 1), (3, 2), (3, 0), (4, 3)])
    assert routes(web, 0, 4) == [(0, 1, 3, 4), (0, 2, 3, 4), (0, 3, 4)] and routes(web, 0, 3) == [(0, 1, 3), (0, 2, 3)] and routes(web, 4, 0) == []
    assert routes(web, 0, 4, most=2) is None
    assert order_of(3, [(1, 0), (2, 1)]) == [0, 1, 2] and order_of(3, [(1, 0), (2, 1), (0, 2)]) is None


# ---------------------------------------------------------------- the dialog

FACTORS = [{"name": "Trust", "items": ["q1", "q2", "q3"]}, {"name": "", "items": ["q4", "q5", "q6"]}]
PATHS = [{"to": "Factor 2", "from": ["Trust", "age"]}, {"to": "score1", "from": ["Factor 2", "age"]}, {"to": "score2", "from": ["Factor 2"]}]
SLOTS = {"items": ["q1", "q2", "q3", "q4", "q5", "q6"], "used": ["age", "score1", "score2"]}


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def test_the_dialog(s):
    r = s.run("path_model", {"factors": FACTORS, "paths": PATHS, "errors": "q2 with q5"}, **SLOTS)
    ref = {(x["lhs"], x["rhs"]): x for x in R["whole_robust"]["rows"] if x["op"] == "~"}
    called, to = {"Trust": "A", "Factor 2": "B"}, None
    rows = r.table("Paths")["rows"]
    assert len(rows) == 5
    for row in rows:
        to = row["to"] or to
        x = ref[(called.get(to, to), called.get(row["from"], row["from"]))]
        assert (row["b"], row["se"], row["std"]) == pytest.approx((x["est"], x["se"], x["std"]), rel=2e-4)
    test = r.table("Test of the model")["rows"][0]
    assert test["chi"] == pytest.approx(R["whole_robust"]["fit"]["chisq.scaled"], rel=1e-4) and test["df"] == R["whole_robust"]["fit"]["df"]
    effects_ = r.table("Indirect and total effects")["rows"]
    assert [x["way"] for x in effects_ if x["pair"] == "age → score1" or not x["pair"]][:2] == ["Through Factor 2", "In all, with the path straight there"]
    assert {x["what"] for x in r.table("What goes together without an arrow")["rows"]} == {"Nothing leads to them", "What else moves them", "Their errors"}
    chart = r.charts()[0]
    assert [x["name"] for x in chart["things"]] == ["Trust", "Factor 2", "age", "score1", "score2"] and [x["factor"] for x in chart["things"]] == [True, True, False, False, False]
    assert len(chart["paths"]) == 5 and "goes with" in r.plain()[0]


def test_a_model_with_nothing_left_to_test(s):
    r = s.run("path_model", {"paths": [{"to": "score1", "from": ["age"]}, {"to": "score2", "from": ["age", "score1"]}]}, used=["age", "score1", "score2"])
    assert "cannot be tested" in r.sentences()[0] and "cannot test it as a whole" in r.plain()[0] and not any("Measures of fit" in t["title"] for t in r.tables())


@pytest.mark.parametrize(("slots", "options", "words"), [
    (SLOTS, {"factors": FACTORS, "paths": []}, "Say what leads to what"),
    (SLOTS, {"factors": FACTORS, "paths": [*PATHS, {"to": "Trust", "from": ["score2"]}]}, "leads to"),
    (SLOTS, {"factors": FACTORS, "paths": [{"to": "score1", "from": ["age"]}]}, "no path to or from"),
    (SLOTS, {"factors": FACTORS, "paths": [*PATHS, {"to": "Worry", "from": ["age"]}]}, "not one of the variables or factors"),
    (SLOTS, {"factors": FACTORS, "paths": [*PATHS, {"to": "score2", "from": ["score2"]}]}, "cannot lead to itself"),
    (SLOTS, {"factors": [{"name": "AGE", "items": SLOTS["items"]}], "paths": [{"to": "score1", "from": ["age", "AGE"]}]}, "Two things in the model"),
    (SLOTS, {"factors": [{"name": "A", "items": SLOTS["items"][:5]}, {"name": "B", "items": ["q6"]}], "paths": PATHS[:0]}, "at least two items"),
    ({**SLOTS, "used": ["q1", "score1"]}, {"paths": [{"to": "score1", "from": ["q1"]}]}, "both boxes"),
    (SLOTS, {"factors": FACTORS, "paths": PATHS, "errors": "q2 with score1"}, "cannot be paired"),
    (SLOTS, {"factors": FACTORS, "paths": PATHS, "errors": "age with score1"}, "has nothing that leads to it"),
    ({}, {}, "Add the variables of the model"),
])
def test_what_is_no_model_is_said_plainly(s, slots, options, words):
    with pytest.raises(Problem) as e:
        s.run("path_model", options, **slots)
    assert words in str(e.value)


def test_a_circle_is_named():
    assert circle(["Trust", "Worry", "age"], [(1, 0), (0, 1), (0, 2)]) in ("Trust leads to Worry and Worry to Trust", "Worry leads to Trust and Trust to Worry")
    said = circle(["a", "b", "c", "d"], [(1, 0), (2, 1), (0, 2), (3, 2)])
    assert sorted(said.replace(" leads", "").replace(" and", ",").split(", ")) == ["a to b", "b to c", "c to a"]


def test_yes_or_no_outcomes_are_said(s):
    r = s.run("path_model", {"paths": [{"to": "satisfied", "from": ["age", "score1"]}]}, used=["age", "score1", "satisfied"])
    assert "logistic" in " ".join(r.notices())


@pytest.mark.parametrize("weight", [None, "wt"])
def test_the_code_shown_gives_the_same_paths(study, capsys, weight):
    r = study(data("study"), known=KNOWN, weight=weight).run("path_model", {"factors": FACTORS, "paths": PATHS, "errors": "q2 with q5"}, **SLOTS)
    space = run_shown(r.result["code"], data("study"))
    test = r.table("Test of the model")["rows"][0]
    assert space["n"] * space["fit"].fun == pytest.approx(test["chi"] * test["scale"], rel=1e-3)
    said, to = capsys.readouterr().out, None
    for row in r.table("Paths")["rows"]:
        to = row["to"] or to
        line = next(x for x in said.splitlines() if x.startswith(f"{row['from']} to {to} "))
        assert float(line.split()[-1]) == pytest.approx(row["b"], abs=2e-3 * max(1, abs(row["b"])))


@pytest.mark.parametrize("gaps", ["out", "use"])
def test_the_units_make_no_difference(study, gaps):
    """An income beside a rating: the robust test's divisor was lost in the
    rounding once the units were far apart."""
    rng = np.random.default_rng(0)
    a = rng.normal(size=500)
    b = 0.5 * a + rng.normal(size=500)
    plain = pd.DataFrame({"a": a, "b": b, "c": 0.3 * b + 0.2 * a + rng.normal(size=500)})
    plain.loc[:20, "a"] = np.nan
    chain = {"paths": [{"to": "b", "from": ["a"]}, {"to": "c", "from": ["b"]}], "gaps": gaps}
    found = []
    for units in ((1, 1, 1), (1e5, 1e-3, 1), (1e9, 1e-6, 1), (1.1e9, 1.3e-6, 7)):
        r = study(plain * units).run("path_model", chain, used=["a", "b", "c"])
        test, fits = r.table("Test of the model")["rows"][0], r.table("Measures of fit")["rows"]
        found.append([test["chi"], test["scale"], *(x["value"] for x in fits[:4]), *(x["mi"] for x in r.table("What would improve the fit most")["rows"]), *(x["std"] for x in r.table("Paths")["rows"]), *(x["b"] / x["se"] for x in r.table("Paths")["rows"])])
    for other in found[1:]:
        assert other == pytest.approx(found[0], rel=1e-6)


def test_words_for_few_cases_and_for_big_models(study):
    rng = np.random.default_rng(0)
    a = rng.normal(size=500)
    b = 0.5 * a + rng.normal(size=500)
    d = pd.DataFrame({"a": a * 1e9, "b": b * 1e-6, "c": 0.3 * b + 0.2 * a + rng.normal(size=500)})
    chain = {"paths": [{"to": "b", "from": ["a"]}, {"to": "c", "from": ["b"]}]}
    r = study(d).run("path_model", chain, used=["a", "b", "c"])        # units a million million apart
    assert "do not fit" in r.plain()[0] and "if a led to c" in " ".join(r.notices()) and "Both of its paths were significant" in r.sentences()[0]
    few = study(d.head(12)).run("path_model", chain, used=["a", "b", "c"])
    assert "too few answers here to say" in few.plain()[0] and "not beyond chance" in few.sentences()[0]
    X = rng.normal(size=(800, 12))
    for j in range(1, 12):
        X[:, j] += 0.4 * X[:, j - 1]
    long = study(pd.DataFrame(X, columns=[f"x{j}" for j in range(12)])).run("path_model", {"paths": [{"to": f"x{j}", "from": [f"x{j - 1}"]} for j in range(1, 12)]}, used=[f"x{j}" for j in range(12)])
    assert not long.charts() and "There is no diagram" in " ".join(long.notices())
    assert len(long.table("Indirect and total")["rows"]) == 55
