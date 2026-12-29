"""The short Python shown under a result (procedures/sketch.py): it runs,
it agrees with the result, and it says what it leaves out."""

import contextlib
import io
import re
import warnings

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data, run_shown
from tally_engine.procedures import load_all

ITEMS = ["q1", "q2", "q3", "q4", "q5", "q6"]
SCORES = ["score1", "score2", "score3"]
MODEL = {"covariates": ["age", "income"], "factors": ["gender"]}
RUNS = {
    "frequencies": {"vars": ["region"]},
    "descriptives": {"vars": ["income"]},
    "explore": {"vars": ["income"], "by": ["gender"]},
    "crosstabs": {"rows": ["region"], "cols": ["satisfied"]},
    "tables": {"rows": ["region"], "cols": ["gender"], "summary": ["score1"]},
    "multiple_response": {"vars": ["satisfied", "event"]},
    "chart": {"show": ["score1"], "along": ["region"], "colour": ["gender"]},
    "summary_table": {"vars": ["age", "income", "q1", "satisfied", "transport"], "by": ["region"]},
    "question_grid": ({"vars": ITEMS, "by": ["gender"]}, {"ci": True, "compare": "both"}),
    "case_list": ({"vars": ["age", "gender"], "only": ["satisfied"], "sort": ["income"]}, {"order": "down"}),
    "yes_share": ({"vars": ["satisfied", "event"], "by": ["gender"]}, {"target": 60}),
    "net_score": ({"vars": ITEMS, "by": ["gender"]}, {"count": "two"}),
    "careless": ({"vars": ITEMS, "time": ["age"]}, {"run": 4, "fast": "half"}),
    "wave_change": ({"vars": [*ITEMS, "score1", "gender"], "by": ["region"]}, {"since": "first"}),
    "means": ({"vars": ["score1"], "by": ["region"]}, {"anova": True}),
    "rates": {"events": ["visits"], "base": ["age"], "by": ["region"]},
    "ttest_one": ({"vars": ["score1"]}, {"value": 60}),
    "ttest_independent": {"vars": ["score1"], "by": ["gender"]},
    "paired_change": {"first": [*ITEMS[:2], "score1"], "second": [*ITEMS[2:4], "score2"]},
    "ttest_paired": {"first": ["score1"], "second": ["score2"]},
    "equivalence_independent": ({"vars": ["score1"], "by": ["gender"]}, {"margin": 0.5}),
    "equivalence_paired": ({"first": ["score1"], "second": ["score2"]}, {"margin": 0.5}),
    "anova_oneway": ({"vars": ["score1"], "by": ["region"]}, {"posthoc": "games_howell"}),
    "anova_factorial": {"dependent": ["score1"], "factors": ["region", "gender"], "covariates": ["age"]},
    "anova_repeated": {"measures": SCORES},
    "manova": {"dependents": SCORES, "factors": ["region"]},
    "correlations": ({"vars": ["age", *SCORES]}, {"missing": "listwise"}),
    "partial_correlation": {"vars": ["score1", "score2"], "controls": ["age"]},
    "regression_linear": {"dependent": ["score1"], **MODEL},
    "key_drivers": {"dependent": ["score1"], "covariates": ["age", "score2", "score3"], "factors": ["gender"]},
    "regression_logistic": {"dependent": ["satisfied"], **MODEL},
    "glm": {"dependent": ["visits"], **MODEL},
    "regression_multinomial": {"dependent": ["transport"], "covariates": ["age"], "factors": ["gender"]},
    "regression_ordinal": {"dependent": ["worry"], "covariates": ["age"], "factors": ["gender", "region"]},
    "mixed": {"dependent": ["score1"], "covariates": ["age"], "factors": ["gender"], "cluster": ["clinic"]},
    "gee": {"dependent": ["score1"], "covariates": ["age"], "factors": ["gender"], "cluster": ["clinic"]},
    "mediation": ({"x": ["age"], "m": ["score1"], "y": ["score2"]}, {"samples": 200}),
    "moderation": {"x": ["age"], "w": ["score2"], "y": ["score1"]},
    "chisquare_gof": {"vars": ["transport"]},
    "binomial_test": {"vars": ["satisfied"]},
    "runs_test": {"vars": ["score1"]},
    "normality": {"vars": ["score1"]},
    "mann_whitney": {"vars": ["score1"], "by": ["gender"]},
    "kruskal_wallis": {"vars": ["score1"], "by": ["region"]},
    "median_test": {"vars": ["score1"], "by": ["region"]},
    "wilcoxon": {"first": ["score1"], "second": ["score2"]},
    "friedman": {"measures": SCORES},
    "cochran_q": {"measures": ["satisfied", "event", "yes"]},
    "mcnemar": {"first": ["satisfied"], "second": ["event"]},
    "bayes_ttest_one": {"vars": ["score1"]},
    "bayes_ttest_independent": {"vars": ["score1"], "by": ["gender"]},
    "bayes_ttest_paired": {"first": ["score1"], "second": ["score2"]},
    "bayes_anova": {"vars": ["score1"], "by": ["region"]},
    "bayes_correlation": {"vars": ["score1", "score2"]},
    "bayes_crosstab": {"rows": ["region"], "cols": ["satisfied"]},
    "bayes_proportion": {"vars": ["satisfied"]},
    "bayes_regression": {"dependent": ["score1"], "covariates": ["age"]},
    "reliability": ({"items": ITEMS[:3]}, {"reverse": "q2"}),
    "agreement": {"raters": ITEMS[:2]},
    "factor": ({"vars": ITEMS}, {"method": "paf", "rotation": "oblimin", "count": "fixed", "n": 2, "hide": 0}),
    "correspondence": {"row": ["region"], "column": ["transport"]},
    "kmeans": {"vars": SCORES},
    "hierarchical": {"vars": SCORES},
    "latent_class": ({"vars": ITEMS}, {"how": "fixed", "k": 2}),
    "discriminant": {"group": ["region"], "vars": SCORES},
    "tree": {"dependent": ["satisfied"], "covariates": ["age"], "factors": ["region"]},
    "roc": ({"tests": ["score1", "age"], "state": ["satisfied"]}, {"event": "0"}),
    "kaplan_meier": {"time": ["time"], "event": ["event"], "by": ["gender"]},
    "cox": ({"time": ["time"], "event": ["event"], "covariates": ["age"], "factors": ["gender"]}, {"happened": "0"}),
    "how_many_at_a_time": ({"start": ["came"], "end": ["went"], "by": ["gender"]}, {"every": "month"}),
    "control_chart": {"series": ["value"], "time": ["when"]},
    "autocorrelation": {"series": ["value"], "time": ["when"]},
    "decomposition": {"series": ["value"], "time": ["when"]},
    "smoothing": ({"series": ["value"], "time": ["when"]}, {"kind": "simple"}),
    "arima": {"series": ["value"], "time": ["when"]},
    "missing_analysis": {"vars": ["score1", "income"]},
    "multiple_imputation": ({"vars": ["score1", "score2", "income"]}, {"m": 3}),
    "meta_analysis": {"effect": ["effect"], "se": ["error"]},
    "propensity": {"treatment": ["satisfied"], "covariates": ["age"], "factors": ["gender"], "outcome": ["score3"]},
    "rake": ({"vars": ["gender"]}, {"targets": [{"vars": ["gender"], "cells": [{"at": ["1"], "share": 50}, {"at": ["2"], "share": 50}]}]}),
    "nonresponse": {"answered": ["satisfied"], "factors": ["region"], "covariates": ["age"], "start": ["wt"]},
    "cfa": {"items": ITEMS[:3]},
    "path_model": ({"used": ["age", "score1", "score2", "score3"]}, {"paths": [{"to": "score1", "from": ["age"]}, {"to": "score2", "from": ["score1"]}, {"to": "score3", "from": ["score2"]}]}),
}


@pytest.fixture(scope="module")
def frame():
    return study_frame()


def study_frame():
    """The study data, with a series whose periods are out of order, a few studies, and gaps."""
    df = data("study").copy()
    rng = np.random.default_rng(5)
    df["yes"] = rng.integers(0, 2, len(df))
    df["when"] = rng.permutation(len(df)) + 1.0
    df["value"] = 50 + 10 * np.sin(df["when"] * np.pi / 6) + rng.normal(0, 3, len(df))
    df["effect"], df["error"] = np.nan, np.nan
    df.loc[:11, "effect"], df.loc[:11, "error"] = rng.normal(0.3, 0.3, 12), rng.uniform(0.1, 0.3, 12)
    df.loc[df.index % 9 == 0, "income"] = np.nan
    df["came"] = pd.Timestamp("2024-01-01") + pd.to_timedelta(np.arange(len(df)) % 500, "D")
    df["went"] = (df["came"] + pd.to_timedelta(20 + np.arange(len(df)) * 7 % 400, "D")).where(np.arange(len(df)) % 3 > 0)
    df["arm"] = np.random.default_rng(6).choice(["Drug A", "Nobody's drug", "Placebo"], len(df))
    return df


def shown(out, df):
    """Run the lines as a person would, on the file downloaded as CSV: (what they print, what they leave behind)."""
    said = io.StringIO()
    with warnings.catch_warnings(), contextlib.redirect_stdout(said):
        warnings.simplefilter("ignore")
        space = run_shown(out.result["code"], pd.read_csv(io.StringIO(df.to_csv(index=False))))
    return said.getvalue(), space


def says(said: str, figure: float, close: float = 1e-6) -> bool:
    """Whether the lines print this figure, whatever the digits they print it to."""
    return any(abs(float(x) - figure) <= close * max(1, abs(figure)) for x in re.findall(r"-?\d+\.?\d*(?:e[-+]?\d+)?", said))


def test_every_analysis_is_here():
    assert set(RUNS) == {p.id for p in load_all().values() if p.needs_file}


@pytest.mark.parametrize("proc", RUNS)
def test_the_lines_run_and_leave_nothing_out_in_silence(files, frame, proc):
    slots, options = RUNS[proc] if isinstance(RUNS[proc], tuple) else (RUNS[proc], {})
    out = Study(files, frame).run(proc, options, **slots)
    said, _ = shown(out, frame)
    assert said.strip()
    assert ("Not in these lines" in out.result["code"]) == (proc in ("propensity", "kmeans"))


def same_model(rows, model, close: float):
    """Every coefficient of the result, with its standard error, is in the model the lines fitted.
    close: how near the standard error is, as a share of it."""
    b, se = np.asarray(model.params, dtype=float).ravel(), np.asarray(model.bse, dtype=float).ravel()
    for r in rows:
        near = np.isclose(b, r["b"], rtol=max(2e-3, close / 10), atol=1e-9) & np.isclose(se, r["se"], rtol=close, atol=1e-9)
        assert near.any(), (r["term"], r["b"], r["se"], list(zip(b, se)))


@pytest.mark.parametrize("proc, options, extra", [
    ("regression_linear", {}, {}),
    ("regression_linear", {"robust": True}, {}),
    ("regression_linear", {}, {"cluster": ["clinic"]}),
    ("regression_linear", {}, {"fixed": ["region"]}),
    ("regression_logistic", {}, {}),
    ("regression_logistic", {"event": "0"}, {}),
    ("regression_logistic", {}, {"cluster": ["clinic"]}),
    ("regression_logistic", {}, {"fixed": ["clinic"]}),
    ("glm", {"family": "poisson"}, {"cluster": ["clinic"]}),
    ("glm", {"family": "poisson"}, {"exposure": ["age"], "fixed": ["region"]}),
    ("glm", {"family": "gamma"}, {}),
    ("glm", {"family": "poisson"}, {"together": ["age", "gender"]}),
    ("glm", {"family": "negbin"}, {"together": ["age", "gender"]}),
    ("glm", {"family": "gamma"}, {"cluster": ["clinic"]}),
    ("glm", {"family": "negbin"}, {}),
    ("glm", {"family": "probit"}, {}),
    ("regression_linear", {}, {"together": ["age", "gender"]}),
    ("regression_linear", {}, {"together": ["age", "score2"], "fixed": ["region"]}),
    ("regression_logistic", {}, {"together": ["gender", "age"]}),
    ("mixed", {}, {"cluster": ["clinic"], "together": ["gender", "score2"]}),
    ("mixed", {}, {"cluster": ["clinic"]}),
    ("mixed", {"reml": False}, {"cluster": ["clinic"], "slope": ["age"]}),
])
def test_a_models_lines_give_its_coefficients(files, frame, proc, options, extra):
    outcome = {"regression_logistic": "satisfied", "regression_linear": "score1", "mixed": "score1"}.get(proc) or {"gamma": "time", "probit": "satisfied"}.get(options["family"], "visits")
    out = Study(files, frame).run(proc, options, dependent=[outcome], covariates=["age", "score2"], factors=["gender"], **extra)
    _, space = shown(out, frame)
    same_model([r for r in out.table("Fixed effects" if proc == "mixed" else "Coefficients")["rows"] if extra.get("fixed") is None or r["term"] != "(Intercept)"], space["model"],
               0.1 if "a little different from these" in out.result["code"] else 2e-3)


@pytest.mark.parametrize("extra", [{}, {"cluster": ["clinic"]}])
def test_a_weighted_models_lines_come_near_its_coefficients(files, frame, extra):
    out = Study(files, frame, weight="wt").run("regression_linear", dependent=["score1"], covariates=["age", "score2"], factors=["gender"], **extra)
    assert "a little different from these" in out.result["code"]
    same_model(out.table("Coefficients")["rows"], shown(out, frame)[1]["model"], 0.03)


def test_other_lines_give_the_figures_of_the_result(files, frame):
    s = Study(files, frame)

    def number(out, name):
        return shown(out, frame)[1][name]

    out = s.run("reliability", {"reverse": "q2"}, items=ITEMS[:3])
    assert number(out, "alpha") == pytest.approx(out.table("Reliability")["rows"][0]["alpha"])
    out = s.run("meta_analysis", {}, effect=["effect"], se=["error"])
    assert number(out, "tau2") == pytest.approx(out.table("agree")["rows"][0]["tau2"], abs=1e-6)
    for options in ({"rotation": "none"}, {}, {"method": "paf"}, {"method": "paf", "rotation": "quartimax"}, {"rotation": "oblimin"}):
        out = s.run("factor", {"count": "fixed", "n": 2, "hide": 0, **options}, vars=ITEMS)
        table = next(t for t in out.tables() if t["title"] in ("Pattern matrix", "Rotated loadings", "Loadings"))
        ours = np.sort(np.abs([[r["f0"], r["f1"]] for r in table["rows"]]).ravel())
        assert np.sort(np.abs(number(out, "loadings")).to_numpy().ravel() if hasattr(number(out, "loadings"), "to_numpy") else np.abs(number(out, "loadings")).ravel()) == pytest.approx(ours, abs=2e-4)
    out = s.run("chisquare_gof", {"expected": "20, 50, 10, 20"}, vars=["transport"])
    assert says(shown(out, frame)[0], out.table('Test')['rows'][0]['chi'])
    out = s.run("multiple_imputation", {"m": 3, "seed": 4}, vars=["score1", "score2", "income"])
    assert all(says(shown(out, frame)[0], r['mean']) for r in out.table("Pooled means")["rows"])
    out = s.run("smoothing", {"kind": "simple", "horizon": 3}, series=["value"], time=["when"])
    assert says(shown(out, frame)[0], out.table('Forecast')['rows'][0]['mean'])


def test_the_lines_say_what_they_leave_out(files, frame):
    weighted = Study(files, frame, weight="wt")
    out = weighted.run("ttest_independent", vars=["score1", "score2"], by=["gender"])
    assert "# Not in these lines: the weight (wt); score2.\n" in out.result["code"] and "Copy script" in out.result["code"]
    assert "w = df" not in out.result["code"]
    shown(out, frame)
    # an analysis with no weighted form says so on the result, and its lines need not
    assert "Not in these lines" not in weighted.run("kruskal_wallis", vars=["score1"], by=["region"]).result["code"]
    # these use it
    for proc, slots in (("frequencies", {"vars": ["region"]}), ("descriptives", {"vars": ["score1"]}), ("regression_linear", {"dependent": ["score1"], "covariates": ["age"]})):
        out = weighted.run(proc, **slots)
        assert "Not in these lines" not in out.result["code"], proc
        shown(out, frame)
    out = Study(files, frame, weight="wt", design={"kind": "survey", "strata": "region", "cluster": None}).run("descriptives", vars=["score1"])
    assert "# Not in these lines: the sample's strata and clusters.\n" in out.result["code"]
    out = Study(files, frame, filter={"expr": "age > 30\nand age < 60"}).run("descriptives", vars=["score1"])
    assert "# Select cases first, which these lines do not do: age > 30 and age < 60\n" in out.result["code"]


def test_a_frequency_weight_and_a_split_are_in_the_lines(files, frame):
    counted = frame.assign(times=1 + frame["id"].astype(int) % 3)
    out = Study(files, counted, weight="times", design={"kind": "frequency"}).run("ttest_one", {"value": 60}, vars=["score1"])
    assert "Not in these lines" not in out.result["code"]
    assert says(shown(out, counted)[0], out.table('test')['rows'][0]['t'])
    s = Study(files, frame, split=["gender"])
    out = s.run("ttest_one", {"value": 60}, vars=["score1"])
    assert "df = df[df['gender'] == 1]  # the first group" in out.result["code"]
    first = next(b for b in out.result["blocks"] if b["type"] == "table" and any("t" in r for r in b["rows"]))
    assert says(shown(out, frame)[0], next(r['t'] for r in first['rows'] if 't' in r))


def test_a_variable_named_only_in_the_opening_lines_is_still_left_out(files, frame):
    """Its missing code is masked, or the filter names it, and the test itself never touches it."""
    s = Study(files, frame, filter={"expr": "score3 > 0"})
    next(v for v in s.meta["variables"] if v["name"] == "score2")["missing"] = [99.0]
    files.write_meta(s.meta)
    out = s.run("ttest_one", {"value": 60}, vars=["score1", "score2", "score3"])
    assert "df['score2'].mask" in out.result["code"]
    assert "# Not in these lines: score2, score3.\n" in out.result["code"]
    split = Study(files, frame, split=["gender"], weight="wt").run("ttest_one", vars=["score1", "score2"])
    assert "# Not in these lines: the weight (wt); score2.\n" in split.result["code"]


def test_the_lines_follow_the_options(files, frame):
    s = Study(files, frame)

    def printed(proc, options, **slots):
        out = s.run(proc, options, **slots)
        return out, shown(out, frame)[0]

    # an equivalence test: the margin in either unit, and one side or both
    for proc, slots in (("equivalence_independent", {"vars": ["score1"], "by": ["gender"]}), ("equivalence_paired", {"first": ["score1"], "second": ["score2"]})):
        for options in ({"margin": 0.5}, {"margin": 2, "units": "raw"}, {"margin": 0.5, "side": "lower"}, {"margin": 0.5, "side": "higher"}):
            out, said = printed(proc, options, **slots)
            tests = out.table("Tests against")["rows"][:-1]
            assert len(tests) == (1 if options.get("side") else 2) and all(says(said, r["t"]) and says(said, r["p"]) for r in tests), (proc, options)
    # latent classes: the same top, weighted or not, whether or not cases with gaps count
    for weight in (None, "wt"):
        for gaps in ("use", "out"):
            out = Study(files, frame, weight=weight).run("latent_class", {"how": "fixed", "k": 2, "most": 2, "gaps": gaps}, vars=ITEMS)
            assert "Not in these lines" not in out.result["code"] and says(shown(out, frame)[0], out.table("How many")["rows"][-1]["ll"], 1e-6)
    # the category the others are compared with
    out = s.run("regression_multinomial", {"reference": "Bus"}, dependent=["transport"], covariates=["age"])
    said, space = shown(out, frame)
    for r in out.table("Coefficients")["rows"]:
        if r.get("b") is not None:
            assert says(said, r['b'], 1e-3), r
    # robust standard errors are not offered with fixed effects, and the result gives ordinary ones
    out = s.run("regression_linear", {"robust": True}, dependent=["score1"], covariates=["age"], fixed=["region"])
    same_model([r for r in out.table("Coefficients")["rows"] if r["term"] != "(Intercept)"], shown(out, frame)[1]["model"], 2e-3)
    for on in (True, False):
        out, _ = printed("kmeans", {"standardise": on}, vars=["age", "score1"])
        sizes = np.bincount(shown(out, frame)[1]["km"].labels_)
        assert sorted(sizes) == sorted(r["n"] for r in out.table("Cluster sizes")["rows"] if "n" in r and not r.get("_total"))
        out, _ = printed("hierarchical", {"standardise": on}, vars=["age", "score1"])
        assert ("z = d\n" in out.result["code"]) is not on
    out, said = printed("autocorrelation", {"difference": True, "lags": 3}, series=["value"], time=["when"])
    assert all(says(said, r['acf']) for r in out.table("value")["rows"])
    for event in ("0", "1"):
        out, said = printed("roc", {"event": event}, tests=["score1"], state=["satisfied"])
        assert says(said, out.table('Area under')['rows'][0]['auc'])
    for structure in ("ar1", "exchangeable", "independence"):
        out = s.run("gee", {"structure": structure}, dependent=["score1"], covariates=["age"], factors=["gender"], cluster=["clinic"])
        code = out.result["code"].replace("model = ", "model = kept = ")
        out.result["code"] = code
        same_model(out.table("Coefficients")["rows"], shown(out, frame)[1]["kept"], 2e-3)
    empty, one = (printed("multiple_response", {"counted": c}, vars=["satisfied", "event"])[1] for c in ("", "1"))
    assert empty == one and "nan" not in one.lower()
    out, _ = printed("bayes_ttest_one", {"side": "higher", "value": 55}, vars=["score1"])
    assert "# Not in these lines: the direction looked for" in out.result["code"]
    out, said = printed("meta_analysis", {"exp": True}, effect=["effect"], se=["error"])
    assert says(said, out.table('Pooled')['rows'][0]['est'])


def test_a_model_is_against_the_placebo_and_its_lines_too(files, frame):
    """The placebo comes last in the alphabet, and it is what the drugs are measured against."""
    given = frame.assign(arm=frame["arm"].replace("Placebo", "The hospital's usual care"))
    for proc, outcome, table in (("regression_linear", "score1", "Coefficients"), ("regression_logistic", "satisfied", "Coefficients")):
        out = Study(files, given).run(proc, dependent=[outcome], covariates=["age"], factors=["arm"])
        rows = out.table(table)["rows"]
        assert {r["term"] for r in rows} == {"(Intercept)", "age", "arm: Drug A", "arm: Nobody's drug"}
        same_model(rows, shown(out, given)[1]["model"], 2e-3)
