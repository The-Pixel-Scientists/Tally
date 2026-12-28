"""Several lines of one question: the question told once, and each line called by what it asks."""

import numpy as np
import pytest
from conftest import Study
from tally_engine import chooser, ratings
from tally_engine.ratings import of_one_thing, one_question

pd = pytest.importorskip("pandas")

ASKED = {"a": "How much do you agree? - The staff were kind", "b": "How much do you agree? - The room was clean", "c": "How much do you agree? - It was good value"}


def study(files):
    rng = np.random.default_rng(2)
    mood = rng.normal(3.4, 0.7, 120)
    answers = {k: np.clip(np.round(mood + shift + rng.normal(0, 0.6, 120)), 1, 5) for k, shift in (("a", 0.5), ("b", 0.0), ("c", -0.4))}
    words = {str(i + 1): w for i, w in enumerate(("Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree"))}
    return Study(files, pd.DataFrame(answers), known={k: {"label": label, "values": words, "measure": "ordinal"} for k, label in ASKED.items()})


@pytest.mark.parametrize("labels, stem, parts", [
    (list(ASKED.values()), "How much do you agree?", ["The staff were kind", "The room was clean", "It was good value"]),
    (["Rate the following [Food]", "Rate the following [Service]"], "Rate the following", ["Food", "Service"]),
    (["How satisfied are you with: Price", "How satisfied are you with: Speed"], "How satisfied are you with", ["Price", "Speed"]),
    (["How often do you walk? At work", "How often do you walk? At home"], "How often do you walk?", ["At work", "At home"]),
    (["Trust in the police", "Trust in the courts"], "", ["Trust in the police", "Trust in the courts"]),
    (["Scale of 1 - 5", "Scale of 1 - 10"], "", ["Scale of 1 - 5", "Scale of 1 - 10"]),
    (["Age", "Sex"], "", ["Age", "Sex"]),
])
def test_what_several_labels_begin_with(labels, stem, parts):
    assert one_question(labels) == (stem, parts)


def test_a_score_at_several_times_is_not_a_question():
    assert of_one_thing(["Pain score - Before", "Pain score - After"]) == ("Pain score", ["Before", "After"])
    assert of_one_thing(["How satisfied are you with: Price", "How satisfied are you with: Speed"])[0] == ""


def test_the_question_is_told_once_over_its_grid(files):
    out = study(files).run("question_grid", vars=["a", "b", "c"])
    table = out.table("How each question was answered")
    assert table["columns"][0]["label"] == "How much do you agree?" and [r["question"] for r in table["rows"]] == ["The staff were kind", "The room was clean", "It was good value"]
    assert out.charts()[0]["title"] == "How much do you agree?"
    said = " ".join(b["text"] for b in out.result["blocks"] if b["type"] == "sentence")
    assert said.startswith("To “How much do you agree?”, “The staff were kind” had the most answers of") and said.count("How much do you agree?") == 1


@pytest.mark.parametrize("which, box", [("descriptives", "vars"), ("correlations", "vars"), ("anova_repeated", "measures"), ("friedman", "measures"), ("net_score", "vars"), ("reliability", "items")])
def test_other_analyses_call_each_line_by_what_it_asks(files, which, box):
    out = study(files).run(which, **{box: ["a", "b", "c"]})
    blocks = out.result["blocks"]
    assert not any("How much do you agree?" in b["text"] for b in blocks if b["type"] == "sentence")
    first = next(b for b in blocks if b["type"] == "table")
    assert first["footnotes"][-1] == "Each of these is a line of “How much do you agree?”."
    assert all("How much do you agree?" in c["title"] for c in out.charts())


def test_one_line_alone_keeps_its_question(files):
    said = " ".join(b["text"] for b in study(files).run("descriptives", vars=["a"]).result["blocks"] if b["type"] == "sentence")
    assert ASKED["a"] in said


def test_groups_are_compared_on_a_whole_grid_at_once(files):
    s = study(files)
    df = s.files.read_frame(s.meta).assign(Age=["Under 40", "40 to 59", "60 and over"] * 40)
    s = Study(files, df, known={k: {"label": label, "values": s.meta["variables"][i]["values"], "measure": "ordinal"} for i, (k, label) in enumerate(ASKED.items())})
    first, second = chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["a", "b", "c"], "groups": ["Age"]})[:2]
    assert (first["procedure"], second["procedure"]) == ("question_grid", "kruskal_wallis") and "refused" not in first
    assert chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["a", "b"], "groups": ["Age"]})[0]["procedure"] == "kruskal_wallis"


def test_a_grid_between_groups_first_says_whether_they_differ(files):
    s = study(files)
    df = s.files.read_frame(s.meta).assign(Age=["Under 40", "40 to 59", "60 and over"] * 40)
    known = {k: {"label": label, "values": s.meta["variables"][i]["values"], "measure": "ordinal"} for i, (k, label) in enumerate(ASKED.items())}
    df["a"] = np.where(df["Age"] == "Under 40", 1.0, 5.0)
    df["b"] = df["c"] = np.tile([1.0, 1, 1, 5, 5, 5], 20)
    told = Study(files, df, known=known).run("question_grid", {}, vars=["a", "b", "c"], by=["Age"]).plain()[0]
    assert told.startswith("The groups of Age answered “") and "differently on 1 of the 3, by more than chance would easily give. The widest gap was for “" in told and "0.0% of “Under 40”" in told
    alike = Study(files, df.assign(a=df["b"]), known=known).run("question_grid", {}, vars=["a", "b", "c"], by=["Age"]).plain()[0]
    assert alike.startswith("There is no clear sign that the groups of Age answered “") and alike.endswith("On none of the 3 is the gap between them wider than chance would easily give.")
    assert not Study(files, df, known=known).run("question_grid", {}, vars=["a", "b", "c"]).plain()


@pytest.mark.parametrize("labels, stem, parts", [
    (["Before the session, how confident were you? (1 to 10)", "After the session, how confident are you? (1 to 10)"], "How confident are you? (1 to 10)", ["Before the session", "After the session"]),
    (["How confident did you feel before the workshop?", "How confident do you feel after the workshop?"], "How confident do you feel?", ["Before the workshop", "After the workshop"]),
    (["How much do you know about cancer now?", "How much did you know about cancer before today's course?"], "How much do you know about cancer?", ["Now", "Before today's course"]),
    (["Prior to the training, I understood my role", "Following the training, I understand my role"], "I understand my role", ["Prior to the training", "Following the training"]),
    (["I felt anxious before surgery", "I felt anxious after surgery", "I felt anxious at the end of treatment"], "I felt anxious", ["Before surgery", "After surgery", "At the end of treatment"]),
    (["How safe do you feel, BEFORE the course?", "How safe do you feel, AFTER the course?"], "How safe do you feel?", ["Before the course", "After the course"]),
    (["Confidence before", "Confidence after"], "", None), (["Weight before", "Height after"], "", None), (["How often do you exercise after work?", "How often do you drink after work?"], "", None),
])
def test_a_question_asked_before_and_after(labels, stem, parts):
    assert ratings.asked_again(labels) == (stem, parts or labels)


def test_before_and_after_are_told_by_when_they_were(files):
    df = pd.DataFrame({"pre": [3, 4, 2, 5, 3, 4, 2, 3] * 5, "post": [5, 6, 4, 5, 6, 7, 3, 5] * 5})
    study = Study(files, df, known={"pre": {"label": "Before the session, how confident were you?"}, "post": {"label": "After the session, how confident are you?"}}).run("ttest_paired", first=["pre"], second=["post"])
    assert "3.25 (“Before the session”) to 5.12 (“After the session”)" in study.plain()[0]
    assert study.table("Paired statistics")["footnotes"][-1] == "Each of these is when people were asked “How confident are you?”."
