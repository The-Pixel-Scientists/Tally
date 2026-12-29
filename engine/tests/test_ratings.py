"""Answers held as words: the order the words run in (ratings.py), tables in
that order, and numbering them (#387). The alphabet puts Agree before
Disagree, and a mean of codes given in that order means nothing."""

import datetime as dt
import random

import numpy as np
import pandas as pd
import pytest
from conftest import Study, figures_only, run_shown, same_figures
from test_sketch import RUNS, frame, same_model, shown  # noqa: F401  (frame is the study data)

from tally_engine import chooser, quality, ratings, transforms
from tally_engine.datasets import Problem
from tally_engine.procedures import run
from tally_engine.ratings import in_letters, in_order

AGREE = ["Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree"]


@pytest.mark.parametrize("scale", [line for line in """
Strongly disagree;Disagree;Neither;Agree;Strongly agree
Strongly disagree;Disagree;Neither agree nor disagree;Agree;Strongly agree;Don't know
Completely disagree;Mostly disagree;Slightly disagree;Slightly agree;Mostly agree;Completely agree
Disagree a lot;Disagree a little;Agree a little;Agree a lot
Very dissatisfied;Fairly dissatisfied;Neither satisfied nor dissatisfied;Fairly satisfied;Very satisfied
Not at all satisfied;Not very satisfied;Fairly satisfied;Very satisfied;Prefer not to say
Not at all;Slightly;Moderately;Very;Extremely
Not important;Slightly important;Moderately important;Important;Very important
Never;Rarely;Sometimes;Often;Always
Never;Less than once a month;Monthly;Weekly;Daily
Not at all;Several days;More than half the days;Nearly every day
Very poor;Poor;Fair;Good;Very good;Excellent
Much worse;A little worse;About the same;A little better;Much better
Definitely disagree;Tend to disagree;Tend to agree;Definitely agree
Not at all proud;Not very proud;Fairly proud;Very proud
Very difficult;Difficult;Neither easy nor difficult;Easy;Very easy
Under 18;18 to 24;25-34;35 - 44;45 to 64;65 or over
Less than £10,000;£10,000 to £19,999;£20,000 to £99,999;£100,000 or more;Refused
Never;Less than 5 times;5 to 9 times;10 or more times
Less than 6 months;6 to 12 months;1 to 2 years;3 to 5 years;More than 5 years
None;Under 30 minutes;30 minutes to 1 hour;1-2 hours;Over 2 hours
Under £20k;£20-30k;£30-40k;£40k or more
Under £500;£500-£1k;£1k-£5k;£5k+
Under 1 hour a day;1 to 2 hours a day;3 or more hours a day
Less than a year;1 to 2 years;3 or more years
1 - Strongly disagree;2;3;4;5 - Strongly agree
1 (Poor);2 (Fair);3 (Good);4 (Very good)
Decreased a lot;Decreased a little;Stayed the same;Increased a little;Increased a lot
Hardly ever;A few times a month;A few times a week;Every day
Never;Less often;Once a week;2-3 times a week;Daily
Never;Less than once a week;Once or twice a week;Most days;Every day
Never;Rarely;Monthly;Weekly;Daily
Never;Less often;At least once a month;At least once a week
Never;Every few months;Every month;Every week;Every day
Less often;1-2 times a week;3-4 times a week;5 or more times a week
Once a week or less;Once every few days;About once a day;More than once a day
Within the last week;Within the last month;Within the last year;More than a year ago;Never
Not in the last 12 months;Less often than that;Once or twice a month;At least once a week;Every day or almost every day
Today;Within the last 7 days;1 to 4 weeks ago;1 to 6 months ago;More than 6 months ago;I have never been
Never;Less than once a year;Once or twice a year;Once every 2 or 3 months;About once a month;Two or three times a month;Once a week;Several times a week;Daily
Never;Once a month or less;2-4 times a month;2-3 times a week;4+ times a week
Never;Less than monthly;Monthly;Weekly;Daily or almost daily
In the last month;In the last 3 months;In the last 6 months;In the last year;Longer ago;Never
Less than a year ago;1-2 years ago;3-5 years ago;Over 5 years ago
Yearly;Every six months;Quarterly;Monthly;Fortnightly;Weekly
Never;Once every couple of years;Once a year;Twice a year or more
Never;Once;2 to 3 times;4 or more times
Less than 1 year;1 to 3 years;More than 3 years
Under 1 month;1-6 months;7-12 months;Over 12 months
Never;Occasionally;Weekly;Daily
Less than once a month;Once a month;Every two weeks;Once a week;More than once a week
Less than once a day;Once a day;Twice a day;3 times a day;4 or more times a day
Never;Not very often;Fairly often;Very often
None;1-2 days a week;3-4 days a week;5+ days a week
<25;25-29;30-35;>35
≤18.5;18.5-25;25-30;≥30
<1l;1-1.5l;1.5-2l;>2l
ESR < 20;ESR > 20
< £20k;£20k - £30k;> £30k
18-24;25-64;65 & over
(0,10];(10,20];(100,200]
(-inf, 5.0];(5.0, 9.0];(9.0, inf]
1 to 4 GCSEs;5 or more GCSEs
1 child;2 children;3+ children
Q1 (lowest);Q2;Q3;Q4 (highest)
Low (0-3);Medium (4-6);High (7-10)
-5 to 0;0 to 5;5 to 10
Working below;Working towards;Working at;Greater depth
Emerging;Developing;Secure;Mastery
Routine;Soon;Urgent;Emergency
Lower class;Working class;Middle class;Upper class
R;O;F;A;D
Rare;Occasional;Frequent;Abundant;Dominant
Won't have;Could have;Should have;Must have
Trivial;Minor;Major;Critical;Blocker
Beginner;Elementary;Pre-intermediate;Intermediate;Upper-intermediate;Advanced
Junior;Mid-level;Senior;Lead;Principal
Getting worse;Staying the same;Getting better
Lowest quintile;Second quintile;Middle quintile;Fourth quintile;Highest quintile
Most deprived;2;3;4;Least deprived
Lost;Drew;Won
L;D;W
""".strip().splitlines()])
def test_the_words_say_their_order(scale):
    words = scale.split(";")
    mixed = random.Random(4).sample(words, len(words))
    order = in_order(mixed)
    assert [*order.steps, *order.beside] == words


@pytest.mark.parametrize("words", ["Yes;No", "Male;Female;Other", "Bath;York", "Car;Bus;Train;None", "Red;Very red", "Poor;Bad;Good", "Very good;Very bad;Cost", "Not employed;Employed", "Full time;Part time;Not working", "1 High Street;2 Low Road;3 Mill Lane", "Often;Weekly;Red", "White;Black;Mixed", "High Wycombe;Low Fell", "Under £20k;£20-£30;£30-£40", "Under £20;£20-30k;£30-40k;Over £40",
                                   "Under 5 miles;5 to 10 km;Over 10 km", "1 to 2 times a week;1 to 3 times a month;Over 3 times a month", "Under 6;6 to 12 months;1 to 2 years",
                                   "More than 2 times a week;Once a day;Never", "Weekly shop;Monthly shop;Never", "1 to 3 years;In the city;Never", "Last week;Never"])
def test_words_that_do_not_say_are_left_alone(words):
    assert in_order(words.split(";")) is None


def test_two_spellings_are_one_step():
    assert in_order(["agree ", "Agree", "disagree"]).steps == ("disagree", "Agree", "agree ")


def answers(n=300, seed=2):
    r = np.random.default_rng(seed)
    d = pd.DataFrame({f"q{i}": r.choice(AGREE, n, p=[.1, .2, .2, .3, .2]) for i in range(1, 4)})
    d["often"] = r.choice(["Never", "Sometimes", "Always", "Don't know"], n)
    d["town"] = r.choice(["York", "Bath", "Leeds"], n)
    return d


def change(df, meta=None, **o):
    from tally_engine.datasets import build_variables
    m = {"variables": build_variables(df), "rows": len(df), "sets": [], "filter": None, "weight": None, **(meta or {})}
    return transforms.autorecode(m, df, o)


def test_a_table_has_the_answers_in_their_own_order(study):
    d = answers()
    table = study(d).run("frequencies", {}, vars=["q1", "often", "town"]).tables()
    rows = [[r["value"] for r in t["rows"]] for t in table if "value" in t["rows"][0]]
    assert rows[0][:5] == AGREE and rows[1][:4] == ["Never", "Sometimes", "Always", "Don't know"] and rows[2][:3] == ["Bath", "Leeds", "York"]


def test_several_questions_are_numbered_at_once_with_the_same_codes():
    d = answers()
    d.loc[d.q2 == "Neither", "q2"] = "Agree"            # nobody took the middle one here
    d["q3"] = "Agree"                                   # and here everyone said the same
    got = change(d, vars=["q1", "q2", "q3", "often", "town"])
    out, known = got["df"], got["known"]
    assert known["q1_n"]["values"] == known["q2_n"]["values"] == known["q3_n"]["values"] == {str(i + 1): w for i, w in enumerate(AGREE)}
    for n in ("q1", "q2", "q3"):
        assert (out[f"{n}_n"] == d[n].map({w: i + 1 for i, w in enumerate(AGREE)})).all() and known[f"{n}_n"]["measure"] == "ordinal"
    assert known["often_n"]["values"] == {"1": "Never", "2": "Sometimes", "3": "Always", "4": "Don't know"} and known["often_n"]["missing"] == [4.0]
    assert known["town_n"]["measure"] == "nominal" and known["town_n"]["values"] == {"1": "Bath", "2": "Leeds", "3": "York"}
    assert "q1_n, q2_n and q3_n are numbered from 1 (Strongly disagree) to 5 (Strongly agree)." in got["say"]
    assert "The words in town_n do not say which is lowest" in got["say"] and "“Don't know” comes last and counts as no answer." in got["say"]
    assert (out["q1"] == d["q1"]).all()


def test_the_data_check_offers_it_once_and_question_grid_then_works(study):
    d = answers()
    s = study(d)
    finding = next(f for f in quality.check(s.meta, d)["findings"] if f["id"] == "ratings_as_words")
    assert [v["name"] for v in finding["vars"]] == ["q1", "q2", "q3", "often"] and finding["vars"][0]["note"] == "Strongly disagree to Strongly agree"
    with pytest.raises(Problem, match="Number the categories"):
        s.run("question_grid", {}, vars=["q1", "q2", "q3"], by=[])
    out = transforms.apply(s.files, s.meta["id"], finding["fix"]["op"], finding["fix"]["args"])
    after = {v["name"]: v for v in out["meta"]["variables"]}
    assert after["q1"]["type"] == "number" and after["q1"]["measure"] == "ordinal" and list(after) == list(d)
    grid = s.run("question_grid", {}, vars=["q1", "q2", "q3"], by=[])
    assert [c["label"] for c in grid.tables()[0]["columns"]][1:6] == AGREE
    assert not any(f["id"] == "ratings_as_words" for f in quality.check(out["meta"], s.files.read_frame(out["meta"]))["findings"])


def test_words_something_else_goes_by_are_not_replaced():
    d = answers()
    with pytest.raises(Problem, match="The filter goes by the words in q1"):
        change(d, {"filter": {"expr": 'q1 == "Agree"'}}, vars=["q1"], replace=True)
    with pytest.raises(Problem, match="part of the multiple response set used"):
        change(d, {"sets": [{"name": "used", "vars": ["q1", "q2"]}]}, vars=["q1"], replace=True)


# ---------------------------------------------------------------- every analysis

STEPS = {"gender": ["Very little", "A lot"], "region": ["Never", "Sometimes", "Often", "Always"]}


@pytest.mark.parametrize("proc", [p for p, r in RUNS.items() if set(STEPS) & {n for s in (r[0] if isinstance(r, tuple) else r).values() for n in s}])
def test_an_analysis_of_words_is_the_analysis_of_their_codes(files, frame, proc):
    """The same groups held as words and as labelled codes give the same
    tables in the same order: no label ends on another group's figures. The
    alphabet has Always before Never, so a part of an analysis that still
    went by it would show."""
    slots, options = RUNS[proc] if isinstance(RUNS[proc], tuple) else (RUNS[proc], {})
    words = frame.copy()
    for n, steps in STEPS.items():
        words[n] = frame[n].map({float(i + 1): w for i, w in enumerate(steps)})
    coded = Study(files, frame, known={n: {"label": n, "measure": "nominal", "values": {str(i + 1): w for i, w in enumerate(steps)}} for n, steps in STEPS.items()})
    if proc == "rake":
        options = {"targets": [{"vars": ["gender"], "cells": [{"at": ["Very little"], "share": 50}, {"at": ["A lot"], "share": 50}]}]}
        numbers = {"targets": [{"vars": ["gender"], "cells": [{"at": ["1"], "share": 50}, {"at": ["2"], "share": 50}]}]}
    else:
        numbers = options
    if proc == "wave_change":               # words that are waves need numbers, so here only the question is in words
        words["region"] = frame["region"]
    a = Study(files, words).run(proc, options, **slots)
    b = coded.run(proc, numbers, **slots)
    if proc == "crosstabs":                 # a trend across the rows needs numbers
        tests = b.table("Tests")["rows"]
        tests[:] = [r for r in tests if "trend" not in r["test"].lower() and "linear" not in r["test"].lower()]
    if proc == "wave_change":
        coded.meta["variables"] = [{**v, "values": {}} if v["name"] == "region" else v for v in files.read_meta(coded.meta["id"])["variables"]]
        files.write_meta(coded.meta)
        b = coded.run(proc, numbers, **slots)
    for r in (a, b):                        # the value a group is held as, which no one is shown
        for row in (row for t in r.tables() for row in t["rows"]):
            row.pop("_level", None)
    assert same_figures(figures_only(a.result["blocks"]), figures_only(b.result["blocks"])) is None
    said, space = shown(a, words)
    assert said.strip()
    if proc in ("regression_linear", "regression_logistic", "glm"):         # the lines shown leave out the same group as the result does
        same_model(a.table("Coefficients")["rows"], space["model"], 2e-3)


def written(frame, code):
    """What a result's lines of Python make of the file, up to the analysis."""
    return run_shown("\n".join(line for line in code.splitlines() if line.startswith(("import", "df = pd.read_csv", "df["))), frame.copy())["df"]


def test_the_python_beside_a_result_keeps_every_answer(files):
    """A layer in which nobody said "Never" leaves it an answer all the same."""
    d = pd.DataFrame({"how": ["Never", "Rarely", "Always"] * 20 + ["Rarely", "Always"] * 20, "who": ["a", "b"] * 50, "part": ["1st"] * 60 + ["2nd"] * 40})
    meta = files.create("layers", d)
    out = run("crosstabs", {"slots": {"rows": ["how"], "cols": ["who"], "layer": ["part"]}, "options": {}}, files, meta)
    assert "Categorical" in out["code"]
    assert written(d, out["code"])["how"].tolist() == d["how"].tolist()


def test_the_python_beside_a_change_reads_one_spelling_before_the_order(files):
    d = pd.DataFrame({"how": ["Never", "Rarely", "Always"] * 20 + ["never", "Rarely", "Always"] * 20, "wave": [1.0] * 60 + [2.0] * 60})
    meta = files.create("waves", d)
    out = run("wave_change", {"slots": {"vars": ["how"], "by": ["wave"]}, "options": {}}, files, meta)
    assert "One spelling" in out["code"] and "Categorical" in out["code"]
    assert pd.Series(written(d, out["code"])["how"]).str.lower().tolist() == d["how"].str.lower().tolist()


@pytest.mark.parametrize("words", ["Before the campaign;After the campaign", "Pre-course score;Post-course score", "Autumn 2024;Spring 2025;Summer 2025", "2023 fall;2024 spring", "Small business;Medium business;Large business"])
def test_words_around_the_ones_that_say_the_order(words):
    words = words.split(";")
    order = in_order(sorted(words))
    assert order and list(order.steps) == words


@pytest.mark.parametrize("words", ["Winter 2024;Spring 2025", "Our campaign;Their campaign", "Before;Something else"])
def test_words_whose_order_is_not_sure_have_none(words):
    assert in_order(words.split(";")) is None


@pytest.mark.parametrize("steps, rating", [
    (["None", "Mild", "Moderate", "Severe"], True), (["Minor", "Moderate", "Major"], True), (["None", "Low", "Medium", "High", "Critical"], True),
    (["Not met", "Partially met", "Met", "Exceeded"], True), (["None", "Partial", "Full"], True), (["Beginner", "Intermediate", "Advanced", "Fluent"], True), (["Not started", "In progress", "Complete"], False),
])
def test_how_bad_how_far_and_how_well(steps, rating):
    found = in_order(tuple(sorted(steps)))
    assert found.steps == tuple(steps) and found.rating is rating


def test_none_beside_places_is_no_step():
    assert in_order(("Hull", "None", "York")) is None


@pytest.mark.parametrize("said", [
    "Minor;Moderate;Major;Catastrophic", "Rare;Unlikely;Possible;Likely;Almost certain", "Fail;Pass;Merit;Distinction", "Inadequate;Requires improvement;Good;Outstanding",
    "Working towards;Expected;Greater depth", "No risk;Low risk;Moderate risk;High risk", "Low income;Lower middle income;Upper middle income;High income", "Low;Middle;High",
    "1 - Most deprived;2;3;4;5;6;7;8;9;10 - Least deprived", "Never;Less than monthly;Monthly;Weekly;Daily"])
def test_answers_that_say_how_much_are_put_in_order(said):
    steps = tuple(said.split(";"))
    found = ratings.in_order(tuple(sorted(steps)))
    assert found.steps == steps and found.rating and not found.ranked


@pytest.mark.parametrize("said", [
    "Red;Amber;Green", "Bronze;Silver;Gold;Platinum", "First;2:1;2:2;Third", "No qualifications;GCSE;A level;Degree;Masters;PhD", "Less than high school;High school;Some college;Bachelor's degree;Graduate degree",
    "A*;A;B;C;U", "A+;A;A-;B+;B;B-", "3-;3=;3+;4-;4=;4+", "AAA;AA;A;BBB;BB;B;CCC", "Stage I;Stage IIA;Stage IIB;Stage III;Stage IX", "Child;Teenager;Adult;Older adult", "Placebo;Low dose;High dose",
    "New;Open;In progress;Closed", "Never smoked;Former smoker;Current smoker", "Micro;Small;Medium;Large", "XS;S;M;L;XL", "Underweight;Normal;Overweight;Obese"])
def test_ranks_are_put_in_order_and_say_neither_how_much_nor_when(said):
    steps = tuple(said.split(";"))
    found = ratings.in_order(tuple(sorted(steps)))
    assert found.steps == steps and not found.rating and found.ranked


@pytest.mark.parametrize("said", [
    "2021/22;2022/23;2023/24", "Jan-Mar;Apr-Jun;Jul-Sep;Oct-Dec", "Dec-Feb;Mar-May;Jun-Aug;Sep-Nov", "Mon AM;Mon PM;Tue AM", "Reception;Year 1;Year 2;Year 10", "Control;10mg;20mg;100mg",
    "None;One;Two;Three or more", "1960-64;1965-69;1970-74", "2023-01;2023-02;2023-10;2024-01", "2008-09;2009-10;2010-11", "Never;Once;Twice;Three or more times", "One;Two;Three;Four"])
def test_times_and_counts_in_words_are_put_in_order(said):
    steps = tuple(said.split(";"))
    found = ratings.in_order(tuple(sorted(steps)))
    assert found.steps == steps and not found.rating and not found.ranked


def test_what_the_words_do_not_say_is_left_to_the_alphabet():
    for words in ("Pass;Fail", "S;M", "A;B;C", "A+;B+;AB+;O-", "7A;7B;8A", "Red;Blue;Green", "Primary;Private", "Gold;Copper;Silver", "2021/25;2022/23", "I;Me"):
        assert ratings.in_order(tuple(words.split(";"))) is None, words


def test_other_goes_after_the_steps_and_before_those_who_gave_no_answer():
    assert ratings.sort_words(["Gold", "Not known", "Other (please say)", "Silver", "Bronze"]) == ["Bronze", "Silver", "Gold", "Other (please say)", "Not known"]
    assert ratings.sort_words(["Zebra", "Other", "Horse"]) == ["Horse", "Zebra", "Other"]          # a reader looks for it at the end


def test_compass_points_go_round_and_faces_from_sad_to_glad():
    assert ratings.sort_words(["E", "N", "NE", "NW", "S", "SE", "SW", "W"]) == ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    faces = ratings.in_order(("😀", "😐", "🙁", "🙂"))
    assert faces.steps == ("🙁", "😐", "🙂", "😀") and faces.rating


def test_how_often_is_worked_out_from_any_way_to_put_it():
    """Random ways to say a rate, held against the rate itself."""
    rng, per = random.Random(11), {"day": 365.25, "week": 52.18, "month": 12, "year": 1}
    ways = lambda n, u: [f"{n} times a {u}", f"{n} times per {u}", f"About {n} times each {u}", f"{n} times every {u}"] if n > 2 else [["Once", "Twice"][n - 1] + f" a {u}", ["One time", "Two times"][n - 1] + f" a {u}", f"{['Once', 'Twice'][n - 1]} {dict(day='daily', week='weekly', month='monthly', year='yearly')[u]}"]
    for _ in range(300):
        some = {}
        for u, most in rng.sample([("day", 5), ("week", 6), ("month", 3), ("year", 6)], 3):
            n = rng.randint(1, most)
            some[rng.choice(ways(n, u))] = n * per[u]
        some[rng.choice(["Never", "Not at all", "I never do"])] = 0
        some[rng.choice(["Less often", "Hardly ever", "Rarely"])] = 0.5
        rates = sorted(some.values())
        if any(b < a * 1.05 for a, b in zip(rates[1:], rates[2:])):
            continue
        assert list(in_order(rng.sample(list(some), len(some))).steps) == sorted(some, key=some.get), some


def test_an_answer_that_says_it_does_not_apply_stands_beside_the_scale():
    agree = ["Strongly agree", "Agree", "Disagree", "Strongly disagree", "Don't know"]
    for word in ("My child has not been bullied", "I have not used this service", "Haven't raised any concerns", "N/A - no children"):
        found = in_order((*agree, word))
        assert found and found.rating and set(found.beside) == {"Don't know", word}, word
        assert found.steps == ("Strongly disagree", "Disagree", "Agree", "Strongly agree")
    for word in ("Other", "It could be better", "A bit of both"):
        assert in_order((*agree, word)) is None, word


@pytest.mark.parametrize("words", ["None;Some;All", "None;A few;About half;Most;All", "Low;Med;High", "Too short;About right;Too long", "Too little;About right;Too much", "Never;Ex;Current", "Ground;1st;2nd;Top",
                                   "U;PG;12A;15;18", "Economy;Premium economy;Business;First", "Rare;Medium rare;Medium;Well done", "Tiny;Small;Medium;Large;Huge", "R;A;G",
                                   "Band 5;Band 6;Band 7;Band 8a;Band 8b", "T1;T2;T3a;T3b;T4"])
def test_more_of_what_runs_in_an_order(words):
    steps = tuple(words.split(";"))
    assert in_order(tuple(reversed(steps))).steps == steps


def test_a_score_out_of_ten_keeps_its_own_numbers(files):
    said = ["0 - Not at all likely", "5", "7", "9", "10 - Extremely likely", "8", "Don't know"]
    s = Study(files, pd.DataFrame({"nps": said * 6, "role": ["Staff", "Visitor", "Student"] * 14}))
    (told,) = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["nps"], "groups": ["role"]}) if c["kind"] == "ratings_as_words"]
    meta = transforms.apply(s.files, s.meta["id"], told["fix"]["op"], {"vars": told["fix"]["vars"], "replace": True})["meta"]
    v = next(v for v in meta["variables"] if v["name"] == "nps")
    assert s.files.read_frame(meta)["nps"].tolist()[:7] == [0, 5, 7, 9, 10, 8, 11] and v["missing"] == [11] and v["measure"] == "scale"
    # and one that starts at nought and has words all the way keeps them too
    s = Study(files, pd.DataFrame({"pain": ["0 = none", "1 = mild", "3 = severe"] * 6}))
    assert s.files.read_frame(transforms.apply(s.files, s.meta["id"], "autorecode", {"vars": ["pain"], "replace": True})["meta"])["pain"].tolist()[:3] == [0, 1, 3]


def test_a_dipstick_is_graded_by_its_pluses():
    from tally_engine.ratings import in_order

    assert in_order(("+", "+++", "Neg", "++", "Trace")).steps == ("Neg", "Trace", "+", "++", "+++") and in_order(("2+", "-", "1+", "+/-", "3+")).steps == ("-", "+/-", "1+", "2+", "3+")
    assert in_order(("+", "-")) is None


@pytest.mark.parametrize("typed,steps", [
    (["SA", "A", "N", "D", "SD"], ["SD", "D", "N", "A", "SA"]), (["S.A.", "A", "D"], ["D", "A", "S.A."]), (["VS", "S", "D", "VD"], ["VD", "D", "S", "VS"]), (["E", "G", "F", "P"], ["P", "F", "G", "E"]),
    (["N", "R", "S", "O", "A"], ["N", "R", "S", "O", "A"]), (["H", "M", "L"], ["L", "M", "H"]), (["SA", "A", "N", "D", "DK"], ["D", "N", "A", "SA"])])
def test_answers_cut_to_their_first_letters(typed, steps):
    found = in_order(typed)
    assert list(found.steps) == steps and found.rating and found.beside == (("DK",) if "DK" in typed else ())


@pytest.mark.parametrize("typed", [["A", "B", "C", "D"], ["A", "N", "D"], ["S", "A"], ["F", "M"], ["N", "S", "A"]])
def test_other_letters_are_not_a_rating(typed):
    assert not in_letters(typed)


def test_a_question_nobody_felt_strongly_about_goes_with_the_rest(files):
    s = Study(files, pd.DataFrame({"Q1": ["SA", "A", "N", "D", "SD"] * 6, "Q2": ["A", "N", "D", "A", "N"] * 6, "Arm": ["A", "B", "C"] * 10}))
    (found,) = [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "ratings_as_words"]
    assert [v["name"] for v in found["vars"]] == ["Q1", "Q2"]


def test_what_a_reviewer_recommends_is_in_order():
    assert in_order(("Accept", "Reject", "Major revisions", "Minor revisions")).steps == ("Reject", "Major revisions", "Minor revisions", "Accept")


def test_visits_are_a_count_and_a_visit_is_a_time():
    from tally_engine.ratings import side_by_side

    assert side_by_side(["Aged 16-24", "Aged 25-49", "Aged 50+"]) and side_by_side(["Under 25s", "Over 50s"]) and not side_by_side(["Age 7", "Age 11"]) and not side_by_side(["0-3 months", "3-6 months"])
    assert side_by_side(["Loans", "Visits"]) and not side_by_side(["First visit", "Discharge"])


def test_months_are_dates_and_days_of_them_are_not():
    d = dt.date
    assert ratings.months(["Jan 2024", "May 2022"]) == {"Jan 2024": d(2024, 1, 1), "May 2022": d(2022, 5, 1)}
    assert list(ratings.months(["2023-01", "2023-12"]).values()) == [d(2023, 1, 1), d(2023, 12, 1)] == list(ratings.months(["01/2023", "12/2023"]).values())
    assert ratings.months(["January", "May"]) is None and ratings.months(["2023 Q1", "2023 Q2"]) is None and ratings.months(["Jan 3", "Jan 14"]) is None and ratings.months([]) is None


def test_when_homes_were_built_and_how_they_are_rated():
    ages = ["England and Wales: before 1900", "England and Wales: 1900-1929", "England and Wales: 1930-1949", "England and Wales: 2007 onwards"]
    in_order, grades = ratings.in_order, ratings.grades
    found = in_order((*reversed(ages), "NO DATA!", "INVALID!"))
    assert list(found.steps) == ages and set(found.beside) == {"NO DATA!", "INVALID!"}
    for turn in (["Pre-1900", "1900-1929", "2012 or later"], ["Before 1919", "1919-1944", "1965-80", "Post 1980"], ["2010-2019", "From 2020"]):
        assert list(in_order(tuple(sorted(turn))).steps) == turn
    rated = grades(["D", "A", "G", "C"], "CURRENT_ENERGY_RATING")
    assert rated.steps == ("A", "C", "D", "G") and rated.best_first and grades(["D", "A", "G", "C"], "Team") is None


@pytest.mark.parametrize("said", ["No harm,Low harm,Moderate harm,Severe harm,Death", "Normal,Elevated,High", "Mild,Medium,Hot", "Light,Medium,Dark", "Calm,Breezy,Windy", "Egg,Larva,Pupa,Adult", "Easy,Moderate,Hard,Severe",
                                  "Nil,Low,Moderate,High", "None,Mild,Moderate,Severe", "Cold,Mild,Warm,Hot"])
def test_more_words_that_run_in_an_order(said):
    steps = said.split(",")
    found = in_order(tuple(sorted(steps)))
    assert found and list(found.steps) in (steps, steps[::-1]) and not found.beside


def test_language_levels_under_a_heading_that_says_so():
    levels = ["B1", "A1", "C1", "A2", "B2", "C2"]
    assert ratings.grades(levels, "Level at start").steps == ("A1", "A2", "B1", "B2", "C1", "C2")
    assert ratings.grades(levels, "Plot") is None


def test_growth_centiles_are_in_order():
    said = ["<0.4th", "0.4th-2nd", "2nd-9th", "9th-25th", "25th-50th", "50th-75th", "75th-91st", "91st-98th", "98th-99.6th", ">99.6th"]
    assert list(ratings.in_order(tuple(sorted(said))).steps) == said


@pytest.mark.parametrize("said", [("PKS", "WTS", "EXS", "GDS"), ("Young", "Semi-mature", "Early mature", "Mature", "Over-mature"), ("I", "II", "III", "IIIE", "IV")])
def test_more_grades_are_in_order(said):
    assert in_order(tuple(sorted(said))).steps == said


def test_two_or_more_is_an_answer_and_no_missing_figure(files):
    meta = files.adopt("Ward", pd.DataFrame({"MUST": ["0"] * 60 + ["1"] * 12 + ["2+"] * 6, "n": range(78)}), {}, {"kind": "upload"})
    assert not [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "numbers_as_text"]
