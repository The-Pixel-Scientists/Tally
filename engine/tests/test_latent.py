"""Latent class analysis, checked against R's flexmix and against the
likelihood climbed directly in R (tests/reference/make_classes_reference.R)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import data, same_figures
from test_compare import KNOWN
from tally_engine import chooser, classes
from tally_engine.datasets import Problem

R = json.loads((Path(__file__).parent / "reference" / "classes_reference.json").read_text())
ITEMS = ["q1", "q2", "q3", "q4", "q5", "q6"]


def near(a, b, close=1e-6):
    assert np.asarray(a, dtype=float) == pytest.approx(np.asarray(b, dtype=float), rel=close, abs=close), (a, b)


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def held(out, r, row, k):
    """One model: its line in the table of fit, and the classes shown."""
    for key, theirs in (("ll", "loglik"), ("par", "parameters"), ("aic", "aic"), ("bic", "bic"), ("abic", "adjusted"), ("ent", "entropy")):
        near(row[key], r[theirs])
    sizes = out.table("Class sizes")["rows"]
    near([x["share"] / 100 for x in sizes], r["share"], 1e-5)
    assert [x["n"] for x in sizes] == r["put"]
    ours = [[x[f"c{c}"] / 100 for c in range(k)] for x in out.table("Answers in each class")["rows"]]
    near(ours, [answer for question in r["chance"] for answer in question], 1e-5)


def test_questions_with_several_answers_some_skipped_match_r(s):
    out = s.run("latent_class", {"most": 4, "left": True}, vars=ITEMS)
    rows = out.table("How many")["rows"]
    for row, r in zip(rows, R["five"], strict=True):
        near([row["ll"], row["bic"], row["aic"], row["abic"]], [r["loglik"], r["bic"], r["aic"], r["adjusted"]])
    assert [x["k"] for x in rows] == ["1", "2", "3 (shown below)", "4"]
    held(out, R["five"][2], rows[2], 3)
    left = {(x["first"], x["second"]): x["left"] for x in out.table("Pairs of")["rows"]}
    for a, b, figure in zip(*(R["left_over"][k] for k in ("first", "second", "figure")), strict=True):
        near(left[a, b], figure, 1e-4)
    assert any("10 cases skipped some of the questions and count for what they did answer" in n for n in out.notices())
    held(s.run("latent_class", {"how": "fixed", "k": 2, "most": 2}, vars=ITEMS), R["five"][1], rows[1], 2)


def test_with_a_weight_on_it_matches_r(study):
    out = study(data("study"), known=KNOWN, weight="wt").run("latent_class", {"how": "fixed", "k": 3, "most": 3}, vars=ITEMS)
    held(out, R["five_weighted"], out.table("How many")["rows"][2], 3)
    note = out.table("How many")["footnotes"][-1]
    assert "a guide only" in note and "percentages are weighted" in note and "counts" not in note
    assert "cases put in it is unweighted" in out.table("Class sizes")["footnotes"][0]


def test_more_sets_of_answers_than_could_be_counted_leave_out_the_test_over_them(study):
    rng = np.random.default_rng(4)
    low = rng.random(400) < 0.5
    d = pd.DataFrame({f"r{j}": np.where(low, rng.integers(1, 4, 400), rng.integers(3, 6, 400)).astype(float) for j in range(30)})
    out = study(d, known={c: {"measure": "ordinal"} for c in d}).run("latent_class", {"most": 2}, vars=list(d))
    assert out.table("How many")["rows"][1]["k"] == "2 (shown below)" and not any("every possible" in t["title"] for t in out.tables())


def test_yes_or_no_questions_match_flexmix(study):
    d = data("study")[ITEMS].dropna()
    s = study((d >= 4).astype(float), known={q: {"measure": "nominal", "values": {"0": "No", "1": "Yes"}} for q in ITEMS})
    out = s.run("latent_class", {"how": "fixed", "k": 3, "most": 4}, vars=ITEMS)
    for row, r in zip(out.table("How many")["rows"], R["yes_no"], strict=True):
        near([row["ll"], row["bic"], row["aic"], row["par"]], [r["loglik"], r["bic"], r["aic"], r["parameters"]])
    r = R["yes_no"][2]
    near(out.table("How many")["rows"][2]["ent"], r["entropy"], 1e-4)
    near([x["share"] / 100 for x in out.table("Class sizes")["rows"]], r["share"], 1e-4)
    near([[x[f"c{c}"] / 100 for c in range(3)] for x in out.table("Answers in")["rows"] if x["answer"] == "Yes"], r["yes"], 1e-4)
    g2, x2 = out.table("Fit against")["rows"]
    near([g2["chi"], x2["chi"], g2["df"]], [R["all_sets"][k] for k in ("g2", "x2", "df")], 1e-4)
    chart = out.charts()[0]
    assert chart["rows"] == [f"{q}: Yes" for q in ITEMS] and len(chart["cols"]) == 3, "one row is enough for two answers"
    near([v for v in chart["values"][0]], [100 * x for x in r["yes"][0]], 1e-4)


def three_kinds(n=600, seed=3):
    rng = np.random.default_rng(seed)
    kind = rng.choice(3, n, p=[0.5, 0.3, 0.2])
    yes = np.array([[0.9, 0.1, 0.1, 0.9, 0.5], [0.1, 0.9, 0.1, 0.9, 0.5], [0.1, 0.1, 0.9, 0.1, 0.5]])
    return kind, pd.DataFrame({f"a{j}": np.where(rng.random(n) < yes[kind, j], "yes", "no") for j in range(5)})


def test_it_finds_the_kinds_that_are_there_and_saves_them(study):
    kind, d = three_kinds()
    s = study(d)
    out = s.run_keeping("latent_class", {"save": True, "curve": True}, vars=list(d))
    assert out.table("Class sizes")["rows"][0]["share"] == pytest.approx(50, abs=6) and [c["kind"] for c in out.charts()] == ["heat", "line"]
    assert "fall into 3 kinds. Class 1 (" in out.plain()[0] and "“yes” to a0" in out.plain()[0]
    kept = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    assert (kept["Class"] - 1 == kind).mean() > 0.85 and kept["Class_chance"].between(1 / 3, 1).all()
    again = s.run("latent_class", {}, vars=list(d))
    assert same_figures(again.table("Answers in"), out.table("Answers in")) is None, "the seed settles the random starts"


def test_answers_that_have_nothing_to_do_with_each_other_make_one_class(s):
    out = s.run("latent_class", {"save": True}, vars=["satisfied", "event", "gender", "region"])
    assert out.table("How many")["rows"][0]["k"] == "1 (shown below)" and "No separate kinds of case" in out.plain()[0]
    assert [c["kind"] for c in out.charts()] == ["line"] and any("Nothing was saved" in n for n in out.notices())
    out = s.run("latent_class", {"how": "fixed", "k": 2}, vars=["satisfied", "event", "gender", "region"])
    assert "One kind would describe the answers better." in out.plain()[0] and "The BIC was lower with 1 class" in out.sentences()[0]


def test_what_it_cannot_do_is_said(study, s):
    with pytest.raises(Problem, match="cannot tell 3 classes apart"):
        s.run("latent_class", {"how": "fixed", "k": 3}, vars=["satisfied", "event", "gender"])
    with pytest.raises(Problem, match="Cut it into bands"):
        s.run("latent_class", vars=["satisfied", "event", "clinic"])
    out = s.run("latent_class", {"gaps": "out", "most": 2}, vars=ITEMS)
    assert any("10 cases were left out for lack of an answer to every question" in n for n in out.notices())
    d = pd.DataFrame({"a": ["x"] * 40, "b": ["y", "n"] * 20, "c": ["y", "y", "n", "n"] * 10})
    with pytest.raises(Problem, match="the same answer for every case"):
        study(d).run("latent_class", vars=["a", "b", "c"])
    with pytest.raises(Problem, match="at least 30"):
        study(d[:20]).run("latent_class", vars=["a", "b", "c"])


def test_a_large_file_is_worked_through_by_its_sets_of_answers():
    rng = np.random.default_rng(0)
    kind = rng.integers(0, 2, 100_000)
    codes = (rng.random((100_000, 6)) < np.where(kind[:, None] == 0, 0.8, 0.2)).astype("int16")
    a = classes.answers(codes, [2] * 6)
    f = classes.fit(a, 2)
    assert a.X.shape[0] == 64 and a.n == 100_000 and f.settled and f.again > 1
    near(f.share, [0.5, 0.5], 0.02)
    near(np.sort(f.chance[1::2], axis=1), [[0.2, 0.8]] * 6, 0.05)


def test_basic_offers_it_for_questions_with_a_few_answers(s):
    got = [x["procedure"] for x in chooser.suggest(s.meta, "structure", {"vars": ["satisfied", "gender", "region"]})]
    assert got[0] == "latent_class"
    assert "latent_class" not in [x["procedure"] for x in chooser.suggest(s.meta, "structure", {"vars": ["score1", "score2", "age"]})]
