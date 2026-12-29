"""Change between waves (procedures/change.py). The weighted figures are held
to R's survey package (tests/reference/make_design_reference.R), the rest to
scipy and to Newcombe's own worked example."""

import numpy as np
import pandas as pd
import pytest
from conftest import data
from scipy import stats
from test_compare import KNOWN, close
from test_design import DESIGN, R
from test_grid import AGREE, agreed, chart

from tally_engine import chooser, ratings
from tally_engine.datasets import Problem
from tally_engine.models import holm
from tally_engine.procedures.change import share_moved

ITEMS = ["q1", "q2", "q3", "q4"]
WAVES = {"wave": {"measure": "ordinal", "values": {"1": "2024", "2": "2025", "3": "2026"}}}


def said(out):
    return " ".join(b["text"] for b in out.result["blocks"] if b["type"] in ("sentence", "notice"))


def surveyed(n=900, **more):
    r = np.random.default_rng(5)
    wave = np.repeat([1.0, 2, 3], n // 3)
    return pd.DataFrame({"wave": wave, "sat": np.clip(np.round(r.normal(2.4 + 0.4 * wave, 1)), 1, 5), "use": r.integers(1, 3, n).astype(float), "why": r.integers(1, 4, n).astype(float),
                         "age": np.round(r.normal(45, 15, n)), **more})


FOLLOWED = {**WAVES, "sat": {"measure": "ordinal", "values": AGREE}, "use": {"measure": "nominal", "values": {"1": "No", "2": "Yes"}}, "why": {"measure": "nominal", "values": {"1": "Cost", "2": "Time", "3": "Other"}},
            "age": {"measure": "scale"}}


def test_each_kind_of_question_is_followed_as_it_should_be(study):
    d = surveyed()
    out = study(d, known=FOLLOWED).run("wave_change", {}, vars=["sat", "use", "why", "age"], by=["wave"])
    shares, means = out.table("Shares in each wave"), out.table("Means in each wave")
    assert [(r["question"], r.get("answer")) for r in shares["rows"][:-1]] == [("sat", "Agree or Strongly agree"), ("use", "Yes"), ("why", "Cost"), ("why", "Time"), ("why", "Other")]
    assert shares["title"] == "Shares in each wave, and the change since 2025" and [c["label"] for c in shares["columns"][2:5]] == ["2024", "2025", "2026"]
    a, b = d.sat[d.wave == 2] >= 4, d.sat[d.wave == 3] >= 4
    row, age = shares["rows"][0], means["rows"][0]
    close(row["g1"], 100 * a.mean()); close(row["change"], 100 * (b.mean() - a.mean()))
    ps = [stats.chi2_contingency(pd.crosstab(d[q][d.wave > 1] >= c if q == "sat" else d[q][d.wave > 1] == c, d.wave[d.wave > 1]), correction=False)[1] for q, c in (("sat", 4), ("use", 2), ("why", 1), ("why", 2), ("why", 3))]
    welch = stats.ttest_ind(d.age[d.wave == 3], d.age[d.wave == 2], equal_var=False)
    for r, p in zip([*shares["rows"][:-1], age], holm([*ps, welch.pvalue])):
        close(r["p"], p)
    close(age["lo"], welch.confidence_interval().low); close(age["hi"], welch.confidence_interval().high)
    assert row["moved"] == "Up" and age["moved"] == "No clear change"
    assert "“sat” (Agree or Strongly agree) went up" in said(out) and "sat" in chart(out, "dots")["headline"]
    assert [len(s["values"]) for s in chart(out, "line")["series"]] == [3] * 5


@pytest.mark.parametrize("labels, high", [
    (["Cost", "Time", "Other", "Rather not say"], None), (["18 to 34", "35 to 54", "55 to 74", "75 or over"], None),
    (["Never", "Sometimes", "Often", "Always"], "Often or Always"), (["Very poor", "Poor", "Good", "Very good"], "Good or Very good"), (["Not at all", "", "", "Completely"], "3 or Completely"),
])
def test_only_a_rating_has_high_answers(study, labels, high):
    """Any question with a few labelled codes opens as ordinal, a choice too."""
    d = pd.DataFrame({"wave": np.repeat([1.0, 2], 200), "q": np.tile([1.0, 2, 3, 4], 100)})
    q = {"q": {"measure": "ordinal", "values": {str(i + 1): x for i, x in enumerate(labels) if x}}}
    rows = study(d, known={**WAVES, **q}).run("wave_change", {}, vars=["q"], by=["wave"]).table("Shares")["rows"][:-1]
    assert [r["answer"] for r in rows] == ([high] if high else labels)


SAID = ["Very dissatisfied", "Dissatisfied", "Neither satisfied nor dissatisfied", "Satisfied", "Very satisfied"]


def words_and_numbers(study, words, codes, labels, weight=None, **o):
    """A rating in words, and the same one numbered with "Don't know" marked as missing."""
    wave, wt = np.repeat([1.0, 2.0], len(words) // 2), np.tile([0.5, 1.5], len(words) // 2)
    first = study(pd.DataFrame({"wave": wave, "q": words, "wt": wt}), known=WAVES, weight=weight).run("wave_change", o, vars=["q"], by=["wave"])
    known = {**WAVES, "q": {"measure": "ordinal", "values": {str(i + 1): w for i, w in enumerate(labels)}, "missing": [9]}}
    return first, study(pd.DataFrame({"wave": wave, "q": codes, "wt": wt}), known=known, weight=weight).run("wave_change", o, vars=["q"], by=["wave"])


@pytest.mark.parametrize("weight", [None, "wt"])
def test_a_rating_in_words_is_followed_as_its_numbers_are(study, weight):
    codes = np.random.default_rng(3).choice([1.0, 2, 3, 4, 5, 9], 400, p=[.1, .15, .2, .3, .15, .1])
    first, second = words_and_numbers(study, [dict(enumerate(SAID, 1)).get(c, "Don't know") for c in codes], codes, SAID, weight)
    a, b = first.table("Shares")["rows"], second.table("Shares")["rows"]
    assert a == b and len(a) == 2 and a[0]["answer"] == "Satisfied or Very satisfied"
    assert "Counted as no answer: q (“Don't know”)" in said(first) and "no answer" not in said(second)


def test_a_rating_in_words_can_have_every_answer_and_has_no_mean(study):
    codes = np.random.default_rng(3).choice([1.0, 2, 3, 4, 5], 400)
    words = [SAID[int(c) - 1] for c in codes]
    first, second = words_and_numbers(study, words, codes, SAID, follow="each")
    assert [r["answer"] for r in first.table("Shares")["rows"][:-1]] == SAID and first.table("Shares")["rows"] == second.table("Shares")["rows"]
    first, _ = words_and_numbers(study, words, codes, SAID, follow="mean")
    assert len(first.table("Shares")["rows"]) == 2 and "no mean" in said(first)


def test_the_middle_of_a_scale_is_no_high_answer(study):
    """Nobody was very satisfied: the high half of four is still not half of the five."""
    codes = np.tile([1.0, 2, 3, 4], 100)
    first, second = words_and_numbers(study, [SAID[int(c) - 1] for c in codes], codes, SAID[:4])
    for out in (first, second):
        assert [r["answer"] for r in out.table("Shares")["rows"][:-1]] == ["Satisfied"]
    known = {"b": {"label": "Ease"}}
    d = pd.DataFrame({"wave": np.repeat([1.0, 2.0], 200), "a": [SAID[int(c) - 1].lower() for c in codes], "b": np.tile(SAID, 80), "c": np.tile(["Yes", "No", "Maybe", "Leeds"], 100)})
    rows = study(d, known={**WAVES, **known}).run("wave_change", {}, vars=["a", "b", "c"], by=["wave"]).table("Shares")["rows"][:-1]
    assert [r["answer"] for r in rows[:2]] == ["satisfied or Very satisfied", "Satisfied or Very satisfied"] and len(rows) == 6


def test_newcombes_example(study):
    """56 of 70 against 48 of 80: 0.2000, 0.0524 to 0.3339 (Newcombe 1998, method 10)."""
    d = pd.DataFrame({"wave": [1.0] * 80 + [2.0] * 70, "use": [2.0] * 48 + [1.0] * 32 + [2.0] * 56 + [1.0] * 14})
    row = study(d, known=FOLLOWED).run("wave_change", {}, vars=["use"], by=["wave"]).table("Shares")["rows"][0]
    assert [round(row[k], 2) for k in ("change", "lo", "hi")] == [20.0, 5.24, 33.39]


@pytest.mark.parametrize("since", ["previous", "first"])
@pytest.mark.parametrize("name, design", [("change_weighted", {}), ("change_design", {"design": DESIGN})])
def test_a_weighted_change_matches_r(study, name, design, since):
    s = study(data("study"), known=agreed(), weight="wt", **design)
    for follow, kind, unit in (("share", "Shares", 100), ("mean", "Means", 1)):
        rows = s.run("wave_change", {"since": since, "follow": follow}, vars=ITEMS, by=["worry"]).table(kind)["rows"]
        ref = [r["share" if follow == "share" else "mean"] for r in R[name]]
        for row, r in zip(rows, ref):
            for g, v in enumerate(r["each"]):
                close(row[f"g{g}"], unit * v)
            for mine, theirs in (("change", "d"), ("lo", "lo"), ("hi", "hi")):
                close(row[mine], unit * r[since][theirs])
        for row, p in zip(rows, holm([r[since]["p"] for r in ref])):
            close(row["p"], p)


def test_weighted_shares_since_the_first_wave_match_r(study):
    rows = study(data("study"), known=KNOWN, weight="wt").run("wave_change", {"since": "first", "follow": "share"}, vars=ITEMS, by=["worry"]).table("Shares")["rows"]
    for row, r in zip(rows, R["change_weighted"]):
        close(row["change"], 100 * r["share"]["first"]["d"]); close(row["lo"], 100 * r["share"]["first"]["lo"])


def test_a_question_some_waves_did_not_ask(study):
    """It is compared with the last wave that did, and one the last wave
    dropped is left out, and both are said."""
    d = surveyed()
    d.loc[d.wave == 2, "use"] = np.nan
    d.loc[d.wave == 3, "why"] = np.nan
    out = study(d, known=FOLLOWED).run("wave_change", {}, vars=["sat", "use", "why"], by=["wave"])
    use = out.table("Shares")["rows"][1]
    assert use["g1"] is None
    close(use["change"], use["g2"] - use["g0"])
    assert "Not asked in 2025, so the change is from the last wave that did: use (2024)" in said(out)
    assert "Not asked in both 2026 and an earlier wave, so left out: why" in said(out)


def test_nothing_changed_is_not_said_to_be_no_change(study):
    d = surveyed()
    d["sat"] = np.tile([1.0, 2, 3, 4, 5], 180)
    out = study(d, known=FOLLOWED).run("wave_change", {}, vars=["sat"], by=["wave"])
    assert "did not clearly move since 2025" in said(out) and "how large a change could have been missed" in said(out)
    assert chart(out, "dots")["headline"] == "No clear change since 2025"


@pytest.mark.parametrize("weight", [None, "wt"])
def test_answers_that_never_vary_have_no_test(study, weight):
    d = surveyed(sat=4.0, age=30.0, wt=np.tile([0.5, 1, 1.5], 300))
    out = study(d, known=FOLLOWED, weight=weight).run("wave_change", {}, vars=["sat", "age"], by=["wave"])
    assert "No change since 2025 could be tested" in said(out) and all(r["p"] is None and r["moved"] == "" for r in out.table("Shares")["rows"][:-1])


def test_what_is_not_a_wave_is_refused(study):
    s = study(surveyed(), known=FOLLOWED)
    with pytest.raises(Problem):
        s.run("wave_change", {}, vars=["sat"], by=["age"])
    with pytest.raises(Problem, match="besides the waves"):
        s.run("wave_change", {}, vars=["wave"], by=["wave"])


def test_waves_in_words_are_never_put_in_the_order_of_the_alphabet(study):
    d = surveyed()
    known = {k: v for k, v in FOLLOWED.items() if k != "wave"}
    for words in (["Spring 2025", "Autumn 2025", "Spring 2026"], ["Before the launch", "During the launch", "After the launch"], ["Jan-25", "Apr-25", "Dec-25"]):
        out = study(d.assign(wave=d.wave.map(dict(zip((1.0, 2.0, 3.0), words)))), known=known).run("wave_change", {}, vars=["sat"], by=["wave"])
        assert [c["label"] for c in out.table("Shares")["columns"][2:5]] == words
    s = study(d.assign(wave=d.wave.map({1.0: "Launch", 2.0: "Autumn", 3.0: "Refresh"})), known=known)
    with pytest.raises(Problem, match="nothing in them says which wave came first"):
        s.run("wave_change", {}, vars=["sat"], by=["wave"])
    s = study(d.assign(wave=d.wave.map({1.0: "Wave 2", 2.0: "Wave 9", 3.0: "Wave 10"})), known=known)
    assert [c["label"] for c in s.run("wave_change", {}, vars=["sat"], by=["wave"]).table("Shares")["columns"][2:5]] == ["Wave 2", "Wave 9", "Wave 10"]


def test_one_question_with_too_many_answers_does_not_stop_the_rest(study):
    d = surveyed(ten=np.tile([*range(11), 99.0], 75))
    out = study(d, known={**FOLLOWED, "ten": {"measure": "ordinal", "values": {**{str(i): str(i) for i in range(11)}, "99": "Don't know"}}}).run("wave_change", {}, vars=["ten", "sat"], by=["wave"])
    rows = out.table("Shares")["rows"]
    assert len([r for r in rows if r["question"] == "ten"]) == 12 and [r for r in rows if r["question"] == "sat"]
    assert "mark it as missing and run this again" in said(out)


def test_a_thin_wave_is_said(study):
    d = surveyed()
    assert "fewer than 30 cases (“2026”)" in said(study(d[(d.wave < 3) | (d.index > 880)], known=FOLLOWED).run("wave_change", {}, vars=["sat"], by=["wave"]))


def test_basic_offers_it_for_waves_only(study):
    s = study(surveyed(years=np.arange(900.0) % 40), known=FOLLOWED)
    first = chooser.suggest(s.meta, "describe", {"vars": ["sat", "use"], "by": ["wave"]})[0]
    assert first["procedure"] == "wave_change" and first["slots"] == {"vars": ["sat", "use"], "by": ["wave"]}
    assert "wave_change" in [x["procedure"] for x in chooser.suggest(s.meta, "groups", {"outcome": ["sat"], "groups": ["wave"], "allow": []})]
    assert "wave_change" not in [x["procedure"] for x in chooser.suggest(s.meta, "describe", {"vars": ["sat"], "by": ["use"]})]


def test_a_wave_where_everyone_gave_one_answer_is_doubted(study):
    d = surveyed()
    d.loc[d.wave == 2, "use"] = 1.0                 # not asked in 2025, and filled in as No
    out = study(d, known=FOLLOWED).run("wave_change", {}, vars=["use", "sat"], by=["wave"])
    assert "Every case gave the same answer: use in 2025 (“No”)." in said(out) and "not asked in that wave" in said(out)
    since_first = study(d, known=FOLLOWED).run("wave_change", {"since": "first"}, vars=["use"], by=["wave"])
    assert "same answer" not in said(since_first), "2025 has no part in this change"
    assert out.table("Shares in each wave")["rows"][-1]["question"] == "Cases with an answer"


def test_a_change_of_spelling_is_not_a_change(study):
    """Female in one wave and female in the next is no rise from nought (#386)."""
    d = surveyed()
    r = np.random.default_rng(3)
    d["sex"] = np.where(r.random(len(d)) < 0.5, "Female", "Male")
    clean = study(d, known=FOLLOWED).run("wave_change", {}, vars=["sex", "use"], by=["wave"])
    d["sex"] = d.sex.where((d.wave != 3) | (d.sex != "Female"), "female ")
    d.loc[0, "sex"] = "refused"
    d.loc[1, "sex"] = "Refused"
    known = {**FOLLOWED, "sex": {"missing": ["refused", "Refused"]}}
    out = study(d, known=known).run("wave_change", {}, vars=["sex", "use"], by=["wave"])
    rows, was = (x.table("Shares in each wave")["rows"][:-1] for x in (out, clean))
    assert [r["answer"] for r in rows] == [r["answer"] for r in was] and all(rows[0][k] == was[0][k] for k in ("g1", "g2", "change", "p"))
    assert "counted as one here: sex (“female ” as “Female”)" in said(out) and "spelt" not in said(clean)
    assert "df['sex'].replace({'female ': 'Female'})" in out.result["code"]


def test_since_which_quarter(files):
    """“No clear change since 3” left out three of what."""
    import pandas as pd
    from conftest import Study

    f = pd.DataFrame({"Quarter": [1, 2, 3, 4] * 20, "Score": np.random.default_rng(1).normal(50, 9, 80).round(1)})
    out = Study(files, f, known={"Quarter": {"measure": "ordinal"}}).run("wave_change", vars=["Score"], by=["Quarter"])
    assert "since quarter 3" in out.sentences()[0]


# -- the same people twice

def twice(n=120, seed=4):
    r = np.random.default_rng(seed)
    q = r.integers(1, 6, n).astype(float)
    return pd.DataFrame({"q_before": q, "q_after": np.clip(q + r.integers(-1, 3, n), 1, 5), "use_before": r.integers(1, 3, n).astype(float), "use_after": r.integers(1, 3, n).astype(float),
                         "h_before": (h := r.normal(5, 2, n)), "h_after": h + r.normal(0.3, 1, n)})


RATED = {n: {"measure": "ordinal", "values": AGREE} for n in ("q_before", "q_after")} | {n: {"measure": "nominal", "values": {"1": "No", "2": "Yes"}} for n in ("use_before", "use_after")}
FIRST, SECOND = ["q_before", "use_before", "h_before"], ["q_after", "use_after", "h_after"]


def test_the_same_people_twice(study):
    d = twice()
    d.loc[:3, "q_after"] = np.nan
    out = study(d, known=RATED).run("paired_change", {}, first=FIRST, second=SECOND)
    shares, means = out.table("Shares at the two times"), out.table("Means at the two times")
    assert [c["label"] for c in means["columns"][:3]] == ["Question", "Before", "After"] and [r["question"] for r in means["rows"]] == ["q", "h"] and [r["answer"] for r in shares["rows"]] == ["Yes"]
    whole = d.dropna()
    use = d.use_after - d.use_before
    up, down = int((use > 0).sum()), int((use < 0).sum())
    paired = [stats.ttest_rel(x[b], x[a]) for x, a, b in ((whole, "q_before", "q_after"), (d, "h_before", "h_after"))]
    mcnemar = stats.chi2.sf((abs(up - down) - 1) ** 2 / (up + down), 1) if up + down >= 25 else stats.binomtest(up, up + down).pvalue
    for row, p in zip([*shares["rows"], *means["rows"]], holm([mcnemar, *(t.pvalue for t in paired)])):
        close(row["p"], p)
    for row, t in zip(means["rows"], paired):
        close(row["lo"], t.confidence_interval().low); close(row["hi"], t.confidence_interval().high)
    row, moved = means["rows"][0], whole.q_after - whole.q_before
    assert [row[k] for k in ("up", "same", "down", "n")] == [(moved > 0).sum(), (moved == 0).sum(), (moved < 0).sum(), 116]
    close(shares["rows"][0]["change"], 100 * use.mean())


def test_bonett_and_prices_interval():
    """1 up and 7 down of 21 (their formula by hand)."""
    lo, hi, p = share_moved(1, 7, 21)
    a, b = 2 / 23, 8 / 23
    half = stats.norm.ppf(0.975) * ((a + b - (a - b) ** 2) / 23) ** 0.5
    close(lo, a - b - half); close(hi, a - b + half); close(p, stats.binomtest(1, 8).pvalue)
    assert np.isnan(share_moved(0, 0, 21)[2]) and share_moved(0, 0, 21)[1] > 0


def test_questions_are_paired_by_what_they_are_called(study):
    """The boxes were filled in another order, and the later time first."""
    s = study(twice(), known=RATED)
    right = s.run("paired_change", {}, first=FIRST, second=SECOND).table("Means")["rows"]
    assert s.run("paired_change", {}, first=FIRST, second=SECOND[::-1]).table("Means")["rows"] == right
    back = s.run("paired_change", {}, first=SECOND, second=FIRST).table("Means")
    assert [c["label"] for c in back["columns"][1:3]] == ["After", "Before"] and back["rows"][0]["change"] == -right[0]["change"], "the times are as the person chose them"


@pytest.mark.parametrize("follow", ["mean", "share", "each"])
def test_words_give_what_their_numbers_give(study, follow):
    d = twice()
    words = d.assign(**{n: d[n].map({float(c): w for c, w in AGREE.items()}) for n in ("q_before", "q_after")})
    words.loc[5, "q_after"] = "Don't know"
    d.loc[5, "q_after"] = np.nan
    if follow == "each":
        words, d = words.drop(index=5), d.drop(index=5)
    a, b = (study(x, known={k: v for k, v in RATED.items() if x is d or k[0] != "q"}).run("paired_change", {"follow": follow}, first=FIRST[:1], second=SECOND[:1]) for x in (words, d))
    kind = "Means" if follow == "mean" else "Shares"
    assert a.table(kind)["rows"] == b.table(kind)["rows"]
    assert ("counted by their place, from 1 (“Strongly disagree”) to 5 (“Strongly agree”)" in said(a)) == (follow == "mean") and ("Counted as no answer" in said(a)) == (follow != "each")


def test_what_cannot_be_compared_is_said(study):
    d = twice(20)
    s = study(d.assign(words="Yes", gone=np.nan), known={**RATED, "q_after": {"measure": "ordinal", "values": {k: AGREE[str(6 - int(k))] for k in AGREE}}})
    with pytest.raises(Problem, match="do not share the same answers"):
        s.run("paired_change", {}, first=["q_before"], second=["q_after"])
    with pytest.raises(Problem, match="Choose the same questions for both"):
        s.run("paired_change", {}, first=FIRST, second=SECOND[:1])
    with pytest.raises(Problem, match="under both times"):
        s.run("paired_change", {}, first=["h_before"], second=["h_before"])
    with pytest.raises(Problem, match="cannot be compared"):
        s.run("paired_change", {}, first=["h_before"], second=["words"])
    out = s.run("paired_change", {}, first=["h_before"], second=["h_after"])
    assert "Only 20 people answered both times" in said(out)


def test_the_guide_offers_it_for_several_questions_asked_twice(files):
    from tally_engine import chooser as guide
    meta = files.adopt("twice", twice(), RATED, {"kind": "upload"})
    ask = lambda names, **more: guide.suggest_tried(files, meta, "repeated", {"measures": names, **more})
    got = ask(FIRST + SECOND)
    assert [g["procedure"] for g in got] == ["paired_change"] and got[0]["slots"] == {"first": FIRST, "second": SECOND}
    assert ask([FIRST[2], SECOND[2]])[0]["procedure"] == "ttest_paired"


@pytest.mark.parametrize("words, stems, times", [
    (["Sure? (before)", "Hours (before)", "Sure? (after)", "Hours (after)"], ["Sure?", "Hours"], ["Before", "After"]), (["post_mood", "post_sleep", "pre_mood", "pre_sleep"], ["mood", "sleep"], ["Pre", "Post"]),
    (["mood", "mood_after", "sleep_after", "sleep"], ["mood", "sleep"], ["", "After"]), (["T1 mood", "T2 mood", "T1 sleep", "T2 sleep"], ["mood", "sleep"], ["T1", "T2"]),
    (["mood_2026", "mood_2025", "sleep_2026", "sleep_2025"], ["mood", "sleep"], ["2025", "2026"]), (["Mood baseline", "Mood follow-up", "Sleep baseline", "Sleep follow-up"], ["Mood", "Sleep"], ["Baseline", "Follow-up"]),
    (["Before the talk, how sure were you?", "After the talk, how sure are you?"], ["How sure are you?"], ["Before the talk", "After the talk"]),
    (["q1", "q2", "q3", "q4"], None, None), (["Height men", "Height women", "Weight men", "Weight women"], None, None), (["mood_t1", "mood_t2", "mood_t3", "sleep_t1", "sleep_t2", "sleep_t3"], None, None),
])
def test_questions_asked_twice(words, stems, times):
    found = ratings.asked_twice(words)
    assert (found and (found[1], found[2])) == (stems and (stems, times))


def test_one_number_twice_is_the_paired_t_test(study):
    row = study(data("study"), known=KNOWN).run("paired_change", {"follow": "mean"}, first=["score1"], second=["score2"]).table("Means")["rows"][0]
    same = study(data("study"), known=KNOWN).run("ttest_paired", {}, first=["score2"], second=["score1"]).table("Paired differences")["rows"][0]
    close(row["change"], same["mean"]); close(row["p"], same["p"]); close(row["lo"], same["ci_lo"]); close(row["hi"], same["ci_hi"])


def test_the_guide_warns_of_each_question_and_not_of_all_as_one(files):
    from tally_engine import chooser as guide
    meta = files.adopt("twice", twice(), RATED, {"kind": "upload"})
    assert guide.cautions(files, meta, "repeated", {"measures": FIRST + SECOND}) == []


def by_group():
    r = np.random.default_rng(8)
    d = twice()
    d["had"] = np.where(np.arange(len(d)) % 2, 1.0, 2.0)
    d["school"] = [["Ash", "Beech", "Cedar"][i] for i in r.integers(0, 3, len(d))]
    d.loc[d.had == 1, "h_after"] += 3
    return d


HAD = {**RATED, "had": {"measure": "nominal", "label": "What they had", "values": {"1": "The course", "2": "Waiting list"}}}


def test_the_change_is_compared_between_two_groups(study):
    d = by_group()
    out = study(d, known=HAD).run("paired_change", {}, first=FIRST, second=SECOND, by=["had"])
    means, shares, each = out.table("How much each group's mean"), out.table("How much each group's share"), out.table("Means at the two times")
    assert [c["label"] for c in means["columns"][1:4]] == ["The course", "Waiting list", "Difference"]
    moved = {n: d[f"{n}_after"] - d[f"{n}_before"] for n in ("use", "q", "h")}
    tests = {n: stats.ttest_ind(m[d.had == 1], m[d.had == 2], equal_var=False) for n, m in moved.items()}
    for row, n, unit in ((shares["rows"][0], "use", 100), (means["rows"][0], "q", 1), (means["rows"][1], "h", 1)):
        close(row["g0"], unit * moved[n][d.had == 1].mean()); close(row["diff"], unit * (moved[n][d.had == 1].mean() - moved[n][d.had == 2].mean()))
        ci = tests[n].confidence_interval()
        close(row["lo"], unit * ci.low); close(row["hi"], unit * ci.high)
    for row, p in zip([shares["rows"][0], *means["rows"]], holm([tests[n].pvalue for n in ("use", "q", "h")])):
        close(row["p"], p)
    assert means["rows"][1]["differs"] == "Yes" and means["rows"][0]["differs"] == "Not clearly"
    row, m = each["rows"][2], moved["h"][d.had == 1]
    assert row["group"] == "The course" and [row[k] for k in ("up", "same", "down", "n")] == [(m > 0).sum(), (m == 0).sum(), (m < 0).sum(), len(m)]
    text = " ".join(b["text"] for b in out.result["blocks"] if b.get("text"))
    assert "unless people were put in one or another by chance" in text and "in “The course”" in text


def test_the_change_is_compared_between_several_groups(study):
    d = by_group()
    out = study(d, known=HAD).run("paired_change", {}, first=["h_before"], second=["h_after"], by=["school"]).table("How much each group's mean")
    assert [c["label"] for c in out["columns"]] == ["Question", "Ash", "Beech", "Cedar", "p", "Differs"]
    from statsmodels.stats.oneway import anova_oneway
    m = d.h_after - d.h_before
    close(out["rows"][0]["p"], anova_oneway([m[d.school == s].to_numpy() for s in ("Ash", "Beech", "Cedar")], use_var="unequal", welch_correction=True).pvalue)


def test_groups_that_cannot_be_compared_are_said(study):
    d = by_group().assign(all=1.0, many=np.arange(len(twice())) % 9 + 1.0)
    d["one"] = np.where(np.arange(len(d)) == 0, 2.0, 1.0)
    s = study(d, known=HAD)
    go = lambda by: s.run("paired_change", {}, first=["h_before"], second=["h_after"], by=[by])
    with pytest.raises(Problem, match="only one group"):
        go("all")
    with pytest.raises(Problem, match="compares up to 8"):
        go("many")
    with pytest.raises(Problem, match="as well as the groups"):
        go("h_after")
    row = go("one").table("How much each group's mean")["rows"][0]
    assert row["p"] is None or np.isnan(row["p"])


def test_the_guide_compares_the_change_between_groups(files):
    from tally_engine import chooser as guide
    meta = files.adopt("twice", by_group(), HAD, {"kind": "upload"})
    got = guide.suggest_tried(files, meta, "repeated", {"measures": FIRST + SECOND, "groups": ["had"]})
    assert got[0]["procedure"] == "paired_change" and got[0]["slots"]["by"] == ["had"] and "between the groups of What they had" in got[0]["why"]


def three_times():
    r, d = np.random.default_rng(12), by_group()
    for n, by in (("use", 0), ("q", 0), ("h", 2)):
        d[f"{n}_later"] = (d[f"{n}_before"] + by + (r.integers(-1, 2, len(d)) if n != "use" else 0)).clip(*((1, 5) if n == "q" else (None, None)))
    d.loc[:39, "h_later"] = np.nan
    return d


LATER = ["use_later", "q_later", "h_later"]


def test_a_third_time_is_held_against_the_first(study):
    d = three_times()
    s = study(d, known=HAD | {f"{n}_later": RATED[f"{n}_after"] for n in ("q", "use")})
    out = s.run("paired_change", {}, first=FIRST, second=SECOND, later=LATER)
    means = out.table("Means at each time")
    assert [c["label"] for c in means["columns"][:4]] == ["Question", "Time", "Before", "Then"]
    assert [(r["question"], r["when"], r["n"]) for r in means["rows"]] == [("q", "After", len(d)), ("q", "Later", len(d)), ("h", "After", len(d)), ("h", "Later", len(d) - 40)]
    lasted = s.run("paired_change", {}, first=["h_before"], second=["h_after"], later=["h_later"], by=[])
    assert "For the same people, “h” went up by more than chance would easily give, both from Before to After and from Before to Later." in " ".join(b["text"] for b in lasted.result["blocks"] if b.get("text"))
    alone = s.run("paired_change", {}, first=["h_before"], second=["h_later"]).table("Means")["rows"][0]
    row = means["rows"][3]
    for k in ("one", "two", "change", "lo", "hi"):
        close(row[k], alone[k])
    assert row["p"] > alone["p"] and "from Before to After" in " ".join(b["text"] for b in out.result["blocks"] if b.get("text")), "corrected for all six"
    halves = s.run("paired_change", {}, first=FIRST, second=SECOND, later=LATER, by=["had"]).table("How much each group's mean")["rows"]
    assert [r["question"] for r in halves] == ["q: After", "q: Later", "h: After", "h: Later"]
    with pytest.raises(Problem, match="the same questions for every time"):
        s.run("paired_change", {}, first=FIRST, second=SECOND, later=LATER[:2])
    with pytest.raises(Problem, match="under more than one time"):
        s.run("paired_change", {}, first=FIRST, second=SECOND, later=[*LATER[:2], "h_after"])


def test_times_that_are_not_named_go_in_the_order_given(study):
    d = three_times().rename(columns={"h_before": "a", "h_after": "b", "h_later": "c"})
    out = study(d).run("paired_change", {}, first=["a"], second=["b"], later=["c"]).table("Means at each time")
    assert [c["label"] for c in out["columns"][:4]] == ["Question", "Time", "First time", "Then"] and [r["when"] for r in out["rows"]] == ["Second time", "Third time"]
