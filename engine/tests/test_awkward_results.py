"""What a result claims when the data cannot carry it: everyone gave the
same answer, a case or two hold the weight, a group is one person. Each is
said, and none comes out as a finding."""

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine.datasets import Problem
from tally_engine.procedures import run


@pytest.fixture
def survey_of(files):
    def make(change=None, weight=False, **kw):
        r = np.random.default_rng(3)
        n = 400
        df = pd.DataFrame({"g": r.integers(1, 4, n), "sex": r.integers(1, 3, n), "sat": r.integers(1, 6, n), "use": r.integers(0, 2, n), "inc": np.round(r.lognormal(10, 0.5, n)),
                           "age": r.integers(18, 90, n), "a1": r.integers(1, 6, n), "a2": r.integers(1, 6, n), "a3": r.integers(1, 6, n), "wt": np.round(r.lognormal(0, 0.3, n), 2)}).astype("float64")
        if change:
            change(df)
        return Study(files, df, known={"g": {"measure": "nominal", "values": {"1": "North", "2": "South", "3": "East"}}, "sex": {"measure": "nominal"}, "use": {"measure": "nominal"},
                                       **{v: {"measure": "scale"} for v in ("sat", "inc", "age", "a1", "a2", "a3")}}, **({"weight": "wt"} if weight else {}), **kw)
    return make


def result(st, files, pid, slots, **options):
    return run(pid, {"slots": slots, "options": options}, files, st.meta)


def said(out, *kinds):
    return " ".join(b["text"] for b in out["blocks"] if b["type"] in (kinds or ("sentence", "notice")))


def headlines(out):
    return " ".join(b["chart"].get("headline") or "" for b in out["blocks"] if b["type"] == "chart")


def same_answer(df):
    df["sat"] = 4.0


# ---------------------------------------------------------------- everyone gave the same answer

@pytest.mark.parametrize("weight", [False, True])
@pytest.mark.parametrize("pid, slots", [
    ("ttest_independent", {"vars": ["sat", "inc"], "by": ["sex"]}), ("anova_oneway", {"vars": ["sat", "inc"], "by": ["g"]}),
    ("mann_whitney", {"vars": ["sat", "inc"], "by": ["sex"]}), ("kruskal_wallis", {"vars": ["sat", "inc"], "by": ["g"]}),
])
def test_the_same_answer_from_everyone_is_no_difference(survey_of, files, weight, pid, slots):
    """With a weight on, a t-test called 4.00 against 4.00 a certain
    difference (t = -41.79): its standard error was rounding. The other
    measure asked for is still analysed."""
    out = result(survey_of(same_answer, weight), files, pid, slots)
    assert "sat was significantly" not in said(out) and "sat differed" not in said(out) and "sat" not in headlines(out)
    assert "not vary within" in said(out) or "nothing to compare" in said(out)
    assert "inc" in said(out, "sentence")


@pytest.mark.parametrize("weight", [False, True])
@pytest.mark.parametrize("pid, slots", [
    ("anova_factorial", {"dependent": ["sat"], "factors": ["g", "sex"]}), ("manova", {"dependents": ["sat", "inc"], "factors": ["g"]}),
    ("regression_linear", {"dependent": ["sat"], "covariates": ["age"], "factors": ["g"]}), ("mixed", {"dependent": ["sat"], "covariates": ["age"], "cluster": ["g"]}),
    ("mediation", {"x": ["age"], "m": ["sat"], "y": ["inc"]}), ("moderation", {"x": ["age"], "w": ["g"], "y": ["sat"]}),
    ("partial_correlation", {"vars": ["sat", "inc"], "controls": ["age"]}), ("propensity", {"treatment": ["sex"], "covariates": ["age"], "outcome": ["sat"]}),
])
def test_an_outcome_that_never_varies_is_refused_in_words(survey_of, files, weight, pid, slots):
    with pytest.raises(Problem, match="sat is the same for every case used"):
        result(survey_of(same_answer, weight), files, pid, slots)


def test_a_change_that_is_the_same_for_everyone(survey_of, files):
    def moved(df):
        df["a2"] = df["a1"] + 1
    with pytest.raises(Problem, match="exactly the same amount"):
        result(survey_of(moved), files, "anova_repeated", {"measures": ["a1", "a2"]})


def test_a_variable_with_no_spread_is_named_in_correlations(survey_of, files):
    out = result(survey_of(same_answer), files, "correlations", {"vars": ["sat", "inc", "age"]})
    assert "sat is the same for every case" in said(out, "notice") and "The pair was not significantly related" in said(out)
    assert "The mean of sat was 4.00 in every group" in headlines(result(survey_of(same_answer), files, "means", {"vars": ["sat"], "by": ["g"]}))


# ---------------------------------------------------------------- the weight

def one_heavy(df):
    df["wt"] = 1.0
    df.loc[0, "wt"] = 5000.0


@pytest.mark.parametrize("pid, slots", [
    ("crosstabs", {"rows": ["use"], "cols": ["g"]}), ("ttest_independent", {"vars": ["inc"], "by": ["sex"]}), ("anova_oneway", {"vars": ["inc"], "by": ["g"]}),
    ("correlations", {"vars": ["inc", "age"]}), ("regression_linear", {"dependent": ["inc"], "covariates": ["age"]}), ("frequencies", {"vars": ["use"]}),
])
def test_one_case_with_nearly_all_the_weight(survey_of, files, pid, slots):
    out = result(survey_of(one_heavy, True), files, pid, slots)
    before = out["blocks"][:next(i for i, b in enumerate(out["blocks"]) if b["type"] == "table")]        # above the figures, not after them
    warning = next(b for b in before if b["type"] == "notice")
    assert warning["level"] == "warn" and warning["text"].startswith("Do not rely on this result.") and "400 cases are worth about 1, and one case carries 93% of it" in warning["text"]
    assert "unlikely to be chance" not in said(out)


def test_an_ordinary_weight_needs_no_warning(survey_of, files):
    out = result(survey_of(None, True), files, "crosstabs", {"rows": ["use"], "cols": ["g"]})
    assert "Do not rely" not in said(out) and "no weight" not in said(out)


def test_a_weight_an_analysis_does_not_use_is_not_blamed(survey_of, files):
    out = result(survey_of(one_heavy, True), files, "kruskal_wallis", {"vars": ["sat"], "by": ["g"]})
    assert "Do not rely" not in said(out) and "carry the weight" not in said(out)


def test_cases_with_no_weight_are_counted_out_loud(survey_of, files):
    def gaps(df):
        df.loc[:9, "wt"] = [np.nan] * 4 + [0] * 3 + [-1] * 3
    out = result(survey_of(gaps, True), files, "frequencies", {"vars": ["use"]})
    assert "10 of 400 cases have no weight above zero (wt), so they are not in this result." in said(out)
    # those a filter leaves out already are not the weight's doing
    out = result(survey_of(gaps, True, filter={"expr": "age >= 0 and wt > 0"}), files, "frequencies", {"vars": ["use"]})
    assert "no weight above" not in said(out)


def test_a_group_the_weight_leaves_thin(survey_of, files):
    def thin(df):
        df["wt"] = 1.0
        df.loc[df.index[df["g"] == 3][0], "wt"] = 100.0
    out = result(survey_of(thin, True), files, "crosstabs", {"rows": ["use"], "cols": ["g"]})
    assert "1 group of g is worth fewer than 30 cases once weighted (“East”)" in said(out)


# ---------------------------------------------------------------- very few cases

def one_person(df):
    df["g"] = 1.0
    df.loc[0:2, "g"], df.loc[3, "g"] = 2.0, 3.0


def test_a_model_warns_of_a_group_of_very_few(survey_of, files):
    out = result(survey_of(one_person), files, "regression_linear", {"dependent": ["inc"], "covariates": ["age"], "factors": ["g"]})
    assert "g has fewer than 10 cases in “South” (3), “East” (1)" in said(out, "notice")


def test_a_weighted_model_refuses_a_group_of_one(survey_of, files):
    """Its standard error is nought, so any difference was beyond doubt:
    F(3, 396) = 1,273,242."""
    with pytest.raises(Problem, match="“East” has only one case in g"):
        result(survey_of(one_person, True), files, "regression_linear", {"dependent": ["inc"], "covariates": ["age"], "factors": ["g"]})


@pytest.mark.parametrize("weighted", [False, True])
@pytest.mark.parametrize("test", ["anova_oneway", "bayes_anova"])
def test_a_group_of_one_is_left_out_of_an_anova(survey_of, files, test, weighted):
    if weighted and test == "bayes_anova":
        return
    def another(df):
        one_person(df)
        df.loc[4:60, "g"] = 4.0
    slots = {"vars": ["inc"], "by": ["g"]}
    out = result(survey_of(another, weighted), files, test, slots)
    assert "“East” has only one case, too few to compare, and is left out" in said(out, "notice")
    without = result(survey_of(lambda df: (another(df), df.drop(index=3, inplace=True)), weighted), files, test, slots)
    rows, others = ([b["rows"] for b in r["blocks"] if b["type"] == "table"] for r in (out, without))
    if weighted:                # the case is still one of the sample the errors are worked out from
        rows, others = ([(r["group"], pytest.approx(r["mean"])) for r in t[0]] for t in (rows, others))
    assert rows == others


def test_an_anova_with_nothing_but_ones_says_so(survey_of, files):
    def alone(df):
        df["g"] = 1.0
        df.loc[0, "g"], df.loc[1, "g"] = 2.0, 3.0
    with pytest.raises(Problem, match="two groups of g need two cases or more, and only “.*” has"):
        result(survey_of(alone), files, "anova_oneway", {"vars": ["inc"], "by": ["g"]})


# ---------------------------------------------------------------- scales and factors

def test_unrelated_variables_make_no_factor(survey_of, files):
    assert "hardly related" in said(result(survey_of(), files, "factor", {"vars": ["a1", "a2", "a3", "sat"]}), "notice")


def test_an_item_a_hair_below_nought_is_not_called_reversed(survey_of, files):
    out = result(survey_of(), files, "reliability", {"items": ["a1", "a2", "a3"]})
    assert "runs against" not in said(out)

    def turned(df):
        df["a2"], df["a3"] = df["a1"], 6 - df["a1"]
        df.loc[:99, "a3"] = 3.0
    assert "a3 runs against" in said(result(survey_of(turned), files, "reliability", {"items": ["a1", "a2", "a3"]}), "notice")


def test_of_three_items_only_the_one_worded_the_other_way_is_named(survey_of, files):
    """The others' correlation with the plain total of the rest is below
    nought as well, when one of the rest runs the other way."""
    def turned(df):
        df["a2"] = (df["a1"] + np.arange(len(df)) % 2).clip(1, 5)
        df["a3"] = 6 - df["a1"]
    out = result(survey_of(turned), files, "reliability", {"items": ["a1", "a2", "a3"]})
    assert [b["text"].split()[0] for b in out["blocks"] if b["type"] == "notice" and "runs against" in b["text"]] == ["a3"]


def test_copies_of_one_question_are_pointed_out(survey_of, files):
    def copied(df):
        df["a2"] = df["a1"]
        df["a3"] = df["a1"]
    assert "copies of one another" in said(result(survey_of(copied), files, "reliability", {"items": ["a1", "a2", "a3"]}), "notice")


def test_a_table_warns_of_small_groups_too(survey_of, files):
    out = result(survey_of(one_person), files, "tables", {"rows": ["use"], "cols": ["g"]}, stats=["count", "colpct"])
    assert "2 groups of g have fewer than 30 cases (“South”, “East”)" in said(out, "notice")
    assert "fewer than" not in said(result(survey_of(one_person), files, "tables", {"rows": ["use"], "cols": ["g"]}, stats=["count"]))
    out = result(survey_of(one_person), files, "tables", {"rows": ["g"], "summary": ["inc"]}, stats=["mean"])
    assert "2 groups of g have fewer than 30 cases" in said(out, "notice")


def test_a_few_links_among_many_unrelated_variables_are_put_down_to_chance(files):
    r = np.random.default_rng(1)
    st = Study(files, pd.DataFrame({f"q{i}": r.integers(1, 6, 1000) for i in range(30)}).astype("float64"), known={f"q{i}": {"measure": "scale"} for i in range(30)})
    out = result(st, files, "correlations", {"vars": [f"q{i}" for i in range(30)]})
    assert "With so many pairs, about 22 would do so if nothing were related." in said(out) and "No pair of the 30 variables was clearly related" in headlines(out)


def test_a_strong_link_among_many_pairs_is_named(files):
    r = np.random.default_rng(2)
    df = pd.DataFrame({f"q{i}": r.normal(size=400) for i in range(9)})
    df["q1"] = df["q0"] + 0.3 * r.normal(size=400)
    out = result(Study(files, df, known={c: {"measure": "scale"} for c in df}), files, "correlations", {"vars": list(df)})
    assert "q0 and q1 were the most closely related" in headlines(out)


# ---------------------------------------------------------------- a split file: each group speaks for itself

def by_group(out):
    """The words of each group's result, by its heading."""
    found, at = {}, None
    for b in out["blocks"]:
        if b["type"] == "heading" and b["text"].startswith("part ="):
            at = found.setdefault(b["text"], [])
        elif at is not None and b["type"] == "notice":
            at.append(b["text"])
    return {k: " ".join(v) for k, v in found.items()}


def in_two(df):
    df["part"] = np.where(np.arange(len(df)) < 260, 1.0, 2.0)


def test_each_group_of_a_split_has_its_own_warnings(survey_of, files):
    """The second group is smaller and its weight rests on one case; the
    first is fine and says nothing."""
    def change(df):
        in_two(df)
        df["wt"] = 1.0
        df.loc[399, "wt"] = 5000
        df.loc[[270, 271], "wt"] = np.nan
    st = survey_of(change, weight=True)
    st.meta["split"] = ["part"]
    out = result(st, files, "ttest_independent", {"vars": ["inc"], "by": ["sex"]})
    first, second = by_group(out).values()
    assert "Do not rely" not in first and "Do not rely on this result" in second
    assert said(out).count("no weight above zero") == 1 and "2 of 400 cases have no weight above zero" in said(out)


def test_each_group_of_a_split_names_its_thin_groups(survey_of, files):
    def change(df):
        in_two(df)
        df.loc[(df["part"] == 1) & (df["g"] == 3), "g"] = 1
        df.loc[[0, 1, 2], "g"] = 3
    st = survey_of(change)
    st.meta["split"] = ["part"]
    first, second = by_group(result(st, files, "regression_linear", {"dependent": ["inc"], "covariates": ["age"], "factors": ["g"]})).values()
    assert "fewer than 10 cases in “East” (3)" in first and "fewer than 10" not in second


def test_a_count_of_nought_is_not_a_case_left_out(survey_of, files):
    def change(df):
        df["wt"] = 2.0
        df.loc[:49, ["wt", "use"]] = [0, 0]
        df.loc[60, "wt"] = np.nan
        df.loc[60, "use"] = 1
    st = survey_of(change, weight=True, design={"kind": "frequency"}, filter={"expr": "use = 1"})
    text = said(result(st, files, "descriptives", {"vars": ["inc"]}))
    assert "1 of " in text and "has no weight above zero" in text and "-" not in text.split("no weight above zero")[0][-20:]


def test_a_weight_that_is_not_used_does_not_stop_a_model(survey_of, files):
    st = survey_of(one_person, weight=True)
    out = result(st, files, "manova", {"dependents": ["sat", "inc"], "factors": ["g"]})
    assert "fewer than 10 cases" in said(out)


@pytest.mark.parametrize("procedure, slots, said", [
    ("regression_logistic", {"dependent": ["yes"], "covariates": ["x"]}, "yes has only one value among the cases used, “Yes”, so there is nothing to tell apart. Look at which cases are left out by having no wt, which is the weight."),
    ("ttest_independent", {"vars": ["x"], "by": ["yes"]}, "yes has only one group among the cases used"),
    ("binomial_test", {"vars": ["yes"]}, "yes has only one category among the cases used"),
])
def test_an_outcome_with_one_value_left_says_what_left_the_rest_out(study, procedure, slots, said):
    """As after weighting for non-response, where those who did not reply have no weight."""
    df = pd.DataFrame({"yes": [0.0, 1.0] * 20, "x": np.arange(40.0) % 7, "wt": [np.nan, 1.5] * 20})
    s = study(df, known={"yes": {"values": {"0": "No", "1": "Yes"}}}, weight="wt")
    with pytest.raises(Problem) as e:
        s.run(procedure, **slots)
    assert str(e.value).startswith(said)
