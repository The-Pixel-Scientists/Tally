"""Describing data, checked against R."""

import re

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data, ref
from test_compare import KNOWN, close

from tally_engine.datasets import Problem


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


@pytest.fixture()
def sw(study):
    return study(data("study"), known=KNOWN, weight="wt")


def test_descriptives(s):
    r = ref("describe", "income")
    row = s.run("descriptives", vars=["income"]).tables()[0]["rows"][0]
    assert row["n"] == r["n"]
    for key in ("mean", "sd", "se"):
        close(row[key], r[key])


def test_descriptives_dot_plot_draws_the_table_intervals(s, sw):
    for study in (s, sw):
        out = study.run("descriptives", {"chart": True, "ci": True}, vars=["q1", "q2", "q3"])
        [c] = out.charts()
        rows = out.tables()[0]["rows"]
        assert c["kind"] == "dots" and [r["label"] for r in c["rows"]] == [r["variable"] for r in rows]
        for dot, row in zip(c["rows"], rows):
            # The very figures in the table: on a weighted file, its design-based intervals.
            assert (dot["est"], dot["lo"], dot["hi"]) == (row["mean"], row["ci_lo"], row["ci_hi"])


def test_explore(s):
    r = ref("describe", "income")
    out = s.run("explore", vars=["income"])
    row = out.table("descriptives")["rows"][0]
    for key in ("median", "skew", "kurtosis", "q1", "q3"):
        close(row[key], r[key])
    norm = out.table("normality")["rows"][0]
    close(norm["sw"], r["shapiro_w"], 1e-5); close(norm["sw_p"], r["shapiro_p"], 1e-2)
    assert [c["kind"] for c in out.charts()] == ["box", "hist"]


def test_explore_raincloud(s):
    import numpy as np
    from tally_engine.results import bandwidth_nrd0

    # bw.nrd0(1:10): 0.9 * min(sd 3.0277, IQR 4.5 / 1.34) * 10^-0.2
    assert bandwidth_nrd0(np.arange(1, 11)) == pytest.approx(0.9 * np.std(np.arange(1, 11), ddof=1) * 10 ** -0.2)
    out = s.run("explore", {"plots": ["rain"], "normality": False}, vars=["income"], by=["region"])
    [c] = out.charts()
    assert c["kind"] == "rain" and len(c["groups"]) == 4
    for g in c["groups"]:
        x = np.array(g["density"])
        assert np.trapezoid(x[:, 1], x[:, 0]) == pytest.approx(1, abs=0.01)
        assert len(g["points"]) <= 400 and g["q1"] <= g["median"] <= g["q3"]
    assert sum(g["n"] for g in c["groups"]) == out.tables()[0]["rows"][0]["n"] + sum(r["n"] for r in out.tables()[0]["rows"][1:])


def test_frequencies(s):
    out = s.run("frequencies", vars=["region"])
    rows = out.tables()[0]["rows"]
    assert [x["value"] for x in rows[:4]] == ["North", "South", "East", "West"]
    assert sum(x["count"] for x in rows[:4]) == 600 and "Open in" not in str(out.result)
    assert out.charts()[0]["studio"]["chartType"] == "grouped"          # a bar chart can go to Chart Studio


def test_frequencies_names_every_answer_that_ties_for_the_most_common(study):
    """Issue #254: which of two equally common answers sorts first is no
    reason to name only it. Up to three ties are named, more are counted,
    and a variable whose answers are all as common says so. Weights that
    add up the same way tie too."""
    import pandas as pd

    def said(values, **kw):
        df = pd.DataFrame({"group": values, "wt": [1.0] * len(values)})
        out = study(df, **kw).run("frequencies", vars=["group"])
        words = [b["text"] for b in out.result["blocks"] if b["type"] == "sentence"]
        return words[0], out.charts()[0]["headline"]

    assert said(list("aabbc")) == ("The most common answers for group were “a” and “b”, each given by 40.0% of the 5 cases with an answer.",
                                   "“a” and “b” tied as the most common answers for group")
    assert said(list("aabbccd")) == ("The most common answers for group were “a”, “b” and “c”, each given by 28.6% of the 7 cases with an answer.",
                                     "“a”, “b” and “c” tied as the most common answers for group")
    sentence, headline = said(list("aabbccdde"))
    assert sentence.startswith("4 answers tied as the most common for group, each given by 22.2% of the 9") and headline == "4 answers tied as the most common for group"
    sentence, headline = said(list("abcd"))
    assert sentence.startswith("All 4 answers for group were equally common, each given by 25.0%") and headline == "All 4 answers for group were equally common"
    sentence, headline = said(list("aab"))
    assert sentence.startswith("The most common answer for group was “a”, given by 66.7%") and headline == "“a” was the most common answer for group"
    sentence, _ = said(list("aabbc"), weight="wt")
    assert sentence.startswith("The most common answers for group were “a” and “b”, each given by 40.0%")


def test_frequencies_draws_a_rating_scale_as_one_chart(s):
    out = s.run("frequencies", {"chart": "scale"}, vars=["q1", "q2", "q3"])
    charts = out.charts()
    assert [c["kind"] for c in charts] == ["diverging"]
    c = charts[0]
    assert len(c["categories"]) == 5 and c["neutral"] == 2
    tables = out.tables()
    for item, table in zip(c["items"], tables):
        # The chart draws the table's valid percentages, answer by answer.
        assert item["values"] == pytest.approx([r["valid_pct"] for r in table["rows"][:5]])
        assert sum(item["values"]) == pytest.approx(100)
    assert c["headline"] and c["description"].startswith("A bar for each of 3 items")


def test_frequencies_falls_back_to_a_chart_each_when_the_answers_differ(s):
    out = s.run("frequencies", {"chart": "scale"}, vars=["q1", "region"])
    assert [c["kind"] for c in out.charts()] == ["bar", "bar"]
    assert any("do not share the same answers" in n["text"] for n in out.result["blocks"] if n["type"] == "notice")


def test_crosstab_chi_square(s):
    r = ref("crosstab")
    out = s.run("crosstabs", rows=["region"], cols=["satisfied"])
    tests = {x["test"]: x for x in out.table("chi-square")["rows"]}
    close(tests["Pearson chi-square"]["value"], r["chi2"]); close(tests["Pearson chi-square"]["p"], r["p"]); close(tests["Likelihood ratio"]["value"], r["lr"])
    close(out.row("strength", measure="Cramér's V")["value"], r["cramers_v"])


def test_crosstabs_mosaic_draws_the_table_it_was_made_from(s):
    out = s.run("crosstabs", {"chart": False, "mosaic": True}, rows=["region"], cols=["gender"])
    [c] = out.charts()
    assert c["kind"] == "mosaic" and c["rows"][:2] == ["North", "South"] and len(c["cols"]) == 2
    assert sum(c["widths"]) == pytest.approx(100)
    for col in c["heights"]:
        assert sum(col) == pytest.approx(100)
    assert c["description"].startswith("A mosaic of ") and c["headline"]


def test_two_by_two(s):
    r = ref("crosstab22")
    out = s.run("crosstabs", rows=["gender"], cols=["satisfied"])
    tests = {x["test"]: x for x in out.table("chi-square")["rows"]}
    close(tests["Continuity correction"]["value"], r["yates"]); close(tests["Continuity correction"]["p"], r["yates_p"])
    close(tests["Fisher's exact test"]["p"], r["fisher_p"])


def test_weighted_estimates_match_the_survey_package(sw):
    r = ref("weighted")
    row = sw.run("descriptives", vars=["score1"]).tables()[0]["rows"][0]
    close(row["mean"], r["mean"]); close(row["se"], r["se"]); close(row["sd"], r["sd"]); assert row["n"] == 600
    out = sw.run("crosstabs", rows=["region"], cols=["satisfied"])
    rs = out.table("chi-square")["rows"][0]
    close(rs["value"], r["rao_scott_F"]); close(rs["p"], r["rao_scott_p"])
    assert rs["df"] == f"{r['rao_scott_df1']:.2f}, {r['rao_scott_df2']:.1f}"
    freq = sw.run("frequencies", {"ci": True}, vars=["satisfied"]).tables()[0]["rows"]
    close(freq[1]["valid_pct"], 100 * r["prop_satisfied"])


def test_missing_codes_and_filter_are_respected(study):
    df = data("study")
    s = study(df, known={"region": {"missing": [4]}}, filter={"expr": "age >= 40"})
    out = s.run("frequencies", vars=["region"])
    rows = out.tables()[0]["rows"]
    kept = df[(df["age"] >= 40)]
    assert sum(x["count"] for x in rows if x["value"] in ("1", "2", "3")) == int(kept["region"].isin([1, 2, 3]).sum())
    assert out.result["context"]["filter"] == "age >= 40"


def test_split_file_runs_each_group(study):
    s = study(data("study"), known=KNOWN, split=["gender"])
    out = s.run("descriptives", vars=["score1"])
    heads = [b["text"] for b in out.result["blocks"] if b["type"] == "heading"]
    assert heads == ["Gender = Women", "Gender = Men"] and len(out.tables()) == 2


def test_tables_and_multiple_response(study):
    s = study(data("binary"))
    out = s.run("multiple_response", vars=["a", "b", "c"])
    assert len(out.tables()[0]["rows"]) >= 3
    t = study(data("study"), known=KNOWN).run("tables", rows=["region"], cols=["gender"], summary=["score1"])
    assert t.tables()


@pytest.mark.parametrize("labels, told", [({"1": "Yes", "2": "No"}, "Yes"), ({"1": "No", "2": "Yes"}, "Yes"), ({"0": "Not selected", "1": "Selected"}, "Selected"), ({"1": "No", "2": "A little"}, "A little")])
def test_a_question_of_two_answers_is_told_by_its_yes(study, labels, told):
    codes = [float(k) for k in labels]
    r = np.random.default_rng(8)
    g = np.repeat([1.0, 2, 3], 200)
    d = pd.DataFrame({"use": np.where(r.random(600) < 0.2 * g, codes[1], codes[0]), "g": g})
    out = study(d, known={"use": {"measure": "nominal", "values": labels}, "g": {"measure": "nominal"}}).run("crosstabs", {}, rows=["use"], cols=["g"])
    words = " ".join(str(b) for b in out.result["blocks"])
    assert f"the share answering “{told}”" in words.replace("The share", "the share")
    assert all(f"share answering “{x}”" not in words for x in labels.values() if x != told)


def test_a_question_in_a_sentence_goes_in_quotation_marks(files):
    """Every variable a form exports is labelled with a question."""
    age, happy = "How old are you?", "How happy are you, from 1 to 5?"
    s = Study(files, pd.DataFrame({"a": ["18-24", "25-44", "45-64"] * 20, "h": [1.0, 2, 3, 4, 5, 3] * 10}), known={"a": {"label": age}, "h": {"label": happy, "measure": "ordinal"}})
    out = s.run("crosstabs", rows=["h"], cols=["a"]).result
    for b in out["blocks"]:
        text = b.get("text") or (b["chart"]["headline"] + b["chart"]["description"] if b["type"] == "chart" else "")
        for q in (age, happy):
            assert text.count(q) == text.count(f"“{q}”"), text
    assert any(f"“{age}”" in b.get("text", "") for b in out["blocks"])
    assert not any("“" in b["title"] for b in out["blocks"] if b["type"] == "table"), "a title is no sentence"
    with pytest.raises(Problem, match=f"^“{re.escape(age)}” has 3 groups"):
        s.run("mann_whitney", vars=["h"], by=["a"])


def test_groups_a_point_apart_are_not_said_to_differ_most(study):
    d = pd.DataFrame({"met": ["Yes"] * 78 + ["No"] * 22 + ["Yes"] * 79 + ["No"] * 21 + ["Yes"] * 3, "team": ["A"] * 100 + ["B"] * 100 + ["C"] * 3})
    (said,) = study(d).run("crosstabs", rows=["met"], cols=["team"]).plain()
    assert said.startswith("For Met, every answer's share is about the same in each group of 30 cases or more: “Yes” was given by 78% to 79%.") or said.startswith("For met, every"), said
    (said,) = study(d.iloc[50:200]).run("crosstabs", rows=["met"], cols=["team"]).plain()
    assert "the share answering “Yes” differs: 79% among “B” against 56% among “A”" in said


def test_a_table_of_counts_says_one_percentage_where_nobody_is_missing(files):
    df = pd.DataFrame({"team": ["Sales", "Ops", "IT"] * 10, "grade": pd.Series(["Low", "Medium", "High"] * 9 + [None] * 3, dtype=object)})
    out = Study(files, df).run("frequencies", vars=["team", "grade"])
    whole, some = out.table("team"), out.table("grade")
    assert [c["label"] for c in whole["columns"]] == ["team", "Count", "Percent"] and [r["value"] for r in whole["rows"]][-1] == "Total"
    assert [c["label"] for c in some["columns"]] == ["grade", "Count", "Percent", "Valid percent", "Cumulative percent"], "low to high are in order, and three have no answer"


def test_a_yes_or_no_is_told_by_its_yes(study):
    s = study(pd.DataFrame({"reopened": ["Yes"] * 7 + ["No"] * 93, "late": ["Y"] * 60 + ["N"] * 30 + [None] * 10, "kind": ["Car"] * 60 + ["Van"] * 40}))
    said = lambda name: s.run("frequencies", vars=[name]).sentences()[0]
    assert said("reopened") == "7.0% of the 100 cases with an answer have “Yes” for reopened."
    assert said("late") == "66.7% of the 90 cases with an answer have “Y” for late (10 were missing)."
    assert s.run("frequencies", vars=["reopened"]).charts()[0]["headline"] == "7.0% have “Yes” for reopened"
    assert said("kind").startswith("The most common answer for kind was “Car”")


def test_a_table_for_each_of_too_many_groups_is_refused_at_once(study):
    s = study(pd.DataFrame({"a": ["x", "y"] * 300, "b": ["p", "p", "q"] * 200, "town": [f"Town {i // 2}" for i in range(600)]}))
    with pytest.raises(Problem, match="town has 300 groups, so this would be 300 tables"):
        s.run("crosstabs", rows=["a"], cols=["b"], layer=["town"])
