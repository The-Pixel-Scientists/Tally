"""Net score (procedures/net.py): the high answers less the low ones. Every
figure is held to R (tests/reference/make_net_reference.R)."""

import json

import numpy as np
import pandas as pd
import pytest
from conftest import HERE, Study, data
from test_compare import KNOWN, close
from test_design import DESIGN
from test_grid import AGREE, agreed, chart

from tally_engine import chooser
from tally_engine.datasets import Problem
from tally_engine.models import holm
from tally_engine.ratings import ends_in_words

R = json.loads((HERE / "reference" / "net_reference.json").read_text())
ITEMS = ["q1", "q2", "q3", "q4"]
TEN = {"rec": {"label": "Would recommend", "measure": "ordinal", "values": {"0": "Not at all likely", "10": "Extremely likely"}}}


def ten(**more) -> pd.DataFrame:
    return pd.DataFrame({"rec": [10] * 30 + [9] * 20 + [8] * 15 + [7] * 5 + [6] * 10 + [3] * 12 + [0] * 8, "site": [1, 2] * 50, **more})


def matches_r(out, r):
    scores, groups, tests = out.table("Net scores"), out.table("Net scores by"), out.table("Do the groups differ")
    at = iter(groups["rows"])
    for row, tested, q in zip(scores["rows"], tests["rows"], r, strict=True):
        for key in ("net", "lo", "hi"):
            close(row[key], q[key])
        close(row["net"], row["good"] - row["bad"]); close(row["good"] + row["between"] + row["bad"], 100)
        for g in q["groups"]:
            line = next(at)
            for key in ("net", "lo", "hi"):
                close(line[key], g[key])
        for key in ("F", "df2", "p"):
            close(tested[key], q[key])
    for tested, p in zip(tests["rows"], holm([q["p"] for q in r])):
        close(tested["p_all"], p)


def test_scores_intervals_and_the_groups_match_r(study):
    out = study(data("study"), known=agreed()).run("net_score", vars=ITEMS, by=["region"])
    matches_r(out, R["plain"])
    assert "less the % answering “Strongly disagree or Disagree”" in json.dumps(out.table("Net scores"), ensure_ascii=False)
    ends = study(data("study"), known=agreed()).run("net_score", {"count": "one"}, vars=["q1"]).table("Net scores")["rows"][0]
    for key in ("net", "lo", "hi"):
        close(ends[key], R["ends"][key])


def test_a_weight_and_a_sample_design_match_r(study):
    s = study(data("study"), known=KNOWN, weight="wt")
    matches_r(s.run("net_score", {"count": "middle"}, vars=ITEMS, by=["worry"]), R["weighted"])
    matches_r(study(data("study"), known=KNOWN, weight="wt", design=DESIGN).run("net_score", vars=ITEMS, by=["gender"]), R["design"])


def test_a_question_from_nought_to_ten_is_a_net_promoter_score(study):
    out = study(ten(), known=TEN).run("net_score", vars=["rec"])
    row = out.table("Net scores")["rows"][0]
    assert (row["good"], row["between"], row["bad"], row["n"]) == (50, 20, 30, 100) and row["net"] == pytest.approx(20)
    assert "a net score of +20.0" in json.dumps(out.result)
    assert [round(v) for v in chart(out, "bar")["series"][0]["values"]] == [50, 20, 30]
    assert "“9 or 10 (Extremely likely)” and 30.0% “0 (Not at all likely) to 6”" in json.dumps(out.result, ensure_ascii=False)
    level = study(ten(), known=TEN).run("net_score", vars=["rec"], by=["site"])
    assert "was the same in every group" in json.dumps(level.result)
    middle = study(ten(), known=TEN).run("net_score", {"count": "middle"}, vars=["rec"]).table("Net scores")["rows"][0]
    assert (middle["good"], middle["bad"]) == (80, 20), "6 to 10 less 0 to 4"


def test_from_one_to_ten_warns_and_from_one_to_five_is_refused(study):
    d = ten().assign(rec=lambda f: f.rec.clip(lower=1))
    known = {"rec": {"label": "Would recommend", "measure": "ordinal"}}
    assert any("not a Net Promoter Score" in n for n in study(d, known=known).run("net_score", {"count": "promoters"}, vars=["rec"]).notices())
    with pytest.raises(Problem, match="from 0 to 10"):
        study(data("study"), known=agreed()).run("net_score", {"count": "promoters"}, vars=["q1"])


def test_the_other_way_round_turns_every_figure(study):
    s = study(data("study"), known=agreed())
    up, down = (s.run("net_score", {"best": best}, vars=ITEMS).table("Net scores")["rows"] for best in ("high", "low"))
    for a, b in zip(up, down):
        close(a["net"], -b["net"]); close(a["lo"], -b["hi"]); assert (a["good"], a["bad"]) == (b["bad"], b["good"])


def test_a_dont_know_counts_as_between_when_everyone_asked_is_the_base(study):
    d = data("study"); d["q1"] = d.q1.fillna(8)
    known = agreed(values={**AGREE, "8": "Don't know"}, missing=[8])
    answered, asked = (study(d, known=known, **({"base": b} if b else {})).run("net_score", vars=["q1"]).table("Net scores")["rows"][0] for b in (None, "asked"))
    assert answered["n"] == (d.q1 != 8).sum() and asked["n"] == len(d)
    close(asked["good"], 100 * (d.q1.isin([4, 5])).mean()); close(asked["bad"], 100 * (d.q1 <= 2).mean())


def test_an_answer_nobody_gave_keeps_its_place(study):
    d = pd.DataFrame({"q": [3] * 5 + [4] * 5 + [5] * 10})
    row = study(d, known={"q": {"measure": "ordinal", "values": AGREE}}).run("net_score", vars=["q"]).table("Net scores")["rows"][0]
    assert (row["good"], row["between"], row["bad"]) == (75, 25, 0)


def test_a_filter_or_a_group_does_not_shorten_the_scale(study):
    d = ten(mood=[1, 2, 3, 4, 5] * 20)
    bare = {"rec": {"measure": "ordinal"}, "mood": {"measure": "ordinal"}}
    row = lambda q, **how: study(d, known=bare, **how).run("net_score", vars=[q])
    d["here"] = ((d.rec > 0) & (d.mood > 1)).astype(int)
    part = d[d.here == 1]
    rec, mood = row("rec", filter={"expr": "here = 1"}), row("mood", filter={"expr": "here = 1"})
    close(rec.table("Net scores")["rows"][0]["net"], 100 * ((part.rec >= 9).mean() - (part.rec <= 6).mean()))
    close(mood.table("Net scores")["rows"][0]["net"], 100 * ((part.mood >= 4).mean() - (part.mood <= 2).mean()))
    assert any("no label at one or both ends" in n for n in mood.notices()) and not any("no label" in n for n in rec.notices())
    split = study(d, known=bare, split=["here"]).run("net_score", vars=["rec"])
    assert json.dumps(split.result, ensure_ascii=False).count("less the % answering “0 to 6”") == 2, "every group is counted alike"


@pytest.mark.parametrize("words, ends", [
    ("How likely are you to recommend us? (0-10)", (0, 10)), ("From 1 to 7, how easy was it?", (1, 7)), ("Rate it on a scale of 0 to 10", (0, 10)), ("Pain, 0\u201310 scale", (0, 10)),
    ("Children aged 0 to 10", None), ("Score (10-1)", None), ("Pages (3-9)", None), ("", None)])
def test_a_question_that_names_its_own_scale(words, ends):
    assert ends_in_words(words) == ends


def test_a_scale_in_the_questions_own_words_counts_though_nobody_gave_its_lowest(study):
    d = pd.DataFrame({"rec": [10, 9, 9, 6, 6, 5, 8, 7, 1, 2] * 4})
    s = study(d, known={"rec": {"label": "How likely are you to recommend us? (0-10)", "measure": "scale"}})
    out = s.run("net_score", vars=["rec"])
    row = out.table("Net scores")["rows"][0]
    assert (round(row["good"]), round(row["bad"])) == (30, 50) and not any("no label" in n for n in out.notices())
    assert "net_score" in [x["procedure"] for x in chooser.suggest(s.meta, "describe", {"vars": ["rec"], "by": []})]


def test_what_a_filter_on_the_question_leaves_out_is_not_on_the_scale(study):
    d = pd.DataFrame({"q": [1, 2, 3, 4, 5, 8] * 5})
    out = study(d, known={"q": {"measure": "ordinal"}}, filter={"expr": "q < 6"}).run("net_score", vars=["q"])
    row = out.table("Net scores")["rows"][0]
    assert (row["good"], row["bad"]) == (40, 40)


def test_a_handful_of_people_is_no_headline(study):
    d = pd.DataFrame({"q": [5, 5, 5, 5, 3] + [5, 5, 4, 1] * 20 + [1, 1, 2, 5] * 20, "g": [1] * 5 + [2] * 80 + [3] * 80})
    out = study(d, known={"q": {"measure": "ordinal", "values": AGREE}, "g": {"measure": "nominal", "values": {"1": "Islands", "2": "North", "3": "South"}}}).run("net_score", vars=["q"], by=["g"])
    plain = next(b["text"] for b in out.result["blocks"] if b.get("plain"))
    assert plain.startswith("Of the groups with at least 30 cases, the net score of “q” was highest among “North”")
    assert "Islands" in json.dumps(out.table("Net scores by"))


def test_groups_nobody_can_test_are_named_and_not_tested(study):
    d = pd.DataFrame({"q": [5] * 10 + [1, 5, 3, 4] * 3, "g": [1] * 10 + [2] * 12})
    known = {"q": {"label": "The staff", "measure": "ordinal", "values": AGREE}}
    out = study(d, known=known).run("net_score", vars=["q"], by=["g"])
    assert not [t for t in out.tables() if t["title"].startswith("Do the groups")] and any("no test for “The staff”" in n for n in out.notices())
    one = study(d.assign(g=1), known=known).run("net_score", vars=["q"], by=["g"])
    assert any("only one group" in n for n in one.notices())
    everyone = study(d.assign(q=5), known=known).run("net_score", vars=["q"]).table("Net scores")["rows"][0]
    assert everyone["net"] == 100 and everyone["lo"] == everyone["hi"] == 100


def test_somebody_in_no_group_still_counts_overall(study):
    d = ten().assign(site=lambda f: f.site.where(f.index < 60))
    out = study(d, known=TEN).run("net_score", vars=["rec"], by=["site"])
    assert out.table("Net scores")["rows"][0]["n"] == 100 and sum(r["n"] for r in out.table("Net scores by")["rows"]) == 60


def test_what_cannot_be_counted_is_refused_or_left_out(study):
    d = data("study")
    with pytest.raises(Problem):
        study(d, known=agreed()).run("net_score", vars=["transport"])
    with pytest.raises(Problem, match="into bands first"):
        study(d, known=agreed()).run("net_score", vars=["age"])
    same = pd.DataFrame({"q": [3.0] * 8, "r": [1.0, 2, 3, 4] * 2, "none": [np.nan] * 8})
    out = study(same, known={k: {"measure": "scale"} for k in same}).run("net_score", vars=["q", "r", "none"])
    assert len(out.table("Net scores")["rows"]) == 1 and len([n for n in out.notices() if "left out" in n]) == 2


def test_chosen_for_a_question_from_nought_to_ten(study):
    meta = study(ten(), known=TEN).meta
    assert "net_score" in [s["procedure"] for s in chooser.suggest(meta, "describe", {"vars": ["rec"], "by": []})]


def test_ten_numbers_with_no_nought_may_still_be_from_nought_to_ten(study):
    """Issue 417: a small survey often has nobody who said 0. It is offered with what it assumes, after what is sure to fit."""
    def offered(answers, **about):
        s = study(pd.DataFrame({"rec": np.resize(np.array(answers, dtype=float), 60)}), known={"rec": about})
        return [(x["options"].get("count"), x["why"]) for x in chooser.suggest(s.meta, "describe", {"vars": ["rec"], "by": []}) if x["procedure"] == "net_score"]

    count, why = offered([1, 3, 5, 6, 7, 8, 9, 10], measure="ordinal")[0]
    assert count == "promoters" and "assumes the scale began at 0" in why
    assert offered([2, 5, 6, 7, 8, 9], measure="scale")
    assert offered([0, 3, 5, 6, 7, 8, 9, 10], measure="ordinal")[0][0] is None          # nothing to assume
    for answers, about in (([1, 3, 5, 6, 7, 8, 9, 10], {"measure": "ordinal", "values": {"1": "Not at all", "10": "Very"}}), ([1, 3, 5, 6, 7, 8, 9, 10], {"measure": "ordinal", "label": "From 1 to 10, how likely?"}),
                           ([1, 2, 3, 4, 5], {"measure": "ordinal"}), ([1.5, 3, 5, 6, 7, 9], {"measure": "scale"}), ([1, 3, 5, 7, 10, 40], {"measure": "scale"}), ([1, 5, 6, 8, 9], {"measure": "nominal"})):
        assert offered(answers, **about) == [], (answers, about)


def test_a_recommend_question_nobody_gave_nought_to_is_counted_alike(study):
    """Ends taken from the answers would make it 7 to 10 less 2 to 5: another score altogether, by one person's answer."""
    d = pd.DataFrame({"rec": np.resize([2.0, 5, 6, 7, 8, 9, 9, 10, 10, 10], 60)})
    for label, good in (("How likely are you to recommend us to a friend?", 50), ("How was the food?", 70)):
        out = study(d, known={"rec": {"label": label}}).run("net_score", vars=["rec"])
        assert out.table("Net scores")["rows"][0]["good"] == pytest.approx(good)
    assert study(d, known={"rec": {"label": "How likely are you to recommend us to a friend, from 1 to 10?"}}).run("net_score", vars=["rec"]).table("Net scores")["rows"][0]["good"] > 50


def test_one_net_score_is_said_in_everyday_words(files):
    s = Study(files, pd.DataFrame({"q": [10.0] * 20 + [9.0] * 10 + [8.0] * 10 + [7.0] * 10 + [float(i % 7) for i in range(50)]}))
    assert s.run("net_score", vars=["q"]).plain() == ["30% answered “9 or 10” to “q”, and 50% “0 to 6”. The one less the other is a net score of -20.0, on a scale from -100 to 100."]
