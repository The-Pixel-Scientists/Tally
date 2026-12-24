"""Careless answers (procedures/careless.py, #381): the signs are held to
the same thing counted one person at a time."""

from itertools import groupby

import numpy as np
import pandas as pd
import pytest
from conftest import data
from test_compare import KNOWN

from tally_engine.datasets import Problem
from tally_engine.procedures.careless import longest_run

AGREE = {"1": "Strongly disagree", "2": "Disagree", "3": "Neither", "4": "Agree", "5": "Strongly agree", "9": "Refused"}
ITEMS = [f"q{i}" for i in range(1, 9)]
RATED = {q: {"label": f"Statement {q[1]}", "measure": "ordinal", "values": AGREE, "missing": [9]} for q in ITEMS}


def survey_of(n=400, seed=4):
    """People with a view of their own, and then: twelve who agree with
    everything, nine who stopped after two questions (three of them having
    refused the rest), five who took no time over it and one who did both."""
    rng = np.random.default_rng(seed)
    view = rng.normal(3, 0.9, n)
    d = pd.DataFrame({q: np.clip(np.round(view + rng.normal(0, 0.8, n)), 1, 5) for q in ITEMS})
    d["q8"] = 6 - d["q8"]
    for q in ITEMS:                                 # nobody honest gives one answer to all, so the counts below are known
        d.loc[d[ITEMS].nunique(axis=1) == 1, "q1"] = d["q2"] % 5 + 1
    d["took"] = rng.uniform(200, 400, n).round()
    d.loc[0:11, ITEMS] = 4.0
    d.loc[12:17, ITEMS[2:]] = np.nan
    d.loc[18:20, ITEMS[2:]] = 9.0
    d.loc[21:24, "took"] = 40.0
    d.loc[0, "took"] = 30.0
    d.loc[30, "took"] = np.nan
    d["region"] = np.arange(n) % 2 + 1
    return d


def test_the_study_file_is_counted_as_r_counts_it(study):
    # d <- read.csv("study.csv"); runs <- apply(d[paste0("q", 1:6)], 1, function(x) max(rle(as.vector(na.omit(x)))$lengths))
    # sum(runs >= 4); sum(d$age < median(d$age, na.rm = TRUE) / 2, na.rm = TRUE)
    out = study(data("study"), known=KNOWN).run("careless", {"run": 4, "fast": "half"}, vars=["q1", "q2", "q3", "q4", "q5", "q6"], time=["age"])
    assert signs(out)["The same answer 4 or more times in a row"] == 56 and signs(out)["Took less than half of the usual time"] == 61


def signs(out):
    return {r["sign"]: r["n"] for r in out.table("Signs of")["rows"]}


def notices(out):
    return " ".join(b["text"] for b in out.result["blocks"] if b["type"] == "notice")


def test_the_longest_run_is_what_counting_one_by_one_gives():
    rng = np.random.default_rng(1)
    X = rng.integers(1, 4, (500, 12)).astype("float64")
    X[rng.random(X.shape) < 0.15] = np.nan
    X[0] = np.nan
    by_hand = [max((len(list(g)) for _, g in groupby([v for v in row if v == v])), default=0) for row in X]
    assert longest_run(X).tolist() == by_hand


def test_each_sign_is_counted_and_so_are_those_with_two(study):
    out = study(survey_of(), known=RATED).run("careless", vars=ITEMS, time=["took"])
    assert signs(out) == {"The same answer to every question": 12, "50% or more left unanswered": 9, "Took less than a third of the usual time": 5, "At least one of these": 25, "More than one": 1}
    said = " ".join(out.sentences())
    assert "Of 400 people, 25 (6.2%) showed at least one sign" in said and "1 showed more than one" in said
    assert "“Agree” (12 of 12)" in said and "A sign is not proof" in notices(out)
    assert "Statement 8 runs against the other questions" in notices(out)
    assert "1 cases have no time" not in str(out.result) and "1 case has no time" in str(out.result)


def test_the_options_move_the_lines(study):
    s = study(survey_of(), known=RATED)
    got = signs(s.run("careless", {"run": 8, "blank": 80, "fast": "quarter"}, vars=ITEMS, time=["took"]))
    assert got["The same answer 8 or more times in a row"] == 12 and got["80% or more left unanswered"] == 0
    assert signs(s.run("careless", {"run": 4}, vars=ITEMS))["The same answer 4 or more times in a row"] > 12
    with pytest.raises(Problem, match="There are 8 questions"):
        s.run("careless", {"run": 9}, vars=ITEMS)
    with pytest.raises(Problem, match="both a question and the time"):
        s.run("careless", vars=ITEMS, time=["q1"])


def test_the_means_with_and_without_them(study):
    d = survey_of()
    d["w"] = np.where(d.region == 1, 0.5, 1.5)
    out = study(d, known=RATED, weight="w").run("careless", vars=ITEMS)
    X = d[ITEMS].where(d[ITEMS] != 9)
    left = X.index[21:]
    for r, q in zip(out.table("The average answer")["rows"], ITEMS):
        for key, rows in (("all", X.index), ("without", left)):
            x = X.loc[rows, q].dropna()
            assert r[key] == pytest.approx(np.average(x, weights=d.w[x.index]))
    assert signs(out)["At least one of these"] == 21                    # people, not weights
    assert "counted as they are here, without the weight" in str(out.result) and "means are weighted" in str(out.result)


def test_it_saves_how_many_signs_each_case_shows(study, files):
    s = study(survey_of(), known=RATED)
    out = s.run_keeping("careless", {"save": True}, vars=ITEMS, time=["took"])
    assert out.result["saved"] == ["Careless"]
    meta = files.read_meta(s.meta["id"])
    saved = files.read_frame(meta, ["Careless"])["Careless"]
    assert saved[0] == 2 and (saved[1:25] == 1).all() and (saved[25:] == 0).all()
    assert next(v for v in meta["variables"] if v["name"] == "Careless")["values"] == {"0": "None", "1": "One", "2": "Two", "3": "Three"}


def test_it_says_when_the_same_answer_may_be_honest(study):
    d = survey_of()
    d["q8"] = 6 - d["q8"]
    few = study(d, known=RATED).run("careless", vars=ITEMS[:4])
    assert "4 questions are few to judge by" in notices(few) and "worded the other way round" in notices(few)


def test_it_says_when_it_could_not_check_for_a_question_the_other_way_round(study):
    """Nobody was asked every question, so there is nothing to compare them all by."""
    d = survey_of()
    d.loc[::2, ITEMS[0]] = np.nan
    d.loc[1::2, ITEMS[1]] = np.nan
    said = notices(study(d, known=RATED).run("careless", vars=ITEMS))
    assert "could not be checked" in said and "No question here is worded" not in said


def test_awkward_files_are_answered_in_words(study):
    d = survey_of()
    clean = d.iloc[40:].reset_index(drop=True)
    out = study(clean, known=RATED).run("careless", vars=ITEMS)
    assert "Nobody among the 360 people showed any" in " ".join(out.sentences()) and signs(out)["At least one of these"] == 0
    every = study(d.assign(**dict.fromkeys(ITEMS, 3.0)), known=RATED).run("careless", vars=ITEMS)
    assert "Everyone shows at least one" in notices(every)
    with pytest.raises(Problem, match="None of these questions has an answer"):
        study(d.assign(**dict.fromkeys(ITEMS, np.nan)), known=RATED).run("careless", vars=ITEMS)
    with pytest.raises(Problem, match="below nought"):
        study(d.assign(took=-1.0), known=RATED).run("careless", vars=ITEMS, time=["took"])
