"""How sure a mixed model may be with few clusters: degrees of freedom by Satterthwaite's method, checked
against lmerTest, and a GEE's standard errors, checked against clubSandwich."""

import json
from pathlib import Path

import numpy as np
import pytest
import statsmodels.api as sm

from conftest import Study, data
from tally_engine.procedures.predict import cluster_errors

REF = json.loads((Path(__file__).parent / "reference" / "freedom_reference.json").read_text())


@pytest.fixture()
def eight(files):
    d = data("study")
    d = d.loc[d["clinic"] <= 8, ["score1", "score2", "age", "region", "clinic"]].dropna().reset_index(drop=True)
    d["kind"] = d["clinic"] % 2
    d["moved"] = d["score1"] + 3 * np.cos(d["clinic"]) + d["score2"] * np.sin(d["clinic"]) / 5
    assert len(d) == REF["n"]
    return Study(files, d)


@pytest.mark.parametrize("which, options, slots", [
    ("one", {}, {"dependent": ["score1"], "covariates": ["age", "kind"]}),
    ("ml", {"reml": False}, {"dependent": ["score1"], "covariates": ["age", "kind"]}),
    ("slope", {}, {"dependent": ["moved"], "covariates": ["score2", "kind"], "slope": ["score2"]}),
    ("none", {}, {"dependent": ["age"], "covariates": ["score2"]}),
])
def test_few_clusters_have_few_degrees_of_freedom(eight, which, options, slots):
    r = REF[which]
    rows = eight.run("mixed", options, cluster=["clinic"], **slots).table("Fixed effects")["rows"]
    for key, name in (("b", "b"), ("se", "se"), ("df", "df"), ("t", "stat"), ("p", "p")):
        assert [row[name] for row in rows] == pytest.approx(r[key], rel=1e-3), key
    if which == "one":                          # half the clinics are of each kind, so there are about six to go by and not eighty
        assert 3 < rows[2]["df"] < 9 < rows[1]["df"]
        assert rows[2]["hi"] - rows[2]["b"] > 2.2 * rows[2]["se"]


def test_two_predictors_together(eight):
    out = eight.run("mixed", dependent=["score1"], covariates=["kind"], factors=["region"], cluster=["clinic"], together=["kind", "region"])
    row, r = out.table("work together")["rows"][0], REF["both"]
    assert (row["stat"], row["df2"], row["p"]) == pytest.approx((r["f"], r["dfe"], r["pf"]), rel=2e-3)


@pytest.mark.parametrize("which, family, outcome", [("gee", "gaussian", "score1"), ("gee_logit", "logit", "satisfied")])
def test_a_gee_allows_for_how_few_clusters_there_are(study, which, family, outcome):
    rows = study(data("study")).run("gee", {"family": family, "structure": "independence"}, dependent=[outcome], covariates=["age"], factors=["gender"], cluster=["clinic"]).table("Coefficients")["rows"]
    for name in ("b", "se", "p"):
        assert [r[name] for r in rows] == pytest.approx(REF[which][name], rel=1e-6), name


@pytest.mark.parametrize("structure", [sm.cov_struct.Exchangeable(), sm.cov_struct.Autoregressive(grid=True)])
@pytest.mark.parametrize("family", [sm.families.Gaussian(), sm.families.Binomial(), sm.families.Poisson()])
def test_and_whatever_the_working_correlation(structure, family):
    r = np.random.default_rng(1)
    g = np.repeat(np.arange(14), r.integers(3, 12, 14))
    X = np.column_stack([np.ones(len(g)), g % 2, r.normal(size=len(g))])
    fit = sm.GEE((r.random(len(g)) < 0.5).astype(float), X, groups=g, family=family, cov_struct=structure).fit(maxiter=100, cov_type="bias_reduced")
    assert np.sqrt(np.diag(cluster_errors(fit.model, np.asarray(fit.params)))) == pytest.approx(np.asarray(fit.bse), rel=1e-9)


@pytest.mark.parametrize("which, rows, model", [("few", range(5), "reml"), ("few_dl", range(5), "dl"), ("alike", [0, 1, 6], "reml")])
def test_a_meta_analysis_allows_for_how_few_studies_there_are(study, which, rows, model):
    m = study(data("studies").iloc[list(rows)].reset_index(drop=True))
    got = m.run("meta_analysis", {"model": model}, effect=["yi"], se=["sei"]).table("Pooled result")
    row, plain = got["rows"][0], m.run("meta_analysis", {"model": model, "few": False}, effect=["yi"], se=["sei"]).table("Pooled result")["rows"][0]
    for name, there in REF[which].items():
        assert row[name] == pytest.approx(there, rel=1e-4), name
    assert row["df"] == len(rows) - 1 and row["hi"] - row["lo"] > 1.3 * (plain["hi"] - plain["lo"]) and "Without that it would be" in " ".join(got["footnotes"])


def test_two_studies_cannot_say_how_much_studies_differ(study):
    row = study(data("studies").iloc[:2].reset_index(drop=True)).run("meta_analysis", effect=["yi"], se=["sei"]).table("Pooled result")["rows"][0]
    assert not row.get("df") and row["hi"] - row["lo"] < 2
