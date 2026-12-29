"""Basic's plain words before the statistics (#275) and Wilcoxon's labels (#277)."""

import io
import json
import re

import numpy as np
import pandas as pd
import pytest
from conftest import Study, data
from openpyxl import load_workbook

from tally_engine import chooser, export, results
from tally_engine.datasets import Problem
from tally_engine.procedures import classify
from tally_engine.results import as_named, just_one

KNOWN = {"region": {"values": {"1": "North", "2": "South", "3": "East", "4": "West"}, "measure": "nominal", "label": "Region"},
         "gender": {"values": {"1": "Women", "2": "Men"}, "measure": "nominal", "label": "Gender"}}


def test_the_plain_sentence_comes_first_and_no_download_repeats_it(study):
    s = study(data("study"), known=KNOWN, weight="wt")
    runs = [("ttest_independent", {}, {"vars": ["score1"], "by": ["gender"]}),
            ("wilcoxon", {}, {"first": ["score1"], "second": ["score2"]}),
            ("crosstabs", {}, {"rows": ["region"], "cols": ["gender"]}),
            ("correlations", {}, {"vars": ["score1", "score2"]})]
    items = []
    for proc, options, slots in runs:
        out = s.run(proc, options, **slots)
        first = out.result["blocks"][0]
        assert first["type"] == "sentence" and first.get("plain"), f"{proc}: Basic's words lead, even ahead of the weight notice"
        assert len(out.plain()) == 1 and out.sentences(), proc
        for word in ("p =", "p <", "χ²", "t(", "df"):
            assert word not in first["text"], f"{proc}: no statistics in the plain words"
        items.append({**out.result, "id": proc, "title": proc})
    said = [b["text"] for it in items for b in it["blocks"] if b.get("plain")]
    page = export.export(items, s.meta, "html")[0].decode()
    blocks = json.dumps(export.to_blocks(export.edited(items), s.meta, {}), ensure_ascii=False)
    for text in said:
        assert text not in page and text not in blocks, "the downloads keep Expert's write-up"


def test_wilcoxon_says_how_many_went_up_and_down(study):
    df = pd.DataFrame({"before": [1, 2, 3, 4, 5, 6, 7, 8] * 5, "after": [2, 3, 3, 6, 4, 8, 9, 9] * 5})
    out = study(df).run("wilcoxon", first=["before"], second=["after"])
    assert out.plain()[0].startswith("From “before” to “after”, 30 of the 40 cases went up, 5 went down and 5 stayed the same.")


def test_wilcoxon_labels_keep_the_words_that_differ(study):
    stem = "How confident do you feel about speaking up on safety at work, "
    df = pd.DataFrame({"pre": [1, 2, 3, 4, 5] * 4, "post": [2, 3, 3, 5, 5] * 4})
    known = {"pre": {"label": stem + "BEFORE the workshop?"}, "post": {"label": stem + "AFTER the workshop?"}}
    rows = study(df, known=known).run("wilcoxon", first=["pre"], second=["post"]).tables()[0]["rows"]
    named = " ".join(str(v) for r in rows for v in r.values())
    assert "Before the workshop" in named and "After the workshop" in named


def test_suggestions_say_what_the_test_does_and_come_with_a_chart(study):
    s = study(data("study"), known={**KNOWN, "q1": {"measure": "ordinal"}, "q2": {"measure": "ordinal"}})
    got = {x["procedure"]: x for x in chooser.suggest(s.meta, "repeated", {"measures": ["q1", "q2"]})}
    assert "went up or down" in got["wilcoxon"]["why"] and "Wilcoxon" not in got["wilcoxon"]["why"]
    assert [c["kind"] for c in s.run("wilcoxon", got["wilcoxon"]["options"], **got["wilcoxon"]["slots"]).charts()] == ["slope"]
    described = chooser.suggest(s.meta, "describe", {"vars": ["score1"]})
    assert described[0]["procedure"] == "descriptives" and described[0]["options"].get("chart") is True
    assert "numbers" in described[0]["why"]


def test_more_analyses_open_with_plain_words(study):
    """#275, second round: the tests Basic's guide suggests most often."""
    s = study(data("study"), known={**KNOWN, "q1": {"measure": "ordinal"}, "q2": {"measure": "ordinal"}, "q3": {"measure": "ordinal"}})
    said = {proc: s.run(proc, options, **slots).plain() for proc, options, slots in [
        ("ttest_one", {"value": 60}, {"vars": ["score1"]}),
        ("binomial_test", {}, {"vars": ["satisfied"]}),
        ("chisquare_gof", {}, {"vars": ["region"]}),
        ("friedman", {}, {"measures": ["score1", "score2", "score3"]}),
        ("cochran_q", {}, {"measures": ["satisfied", "event", "gender"]}),
        ("anova_repeated", {}, {"measures": ["score1", "score2", "score3"], "between": []}),
        ("regression_linear", {}, {"dependent": ["score1"], "covariates": ["age", "income"], "factors": ["region"]}),
        ("regression_logistic", {}, {"dependent": ["satisfied"], "covariates": ["age", "score1"], "factors": ["gender"]}),
        ("agreement", {}, {"raters": ["q1", "q2"]}),
        ("reliability", {}, {"items": ["q1", "q2", "q3"]})]}
    for proc, words in said.items():
        assert len(words) == 1, proc
        for word in ("p =", "p <", "χ²", "α", "R²", "df", "nan"):
            assert word not in words[0], (proc, word)
    assert said["ttest_one"][0].startswith("On average, score1 was 60.40, against the 60 you named.")
    assert said["chisquare_gof"][0].startswith("For Region, “North” came up most often (29%) and “West” least (20%), where an even split would give each 25%.")
    assert said["regression_linear"][0].startswith("Together, these account for 7% of the differences in score1. The clearest link is with Region: score1 was 5.12 higher for “West” than for “North”")
    assert "odds of “1”" in said["regression_logistic"][0]
    assert said["reliability"][0].startswith("The 3 items ")


GRUBBY = ("p =", "p <", "χ²", "R²", "df", "nan", "None", "  ", "..")


@pytest.mark.parametrize("proc, options, slots, starts", [
    ("cox", {}, {"time": ["t"], "event": ["left"], "factors": ["who"]}, "“Women” tended to have the event later than “Men”."),
    ("kaplan_meier", {}, {"time": ["t"], "event": ["left"], "by": ["who"]}, "By 10.40 on t, half of “Men” had had the event (left is “1”); for “Women” it took until "),
    ("regression_ordinal", {}, {"dependent": ["sat"], "factors": ["who"]}, "“Women” tended to be lower on sat than “Men”."),
    ("regression_multinomial", {}, {"dependent": ["area"], "covariates": ["age"]}, "Going by these, "),
    ("glm", {}, {"dependent": ["visits"], "factors": ["who"]}, "visits was "),
    ("mixed", {}, {"dependent": ["y"], "cluster": ["clinic"], "covariates": ["age"]}, "Each one more of age goes with y 0.1"),
    ("mixed", {"family": "logit"}, {"dependent": ["left"], "cluster": ["clinic"], "covariates": ["age"]}, ""),
    ("gee", {}, {"dependent": ["y"], "cluster": ["clinic"], "covariates": ["age"]}, "Each one more of age goes with y "),
    ("moderation", {}, {"x": ["age"], "y": ["y"], "w": ["m"]}, "Nothing shows that the link between age and y depends on m."),
    ("mediation", {"samples": 1000}, {"x": ["age"], "y": ["y2"], "m": ["m"]}, "The link between age and y2 seems to run through m: "),
    ("anova_factorial", {}, {"dependent": ["y"], "factors": ["who", "area"]}, "On average, y differs by who (highest for “Men”"),
    ("manova", {}, {"dependents": ["y", "m"], "factors": ["who"]}, "Taken together, y and m differ by who."),
    ("means", {}, {"vars": ["y"], "by": ["who"]}, "On average, y was highest for “Men” ("),
    ("explore", {}, {"vars": ["t"]}, "On average, t was "),
    ("normality", {}, {"vars": ["t"]}, "The values of t are not spread like a bell curve: they have a long tail to the high side."),
    ("runs_test", {}, {"vars": ["row"]}, "High values of row tend to come together in the file"),
    ("median_test", {}, {"vars": ["y"], "by": ["who"]}, "Half of “Men” are above "),
    ("correspondence", {}, {"row": ["area"], "column": ["sat"]}, "“"),
    ("partial_correlation", {}, {"vars": ["y", "m"], "controls": ["age"]}, "Among cases alike on age, cases with a higher y tended to have a higher m"),
    ("descriptives", {}, {"vars": ["y", "m"]}, "On average, y was "),
    ("kmeans", {}, {"vars": ["y", "m", "age"]}, "The 400 cases were sorted into 3 groups, of "),
    ("discriminant", {}, {"group": ["who"], "vars": ["y", "m"]}, "Going by these measures, "),
    ("factor", {"count": "fixed", "n": 1}, {"vars": ["y", "m", "y2", "noise"]}, "m, y2 and y go together as one set, and noise does not go with them."),
    ("multiple_imputation", {}, {"vars": ["y", "gaps"], "dependent": []}, "40 gaps were filled with what each case's other answers suggest"),
    ("missing_analysis", {}, {"vars": ["y", "gaps"]}, "40 of the 400 cases (10%) lack at least one of these."),
    ("roc", {}, {"tests": ["age"], "state": ["who"]}, "Take one “Women” case and one other: age is "),
    ("power", {}, {}, "You need "),
], ids=lambda v: v if isinstance(v, str) and v.isidentifier() else "-")
def test_the_rest_open_with_words_anyone_can_read(people, proc, options, slots, starts):
    out = people.run(proc, options, **slots)
    said = out.plain()
    assert len(said) == 1 and out.result["blocks"][0].get("plain"), "the words come before the tables"
    assert not [g for g in GRUBBY if g in said[0]], said[0]
    assert said[0][-1] == "." and {proc: said[0]} == {proc: starts + said[0].removeprefix(starts)}


@pytest.fixture(scope="module")
def survey():
    r, n = np.random.default_rng(4), 400
    who, area, age = r.choice(["Men", "Women"], n), r.choice(["North", "South", "West"], n), r.integers(18, 80, n)
    t = np.round(r.exponential(np.where(who == "Men", 10, 20)), 1) + 0.1
    lean = age / 30 + (who == "Men") * 1.0 + r.logistic(size=n)
    d = pd.DataFrame({"who": who, "area": area, "age": age, "t": t, "left": (r.random(n) < 0.7).astype(int), "sat": np.digitize(lean, [1, 2, 3]) + 1, "visits": r.poisson(np.exp(0.3 + (who == "Men") * 0.6)),
                      "clinic": r.integers(1, 20, n), "y": lean * 5, "m": lean + r.normal(size=n), "noise": r.normal(size=n), "row": np.arange(n)})
    return d.assign(y2=d.m * 2 + r.normal(size=n), gaps=d.age.where(r.permutation(n) >= 40))


@pytest.fixture
def people(study, survey):
    return study(survey, known={"sat": {"measure": "ordinal"}})


def test_forecasts_and_seasons_in_words(study):
    i, r = np.arange(60), np.random.default_rng(1)
    s = study(pd.DataFrame({"month": pd.date_range("2018-01-01", periods=60, freq="MS").strftime("%b-%y"), "sales": 1000 + 5 * i + 80 * np.sin(i * np.pi / 6) + r.normal(size=60) * 10, "flat": 100 + r.normal(size=60)}))
    say = lambda proc, options=None, of="sales", **more: s.run(proc, options or {}, series=[of], **more).plain()[0]
    for proc in ("smoothing", "arima"):
        assert re.match(r"If things go on as they have, sales comes to about [\d,.]+ for Jan-23, and most likely between [\d,.]+ and [\d,.]+\. By Dec-23 it comes to about ", say(proc, time=["month"])), proc
        assert "for period 61," in say(proc)
    assert say("decomposition", time=["month"]).endswith("It is usually highest in April and lowest in October, and that pattern is strong.")
    assert "highest at the 4th of every 12 periods" in say("decomposition")
    assert "stayed about level" in say("decomposition", of="flat") and "hardly any pattern" in say("decomposition", of="flat")
    assert say("autocorrelation", of="flat") == "One value of flat says little about the next."
    assert say("autocorrelation").startswith("A high value of sales tends to be followed by another high one")
    assert say("autocorrelation", {"difference": True}, of="flat").startswith("A large rise in flat tends to be followed by a fall")


def test_matching_that_makes_things_worse_says_so(study):
    """It said that the difference "fell from 0.69 to 1.54"."""
    r = np.random.default_rng(2)
    treated = r.random(300) < 0.7                       # more treated cases than others to set them beside
    s = study(pd.DataFrame({"treated": treated.astype(int), "age": np.where(treated, 50, 40) + r.normal(size=300) * 12, "y": r.normal(size=300)}))
    out = s.run("propensity", {"caliper": 0}, treatment=["treated"], covariates=["age"], outcome=["y"])
    text = out.sentences()[0]
    first, last = map(float, re.search(r"difference (?:fell|went) from ([\d.]+) to ([\d.]+)", text).groups())
    assert ("fell" in text) == (last < first) and ("less alike" in " ".join(out.notices())) == (last > first)
    assert ("the two sets still differ" in out.plain()[0]) == (last >= 0.1)


def test_each_group_of_a_split_file_keeps_its_own_answer(study):
    s = study(data("study"), known=KNOWN, split=["region"])
    out = s.run("ttest_independent", vars=["score1"], by=["gender"])
    kinds = [("plain" if b.get("plain") else b["type"]) for b in out.result["blocks"]]
    at = [i for i, k in enumerate(kinds) if k == "heading"]
    assert len(at) == 4 and kinds.count("plain") == 4
    assert all(kinds[i + 1:i + 3] == ["plain", "sentence"] for i in at), "each heading, then what was found there"


def test_a_layered_crosstab_says_which_layer_and_question_each_answer_is_about(study):
    out = study(data("study"), known=KNOWN).run("crosstabs", rows=["region", "transport"], cols=["satisfied"], layer=["gender"])
    said = out.plain()
    assert len(said) == 4
    assert [x.split(", the share")[0] for x in said] == ["For Region (Gender = Women)", "For Region (Gender = Men)", "For transport (Gender = Women)", "For transport (Gender = Men)"]


def test_long_labels_that_differ_at_the_end_stay_apart_in_the_plain_words(study):
    stem = "How confident do you feel about speaking up on safety at work, "
    df = pd.DataFrame({"pre": [1, 2, 3, 4, 5] * 4, "post": [2, 3, 3, 5, 5] * 4})
    known = {"pre": {"label": stem + "BEFORE the workshop?"}, "post": {"label": stem + "AFTER the workshop?"}}
    for proc in ("wilcoxon", "ttest_paired"):
        said = study(df, known=known).run(proc, first=["pre"], second=["post"]).plain()[0]
        assert "Before the workshop" in said and "After the workshop" in said, proc


def test_the_words_about_chance_do_not_judge_size():
    from tally_engine.results import chance

    assert chance(0.17) == "This difference could easily be chance." and chance(0.07).startswith("This difference could be chance: with no real one, about 7 samples in 100") and chance(0.001, "link") == "This link is unlikely to be chance alone."


def test_a_difference_that_is_real_and_tiny_says_so(files):
    rng = np.random.default_rng(5)
    s = Study(files, pd.DataFrame({"sex": ["Men", "Women"] * 10_000, "score": rng.normal(50, 10, 20_000) + np.tile([0, 0.9], 10_000), "pay": rng.normal(50, 10, 20_000) + np.tile([0, 9], 10_000)}))
    small, large = (s.run("ttest_independent", vars=[v], by=["sex"]).plain()[0] for v in ("score", "pay"))
    assert "unlikely to be chance alone, but it is very small beside" in small and large.endswith("unlikely to be chance alone.")


def test_an_assistant_gets_the_finding_once(study):
    from tally_engine.assistant import summary_of

    out = study(data("study"), known=KNOWN).run("ttest_independent", vars=["score1"], by=["gender"])
    assert [b["text"] for b in summary_of(out.result)["blocks"] if b["type"] == "finding"] == out.sentences()


def test_a_dialog_warns_only_about_variables_the_analysis_reads_together(study):
    """Two questions asked of different halves are a trouble for a regression, and none for two t-tests."""
    d = data("study")
    d["name"] = "x"
    d.loc[d["id"] % 2 == 0, "score1"] = float("nan")
    d.loc[d["id"] % 2 == 1, "score2"] = float("nan")
    s = study(d, known={**KNOWN, "clinic": {"measure": "nominal"}})

    def kinds(proc, **slots):
        return [w["kind"] for w in chooser.check_spec(s.files, s.files.read_meta(s.meta["id"]), proc, slots)]

    assert kinds("ttest_independent", vars=["score1", "score2"], by=["gender"]) == []
    assert kinds("frequencies", vars=["score1", "score2"]) == []
    assert kinds("crosstabs", rows=["region"], cols=["gender", "clinic"]) == []
    assert kinds("regression_linear", dependent=["score1"], covariates=["score2"]) == ["no_overlap"]
    got = chooser.check_spec(s.files, s.meta, "correlations", {"vars": ["score1", "score2", "age"]})
    assert [w["kind"] for w in got] == ["no_overlap"] and "score1, score2, so" in got[0]["text"]
    told = {w["kind"]: w["text"] for w in chooser.check_spec(s.files, s.meta, "correlations", {"vars": ["name", "age"]})}
    assert "holds text, so the analysis will say it cannot use it" in told["type"] and "measure" not in told


def test_a_frequency_weight_is_never_said_to_be_ignored(study):
    d = data("study").assign(times=2)
    for design, expected in (({"kind": "frequency"}, []), (None, ["weight_ignored"])):
        s = study(d, known=KNOWN, weight="times", **({"design": design} if design else {}))
        assert [w["kind"] for w in chooser.check_spec(s.files, s.files.read_meta(s.meta["id"]), "mann_whitney", {"vars": ["score1"], "by": ["gender"]})] == expected


def test_a_figure_quoted_before_an_update_follows_its_table():
    from tally_engine.notes import moved_figures, same_tables

    def table(title, columns, rows):
        return {"type": "table", "title": title, "columns": [{"key": k, "label": l, "format": f} for k, l, f in columns], "rows": rows}
    paired = [("pair", "", "text"), ("mean", "Mean", "num")]
    before = {"id": "old", "blocks": [{"type": "sentence"}, table("Paired statistics", paired, [{"pair": "a", "mean": 1}]), table("Paired differences", paired, [{"pair": "a", "mean": 2}])]}
    after = {"id": "new", "blocks": [{"type": "sentence", "plain": True}, *before["blocks"]]}
    runs = {"old": (before, after)}
    assert moved_figures("It rose by {{figure:old/2/0/mean}}, {{figure:old/9/0/mean}}, {{figure:other/2/0/mean}}.", runs) == \
        "It rose by {{figure:new/3/0/mean}}, {{figure:old/9/0/mean}}, {{figure:other/2/0/mean}}."
    renamed = {"blocks": [{"type": "table", "title": "score2 by group"}]}
    assert same_tables({"blocks": [{"type": "text"}, {"type": "table", "title": "score1 by group"}]}, renamed) == {1: 0}


def test_a_quoted_figure_keeps_to_its_own_row_and_column():
    """A category with nobody in it has no row, and the ones after it move
    up: a figure must not become its neighbour's."""
    from tally_engine.notes import same_cell

    def table(answers, groups, stats=("Count", "%")):
        return {"columns": [{"key": "row", "label": "Answer", "format": "text"}, {"key": "stat", "label": "", "format": "text"}] + [{"key": f"c{j}", "label": g, "format": "auto"} for j, g in enumerate(groups)],
                "rows": [{"row": a, "stat": s} for a in answers for s in stats]}
    everyone = table(["Yes", "No", "Not sure"], ["North", "South", "East"])
    some = table(["Yes", "Not sure"], ["North", "East"])
    assert same_cell(everyone, some, 5, "c2") == (3, "c1"), "the % not sure in the East"
    assert same_cell(everyone, some, 3, "c0") is None and same_cell(everyone, some, 0, "c1") is None, "nobody there"
    assert same_cell(everyone, everyone, 4, "c1") == (4, "c1")
    assert same_cell(everyone, table(["Yes", "No", "Don't know"], ["North", "South", "East"]), 4, "c1") == (4, "c1"), "the same answer, renamed"
    # The same words under two headings, as Tables stacks its rows.
    def stacked(*sections):
        rows = []
        for name, answers in sections:
            rows += [{"row": name, "_section": True}, *({"row": a} for a in answers)]
        return {"columns": [{"key": "row", "label": "", "format": "text"}, {"key": "n", "label": "n", "format": "n"}], "rows": rows}
    assert same_cell(stacked(("Q1", ["Yes", "Total"]), ("Q2", ["Yes", "Total"])), stacked(("Q1", ["Total"]), ("Q2", ["Yes", "Total"])), 5, "n") == (4, "n")


def test_a_small_effect_is_not_written_as_none():
    from tally_engine.procedures.predict import changed, fmt_ratio
    from tally_engine.results import fmt_effect

    assert [fmt_effect(x) for x in (12.345, 0.123, -0.0034, 0.0996, 1.94e-5, 1.94e-7, 0, None)] == ["12.35", "0.12", "-0.0034", "0.100", "0.000019", "1.9e-07", "0.00", "not available"]
    assert [fmt_ratio(x) for x in (1.27, 1.04, 1.0041, 0.99966, 0.0123, 1.0)] == ["1.27", "1.04", "1.0041", "0.99966", "0.012", "1.00"]
    assert [changed(x) for x in (1.27, 1.0041, 0.99966, 0.5, 1, 12.4, 12491.67)] == ["27% higher", "0.41% higher", "0.034% lower", "50% lower", "0% higher", "12 times as high", "12,492 times as high"]


def test_a_score_that_tells_nobody_apart_has_no_dividing_line(study):
    """It named infinity as the best one."""
    s = study(pd.DataFrame({"dose": [1, 2, 3, 4] * 10, "state": ["Well"] * 20 + ["Ill"] * 20, "good": [*range(20), *range(30, 50)]}))
    out = s.run("roc", tests=["dose"], state=["state"])
    assert out.plain()[0].endswith("50 times in 100, where 50 would be no better than tossing a coin. No dividing line picks them out any better than that.")
    assert "No cut-off did better than chance." in out.sentences()[0] and "inf" not in json.dumps(out.result["blocks"]).replace("information", "")
    (cut,) = next(t for t in out.tables() if "cut-off" in t["title"].lower())["rows"]
    assert cut["cut"] is None and cut["sens"] is None and not out.charts()[0].get("points")
    both = s.run("roc", tests=["dose", "good"], state=["state"])
    assert len(both.charts()[0]["points"]) == 1


def test_clusters_that_could_as_well_be_others_come_out_the_same_every_time(study):
    """Answers in whole numbers often sort two ways that are exactly as good. Which one came out turned on the
    last figure of a sum, so running it again, or the downloaded script, could give other clusters."""
    r = np.random.default_rng(5)
    s = study(pd.DataFrame({"hour": np.tile([1, 2, 3, 4, 5], 48), "age": np.repeat(r.normal(size=16).round(2), 15)}))
    seen = {json.dumps(s.run("kmeans", vars=["hour", "age"]).tables()[1]["rows"]) for _ in range(4)}
    assert len(seen) == 1
    labels = classify.by_size(np.array([4, 4, 0, 0, 2, 2, 2]))
    assert labels.tolist() == [1, 1, 2, 2, 0, 0, 0], "the biggest first, and of two as big the one the file comes to first"
    with pytest.raises(Problem, match="only 2 different sets of values"):
        study(pd.DataFrame({"a": [1, 2] * 3000})).run("kmeans", vars=["a"])


def test_a_model_with_no_answer_says_so_and_never_that_nothing_matters(study):
    """Clusters of one case each gave a table of blanks, and "no single predictor was significant"."""
    r = np.random.default_rng(6)
    d = pd.DataFrame({"y": r.normal(size=60), "x": r.normal(size=60), "id": np.arange(60)})
    d.loc[1, "id"] = 0
    with pytest.raises(Problem, match="Only 1 of the 59 clusters of id has more than one case.*choose Unrelated"):
        study(d).run("gee", dependent=["y"], covariates=["x"], cluster=["id"])
    assert study(d).run("gee", {"structure": "independence"}, dependent=["y"], covariates=["x"], cluster=["id"]).plain()


def test_two_questions_with_no_link_at_all_have_no_map(study):
    with pytest.raises(Problem, match="nothing to do with each other"):
        study(pd.DataFrame([(a, b) for a in "xyz" for b in "pqr"] * 5, columns=["a", "b"])).run("correspondence", row=["a"], column=["b"])


@pytest.mark.parametrize("said, better", [("Of 1 cases, 1 had it", "Of 1 case, 1 had it"), ("holding 60, 1, 1 cases", None), ("21 cases", None), ("1,001 cases", None), ("0.1 cases", None)])
def test_one_case_is_a_case(said, better):
    assert just_one(said) == (better or said)


def test_two_factors_that_only_matter_together_are_not_said_to_make_no_difference(study):
    r = np.random.default_rng(7)
    a, b = r.integers(0, 2, 200), r.integers(0, 2, 200)
    s = study(pd.DataFrame({"y": np.where(a == b, 1.0, -1.0) + r.normal(size=200), "a": np.where(a, "x", "z"), "b": np.where(b, "p", "q")}))
    said = s.run("anova_factorial", dependent=["y"], factors=["a", "b"]).plain()[0]
    assert said.startswith("Taken one at a time, none of these makes a clear difference to y. a and b work together: ")


def test_the_smallest_effect_is_a_figure_and_not_rounded_down_to_a_word(study):
    from tally_engine.procedures import run

    said = run("power", {"slots": {}, "options": {"solve": "effect", "n": 26, "power": 0.8}})["blocks"][0]["text"]
    assert said == "With 26 cases in each group, the smallest effect the study would show 80 times in 100 is Cohen's d = 0.792. A smaller one would show less often."


def test_yearly_figures_have_no_months_to_be_highest_in(study):
    s = study(pd.DataFrame({"when": pd.date_range("1980-01-01", periods=40, freq="YS"), "y": 5 + np.sin(np.arange(40) * np.pi / 6) + np.random.default_rng(1).normal(size=40) / 9}))
    said = s.run("decomposition", {"period": 12}, series=["y"], time=["when"]).plain()[0]
    assert "January" not in said and "of every 12 periods" in said


def test_groups_with_the_same_share_are_said_once(study):
    s = study(pd.DataFrame({"arm": ["Drug"] * 20 + ["Placebo"] * 20, "t": [*range(1, 21), *range(1, 21)], "died": ([1] * 8 + [0] * 12) * 2}))
    assert s.run("kaplan_meier", time=["t"], event=["died"], by=["arm"]).plain()[0].startswith("In every group 40% had the event.")


def test_gaps_that_are_not_there_and_gaps_that_look_like_chance(study, survey):
    s = study(survey)
    assert s.run("missing_analysis", vars=["y", "age"]).plain() == ["Nothing is missing: all 400 cases have an answer to both of these."]
    said = s.run("missing_analysis", vars=["y", "gaps", "area"]).plain()[0]
    assert "tilt" not in said and "Among the 2 that are numbers, nothing shows that the cases with gaps differ from the rest." in said


def test_a_tree_says_whether_it_beats_a_guess(study):
    d = data("study")
    r = np.random.default_rng(2)
    d["bought"] = np.where(r.random(len(d)) < np.where(d["age"] > 50, 0.85, 0.2), "Yes", "No")
    d["spent"] = np.where(d["age"] > 50, 80, 20) + r.normal(0, 8, len(d))
    d["noise"], d["coin"] = r.normal(size=len(d)), r.choice(["Heads", "Tails"], len(d))
    s = study(d)
    say = lambda y, x: s.run("tree", dependent=[y], covariates=[x]).plain()[0]
    assert re.fullmatch(r"From these, \d\d% of cases can be put in the right group of bought, against \d\d% by always guessing “(Yes|No)”\. age tells them apart first\.", say("bought", "age"))
    assert re.fullmatch(r"These do not help to say who is in which group of coin: \d\d% of cases are put in the right one, and always guessing “(Heads|Tails)” would be right for \d\d%\.", say("coin", "noise"))
    assert re.fullmatch(r"These account for about 9\d% of the differences in spent from case to case\. age tells them apart first\.", say("spent", "age"))
    assert say("noise", "age").startswith("These say next to nothing about noise")


def test_the_clearest_link_is_never_a_handful_of_cases(study):
    d, r = data("study"), np.random.default_rng(5)
    d["team"] = np.where(d.index < 6, "Tiny", np.where(r.random(len(d)) < 0.5, "Blue", "Red"))
    d["score"] = 50 + 2 * d["age"].fillna(40) + np.where(d["team"] == "Tiny", 200, 0) + r.normal(0, 5, len(d))
    s = study(d, known={"age": {"label": "Age: at the last birthday"}})
    out = s.run("regression_linear", dependent=["score"], covariates=["age"], factors=["team"])
    assert "The clearest link is with Age: at the last birthday: each one more of it goes with score" in out.plain()[0]
    out = s.run("regression_linear", dependent=["score"], factors=["team"])
    assert "are with groups of very few cases, too few to rely on" in out.plain()[0]


def test_figures_are_written_to_the_places_that_tell_them_apart(study):
    """A mean of 0.0012 is not 0.00, and sales of 35 million have no pence."""
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"team": np.repeat(["North", "South", "West"], 40), "share": np.repeat([0.0012, 0.0024, 0.0031], 40) + rng.normal(0, 0.0004, 120)})
    df["sales"] = (df["share"] * 1e10 + rng.normal(0, 1e5, 120)).round(2)
    d = study(df)
    for proc, slots, options in (("descriptives", {"vars": ["share"]}, {}), ("means", {"vars": ["share"], "by": ["team"]}, {}), ("anova_oneway", {"vars": ["share"], "by": ["team"]}, {}),
                                 ("kruskal_wallis", {"vars": ["share"], "by": ["team"]}, {}), ("bayes_anova", {"vars": ["share"], "by": ["team"]}, {})):
        said = d.run(proc, options, **slots).plain()[0]
        assert "0.00)" not in said and "0.00," not in said and "0.00 " not in said and re.search(r"0\.00[1-4]\d", said), (proc, said)
        said = d.run(proc, options, **{**slots, "vars": ["sales"]}).plain()[0]
        assert re.search(r"\d\d,\d{3},\d{3}(?!\.)", said), (proc, said)


def test_groups_with_the_same_average_are_not_called_highest_and_lowest(study):
    d = study(pd.DataFrame({"team": np.repeat(["North", "South"], 20), "score": np.tile([4, 5, 6, 5], 10)}))
    said = d.run("means", vars=["score"], by=["team"]).plain()[0]
    assert "5.00 in every group" in said and "highest" not in said


def test_groups_of_one_case_are_not_averaged_in_words(study):
    said = study(pd.DataFrame({"shop": list("ABCD"), "sales": [5, 9, 2, 7]})).run("means", vars=["sales"], by=["shop"]).plain()[0]
    assert said == "Each group is a single case, so there is nothing to average or test. sales runs from 2 for “C” to 9 for “B”."


def test_one_figure_each_is_a_list_of_figures(study):
    out = study(pd.DataFrame({"shop": list("ABCD"), "sales": [5.0, 9.0, 2.0, 7.0]})).run("means", vars=["sales"], by=["shop"])
    table = next(b for b in out.result["blocks"] if b["type"] == "table")
    assert [c["label"] for c in table["columns"]] == ["shop", "Value"] and table["rows"][-1]["g0"] == "Their average" and table["rows"][-1]["mean"] == 5.75
    chart = next(b["chart"] for b in out.result["blocks"] if b["type"] == "chart")
    assert not chart.get("errors") and chart["decimals"] == 0 and "Mean" not in chart["title"], "no average, so no interval round one"


@pytest.mark.parametrize("unit, more", [(1, "Each one more of x goes with"), (10_000, "Each 100,000 more of x goes with"), (0.001, "Each 0.01 more of x goes with")])
def test_a_link_is_told_for_a_step_that_makes_sense(study, unit, more):
    """A pound more of income changes nothing anyone could read: 1.4e-08."""
    rng = np.random.default_rng(5)
    x = rng.normal(40, 12, 300)
    df = pd.DataFrame({"x": x * unit, "y": 0.2 * x + rng.normal(0, 1, 300)})
    df["yes"] = np.where(0.2 * x - 8 + rng.logistic(size=300) > 0, "Yes", "No")
    d = study(df)
    said = d.run("regression_linear", dependent=["y"], covariates=["x"]).plain()[0]
    assert more in said, said
    much = float(re.search(r"goes with y ([\d.]+) higher", said)[1])
    step = {1: 1, 10_000: 10, 0.001: 10}[unit]
    assert much == pytest.approx(0.2 * step, rel=0.06)
    assert more in d.run("regression_logistic", dependent=["yes"], covariates=["x"]).plain()[0]


def test_a_link_that_depends_on_another_is_told_for_the_same_step(study):
    rng = np.random.default_rng(8)
    x, w = rng.normal(40, 12, 400), rng.normal(0, 1, 400)
    s = study(pd.DataFrame({"income": x * 1000, "w": w, "y": 0.2 * x * (1 + w) + rng.normal(0, 1, 400)}))
    said = s.run("moderation", x=["income"], y=["y"], w=["w"])
    assert "each 10,000 more of income goes with y " in said.plain()[0]
    told = " ".join(said.sentences())
    assert re.search(r"interaction B = 0\.0002\d", told), told


def test_a_link_of_next_to_nothing_is_negligible(study):
    rng = np.random.default_rng(2)
    x = rng.normal(size=9000)
    said = study(pd.DataFrame({"x": x, "y": 0.06 * x + rng.normal(size=9000)})).run("correlations", vars=["x", "y"])
    assert "negligibly positively related" in " ".join(said.sentences())


def test_a_group_is_told_against_its_comparison_group_with_fixed_effects_too(study):
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"school": np.repeat(np.arange(20), 30), "sex": np.tile(["Girls", "Boys"], 300)})
    df["visits"] = rng.poisson(np.exp(1 + 0.6 * (df["sex"] == "Girls") + rng.normal(0, 0.3, 20)[df["school"]]))
    said = study(df).run("glm", {"family": "poisson"}, dependent=["visits"], factors=["sex"], fixed=["school"]).plain()[0]
    assert "“Girls”" in said and "“Boys”" in said and "each one more" not in said, said


def test_a_forecast_of_millions_has_no_pence(study):
    rng = np.random.default_rng(6)
    said = study(pd.DataFrame({"when": pd.date_range("2020-01-01", periods=60, freq="MS"), "sales": (3e7 + rng.normal(0, 2e6, 60)).round(2)})).run("smoothing", {}, series=["sales"], time=["when"])
    assert re.search(r"comes to about \d\d,\d{3},\d{3} (?:for|each time)", said.plain()[0]) and not re.search(r"\d,\d{3}\.\d", said.plain()[0] + said.sentences()[0])


def test_medians_and_odds_are_written_in_step_too(study):
    rng = np.random.default_rng(1)
    n = 200
    df = pd.DataFrame({"sex": np.tile(["Woman", "Man"], n // 2), "rate": rng.normal(0.0020, 0.0004, n), "income": rng.normal(35000, 9000, n)})
    df["later"] = df["rate"] * 1.2
    df["share"] = df["income"] / 1e7 + rng.normal(0, 0.0004, n)
    s = study(df)
    assert re.search(r"Mdn = 0\.00\d\d.*Mdn = 0\.00\d\d", s.run("mann_whitney", vars=["rate"], by=["sex"]).sentences()[0])
    assert re.search(r"Mdn = 0\.00\d\d.*Mdn = 0\.00\d\d", s.run("wilcoxon", first=["rate"], second=["later"]).sentences()[0])
    said = s.run("bayes_ttest_independent", vars=["rate"], by=["sex"]).sentences()[0]
    assert "0.00 " not in said, said
    said = s.run("bayes_regression", dependent=["share"], covariates=["income"]).sentences()[0]
    assert re.search(r"For each 1,000 more of income, share is about 0\.000\d+ higher", said), said


def test_groups_as_spread_out_as_one_another_are_not_ranked_by_it(study):
    rng = np.random.default_rng(9)
    df = pd.DataFrame({"team": np.repeat(["North", "South"], 200), "score": rng.normal(50, 10, 400)})
    df["wide"] = np.where(df["team"] == "North", df["score"] * 3, df["score"])
    s = study(df)
    assert "about as spread out in every group" in s.run("explore", vars=["score"], by=["team"]).plain()[0]
    assert "The answers of “North” are the most spread out." in s.run("explore", vars=["wide"], by=["team"]).plain()[0]


def test_a_chart_labels_its_bars_with_figures_that_differ(study):
    df = pd.DataFrame({"team": np.repeat(["North", "South"], 20), "share": np.repeat([0.0012, 0.0024], 20) + np.tile([-0.0001, 0.0001], 20)})
    df["sales"], df["score"] = df["share"] * 1e10, df["share"] * 1000
    s = study(df)
    places = {v: next(b["chart"] for b in s.run("means", vars=[v], by=["team"]).result["blocks"] if b["type"] == "chart")["decimals"] for v in ("share", "sales", "score")}
    assert places == {"share": 5, "sales": 0, "score": 2}


def test_a_column_of_small_figures_keeps_enough_places_to_tell_them_apart():
    made = results.Result("T").table("Means", [results.col("g", "Group", "text"), results.col("mean", "Mean"), results.col("sd", "SD"), results.col("b", "B"), results.col("t", "t")], [
        {"g": "North", "mean": 0.00194, "sd": 0.000348, "b": 0.002, "t": None}, {"g": "West", "mean": 0.00286, "sd": 0.0003712, "b": 1.5, "t": 0.0}]).to_dict()["blocks"][0]
    assert export.table_cells(made) == [["North", "0.00194", "0.000348", "0.00200", ""], ["West", "0.00286", "0.000371", "1.500", "0.000"]]


def test_figures_in_one_column_have_the_same_places():
    made = results.Result("T").table("Ranks", [results.col("g", "Group", "text"), results.col("rank", "Mean rank"), results.col("median", "Median"), results.col("w", "W"), results.col("b", "B")], [
        {"g": "North", "rank": 87.4838, "median": 3.0, "w": 0.4567, "b": 0.0312}, {"g": "West", "rank": 105.0, "median": 2.5, "w": 0.31, "b": 310.5}]).to_dict()["blocks"][0]
    assert export.table_cells(made) == [["North", "87.48", "3.00", "0.457", "0.031"], ["West", "105.00", "2.50", "0.310", "310.50"]]


def test_a_single_predictor_is_not_told_as_one_of_several(study):
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"hours": rng.normal(20, 5, 200), "age": rng.normal(40, 9, 200), "school": np.repeat(np.arange(10), 20)})
    df["mark"] = 2 * df["hours"] + rng.normal(0, 8, 200)
    s = study(df)
    alone = s.run("regression_linear", dependent=["mark"], covariates=["hours"]).plain()[0]
    assert alone.startswith("On its own, hours accounts for ") and "Together" not in alone and "held steady" not in alone
    two = s.run("regression_linear", dependent=["mark"], covariates=["hours", "age"]).plain()[0]
    assert two.startswith("Together, these account for ") and "each one more of it goes with mark" in two and "held steady" in two
    within = s.run("regression_linear", dependent=["mark"], covariates=["hours"], fixed=["school"]).plain()[0]
    assert within.startswith("Among cases with the same school, this accounts for ") and "held steady" in within
    assert s.run("regression_linear", dependent=["mark"], covariates=["age"]).plain()[0].endswith("The link with age is no clearer than chance would give.")


def test_a_steep_slope_on_a_small_unit_is_told(study):
    """Its odds ratio for one more unit is e to the -1,500, which a computer has as nought, and that has no logarithm."""
    rng = np.random.default_rng(12)
    x = rng.normal(0.005, 0.001, 400)
    s = study(pd.DataFrame({"dose": x, "ill": np.where(-1500 * (x - 0.005) + rng.logistic(size=400) > 0, "Yes", "No"), "n": rng.poisson(np.exp(1 - 900 * (x - 0.005)))}))
    assert re.search(r"Each 0\.0001 more of dose goes with \d+% lower odds of “Yes”", s.run("regression_logistic", dependent=["ill"], covariates=["dose"]).plain()[0])
    assert "Each 0.0001 more of dose goes with n " in s.run("glm", {"family": "poisson"}, dependent=["n"], covariates=["dose"]).plain()[0]


def test_a_very_small_figure_beside_a_small_one_is_not_nought():
    made = results.Result("T").table("Coefficients", [results.col("t", "", "text"), results.col("b", "B")], [{"t": "(Intercept)", "b": 0.002}, {"t": "income", "b": 3e-7}]).to_dict()["blocks"][0]
    assert export.table_cells(made) == [["(Intercept)", "0.00200"], ["income", "3.00e-07"]]


def test_a_series_that_never_strays_is_not_forecast_to_twelve_places():
    assert results.in_step([1e-13], [1995.0, 1996.0])(1995.0) in ("1,995", "1,995.00")
    assert results.in_step([0.0004], [0.002])(0.00194) == "0.00194"


def test_a_model_no_better_than_a_guess_says_so(study):
    rng = np.random.default_rng(21)
    x = rng.normal(size=500)
    df = pd.DataFrame({"x": x, "rare": np.where(0.3 * x - 2 + rng.logistic(size=500) > 0, "Yes", "No"), "even": np.where(3 * x + rng.logistic(size=500) > 0, "Yes", "No")})
    s = study(df)
    common = 100 * (df["rare"] == "No").mean()
    assert f"no better than the {common:.0f}% that come of always guessing “No”. " in s.run("regression_logistic", dependent=["rare"], covariates=["x"]).plain()[0]
    assert re.search(r"on the right side of “Yes” or not, against 5\d% by always guessing “(Yes|No)”\.", s.run("regression_logistic", dependent=["even"], covariates=["x"]).plain()[0])


def test_variables_that_hardly_go_together_are_not_called_sets(study):
    rng = np.random.default_rng(22)
    a, b = rng.normal(size=300), rng.normal(size=300)
    noise = lambda: rng.normal(size=300) / 2
    s = study(pd.DataFrame({"a1": a + noise(), "a2": a + noise(), "a3": a + noise(), "b1": b + noise(), "b2": b + noise(), "b3": b + noise(), "lone": rng.normal(size=300), **{f"n{i}": rng.normal(size=300) for i in range(4)}}))
    said = s.run("factor", {"count": "fixed", "n": 2}, vars=["a1", "a2", "a3", "b1", "b2", "b3"]).plain()[0]
    assert said.startswith("The 6 variables fall into 2 sets, each of things that go together: ") and "apart" not in said
    assert s.run("factor", {"count": "fixed", "n": 3}, vars=["a1", "a2", "a3", "b1", "b2", "b3", "lone"]).plain()[0].endswith(" lone stands apart.")
    assert "hardly go together" in s.run("factor", {"count": "fixed", "n": 2}, vars=["n0", "n1", "n2", "n3"]).plain()[0]


def test_every_pair_is_said_as_every_pair(study):
    rng = np.random.default_rng(23)
    x = rng.normal(size=200)
    s = study(pd.DataFrame({"a": x, "b": x + rng.normal(size=200), "c": x + rng.normal(size=200), "d": rng.normal(size=200)}))
    assert "All 3 links are larger than chance would easily give." in s.run("correlations", vars=["a", "b", "c"]).plain()[0]
    assert "There is evidence for a relationship in every pair." in s.run("bayes_correlation", vars=["a", "b", "c"]).plain()[0]


def test_filling_gaps_is_not_offered_where_there_are_none(study):
    df = pd.DataFrame({"a": np.arange(50) % 7, "b": np.arange(50) % 11 / 2})
    offered = lambda d: [x["procedure"] for x in chooser.fitting(study(d).meta, "missing", {"vars": ["a", "b"]})]
    assert offered(df) == ["missing_analysis"]
    assert offered(df.assign(b=df["b"].where(df["a"] != 3))) == ["missing_analysis", "multiple_imputation"]


def test_answers_that_come_up_alike_have_no_most_and_least(study):
    s = study(pd.DataFrame({"arm": list("ABC") * 20}))
    assert s.run("chisquare_gof", vars=["arm"]).plain()[0] == "For arm, each of the 3 answers came up equally often, 20 times."


def test_a_series_with_no_dates_counts_its_periods(study):
    """The 2,001st of 2,000 values was forecast "for 2001", as if that were a year."""
    out = study(pd.DataFrame({"y": np.random.default_rng(2).normal(50, 4, 1200)})).run("smoothing", series=["y"])
    assert " from period 1201 to " in out.plain()[0] and "The forecast for period 1212 is " in out.sentences()[0]


def test_a_small_figure_in_a_table_is_written_out_on_the_page_and_in_excel():
    for v, text in ((0.0003484, "0.000348"), (-0.003124, "-0.00312"), (0.0123, "0.012"), (0.00000234, "2.34e-06"), (0.0, "0.000"), (1.5, "1.500")):
        assert results.format_value(v) == text
    for v, text in ((0.0368, "0.04%"), (0.00461, "0.005%"), (99.963, "99.96%"), (0.0, "0.0%"), (100.0, "100.0%"), (1e-13, "0.0%"), (12.34, "12.3%")):
        assert results.format_value(v, "pct") == text
    assert results.few_pct(0.00746, 0.000368, 0.013, 0.41, 0.0) == ["0.75%", "0.037%", "1.3%", "41%", "0%"]
    made = results.Result("T").table("Coefficients", [results.col("t", "", "text"), results.col("b", "B")], [{"t": "(Intercept)", "b": 2.0}, {"t": "age", "b": 0.0003484}]).to_dict()
    book = load_workbook(io.BytesIO(export.to_xlsx([made], {"name": "x"})))
    assert next(c.number_format for ws in book for row in ws.iter_rows() for c in row if c.value == 0.0003484) == "0.000000"


def test_a_change_over_time_says_where_it_turned_and_whether_the_groups_differ(files):
    rng = np.random.default_rng(4)
    who, form = rng.normal(50, 8, 90), np.repeat(["7A", "7B"], 45)
    up = np.where(form == "7A", 1.0, 9.0)
    s = Study(files, pd.DataFrame({"form": form, "autumn": who + rng.normal(0, 2, 90), "spring": who + 12 + rng.normal(0, 2, 90), "summer": who + up + rng.normal(0, 2, 90), "again": who + 0.5 + rng.normal(0, 2, 90)}))
    said = lambda **slots: " ".join(s.run("anova_repeated", **slots).plain())
    plain = said(measures=["autumn", "summer"], between=["form"])
    assert re.search(r"went from [\d.]+ \(autumn\) to [\d.]+ \(summer\)\. This change is unlikely to be chance alone\. The change was not the same in every group of form: up (8|9)\.\d\d for “7B” and up (0|1)\.\d\d for “7A”\.$", plain), plain
    plain = said(measures=["autumn", "again"], between=["form"])
    assert plain.endswith("There is no clear sign that the change differed between the groups of form.")
    s = Study(files, pd.DataFrame({"form": form, "start": who + rng.normal(0, 2, 90), "middle": who + 10.0 * (form == "7A") + rng.normal(0, 2, 90), "finish": who + 10 + rng.normal(0, 2, 90)}))
    plain = said(measures=["start", "middle", "finish"], between=["form"])        # the groups part only in the middle
    assert "went from" in plain and plain.endswith("The change was not the same in every group of form.")
    s = Study(files, pd.DataFrame({"autumn": who + rng.normal(0, 2, 90), "spring": who + 12 + rng.normal(0, 2, 90), "again": who + 0.5 + rng.normal(0, 2, 90)}))
    plain = said(measures=["autumn", "spring", "again"])         # up and down again: the two ends say nothing of that
    assert re.search(r"over 3 occasions, the average was lowest at [\d.]+ \((autumn|again)\) and highest at [\d.]+ \(spring\)\. This difference is unlikely", plain), plain


def test_an_average_year_has_no_comma_and_a_count_keeps_its_own(files):
    rng = np.random.default_rng(2)
    s = Study(files, pd.DataFrame({"opened": rng.integers(1950, 2020, 1960), "visits": rng.integers(0, 90000, 1960), "region": rng.choice(["North", "South"], 1960)}))
    out = s.run("descriptives", vars=["opened"])
    (table,) = out.tables()
    formats = {c["label"]: c["format"] for c in table["columns"]}
    assert formats["Mean"] == formats["Minimum"] == "year" and formats["N"] == "int"
    assert results.format_value(1983.624, "year") == "1983.62" and results.format_value(1950.0, "year") == "1950"
    said = " ".join(out.plain() + s.run("ttest_independent", vars=["opened"], by=["region"]).plain())
    assert "1,960 cases" in said and re.search(r"was 198\d\.\d\d for “North”", said) and not re.search(r"1,9[78]\d\.\d", said), said
    said = " ".join(s.run("descriptives", vars=["visits"]).plain())
    assert re.search(r"\d\d,\d\d\d", said), said
    book = load_workbook(io.BytesIO(export.to_xlsx([out.result], {"name": "x"})))
    assert [(c.value, c.number_format) for ws in book for row in ws.iter_rows() for c in row if isinstance(c.value, float) and 1950 < c.value < 2020] == [(pytest.approx(table["rows"][0]["mean"]), "0.00")]


def test_a_mean_year_is_drawn_as_a_dot_and_not_as_a_bar_from_nought(files):
    rng = np.random.default_rng(2)
    s = Study(files, pd.DataFrame({"opened": rng.integers(1950, 2020, 90), "visits": rng.integers(0, 90, 90), "region": rng.choice(["North", "South", "East"], 90)}))
    (chart,) = s.run("anova_oneway", vars=["opened"], by=["region"]).charts()
    assert chart["kind"] == "dots" and 1950 <= chart["years"][0] < chart["years"][1] <= 2019 and chart["description"].startswith("A chart of dots of") and [r["label"] for r in chart["rows"]] == ["East", "North", "South"]
    (chart,) = s.run("anova_oneway", vars=["visits"], by=["region"]).charts()
    assert chart["kind"] == "bar" and "years" not in chart


def test_a_chart_of_mean_years_claims_no_interval_nobody_worked_out(files):
    rng = np.random.default_rng(3)
    d = pd.DataFrame({"opened": rng.integers(1950, 1990, 91).astype(float), "region": ["Alone", *np.resize(["North", "South", "East"], 90)]})
    d.loc[d["region"] == "North", "opened"] += 30
    d.loc[[5, 9], "opened"] = 9999                                          # no answer, and no year either
    s = Study(files, d, known={"opened": {"missing": [9999]}})
    chosen = {"show": ["opened"], "along": ["region"]}
    (plain,) = s.run("chart", {"figure": "mean"}, **chosen).charts()
    assert plain["kind"] == "dots" and plain["years"][1] < 2020 and {r["lo"] for r in plain["rows"]} == {None}
    (held,) = s.run("chart", {"figure": "mean", "ci": True}, **chosen).charts()
    assert {r["label"]: r["lo"] is None for r in held["rows"]} == {"Alone": True, "North": False, "South": False, "East": False}
    (anova,) = s.run("anova_oneway", vars=["opened"], by=["region"]).charts()
    assert {r["label"]: r.get("letters") for r in anova["rows"] if r["label"] != "Alone"} == {"North": "a", "South": "b", "East": "b"} and "share a letter" in anova["letters_note"]


def test_averages_all_but_alike_are_told_as_alike(study):
    said = study(pd.DataFrame({"score": [1, 2, 3, 4, 5, 6] * 20 + [1, 2, 3, 4, 5, 7] * 20, "who": ["Men"] * 120 + ["Women"] * 120})).run("explore", vars=["score"], by=["who"])
    assert said.plain()[0].startswith("On average, score was much the same in every group, from 3.50 (“Men”) to 3.67 (“Women”)")


def test_the_same_shares_have_no_largest_gap(study):
    made = study(pd.DataFrame({"stage": ["early", "late"] * 20, "xray": ["yes", "yes", "no", "no"] * 10})).run("bayes_crosstab", rows=["xray"], cols=["stage"])
    text = " ".join(b["text"] for b in made.result["blocks"] if b["type"] == "sentence")
    assert "Every answer has the same share in each group" in text and "largest gap" not in text


def test_a_gap_in_pay_is_told_as_a_percentage(files):
    """13% less is how a pay gap is talked about; of a rating it would mean nothing, and by chance it is none."""
    n = 60
    rng = np.random.default_rng(2)
    f = pd.DataFrame({"sex": ["Women", "Men"] * n, "Pay (£)": np.where(np.arange(2 * n) % 2, 34_000, 30_000) + rng.normal(0, 2_000, 2 * n).round(), "Score": np.where(np.arange(2 * n) % 2, 7, 5) + rng.normal(0, 1, 2 * n).round(1),
                      "Bonus": rng.normal(900, 90, 2 * n).round()})
    s = Study(files, f)
    names = [v["name"] for v in s.meta["variables"]]
    pay, score, bonus = (s.run("ttest_independent", vars=[x], by=["sex"]).plain()[0] for x in names[1:])
    assert re.search(r", which is 10% less for “Women”\. This difference is unlikely", pay) and "%" not in score and "%" not in bonus


def test_a_register_counts_those_who_came(files):
    """✗ comes after ✓ in a computer's order, so the share who were not there was what was told."""
    f = pd.DataFrame({m: ["✓"] * a + ["✗"] * (40 - a) for m, a in (("Sept", 36), ("Oct", 28), ("Nov", 15))})
    said = Study(files, f).run("cochran_q", measures=["Sept", "Oct", "Nov"])
    assert "highest for Sept (90% “✓”) and lowest for Nov" in said.plain()[0]


@pytest.mark.parametrize("value, said", [(3.5, "3.5"), (0, "0"), (-12.25, "-12.25"), (2015, "2015"), (18677500.0, "18,677,500"), (123456.5, "123,456.5"), (1e-05, "1e-05")])
def test_a_figure_somebody_named_is_written_as_they_would(value, said):
    assert as_named(value) == said


def test_a_level_forecast_is_told_once(files):
    """The same three figures for January and for April are said for both."""
    import numpy as np
    import pandas as pd

    from tally_engine.procedures import run

    made = np.random.default_rng(3).normal(2500, 400, 12).round(2)
    df = pd.DataFrame({"month": pd.date_range("2025-01-01", periods=12, freq="MS"), "raised": made})
    meta = files.adopt("t", df.copy(), {}, {"kind": "upload"}, dates=True)
    out = run("smoothing", {"slots": {"series": ["raised"], "time": ["month"]}, "options": {}}, files, meta)
    said = next(b["text"] for b in out["blocks"] if b.get("plain"))
    assert "each time from Jan 2026 to " in said and said.count("between") == 1, said


def test_a_figure_in_a_sentence_has_its_unit_beside_it(files):
    from tally_engine.results import as_said, one_more

    assert [as_said("Takings (£)")[0], as_said("Takings (£)")[1](-28.481)] == ["Takings", "-£28.48"]
    assert as_said("Weight (kg)")[1](72.3) == "72.30\u00a0kg" and as_said("Max temp (°C)")[1](12.3) == "12.30°C"
    assert as_said("Score (out of 5)")[0] == "Score (out of 5)" and as_said("What do you earn? (£)")[0] == "What do you earn? (£)"
    assert as_said("Pages (pp)")[1](319.56) == "319.56\u00a0pp" and one_more("Height (inches)")[2] == "each inch more" and one_more("Pages (pp)")[2] == "each page more"
    assert as_said("% sold")[1](68.03) == "68.03%" and as_said("%Fe?")[1](2.0) == "2.00"
    rng = np.random.default_rng(8)
    warm = rng.normal(15, 5, 200)
    df = pd.DataFrame({"Takings (£)": (500 + 10 * warm + rng.normal(0, 20, 200)).round(2), "Max temp (°C)": warm.round(1), "Weather": np.where(warm > 15, "Sunny", "Rain")})
    s = Study(files, df)
    takings, temp = (v["name"] for v in s.meta["variables"][:2])
    by = s.run("ttest_independent", vars=[takings], by=["Weather"])
    assert re.search(r"On average, Takings was £\d{3}\.\d\d for “Rain” and £\d{3}\.\d\d for “Sunny”", by.plain()[0])
    assert "Takings (£)" in by.result["blocks"][0].get("title", "") + str(by.result["blocks"]), "the tables keep the label"
    assert s.run("correlations", vars=[temp, takings]).plain()[0].startswith("Cases with a higher Max temp tended to have a higher Takings: ")
    assert re.search(r"Each 1°C more of Max temp goes with Takings £(9|10)\.\d\d higher", s.run("regression_linear", dependent=[takings], covariates=[temp]).plain()[0])
    assert re.search(r"On average, Max temp was 1\d\.\d\d°C", s.run("descriptives", vars=[temp]).plain()[0])
