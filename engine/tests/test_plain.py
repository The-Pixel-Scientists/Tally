"""Basic's plain words before the statistics (#275) and Wilcoxon's labels (#277)."""

import json

import pandas as pd
from conftest import data

from tally_engine import chooser, export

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
    assert "BEFORE the workshop?" in named and "AFTER the workshop?" in named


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
        assert "BEFORE" in said and "AFTER" in said, proc


def test_the_words_about_chance_do_not_judge_size():
    from tally_engine.results import chance

    assert chance(0.07) == "This difference could easily be chance." and chance(0.001, "link") == "This link is unlikely to be chance alone."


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
    assert [changed(x) for x in (1.27, 1.0041, 0.99966, 0.5, 1)] == ["27% higher", "0.41% higher", "0.034% lower", "50% lower", "0% higher"]
