# SPDX-License-Identifier: Apache-2.0
"""The Bayesian tests, checked against R's BayesFactor package
(tests/reference/make_bayes_reference.R).

Bayes factors are integrals in both, and are held to BayesFactor's own
estimate of its error. Its posteriors are drawn by simulation, so the
engine's exact ones are held to a small share of their standard deviation.
A few figures BayesFactor approximates (a Bayes factor of 10^247, a
one-sided one far out in the tail) are held to the same integrals done in
40-digit arithmetic instead."""

import json
import math

import numpy as np
import pytest
from conftest import DATA, data

from tally_engine import bayes, chooser
from tally_engine.datasets import Problem

REF = json.loads((DATA.parent / "reference" / "bayes_reference.json").read_text())
KNOWN = {"region": {"values": {"1": "North", "2": "South", "3": "East", "4": "West"}, "measure": "nominal", "label": "Region"},
         "gender": {"values": {"1": "Women", "2": "Men"}, "measure": "nominal", "label": "Gender"},
         "satisfied": {"values": {"0": "No", "1": "Yes"}, "measure": "nominal", "label": "Satisfied"}}
PRIORS = ("medium", "wide", "ultrawide")


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def same_bf(ours, ref):
    """ref: a figure, or {bf, error} with BayesFactor's own relative error."""
    r = ref if isinstance(ref, dict) else {"bf": ref, "error": 0}
    assert ours == pytest.approx(r["bf"], rel=max(1e-6, min(r["error"], 0.01))), (ours, r)


def same_posterior(row, ref, keys=("lo", "mid", "hi"), by=1.0):
    """Within 4% of a standard deviation: about four times the simulation's own error."""
    for ours, theirs in zip((row[k] / by for k in keys), (ref["lo"], ref["median"], ref["hi"])):
        assert abs(ours - theirs) < 0.04 * ref["sd"], (ours, theirs, ref["sd"])


def prior_rows(out):
    return [r["bf10"] for r in out.table("Does the prior matter?")["rows"]]


def test_one_sample(s):
    r = REF["ttest_one"]
    out = s.run("bayes_ttest_one", {"value": 60}, vars=["score1"])
    either, higher, lower = out.table("evidence")["rows"]
    same_bf(either["bf10"], r["medium"]); same_bf(higher["bf10"], r["higher"]); same_bf(lower["bf10"], r["lower"])
    assert either["bf01"] == pytest.approx(1 / either["bf10"])
    assert either["chance"] == pytest.approx(100 * either["bf10"] / (1 + either["bf10"]))
    for ours, k in zip(prior_rows(out), PRIORS):
        same_bf(ours, r[k])
    mean, gap, std = out.table("size of the difference")["rows"]
    same_posterior(mean, r["mean"]); same_posterior(std, r["delta"])
    assert gap["mid"] == pytest.approx(mean["mid"] - 60)
    assert "strong evidence that the average of score1 is 60" in out.sentences()[0] and "11.1 times as likely" in out.sentences()[0]


def test_a_bayes_factor_too_large_to_read_is_right_and_shown_short(s):
    from tally_engine.results import format_value

    out = s.run("bayes_ttest_one", {"value": 40}, vars=["score1"])
    bf = out.table("evidence")["rows"][0]["bf10"]
    # BayesFactor gives 2.39584568e247; the integral in 40-digit arithmetic is this
    assert bf == pytest.approx(2.395834890598218e247, rel=1e-9)
    assert format_value(bf, "bf") == "2.40e+247"
    assert "over a million times" in out.sentences()[0]
    far = s.run("bayes_ttest_one", {"value": -400}, vars=["score1"]).table("evidence")["rows"][0]
    assert far["bf10"] == "over 1e+300" and far["bf01"] == "under 1e-300" and far["chance"] == pytest.approx(100)


def test_independent(s):
    r = REF["ttest_ind"]
    out = s.run("bayes_ttest_independent", vars=["score1"], by=["gender"])
    either, higher, lower = out.table("evidence")["rows"]
    same_bf(either["bf10"], r["medium"]); same_bf(lower["bf10"], r["lower"])
    assert higher["bf10"] == pytest.approx(r["higher"], rel=1e-5)          # against the data, where BayesFactor takes one large number from another
    for ours, k in zip(prior_rows(out), PRIORS):
        same_bf(ours, r[k])
    gap, std = out.table("size of the difference")["rows"]
    same_posterior(gap, r["diff"]); same_posterior(std, r["delta"])
    assert [x["n"] for x in out.table("by Gender")["rows"]] == r["n"]
    said = out.sentences()[0]
    assert "extreme evidence that score1 differs between “Women” and “Men”" in said and "“Women” is 2.78 lower" in said


def test_independent_in_the_direction_the_data_go_against(s):
    out = s.run("bayes_ttest_independent", {"side": "higher"}, vars=["score1"], by=["gender"])
    assert "very strong evidence against score1 being higher for “Women”" in out.sentences()[0]
    assert any("The data point the other way: there is extreme evidence that score1 is lower for “Women”" in n for n in out.notices())
    assert prior_rows(out)[0] == pytest.approx(out.table("evidence")["rows"][1]["bf10"])


def test_a_small_sample(study):
    d = data("study").dropna(subset=["score1"])
    r = REF["ttest_ind_small"]
    import pandas as pd

    few = study(pd.concat([d[d.gender == 1].head(6), d[d.gender == 2].head(5)]).reset_index(drop=True), known=KNOWN)
    out = few.run("bayes_ttest_independent", vars=["score1"], by=["gender"])
    same_bf(out.table("evidence")["rows"][0]["bf10"], r)
    same_posterior(out.table("size of the difference")["rows"][1], r["delta"])
    assert "too little evidence to say whether score1 differs" in out.sentences()[0]


def test_paired(s):
    r = REF["ttest_paired"]
    out = s.run("bayes_ttest_paired", first=["score1"], second=["score2"])
    either, higher, lower = out.table("evidence")["rows"]
    same_bf(either["bf10"], r["medium"]); same_bf(lower["bf10"], r["lower"])
    # The way the data do not go is a difference of two huge numbers in BayesFactor, and lost; the two always average to the two-sided one
    assert 0 < higher["bf10"] < 0.01
    for ours, k in zip(prior_rows(out), PRIORS):
        same_bf(ours, r[k])
    gap, std = out.table("size of the difference")["rows"]
    same_posterior(gap, r["mean"]); same_posterior(std, r["delta"])


def test_anova(s):
    r = REF["anova"]
    out = s.run("bayes_anova", vars=["score1"], by=["region"])
    same_bf(out.table("evidence")["rows"][0]["bf10"], r["medium"])
    for ours, k in zip(prior_rows(out), PRIORS):
        same_bf(ours, r[k])
    for row, theirs in zip(out.table("by Region")["rows"], r["means"]):
        same_posterior(row, theirs)
    pairs = out.table("each pair")["rows"]
    same_posterior(pairs[0], r["diff_1_2"], ("lo", "diff", "hi"))
    for row, theirs in zip(pairs, r["pairs"]):
        same_bf(row["bf10"], theirs)
    # Westfall's correction for four groups: each null keeps 0.5^(2/4), so the odds start at 0.414
    assert pairs[0]["post"] / pairs[0]["bf10"] == pytest.approx(math.sqrt(2) - 1)
    same_bf(s.run("bayes_anova", vars=["score3"], by=["region"]).table("evidence")["rows"][0]["bf10"], REF["anova_score3"])


def test_anova_of_two_groups_is_the_t_test(s):
    a = s.run("bayes_anova", vars=["score1"], by=["gender"]).table("evidence")["rows"][0]["bf10"]
    t = s.run("bayes_ttest_independent", vars=["score1"], by=["gender"]).table("evidence")["rows"][0]["bf10"]
    assert a == pytest.approx(t, rel=1e-9)


@pytest.mark.parametrize("a, b", [("score1", "score2"), ("age", "visits"), ("age", "income")])
def test_correlation(s, a, b):
    r = REF[f"cor_{a}_{b}"]
    out = s.run("bayes_correlation", vars=[a, b])
    row = out.table("Correlations")["rows"][0]
    assert row["n"] == r["n"] and row["r"] == pytest.approx(r["r"])
    same_posterior(row, r["rho"])
    either, higher, lower = out.table("Evidence")["rows"]
    same_bf(either["bf10"], r["medium"])
    # BayesFactor's one-sided figures are approximate, to a few parts in ten thousand (0.6% in the far tail)
    assert higher["bf10"] == pytest.approx(r["higher"], rel=1e-3) and lower["bf10"] == pytest.approx(r["lower"], rel=1e-2)
    for ours, k in zip(prior_rows(out), PRIORS):
        same_bf(ours, r[k])


def test_one_sided_correlation_against_40_digit_arithmetic():
    r = REF["cor_score1_score2"]
    post = bayes.correlation(r["r"], r["n"], 1 / 3)
    assert math.exp(post.one_way(True)) == pytest.approx(2.508386116258282e160, rel=1e-9)
    assert math.exp(post.one_way(False)) == pytest.approx(0.003775094309681047, rel=1e-9)


def test_one_sided_far_against_the_data_to_30_digits():
    """Student's t has no chance a number can hold that far out, and the Bayes factor still has one."""
    x = np.linspace(-1, 1, 1000)
    for mean, right in ((2.5, 0.000969202058110106), (0.05, 0.0141821118672582)):
        post = bayes.one_mean((x - x.mean()) / x.std(ddof=1) + mean, 0, math.sqrt(0.5))
        assert math.exp(post.one_way(False)) == pytest.approx(right, rel=1e-10)


def test_correlations_of_several(s):
    out = s.run("bayes_correlation", vars=["score1", "score2", "age", "visits", "income"])
    rows = out.table("Correlations")["rows"]
    assert len(rows) == 10
    same_bf(next(x for x in rows if (x["a"], x["b"]) == ("age", "visits"))["bf10"], REF["cor_age_visits"]["medium"])
    assert out.sentences()[0].startswith("Of the 10 pairs, ")


@pytest.mark.parametrize("r, c, name", [("satisfied", "region", "satisfied_region"), ("worry", "gender", "worry_gender"), ("satisfied", "gender", "satisfied_gender")])
def test_crosstab(s, r, c, name):
    ref = REF[f"crosstab_{name}"]
    for fixed in ("total", "cols", "rows"):
        out = s.run("bayes_crosstab", {"fixed": fixed}, rows=[r], cols=[c])
        same_bf(out.table("evidence")["rows"][0]["bf10"], ref[fixed])
        if f"{fixed}_2" in ref:
            same_bf(prior_rows(out)[1], ref[f"{fixed}_2"])
        if f"{fixed}_5" in ref:
            same_bf(prior_rows(out)[2], ref[f"{fixed}_5"])
    assert [[x["count"] for x in out.tables()[0]["rows"] if x["answer"] == a] for a in dict.fromkeys(x["answer"] for x in out.tables()[0]["rows"])] == ref["table"]


def test_crosstab_percentages(s):
    ref = REF["crosstab_satisfied_gender"]
    out = s.run("bayes_crosstab", rows=["satisfied"], cols=["gender"])
    women = out.row("Satisfied by Gender", answer="Yes", group="Women")
    assert women["lo"] == pytest.approx(100 * ref["women"]["lo"]) and women["hi"] == pytest.approx(100 * ref["women"]["hi"])
    same_posterior(out.row("percentage points", answer="Yes"), ref["diff"], ("lo", "diff", "hi"), by=100)
    said = out.sentences()[0]
    assert "strong evidence that Satisfied differs between the groups of Gender" in said and "“Yes”: 34.8% of “Men” and 23.0% of “Women”" in said


@pytest.mark.parametrize("name, options, var", [("proportion_half", {"category": "Yes"}, "satisfied"), ("proportion_third", {"proportion": 1 / 3}, "gender")])
def test_share(s, name, options, var):
    r = REF[name]
    out = s.run("bayes_proportion", options, vars=[var])
    row = out.tables()[0]["rows"][0]
    assert (row["k"], row["n"]) == (r["y"], r["n"])
    same_posterior(row, r["p"], by=100)
    either, higher, lower = out.table("evidence")["rows"]
    same_bf(either["bf10"], r["medium"]); same_bf(higher["bf10"], r["higher"]); same_bf(lower["bf10"], r["lower"])
    for ours, k in zip(prior_rows(out), PRIORS):
        same_bf(ours, r[k])


def test_share_in_words(s):
    out = s.run("bayes_proportion", {"proportion": 0.5, "category": "Women"}, vars=["gender"])
    assert "evidence that the share who are “Women” on Gender is 50%" in out.sentences()[0] and "47.8% here (287 of 600)" in out.sentences()[0]


def test_regression(s):
    r = REF["regression"]
    out = s.run("bayes_regression", dependent=["score1"], covariates=["age", "visits", "score3"])
    same_bf(out.table("evidence")["rows"][0]["bf10"], r["medium"])
    whole = out.table("Does the prior matter?")["rows"][0]
    for k in PRIORS:
        same_bf(whole[k], r[k])
    for name in ("age", "visits", "score3"):
        row = out.row("Each predictor", term=name)
        same_posterior(row, r[name])
        same_bf(row["bf10"], r["medium"]["bf"] / r[f"without_{name}"]["bf"])
    assert "evidence that visits adds nothing more" in out.sentences()[0]


def test_what_cannot_be_run_says_why(s, study):
    import pandas as pd

    d = pd.DataFrame({"y": [1.0, 2, 3, 4, 5, 6], "twice": [2.0, 4, 6, 8, 10, 12], "x": [3.0, 1, 4, 1, 5, 9], "still": [1.0] * 6})
    st = study(d, known={v: {"measure": "scale"} for v in d})
    with pytest.raises(Problem, match="fit the outcome exactly"):
        st.run("bayes_regression", dependent=["y"], covariates=["twice"])
    with pytest.raises(Problem, match="twice follows exactly from the other predictors"):
        st.run("bayes_regression", dependent=["x"], covariates=["y", "twice"])
    with pytest.raises(Problem, match="same value for every case"):
        st.run("bayes_regression", dependent=["x"], covariates=["y", "still"])
    with pytest.raises(Problem, match="No pair has"):
        st.run("bayes_correlation", vars=["y", "twice"])
    with pytest.raises(Problem, match="Choose two different"):
        s.run("bayes_ttest_paired", first=["score1"], second=["score1"])
    assert any("at least two cases that differ" in n for n in st.run("bayes_ttest_one", vars=["still"]).notices())


def test_a_large_file_is_exact_too():
    """A posterior a thousandth as wide as its prior is still found, and agrees with least squares."""
    rng = np.random.default_rng(7)
    a, b = rng.normal(0, 1, 400_000), rng.normal(0.01, 1, 400_000)
    lo, mid, hi = bayes.two_means(a, b, math.sqrt(0.5)).about(1.0).quantiles()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    assert mid == pytest.approx(a.mean() - b.mean(), abs=0.01 * se) and hi - lo == pytest.approx(2 * 1.959964 * se, rel=1e-3)
    lo, mid, hi = bayes.correlation(0.5, 1_000_000, 1 / 3).quantiles()
    assert mid == pytest.approx(0.5, abs=1e-5) and hi - lo == pytest.approx(2 * 1.959964 * 0.75 / 1000, rel=1e-3)


def test_the_chooser_offers_them_after_the_usual_tests(s):
    got = lambda goal, **slots: [x["procedure"] for x in chooser.suggest(s.meta, goal, slots)]      # noqa: E731
    for want, order in (("bayes_ttest_independent", got("groups", outcome=["score1"], groups=["gender"])), ("bayes_anova", got("groups", outcome=["score1"], groups=["region"])),
                        ("bayes_crosstab", got("groups", outcome=["satisfied"], groups=["gender"])), ("bayes_ttest_paired", got("repeated", measures=["score1", "score2"])),
                        ("bayes_ttest_one", got("value", vars=["score1"])), ("bayes_proportion", got("value", vars=["satisfied"])),
                        ("bayes_correlation", got("relate", vars=["score1", "score2"])), ("bayes_regression", got("predict", outcome=["score1"], predictors=["score2"]))):
        assert want in order[1:], (want, order)


def test_basic_gets_the_answer_in_plain_words_first(s):
    runs = [("bayes_ttest_one", {"value": 60}, {"vars": ["score1"]}, "against the 60 you named. That is strong evidence that the average of score1 is 60."),
            ("bayes_ttest_independent", {}, {"vars": ["score1"], "by": ["gender"]}, "score1 differs between “Women” and “Men”."),
            ("bayes_ttest_independent", {"side": "higher"}, {"vars": ["score1"], "by": ["gender"]}, "That is very strong evidence against score1 being higher for “Women” than for “Men”."),
            ("bayes_ttest_paired", {}, {"first": ["score1"], "second": ["score2"]}, "stayed the same."),
            ("bayes_anova", {}, {"vars": ["score1"], "by": ["region"]}, "score1 was highest for "),
            ("bayes_correlation", {}, {"vars": ["score1", "score2"]}, "on a scale where 0 is none"),
            ("bayes_correlation", {}, {"vars": ["score1", "score2", "age"]}, "The closest link of the 3 pairs"),
            ("bayes_crosstab", {}, {"rows": ["satisfied"], "cols": ["gender"]}, "For Satisfied, the share answering “"),
            ("bayes_proportion", {}, {"vars": ["gender"]}, "287 of the 600 cases (48%) are “Women” on Gender, against the 50% you named."),
            ("bayes_regression", {}, {"dependent": ["score2"], "covariates": ["score1", "age"]}, "Together, the 2 predictors go with ")]
    for proc, options, slots, words in runs:
        out = s.run(proc, options, **slots)
        first = out.result["blocks"][0]
        assert first.get("plain") and words in first["text"], (proc, first)
        assert len(out.plain()) == 1 and "evidence" in first["text"], proc
        for jargon in ("BF", "Bayes", "prior", "credible", "r =", "times as likely"):
            assert jargon not in first["text"], (proc, jargon)
