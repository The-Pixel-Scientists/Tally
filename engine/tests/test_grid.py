"""Question grid (procedures/grid.py): rating questions with the same
answers in one table. The weighted figures are held to R's survey package
(tests/reference/make_design_reference.R), the rest to pandas and scipy."""

import numpy as np
import pandas as pd
import pytest
from conftest import data
from scipy import stats
from test_compare import KNOWN, close
from test_design import DESIGN, R

from tally_engine import chooser
from tally_engine.datasets import Problem
from tally_engine.models import holm

ITEMS = ["q1", "q2", "q3", "q4"]
AGREE = {"1": "Strongly disagree", "2": "Disagree", "3": "Neither", "4": "Agree", "5": "Strongly agree"}


def chart(out, kind):
    return next(b["chart"] for b in out.result["blocks"] if b["type"] == "chart" and b["chart"]["kind"] == kind)


def agreed(**more):
    return {**KNOWN, **{q: {"label": f"Statement {q[1]}", "measure": "ordinal", "values": AGREE, **more} for q in ITEMS}}


def test_every_question_has_its_line_and_the_groups_theirs(study):
    d = data("study")
    out = study(d, known=agreed()).run("question_grid", {"compare": "both"}, vars=ITEMS, by=["region"])
    grid = out.table("How each question")
    heads = {c["key"]: c["label"] for c in grid["columns"]}
    assert [heads[f"a{j}"] for j in range(5)] == list(AGREE.values()) and heads["high"] == "High: Agree or Strongly agree" and heads["low"] == "Low: Strongly disagree or Disagree"
    for row, q in zip(grid["rows"], ITEMS):
        x = d[q].dropna()
        assert row["question"] == f"Statement {q[1]}" and row["n"] == len(x)
        for j in range(5):
            close(row[f"a{j}"], 100 * (x == j + 1).mean())
        close(row["high"], 100 * (x >= 4).mean()); close(row["low"], 100 * (x <= 2).mean())
        close(row["mean"], x.mean()); close(row["sd"], x.std())
    shares, means = out.table("High answers"), out.table("Mean answer")
    ps, pm = [], []
    for row, line, q in zip(shares["rows"], means["rows"], ITEMS):
        both = d[[q, "region"]].dropna()
        for g, (_, part) in enumerate(both.groupby("region")):
            close(row[f"g{g}"], 100 * (part[q] >= 4).mean()); close(line[f"g{g}"], part[q].mean())
        close(row["total"], 100 * (both[q] >= 4).mean())
        ps.append(stats.chi2_contingency(pd.crosstab(both[q] >= 4, both.region), correction=False)[1])
        pm.append(stats.f_oneway(*[p[q] for _, p in both.groupby("region")])[1])
    for row, line, a, b in zip(shares["rows"], means["rows"], holm(ps), holm(pm)):
        close(row["p"], a); close(line["p"], b)
    assert [shares["rows"][-1][f"g{g}"] for g in range(4)] == d.region.value_counts().sort_index().tolist()
    assert chart(out, "bar")["headline"] == "No clear difference between the groups of Region", "as its tests say"


def test_a_weighted_grid_matches_r(study):
    s = study(data("study"), known=KNOWN, weight="wt")
    matches_r(s.run("question_grid", {"ci": True, "compare": "both"}, vars=ITEMS, by=["worry"]), R["grid_weighted"])


def test_a_grid_with_strata_and_clusters_matches_r(study):
    s = study(data("study"), known=KNOWN, weight="wt", design=DESIGN)
    matches_r(s.run("question_grid", {"ci": True, "compare": "both"}, vars=ITEMS, by=["gender"]), R["grid_design"])


def matches_r(out, r):
    shares, means = out.table("High answers"), out.table("Mean answer")
    for i, each in enumerate(r["each"]):
        row = out.table("How each question")["rows"][i]
        for j, share in enumerate(each["shares"]):
            close(row[f"a{j}"], 100 * share)
        close(row["high"], 100 * each["high"]); close(row["lo"], 100 * each["lo"]); close(row["hi"], 100 * each["hi"])
        for g, (share, mean) in enumerate(zip(each["groups"], each["means"])):
            close(shares["rows"][i][f"g{g}"], 100 * share); close(means["rows"][i][f"g{g}"], mean)
        close(shares["rows"][i]["p"], r["holm"][i]); close(means["rows"][i]["p"], r["holm_mean"][i])


def test_an_answer_nobody_gave_keeps_its_place_and_the_middle_stays_put(study):
    d = data("study")
    d = d[(d.q1 != 3) & (d.q2 != 5)]
    grid = study(d, known=agreed()).run("question_grid", vars=["q1", "q2"])
    rows = grid.table("How each question")["rows"]
    assert rows[0]["a2"] == 0 and rows[1]["a4"] == 0
    close(rows[0]["high"], 100 * (d.q1 >= 4).mean())
    drawn = chart(grid, "diverging")
    assert drawn["neutral"] == 2 and drawn["categories"][2] == "Neither" and not grid.notices()
    # The same chart under Frequencies, which used to take the middle of the answers it happened to see.
    alone = chart(study(d, known=agreed()).run("frequencies", {"chart": "scale"}, vars=["q1"]), "diverging")
    assert alone["neutral"] == 2 and len(alone["categories"]) == 5 and alone["items"][0]["values"][2] == 0
    # Without labels, a gap inside is filled, and an end that nobody gave is asked about.
    bare = study(d, known=KNOWN).run("question_grid", vars=["q1", "q2"])
    assert len(chart(bare, "diverging")["categories"]) == 5 and any("Nobody answered 5 to q2" in n for n in bare.notices())


def test_marked_answers_stay_out_of_the_order_when_everyone_asked_is_the_base(study):
    d = data("study")
    d.loc[d.index[:60], "q1"] = 8
    st = study(d, known=agreed(values={**AGREE, "8": "Don't know"}, missing=[8]), base="asked")
    out = st.run("question_grid", vars=["q1", "q2"])
    grid = out.table("How each question")
    heads = [c["label"] for c in grid["columns"]]
    assert heads[6] == "Don't know" and heads[8] == "High: Agree or Strongly agree"
    row, x = grid["rows"][0], d.q1.dropna()
    close(row["m0"], 100 * (x == 8).mean()); close(row["high"], 100 * x.isin([4, 5]).mean()); close(row["mean"], x[x != 8].mean())
    assert row["n"] == len(x) and grid["rows"][1]["m0"] == 0
    assert chart(out, "diverging")["categories"][-1] == "Strongly agree"
    scale = chart(st.run("frequencies", {"chart": "scale"}, vars=["q1", "q2"]), "diverging")
    assert scale["categories"] == list(AGREE.values()), "“Don't know” is no answer at the top of the scale"
    without = study(d, known=agreed(values={**AGREE, "8": "Don't know"}, missing=[8])).run("question_grid", vars=["q1"]).table("How each question")["rows"][0]
    close(without["high"], 100 * x[x != 8].isin([4, 5]).mean())


def test_a_scale_labelled_only_at_its_ends_keeps_every_point_between(study):
    d = pd.DataFrame({"rate": [7, 8, 8, 9, 10, 10] * 20, "g": [1, 2] * 60})
    ends = {"rate": {"label": "Recommend us", "measure": "ordinal", "values": {"0": "Not at all", "10": "Certainly"}}}
    drawn = chart(study(d, known=ends).run("question_grid", vars=["rate"]), "diverging")
    assert drawn["neutral"] == 5 and drawn["categories"] == ["Not at all", *map(str, range(1, 10)), "Certainly"]
    close(sum(drawn["items"][0]["values"][6:]), 100.0)
    assert chart(study(d, known=ends).run("frequencies", {"chart": "scale"}, vars=["rate"]), "diverging")["neutral"] == 5


def test_a_code_missing_in_one_question_and_an_answer_in_another(study):
    """5 is “Refused” to q1 and “Strongly agree” to q2: with everyone asked as the base it is in q1's base and never a high answer there."""
    d = data("study")
    known = {**agreed(), "q1": {"label": "Statement 1", "measure": "ordinal", "values": {**{k: v for k, v in AGREE.items() if k != "5"}, "5": "Refused"}, "missing": [5]}}
    out = study(d, known=known, base="asked").run("question_grid", {"compare": "both"}, vars=["q1", "q2"], by=["gender"])
    grid, shares, means = out.table("How each question")["rows"], out.table("High answers")["rows"], out.table("Mean answer")["rows"]
    close(grid[0]["high"], 100 * (d.q1 == 4).mean()); close(shares[0]["total"], grid[0]["high"]); close(shares[1]["total"], grid[1]["high"])
    close(means[0]["total"], d.q1[d.q1 != 5].mean())


def test_cases_are_counted_as_the_file_counts_them(study):
    d = data("study").iloc[:80].copy()
    d["times"], d["blank"] = 10, np.where(np.arange(80) < 50, np.nan, d.q1)
    known = {**agreed(), "blank": {"measure": "ordinal", "values": AGREE}}
    out = study(d, known=known, weight="times", design={"kind": "frequency"}).run("question_grid", vars=["q1", "q2"], by=["gender"])
    n = d.gender.value_counts().sort_index() * 10
    last = out.table("High answers")["rows"][-1]
    assert [last["g0"], last["g1"], last["total"]] == [n[1], n[2], 800] and not any("fewer than 30" in x for x in out.notices())
    # Skipped by 50: the chart rests on the 30 who answered, not on the file.
    assert chart(study(d, known=known).run("question_grid", vars=["blank"]), "diverging")["footer"]["n"] == 30


def test_what_is_added_up(study):
    d = data("study")
    d["ten"] = np.arange(len(d)) % 10 + 1
    st = study(d, known={**agreed(), "ten": {"measure": "ordinal"}, "satisfied": {"measure": "nominal", "values": {"0": "No", "1": "Yes"}}})
    for nets, top in (("middle", 5), ("one", 1), ("two", 2), ("three", 3)):
        close(st.run("question_grid", {"nets": nets}, vars=["ten"]).tables()[0]["rows"][0]["high"], 10.0 * top)
    few = st.run("question_grid", {"nets": "three"}, vars=["q1"])
    close(few.tables()[0]["rows"][0]["high"], 100 * (d.q1 >= 4).mean())
    assert any("count an answer twice" in n for n in few.notices())
    yes = st.run("question_grid", vars=["satisfied"], by=["gender"])
    assert "High" not in " ".join(c["label"] for c in yes.tables()[0]["columns"]) and yes.tables()[1]["title"] == "High answers (“Yes”) by Gender"
    ordered = st.run("question_grid", {"order": "high"}, vars=ITEMS).tables()[0]["rows"]
    assert [r["high"] for r in ordered] == sorted((r["high"] for r in ordered), reverse=True)


def test_a_difference_is_claimed_only_where_the_test_finds_one(study):
    d = data("study")
    d["q1"] = np.where(d.gender == 1, np.clip(d.q1 + 2, 1, 5), d.q1)
    out = study(d, known=agreed()).run("question_grid", vars=ITEMS, by=["gender"])
    assert chart(out, "bar")["headline"] == "Differences by Gender on 1 of 4 questions"
    said = next(b["text"] for b in out.result["blocks"] if b["type"] == "sentence" and "differed" in b["text"])
    assert "for 1 of the 4 questions tested. The widest gap was for “Statement 1”: " in said and "among “Women” against" in said
    many = study(d, known=agreed()).run("question_grid", vars=ITEMS, by=["visits"]) if d.visits.nunique() <= 12 else None
    assert many is None or chart(many, "heat")["rows"][0] == "Statement 1", "more groups than bars can carry"


def test_questions_that_are_not_a_set_are_refused_in_words(study):
    d = data("study")
    turned = {**agreed(), "q2": {"measure": "ordinal", "values": {"1": "Strongly agree", "5": "Strongly disagree"}}}
    with pytest.raises(Problem, match="do not share the same answers: 1 is “Strongly disagree” in Statement 1 and “Strongly agree” in q2.*reverse it first"):
        study(d, known=turned).run("question_grid", vars=["q1", "q2"])
    with pytest.raises(Problem, match="up to 11 answers"):
        study(d, known=agreed()).run("question_grid", vars=["q1", "age"])
    with pytest.raises(Problem, match="holds words"):
        study(d, known=agreed()).run("question_grid", vars=["q1", "transport"])
    d["same"] = 1
    with pytest.raises(Problem, match="same answer"):
        study(d, known=KNOWN).run("question_grid", vars=["same"])
    one = study(d, known=agreed(), filter={"expr": "gender = 1"}).run("question_grid", vars=["q1"], by=["gender"])
    assert any("nothing to compare" in n for n in one.notices())


def test_the_guide_offers_a_grid_for_questions_asked_as_a_set(study):
    from tally_engine import chooser
    meta = study(data("study"), known=agreed()).meta
    first = chooser.suggest(meta, "describe", {"vars": ITEMS})[0]
    assert first["procedure"] == "question_grid" and first["slots"]["vars"] == ITEMS
    assert chooser.suggest(meta, "describe", {"vars": ["q1", "q2"]})[0]["procedure"] == "frequencies"
    assert chooser.suggest(meta, "describe", {"vars": [*ITEMS, "region"]})[0]["procedure"] == "frequencies"
    assert [s["procedure"] for s in chooser.suggest(meta, "scale", {"items": ITEMS})][:2] == ["reliability", "question_grid"]


def test_choices_with_no_order_have_their_shares_and_nothing_high_or_low(study):
    rng = np.random.default_rng(8)
    days = ["Mon", "Tue", "Wed"]
    df = pd.DataFrame({d: rng.choice(["Early", "Late", "Night", "Off"], 200, p=p) for d, p in zip(days, ([.4, .2, .1, .3], [.4, .3, .1, .2], [.1, .2, .1, .6]))})
    df.loc[:9, "Tue"] = None
    df["wt"], df["ward"] = rng.uniform(0.5, 2, 200), rng.choice(["A", "B"], 200)
    s = study(df)
    out = s.run("question_grid", vars=days, by=["ward"])
    table = out.tables()[0]
    heads = {c["label"]: c["key"] for c in table["columns"]}
    assert not any(h.startswith(("Low", "High", "Mean")) for h in heads)
    for d, row in zip(days, table["rows"]):
        assert row["n"] == df[d].notna().sum() and all(row[heads[a]] == pytest.approx(100 * (df[d] == a).sum() / df[d].notna().sum()) for a in ("Early", "Late", "Night", "Off"))
    said = str(out.result["blocks"])
    assert "“Off” for Wed" in said and "Crosstabs" in said
    heavy = study(df, weight="wt", design={"kind": "survey", "strata": None, "cluster": None}).run("question_grid", vars=days).tables()[0]
    assert heavy["rows"][0][heads["Off"]] == pytest.approx(100 * df.wt[df.Mon == "Off"].sum() / df.wt.sum())
    assert chooser.suggest_tried(s.files, s.meta, "describe", {"vars": days})[0]["procedure"] == "question_grid"
    codes = {"Early": 1.0, "Late": 2.0, "Night": 3.0, "Off": 4.0}
    numbered = study(df[days].apply(lambda c: c.map(codes)), known={d: {"measure": "nominal", "values": {str(int(n)): w for w, n in codes.items()}} for d in days}).run("question_grid", vars=days).tables()[0]
    assert [[r[f"a{j}"] for j in range(4)] for r in numbered["rows"]] == [[pytest.approx(r[heads[a]]) for a in codes] for r in table["rows"]]


def test_a_grid_of_words_needs_questions_that_share_them(study):
    n = 60
    df = pd.DataFrame({"a": ["Tea", "Water", "Juice"] * 20, "b": ["Bus", "Car", "Train"] * 20, "c": ["Agree", "Disagree", "Neither"] * 20, "many": ["ABCDEFGHIJKLMNOPQRST"[i % 20] + "ville" for i in range(n)]})
    s = study(df)
    for names, said in ((["a", "b"], "do not share"), (["c"], "Number its answers"), (["many"], "different answers")):
        with pytest.raises(Problem, match=said):
            s.run("question_grid", vars=names)


def ranked(n=80, most=4, seed=6):
    """Four things put in order, Price oftenest first; most: how many places each person gave."""
    rng = np.random.default_rng(seed)
    worth = np.array([1.2, 0.5, 0.0, -0.8]) + rng.gumbel(size=(n, 4))
    places = (stats.rankdata(-worth, axis=1)).astype(float)
    places[places > most] = np.nan
    return pd.DataFrame(places, columns=["Price", "Quality", "Speed", "Service"]).assign(sex=rng.choice(["F", "M"], n), wt=rng.uniform(0.5, 2, n))


THINGS = ["Price", "Quality", "Speed", "Service"]


def test_things_put_in_order_have_their_average_place_and_the_test_of_agreement(study):
    d = ranked()
    s = study(d)
    for goal, role in (("describe", "vars"), ("repeated", "measures")):
        first = chooser.suggest_tried(s.files, s.meta, goal, {role: THINGS})[0]
        assert (first["procedure"], first["options"]["places"]) == ("question_grid", True), goal
    out = s.run("question_grid", {"places": True}, vars=THINGS, by=["sex"])
    places, agree, groups = out.tables()[:3]
    best = d[THINGS].mean().sort_values()
    assert [r["question"] for r in places["rows"]] == list(best.index) and [r["mean"] for r in places["rows"]] == [pytest.approx(x) for x in best]
    assert places["rows"][0]["p1"] == pytest.approx(100 * (d[best.index[0]] == 1).mean()) and "none" not in places["rows"][0]
    t = stats.friedmanchisquare(*[d[x] for x in THINGS])
    assert (agree["rows"][0]["chi"], agree["rows"][0]["p"]) == (pytest.approx(t.statistic), pytest.approx(t.pvalue))
    assert groups["rows"][0]["g0"] == pytest.approx(d[d.sex == "F"][best.index[0]].mean())
    assert "placed highest" in str(out.result["blocks"])
    heavy = study(d, weight="wt", design={"kind": "survey", "strata": None, "cluster": None}).run("question_grid", {"places": True}, vars=THINGS).tables()
    assert {r["question"]: r["mean"] for r in heavy[0]["rows"]} == {x: pytest.approx(np.average(d[x], weights=d.wt)) for x in THINGS} and len(heavy) == 1


def test_what_was_left_out_of_a_ranking_shares_the_places_left(study):
    d = ranked(most=2)
    s = study(d)
    rows = {r["question"]: r for r in s.run("question_grid", {"places": True}, vars=THINGS).tables()[0]["rows"]}
    for x in THINGS:                                                # the 3rd and 4th places, 3.5 each
        assert rows[x]["mean"] == pytest.approx(d[x].fillna(3.5).mean()) and rows[x]["none"] == pytest.approx(100 * d[x].isna().mean())
    with pytest.raises(Problem, match="whole number from 1 to 2"):
        study(ranked()).run("question_grid", {"places": True}, vars=["Price", "Quality"])
    rated = pd.DataFrame(np.random.default_rng(2).integers(1, 5, (80, 4)).astype(float), columns=THINGS)
    r = study(rated)
    assert all(not x["options"].get("places") for x in chooser.suggest_tried(r.files, r.meta, "describe", {"vars": THINGS})), "marks out of 4 are no ranking"
