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
    assert out.plain()[0].startswith("From before to after, 30 of the 40 cases went up, 5 went down and 5 stayed the same.")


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
    assert got["wilcoxon"]["options"].get("slope") is True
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
    assert said["chisquare_gof"][0].startswith("“North” came up most often (29%) and “West” least (20%), where an even split would give each 25%.")
    assert said["regression_linear"][0].startswith("Together, these account for 7% of the differences in score1. The clearest link is with Region: score1 was 5.12 higher for “West” than for “North”")
    assert "odds of “1”" in said["regression_logistic"][0]
    assert said["reliability"][0].startswith("The 3 items ")
