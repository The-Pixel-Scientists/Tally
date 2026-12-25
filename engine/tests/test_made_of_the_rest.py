"""A total beside the answers it adds up, a copy beside the first, and the one group that stops a model."""

import tracemalloc

import numpy as np
import pandas as pd
import pytest
from conftest import run_shown
from scipy import stats

from tally_engine import models
from tally_engine.datasets import Problem

Q = [f"q{i}" for i in range(1, 6)]


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(3)
    lean = rng.normal(size=200)
    df = pd.DataFrame({q: np.clip(np.round(3 + lean + rng.normal(size=200)), 1, 5) for q in Q})
    df["total"], df["average"] = df[Q].sum(axis=1), df[Q].mean(axis=1)
    df["country"] = rng.choice(["Kenya", "Ghana", "Peru", "Chile"], 200)
    df["continent"] = df["country"].map({"Kenya": "Africa", "Ghana": "Africa", "Peru": "America", "Chile": "America"})
    df["wave"], df["clinic"] = rng.choice([1.0, 2.0], 200), np.repeat(np.arange(40.0), 5)
    df["left"] = 20 - df["wave"] * 5
    df["yes"], df["visits"] = (df["total"] + rng.normal(size=200) * 5 > 15).astype(int), rng.poisson(1.5, 200)
    df["club"] = np.where(rng.random(200) < 0.1, "Chess", np.where(rng.random(200) < 0.5, "Football", "Rugby"))
    df.loc[df["club"] == "Chess", ["yes", "visits"]] = 1, 0
    return df


@pytest.fixture
def s(df, study):
    return study(df, known={v: {"measure": "scale"} for v in [*Q, "total", "average", "left", "wave", "visits"]})


@pytest.mark.parametrize("procedure, slots, options", [
    ("regression_linear", {"dependent": ["total"], "covariates": Q}, {}), ("regression_linear", {"dependent": ["total"], "covariates": Q, "fixed": ["country"]}, {}),
    ("anova_factorial", {"dependent": ["total"], "factors": ["country"], "covariates": Q}, {}), ("glm", {"dependent": ["total"], "covariates": Q}, {"family": "gaussian"}),
    ("mixed", {"dependent": ["total"], "covariates": Q, "cluster": ["clinic"]}, {}), ("gee", {"dependent": ["total"], "covariates": Q, "cluster": ["clinic"]}, {}),
    ("moderation", {"x": ["total"], "w": ["q1"], "y": ["average"]}, {}), ("mediation", {"x": ["q1"], "m": ["total"], "y": ["average"]}, {}),
])
def test_a_total_is_not_tested_against_what_it_is_made_of(s, procedure, slots, options):
    """F was 580,014,173,346,331,757,275,045,167,104."""
    with pytest.raises(Problem, match=f"^{slots.get('dependent', ['average'])[0]} follows exactly from the variables beside it.*nothing left to test"):
        s.run(procedure, options, **slots)


@pytest.mark.parametrize("procedure, slots, which", [
    ("regression_linear", {"dependent": ["visits"], "covariates": ["total", *Q]}, "total"), ("regression_ordinal", {"dependent": ["q1"], "covariates": ["wave", "left"]}, "left"),
    ("regression_logistic", {"dependent": ["yes"], "factors": ["continent", "country"]}, "continent"), ("manova", {"dependents": ["average", *Q], "factors": ["country"]}, "average"),
    ("factor", {"vars": ["total", *Q]}, "total"), ("cfa", {"items": ["total", *Q]}, "total"), ("discriminant", {"group": ["country"], "vars": ["total", *Q]}, "total"),
])
def test_what_repeats_the_rest_is_named(s, procedure, slots, which):
    with pytest.raises(Problem, match=f"^{which} follows exactly from the ") as refused:
        s.run(procedure, **slots)
    assert refused.value.extra["spare"] == [which], "what the page offers to run it without"


def test_a_total_among_the_items_of_a_scale_or_the_parts_of_an_outcome_is_said(s):
    said = lambda out: " ".join(b["text"] for b in out.result["blocks"] if b["type"] == "notice")
    assert "average follows exactly from the other items" in said(s.run("reliability", items=["average", *Q]))
    assert "follows exactly" not in said(s.run("reliability", items=Q))
    assert "total follows exactly from these" in said(s.run("key_drivers", dependent=["total"], covariates=Q))
    assert "follows exactly" not in said(s.run("key_drivers", dependent=["total"], covariates=Q[:4]))


def test_the_total_is_told_from_its_parts():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(50, 4)) * [1, 1e-2, 1e2, 1]
    assert models.made_of_the_rest(X) is None
    assert models.made_of_the_rest(np.column_stack([X[:, 0], X.sum(axis=1), X[:, 1:]])) == 1
    assert models.made_of_the_rest(np.column_stack([X, 3 * X[:, 0] + 2])) in (0, 4)


@pytest.mark.parametrize("procedure, slots, options, answer", [
    ("regression_logistic", {"dependent": ["yes"], "covariates": ["q1"], "factors": ["club"]}, {}, "1"),
    ("regression_logistic", {"dependent": ["yes"], "covariates": ["q1"], "factors": ["club"], "fixed": ["country"]}, {}, "1"),
    ("glm", {"dependent": ["visits"], "covariates": ["q1"], "factors": ["club"]}, {"family": "poisson"}, "0"),
    ("glm", {"dependent": ["visits"], "covariates": ["q1"], "factors": ["club"]}, {"family": "negbin"}, "0"),
    ("gee", {"dependent": ["yes"], "covariates": ["q1"], "factors": ["club"], "cluster": ["clinic"]}, {"family": "logit"}, "1"),
])
def test_a_model_stopped_by_one_group_names_it(df, s, procedure, slots, options, answer):
    n = int((df["club"] == "Chess").sum())
    with pytest.raises(Problem, match=f"^All {n} cases with “Chess” for club have “{answer}” for the outcome, so the model has no finite answer for that group. Combine it"):
        s.run(procedure, options, **slots)


def test_groups_that_settle_the_outcome_between_them_are_said_to(df, study):
    with pytest.raises(Problem, match="^Which group of country a case is in settles the outcome"):
        study(df.assign(coast=df["country"].isin(["Peru", "Chile"]).astype(int))).run("regression_logistic", dependent=["coast"], covariates=["q1"], factors=["country"])


def test_counts_that_vary_no_more_than_poisson_have_an_answer_from_the_negative_binomial(df, study):
    """Its extra spread is nought. It was refused, with words about counts of nought. R's glm.nb stops at the same likelihood, warning that it ran out of turns."""
    even = study(df.assign(size=3 + (df["q1"] > 2) + (df["q2"] > 3)), known={v: {"measure": "scale"} for v in ("q1", "q2")})
    poisson, negbin = (even.run("glm", {"family": f}, dependent=["size"], covariates=["q1", "q2"]) for f in ("poisson", "negbin"))
    assert negbin.table("Coefficients")["rows"] == poisson.table("Coefficients")["rows"]
    fit = negbin.row("Model fit")
    assert fit["alpha"] == 0 and fit["ll"] == pytest.approx(poisson.row("Model fit")["ll"]) and fit["aic"] == pytest.approx(poisson.row("Model fit")["aic"] + 2)
    assert "no extra spread for this model to allow for" in str(negbin.result["blocks"])


def test_a_group_of_one_is_left_out_of_a_mixed_design(df, study):
    one = df.assign(group=np.where(np.arange(200) < 100, "A", "B"))
    one.loc[199, "group"] = "C"
    known = {q: {"measure": "scale"} for q in Q}
    out, without = (study(d, known=known).run("anova_repeated", measures=Q[:3], between=["group"]) for d in (one, one.iloc[:199]))
    assert "“C” has only one case, too few to compare, and is left out" in str(out.result["blocks"])
    assert [b["rows"] for b in out.result["blocks"] if b["type"] == "table"] == [b["rows"] for b in without.result["blocks"] if b["type"] == "table"]


@pytest.mark.parametrize("procedure", ["anova_oneway", "bayes_anova"])
def test_the_code_shown_leaves_the_group_of_one_out_too(df, study, procedure):
    one = df.assign(group=np.where(np.arange(200) < 100, "A", "B"))[["q1", "q2", "group"]]
    one.loc[199, "group"] = "C"
    out = study(one, known={"q1": {"measure": "scale"}}).run(procedure, {"posthoc": "tukey"} if procedure == "anova_oneway" else {}, vars=["q1"], by=["group"])
    left = run_shown(out.result["code"], one)
    if procedure == "anova_oneway":
        assert [len(g) for g in left["groups"]] == [100, 99]
        assert out.row("ANOVA")["F"] == pytest.approx(stats.f_oneway(*left["groups"]).statistic)
    else:
        assert set(left["df"]["group"]) == {"A", "B"}
    assert "FUN = length) > 1, ]" in out.result["r"]
    whole = study(one.iloc[:199], known={"q1": {"measure": "scale"}}).run(procedure, vars=["q1"], by=["group"]).result
    assert "> 1" not in whole["code"] and "> 1" not in whole["r"]


def test_one_measure_with_no_spread_within_its_groups_is_refused_in_words(df, study):
    with pytest.raises(Problem, match="within the groups"):
        study(df.assign(steady=df["wave"] * 3), known={"steady": {"measure": "scale"}}).run("discriminant", group=["wave"], vars=["steady"])


def test_a_long_count_model_is_settled_without_a_square_of_its_cases():
    """20,000 cases with a count above nought took a square of them all: 3 GB."""
    rng = np.random.default_rng(1)
    n = 20_000
    group = np.arange(n) % 4 == 0
    X = np.column_stack([np.ones(n), rng.normal(size=n), group])
    y = np.where(group, 0, 1 + rng.poisson(2, n))
    tracemalloc.start()
    assert models.runs_off(y, X, True)
    y[0] = 1
    assert not models.runs_off(y, X, True)
    most = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert most < 200_000_000


def test_a_mixed_model_of_what_never_changes_in_a_cluster_says_so(df, study):
    steady = df.assign(gone=df["clinic"] % 2, size=np.repeat(np.random.default_rng(1).normal(size=40), 5))
    known = {v: {"measure": "scale"} for v in ("size", "q1")}
    for y, family in (("gone", "logit"), ("size", "gaussian")):
        with pytest.raises(Problem, match=f"^{y} is the same for every case of each clinic, .*Aggregate, under Data"):
            study(steady, known=known).run("mixed", {"family": family}, dependent=[y], covariates=["q1"], cluster=["clinic"])
