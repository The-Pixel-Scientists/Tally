"""Correlations and regression models, checked against R."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data, ref, run_shown
from test_compare import KNOWN, close

from tally_engine import models
from tally_engine.datasets import Problem


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


@pytest.fixture()
def sw(study):
    return study(data("study"), known=KNOWN, weight="wt")


def coefs(out, title="Coefficients"):
    return out.table(title)["rows"]


def same_coefficients(rows, r, rel=1e-6, se_rel=None):
    assert len(rows) == len(r["b"])
    for row, b, se, stat, p in zip(rows, r["b"], r["se"], r["stat"], r["p"]):
        close(row["b"], b, rel); close(row["se"], se, se_rel or rel); close(row["stat"], stat, se_rel or rel); close(row["p"], p, max(10 * (se_rel or rel), 1e-5))


# ---------------------------------------------------------------- correlations

def test_pearson(s):
    r = ref("correlations")
    out = s.run("correlations", vars=["score1", "age"])
    rows = out.tables()[0]["rows"]
    close(rows[0]["age"], r["r"]); close(rows[1]["age"], r["p"]); assert rows[2]["age"] == r["n"]
    ci = out.table("Confidence interval")["rows"][0]
    close(ci["lo"], r["lo"]); close(ci["hi"], r["hi"])
    assert out.charts()[0]["kind"] == "scatter"


def test_spearman_and_kendall(s):
    r = ref("correlations")
    rows = s.run("correlations", {"method": "spearman"}, vars=["score1", "age"]).tables()[0]["rows"]
    close(rows[0]["age"], r["rho"]); close(rows[1]["age"], r["rho_p"], 1e-4)
    rows = s.run("correlations", {"method": "kendall"}, vars=["score1", "age"]).tables()[0]["rows"]
    close(rows[0]["age"], r["tau"]); close(rows[1]["age"], r["tau_p"], 1e-4)


def test_weighted_pearson(sw):
    r = ref("correlations")
    rows = sw.run("correlations", vars=["age", "score1"]).tables()[0]["rows"]
    close(rows[0]["score1"], r["weighted_r"]); close(rows[1]["score1"], r["weighted_p"])
    back = sw.run("correlations", vars=["score1", "age"]).tables()[0]["rows"]
    assert back[1]["age"] == pytest.approx(rows[1]["score1"])        # the same whichever comes first


def test_correlation_matrix(s):
    out = s.run("correlations", vars=["score1", "score2", "score3", "age"])
    assert out.charts()[0]["kind"] == "heat" and len(out.tables()[0]["rows"]) == 12
    assert "pairs were significantly related" in out.sentences()[0]


def test_partial_correlation(s):
    r = ref("correlations")
    rows = s.run("partial_correlation", vars=["score1", "score2"], controls=["age", "income"]).tables()[0]["rows"]
    close(rows[0]["score2"], r["partial_r"]); close(rows[1]["score2"], r["partial_p"]); assert rows[2]["score2"] == r["partial_df"]


# ---------------------------------------------------------------- regression

def test_linear_regression(s):
    r = ref("regression_linear")
    out = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["region"])
    same_coefficients(coefs(out), r)
    m = out.table("Model summary")["rows"][0]
    close(m["r2"], r["r2"]); close(m["adj"], r["adj"]); close(m["see"], r["see"]); close(m["F"], r["F"]); assert m["n"] == r["n"]; close(m["dw"], r["dw"])
    age = out.row("Coefficients", term="age")
    close(age["beta"], r["beta_age"]); close(age["lo"], r["ci_age_lo"])
    assert out.row("Coefficients", term="Region: South")["b"] == pytest.approx(r["b"][1])
    vif = s.run("regression_linear", dependent=["score1"], covariates=["age", "income", "score2"]).row("Coefficients", term="age")["vif"]
    close(vif, r["vif_age"])


def test_linear_regression_weighted(sw):
    same_coefficients(coefs(sw.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["region"])), ref("regression_linear_weighted"))


# The models below are fitted by repeated steps that stop when the answer has
# settled. R and statsmodels stop at slightly different places, so these
# agree to five significant figures and not six.
def test_logistic_regression(s):
    r = ref("regression_logistic")
    out = s.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], factors=["gender", "region"])
    same_coefficients(coefs(out), r, rel=1e-5)
    fit = out.table("Model fit")["rows"][0]
    close(fit["ll"], r["deviance"]); close(fit["chi"], r["null"] - r["deviance"]); close(fit["nag"], r["nagelkerke"]); close(fit["aic"], r["aic"])
    age = out.row("Coefficients", term="age")
    close(age["exp"], r["or_age"], 1e-5); close(age["exp_lo"], r["or_age_lo"], 1e-5)
    assert f"= {r['auc']:.3f}" in out.table("Classification")["footnotes"][0]
    assert [c["kind"] for c in out.charts()] == ["forest", "line"]


def test_logistic_predicted_chances_match_statsmodels(s, sw):
    import numpy as np
    import statsmodels.api as sm
    out = s.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], options={"predicted": True})
    ch = [c for c in out.charts() if c["kind"] == "line" and c["title"].startswith("Chance")]
    assert [c["x_label"] for c in ch] == ["age", "score1"]
    df = data("study")[["satisfied", "age", "score1"]].dropna()
    X = sm.add_constant(df[["age", "score1"]])
    m = sm.GLM((df["satisfied"] == df["satisfied"].max()).astype(int), X, family=sm.families.Binomial()).fit()
    for at in (0, -1):
        row = np.array([[1.0, ch[0]["x"][at], df["score1"].mean()]])
        pr = m.get_prediction(row).summary_frame(alpha=0.05).iloc[0]
        line = ch[0]["series"][0]
        close(line["values"][at], 100 * pr["mean"], 1e-5); close(line["lo"][at], 100 * pr["mean_ci_lower"], 1e-5); close(line["hi"][at], 100 * pr["mean_ci_upper"], 1e-5)
    assert ch[0]["headline"].startswith("The chance of")
    weighted = sw.run("regression_logistic", dependent=["satisfied"], covariates=["age"], factors=["gender"], options={"predicted": True})
    assert weighted.charts()[-1]["series"][0]["lo"][0] < weighted.charts()[-1]["series"][0]["values"][0]


def test_logistic_needs_two_categories(s):
    with pytest.raises(Exception, match="exactly two"):
        s.run("regression_logistic", dependent=["worry"], covariates=["age"])


def test_logistic_regression_weighted(sw):
    same_coefficients(coefs(sw.run("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"], factors=["gender"])), ref("regression_logistic_weighted"), rel=1e-5)


def test_poisson(s, sw):
    r = ref("glm_poisson")
    out = s.run("glm", {"family": "poisson"}, dependent=["visits"], covariates=["age"], factors=["gender"])
    same_coefficients(coefs(out), r, rel=1e-5)
    fit = out.table("Model fit")["rows"][0]
    close(fit["dev"], r["deviance"]); close(fit["aic"], r["aic"]); close(fit["ll"], r["ll"])
    same_coefficients(coefs(sw.run("glm", {"family": "poisson"}, dependent=["visits"], covariates=["age"], factors=["gender"])), ref("glm_poisson_weighted"), rel=1e-5)


def test_negative_binomial(s):
    r = ref("glm_negbin")
    out = s.run("glm", {"family": "negbin"}, dependent=["visits"], covariates=["age"], factors=["gender"])
    # glm.nb's standard errors take theta as known; ours come from the full likelihood.
    same_coefficients(coefs(out), r, rel=1e-3, se_rel=2e-2)
    close(out.table("Model fit")["rows"][0]["ll"], r["ll"], 1e-6)


def test_gamma_and_probit(s):
    same_coefficients(coefs(s.run("glm", {"family": "gamma"}, dependent=["income"], covariates=["age"], factors=["region"])), ref("glm_gamma"), rel=1e-4, se_rel=1e-3)      # R stops iterating a little sooner
    same_coefficients(coefs(s.run("glm", {"family": "probit"}, dependent=["satisfied"], covariates=["age"], factors=["gender"])), ref("glm_probit"), rel=1e-5)


def test_glm_refuses_the_wrong_kind_of_outcome(s):
    with pytest.raises(Exception, match="not a count"):
        s.run("glm", {"family": "poisson"}, dependent=["score1"], covariates=["age"])


def test_multinomial(s):
    r = ref("multinomial")
    out = s.run("regression_multinomial", dependent=["transport"], covariates=["age"], factors=["gender"])
    car = out.row("Coefficients", outcome="Car", term="age")
    walk = out.row("Coefficients", outcome="Walk", term="Gender: Men")
    close(car["b"], r["b_car_age"], 1e-4); close(car["se"], r["se_car_age"], 1e-4); close(walk["b"], r["b_walk_gender"], 1e-4); close(walk["se"], r["se_walk_gender"], 1e-4)
    fit = out.table("Model fit")["rows"][0]
    close(fit["ll"], r["deviance"], 1e-7)
    close(fit["chi"], r["null_deviance"] - r["deviance"], 1e-9)        # the intercepts-only model, exact rather than refitted


def test_ordinal(s):
    r = ref("ordinal")
    out = s.run("regression_ordinal", dependent=["worry"], covariates=["age"], factors=["gender"])
    age, men = out.row("Coefficients", term="age"), out.row("Coefficients", term="Gender: Men")
    close(age["b"], r["b_age"], 1e-4); close(age["se"], r["se_age"], 1e-3); close(men["b"], r["b_gender"], 1e-4); close(men["se"], r["se_gender"], 1e-3)
    cuts = out.table("Thresholds")["rows"]
    close(cuts[0]["b"], r["cut1"], 1e-4); close(cuts[0]["se"], r["cut1_se"], 1e-3); close(cuts[1]["b"], r["cut2"], 1e-4); close(cuts[1]["se"], r["cut2_se"], 1e-3)
    close(out.table("Model fit")["rows"][0]["ll"], r["deviance"], 1e-7)


def test_mixed_model(s):
    r = ref("mixed")
    out = s.run("mixed", dependent=["score1"], covariates=["age"], factors=["gender"], cluster=["clinic"])
    rows = out.table("Fixed effects")["rows"]
    # Fitted to a tight gradient, the model agrees with lme4 to about seven
    # figures (it was four, when the optimiser stopped early).
    for row, b, se in zip(rows, r["b"], r["se"]):
        close(row["b"], b, 1e-6); close(row["se"], se, 1e-6)
    v = out.table("Variance components")["rows"]
    close(v[0]["var"], r["var_clinic"], 1e-6); close(v[-1]["var"], r["var_resid"], 1e-6)
    assert f"{r['icc']:.3f}" in out.table("Variance components")["footnotes"][0]
    assert out.table("Clusters")["rows"][0]["value"] == r["n"]


def same_as_lmer(out, r):
    for row, b, se in zip(out.table("Fixed effects")["rows"], r["b"], r["se"], strict=True):
        close(row["b"], b, 1e-6); close(row["se"], se, 1e-5)
    v = out.table("Variance components")["rows"]
    for row, var in zip([v[0], v[1], v[-1]], r["var"], strict=True):
        close(row["var"], var, 1e-5)
    close(v[2]["var"], r["corr"], 1e-4)
    assert f"Log likelihood = {r['ll']:.2f}" in " ".join(out.table("Variance components")["footnotes"])


def test_mixed_model_with_a_varying_effect(s):
    """A general optimiser stops short here: it left the variance between clinics 22% too large."""
    for reml, name in ((True, "mixed_slope"), (False, "mixed_slope_ml")):
        out = s.run("mixed", {"reml": reml}, dependent=["score1"], covariates=["age"], factors=["gender"], cluster=["clinic"], slope=["age"])
        same_as_lmer(out, ref(name))
        assert "singular fit" in " ".join(out.notices())


def test_mixed_model_whose_effect_does_vary(files):
    d = data("study")
    d["lift"] = d["score1"] + 3 * np.cos(d["clinic"]) + np.sin(d["clinic"]) * d["score2"] / 5
    d["tiny"], d["huge"] = d["score2"] / 1e4, d["score2"] * 1e4
    s = Study(files, d)
    out = s.run("mixed", dependent=["lift"], covariates=["score2"], cluster=["clinic"], slope=["score2"])
    same_as_lmer(out, ref("mixed_lift"))
    assert "singular" not in " ".join(out.notices())
    z = out.table("Fixed effects")["rows"][1]["stat"]
    for name in ("tiny", "huge"):               # the unit it is in changes nothing
        close(s.run("mixed", dependent=["lift"], covariates=[name], cluster=["clinic"], slope=[name]).table("Fixed effects")["rows"][1]["stat"], z, 1e-8)


def test_mixed_model_whose_clusters_do_not_differ(files):
    d = pd.DataFrame({"y": np.tile([1.0, 2, 3, 4], 30), "x": np.arange(120) % 7, "g": np.arange(120) // 4})
    out = Study(files, d).run("mixed", dependent=["y"], covariates=["x"], cluster=["g"])
    assert out.table("Variance components")["rows"][0]["var"] == 0
    assert "put at nought" in " ".join(out.notices())


def test_gee(s):
    r = ref("gee")
    out = s.run("gee", {"structure": "independence"}, dependent=["score1"], covariates=["age"], factors=["gender"], cluster=["clinic"])
    for row, b, se in zip(coefs(out), r["b"], r["se"]):
        close(row["b"], b, 1e-6); assert se < row["se"] < 1.1 * se          # geepack's do not allow for there being 30 clinics (test_freedom.py)
    out = s.run("gee", {"family": "logit"}, dependent=["satisfied"], covariates=["age"], factors=["gender"], cluster=["clinic"])
    for row, b, se in zip(coefs(out), r["logit_b"], r["logit_se"]):
        close(row["b"], b, 2e-2); assert 0.98 * se < row["se"] < 1.1 * se


def test_mediation(s):
    r = ref("mediation")
    out = s.run("mediation", {"samples": 1000}, x=["age"], m=["score1"], y=["score2"])
    paths = out.table("Paths")["rows"]
    close(paths[0]["b"], r["a"]); close(paths[1]["b"], r["b"]); close(paths[2]["b"], r["c"]); close(paths[3]["b"], r["direct"])
    ind = out.table("Indirect effect")["rows"][0]
    close(ind["effect"], r["indirect"]); close(ind["sobel_z"], r["sobel_z"])
    assert ind["lo"] < ind["effect"] < ind["hi"]
    again = s.run("mediation", {"samples": 1000}, x=["age"], m=["score1"], y=["score2"]).table("Indirect effect")["rows"][0]
    assert again["lo"] == ind["lo"]          # the same seed gives the same interval


def test_moderation(s):
    r = ref("moderation")
    out = s.run("moderation", x=["age"], w=["score1"], y=["score3"])
    same_coefficients(out.table("Model")["rows"], r)
    slopes = out.table("Effect of")["rows"]
    close(slopes[0]["b"], r["slope_low"]); close(slopes[0]["se"], r["slope_low_se"]); close(slopes[2]["b"], r["slope_high"])


def test_mediation_path_diagram_reads_the_paths_table(s):
    out = s.run("mediation", {"samples": 500}, x=["age"], m=["score1"], y=["score2"])
    [c] = out.charts()
    rows = out.table("Paths")["rows"]
    ind = out.table("Indirect effect")["rows"][0]
    assert c["kind"] == "paths" and [p["name"] for p in c["paths"]] == ["a", "b", "c′"]
    assert [p["b"] for p in c["paths"]] == [rows[0]["b"], rows[1]["b"], rows[3]["b"]] and c["total"]["b"] == rows[2]["b"]
    assert (c["indirect"]["b"], c["indirect"]["lo"], c["indirect"]["hi"]) == (ind["effect"], ind["lo"], ind["hi"])
    assert not s.run("mediation", {"samples": 200, "chart": False}, x=["age"], m=["score1"], y=["score2"]).charts()


def test_a_predictor_in_large_units(s):
    """An income in the tens of thousands beside an age: a general optimiser stops short of the answer, or finds none."""
    r = ref("large_units")
    x = dict(covariates=["age", "income"])
    for name, out in (("cox", s.run("cox", time=["time"], event=["event"], **x)), ("ordinal", s.run("regression_ordinal", dependent=["q1"], **x)),
                      ("negbin", s.run("glm", {"family": "negbin"}, dependent=["visits"], **x))):
        for i, term in enumerate(x["covariates"]):
            row = out.row("Coefficients", term=term)
            close(row["b"], r[name]["b"][i], 1e-5)
            close(row["se"], r[name]["se"][i], 1e-2 if name == "negbin" else 1e-5)       # glm.nb takes its spread as known
        assert "# income: divide by 1,000 or so first" in out.result["code"]
    close(out.table("Model fit")["rows"][0]["ll"], r["negbin"]["ll"], 1e-8)
    plain = s.run("cox", time=["time"], event=["event"], covariates=["age"])
    assert "divide by" not in plain.result["code"]


@pytest.mark.parametrize("model", ["cox", "regression_ordinal", "regression_logistic", "regression_multinomial", "glm", "gee"])
def test_the_unit_a_predictor_is_in_changes_nothing(study, model):
    df = data("study")
    df["income"] *= 100
    df["same"] = (df["income"] - 4e6) / 1e8
    s = study(df, known=KNOWN)
    slots, options = {"cox": (dict(time=["time"], event=["event"]), {}), "regression_ordinal": (dict(dependent=["q1"]), {}), "regression_logistic": (dict(dependent=["satisfied"]), {}),
                      "regression_multinomial": (dict(dependent=["transport"]), {}), "glm": (dict(dependent=["visits"]), {"family": "negbin"}),
                      "gee": (dict(dependent=["satisfied"], cluster=["clinic"]), {"family": "logit"})}[model]
    one, other = (s.run(model, options, covariates=["age", v], factors=["gender"], **slots).row("Coefficients", term=v) for v in ("income", "same"))
    close(one["b"] * 1e8, other["b"], 1e-6); close(one["stat"], other["stat"], 1e-6); close(one["p"], other["p"], 1e-6)


def test_a_small_unit_is_not_a_separated_outcome(study):
    """Whether a model is refused goes by what a predictor does over its values, not by the size of its coefficient."""
    rng = np.random.default_rng(2)
    df = data("study")
    odds = 0.5 * rng.normal(size=len(df))
    df["rate"], df["year"] = 0.2 + odds / 50, 2000 + rng.integers(0, 25, len(df))
    df["percent"] = 100 * df["rate"]
    df["yes"] = (rng.random(len(df)) < 1 / (1 + np.exp(-odds))).astype(int)
    df["later"] = (rng.random(len(df)) < 1 / (1 + np.exp(-0.2 * (df["year"] - 2012)))).astype(int)
    df["tiny"] = df["rate"] / 1e5
    df["club"] = ((df["yes"] == 1) & (rng.random(len(df)) < 0.05)).astype(int)            # its members all said yes
    s = study(df, known={**KNOWN, **{n: {"measure": "scale"} for n in ("rate", "percent", "tiny", "year")}, "club": {"measure": "nominal"}})
    models = [("regression_logistic", {}, dict(dependent=["yes"])), ("glm", {"family": "logit"}, dict(dependent=["yes"], fixed=["region"])),
              ("gee", {"family": "logit"}, dict(dependent=["yes"], cluster=["clinic"])), ("cox", {}, dict(time=["time"], event=["yes"]))]
    for model, options, slots in models:
        one, other = (s.run(model, options, covariates=[v], **slots).row("Coefficients", term=v) for v in ("rate", "percent"))
        close(one["b"], 100 * other["b"], 1e-6); close(one["stat"], other["stat"], 1e-6)
        told = s.run(model, options, covariates=["tiny"], **slots)            # its ratio is told for a step there is, and not refused
        tiny = told.row("Coefficients", term="tiny")
        close(tiny["b"], 1e5 * one["b"], 1e-4); close(tiny["stat"], one["stat"], 1e-4)
        assert tiny["exp"] is None or tiny["exp"] == 0
        if model != "cox":
            with pytest.raises(Problem, match="with “1” for club have “1” for the outcome, so the model has no finite answer"):
                s.run(model, options, factors=["club"], **slots)
    # the intercept is where the predictors are nought, which for a year is 2,000 years off
    assert s.run("regression_logistic", dependent=["later"], covariates=["year"]).row("Coefficients", term="year")["b"] == pytest.approx(0.2, abs=0.05)
    df["none"] = df["visits"].where(df["region"] != 1, 0)
    for options in ({"family": "poisson"}, {"family": "negbin"}):
        with pytest.raises(Problem, match="cases with “North” for Region have “0” for the outcome"):
            study(df, known=KNOWN).run("glm", options, dependent=["none"], factors=["region"])


@pytest.mark.parametrize("family", ["logit", "poisson"])
def test_only_a_model_with_no_finite_answer_is_refused(family):
    """Two predictors that nearly repeat one another have large coefficients with large errors, and an answer all the same.
    Whether there is one is known: that of a crossed table with an empty cell runs off, and with one case in it does not."""
    rng = np.random.default_rng(4)
    x = rng.normal(size=100)
    near = x + rng.normal(size=100) * 0.001
    odds = 1 / (1 + np.exp(-3 * x))
    y = (rng.random(100) < odds).astype(float) if family == "logit" else rng.poisson(np.exp(x)).astype(float)
    X = np.column_stack([np.ones(100), x, near])
    f = models.fit_glm(y, X, family)
    assert np.max(np.sqrt(np.diag(f.cov)) * models.reach(X)) > 100, "as uncertain as one that runs off"
    assert np.allclose(X.T @ (y - f.mu), 0, atol=1e-5), "and settled: the score is nought"
    group = np.repeat([0.0, 1.0], 50)
    y = np.where(group == 1, 0.0, np.tile([1.0, 0.0], 50))
    X = np.column_stack([np.ones(100), group, x])
    with pytest.raises(Problem, match="no finite answer"):
        models.fit_glm(y, X, family)
    y[99] = 1
    assert models.fit_glm(y, X, family).beta[1] < -2


def test_the_code_shown_for_count_models_gives_the_same_figures(study):
    df = data("study")
    df["visits"] = df["visits"].where(df["clinic"] > 2, 0)          # two clinics with no visits at all, left out
    for family, other in (("poisson", {"exposure": ["score1"]}), ("negbin", {"exposure": ["score1"]}), ("poisson", {})):
        out = study(df, known=KNOWN).run("glm", {"family": family}, dependent=["visits"], covariates=["age"], factors=["gender"], fixed=["clinic"], **other)
        space = run_shown(out.result["code"], df.copy())
        model = space["model"]
        row = out.row("Coefficients", term="age")
        close(model.params["age"], row["b"], 1e-4)
        assert len(space["d"]) == model.nobs == (df["clinic"] > 2).sum() - df.loc[df["clinic"] > 2, ["age", "score1"][:1 + len(other)]].isna().any(axis=1).sum()


def test_very_many_cases_smooth_from_a_sample_and_say_so(monkeypatch):
    from tally_engine import results

    rng = np.random.default_rng(1)
    x, e = rng.normal(size=5000), rng.normal(size=5000)
    check = lambda: results.residual_check(x, e, e, np.full(5000, 0.001), 2)
    every = check()
    assert "the smooth lines, Q-Q positions and Cook's distances use every case" in every["note"] and "random 5" not in every["note"]
    monkeypatch.setattr(results, "SMOOTH_FROM", 3000)
    some = check()
    assert "the Q-Q positions and Cook's distances use every case. The smooth lines use a random 3,000." in some["note"]
    for line in ("fitted", "scale"):
        assert len(some["smooth"][line]) == 100
        a, b = np.array(every["smooth"][line]), np.array(some["smooth"][line])
        assert np.abs(np.interp(np.linspace(-2, 2, 9), *a.T) - np.interp(np.linspace(-2, 2, 9), *b.T)).max() < 0.1


def test_the_checks_smooth_lines_are_rs(s):
    """R's lowess skips along the range by hundredths of it, which a fit at every case does not match."""
    from tally_engine import results

    r = ref("large_units")["lowess"]
    df = data("study").dropna(subset=["score1", "age", "income"])
    X = np.column_stack([np.ones(len(df)), df["age"], df["income"], df["gender"] == 2]).astype(float)
    y = df["score1"].to_numpy()
    Q, _ = np.linalg.qr(X)
    fitted, h = Q @ (Q.T @ y), (Q ** 2).sum(axis=1)
    resid = y - fitted
    root = np.sqrt(np.abs(resid / np.sqrt(resid @ resid / (len(y) - 4) * (1 - h))))
    for of, theirs in ((resid, r["resid"]), (root, r["scale"])):
        line = np.array(results.smooth_line(fitted, of, points=len(y)))
        at = np.searchsorted(line[:, 0], np.array(r["x"]) - 1e-9)
        np.testing.assert_allclose(line[at, 1], theirs, atol=1e-7)
    # the ends of the line are the ends of the cases
    assert len(results.smooth_line(fitted, resid)) == 100 and results.smooth_line(fitted, resid)[-1][0] == fitted.max()


@pytest.mark.parametrize("family, says", [("poisson", "nought for every case"), ("negbin", "nought for every case"), ("logit", "0 for every case")])
def test_an_outcome_that_is_always_nought_is_refused_in_words(files, family, says):
    st = Study(files, pd.DataFrame({"y": [0.0] * 40, "x": np.arange(40.0)}), known={"y": {"measure": "scale"}, "x": {"measure": "scale"}})
    with pytest.raises(Problem, match=says):
        st.run("glm", {"family": family}, dependent=["y"], covariates=["x"])


def test_one_link_in_a_model_that_tells_nothing_is_said_with_care(study):
    """With twenty made-up predictors one looks clear by chance: the words say what the model as a whole does."""
    rng = np.random.default_rng(1)
    n, seen = 120, 0
    for _ in range(4):
        d = pd.DataFrame(rng.normal(size=(n, 12)), columns=[f"x{i}" for i in range(12)])
        d["y"], d["g"], d["o"] = rng.normal(size=n), rng.choice([0.0, 1.0], n), rng.integers(1, 5, n).astype(float)
        s = study(d)
        for proc, y in (("regression_linear", "y"), ("regression_logistic", "g"), ("regression_ordinal", "o"), ("regression_multinomial", "o")):
            out = s.run(proc, dependent=[y], covariates=[f"x{i}" for i in range(12)])
            (said,) = out.plain()
            linked = "The clearest link" in said or "more clearly than chance would give:" in said
            weak = any("not significant, " in x or "no more than could be expected" in x for x in out.sentences())
            assert ("may be chance too" in said) == (linked and weak), said
            seen += linked and weak
    assert seen >= 3
