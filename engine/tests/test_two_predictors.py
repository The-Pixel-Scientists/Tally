"""Two predictors that work together in a model: the test of it, and what the
model expects of each combination, held against statsmodels."""

import re

import numpy as np
import pytest
from tally_engine import chooser
from tally_engine.datasets import Problem
from tally_engine.procedures import run

pd = pytest.importorskip("pandas")
smf = pytest.importorskip("statsmodels.formula.api")
sm = pytest.importorskip("statsmodels.api")


@pytest.fixture
def people():
    rng = np.random.default_rng(88)
    n = 400
    d = pd.DataFrame({"arm": rng.choice(["Drug", "Placebo"], n), "dose": rng.choice(["Low", "Middle", "High"], n), "age": rng.normal(50, 12, n).round(1), "bmi": rng.normal(27, 4, n).round(1), "ward": rng.integers(1, 21, n).astype(float)})
    drug = (d.arm == "Drug").to_numpy(float)
    d["score"] = (20 + 0.1 * d.age - drug * d.dose.map({"Low": 0, "Middle": 3, "High": 7}) + d.ward.map(dict(zip(range(1, 21), rng.normal(0, 2, 20)))) + rng.normal(0, 4, n)).round(2)
    d["well"] = (rng.random(n) < 1 / (1 + np.exp(-(-0.4 + drug * (0.08 * (d.age - 50)))))).map({True: "Yes", False: "No"})
    return d


def model(files, d, procedure, slots, **options):
    meta = files.adopt("people", d.copy(), {}, {"kind": "upload"})
    out = run(procedure, {"slots": slots, "options": options}, files, meta)
    return out, {b["title"]: b for b in out["blocks"] if b["type"] == "table"}, next(b["text"] for b in out["blocks"] if b.get("plain"))


def expected(tables):
    return next(b for title, b in tables.items() if title.startswith("What the model expects"))["rows"]


def the_test(tables):
    return next(b for title, b in tables.items() if "work together" in title)["rows"][0]


def test_two_groupings_in_a_linear_regression(files, people):
    out, tables, plain = model(files, people, "regression_linear", {"dependent": ["score"], "covariates": ["age"], "factors": ["arm", "dose"], "together": ["arm", "dose"]})
    fit = smf.ols("score ~ age + C(arm, Treatment('Placebo')) * C(dose)", people).fit()
    both = [n for n in fit.params.index if ":" in n]
    F = fit.f_test(np.eye(len(fit.params))[[list(fit.params.index).index(n) for n in both]])
    row = the_test(tables)
    assert (row["stat"], row["p"]) == pytest.approx((float(F.fvalue), float(F.pvalue)), rel=1e-6) and (row["df1"], row["df2"]) == (2, 393)
    at = pd.DataFrame([{"arm": r["line"] if r["line"] in ("Drug", "Placebo") else r["foot"], "dose": r["foot"] if r["line"] in ("Drug", "Placebo") else r["line"], "age": people.age.mean()} for r in expected(tables)])
    said = fit.get_prediction(at).summary_frame()
    for r, (_, s) in zip(expected(tables), said.iterrows()):
        assert (r["est"], r["lo"], r["hi"]) == pytest.approx((s["mean"], s["mean_ci_lower"], s["mean_ci_upper"]), rel=1e-6)
    assert re.search(r"The effect of arm depends on dose: the gap between “(Drug|Placebo)” and “(Drug|Placebo)” is widest at “High” \([\d.]+ against [\d.]+\) and narrowest at “Low”", plain), plain
    chart = next(b["chart"] for b in out["blocks"] if b["type"] == "chart" and b["chart"]["kind"] == "line")
    assert chart["x"] == ["Low", "Middle", "High"] and len(chart["series"]) == 2, "what goes in order runs along the foot"


def test_a_measure_and_a_grouping_in_a_logistic_regression(files, people):
    out, tables, plain = model(files, people, "regression_logistic", {"dependent": ["well"], "covariates": ["age"], "factors": ["arm"], "together": ["age", "arm"]})
    fit = smf.logit("yes ~ age * C(arm, Treatment('Placebo'))", people.assign(yes=(people.well == "Yes").astype(int))).fit(disp=0)
    z = fit.tvalues.iloc[-1]
    assert the_test(tables)["stat"] == pytest.approx(z ** 2, rel=1e-3) and the_test(tables)["df1"] == 1
    rows = expected(tables)
    assert [r["foot"].split()[0] for r in rows] == ["Low", "Average", "High"] * 2
    ages = [people.age.mean() + k * people.age.std(ddof=0) for k in (-1, 0, 1)]
    for r, a in zip(rows, ages * 2):
        assert r["est"] == pytest.approx(100 * float(fit.predict(pd.DataFrame({"age": [a], "arm": [r["line"]]})).iloc[0]), rel=1e-4)
        assert 0 < r["lo"] < r["est"] < r["hi"] < 100
    assert "%" in plain and "depends on" in plain


def test_two_measures_and_a_weight(files, people):
    _, tables, _ = model(files, people, "regression_linear", {"dependent": ["score"], "covariates": ["age", "bmi"], "factors": [], "together": ["age", "bmi"]}, chart=False)
    assert any("Those of age and bmi are high here because the two put together are made from them" in f for f in tables["Coefficients"]["footnotes"])
    assert len(expected(tables)) == 9 and "Low and High are a standard deviation below and above the average." in str(tables)


def test_a_mixed_model(files, people):
    out, tables, plain = model(files, people, "mixed", {"dependent": ["score"], "covariates": [], "factors": ["arm", "dose"], "cluster": ["ward"], "together": ["dose", "arm"]})
    fit = smf.mixedlm("score ~ C(arm, Treatment('Placebo')) * C(dose)", people, groups=people.ward).fit(reml=True)
    at = [list(fit.fe_params.index).index(n) for n in fit.fe_params.index if ":" in n]
    b, V = fit.fe_params.to_numpy()[at], fit.cov_params().to_numpy()[np.ix_(at, at)]
    # statsmodels works its covariance out from the likelihood's curve; lme4 has 51.6134741, as here
    assert the_test(tables)["stat"] * the_test(tables)["df1"] == pytest.approx(51.6134741, rel=1e-6)
    assert the_test(tables)["stat"] * the_test(tables)["df1"] == pytest.approx(float(b @ np.linalg.solve(V, b)), rel=1e-2) and plain.endswith("being alike.") and "widest at “High”" in plain
    assert "lmer" not in out["code"] and ":C(arm" in out["code"].replace(" ", "")


def test_with_fixed_effects_there_is_a_test_and_no_level_to_speak_of(files, people):
    _, tables, plain = model(files, people, "regression_linear", {"dependent": ["score"], "covariates": ["age"], "factors": ["arm", "dose"], "fixed": ["ward"], "together": ["arm", "dose"]})
    fit = smf.ols("score ~ age + C(arm, Treatment('Placebo')) * C(dose) + C(ward)", people).fit()
    both = [i for i, n in enumerate(fit.params.index) if ":" in n]
    assert the_test(tables)["stat"] == pytest.approx(float(fit.f_test(np.eye(len(fit.params))[both]).fvalue), rel=1e-6)
    assert not [t for t in tables if t.startswith("What the model expects")]
    gaps = {r["foot"]: (r["est"], r["lo"], r["hi"]) for r in tables["The effect of arm at each dose"]["rows"]}
    names = list(fit.params.index)
    for dose in ("Low", "Middle", "High"):
        of = np.zeros(len(names))
        of[[i for i, n in enumerate(names) if "[T.Drug]" in n and (":" not in n or f"[T.{dose}]" in n)]] = 1
        t = fit.t_test(of)
        assert gaps[dose] == pytest.approx((float(t.effect[0]), *t.conf_int()[0]), rel=1e-6)
    assert re.search(r"the difference for “Drug” against “Placebo” runs from -[\d.]+ at “High” to -?[\d.]+ at “Low”\.$", plain), plain


def test_counts_and_their_exposure(files, people):
    people["years"] = np.linspace(1, 3, len(people))
    people["falls"] = np.random.default_rng(3).poisson(people.years * np.exp(0.2 + 0.03 * (people.age - 50) * (people.arm == "Drug")))
    _, tables, plain = model(files, people, "glm", {"dependent": ["falls"], "covariates": ["age"], "factors": ["arm"], "exposure": ["years"], "together": ["arm", "age"]}, family="poisson")
    fit = smf.glm("falls ~ age * C(arm, Treatment('Placebo'))", people, family=sm.families.Poisson(), exposure=people.years).fit()
    assert the_test(tables)["stat"] == pytest.approx(fit.tvalues.iloc[-1] ** 2, rel=1e-5)
    row = next(r for r in expected(tables) if r["line"] == "Drug" and r["foot"].startswith("High"))
    at = pd.DataFrame({"age": [people.age.mean() + people.age.std(ddof=0)], "arm": ["Drug"]})
    assert row["est"] == pytest.approx(float(fit.predict(at, exposure=[1]).iloc[0]), rel=1e-6) and "widest at “High" in plain


def test_on_average_across_the_population(files, people):
    _, tables, plain = model(files, people, "gee", {"dependent": ["score"], "covariates": [], "factors": ["arm", "dose"], "cluster": ["ward"], "together": ["arm", "dose"]})
    at = people.sort_values("ward", kind="stable")
    fit = smf.gee("score ~ C(arm, Treatment('Placebo')) * C(dose)", "ward", at, cov_struct=sm.cov_struct.Exchangeable()).fit(maxiter=100, cov_type="bias_reduced")
    both = [i for i, n in enumerate(fit.params.index) if ":" in n]
    b, V = fit.params.to_numpy()[both], fit.cov_params().to_numpy()[np.ix_(both, both)]
    assert the_test(tables)["stat"] == pytest.approx(float(b @ np.linalg.solve(V, b)) / len(both), rel=1e-6) and plain.endswith("being alike.")


def test_how_soon_and_for_whom(files, people):
    rng = np.random.default_rng(5)
    people["days"] = np.ceil(100 * rng.exponential(1, len(people)) / np.exp((people.arm == "Drug") * people.dose.map({"Low": 0.0, "Middle": 0.4, "High": 1.3}))) + rng.random(len(people))
    people["died"] = np.where(people.days < 150, "Yes", "No")
    people["days"] = people.days.clip(upper=150)
    out, tables, plain = model(files, people, "cox", {"time": ["days"], "event": ["died"], "covariates": ["age"], "factors": ["arm", "dose"], "together": ["arm", "dose"]})
    fit = smf.phreg("days ~ age + C(arm, Treatment('Placebo')) * C(dose, Treatment('Low'))", people, status=(people.died == "Yes").astype(int), ties="efron").fit()
    names, V = fit.model.exog_names, fit.cov_params()
    rows = {r["foot"]: r for r in tables["The effect of arm at each dose"]["rows"]}
    for dose in ("Low", "Middle", "High"):
        of = np.array([float("[T.Drug]" in n and (":" not in n or f"[T.{dose}]" in n)) for n in names])
        b, se = float(of @ fit.params), float(np.sqrt(of @ V @ of))
        assert (rows[dose]["est"], rows[dose]["lo"], rows[dose]["hi"]) == pytest.approx((np.exp(b), np.exp(b - 1.959964 * se), np.exp(b + 1.959964 * se)), rel=1e-4)
    assert re.search(r"the hazard ratio for “Drug” against “Placebo” runs from [\d.]+ at “Low” to [\d.]+ at “High”\.$", plain), plain


@pytest.mark.parametrize("together, said", [(["arm"], "needs another predictor"), (["arm", "bmi"], "among the predictors as well")])
def test_two_are_chosen_from_the_predictors(files, people, together, said):
    with pytest.raises(Problem, match=said):
        model(files, people, "regression_linear", {"dependent": ["score"], "covariates": ["age"], "factors": ["arm", "dose"], "together": together})


def test_a_trial_with_missed_visits_goes_to_a_model_that_keeps_everybody(files):
    rows = [{"patient": f"P{i:02d}", "arm": "Drug" if i % 2 else "Placebo", "visit": v, "score": 20 + i * 7 % 11 - k * (4 if i % 2 else 1) + (i * 5 + k * 3) % 4}
            for i in range(50) for k, v in enumerate(("Baseline", "Month 3", "Month 6")) if k == 0 or (i + k) % 6]
    meta = files.adopt("trial", pd.DataFrame(rows), {}, {"kind": "upload"})
    said = next(c for c in chooser.cautions(files, meta, "groups", {"outcome": ["score"], "groups": ["arm", "visit"]}) if c["kind"] == "same_people")
    assert (said["goal"], said["fills"]) == ("predict", {"outcome": ["score"], "predictors": ["arm", "visit"], "cluster": ["patient"]}) and "keeps those too" in said["text"] and "fix" not in said
    best = chooser.suggest_tried(files, meta, "predict", said["fills"])[0]
    assert best["procedure"] == "mixed" and best["slots"]["together"] == ["arm", "visit"] and "differs between the groups of arm" in best["why"]
    out = run("mixed", {"slots": best["slots"], "options": {}}, files, meta)
    assert "widest at “Month 6”" in next(b["text"] for b in out["blocks"] if b.get("plain"))


def test_a_combination_with_nobody_in_it_or_one_answer_is_named(files, people):
    slots = {"covariates": [], "factors": ["arm", "dose"], "together": ["arm", "dose"]}
    corner = (people.arm == "Drug") & (people.dose == "High")
    with pytest.raises(Problem, match="No case is both “Drug” on arm and “High” on dose, so how the two work together cannot be told. Take them out of the box"):
        model(files, people[~corner].reset_index(drop=True), "regression_linear", {"dependent": ["score"], **slots})
    people.loc[corner, "well"] = "No"
    for procedure, more, options in (("regression_logistic", {}, {}), ("mixed", {"cluster": ["ward"]}, {"family": "logit"})):
        with pytest.raises(Problem, match=f"All {corner.sum()} cases with both “Drug” for arm and “High” for dose have “No” for the outcome"):
            model(files, people, procedure, {"dependent": ["well"], **slots, **more}, **options)


def test_an_arm_never_seen_at_a_visit_is_not_asked_about(files):
    rows = [{"patient": f"P{i:02d}", "arm": "Drug" if i % 2 else "Placebo", "visit": v, "score": 20 + i * 7 % 11 - k + (i * 5 + k * 3) % 4}
            for i in range(50) for k, v in enumerate(("Baseline", "Month 3", "Month 6")) if k < 2 or i % 2]
    meta = files.adopt("trial", pd.DataFrame(rows), {}, {"kind": "upload"})
    best = chooser.suggest_tried(files, meta, "predict", {"outcome": ["score"], "predictors": ["arm", "visit"], "cluster": ["patient"]})[0]
    assert best["procedure"] == "mixed" and "together" not in best["slots"]
