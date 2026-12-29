"""The ways of handling weighted data, checked against R: strata and
clusters, a domain of the sample, the frequency kind of weight, clustered
standard errors, fixed effects, and weighted multinomial and ordinal models.

R's figures are in reference/design_reference.json, made by
reference/make_design_reference.R. In the made-up study the strata are the
four regions and the clusters are the clinics within each region."""

import json

import numpy as np
import pandas as pd
import pytest

from conftest import HERE, data, figures_only, how_close, same_figures
from tally_engine import survey
from tally_engine.datasets import Problem
from tally_engine.procedures import load_all
from test_compare import KNOWN, close
from test_predict import coefs, same_coefficients

R = json.loads((HERE / "reference" / "design_reference.json").read_text())
DESIGN = {"kind": "survey", "strata": "region", "cluster": "clinic"}


@pytest.fixture()
def sd(study):
    """The study with its weight, strata and clusters on."""
    return study(data("study"), known=KNOWN, weight="wt", design=DESIGN)


def designed(study, df=None, **design):
    return study(data("study") if df is None else df, known=KNOWN, weight="wt", design={"kind": "survey", "strata": None, "cluster": None, **design})


# ---------------------------------------------------------------- means and their intervals

def test_a_mean_follows_the_strata_and_clusters(sd):
    r = R["mean"]
    out = sd.run("descriptives", {"ci": True}, vars=["score1"])
    row = out.tables()[0]["rows"][0]
    assert row["n"] == r["n"]
    for key in ("mean", "se", "sd"):
        close(row[key], r[key])
    close(row["ci_lo"], r["lo"]); close(row["ci_hi"], r["hi"])
    assert "Weighted by wt (strata region, clusters clinic)" in json.dumps(out.result["blocks"])
    assert any("Standard errors follow the sampling design: 4 strata (region) and 118 clusters (clinic)." in n for n in out.notices())
    assert out.result["context"] == {"weight": "wt", "filter": None, "split": [], "strata": "region", "cluster": "clinic"}
    assert out.result["reading"]["design"] == DESIGN and {"wt", "region", "clinic"} <= set(out.result["reading"]["variables"])


def test_the_design_changes_the_standard_error_not_the_estimate(study, sd):
    with_design = sd.run("descriptives", vars=["score1"]).tables()[0]["rows"][0]
    weight_only = study(data("study"), known=KNOWN, weight="wt").run("descriptives", vars=["score1"]).tables()[0]["rows"][0]
    assert with_design["mean"] == pytest.approx(weight_only["mean"], rel=1e-12)
    assert with_design["se"] > 1.2 * weight_only["se"], "clinics differ, so cases from one clinic tell us less than independent ones would"


def test_cases_left_out_are_still_part_of_the_sample(study, sd):
    """A missing value, a filter and a split each leave cases out. Their
    clusters were still drawn, so the standard error is the domain's, which
    is what R gives for subset() of the design."""
    r = R["mean_missing"]
    row = sd.run("descriptives", {"ci": True}, vars=["income"]).tables()[0]["rows"][0]
    assert row["n"] == r["n"]
    close(row["mean"], r["mean"]); close(row["se"], r["se"]); close(row["ci_lo"], r["lo"]); close(row["ci_hi"], r["hi"])
    r = R["mean_filter"]
    filtered = study(data("study"), known=KNOWN, weight="wt", design=DESIGN, filter={"expr": "age >= 30"})
    row = filtered.run("descriptives", {"ci": True}, vars=["score1"]).tables()[0]["rows"][0]
    assert row["n"] == r["n"]
    close(row["mean"], r["mean"]); close(row["se"], r["se"]); close(row["ci_lo"], r["lo"]); close(row["ci_hi"], r["hi"])
    r = R["mean_split"]
    split = study(data("study"), known=KNOWN, weight="wt", design=DESIGN, split=["gender"])
    row = split.run("descriptives", vars=["score1"]).tables()[0]["rows"][0]
    assert row["n"] == r["n"]
    close(row["mean"], r["mean"]); close(row["se"], r["se"])


def test_group_means(sd):
    r = R["mean_by_gender"]
    rows = sd.run("means", vars=["score1"], by=["gender"]).tables()[0]["rows"]
    for row, mean in zip(rows, r["mean"]):
        close(row["mean"], mean)
    rows = sd.run("ttest_independent", vars=["score1"], by=["gender"]).table("by Gender")["rows"]
    for row, mean, se in zip(rows, r["mean"], r["se"]):
        close(row["mean"], mean); close(row["se"], se)


def test_means_with_an_anova_tests_the_weighted_means(sd, study):
    out = sd.run("means", {"anova": True}, vars=["score1"], by=["worry"])
    row, r = out.table("do the groups differ?")["rows"][0], R["anova_oneway"]
    close(row["F"], r["F"]); close(row["p"], r["p"])
    assert (row["df1"], row["df2"]) == (r["df1"], r["df2"])
    assert not any("ANOVA table" in t["title"] for t in out.tables()) and "Unweighted" not in json.dumps(out.result["blocks"])
    one = study(data("study"), known=KNOWN, weight="wt", filter={"expr": "gender = 1"}).run("means", {"anova": True}, vars=["score1"], by=["gender"])
    assert any("only one group" in n for n in one.notices())
    many = study(data("study"), known=KNOWN, weight="wt", design=DESIGN).run("means", {"anova": True}, vars=["score1"], by=["id"])
    assert any("too many groups for so few cases" in n for n in many.notices())


@pytest.mark.parametrize("alone", ["one case each", "one answer each"])
def test_groups_with_no_spread_leave_the_means_without_a_test(study, alone):
    """Nothing says how far two such groups are apart, and F would be made of rounding (PR 359's review)."""
    df = data("study").dropna(subset=["score1"]).reset_index(drop=True)
    df["place"] = np.where(np.arange(len(df)) % 2, "A", "B")
    few = 1 if alone == "one case each" else 6
    for i, name in enumerate(("C", "D")):
        rows = df.index[i * few: (i + 1) * few]
        df.loc[rows, ["place", "score1"]] = [name, 71.3 + i / 3]
    st = study(df, known=KNOWN, weight="wt")
    out = st.run("means", {"anova": True}, vars=["score1"], by=["place"])
    assert len(out.tables()[0]["rows"]) == 5 and any(n.startswith("There is no test of") for n in out.notices())
    chart = next(b["chart"] for b in out.result["blocks"] if b["type"] == "chart")
    assert chart["headline"].startswith("The mean of ")
    if few == 1:                    # left out of a one-way ANOVA, which compares the rest
        rest = st.run("anova_oneway", vars=["score1"], by=["place"])
        assert any(n.startswith("“C” and “D” have only one case each") for n in rest.notices()) and rest.row("Test")["df1"] == 1
        return
    with pytest.raises(Problem, match="Combine small groups first"):
        st.run("anova_oneway", vars=["score1"], by=["place"])


@pytest.mark.parametrize("weight", [None, "wt"])
def test_items_that_cancel_out_are_no_scale(study, weight):
    df = data("study")
    for i in range(1, 5):
        df[f"r{i}"] = 6.1 - df[f"q{i}"] * 1.1
        df[f"p{i}"] = df[f"q{i}"] * 1.1
    st = study(df, known=KNOWN, weight=weight)
    for n in (1, 2, 4):
        with pytest.raises(Problem, match="cancel each other out"):
            st.run("reliability", items=[x for i in range(1, n + 1) for x in (f"p{i}", f"r{i}")])
    # The odd-numbered items cancel out, and the whole scale does not: no split half, the rest as usual.
    row = st.run("reliability", items=["p1", "q2", "r1", "q3"]).table("Reliability")["rows"][0]
    assert row["split"] is None or np.isnan(row["split"])
    assert np.isfinite(row["alpha"]) and row["sd"] > 0


def test_a_crosstabs_headline_follows_its_test(study, sd):
    """Whether or not the test's own table is asked for, and never by a
    group too small to go by (#348)."""
    head = lambda s, options, **slots: next(b["chart"]["headline"] for b in s.run("crosstabs", options, **slots).result["blocks"] if b["type"] == "chart")
    plain = study(data("study"), known=KNOWN)
    for options in ({}, {"chi": False}):
        assert head(plain, options, rows=["satisfied"], cols=["gender"]).startswith("The share answering “"), "p = .001"
        assert head(sd, options, rows=["satisfied"], cols=["gender"]).startswith("No clear difference in "), "p = .071 with the design (R: svychisq)"
        assert head(plain, options, rows=["transport"], cols=["region"]).startswith("No clear difference in ")
    few = data("study").assign(group=lambda d: d["gender"].where(d.index > 4, 3), satisfied=lambda d: d["satisfied"].where(d.index > 4, 1))
    assert "“3”" not in head(study(few), {}, rows=["satisfied"], cols=["group"])


def test_a_tables_headline_gives_both_ends(sd):
    out = sd.run("tables", {"chart": True, "stats": ["mean"]}, rows=["gender"], summary=["score1"])
    chart = next(b["chart"] for b in out.result["blocks"] if b["type"] == "chart")
    assert chart["headline"] == "Mean of score1: from 58.64 for “Women” to 61.43 for “Men”"


@pytest.mark.parametrize("figures, design", [("reliability_design", DESIGN), ("reliability_weighted", None)])
def test_reliability_with_a_survey_weight(study, figures, design):
    out, r = study(data("study"), known=KNOWN, weight="wt", design=design).run("reliability", items=["q1", "q2", "q3", "q4"]), R[figures]
    row = out.table("Reliability")["rows"][0]
    assert row["n"] == r["n"]
    for key in ("alpha", "lo", "hi", "rbar", "mean", "sd"):
        close(row[key], r[key])
    close(row["alpha"], r["svycralpha"])
    for item, rest, without in zip(out.table("What each item adds")["rows"], r["rest"], r["without"]):
        close(item["r"], rest); close(item["alpha"], without)
    assert not any("no weighted form" in n for n in out.notices()) and "Weighted by wt" in json.dumps(out.result["blocks"])


def test_multiple_response_counts_the_cases_that_answered(sd):
    out = sd.run("multiple_response", {"counted": "1"}, vars=["satisfied", "event"])
    n = int((data("study")[["satisfied", "event"]] == 1).any(axis=1).sum())
    assert f"of the {n:,} cases that answered" in json.dumps(out.result, ensure_ascii=False) and f"{n:,} cases gave at least one answer; {600 - n:,} gave none" in json.dumps(out.result)


def test_a_weight_alone_takes_groups_as_domains_of_the_whole_sample(study):
    """With only a weight, each case is its own cluster in one stratum. A
    missing value, a filter, a split and a group leave cases out, but the
    standard error still counts the whole sample, as R's survey package does
    on subset() (#176). Degrees of freedom stay the group's own."""
    sw = study(data("study"), known=KNOWN, weight="wt")
    def check(row, r):
        assert row["n"] == r["n"]
        close(row["mean"], r["mean"]); close(row["se"], r["se"]); close(row["ci_lo"], r["lo"]); close(row["ci_hi"], r["hi"])
    check(sw.run("descriptives", {"ci": True}, vars=["income"]).tables()[0]["rows"][0], R["weighted_missing"])
    filtered = study(data("study"), known=KNOWN, weight="wt", filter={"expr": "age >= 30"})
    check(filtered.run("descriptives", {"ci": True}, vars=["score1"]).tables()[0]["rows"][0], R["weighted_filter"])
    split = study(data("study"), known=KNOWN, weight="wt", split=["gender"])
    check(split.run("descriptives", {"ci": True}, vars=["score1"]).tables()[0]["rows"][0], R["weighted_split"])
    r = R["weighted_by_gender"]
    rows = sw.run("ttest_independent", vars=["score1"], by=["gender"]).table("by Gender")["rows"]
    for row, mean, se in zip(rows, r["mean"], r["se"]):
        close(row["mean"], mean); close(row["se"], se)
    notes = " ".join(sw.run("descriptives", vars=["score1"]).notices())
    assert "sampling design" not in notes, "a weight alone names no strata or clusters to speak of"


# ---------------------------------------------------------------- percentages and tables

def test_a_percentage_and_its_interval(sd):
    r = R["proportion"]
    row = sd.run("frequencies", {"ci": True}, vars=["satisfied"]).tables()[0]["rows"][1]
    close(row["valid_pct"], 100 * r["p"]); close(row["lo"], 100 * r["lo"]); close(row["hi"], 100 * r["hi"])


def test_rao_scott(sd):
    for name, rows, cols in (("rao_scott", "gender", "satisfied"), ("rao_scott_3x2", "worry", "gender")):
        r = R[name]
        rs = sd.run("crosstabs", rows=[rows], cols=[cols]).table("chi-square")["rows"][0]
        close(rs["value"], r["F"]); close(rs["p"], r["p"])
        assert rs["df"] == f"{r['df1']:.2f}, {r['df2']:.1f}"


def test_intervals_on_a_crosstabs_column_percentages(sd, sw, s):
    """Each column is a domain of the sample: R's svyciprop on a subset, on
    the logit scale with the subset's own degrees of freedom. The chart
    draws the same intervals. Without a weight, Wilson's interval."""
    for fixture, name in ((sd, "crosstab_ci_design"), (sw, "crosstab_ci_weighted")):
        out = fixture.run("crosstabs", {"ci": True}, rows=["region"], cols=["gender"])
        rows = out.tables()[0]["rows"]
        lo = [r for r in rows if r["stat"] == "95% CI from" and not r["_total"]]
        hi = [r for r in rows if r["stat"] == "to" and not r["_total"]]
        assert not [r for r in rows if r.get("_total") and r["stat"] in ("95% CI from", "to")], "the Total row's 100% has no interval"
        for j, key in enumerate(["c0", "c1", "total"]):
            for i in range(4):
                close(lo[i][key], 100 * R[name][j][i][0]); close(hi[i][key], 100 * R[name][j][i][1])
        chart = out.charts()[0]
        assert chart["errors"] == [[[lo[i][f"c{j}"], hi[i][f"c{j}"]] for i in range(4)] for j in range(2)]
    plain = s.run("crosstabs", {"ci": True}, rows=["region"], cols=["gender"]).tables()[0]["rows"]
    counts = [r for r in plain if r["stat"] == "Count" and not r["_total"]]
    women = sum(r["c0"] for r in counts)
    from statsmodels.stats.proportion import proportion_confint
    want = proportion_confint(counts[0]["c0"], women, method="wilson")
    got = [r["c0"] for r in plain if r["stat"] in ("95% CI from", "to")][:2]
    close(got[0], 100 * want[0]); close(got[1], 100 * want[1])


# ---------------------------------------------------------------- tests of means

@pytest.mark.parametrize("which", ["sd", "sw", "s"])
def test_row_percentages_have_intervals_and_a_chart_of_their_own(request, which):
    """With only row percentages asked for, each row is a group: its
    intervals and its chart are those of the table turned on its side."""
    s = request.getfixturevalue(which)
    rows = s.run("crosstabs", {"percentages": ["row"], "ci": True}, rows=["gender"], cols=["region"])
    turned = s.run("crosstabs", {"percentages": ["col"], "ci": True}, rows=["region"], cols=["gender"])

    def ends(out, title):
        return {(r["row"], k): v for r in out.table(title)["rows"] if r["stat"] in ("95% CI from", "to") for k, v in r.items() if (k == "total" or k[0] == "c" and k[1:].isdigit()) and v is not None}, [r["stat"] for r in out.table(title)["rows"]]
    a, stats = ends(rows, "gender by region")
    b, _ = ends(turned, "region by gender")
    assert a and sorted(round(v, 9) for v in a.values()) == sorted(round(v, 9) for v in b.values())
    assert stats[1:4] == ["% within Gender", "95% CI from", "to"]
    mine, theirs = rows.charts()[0], turned.charts()[0]
    assert (mine["categories"], mine["series"], mine["errors"], mine["y_label"]) == (theirs["categories"], theirs["series"], theirs["errors"], theirs["y_label"])


def test_t_tests(sd):
    r = R["ttest_one"]
    row = sd.run("ttest_one", {"value": 60}, vars=["score1"]).table("Test against")["rows"][0]
    close(row["t"], r["t"]); assert row["df"] == r["df"]; close(row["p"], r["p"])
    r = R["ttest_independent"]
    row = sd.run("ttest_independent", vars=["score1"], by=["gender"]).table("Test")["rows"][0]
    close(abs(row["t"]), abs(r["t"])); close(row["df"], r["df"]); close(row["p"], r["p"]); close(abs(row["diff"]), abs(r["diff"]))
    r = R["ttest_paired"]
    row = sd.run("ttest_paired", first=["score1"], second=["score2"]).table("Paired differences")["rows"][0]
    close(row["mean"], r["diff"]); close(row["se"], r["se"]); close(row["t"], r["t"]); assert row["df"] == r["df"]; close(row["p"], r["p"])


def test_analysis_of_variance(sd):
    r = R["anova_oneway"]
    row = sd.run("anova_oneway", vars=["score1"], by=["worry"]).table("Test")["rows"][0]
    close(row["F"], r["F"]); close(row["df1"], r["df1"]); close(row["df2"], r["df2"]); close(row["p"], r["p"])
    out = sd.run("anova_factorial", dependent=["score1"], factors=["gender", "worry"])
    rows = out.table("between-subjects")["rows"]
    for row, key in zip(rows, ("gender", "worry", "interaction")):
        r = R["anova_factorial"][key]
        close(row["F"], r["F"]); assert row["df"] == r["df1"]; close(row["p"], r["p"])


# ---------------------------------------------------------------- relationships and models

def test_a_correlation(sd):
    r = R["correlation"]
    rows = sd.run("correlations", vars=["score1", "age"]).tables()[0]["rows"]
    close(rows[0]["age"], r["r"]); close(rows[1]["age"], r["p"])


def test_regressions(sd):
    r = R["regression_linear"]
    out = sd.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    same_coefficients(coefs(out), r)
    fit = out.table("Model summary")["rows"][0]
    assert fit["df2"] == r["df"] == r["overall"]["df2"]
    close(fit["F"], r["overall"]["F"]); close(fit["p"], r["overall"]["p"])
    # Fitted by repeated steps, so five figures, as for the same models elsewhere in the tests.
    same_coefficients(coefs(sd.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], factors=["gender"])), R["regression_logistic"], rel=1e-5)
    same_coefficients(coefs(sd.run("glm", {"family": "poisson"}, dependent=["visits"], covariates=["age"], factors=["gender"])), R["glm_poisson"], rel=1e-5)
    same_coefficients(coefs(sd.run("glm", {"family": "gamma"}, dependent=["income"], covariates=["age"], factors=["gender"])), R["glm_gamma"], rel=1e-5)
    r = R["moderation"]
    row = sd.run("moderation", x=["age"], w=["income"], y=["score1"]).row("Model", term="Interaction")
    close(row["b"], r["b"]); close(row["se"], r["se"]); close(row["stat"], r["stat"]); close(row["p"], r["p"])


# ---------------------------------------------------------------- other designs

def test_strata_alone_and_clusters_alone(study):
    for name, design in (("strata_only", {"strata": "region"}), ("clusters_only", {"cluster": "clinic"})):
        r = R[name]
        s = designed(study, **design)
        close(s.run("descriptives", vars=["score1"]).tables()[0]["rows"][0]["se"], r["se"])
        same_coefficients(coefs(s.run("regression_linear", dependent=["score1"], covariates=["age"], factors=["gender"])), r["regression"])


def test_a_stratum_with_one_cluster_is_measured_about_nought(study):
    r = R["lonely"]
    df = data("study")
    df["stratum2"] = np.where((df["region"] == 1) & (df["clinic"] == 7), 9, df["region"])
    s = designed(study, df, strata="stratum2", cluster="clinic")
    out = s.run("descriptives", vars=["score1"])
    close(out.tables()[0]["rows"][0]["se"], r["se"])
    assert any("1 stratum has a single cluster, so its spread is measured about nought" in n for n in out.notices())
    same_coefficients(coefs(s.run("regression_linear", dependent=["score1"], covariates=["age"], factors=["gender"])), r["regression"])


def test_every_weighted_analysis_runs_with_a_design_and_none_loses_it(sd):
    """Each analysis that uses a survey weight is run with strata and
    clusters on, with its options turned up. One that worked a standard
    error out from plain weights would stop (survey.expects_design)."""
    runs = {
        "frequencies": ({"ci": True, "statistics": True}, {"vars": ["worry", "score1"]}),
        "descriptives": ({"stats": ["n", "mean", "se", "sd", "median", "skew", "kurtosis"], "ci": True}, {"vars": ["score1", "income"]}),
        "chart": ({"ci": True, "table": True}, {"show": ["score1"], "along": ["region"], "colour": ["gender"]}),
        "explore": ({"extremes": True}, {"vars": ["score1"], "by": ["gender"]}),
        "crosstabs": ({"percentages": ["row", "col", "total"], "expected": True, "residuals": True, "measures": ["nominal", "ordinal", "risk", "agreement"]}, {"rows": ["gender"], "cols": ["satisfied"], "layer": ["worry"]}),
        "tables": ({"stats": ["count", "colpct", "rowpct", "mean", "median", "sd"]}, {"rows": ["gender"], "cols": ["worry"], "summary": ["score1"]}),
        "multiple_response": ({"counted": "5"}, {"vars": ["q1", "q2", "q3"], "by": ["gender"]}),
        "summary_table": ({}, {"vars": ["age", "income", "q1", "satisfied"], "by": ["gender"]}),
        "question_grid": ({"ci": True, "compare": "both"}, {"vars": ["q1", "q2", "q3"], "by": ["gender"]}),
        "yes_share": ({"target": 60}, {"vars": ["satisfied", "event"], "by": ["gender"]}),
        "net_score": ({}, {"vars": ["q1", "q2", "q3"], "by": ["gender"]}),
        "careless": ({"run": 3}, {"vars": ["q1", "q2", "q3"], "time": ["age"]}),
        "wave_change": ({}, {"vars": ["q1", "q2", "score1"], "by": ["worry"]}),
        "means": ({"anova": True}, {"vars": ["score1"], "by": ["gender", "worry"]}),
        "ttest_one": ({"value": 60}, {"vars": ["score1", "score2"]}),
        "ttest_independent": ({}, {"vars": ["score1", "score2"], "by": ["gender"]}),
        "ttest_paired": ({}, {"first": ["score1"], "second": ["score2"]}),
        "paired_change": ({}, {"first": ["q1", "score1"], "second": ["q2", "score2"]}),
        "equivalence_independent": ({"margin": 0.5}, {"vars": ["score1", "score2"], "by": ["gender"]}),
        "equivalence_paired": ({"margin": 0.5}, {"first": ["score1"], "second": ["score2"]}),
        "anova_oneway": ({"posthoc": "bonferroni"}, {"vars": ["score1"], "by": ["worry"]}),
        "anova_factorial": ({"interactions": True, "emm": True, "posthoc": True}, {"dependent": ["score1"], "factors": ["gender", "worry"], "covariates": ["age"]}),
        "correlations": ({}, {"vars": ["score1", "score2", "age"]}),
        "key_drivers": ({}, {"dependent": ["score1"], "covariates": ["age", "score2"], "factors": ["worry"]}),
        "regression_linear": ({"diagnostics": True}, {"dependent": ["score1"], "covariates": ["age", "income"], "factors": ["gender", "worry"]}),
        "regression_logistic": ({}, {"dependent": ["satisfied"], "covariates": ["age"], "factors": ["gender"]}),
        "glm": ({"family": "poisson"}, {"dependent": ["visits"], "covariates": ["age"], "factors": ["gender"]}),
        "moderation": ({}, {"x": ["age"], "w": ["income"], "y": ["score1"], "covariates": ["score2"]}),
        "cfa": ({}, {"items": ["q1", "q2", "q3"]}),
        "path_model": ({"paths": [{"to": "Factor 1", "from": ["age"]}, {"to": "score1", "from": ["Factor 1", "age"]}]}, {"items": ["q1", "q2", "q3"], "used": ["age", "score1"]}),
        "reliability": ({"reverse": "q4", "chart": True}, {"items": ["q1", "q2", "q3", "q4"]}),
        "latent_class": ({"most": 3}, {"vars": ["q1", "q2", "q3", "satisfied"]}),
        "correspondence": ({}, {"row": ["region"], "column": ["worry"]}),
        "regression_multinomial": ({"reference": "Walk"}, {"dependent": ["transport"], "covariates": ["age"], "factors": ["gender"]}),
        "regression_ordinal": ({"link": "probit"}, {"dependent": ["worry"], "covariates": ["age"], "factors": ["gender"]}),
    }
    surveyed = {p.id for p in load_all().values() if p.weights == "survey"}
    assert surveyed <= set(runs), f"add {sorted(surveyed - set(runs))} to this test"
    for proc, (options, slots) in runs.items():
        out = sd.run(proc, options, **slots)
        assert out.tables(), proc
        assert not any("was not used" in n for n in out.notices()), proc
    # And the guard itself: plain weights reaching an estimate while a design is expected.
    token = survey.expects_design.set(True)
    try:
        with pytest.raises(RuntimeError, match="without the file's sampling design"):
            survey.mean_se(np.arange(5.0), np.ones(5))
    finally:
        survey.expects_design.reset(token)


def test_an_analysis_with_no_weighted_form_says_the_design_was_not_used(sd):
    out = sd.run("mann_whitney", vars=["score1"], by=["gender"])
    assert any("the weight (wt) was not used here, nor the strata and clusters" in n for n in out.notices())
    assert out.result["context"]["weight"] is None and "strata" not in out.result["context"]


# ---------------------------------------------------------------- the frequency kind of weight

FREQUENCY_RUNS = [
    ("frequencies", {"ci": True, "statistics": True}, {"vars": ["worry", "score1"]}),
    ("descriptives", {"stats": ["n", "mean", "se", "sd", "median", "skew", "kurtosis"], "ci": True}, {"vars": ["score1", "income"]}),
    ("explore", {}, {"vars": ["score1"], "by": ["gender"]}),
    ("summary_table", {}, {"vars": ["age", "income", "q1", "satisfied"], "by": ["gender"]}),
    ("chart", {"ci": True, "table": True}, {"show": ["score1"], "along": ["region"], "colour": ["gender"]}),
    ("chart", {"ci": True, "table": True}, {"show": ["worry"], "along": ["region"]}),
    ("crosstabs", {"measures": ["nominal", "ordinal", "risk"]}, {"rows": ["gender"], "cols": ["satisfied"]}),
    ("means", {"anova": True}, {"vars": ["score1"], "by": ["gender"]}),
    ("ttest_one", {"value": 60}, {"vars": ["score1"]}),
    ("ttest_independent", {}, {"vars": ["score1"], "by": ["gender"]}),
    ("ttest_paired", {}, {"first": ["score1"], "second": ["score2"]}),
    ("equivalence_independent", {"margin": 0.4}, {"vars": ["score1"], "by": ["gender"]}),
    ("equivalence_paired", {"margin": 2, "units": "raw"}, {"first": ["score1"], "second": ["score2"]}),
    ("anova_oneway", {"posthoc": "tukey"}, {"vars": ["score1"], "by": ["region"]}),
    ("anova_factorial", {}, {"dependent": ["score1"], "factors": ["gender", "worry"]}),
    ("anova_repeated", {}, {"measures": ["score1", "score2", "score3"]}),
    ("correlations", {}, {"vars": ["score1", "score2", "age"]}),
    ("correlations", {"method": "spearman"}, {"vars": ["score1", "age"]}),
    ("partial_correlation", {}, {"vars": ["score1", "score2"], "controls": ["age"]}),
    ("regression_linear", {}, {"dependent": ["score1"], "covariates": ["age", "income"], "factors": ["gender"]}),
    ("regression_logistic", {}, {"dependent": ["satisfied"], "covariates": ["age"], "factors": ["gender"]}),
    ("regression_multinomial", {}, {"dependent": ["transport"], "covariates": ["age"], "factors": ["gender"]}),
    ("regression_ordinal", {}, {"dependent": ["worry"], "covariates": ["age"], "factors": ["gender"]}),
    ("glm", {"family": "poisson"}, {"dependent": ["visits"], "covariates": ["age"], "factors": ["gender"]}),
    ("mann_whitney", {}, {"vars": ["score1"], "by": ["gender"]}),
    ("kruskal_wallis", {}, {"vars": ["score1"], "by": ["region"]}),
    ("wilcoxon", {}, {"first": ["score1"], "second": ["score2"]}),
    ("chisquare_gof", {}, {"vars": ["region"]}),
    ("reliability", {}, {"items": ["q1", "q2", "q3"]}),
    ("factor", {"count": "fixed", "n": 2}, {"vars": ["q1", "q2", "q3", "q4", "q5", "q6"]}),
    ("latent_class", {"most": 3}, {"vars": ["q1", "q2", "q3"]}),
    ("kmeans", {"k": 3, "seed": 5}, {"vars": ["q1", "q2", "q3"]}),
    ("kaplan_meier", {}, {"time": ["time"], "event": ["event"], "by": ["gender"]}),
    ("cox", {}, {"time": ["time"], "event": ["event"], "covariates": ["age"], "factors": ["gender"]}),
]


def counted(df: pd.DataFrame) -> pd.DataFrame:
    return df.assign(k=(df["id"] % 3) + 1)


def test_a_frequency_weight_gives_what_the_written_out_file_gives(study):
    """Each case counted k times is the file with each case written k times.
    So every analysis, the ones with no survey-weighted form too, must give
    the same blocks for the two, bar the line that says a weight is on."""
    df = counted(data("study"))
    weighted = study(df, known=KNOWN, weight="k", design={"kind": "frequency", "strata": None, "cluster": None})
    written_out = study(df.loc[df.index.repeat(df["k"])].reset_index(drop=True), known=KNOWN)
    assert len(written_out.files.read_frame(written_out.meta)) == int(df["k"].sum()) == 1200
    for proc, options, slots in FREQUENCY_RUNS:
        a, b = weighted.run(proc, options, **slots), written_out.run(proc, options, **slots)
        said = [x for x in a.result["blocks"] if not (x["type"] == "notice" and "frequency weight" in x["text"])]
        assert len(said) == len(a.result["blocks"]) - 1, f"{proc}: the result says a frequency weight is on"
        assert (why := same_figures(figures_only(said, "subtitle"), figures_only(b.result["blocks"], "subtitle"), **how_close(proc, b.result["blocks"]))) is None, f"{proc}: {why}"
        charts = [x["chart"] for x in said if x["type"] == "chart"]
        assert all(c["subtitle"] == "cases counted by k" for c in charts) and not any("subtitle" in x["chart"] for x in b.result["blocks"] if x["type"] == "chart"), f"{proc}: each chart says how its cases were counted"
        assert a.result["context"]["weight"] == "k" and a.result["context"]["kind"] == "frequency"
        assert a.result["reading"]["design"] == {"kind": "frequency", "strata": None, "cluster": None}
    # A split file, and a variable saved from an analysis, with labels that now repeat.
    weighted.meta["split"] = ["gender"]; weighted.files.write_meta(weighted.meta)
    written_out.meta["split"] = ["gender"]; written_out.files.write_meta(written_out.meta)
    a, b = weighted.run("descriptives", vars=["score1"]), written_out.run("descriptives", vars=["score1"])
    assert json.dumps(figures_only(a.result["blocks"][1:], "subtitle"), sort_keys=True) == json.dumps(figures_only(b.result["blocks"], "subtitle"), sort_keys=True)
    weighted.meta["split"] = []; weighted.files.write_meta(weighted.meta)
    kept = weighted.run_keeping("kmeans", {"k": 3, "seed": 5, "save": True}, vars=["q1", "q2", "q3"])
    saved = weighted.files.read_frame(weighted.files.read_meta(weighted.meta["id"]))
    assert kept.result["saved"] == ["Cluster"] and len(saved) == 600 and saved["Cluster"].notna().sum() == df[["q1", "q2", "q3"]].notna().all(axis=1).sum()


def test_a_frequency_weight_must_be_whole_numbers_and_a_sane_size(study):
    s = study(data("study"), known=KNOWN, weight="wt", design={"kind": "frequency", "strata": None, "cluster": None})
    with pytest.raises(Exception, match="frequency weight, where 3 means three identical cases, but it holds fractions"):
        s.run("descriptives", vars=["score1"])
    big = study(data("study").assign(k=10_000), known=KNOWN, weight="k", design={"kind": "frequency", "strata": None, "cluster": None})
    with pytest.raises(Exception, match="stands for 6,000,000 cases"):
        big.run("descriptives", vars=["score1"])


# ---------------------------------------------------------------- clustered standard errors

@pytest.fixture()
def s(study):
    """The study with no weight."""
    return study(data("study"), known=KNOWN)


@pytest.fixture()
def sw(study):
    """The study with its weight and no strata or clusters."""
    return study(data("study"), known=KNOWN, weight="wt")


def test_clustered_standard_errors(s):
    r = R["cluster_linear"]
    plain = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    out = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], cluster=["clinic"])
    same_coefficients(coefs(out), r)
    for a, b in zip(coefs(out), coefs(plain)):
        assert a["b"] == pytest.approx(b["b"], rel=1e-12) and a["se"] != pytest.approx(b["se"], rel=1e-3), "the same line, a different standard error"
    fit = out.table("Model summary")["rows"][0]
    assert fit["df2"] == r["clusters"] - 1 == 29
    close(fit["F"], r["overall"]["F"]); close(fit["p"], r["overall"]["p_F"]); close(fit["r2"], plain.table("Model summary")["rows"][0]["r2"])
    notes = " ".join(out.table("Coefficients")["footnotes"])
    assert "Standard errors are clustered by clinic (30 clusters)" in notes and "vce(cluster)" in notes
    assert "ANOVA" not in [t["title"] for t in out.tables()], "sums of squares belong to the plain model"
    # Fitted by repeated steps, so five figures.
    r = R["cluster_logistic"]
    out = s.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], factors=["gender"], cluster=["clinic"])
    same_coefficients(coefs(out), r, rel=1e-5)
    test = out.table("Model test")["rows"][0]
    close(test["chi"], r["overall"]["chi"], 1e-5); close(test["p"], r["overall"]["p_chi"], 1e-4); assert test["df"] == 3
    same_coefficients(coefs(s.run("glm", {"family": "poisson"}, dependent=["visits"], covariates=["age"], factors=["gender"], cluster=["clinic"])), R["cluster_poisson"], rel=1e-5)
    same_coefficients(coefs(s.run("glm", {"family": "gamma"}, dependent=["income"], covariates=["age"], factors=["gender"], cluster=["clinic"])), R["cluster_gamma"], rel=1e-5)
    with pytest.raises(Exception, match="negative binomial model here does not take a cluster"):
        s.run("glm", {"family": "negbin"}, dependent=["visits"], covariates=["age"], cluster=["clinic"])
    with pytest.raises(Exception, match="is the outcome, so it cannot also be a cluster"):
        s.run("regression_linear", dependent=["score1"], covariates=["age"], cluster=["score1"])


def test_robust_standard_errors(s, sw, sd, study):
    """HC3, the standard errors a country-level model is reported with:
    lm, then sandwich::vcovHC(type = "HC3"). The line itself does not move."""
    r = R["hc3_linear"]
    plain = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    out = s.run("regression_linear", {"robust": True}, dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    same_coefficients(coefs(out), r)
    for a, b in zip(coefs(out), coefs(plain)):
        assert a["b"] == pytest.approx(b["b"], rel=1e-12) and a["se"] != b["se"], "the same line, a different standard error"
    fit, usual = out.table("Model summary")["rows"][0], plain.table("Model summary")["rows"][0]
    assert fit["df1"] == r["overall"]["df1"] == 3 and fit["df2"] == r["overall"]["df2"] == 568
    close(fit["F"], r["overall"]["F"]); close(fit["p"], r["overall"]["p_F"]); close(fit["r2"], usual["r2"])
    notes = " ".join(out.table("Coefficients")["footnotes"])
    assert "robust to an uneven spread of the errors (HC3" in notes and "vcovHC" in notes
    assert "ANOVA" not in [t["title"] for t in out.tables()], "sums of squares belong to the plain model"
    assert "HC3" not in " ".join(plain.table("Coefficients")["footnotes"] + plain.notices()), "said only when asked for"
    # A weight, a cluster and fixed effects each bring standard errors of their own, and say so.
    for study_, extra, why in ((sw, {}, "weight"), (s, {"cluster": ["clinic"]}, "cluster"), (s, {"fixed": ["region"]}, "fixed effects")):
        other = study_.run("regression_linear", {"robust": True}, dependent=["score1"], covariates=["age", "income"], factors=["gender"], **extra)
        said = [n for n in other.notices() if "standard errors were not used" in n]
        assert len(said) == 1 and why in said[0], why
        assert "HC3" not in " ".join(other.table("Coefficients")["footnotes"])
    assert sd.run("regression_linear", {"robust": True}, dependent=["score1"], covariates=["age"]).table("Coefficients")["rows"]
    # One case with a category to itself has the whole say over its coefficient: no HC3 there.
    frame = data("study").copy()
    frame["lone"] = 0
    frame.loc[frame.index[0], "lone"] = 1
    with pytest.raises(Exception, match="robust standard errors cannot be worked out"):
        study(frame, known=KNOWN).run("regression_linear", {"robust": True}, dependent=["score1"], covariates=["age", "lone"])


def test_two_groups_compared_on_effective_sample_sizes(s, sw):
    """The two-proportion z-test many survey reports use. Without a weight it
    is R's prop.test(correct = FALSE); with one, each group counts for its
    effective sample size."""
    def lines(out):
        return out.table("satisfied by Gender: groups compared")["rows"]
    r = R["house_plain"]
    out = s.run("crosstabs", {"compare": True}, rows=["satisfied"], cols=["gender"])
    yes = [x for x in lines(out) if x["answer"] == "1"][0]
    assert (yes["first"], yes["second"]) == ("Women", "Men")
    close(yes["p1"], 100 * r["p1"]); close(yes["p2"], 100 * r["p2"]); close(yes["diff"], 100 * (r["p1"] - r["p2"]))
    close(yes["z"], r["z"]); close(yes["p"], r["p"]); close(yes["z"] ** 2, r["prop_test"]["chi"]); close(yes["p"], r["prop_test"]["p"])
    no = [x for x in lines(out) if x["answer"] == "0"][0]
    close(no["z"], -r["z"])
    assert "effective sample size" not in " ".join(out.table("satisfied by Gender: groups compared")["footnotes"])
    assert not [t for t in s.run("crosstabs", rows=["satisfied"], cols=["gender"]).tables() if "groups compared" in t["title"]], "only when asked for"
    # With a weight on, the shares are weighted and each group counts for its effective sample size.
    r = R["house_weighted"]
    out = sw.run("crosstabs", {"compare": True}, rows=["satisfied"], cols=["gender"])
    yes = [x for x in lines(out) if x["answer"] == "1"][0]
    close(yes["p1"], 100 * r["p1"]); close(yes["p2"], 100 * r["p2"]); close(yes["z"], r["z"]); close(yes["p"], r["p"])
    bases = {x["stat"]: x for x in out.table("satisfied by Gender")["rows"] if x["row"] == "Base"}
    close(bases["Effective n"]["c0"], r["n1"]); close(bases["Effective n"]["c1"], r["n2"])
    notes = " ".join(out.table("satisfied by Gender: groups compared")["footnotes"])
    assert "effective sample size" in notes and "No adjustment is made for the 2 comparisons" in notes
    # Four groups make six pairs for each answer; South against West is one of them.
    r = R["house_weighted_regions"]
    out = sw.run("crosstabs", {"compare": True}, rows=["satisfied"], cols=["region"])
    rows = out.table("satisfied by Region: groups compared")["rows"]
    assert len(rows) == 2 * 6
    pair = [x for x in rows if x["answer"] == "1" and (x["first"], x["second"]) == ("South", "West")][0]
    close(pair["z"], r["z"]); close(pair["p"], r["p"])
    # The groups are the rows when the percentages run within rows.
    turned = sw.run("crosstabs", {"compare": True, "percentages": ["row"]}, rows=["region"], cols=["satisfied"])
    pair = [x for x in turned.table("Region by satisfied: groups compared")["rows"] if x["answer"] == "1" and (x["first"], x["second"]) == ("South", "West")][0]
    close(pair["z"], r["z"])
    # More than six groups is more pairs than anyone reads.
    many = s.run("crosstabs", {"compare": True}, rows=["satisfied"], cols=["clinic"])
    assert not [t for t in many.tables() if "groups compared" in t["title"]]
    assert any("not compared pair by pair" in n and "30 groups" in n for n in many.notices())


def higher_by(values, ps, factor=1):
    """The letters R's figures give: ps holds each pair's p, group 2 against 1, 3 against 1 and so on."""
    from itertools import combinations

    found = [set() for _ in values]
    for (a, b), p in zip(combinations(range(len(values)), 2), ps):
        if p * factor < 0.05:
            hi, lo = (a, b) if values[a] > values[b] else (b, a)
            found[hi].add("ABCDE"[lo])
    return [", ".join(sorted(f)) for f in found]


def test_letters_name_the_columns_a_figure_is_higher_than(s, sw):
    """As SPSS's custom tables mark columns, held to R's pairwise.prop.test and pairwise.t.test."""
    from tally_engine.procedures.describe import shares_p

    r = R["letters"]
    def letters(out, title, row, stat="Higher than"):
        table = out.table(title)
        line = next(x for x in table["rows"] if str(x.get("row", x.get("option"))) == row and x["stat"] == stat)
        return [line[c["key"]] for c in table["columns"] if c["key"][1:].isdigit()]
    plain, adjusted = higher_by(r["share"], r["plain"]), higher_by(r["share"], r["bonferroni"])
    assert plain == ["", "", "A, B", "A, B, C", "A, B, C"] and adjusted == ["", "", "", "A, B", "A, B, C"], "the figures tell the two apart"

    slots = {"rows": ["q1"], "cols": ["q2"]}
    out = s.run("crosstabs", {"letters": "plain"}, **slots)
    assert letters(out, "q1 by q2", "4") == plain
    table = out.table("q1 by q2")
    assert [c["label"] for c in table["columns"]][2:] == ["1 (A)", "2 (B)", "3 (C)", "4 (D)", "5 (E)", "Total"]
    assert not [x for x in table["rows"] if x["row"] == "Total" and x["stat"] == "Higher than"]
    assert any("No adjustment is made for the 10 pairs" in f for f in table["footnotes"])
    out = s.run("crosstabs", {"letters": "bonferroni"}, **slots)
    assert letters(out, "q1 by q2", "4") == adjusted
    assert any("adjusted for the 10 pairs" in f for f in out.table("q1 by q2")["footnotes"])
    # The groups are the rows when the percentages run within rows, and so are the letters.
    turned = s.run("crosstabs", {"letters": "bonferroni", "percentages": ["row"]}, rows=["q2"], cols=["q1"]).table("q2 by q1")
    marked = [x for x in turned["rows"] if x["stat"] == "Higher than"]
    assert [x["row"] for x in marked] == ["1 (A)", "2 (B)", "3 (C)", "4 (D)", "5 (E)"] and [x["c3"] for x in marked] == adjusted
    # They sit under the percentages they compare: with both kinds on show, the columns'.
    both = s.run("crosstabs", {"letters": "bonferroni", "percentages": ["row", "col", "total"], "residuals": True, "ci": True}, **slots)
    assert letters(both, "q1 by q2", "4") == adjusted
    assert [x["stat"] for x in both.table("q1 by q2")["rows"] if x["row"] == "4"][:5] == ["Count", "% within q1", "% within q2", "Higher than", "95% CI from"], "each under what it is for"
    for kinds in ([], ["total"]):
        neither = s.run("crosstabs", {"letters": "bonferroni", "percentages": kinds}, **slots)
        assert not [x for x in neither.table("q1 by q2")["rows"] if x["stat"] == "Higher than"] and any("Tick one of them" in n for n in neither.notices())
    # With a weight on, each group counts for its effective sample size.
    out = sw.run("crosstabs", {"letters": "bonferroni"}, **slots)
    line = next(x for x in out.table("q1 by q2")["rows"] if x["row"] == "4" and x["stat"].startswith("% within"))
    share = [line[f"c{j}"] / 100 for j in range(5)]
    size = [next(x for x in out.table("q1 by q2")["rows"] if x["stat"] == "Effective n")[f"c{j}"] for j in range(5)]
    p = shares_p(share, size)
    for (a, b), want in zip([(a, b) for a in range(5) for b in range(a + 1, 5)], r["weighted"]):
        close(p[a, b], want); close(p[b, a], want)
    assert letters(out, "q1 by q2", "4") == higher_by(share, r["weighted"], 10)
    assert any("effective sample size" in f and "strata and clusters are not" in f for f in out.table("q1 by q2")["footnotes"])

    # Tables: the same letters under column percentages, and Welch's t under means, all the cases together included.
    out = s.run("tables", {"letters": "bonferroni", "stats": ["count", "colpct"]}, rows=["q1"], cols=["q2"])
    assert letters(out, "q1 and q2", "4") == adjusted
    assert not [x for x in out.table("q1 and q2")["rows"] if x["row"] == "Total" and x["stat"] == "Higher than"]
    for how, ps in (("plain", r["welch"]), ("bonferroni", r["welch_bonferroni"])):
        out = s.run("tables", {"letters": how, "stats": ["mean"], "chart": True}, rows=["gender"], cols=["region"], summary=["score1"])
        assert letters(out, "score1 by", "Total") == higher_by(r["means"], ps)
        assert len(out.charts()) == 1 and "Welch" in " ".join(out.table("score1 by")["footnotes"])
    assert any("tick Column % or Mean" in n for n in s.run("tables", {"letters": "plain", "stats": ["count"]}, rows=["q1"], cols=["q2"]).notices())

    # A question with several answers: the share of each group choosing each option.
    out = s.run("multiple_response", {"letters": "plain", "counted": "4"}, vars=["q1", "q4", "q5"], by=["gender"])
    table = out.table("% of cases choosing each option, by")
    assert [c["label"] for c in table["columns"]][1:] == ["Women", "Men"] and "No group has a higher figure" in " ".join(table["footnotes"]), "with nothing to mark there are no letters"
    # More groups than letters.
    many = s.run("crosstabs", {"letters": "plain"}, rows=["satisfied"], cols=["clinic"])
    assert any("30 groups" in n and "26 letters" in n for n in many.notices())
    assert not [x for x in many.tables()[0]["rows"] if x["stat"] == "Higher than"]
    assert not [x for x in s.run("crosstabs", **slots).tables()[0]["rows"] if x["stat"] == "Higher than"], "only when asked for"


def test_a_weight_with_the_models_own_cluster(sw):
    """The file has a weight alone; the model names its clusters. That is
    svyglm on svydesign(ids = ~clinic, weights = ~wt)."""
    out = sw.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], cluster=["clinic"])
    same_coefficients(coefs(out), R["weighted_cluster_linear"])
    assert out.table("Model summary")["rows"][0]["df2"] == 30 - 1 - 4 + 1
    notes = " ".join(out.table("Coefficients")["footnotes"])
    assert "Standard errors follow the sampling design: 30 clusters (clinic)." in notes and "svyglm" in notes
    assert sum("Standard errors follow the sampling design" in n for n in out.notices()) == 0, "said once, in the table's notes"
    assert "clinic" in out.result["reading"]["variables"]
    same_coefficients(coefs(sw.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], factors=["gender"], cluster=["clinic"])), R["weighted_cluster_logistic"], rel=1e-5)


def test_a_models_own_cluster_no_finer_than_the_strata_sets_them_aside(study):
    """A survey wave can have its countries as strata, and a pooled model is
    clustered by country. One cluster to a stratum would leave nothing to
    measure the spread by, so the strata stand aside for that model, which
    is then svyglm on svydesign(ids = ~clinic, weights = ~wt): the figures R
    gave for a weight with the model's own cluster."""
    s = study(data("study"), known=KNOWN, weight="wt", design={"kind": "survey", "strata": "clinic", "cluster": None})
    out = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], cluster=["clinic"])
    same_coefficients(coefs(out), R["weighted_cluster_linear"])
    assert out.table("Model summary")["rows"][0]["df2"] == 30 - 1 - 4 + 1
    notes = " ".join(out.table("Coefficients")["footnotes"])
    assert "Standard errors follow the sampling design: 30 clusters (clinic)." in notes and "strata (clinic) are set aside for this model" in notes and "30 strata" not in notes
    same_coefficients(coefs(s.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], factors=["gender"], cluster=["clinic"])), R["weighted_cluster_logistic"], rel=1e-5)
    # Everything else on the file goes on following its strata: the same model without a cluster of its own,
    # and a mean, whose standard error is not the one the weight alone gives.
    plain = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    assert "30 strata (clinic)" in " ".join(plain.notices() + [f for t in plain.tables() for f in t["footnotes"]]) and "set aside" not in str(plain.result)
    alone = study(data("study"), known=KNOWN, weight="wt")
    a, b = s.run("descriptives", vars=["score1"]).tables()[0]["rows"][0], alone.run("descriptives", vars=["score1"]).tables()[0]["rows"][0]
    assert a["mean"] == pytest.approx(b["mean"], rel=1e-12) and a["se"] != pytest.approx(b["se"], rel=1e-3)
    # Clusters finer than the strata are a proper design, and the strata stay.
    nested = study(data("study"), known=KNOWN, weight="wt", design={"kind": "survey", "strata": "region", "cluster": None})
    kept = " ".join(nested.run("regression_linear", dependent=["score1"], covariates=["age"], cluster=["clinic"]).table("Coefficients")["footnotes"])
    assert "strata (region)" in kept and "set aside" not in kept


# ---------------------------------------------------------------- fixed effects

def rows_of(out, *terms):
    return [out.row("Coefficients", term=t) for t in terms]


def test_fixed_effects_in_a_linear_model(s, sw, sd):
    r = R["fixed_linear"]
    out = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], fixed=["clinic"])
    same_coefficients(coefs(out), r)
    assert [x["term"] for x in coefs(out)] == ["Gender: Men", "age", "income"], "the clinics' intercepts are fitted and not listed"
    fit = out.table("Model summary")["rows"][0]
    assert fit["df2"] == r["df"] and fit["n"] == r["n"]
    close(fit["r2"], r["r2"]); close(fit["within"], r["within"])
    notes = " ".join(out.table("Coefficients")["footnotes"])
    assert "Fixed effects: clinic (30 groups). Each group has its own intercept, fitted but not listed" in notes
    assert "within R² = " in out.sentences()[0] and "With fixed effects for clinic" in out.sentences()[0]
    # ... with clustered standard errors
    same_coefficients(coefs(s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], fixed=["clinic"], cluster=["clinic"])), R["fixed_linear_cluster"])
    # ... two fixed effects that cross, and two where one sits inside the other
    for name, fixed in (("fixed_two", ["clinic", "region"]), ("fixed_nested", ["region", "inside"])):
        r = R[name]
        df = data("study")
        df["inside"] = df["region"] * 100 + df["clinic"]
        from conftest import Study
        two = Study(s.files, df, known=KNOWN).run("regression_linear", dependent=["score1"], covariates=["age", "income"], fixed=fixed)
        for row, b, se in zip(coefs(two), r["b"], r["se"]):
            close(row["b"], b); close(row["se"], se)
        assert two.table("Model summary")["rows"][0]["df2"] == r["df"], name
    # ... with a weight, and with strata and clusters
    same_coefficients(coefs(sw.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], fixed=["clinic"])), R["fixed_linear_weighted"])
    same_coefficients(coefs(sd.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"], fixed=["clinic"])), R["fixed_linear_design"])


def test_fixed_effects_in_the_other_models(s, sd):
    # Fitted by repeated steps, so five figures.
    out = s.run("regression_logistic", dependent=["satisfied"], covariates=["age"], factors=["gender"], fixed=["clinic"])
    same_coefficients(coefs(out), R["fixed_logistic"], rel=1e-5)
    assert [x["term"] for x in coefs(out)] == ["Gender: Men", "age"] and "Model fit" not in [t["title"] for t in out.tables()]
    same_coefficients(coefs(s.run("regression_logistic", dependent=["satisfied"], covariates=["age"], factors=["gender"], fixed=["clinic"], cluster=["clinic"])), R["fixed_logistic_cluster"], rel=1e-5)
    same_coefficients(coefs(sd.run("regression_logistic", dependent=["satisfied"], covariates=["age"], factors=["gender"], fixed=["clinic"])), R["fixed_logistic_design"], rel=1e-5)
    same_coefficients(coefs(s.run("glm", {"family": "poisson"}, dependent=["visits"], covariates=["age"], factors=["gender"], fixed=["clinic"])), R["fixed_poisson"], rel=1e-5)


def test_fixed_effects_are_swept_out_not_held_as_dummies(study):
    """Every model but the negative binomial takes its fixed effects out at
    each step of the fit instead of holding a column for every group. The
    answer is the one a dummy for every group gives, whichever standard
    errors are asked for, and the size of the model no longer depends on
    the number of groups: several pooled survey waves with a fixed effect
    for each country fit."""
    from tally_engine import models

    d = data("study").dropna(subset=["age", "income", "score1", "score2", "visits", "satisfied"]).reset_index(drop=True)
    n = len(d)
    Z = np.column_stack([d["age"], (d["gender"] == 2).astype(float), d["score1"]])
    design = survey.Design(*(lambda st, cl: (st, cl, np.array([len(np.unique(cl[st == h])) for h in range(st.max() + 1)])))(
        pd.factorize(d["region"])[0], pd.factorize(d["region"].astype(str) + " " + d["clinic"].astype(str))[0]))
    for fam, y in (("logit", d["satisfied"]), ("probit", d["satisfied"]), ("poisson", d["visits"]), ("gamma", d["income"]), ("gaussian", d["score2"])):
        for fixed in (["clinic"], ["clinic", "region"]):
            groups = [pd.factorize(d[c])[0] for c in fixed]
            dummies = np.column_stack([np.ones((n, 1))] + [np.eye(g.max() + 1)[g][:, 1:] for g in groups])
            for w, cluster in ((None, None), (None, groups[0]), (d["wt"].to_numpy(), None), (survey.Weights(d["wt"].to_numpy(), design), None)):
                held = models.fit_glm(y.to_numpy(float), np.column_stack([dummies, Z]), fam, w, cluster=cluster, listed=Z.shape[1] + 1)
                swept = models.fit_glm(y.to_numpy(float), Z, fam, w, cluster=cluster, absorbed=groups)
                # statsmodels stops its steps a little sooner than the swept fit does, hence six figures
                assert swept.beta == pytest.approx(held.beta[dummies.shape[1]:], rel=2e-6), (fam, fixed)
                assert swept.se == pytest.approx(held.se[dummies.shape[1]:], rel=2e-6), (fam, fixed)
                assert swept.df_resid == held.df_resid, (fam, fixed)
    # 60,000 cases in 1,500 groups: 90 million cells as dummies, more than twice what used to be the limit.
    rng = np.random.default_rng(7)
    big = pd.DataFrame({"g": rng.integers(0, 1500, 60_000), "x": rng.normal(size=60_000)})
    big["y"] = (rng.random(60_000) < 1 / (1 + np.exp(-(0.4 * big["x"] + rng.normal(size=1500)[big["g"]])))).astype(int)
    out = study(big).run("regression_logistic", dependent=["y"], covariates=["x"], fixed=["g"], cluster=["g"])
    row, mixed = coefs(out)[0], int((big.groupby("g")["y"].nunique() == 2).sum())
    # (with forty cases to a group, fixed effects push the coefficient a little past the 0.4 it was made with)
    assert row["term"] == "x" and row["b"] == pytest.approx(0.4, abs=0.08) and mixed > 1400 and f"{mixed:,} groups" in " ".join(out.table("Coefficients")["footnotes"])


def test_what_fixed_effects_refuse_and_leave_out(study, s):
    with pytest.raises(Exception, match="is a predictor and a fixed effect"):
        s.run("regression_linear", dependent=["score1"], covariates=["age"], factors=["region"], fixed=["region"])
    # A predictor that never changes inside a group cannot be told apart from the group.
    df = data("study")
    df["clinic_size"] = df.groupby("clinic")["id"].transform("count")
    with pytest.raises(Exception, match="clinic_size does not vary within the fixed-effect groups"):
        study(df, known=KNOWN).run("regression_linear", dependent=["score1"], covariates=["age", "clinic_size"], fixed=["clinic"])
    with pytest.raises(Exception, match="clinic_size does not vary within the fixed-effect groups"):
        study(df, known=KNOWN).run("regression_logistic", dependent=["satisfied"], covariates=["age", "clinic_size"], fixed=["clinic"])
    # The negative binomial model still holds a column for every group, and still fits.
    assert [x["term"] for x in coefs(study(data("study"), known=KNOWN).run("glm", {"family": "negbin"}, dependent=["visits"], covariates=["age"], fixed=["region"]))] == ["age"]
    # A group where everyone has the same outcome is left out of a logistic model, and the result says so.
    df = data("study")
    df.loc[df["clinic"] == 3, "satisfied"] = 1
    df.loc[df["clinic"] == 9, "satisfied"] = 0
    out = study(df, known=KNOWN).run("regression_logistic", dependent=["satisfied"], covariates=["age"], fixed=["clinic"])
    gone = int(df["clinic"].isin([3, 9]).sum() - df.loc[df["clinic"].isin([3, 9]), "age"].isna().sum())
    assert any(f"{gone} cases were left out: they are in fixed-effect groups where every case had the same outcome" in " ".join(t["footnotes"]) for t in out.tables())
    assert out.table("Cases")["rows"][-1]["n"] == df["age"].notna().sum() - gone
    assert "28 groups" in " ".join(out.table("Coefficients")["footnotes"])


def test_a_download_says_which_design_a_result_used(study, sd):
    from tally_engine.export import describe_context

    assert describe_context(sd.run("descriptives", vars=["score1"]).result) == "weighted by wt (strata region, clusters clinic)"
    assert describe_context(designed(study, cluster="clinic").run("descriptives", vars=["score1"]).result) == "weighted by wt (clusters clinic)"
    assert describe_context(study(data("study"), known=KNOWN, weight="wt").run("descriptives", vars=["score1"]).result) == "weighted by wt"
    counted = study(data("study"), known=KNOWN, weight="visits", design={"kind": "frequency", "strata": None, "cluster": None})
    assert describe_context(counted.run("descriptives", vars=["score1"]).result) == "cases counted by visits"


def test_a_models_table_of_cases_counts_cases_and_weights_the_shares(sw):
    """N is how many cases went in; the percentage beside it is the weighted
    share, and the note under the table says so."""
    df = data("study").dropna(subset=["age"])
    share = df.groupby("worry")["wt"].sum() / df["wt"].sum() * 100
    for proc, slots in (("regression_ordinal", {"dependent": ["worry"]}), ("regression_multinomial", {"dependent": ["worry"]})):
        table = sw.run(proc, covariates=["age"], **slots).table("Cases")
        assert [x["n"] for x in table["rows"]] == df["worry"].value_counts().sort_index().tolist(), proc
        for row, expected in zip(table["rows"], share):
            close(row["pct"], expected)
        assert any("N is the number of cases and the percentages are weighted" in n for n in table["footnotes"]), proc
    yes = df.loc[df["satisfied"] == 1, "wt"].sum() / df["wt"].sum() * 100
    table = sw.run("regression_logistic", dependent=["satisfied"], covariates=["age"]).table("Cases")
    close(table["rows"][0]["pct"], yes); assert table["rows"][0]["n"] == int((df["satisfied"] == 1).sum())


# ---------------------------------------------------------------- weighted models of an outcome with several categories

def model_test(out, r, rel=1e-6):
    row = out.table("Model test")["rows"][0]
    close(row["F"], r["F"], rel); close(row["p"], r["pF"], max(10 * rel, 1e-5))
    assert (row["df1"], row["df2"]) == (r["df1"], r["df"])
    assert "Model fit" not in [t["title"] for t in out.tables()], "likelihood-based fit measures do not apply to weighted data"


def test_weighted_multinomial_regression(sd, sw):
    """VGAM's weighted fit with the survey package's covariance (what
    svyVGAM does). Income is missing for some cases: they stay in the
    design, as a domain."""
    for st, r in ((sd, R["multinomial_design"]), (sw, R["multinomial_weighted"])):
        out = st.run("regression_multinomial", dependent=["transport"], covariates=["age", "income"], factors=["gender"])
        rows = coefs(out)
        assert [x["outcome"] for x in rows[::4]] == r["levels"][1:] and sum(x["n"] for x in out.table("Cases")["rows"]) == r["n"]
        same_coefficients(rows, r, rel=1e-7)
        model_test(out, r, 1e-7)
        assert out.table("Coefficients")["columns"][4]["label"] == "t"
    # Another reference category is the same model said another way: Car against Walk is minus Walk against Car.
    slots = {"dependent": ["transport"], "covariates": ["age", "income"], "factors": ["gender"]}
    walk = [x for x in coefs(sd.run("regression_multinomial", **slots)) if x["outcome"] == "Walk"]
    bus = [x for x in coefs(sd.run("regression_multinomial", {"reference": "Walk"}, **slots)) if x["outcome"] == "Bus"]
    assert len(bus) == 4
    for a, b in zip(bus, walk):
        close(a["b"], -b["b"]); close(a["se"], b["se"])


def test_weighted_ordinal_regression(sd, sw):
    """survey::svyolr, started from ordinal::clm's exact estimates
    (reference/make_design_reference.R says why)."""
    def check(out, r, rel):
        q = len(coefs(out))
        cuts = out.table("Thresholds")["rows"]
        same_coefficients(coefs(out), {k: r[k][:q] for k in ("b", "se", "stat", "p")}, rel=rel)
        for row, b, se in zip(cuts, r["b"][q:], r["se"][q:]):
            close(row["b"], b, rel); close(row["se"], se, rel)
        assert q + len(cuts) == len(r["b"]) and sum(x["n"] for x in out.table("Cases")["rows"]) == r["n"]
        model_test(out, r, rel)

    slots = {"dependent": ["worry"], "covariates": ["age", "score2"], "factors": ["gender"]}
    check(sd.run("regression_ordinal", **slots), R["ordinal_design"], 1e-6)
    check(sd.run("regression_ordinal", {"link": "probit"}, **slots), R["ordinal_design_probit"], 1e-6)
    check(sw.run("regression_ordinal", **slots), R["ordinal_weighted"], 1e-6)
    check(sd.run("regression_ordinal", dependent=["q1"], covariates=["age", "score1"], factors=["gender"]), R["ordinal_five"], 1e-6)


def test_the_weighted_fits_on_their_own():
    """The two fits, apart from the analyses that use them."""
    from tally_engine.models import fit_glm, fit_multinomial, fit_ordinal

    d = data("study").dropna(subset=["age", "score2"])
    w = d["wt"].to_numpy()
    X = np.column_stack([(d["gender"] == 2).astype(float), d["age"], d["score2"]])
    # ordinal::clm works the curvature out exactly: the estimates, and the half of the sandwich that comes from it.
    r = R["ordinal_exact"]
    f = fit_ordinal((d["worry"] - 1).to_numpy(), X, "logit", w)
    np.testing.assert_allclose(f.beta, r["b"], rtol=1e-8)
    np.testing.assert_allclose(np.sqrt(np.diag(f.bread)), r["bread"], rtol=1e-8)
    np.testing.assert_allclose(f.bread[0], r["bread_cross"], rtol=1e-7, atol=1e-12)
    # With two categories a multinomial model is the binary logistic one, test for test.
    y = d["satisfied"].to_numpy().astype(int)
    X1 = np.column_stack([np.ones(len(d)), X])
    two, logit = fit_multinomial(y, X1, w), fit_glm(y, X1, "logit", w)
    np.testing.assert_allclose(two.beta, logit.beta, rtol=1e-9)
    np.testing.assert_allclose(two.se, logit.se, rtol=1e-9)
    assert two.df_resid == logit.df_resid and two.test(1)[1] == pytest.approx(logit.test(1)[1], rel=1e-9)
    # Weights a million times the size (a projection weight) change nothing.
    big = fit_ordinal((d["worry"] - 1).to_numpy(), X, "probit", w * 1e6)
    small = fit_ordinal((d["worry"] - 1).to_numpy(), X, "probit", w)
    np.testing.assert_allclose(big.beta, small.beta, rtol=1e-9); np.testing.assert_allclose(big.se, small.se, rtol=1e-9)
    # Without a weight they are the textbook fits.
    import statsmodels.api as sm
    codes = pd.Categorical(d["transport"]).codes
    ours, theirs = fit_multinomial(codes, X1), sm.MNLogit(codes, X1).fit(method="newton", disp=False)
    np.testing.assert_allclose(ours.beta.reshape(3, 4).T, np.asarray(theirs.params), rtol=1e-8)
    np.testing.assert_allclose(ours.se.reshape(3, 4).T, np.asarray(theirs.bse), rtol=1e-8)


def test_what_the_weighted_category_models_refuse(study, sw):
    # A predictor that picks one category out perfectly leaves no finite answer.
    df = data("study")
    df["walks"] = (df["transport"] == "Walk").astype(int)
    with pytest.raises(Exception, match="did not settle on an answer"):
        study(df, known=KNOWN, weight="wt").run("regression_multinomial", dependent=["transport"], covariates=["age", "walks"])
    df["worried"] = (df["worry"] == 3).astype(int)
    with pytest.raises(Exception, match="did not settle on an answer"):
        study(df, known=KNOWN, weight="wt").run("regression_ordinal", dependent=["worry"], covariates=["age", "worried"])
    # Four clusters cannot test nine coefficients together.
    few = designed(study, cluster="region")
    with pytest.raises(Exception, match=r"too few clusters to test a model with this many coefficients \(9\)"):
        few.run("regression_multinomial", dependent=["transport"], covariates=["age", "income"], factors=["gender"])
    with pytest.raises(Exception, match="too few clusters"):
        few.run("regression_ordinal", dependent=["q1"], covariates=["age", "score1", "score2", "income"], factors=["gender"])
