"""Comparing groups, checked against R (tests/reference/make_reference.R)."""

import json
import time

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data, ref, run_shown
from tally_engine import chooser, transforms

KNOWN = {"region": {"values": {"1": "North", "2": "South", "3": "East", "4": "West"}, "measure": "nominal", "label": "Region"},
         "gender": {"values": {"1": "Women", "2": "Men"}, "measure": "nominal", "label": "Gender"}}


def close(a, b, rel=1e-6):
    assert a == pytest.approx(b, rel=rel, abs=1e-9), (a, b)


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


@pytest.fixture()
def sw(study):
    return study(data("study"), known=KNOWN, weight="wt")


def test_one_sample_t(s):
    r = ref("ttest_one")
    row = s.run("ttest_one", {"value": 60}, vars=["score1"]).table("Test against")["rows"][0]
    close(row["t"], r["t"]); close(row["df"], r["df"]); close(row["p"], r["p"]); close(row["lo"], r["lo"]); close(row["hi"], r["hi"])


def test_independent_t(s):
    r = ref("ttest_ind")
    out = s.run("ttest_independent", vars=["score1"], by=["gender"])
    welch, student = out.table("Test")["rows"]
    close(welch["t"], r["welch_t"]); close(welch["df"], r["welch_df"]); close(welch["p"], r["welch_p"]); close(welch["lo"], r["welch_lo"]); close(welch["hi"], r["welch_hi"])
    close(student["t"], r["student_t"]); close(student["df"], r["student_df"]); close(student["p"], r["student_p"])
    es = {x["measure"]: x["value"] for x in out.table("Effect size")["rows"]}
    # Hedges' g: the usual short correction, 1 - 3 / (4N - 9), here; R's effectsize uses the exact one
    close(es["Cohen's d"], r["d"]); close(es["Hedges' g"], r["g"], rel=1e-3)
    assert f"F(1, 598) = {r['levene_F']:.3f}" in out.table("Test")["footnotes"][0]
    assert "Women" in out.sentences()[0] and "Men" in out.sentences()[0]


def test_independent_t_names_two_of_several_groups(s):
    out = s.run("ttest_independent", {"group1": "North", "group2": "4"}, vars=["score1"], by=["region"])
    assert [r["group"] for r in out.table("by Region")["rows"]] == ["North", "West"]
    with pytest.raises(Exception, match="has 4 groups"):
        s.run("ttest_independent", vars=["score1"], by=["region"])


def test_independent_t_weighted(sw):
    r = ref("ttest_ind_weighted")
    row = sw.run("ttest_independent", vars=["score1"], by=["gender"]).table("Test")["rows"][0]
    close(abs(row["t"]), abs(r["t"])); close(row["df"], r["df"]); close(row["p"], r["p"]); close(abs(row["diff"]), abs(r["diff"]))


def test_paired_t(s):
    r = ref("ttest_paired")
    row = s.run("ttest_paired", first=["score1"], second=["score2"]).table("Paired differences")["rows"][0]
    close(row["t"], r["t"]); close(row["df"], r["df"]); close(row["p"], r["p"]); close(row["mean"], r["diff"]); close(row["ci_lo"], r["lo"]); close(row["ci_hi"], r["hi"])


def test_one_way_anova(s):
    r = ref("anova_oneway")
    out = s.run("anova_oneway", {"posthoc": "tukey"}, vars=["score1"], by=["region"])
    between, within, _ = out.table("ANOVA")["rows"]
    close(between["F"], r["F"]); close(between["p"], r["p"]); close(between["ss"], r["ssb"]); close(within["ss"], r["ssw"]); assert (between["df"], within["df"]) == (r["df1"], r["df2"])
    welch = out.row("Robust", test="Welch")
    close(welch["F"], r["welch_F"]); close(welch["df2"], r["welch_df2"]); close(welch["p"], r["welch_p"])
    assert f"= {r['levene_F']:.3f}" in out.table("Robust")["footnotes"][0]
    es = {x["measure"]: x["value"] for x in out.table("Effect size")["rows"]}
    close(es["Eta squared"], r["eta2"]); close(es["Omega squared"], r["omega2"])
    # Tukey: the studentised range is worked out by numerical integration in SciPy and in R, each its own way
    t21 = out.row("Tukey", a="North", b="South")
    close(t21["diff"], r["tukey_diff_2_1"]); close(t21["p"], r["tukey_p_2_1"], rel=1e-4)
    t41 = out.row("Tukey", a="North", b="West")
    close(t41["p"], r["tukey_p_4_1"], rel=1e-4); close(t41["lo"], r["tukey_lo_4_1"], rel=1e-4)


def test_one_way_anova_other_post_hocs(s):
    r = ref("anova_oneway")
    gh = s.run("anova_oneway", {"posthoc": "games_howell"}, vars=["score1"], by=["region"])
    # rstatix gives these p values rounded to three significant figures; the limit rests on the
    # studentised range, as Tukey's does
    assert abs(gh.row("Games-Howell", a="North", b="South")["p"] - r["gh_p_1_2"]) < 6e-4
    assert abs(gh.row("Games-Howell", a="North", b="West")["p"] - r["gh_p_1_4"]) < 6e-4
    close(gh.row("Games-Howell", a="North", b="West")["lo"], r["gh_lo_1_4"], rel=1e-3)
    bf = s.run("anova_oneway", {"posthoc": "bonferroni"}, vars=["score1"], by=["region"])
    close(bf.row("Bonferroni", a="North", b="South")["p"], r["bonf_p_2_1"]); close(bf.row("Bonferroni", a="North", b="West")["p"], r["bonf_p_4_1"])


def test_one_way_anova_weighted(sw):
    r = ref("anova_oneway_weighted")
    row = sw.run("anova_oneway", vars=["score1"], by=["region"]).table("Test")["rows"][0]
    close(row["F"], r["F"]); close(row["df1"], r["df1"]); close(row["df2"], r["df2"]); close(row["p"], r["p"])


def test_factorial_anova_type_three(s):
    r = ref("anova_factorial")
    out = s.run("anova_factorial", dependent=["score1"], factors=["region", "gender"])
    t = out.table("between-subjects")
    rows = {x["source"]: x for x in t["rows"]}
    close(rows["Region"]["F"], r["region_F"]); close(rows["Region"]["p"], r["region_p"]); close(rows["Region"]["ss"], r["region_ss"]); close(rows["Region"]["eta"], r["region_eta"])
    close(rows["Gender"]["F"], r["gender_F"]); close(rows["Gender"]["ss"], r["gender_ss"])
    close(rows["Region × Gender"]["F"], r["inter_F"]); close(rows["Region × Gender"]["p"], r["inter_p"])
    close(rows["Error"]["ss"], r["error_ss"]); assert rows["Error"]["df"] == r["error_df"]
    assert f"R squared = {r['r2']:.3f}" in t["footnotes"][0]


def test_ancova_and_estimated_means(s):
    r = ref("ancova")
    out = s.run("anova_factorial", dependent=["score1"], factors=["region", "gender"], covariates=["age"])
    assert out.result["title"] == "ANCOVA"
    rows = {x["source"]: x for x in out.table("between-subjects")["rows"]}
    close(rows["Region"]["F"], r["region_F"]); close(rows["age"]["F"], r["age_F"]); close(rows["age"]["p"], r["age_p"]); close(rows["Region × Gender"]["F"], r["inter_F"])
    north = out.row("Estimated marginal means: Region", group="North")
    close(north["mean"], r["emm_region1"]); close(north["se"], r["emm_region1_se"])
    close(out.row("Estimated marginal means: Region", group="West")["mean"], r["emm_region4"])
    pair = out.row("Pairwise comparisons: Region", a="North", b="South")
    close(pair["diff"], r["pair_1_2_diff"]); close(pair["p"], r["pair_1_2_p"])
    close(out.row("Pairwise comparisons: Region", a="North", b="West")["p"], r["pair_1_4_p"])


def test_repeated_measures(s):
    r = ref("anova_repeated")
    out = s.run("anova_repeated", measures=["score1", "score2", "score3"])
    m = out.table("Mauchly")["rows"][0]
    # p values far out in a tail (Mauchly's, and Greenhouse-Geisser's below) agree to five figures
    close(m["W"], r["mauchly_W"]); close(m["p"], r["mauchly_p"], rel=1e-5); close(m["gg"], r["gg"]); close(m["hf"], r["hf"])
    rows = out.table("within-subjects")["rows"]
    assumed, gg = rows[0], rows[1]
    close(assumed["F"], r["F"]); close(assumed["ss"], r["ss"]); close(assumed["p"], r["p"]); assert assumed["df"] == r["df1"]
    close(gg["p"], r["gg_p"], rel=1e-5)
    err = [x for x in rows if x["source"].startswith("Error")][0]
    close(err["ss"], r["error_ss"]); assert err["df"] == r["df2"]
    assert out.table("Descriptives")["rows"][0]["n"] == r["n"]


def test_mixed_design(s):
    r = ref("anova_mixed")
    out = s.run("anova_repeated", measures=["score1", "score2", "score3"], between=["region"])
    b = out.table("between-subjects")["rows"][0]
    close(b["F"], r["between_F"]); close(b["ss"], r["between_ss"]); close(b["p"], r["between_p"])
    rows = out.table("within-subjects")["rows"]
    time = [x for x in rows if x["source"] == "Time"][0]
    inter = [x for x in rows if "×" in x["source"]][0]
    close(time["F"], r["time_F"]); close(time["ss"], r["time_ss"]); close(inter["F"], r["inter_F"]); close(inter["p"], r["inter_p"])
    m = out.table("Mauchly")["rows"][0]
    close(m["gg"], r["gg"]); close(m["hf"], r["hf"]); close(m["W"], r["mauchly_W"])


def test_manova(s):
    r = ref("manova", "region")
    out = s.run("manova", dependents=["score1", "score2", "score3"], factors=["region", "gender"])
    for stat, key in (("Pillai's trace", "Pillai"), ("Wilks' lambda", "Wilks"), ("Hotelling's trace", "Hotelling"), ("Roy's largest root", "Roy")):
        row = out.row("Multivariate", effect="Region", stat=stat)
        close(row["value"], r[key]["value"]); close(row["F"], r[key]["F"]); close(row["df1"], r[key]["df1"]); close(row["df2"], r[key]["df2"]); close(row["p"], r[key]["p"])


def test_weight_is_named_when_ignored(sw):
    out = sw.run("anova_repeated", measures=["score1", "score2", "score3"])
    assert any("weight (wt) was not used" in n for n in out.notices())


def test_means_table(s):
    out = s.run("means", {"anova": True}, vars=["score1"], by=["region"])
    assert out.table("by Region")["rows"][-1]["g0"] == "Total"
    close(out.table("ANOVA table")["rows"][0]["F"], ref("anova_oneway", "F"))


def test_independent_t_test_reads_first_group_minus_second_in_either_order(study):
    s = study(data("study"), known=KNOWN)
    one = s.run("ttest_independent", {"group1": "1", "group2": "2"}, vars=["score1"], by=["gender"])
    two = s.run("ttest_independent", {"group1": "2", "group2": "1"}, vars=["score1"], by=["gender"])
    for out, first in ((one, "Women"), (two, "Men")):
        rows = out.tables()[0]["rows"]
        test = out.tables()[1]["rows"][0]
        assert rows[0]["group"] == first
        # The difference is the first group's mean less the second's, with the same sign as t.
        assert test["diff"] == pytest.approx(rows[0]["mean"] - rows[1]["mean"]) and (test["diff"] > 0) == (test["t"] > 0)
    words = two.sentences()[0]
    assert words.startswith("score1 was significantly higher for “Men” (M = 61.73")


def test_independent_t_test_estimation_plot_takes_its_figures_from_the_tables(study, sw):
    s = study(data("study"), known=KNOWN)
    for run in (s, sw):
        out = run.run("ttest_independent", {"chart": False, "estimation": True}, vars=["score1"], by=["gender"])
        [c] = out.charts()
        groups, test = out.tables()[0]["rows"], out.tables()[1]["rows"][0]
        assert c["kind"] == "estimation" and [g["name"] for g in c["groups"]] == [r["group"] for r in groups]
        for g, r in zip(c["groups"], groups):
            # Each group's interval is the one its table gives (design-based with a weight on), not one worked out again.
            assert (g["mean"], g["lo"], g["hi"]) == (r["mean"], r["ci_lo"], r["ci_hi"]) and g["lo"] < g["mean"] < g["hi"]
            assert 0 < len(g["points"]) <= 300 and g["points"] == sorted(g["points"])
        d = c["difference"]
        assert (d["est"], d["lo"], d["hi"]) == pytest.approx((test["diff"], test["lo"], test["hi"]))
        assert c["headline"] and "zero" in c["description"]


def test_paired_t_test_slope_chart_counts_every_case(s):
    out = s.run("ttest_paired", {"chart": False, "slope": True}, first=["score1"], second=["score2"])
    [c] = out.charts()
    stats_rows = out.tables()[0]["rows"]
    assert c["kind"] == "slope" and len(c["pairs"]) <= 200
    k = c["counts"]
    assert k["up"] + k["down"] + k["same"] == stats_rows[0]["n"] == c["footer"]["n"]
    assert [m["mean"] for m in c["means"]] == [r["mean"] for r in stats_rows]
    assert all(m["lo"] < m["mean"] < m["hi"] for m in c["means"])
    assert f"{k['up']:,} went up" in c["description"]


def test_factorial_interaction_plot_draws_each_cell_with_its_interval_and_reads_the_test(s):
    out = s.run("anova_factorial", dependent=["score1"], factors=["region", "gender"])
    [c] = out.charts()
    assert c["kind"] == "line" and c["x_type"] == "category" and len(c["series"]) == 2
    for line in c["series"]:
        assert len(line["values"]) == len(line["lo"]) == len(line["hi"]) == len(c["x"]) == 4
        assert all(lo < v < hi for lo, v, hi in zip(line["lo"], line["values"], line["hi"]))
    test = next(r for r in out.table("Tests of between-subjects effects")["rows"] if "×" in r["source"])
    assert f"F({test['df']}," in c["description"]
    assert ("did not clearly depend" in c["headline"]) == (test["p"] >= 0.05) and c["headline"].endswith("on Gender")
    # Without the interaction in the model there is no test of it to read.
    plain = s.run("anova_factorial", {"interactions": False}, dependent=["score1"], factors=["region", "gender"])
    assert plain.charts()[0]["headline"].startswith("Estimated mean")


def test_group_letters_join_the_groups_that_did_not_differ():
    from tally_engine.results import group_letters

    # Four groups, highest first: 0 and 1 alike, 1 and 2 alike, 3 apart from all.
    letters = group_letters([10, 9, 8, 1], [(0, 2), (0, 3), (1, 3), (2, 3)])
    assert letters == ["a", "ab", "b", "c"]
    assert group_letters([3, 2, 1], []) == ["a", "a", "a"]
    assert group_letters([1, 2, 3], [(0, 1), (0, 2), (1, 2)]) == ["c", "b", "a"]


def test_no_letters_when_no_groups_differed():
    """The same letter over every bar would say nothing."""
    from tally_engine.procedures.compare import letters_for

    rows = [{"mean": 3}, {"mean": 2}, {"mean": 1}]
    pairs = [{"i": 0, "j": 1, "p": 0.4}, {"i": 0, "j": 2, "p": 0.01}, {"i": 1, "j": 2, "p": 0.6}]
    assert letters_for(rows, pairs, "Tukey HSD")["letters"] == ["a", "ab", "b"]
    assert letters_for(rows, [{**p, "p": 0.3} for p in pairs], "Tukey HSD") == {}


def test_one_way_anova_letters_come_from_its_post_hoc_table(s):
    out = s.run("anova_oneway", vars=["score1"], by=["region"])
    [c] = out.charts()
    pairs = next(t for t in out.tables() if t["title"].startswith("Post hoc"))["rows"]
    letters = dict(zip(c["categories"], c["letters"]))
    for r in pairs:
        # Two groups share a letter exactly when the post hoc test did not find them different.
        assert (not set(letters[r["a"]]) & set(letters[r["b"]])) == (r["p"] < 0.05)
    assert "Tukey" in c["letters_note"] or "Games-Howell" in c["letters_note"]


def test_weighted_correlation_scatter_draws_no_least_squares_band(sw):
    [c] = sw.run("correlations", vars=["age", "score1"]).charts()
    assert "band" not in c and c["lines"]


@pytest.mark.parametrize("pid", ["ttest_independent", "mann_whitney", "bayes_ttest_independent"])
def test_the_code_shown_compares_the_two_groups_chosen(study, pid):
    """With four regions, the lines must take the two asked for, in the order asked."""
    d = data("study")
    out = study(d, known=KNOWN).run(pid, {"group1": "3", "group2": "2"}, vars=["score1"], by=["region"])
    space = run_shown("\n".join(x for x in out.result["code"].splitlines() if not x.startswith("print(") and "pingouin" not in x), d)
    assert [len(g) for g in space.get("groups") or (space["a"], space["b"])] == [d.loc[d["region"] == k, "score1"].notna().sum() for k in (3, 2)]


@pytest.mark.parametrize("pid", ["binomial_test", "bayes_proportion"])
def test_the_code_shown_counts_the_category_chosen(study, pid):
    d = data("study")
    out = study(d, known=KNOWN).run(pid, {"category": "Men"}, vars=["gender"])
    assert "== 2)" in out.result["code"]


def test_the_studentized_range_is_scipys():
    """Every pair at once, against SciPy's one at a time."""
    from scipy import stats

    from tally_engine.procedures import studentized

    q = np.array([0.05, 0.5, 2, 3.5, 5, 8, 15])
    for k in (3, 7, 20):
        for df in (1.2, 2, 5, 17.3, 500, 20000):
            assert studentized.sf(q, k, np.full(len(q), df)) == pytest.approx(stats.studentized_range.sf(q, k, df), abs=1e-8)
        dfs = np.array([1.2, 4, 17.3, 17.3, 20000])
        assert studentized.sf(studentized.isf(0.05, k, dfs), k, dfs) == pytest.approx(np.full(5, 0.05), rel=1e-10)
    assert studentized.isf(0.05, 7, [17.3])[0] == pytest.approx(stats.studentized_range.isf(0.05, 7, 17.3), rel=1e-8)
    # far out, where one minus a rounded figure would be nought
    assert 0 < studentized.sf([60.0], 5, [200])[0] < 1e-60


@pytest.mark.parametrize("posthoc", ["tukey", "games_howell"])
def test_twenty_groups_are_compared_quickly(study, posthoc):
    df = pd.DataFrame({"y": np.random.default_rng(3).normal(size=600), "g": np.arange(600) % 20})
    s = study(df, known={"g": {"measure": "nominal"}})
    start = time.perf_counter()
    out = s.run("anova_oneway", {"posthoc": posthoc}, vars=["y"], by=["g"])
    assert len(out.table("Post hoc")["rows"]) == 190
    assert time.perf_counter() - start < 20           # run twice here, and it took over a minute


def test_a_total_says_what_belongs_to_no_group(study):
    df = pd.DataFrame({"fund": ["Roof", "Roof", None, "Books", None, None], "gift": [10.0, 5.5, 20.25, 3.0, np.nan, 4.0]})
    out = study(df).run("means", {"total": True}, vars=["gift"], by=["fund"])
    assert "2 more cases have a value for gift and none for fund. They add up to 24.25, which is not in the table." in out.notices()
    assert not any("more case" in n for n in study(df.dropna()).run("means", {"total": True}, vars=["gift"], by=["fund"]).notices())
    assert not any("more case" in n for n in study(df).run("means", vars=["gift"], by=["fund"]).notices()), "a mean is of the cases that have a group"


def test_figures_with_a_row_for_each_thing_are_one_table_and_one_chart(study):
    """Three years of sales for each month made three charts of twelve bars, in order of size."""
    months = ["Jan", "Feb", "Mar", "Apr", "May"]
    s = study(pd.DataFrame({"Month": months, "y2023": [100, 113, 126, 102, 115], "y2024": [120, 137, 154, 130, None], "Staff_kg": [1.0, 2, 3, 4, 5]}))
    out = s.run("means", vars=["y2023", "y2024"], by=["Month"])
    (chart,), (table,) = out.charts(), [b for b in out.result["blocks"] if b["type"] == "table"]
    assert chart["kind"] == "line" and chart["x"] == months and [x["values"][4] for x in chart["series"]] == [115, None]
    assert [c["label"] for c in table["columns"]] == ["Month", "y2023", "y2024"] and len(table["rows"]) == 5
    assert out.plain() == ["Each Month is a single case, so there is nothing to average or test. They differ most on “y2024”: 120 for “Jan” and 154 for “Mar”."]
    assert len(s.run("means", vars=["y2023", "Staff_kg"], by=["Month"]).charts()) == 2          # no one axis holds both


def test_percentages_that_share_out_each_question_are_told_as_a_scale(study):
    from tally_engine.chooser import suggest_tried

    answers = ["Strongly agree", "Agree", "Neither", "Disagree", "Strongly disagree"]
    s = study(pd.DataFrame({"Question": ["Paid fairly", "Like my job", "Listened to"], **dict(zip([a.replace(" ", "_") for a in answers], [[8, 25, 18], [22, 40, 35], [20, 15, 22], [30, 12, 15], [20, 8, 10]]))}))
    names = [v["name"] for v in s.meta["variables"][1:]]
    for v in s.meta["variables"][1:]:
        v["measure"], v["label"] = "scale", v["name"].replace("_", " ")
    first = suggest_tried(s.files, s.meta, "describe", {"vars": names, "by": []})[0]
    assert (first["procedure"], first["slots"]["by"]) == ("means", ["Question"])
    out = s.run("means", first["options"], vars=names, by=["Question"])
    chart = out.charts()[0]
    assert chart["kind"] == "diverging" and chart["categories"] == [a.replace(" ", "_") for a in answers[::-1]] and [i["name"] for i in chart["items"]] == ["Like my job", "Listened to", "Paid fairly"]
    assert out.plain()[0].endswith("“Like my job” had the most answers of “Agree” or “Strongly_agree” (65%) and “Paid fairly” the fewest (30%).")


def test_a_row_for_each_round_is_not_the_waves_of_a_survey(study):
    from tally_engine.chooser import cautions, suggest_tried

    s = study(pd.DataFrame({"Round": [1, 2, 3, 4, 5], "Team_A": [8, 6, 10, 7, 9], "Team_B": [7, 9, 8, 6, 9]}))
    given = {"vars": ["Team_A", "Team_B"], "by": ["Round"]}
    first = suggest_tried(s.files, s.meta, "describe", given)[0]
    assert (first["procedure"], first["options"]["order"]) == ("means", "coded") and not cautions(s.files, s.meta, "describe", given)


FUNNEL = pd.DataFrame({"Step": ["Visited", "Signed up", "Added card", "Paid"], "Users": [12400.0, 3100, 1240, 868]})


def test_how_many_got_through_each_step(study):
    for order in ("coded", "mean"):
        out = study(FUNNEL).run("means", {"order": order}, vars=["Users"], by=["Step"])
        assert out.plain() == ["Of the 12,400 at “Visited”, 868 (7.0%) got as far as “Paid”. The most were lost between “Visited” and “Signed up”, where 75% went no further."]
        rows = out.table("Users by Step")["rows"]
        assert [r["g0"] for r in rows] == FUNNEL["Step"].tolist() and [r["kept"] for r in rows] == [None, 25, 40, 70] and rows[-1]["of_first"] == 7


def test_a_row_for_each_thing_is_in_the_order_of_the_file(study):
    out = study(FUNNEL.assign(Users=[5.0, 9, 2, 7])).run("means", vars=["Users"], by=["Step"])
    assert out.plain()[0].startswith("Each group is a single case") and [r["g0"] for r in out.table("Users by Step")["rows"]][:4] == FUNNEL["Step"].tolist()
    assert "kept" not in str(study(FUNNEL.rename(columns={"Step": "Town"})).run("means", vars=["Users"], by=["Town"]).result)


def test_an_average_of_unlike_things_is_said_to_be(study):
    s = study(FUNNEL)
    (told,) = chooser.cautions(s.files, s.meta, "describe", {"vars": ["Users"]})
    assert told["kind"] == "row_for_each" and told["fills"] == {"by": ["Step"]}
    assert chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Users"], "groups": ["Step"]}) == []
    s = study(FUNNEL.rename(columns={"Step": "Name"}))
    assert not any(c["kind"] == "row_for_each" for c in chooser.cautions(s.files, s.meta, "describe", {"vars": ["Users"]}))


@pytest.mark.parametrize("names, beside", [(["Lab", "Con", "Grn"], True), (["Red", "Blue"], True), (["Before", "After"], False), (["Score 1", "Score 2", "Score 3"], False), (["autumn", "spring", "again"], False), (["Left eye", "Right eye"], True)])
def test_things_side_by_side_are_not_told_as_occasions(files, names, beside):
    rng = np.random.default_rng(6)
    s = Study(files, pd.DataFrame({n: rng.normal(50 + 4 * i, 6, 60) for i, n in enumerate(names)}))
    out = s.run("ttest_paired" if len(names) == 2 else "anova_repeated", **(dict(zip(("first", "second"), [[v["name"]] for v in s.meta["variables"]])) if len(names) == 2 else {"measures": [v["name"] for v in s.meta["variables"]]}))
    said = " ".join(out.plain())
    assert ("went from" in said or "occasions" in said) is not beside
    if len(names) == 3:
        assert out.charts()[-1]["kind"] == ("bar" if beside else "line")
        assert ("between the 3 measures" in str(out.result["blocks"])) is beside


def test_a_published_table_says_where_men_and_women_part(files):
    s = Study(files, pd.DataFrame({"Answer": ["Very", "Fairly", "Not very", "Not at all", "Don't know"], "Male (%)": [27.0, 43, 20, 8, 2], "Female (%)": [35.0, 41, 16, 6, 2]}))
    men, women = (v["name"] for v in s.meta["variables"][1:])
    for goal, slots in (("describe", {"vars": [men, women]}), ("repeated", {"measures": [men, women]})):
        first = chooser.suggest_tried(s.files, s.meta, goal, slots)[0]
        assert first["procedure"] == "means" and not first["options"].get("total")
        assert not [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == "few_cases"]
    out = s.run("means", first["options"], **first["slots"])
    assert out.plain() == ["The widest gap is at “Very”: 35% for Female against 27% for Male."]


def test_half_days_added_up_need_one_place(files):
    s = Study(files, pd.DataFrame({"Reason": ["Cold", "Back", "Cold", "Back"], "Days lost": [1.5, 2, 3, 4], "Cost (£)": [10.5, 20, 30, 40]}))
    said = " ".join(s.run("means", {"total": True}, vars=[v["name"] for v in s.meta["variables"][1:]], by=["Reason"]).plain())
    assert "comes to 10.5 over" in said and "Cost comes to £100.50 over" in said


def test_a_field_trial_in_blocks_is_not_called_too_small(files):
    rng = np.random.default_rng(4)
    df = pd.DataFrame([{"Nitrogen": f"N{n}", "Block": f"Block {b}", "Yield": 6 + n / 60 + rng.normal(0, .4)} for b in range(1, 5) for n in (0, 60, 120, 180, 240)])
    said = lambda d: [b["text"] for b in Study(files, d).run("anova_factorial", {"interactions": False}, dependent=["Yield"], factors=["Nitrogen", "Block"]).result["blocks"] if b["type"] == "notice"]
    assert not [t for t in said(df) if "fewer than 10" in t]
    assert [t for t in said(df.drop(index=[0, 7])) if "fewer than 10" in t]


def test_gifts_are_added_up_in_words(files):
    s = Study(files, pd.DataFrame({"Amount": [5.0, 10, 20.5] * 10}))
    assert s.run("descriptives", {"stats": ["n", "sum", "mean", "sd"]}, vars=["Amount"]).plain()[0].endswith("Added together, that is 355.")


def test_a_group_told_by_a_long_decimal_has_a_short_name(study):
    price = [100.0, 105, 98, 110, 102, 104] + [180.0, 190, 175, 186, 181, 184]
    said = json.dumps(study(pd.DataFrame({"cpi": [1.07599997520447] * 6 + [1.5239999294281] * 6, "price": price})).run("ttest_independent", vars=["price"], by=["cpi"]).result["blocks"])
    assert "1.076" in said and "1.07599" not in said.replace('"_level": 1.07599997520447', "")
    close = [1.00000000011] * 6 + [1.00000000022] * 6
    said = json.dumps(study(pd.DataFrame({"cpi": close, "price": price})).run("ttest_independent", vars=["price"], by=["cpi"]).result["blocks"])
    assert "1.00000000011" in said and "1.00000000022" in said, "two groups, two names"


SALES = pd.DataFrame({
    "month": pd.Categorical(["Jan 2026", "Jan 2026", "Feb 2026", "Feb 2026", "Mar 2026", "Apr 2026", "Apr 2026"]).astype(str),
    "product": ["Mugs", "Cards", "Mugs", "Mugs", "Cards", "Mugs", "Cards"], "Total (£)": [9.5, 2.75, 19.0, 9.5, 5.5, 28.5, 0.1]})


def test_two_groupings_make_a_table_with_totals_at_its_ends(study):
    s = study(SALES)
    amount = s.meta["variables"][2]["name"]
    for by in (["month", "product"], ["product", "month"]):             # months go down the side whichever was chosen first
        out = s.run("means", {"total": True, "order": "total"}, vars=[amount], by=by)
        table = out.table("added together")
        assert [c["label"] for c in table["columns"]] == ["month", "Cards", "Mugs", "Total"]
        assert [(r["g0"], r["v0"], r["v1"], r["all"]) for r in table["rows"]] == [
            ("Jan 2026", 2.75, 9.5, 12.25), ("Feb 2026", None, 28.5, 28.5), ("Mar 2026", 5.5, None, 5.5), ("Apr 2026", 0.1, 28.5, pytest.approx(28.6)), ("Total", pytest.approx(8.35), 66.5, pytest.approx(74.85))]
        assert {c["format"] for c in table["columns"][1:]} == {"num2"}                                                                # £28.50 under £2.75, and not 28.5
        assert next(c["kind"] for c in out.charts()) == "line" and "A gap is where no case is in both groups." in table["footnotes"]
        assert "Taking each by itself, the most by month is from “Apr 2026” (£28.60, 38%), and by product from “Mugs” (£66.50, 89%)." in out.plain()


def test_an_average_at_the_end_is_of_the_cases_and_not_of_the_averages(study):
    df = pd.DataFrame({"town": ["A", "A", "A", "B", "B"], "sex": ["f", "f", "m", "f", "m"], "score": [1.0, 3.0, 8.0, 5.0, 9.0]})
    out = study(df).run("means", vars=["score"], by=["town", "sex"])
    table = out.table("averages")
    assert [(r["g0"], r["v0"], r["v1"], r["all"]) for r in table["rows"]] == [("A", 2.0, 8.0, 4.0), ("B", 5.0, 9.0, 7.0), ("All", 3.0, 8.5, pytest.approx(5.2))]
    assert out.charts()[0]["kind"] == "bar" and not out.charts()[0]["stacked"]


def test_the_longer_grouping_goes_down_and_two_long_ones_stay_a_list(study):
    df = pd.DataFrame({"a": [f"a{i % 3}" for i in range(400)], "b": [f"b{i % 20:02d}" for i in range(400)], "c": [f"c{i % 14:02d}" for i in range(400)], "y": np.arange(400.0)})
    s = study(df, known={k: {"measure": "nominal"} for k in "abc"})
    assert len(s.run("means", vars=["y"], by=["a", "b"]).table("averages")["rows"]) == 21
    assert not any("averages" in t["title"] for t in s.run("means", vars=["y"], by=["c", "b"]).tables())


def test_the_guide_puts_one_grouping_across(study):
    from tally_engine import chooser

    s = study(SALES)
    amount = s.meta["variables"][2]["name"]
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [amount], "by": ["month", "product"]})[0]
    assert first["procedure"] == "means" and first["slots"]["by"] == ["month", "product"] and first["options"]["total"]
    assert chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["product"], "by": ["month", "product"]}) is not None


def two_years(until="2026-11-30"):
    """Two sales a day: £9 and £11 in 2025, and £11 and £13 in 2026."""
    days = pd.date_range("2025-01-01", until, freq="D").repeat(2)
    return pd.DataFrame({"Date": days, "Sales (£)": np.where(days.year == 2026, 12.0, 10.0) + np.tile([-1, 1], len(days) // 2), "Till": 1.0 + np.arange(len(days)) % 3})


def test_this_year_is_set_beside_last_over_the_months_both_have(files):
    from tally_engine import chooser, procedures, transforms

    meta = files.adopt("Orders", two_years(), {}, {"kind": "upload"}, dates=True)
    day, sales, _ = (v["name"] for v in meta["variables"])
    said = chooser.cautions(files, meta, "describe", {"vars": [sales], "by": [day]})[0]
    assert said["or"]["fix_label"] == "Set 2025 beside 2026" and said["text"].endswith("Or set 2025 beside 2026, a month at a time.")
    meta = transforms.apply(files, meta["id"], said["or"]["fix"]["op"], {k: v for k, v in said["or"]["fix"].items() if k != "op"})["meta"]
    first = chooser.suggest_tried(files, meta, "describe", {"vars": [sales], **said["or"]["fills"]})[0]
    result = procedures.run("means", {"slots": first["slots"], "options": first["options"]}, files, meta)
    sentences = [b["text"] for b in result["blocks"] if b["type"] == "sentence"]
    assert sentences[0] == "Over the 11 months that both years have, 2026 came to £8,016, which is £1,336 (20%) more than the £6,680 of 2025."
    table = next(b for b in result["blocks"] if b["type"] == "table")
    assert [c["label"] for c in table["columns"]][1:] == ["2025", "2026", "Total", "2026 less 2025"]
    assert table["rows"][-2]["g0"] == "December" and "gap" not in table["rows"][-2] and table["rows"][-1]["gap"] == 1336


def test_a_date_within_one_year_or_with_nothing_to_add_up_is_not_set_beside_itself(files):
    from tally_engine import chooser

    meta = files.adopt("Orders", two_years("2025-12-20"), {}, {"kind": "upload"}, dates=True)
    day, sales, _ = (v["name"] for v in meta["variables"])
    assert "or" not in chooser.cautions(files, meta, "describe", {"vars": [sales], "by": [day]})[0]
    meta = files.adopt("Orders", two_years(), {}, {"kind": "upload"}, dates=True)
    assert "or" not in chooser.cautions(files, meta, "describe", {"vars": [day]})[0]


def test_one_figure_a_day_is_a_line_and_can_be_set_beside_last_year(files):
    from tally_engine import chooser

    days = pd.date_range("2025-01-01", "2026-11-30", freq="D")
    meta = files.adopt("Takings", pd.DataFrame({"Date": days, "Takings (£)": 10.0 + np.arange(len(days)) % 7 * 3.5}), {}, {"kind": "upload"}, dates=True)
    day, takings = (v["name"] for v in meta["variables"])
    said = chooser.cautions(files, meta, "describe", {"vars": [takings], "by": [day]})
    assert [c["kind"] for c in said] == ["years_beside"] and len(said[0]["fills"]["by"]) == 2
    assert chooser.suggest_tried(files, meta, "describe", {"vars": [takings], "by": [day]})[0]["procedure"] == "chart"


def donors(study, n=60):
    """Donor 0 gives most and most often: 60 gifts, then 59, down to 1, of £2 to £13 in turn."""
    who = np.repeat(np.arange(n), np.arange(n, 0, -1))
    return study(pd.DataFrame({"donor": [f"Donor {i:02d}" for i in who], "Amount (£)": 2.0 + np.arange(len(who)) % 12}))


def test_a_long_list_says_how_much_the_first_few_bring_in(study):
    from tally_engine import chooser

    s = donors(study)
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [s.meta["variables"][1]["name"]], "by": ["donor"]})[0]
    out = s.run(first["procedure"], first["options"], **first["slots"])
    rows = out.tables()[0]["rows"][:-1]
    assert [r["running"] for r in rows] == pytest.approx(np.cumsum([r["share"] for r in rows]).tolist()) and rows[-1]["running"] == pytest.approx(100)
    first_ten, half = 100 * sum(r["sum"] for r in rows[:10]) / sum(r["sum"] for r in rows), next(i for i, r in enumerate(rows, 1) if r["running"] >= 50)
    assert f"The 10 highest of the 60 come to {first_ten:.0f}% of it. Half of it comes from the first {half}." in out.plain()
    assert any(p.startswith("Among the 56 with 5 cases or more, the average was highest for ") for p in out.plain())
    drawn = out.charts()[0]
    assert len(drawn["categories"]) == 20 and drawn["title"].endswith("the 20 highest of 60") and drawn["horizontal"]
    few = study(pd.DataFrame({"g": list("aabbcc"), "y": [1.0, 2, 3, 4, 5, 6]})).run("means", {"total": True, "order": "total"}, vars=["y"], by=["g"])
    assert "Running share" not in [c["label"] for c in few.tables()[0]["columns"]]


def test_a_long_list_of_names_is_counted_from_the_most_common(study):
    from tally_engine import chooser

    s = donors(study)
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["donor"]})[0]
    assert (first["procedure"], first["options"]["order"]) == ("frequencies", "count")
    out = s.run("frequencies", first["options"], vars=["donor"])
    assert out.charts()[0]["categories"][:2] == ["Donor 00", "Donor 01"] and len(out.charts()[0]["categories"]) == 20
    assert not s.run("frequencies", vars=["donor"]).charts()            # in the order of the alphabet there is no twenty to pick


def _budgets():
    months = ["Apr 2026", "May 2026", "Jun 2026", "Jul 2026"]
    planned = {"Housing": 42000.0, "IT": 15500.0, "Parks": 9500.0}
    off = {"Housing": [-1200.0, 800, -900, -2100], "IT": [900.0, 1300, 400, 1100], "Parks": [-300.0, 0, -450, -120]}
    return pd.DataFrame([{"Month": m, "Department": d, "Actual (£)": planned[d] + off[d][i], "Budget (£)": planned[d]} for i, m in enumerate(months) for d in planned])


def test_a_budget_over_several_months_is_added_up_for_each_department(files):
    s = Study(files, _budgets())
    actual, budget = (v["name"] for v in s.meta["variables"][2:4])
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [actual, budget], "by": ["Department"]})[0]
    assert first["procedure"] == "means" and "side by side, and how far apart they are" in first["why"]
    out = s.run("means", first["options"], **first["slots"])
    (table,) = out.tables()
    assert [r["g0"] for r in table["rows"]] == ["Housing", "IT", "Parks", "Total"]
    assert [r["gap"] for r in table["rows"]] == [-3400, 3700, -870, -570]          # what was spent less the budget, whichever was chosen first
    assert "1 of the 3 went over: “IT” (by £3,700, 6.0%). Furthest under is “Housing” (by £3,400, 2.0%)." in " ".join(out.plain())


def test_a_budget_by_department_and_month_says_where_it_went_over(files):
    s = Study(files, _budgets())
    actual, budget = (v["name"] for v in s.meta["variables"][2:4])
    out = s.run("means", {"total": True}, vars=[actual, budget], by=["Department", "Month"])
    table = out.tables()[0]
    assert table["title"] == "Actual less Budget, by Month and Department"
    assert [r["all"] for r in table["rows"]] == [-600, 2100, -950, -1120, -570]
    said = " ".join(out.plain())
    assert "Altogether, Actual is £570 (0.2%) under Budget. It went furthest over for “May 2026” and “IT”, by £1,300." in said
    assert "By Department, 1 of the 3 went over: “IT” (by £3,700)." in said
    assert "By Month there is no one highest" in said          # the same budget every month
    assert "Actual less Budget" not in str(s.run("means", {}, vars=[actual, budget], by=["Department", "Month"]).tables()[0]["title"])


def test_money_with_no_department_is_told_of(files):
    df = _budgets()
    df.loc[0, "Department"] = None
    s = Study(files, df)
    actual, budget = (v["name"] for v in s.meta["variables"][2:4])
    assert "1 case has figures and no Department" in str(s.run("means", {"total": True}, vars=[budget, actual], by=["Department"]).notices())


def test_months_still_to_come_are_not_money_saved(files):
    df = _budgets()
    df.loc[df["Month"] == "Jul 2026", "Actual (£)"] = np.nan
    s = Study(files, df)
    actual, budget = (v["name"] for v in s.meta["variables"][2:4])
    for by in (["Department"], ["Department", "Month"]):
        out = s.run("means", {"total": True}, vars=[budget, actual], by=by)
        assert "3 cases have a figure for Budget and none for Actual. Budget and Actual are set side by side over the 9 with both." in str(out.notices())
        total = out.tables()[0]["rows"][-1]
        assert total["gap" if len(by) == 1 else "all"] == 550          # over what has been spent so far, and not £66,450 under


def _tickets():
    r = np.random.default_rng(5)
    days = pd.date_range("2026-01-02", "2026-07-03", freq="D")
    days = days[(days.dayofweek < 5) & (days.month != 4)]          # nobody in April
    at = np.sort(r.choice(len(days), 300))
    return pd.DataFrame({"Opened": days[at], "Cost (£)": r.gamma(4, 20, 300).round(2)})


def test_how_many_each_month_is_counted_and_a_month_only_begun_is_told_of(files):
    s = Study(files, _tickets())
    s.meta = transforms.apply(s.files, s.meta["id"], "date_groups", {"var": "Opened", "by": "month"})["meta"]
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Opened_month"]})[0]
    assert first["procedure"] == "frequencies" and first["why"] == "How many there were each month, and which had the most."
    out = s.run("frequencies", vars=["Opened_month"])
    counts = {r["value"]: r["count"] for r in out.tables()[0]["rows"]}
    assert counts["Apr 2026"] == 0 and list(counts)[:7] == [f"{m} 2026" for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul")]
    (chart,) = out.charts()
    assert chart["series"][0]["values"] == [counts[c] for c in chart["categories"]]          # how many, and not a percentage of the year
    most = max(list(counts)[:7], key=counts.get)
    assert f"By Opened (month), the most were in “{most}”: {counts[most]:g} of the 300 cases" in " ".join(b["text"] for b in out.result["blocks"] if b["type"] == "sentence")
    note = "The dates end on 3 Jul 2026, so “Jul 2026” is only part of a month."
    assert note in str(out.notices())
    cost = s.meta["variables"][1]["name"]
    assert note in str(s.run("means", {"total": True}, vars=[cost], by=["Opened_month"]).notices())
    assert note not in str(s.run("means", {}, vars=[cost], by=["Opened_month"]).notices())          # an average is as good for three days


def test_months_that_are_all_there_are_not_called_part_of_one(files):
    df = _tickets()
    s = Study(files, df[df["Opened"] < "2026-06-30"])
    s.meta = transforms.apply(s.files, s.meta["id"], "date_groups", {"var": "Opened", "by": "month"})["meta"]
    assert "only part of" not in str(s.run("frequencies", vars=["Opened_month"]).notices())


def test_many_weeks_are_a_line(files):
    s = Study(files, _tickets())
    s.meta = transforms.apply(s.files, s.meta["id"], "date_groups", {"var": "Opened", "by": "week"})["meta"]
    (chart,) = s.run("frequencies", vars=["Opened_week"]).charts()
    assert chart["kind"] == "line" and len(chart["x"]) == 27 and chart["y_min"] == 0 and 0 in chart["series"][0]["values"]
