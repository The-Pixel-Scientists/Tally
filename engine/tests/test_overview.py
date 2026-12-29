"""Summary table (procedures/overview.py): numbers and groups in one table.
Its figures are held to pandas and scipy, its tests to the analyses that give
the same ones, and all of it to R by its R lines (test_rsketch.py)."""

import numpy as np
import pandas as pd
import pytest
from conftest import Study, data
from scipy import stats
from test_compare import KNOWN, close
from test_design import DESIGN

from tally_engine.chooser import suggest
from tally_engine.datasets import Problem
from tally_engine.models import holm

WHAT = ["age", "income", "satisfied", "transport"]
KEYS = ["g0", "g1", "all"]


def table(out):
    return out.table("Summary of the data")


def lines(out, name):
    return [r for r in table(out)["rows"] if r["name"] == name]


def test_averages_and_percentages_stand_in_one_table(study):
    d = data("study")
    d.loc[:9, "transport"] = None
    out = study(d, known={**KNOWN, "transport": {"label": "Way to work"}}).run("summary_table", vars=WHAT, by=["gender"])
    t = table(out)
    parts = {"g0": d[d.gender == 1], "g1": d[d.gender == 2], "all": d}
    assert [c["label"].replace("\u00a0", " ") for c in t["columns"][2:]] == [f"Women (n = {len(parts['g0'])})", f"Men (n = {len(parts['g1'])})", f"Everyone (n = {len(d)})", "p, corrected"]
    age, income = lines(out, "age")[0], lines(out, "income")[0]
    assert age["what"] == "Mean (SD)" and [age[k] for k in KEYS] == [f"{p.age.mean():.1f} ({p.age.std():.1f})" for p in parts.values()]
    # A few very large incomes pull the mean, so the middle is told.
    assert income["what"] == "Median (middle half)" and f"{d.income.median():,.0f} (" in income["all"]
    ways = {r["what"]: r for r in lines(out, "Way to work")}
    for word, n in d.transport.value_counts().items():
        assert ways[word]["all"] == f"{n} ({100 * n / d.transport.notna().sum():.1f}%)"
        part = parts["g1"].transport
        assert ways[word]["g1"] == f"{(part == word).sum()} ({100 * (part == word).sum() / part.notna().sum():.1f}%)"
    assert ways["Missing"]["all"] == "10" and sum(int(ways["Missing"][k]) for k in ("g0", "g1")) == 10
    raw = [stats.f_oneway(parts["g0"].age.dropna(), parts["g1"].age.dropna())[1], stats.kruskal(parts["g0"].income.dropna(), parts["g1"].income.dropna())[1],
           *(stats.chi2_contingency(pd.crosstab(d[v], d.gender), correction=False)[1] for v in ("satisfied", "transport"))]
    first = [lines(out, n)[0]["p"] for n in ("age", "income", "satisfied", "Way to work")]
    for a, b in zip(first, holm(raw)):
        close(a, b)


def test_the_tests_are_those_the_other_analyses_give(study):
    for more in ({}, {"weight": "wt"}, {"weight": "wt", "design": DESIGN}):
        s = study(data("study"), known=KNOWN, **more)
        out = s.run("summary_table", {"test": "raw", "numbers": "mean"}, vars=["age", "satisfied"], by=["region"])
        cross = s.run("crosstabs", rows=["satisfied"], cols=["region"])
        p = next(r["p"] for t in cross.tables() if "test" in t["title"].lower() for r in t["rows"] if r.get("p") is not None)
        close(lines(out, "satisfied")[0]["p"], p)
        means = s.run("means", {"anova": True}, vars=["age"], by=["region"])
        close(lines(out, "age")[0]["p"], next(r["p"] for t in means.tables() for r in t["rows"] if r.get("p") is not None))


def test_weighted_shares_are_weighted_and_the_counts_are_not(study):
    d = data("study")
    out = study(d, known=KNOWN, weight="wt").run("summary_table", vars=["satisfied", "income", "age"], by=["gender"])
    row = next(r for r in lines(out, "satisfied") if r["what"] == "1")
    yes = d.satisfied == 1
    assert row["all"] == f"{yes.sum()} ({100 * d.wt[yes].sum() / d.wt[d.satisfied.notna()].sum():.1f}%)"
    assert "p" not in lines(out, "income")[0], "a median has no test that takes the weight"
    notes = " ".join(table(out)["footnotes"])
    assert "The medians are not tested" in notes and "the numbers of cases are not" in notes


def test_what_would_only_fill_the_table_is_left_out_and_said(study):
    d = data("study")
    d["number"] = np.arange(1001, 1001 + len(d))
    d["said"] = [f"Something of my own {i}" for i in range(len(d))]
    d["town"] = [f"Town {i % 40}" for i in range(len(d))]
    d["seen"] = pd.Timestamp("2025-03-01") + pd.to_timedelta(np.arange(len(d)) % 60, unit="D")
    out = study(d, known=KNOWN).run("summary_table", vars=["age", "number", "said", "town", "seen"], by=[])
    assert any("number and said are not in the table" in n for n in out.notices())
    towns = lines(out, "town")
    assert len(towns) == 15 and towns[-1]["what"] == "(26 other answers)"
    assert lines(out, "seen")[0]["all"] == "1 Mar 2025 to 29 Apr 2025"
    with pytest.raises(Problem, match="nearly every case"):
        study(d, known=KNOWN).run("summary_table", vars=["number"], by=[])


def test_an_answer_with_hundreds_of_forms_is_not_tested(study):
    d = data("study")
    d["who"] = [f"Person {i % 300}" for i in range(len(d))]
    out = study(d, known=KNOWN).run("summary_table", vars=["age", "who"], by=["gender"])
    assert "p" not in lines(out, "who")[0] and any("who has too many different answers to test" in n for n in table(out)["footnotes"])


def test_a_rating_is_shares_until_it_has_many_points(study):
    d = data("study")
    d["ten"] = np.arange(len(d)) % 10 + 1
    s = study(d, known={**KNOWN, "q1": {"measure": "ordinal"}, "ten": {"measure": "ordinal"}})
    out = s.run("summary_table", vars=["q1", "ten"], by=[])
    assert [r["what"] for r in lines(out, "q1")][:5] == ["1", "2", "3", "4", "5"] and lines(out, "ten")[0]["what"] == "Mean (SD)"
    assert lines(s.run("summary_table", {"ratings": "average"}, vars=["q1"], by=[]), "q1")[0]["what"] == "Mean (SD)"
    assert len(lines(s.run("summary_table", {"ratings": "share"}, vars=["ten"], by=[]), "ten")) == 10


def test_cases_with_no_group_are_said_and_one_group_is_refused(study):
    d = data("study")
    d["gender"] = d["gender"].astype("float64")
    d.loc[:4, "gender"] = np.nan
    out = study(d, known=KNOWN).run("summary_table", vars=["age"], by=["gender"])
    assert any("5 cases with no Gender are left out" in n for n in table(out)["footnotes"])
    d["gender"] = 1
    with pytest.raises(Problem, match="only one group"):
        study(d, known=KNOWN).run("summary_table", vars=["age"], by=["gender"])


def test_its_chart_is_of_what_differs_most(study):
    d = data("study")
    d["taller"] = d["score1"] + 30 * (d["gender"] == 1)
    s = study(d, known=KNOWN)
    chart = s.run("summary_table", vars=["age", "taller"], by=["gender"]).charts()[0]
    assert chart["headline"] == "taller differs most between the groups of Gender" and chart["categories"] == ["Women", "Men"]
    for value, g in zip(chart["series"][0]["values"], (1, 2)):
        close(value, d.taller[d.gender == g].mean())
    chart = s.run("summary_table", vars=["satisfied"], by=["gender"]).charts()[0]
    assert [x["name"] for x in chart["series"]] == ["1"] and chart["categories"] == ["Women", "Men"], "the yes alone, a bar for each group"
    chart = s.run("summary_table", vars=["transport"], by=["gender"]).charts()[0]
    assert [x["name"] for x in chart["series"]] == ["Women", "Men"] and all(sum(x["values"]) == pytest.approx(100) for x in chart["series"])
    assert not s.run("summary_table", vars=["age", "taller"], by=[]).charts() and not s.run("summary_table", {"test": "none"}, vars=["age"], by=["gender"]).charts()


def test_it_says_which_things_differ(study):
    d = data("study")
    out = study(data("study"), known=KNOWN).run("summary_table", vars=["age", "transport"], by=["gender"])
    assert out.plain() == ["The groups of Gender differ on neither of the two things compared by more than chance could give."]
    d["taller"] = d["score1"] + 30 * (d["gender"] == 1)
    out = study(d, known=KNOWN).run("summary_table", vars=["age", "taller"], by=["gender"])
    assert out.plain() == ["Of the 2 things compared, 1 differs between the groups of Gender by more than chance would give: taller."]


def test_describe_my_data_offers_it_first_for_a_mix(study):
    meta = study(data("study"), known=KNOWN).meta
    assert suggest(meta, "describe", {"vars": ["age", "gender"]})[0]["procedure"] == "summary_table"
    assert suggest(meta, "describe", {"vars": ["age", "satisfied"], "by": ["region"]})[0]["procedure"] == "summary_table"
    assert "summary_table" not in {x["procedure"] for x in suggest(meta, "describe", {"vars": ["age", "income"]})}


def test_a_question_with_several_answers_has_a_line_for_each_and_not_two(files):
    from tally_engine import transforms

    n = 60
    d = pd.DataFrame({"well": [1.0, 0.0, 0.0] * 20, "age": [20.0 + i % 40 for i in range(n)], "river": [1.0, 1.0, 0.0] * 20, "tap": [0.0] * n, "plan": ["a", "b"] * 30})
    d.loc[:2, ["well", "river", "tap"]] = np.nan
    s = Study(files, d)
    s.meta = transforms.apply(files, s.meta["id"], "sets", {"sets": [{"name": "Water", "label": "Where is water from?", "kind": "dichotomy", "vars": ["well", "river", "tap"], "counted": 1}]})["meta"]
    first = suggest(s.meta, "describe", {"vars": ["plan", "well", "river", "tap"]})
    assert first[0]["procedure"] == "summary_table" and "any of under their question" in first[0]["why"]
    assert suggest(s.meta, "describe", {"vars": ["well", "river", "tap"]})[0]["procedure"] == "multiple_response"
    out = s.run("summary_table", vars=["well", "age", "river", "tap"], by=["plan"])
    rows = table(out)["rows"]
    assert [(r["name"], r["what"]) for r in rows] == [("Where is water from?", w) for w in ("well", "river", "tap", "Missing")] + [("age", "Mean (SD)")]
    assert [r["all"] for r in rows[:4]] == ["19 (33.3%)", "38 (66.7%)", "0 (0.0%)", "3"]
    assert "p" in rows[1] and "more than 100" in str(table(out)["footnotes"])
    assert "iver was chosen most for “Where is water from?” (67%)" in str(s.run("summary_table", vars=["well", "age", "river"], by=[]).result)
