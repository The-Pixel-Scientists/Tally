"""Every analysis has its chart: the gate docs/ROADMAP.md sets for v1.1.

One way to run each analysis comes from app/e2e/cases.json, the same list
the interface's end-to-end test uses, with every chart option switched on.
The charts added for the gate (#333) are then held to their own tables: a
chart draws figures the analysis has already worked out, and no others."""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import Study, data
from test_compare import KNOWN
from test_downloads import META, opens, picture

from tally_engine import export
from tally_engine.procedures import load_all, run as run_procedure

CASES = json.loads((Path(__file__).resolve().parents[2] / "app" / "e2e" / "cases.json").read_text(encoding="utf-8"))
PICTURE = picture(1440, 900)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["procedure"])
def test_every_analysis_has_a_chart(files, case):
    options = {o.id: True for o in load_all()[case["procedure"]].options if o.type == "check"} | case["options"]
    if case["procedure"] == "question_grid":
        options["places"] = False                   # ratings are no ranking, and are refused as one: test_grid draws those
    if case["procedure"] == "meta_analysis":
        options["corr"] = False                     # effects are logs of ratios or Fisher's z, never both: test_studies draws the correlations
    meta = Study(files, data(case["file"].removesuffix(".csv")), known=KNOWN if case["known"] else None, weight=case["weight"]).meta if case["file"] else None
    if case["procedure"] == "case_list":
        return                                      # the cases themselves, with nothing worked out from them to draw
    result = {**run_procedure(case["procedure"], {"slots": case["slots"], "options": options}, files, meta), "id": "r"}
    charts = [b["chart"] for b in result["blocks"] if b["type"] == "chart"]
    assert charts, "no chart, with every option on"
    for c in charts:
        assert c.get("headline") and c.get("description"), f"{c['title']} says nothing about what it shows"
    # And it downloads with its pictures in it, as either mode sends it: Word failed for 72 of these in Basic, and nothing here sent a picture (#520)
    for item in (result, *export.for_basic([result])):
        images = {f"r/{i}": PICTURE for i, b in enumerate(item["blocks"]) if b["type"] == "chart"}
        for fmt in ("docx", "pptx") if item is result else ("docx", "pptx", "xlsx", "html", "tex"):
            opens(fmt, export.export([item], META, fmt, images)[0])


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def drawn(out, kind: str) -> dict:
    found = [c for c in out.charts() if c["kind"] == kind]
    assert len(found) == 1
    return found[0]


def test_one_sample_means_sit_beside_the_value(s):
    out = s.run("ttest_one", {"value": 60}, vars=["score1", "score2"])
    c = drawn(out, "dots")
    assert c["ref"]["value"] == 60
    for row in c["rows"]:
        test = out.row("Test against", variable=row["label"])
        assert row["est"] == out.row("Statistics", variable=row["label"])["mean"]
        assert row["lo"] == pytest.approx(60 + test["lo"], abs=1e-12) and row["hi"] == pytest.approx(60 + test["hi"], abs=1e-12)
        assert row["lo"] < row["est"] < row["hi"]
    assert not s.run("ttest_one", {"value": 60, "chart": False}, vars=["score1"]).charts()


def test_a_share_sits_beside_the_expected_one(s):
    out = s.run("binomial_test", {"proportion": 0.6}, vars=["gender"])
    c, row = drawn(out, "dots"), out.tables()[0]["rows"][0]
    assert (c["ref"]["value"], c["rows"][0]["est"], c["rows"][0]["lo"], c["rows"][0]["hi"]) == (60, row["obs"], row["lo"], row["hi"])


def test_a_runs_chart_draws_the_first_cases_and_the_cut(s):
    out = s.run("runs_test", vars=["score1"])
    c, row = drawn(out, "line"), out.tables()[0]["rows"][0]
    values, cut = c["series"]
    first = data("study")["score1"].dropna().tolist()[:200]
    assert values["values"] == first and c["x"] == list(range(1, 201))
    assert cut["dashed"] and set(cut["values"]) == {row["cut"]}
    assert "first 200 of" in c["title"]


def test_the_median_test_draws_the_share_above(s):
    out = s.run("median_test", vars=["score1"], by=["region"])
    c, rows = drawn(out, "bar"), out.tables()[0]["rows"]
    assert c["series"][0]["values"] == pytest.approx([100 * r["above"] / r["n"] for r in rows])


def the_case(files, procedure: str, **options):
    """An analysis run as the interface's list of cases has it."""
    case = next(c for c in CASES if c["procedure"] == procedure)
    s = Study(files, data(case["file"].removesuffix(".csv")), known=KNOWN if case["known"] else None)
    return s.run(procedure, case["options"] | options, **case["slots"])


def test_shares_on_the_same_people(files):
    out = the_case(files, "cochran_q")
    assert drawn(out, "bar")["series"][0]["values"] == [r["pct"] for r in out.table("Shares")["rows"]]
    out = the_case(files, "mcnemar")
    rows = out.tables()[0]["rows"]
    n = sum(r["c1"] + r["c0"] for r in rows)
    assert drawn(out, "bar")["series"][0]["values"] == pytest.approx([100 * (rows[0]["c1"] + rows[0]["c0"]) / n, 100 * (rows[0]["c1"] + rows[1]["c1"]) / n])


def test_what_is_left_after_the_controls(s):
    out = s.run("partial_correlation", vars=["score1", "score2"], controls=["age"])
    c = drawn(out, "scatter")
    d = data("study")[["score1", "score2", "age"]].dropna()
    assert len(c["points"]) == len(d)
    x, y = np.array(c["points"]).T
    assert np.corrcoef(x, y)[0, 1] == pytest.approx(out.tables()[0]["rows"][0]["score2"], abs=1e-9)          # the partial correlation itself
    assert abs(np.corrcoef(x, d["age"])[0, 1]) < 1e-9
    grid = drawn(s.run("partial_correlation", vars=["score1", "score2", "income"], controls=["age"]), "heat")
    assert grid["marks"] == "circles" and grid["values"][0][0] == 1.0 and grid["values"][0][1] == grid["values"][1][0]


def test_manova_means_are_in_standard_deviations(s):
    out = s.run("manova", dependents=["score1", "score2", "score3"], factors=["region"])
    c = drawn(out, "bar")
    d = data("study")[["score1", "score2", "score3", "region"]].dropna()
    z = d[["score1", "score2", "score3"]].apply(lambda v: (v - v.mean()) / v.std()).groupby(d["region"]).mean()
    for series, (_, means) in zip(c["series"], z.iterrows(), strict=True):
        assert series["values"] == pytest.approx(means.tolist())


@pytest.mark.parametrize("procedure, options, est", [
    ("regression_multinomial", {}, "exp"), ("regression_ordinal", {}, "exp"), ("regression_ordinal", {"link": "probit"}, "b"), ("mixed", {}, "b"),
    ("gee", {}, "b"), ("glm", {"family": "gaussian"}, "b"), ("bayes_regression", {}, "mid")])
def test_a_model_draws_its_own_coefficients(files, procedure, options, est):
    out = the_case(files, procedure, **options)
    c = [c for c in out.charts() if c["kind"] in ("forest", "dots")][0]
    rows = [r for r in out.table("Each predictor" if est == "mid" else "Fixed effects" if procedure == "mixed" else "Coefficients")["rows"] if r["term"] != "(Intercept)"]
    # A measure in a chart of differences is drawn for about one standard deviation more, as its label says: "age, 18 more".
    said = [re.fullmatch(r"(.*), ([\d,.]+) more", r["label"]) for r in c["rows"]] if est == "b" else []
    step = {m[1]: float(m[2].replace(",", "")) for m in said if m}
    assert sorted(r["est"] for r in c["rows"]) == pytest.approx(sorted(r[est] * step.get(r.get("term"), 1) for r in rows))
    low = {"exp": "exp_lo"}.get(est, "lo")
    assert sorted(r["lo"] for r in c["rows"]) == pytest.approx(sorted(r[low] * step.get(r.get("term"), 1) for r in rows))
    assert c["log"] is (est == "exp") if c["kind"] == "forest" else c["credible"] and c["ref"]["value"] == 0


EFFECTS = json.loads((Path(__file__).parent / "reference" / "effects_reference.json").read_text())


def ends(series: dict) -> dict:
    return {k: [series[of][0], series[of][-1]] for k, of in (("fit", "values"), ("lo", "lo"), ("hi", "hi"))}


@pytest.mark.parametrize("name, procedure, options, slots", [
    ("linear", "regression_linear", {}, {"dependent": ["score1"], "covariates": ["age", "income"]}),
    ("poisson", "glm", {"family": "poisson"}, {"dependent": ["visits"], "covariates": ["age"]}),
    ("poisson_exposure", "glm", {"family": "poisson"}, {"dependent": ["visits"], "covariates": ["age"], "exposure": ["score1"]}),
    ("negbin", "glm", {"family": "negbin"}, {"dependent": ["visits"], "covariates": ["age"]}),
    ("gamma", "glm", {"family": "gamma"}, {"dependent": ["income"], "covariates": ["age"]}),
    ("probit", "glm", {"family": "probit"}, {"dependent": ["satisfied"], "covariates": ["age"]}),
    ("linear_weighted", "regression_linear", {}, {"dependent": ["score1"], "covariates": ["age"]})])
def test_predicted_values_match_r(study, name, procedure, options, slots):
    s = study(data("study"), known=KNOWN, weight="wt" if name.endswith("weighted") else None)
    charts = [c for c in s.run(procedure, options | {"predicted": True}, factors=["gender"], **slots).charts() if " across " in c["title"]]
    assert [c["x_label"] for c in charts] == slots["covariates"]
    share = charts[0]["suffix"] == "%"
    assert share is (name == "probit")
    for k, got in ends(charts[0]["series"][0]).items():
        assert got == pytest.approx([(100 if share else 1) * v for v in EFFECTS[name][k]], rel=1e-3 if name == "negbin" and k != "fit" else 1e-5), k       # glm.nb takes its spread as known


@pytest.mark.parametrize("name, outcome", [("multinomial", "transport"), ("ordinal", "worry"), ("ordinal_probit", "worry"), ("multinomial_weighted", "transport"), ("ordinal_weighted", "worry")])
def test_predicted_chances_of_each_category_match_r(study, name, outcome):
    kind, _, how = name.partition("_")
    s = study(data("study"), known=KNOWN, weight="wt" if how == "weighted" else None)
    c = [c for c in s.run(f"regression_{kind}", {"predicted": True} | ({"link": how} if how == "probit" else {}), dependent=[outcome], covariates=["age"], factors=["gender"]).charts() if c["kind"] == "line"]
    assert len(c) == 1 and {x["name"] for x in c[0]["series"]} == set(EFFECTS[name])
    for x in c[0]["series"]:
        for k, got in ends(x).items():
            assert got == pytest.approx([100 * v for v in EFFECTS[name][x["name"]][k]], rel=1e-4), (x["name"], k)
    assert [sum(v) for v in zip(*(x["values"] for x in c[0]["series"]))] == pytest.approx([100] * 61)


def test_small_predicted_values_keep_their_figures(study):
    """A rate for each person is a small number, and one that grows twentyfold has changed."""
    rng = np.random.default_rng(4)
    d = pd.DataFrame({"x": np.linspace(0, 3, 300), "people": rng.integers(50_000, 200_000, 300)})
    d["cases"] = rng.poisson(d["people"] * 0.0002 * np.exp(d["x"]))
    c = [c for c in study(d).run("glm", {"family": "poisson", "predicted": True}, dependent=["cases"], covariates=["x"], exposure=["people"]).charts() if " across " in c["title"]][0]
    assert c["decimals"] == 5 and re.search(r"went from 0\.0002\d to 0\.00[34]\d\d", c["headline"]) and re.search(r"from 0\.0002\d to 0\.00[34]\d\d", c["description"])
    d["rare"] = 0
    d.loc[[5, 250, 290], "rare"] = 1
    c = [c for c in study(d).run("regression_logistic", {"predicted": True}, dependent=["rare"], covariates=["x"]).charts() if " across " in c["title"]][0]
    assert "went from 0." in c["headline"]


def test_two_close_measures_each_move_their_own_line(study):
    """Two columns of large, close numbers (dates) are still two columns."""
    rng = np.random.default_rng(5)
    d = pd.DataFrame({"started": 20260100.0 + rng.integers(1, 28, 200), "ended": 20260100.0 + rng.integers(1, 28, 200)})
    d["y"] = 2 * (d["started"] - 20260100) + rng.normal(0, 1, 200)
    first, second = [c for c in study(d).run("regression_linear", {"predicted": True}, dependent=["y"], covariates=["started", "ended"]).charts() if " across " in c["title"]]
    change = [abs(c["series"][0]["values"][-1] - c["series"][0]["values"][0]) for c in (first, second)]
    assert change[0] > 45 and change[1] < 5


def test_a_model_with_fixed_effects_predicts_no_values(s):
    out = s.run("regression_linear", {"predicted": True}, dependent=["score1"], covariates=["age"], fixed=["region"])
    assert not [c for c in out.charts() if " across " in c["title"]]


def test_ranked_distributions_are_ecdfs(s, study):
    c = [c for c in s.run("kruskal_wallis", {"ranked": True}, vars=["score1"], by=["region"]).charts() if c["title"].endswith("ranked")][0]
    x = np.array(c["x"])
    assert len(x) <= 300 and x[-1] == data("study")["score1"].max()
    for series, wanted in zip(c["series"], EFFECTS["ecdf"]["share"].values(), strict=True):
        assert series["step"] and series["values"][-1] == 100
        for at, share in zip(EFFECTS["ecdf"]["at"], wanted, strict=True):
            i = np.searchsorted(x, at, side="right") - 1
            assert series["values"][i] == pytest.approx(100 * share, abs=0.7)     # 300 values drawn of rather more: the step before at
    few = [c for c in s.run("mann_whitney", {"ranked": True}, vars=["worry"], by=["gender"]).charts() if c["title"].endswith("ranked")][0]
    d = data("study")
    assert few["x"] == [1, 2, 3]
    assert few["series"][0]["values"] == pytest.approx([100 * (d.loc[d["gender"] == 1, "worry"] <= v).mean() for v in (1, 2, 3)])
    many = study(d.assign(area=d.index % 9), known=KNOWN).run("kruskal_wallis", {"ranked": True}, vars=["score1"], by=["area"])
    assert not [c for c in many.charts() if c["title"].endswith("ranked")]


def test_a_table_can_be_drawn(s):
    assert not s.run("tables", rows=["region"], cols=["gender"]).charts()
    out = s.run("tables", {"chart": True}, rows=["region"], cols=["gender"])
    c, rows = drawn(out, "bar"), [r for r in out.tables()[0]["rows"] if r.get("stat") == "Column %" and not r["_total"]]
    assert [x["values"] for x in c["series"]] == [[r["c0"] for r in rows], [r["c1"] for r in rows]]
    assert c["suffix"] == "%" and [x["name"] for x in c["series"]] == ["Women", "Men"]
    means = drawn(s.run("tables", {"chart": True}, rows=["region"], summary=["score1"]), "bar")
    assert means["series"][0]["name"] == "Mean of score1" and not means["suffix"]
    assert means["footer"]["n"] == data("study")[["region", "score1"]].dropna().shape[0]
    income = drawn(s.run("tables", {"chart": True}, rows=["region"], summary=["income"]), "bar")
    assert income["footer"]["n"] == data("study")[["region", "income"]].dropna().shape[0] < len(data("study"))
    both = s.run("tables", {"chart": True}, rows=["region", "gender"])
    assert len(both.charts()) == 2


def test_a_table_too_wide_to_draw_says_so(study):
    d = data("study").assign(area=lambda x: x.index % 12)
    out = study(d, known=KNOWN).run("tables", {"chart": True}, rows=["gender"], cols=["area"])
    assert not out.charts() and any("no chart" in n for n in out.notices())
