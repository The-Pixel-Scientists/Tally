"""Adding one file to another (waves.py): a new wave lines up by what its
answers mean, says what it could not know, and asks where only a person can
tell. Each is done in pandas and, where it is installed, in DuckDB."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import procedures, ratings, transforms, waves
from tally_engine.datasets import Problem

SAT = {"1": "Very bad", "2": "Bad", "3": "Good", "4": "Very good"}


@pytest.fixture(params=["pandas", "duckdb"])
def add(request, files, monkeypatch):
    """Adds one file to another; gives the values, the variables by name and what was said."""
    if request.param == "duckdb":
        pytest.importorskip("duckdb")
    monkeypatch.setenv("TALLY_DUCKDB", "always" if request.param == "duckdb" else "never")

    def go(here, there, known=None, known_there=None, /, meta=None, **o):
        a, b = files.create("Wave 1", pd.DataFrame(here), known, {"kind": "made"}), files.create("Wave 2", pd.DataFrame(there), known_there, {"kind": "made"})
        if meta:
            a.update(meta)
            files.write_meta(a)
        go.look = waves.look(files, a, {"other": b["id"], **o})
        out = transforms.apply(files, a["id"], "merge", {"other": b["id"], "how": "add_cases", **o})
        after = files.read_meta(a["id"])
        got = files.read_frame(after)
        return {c: [None if pd.isna(v) else v for v in got[c]] for c in got}, {v["name"]: v for v in after["variables"]}, out["say"]
    return go


def told(add):
    return " ".join(add.look["notes"])


# ---------------------------------------------------------------- answers are matched by what they mean

def test_codes_the_other_way_round_go_by_their_labels(add):
    got, info, _ = add({"sat": [1.0, 4]}, {"sat": [1.0, 2, 4]}, {"sat": {"values": SAT}}, {"sat": {"values": {"1": "Very good", "2": "good ", "3": "Bad", "4": "Very bad"}}})
    assert got["sat"] == [1, 4, 4, 3, 1] and info["sat"]["values"] == SAT
    assert "matched by their labels: sat" in told(add) and not add.look["asks"]


def test_an_answer_new_in_this_wave_is_added(add):
    got, info, _ = add({"sat": [1.0]}, {"sat": [5.0]}, {"sat": {"values": SAT}}, {"sat": {"values": {**SAT, "5": "Cannot say"}}})
    assert got["sat"] == [1, 5] and info["sat"]["values"]["5"] == "Cannot say"


def test_a_scale_with_only_its_ends_labelled(add):
    ends = {"1": "Very bad", "5": "Very good"}
    got, _, _ = add({"q": [1.0, 3], "r": [1.0, 2]}, {"q": [1.0, 2, 5], "r": [0.0, 3, 4]}, {"q": {"values": ends}, "r": {"values": ends}},
                    {"q": {"values": {"5": "Very bad", "1": "Very good"}}, "r": {"values": {"0": "Very bad", "4": "Very good"}}})
    assert got["q"] == [1, 3, 5, 4, 1] and got["r"] == [1, 2, 1, 4, 5]


def test_a_longer_scale_with_the_same_ends_is_kept_apart(add):
    got, info, _ = add({"q": [1.0, 3]}, {"q": [0.0, 6]}, {"q": {"values": {"1": "Very bad", "5": "Very good"}}}, {"q": {"values": {"0": "Very bad", "10": "Very good"}}})
    assert got == {"q": [1, 3, None, None], "q_2": [None, None, 0, 6]} and info["q_2"]["values"]["10"] == "Very good"
    assert "kept as q_2" in told(add)


def test_words_there_and_codes_here(add):
    got, info, _ = add({"sex": [1.0, 2]}, {"sex": ["male", "Female", "Other", None]}, {"sex": {"values": {"1": "Male", "2": "Female"}}})
    assert got["sex"] == [1, 2, 1, 2, 3, None] and info["sex"]["values"] == {"1": "Male", "2": "Female", "3": "Other"}
    assert info["sex"]["type"] == "number"


def test_numbers_among_the_words_are_the_numbers_they_are(add):
    here = {"q": {"values": {"1": "Very bad", "4": "Very good"}}}
    got, info, _ = add({"q": [1.0, 2, 3, 4]}, {"q": ["Very bad", "2", "3", "Very good"]}, here)
    assert got["q"] == [1, 2, 3, 4, 1, 2, 3, 4] and info["q"]["values"] == here["q"]["values"]
    got, _, _ = add({"q": [1.0, 2, 3, 4]}, {"q": ["Very bad", "7", "Very good"]}, here)
    assert got["q"][4:] == [None] * 3 and got["q_2"][4:] == ["Very bad", "7", "Very good"]


def test_codes_there_and_words_here(add):
    got, info, _ = add({"sex": ["Male", "Female"]}, {"sex": [2.0, 1, 9]}, None, {"sex": {"values": {"1": "male", "2": "female", "9": "Refused"}, "missing": [9]}})
    assert got["sex"] == ["Male", "Female", "Female", "Male", "Refused"] and info["sex"]["missing"] == ["Refused"]


def test_kinds_that_cannot_be_lined_up_are_kept_apart(add):
    got, _, _ = add({"v": [1.0, 2]}, {"v": ["a lot", "none"]})
    assert got == {"v": [1, 2, None, None], "v_2": [None, None, "a lot", "none"]} and "holds numbers here and words there" in told(add)


def test_names_that_differ_in_their_capitals_are_one_variable(add):
    got, _, _ = add({"Age": [30.0]}, {"AGE": [40.0]})
    assert got == {"Age": [30, 40]}


def test_words_spelt_with_other_capitals_are_one_answer_unless_a_person_says_not(add):
    files = ({"sex": ["Female", "Male", "Male"], "town": ["Bath", "York", None]}, {"sex": ["female", "Male", "MALE "], "town": ["Bath", "York", "Leeds"]})
    got, _, _ = add(*files)
    ask, = add.look["asks"]
    assert got["sex"] == ["Female", "Male", "Male", "Female", "Male", "Male"] and got["town"][3:] == ["Bath", "York", "Leeds"]
    assert not ask["must"] and ask["spelling"] and ask["answers"] == [{"code": "", "here": "Male", "there": "MALE "}, {"code": "", "here": "Female", "there": "female"}]
    assert "taken as the same answers: sex (“MALE ” as “Male”, “female” as “Female”)." in told(add)
    got, _, _ = add(*files, answers={"sex": "different"})
    assert got["sex"][3:] == ["female", "Male", "MALE "] and "counted as other answers: sex (“MALE ” beside “Male”" in told(add)
    got, _, _ = add(*files, answers={"sex": "apart"})
    assert got["sex_2"][3:] == ["female", "Male", "MALE "]


def test_a_word_for_no_answer_and_long_answers_keep_their_spelling(add):
    got, info, _ = add({"q": ["None", "Yes"]}, {"q": ["none", "yes"]}, None, {"q": {"missing": ["none"]}})
    assert got["q"] == ["None", "Yes", "none", "Yes"] and info["q"]["missing"] == ["none"]
    typed = [f"Comment {i}" for i in range(80)]
    got, _, _ = add({"why": typed}, {"why": [x.upper() for x in typed]})
    assert got["why"][80] == "COMMENT 0" and not add.look["asks"]


# ---------------------------------------------------------------- what only a person can say

OTHER = ({"q": [1.0, 3]}, {"q": [1.0, 3]}, {"q": {"values": {"1": "Yes", "3": "Other"}}}, {"q": {"values": {"1": "Yes", "3": "Rather not say"}}})


def test_one_code_with_two_meanings_is_asked(add, files):
    with pytest.raises(Problem, match="another label in the two files: q"):
        add(*OTHER)
    ask, = add.look["asks"]
    assert ask["must"] and ask["options"] == ["same", "different", "apart"] and ask["answers"] == [{"code": "3", "here": "Other", "there": "Rather not say"}]


@pytest.mark.parametrize("answer, q, labels", [
    ("same", [1, 3, 1, 3], {"1": "Yes", "3": "Other"}),
    ("different", [1, 3, 1, 4], {"1": "Yes", "3": "Other", "4": "Rather not say"}),
    ("apart", [1, 3, None, None], {"1": "Yes", "3": "Other"}),
])
def test_what_was_answered_is_done(add, answer, q, labels):
    got, info, _ = add(*OTHER, answers={"q": answer})
    assert got["q"] == q and info["q"]["values"] == labels
    assert (got["q_2"] == [None, None, 1, 3]) if answer == "apart" else "q_2" not in got


@pytest.mark.parametrize("marked", [{"missing_range": [90, None]}, {"missing": [100]}])
def test_an_answer_never_gets_a_code_that_means_no_answer(add, marked):
    here = {"q": {"values": {"1": "Yes", "3": "Other", "99": "Refused"}, "missing": [99], **marked}}
    got, info, _ = add({"q": [1.0, 3, 99]}, {"q": [3.0]}, here, {"q": {"values": {"3": "Never"}}}, answers={"q": "different"})
    code = got["q"][-1]
    assert info["q"]["values"][str(int(code))] == "Never" and code != 100 and code < (90 if "missing_range" in marked else 1000)


def test_the_same_answer_is_not_offered_where_the_label_is_elsewhere(add):
    """Man and Woman against Female and Man: 1 there is not Man reworded."""
    with pytest.raises(Problem):
        add({"s": [1.0, 2]}, {"s": [1.0, 2]}, {"s": {"values": {"1": "Man", "2": "Woman"}}}, {"s": {"values": {"1": "Female", "2": "Man"}}})
    assert add.look["asks"][0]["options"] == ["different", "apart"]


def test_a_question_worded_differently_is_shown_and_can_be_kept_apart(add):
    files = ({"q5": [1.0]}, {"q5": [2.0]}, {"q5": {"label": "How satisfied are you?"}}, {"q5": {"label": "How old are you?"}})
    got, _, _ = add(*files)
    ask, = add.look["asks"]
    assert got["q5"] == [1, 2] and ask["reworded"] and not ask["must"] and ask["there"] == "How old are you?"
    got, info, _ = add(*files, answers={"q5": "apart"})
    assert got == {"q5": [1, None], "q5_2": [None, 2]} and info["q5_2"]["label"] == "How old are you?"


# ---------------------------------------------------------------- no answer

def test_a_missing_code_only_the_other_file_marks(add):
    got, info, _ = add({"inc": [10.0, 20]}, {"inc": [30.0, 99]}, None, {"inc": {"missing": [99]}})
    assert info["inc"]["missing"] == [99] and got["inc"][-1] == 99


def test_a_missing_code_that_is_an_answer_here_gets_another(add):
    got, info, _ = add({"q": [9.0, 0, 10]}, {"q": [5.0, 9]}, None, {"q": {"missing": [9], "values": {"9": "Refused"}}})
    assert got["q"] == [9, 0, 10, 5, 99] and info["q"]["missing"] == [99] and info["q"]["values"] == {"99": "Refused"}, "9 here is not Refused"
    assert "9 is no answer there and an answer here" in told(add)


def test_a_missing_code_on_the_scale_nobody_here_gave_is_moved_too(add):
    got, info, _ = add({"q": [8.0, 0, 10]}, {"q": [5.0, 9]}, None, {"q": {"missing": [9]}})
    assert got["q"][-1] == 99 and info["q"]["missing"] == [99]


def test_an_answer_here_that_becomes_no_answer_is_said(add):
    known = {"q": {"values": {"1": "Yes", "9": "Don't know"}}}
    _, info, _ = add({"q": [1.0, 9]}, {"q": [1.0, 9]}, known, {"q": {**known["q"], "missing": [9]}})
    assert info["q"]["missing"] == [9] and "9 (Don't know) is an answer here and no answer there" in told(add) and "percentages change" in told(add)
    _, info, _ = add({"s": ["Yes", "Refused"]}, {"s": [1.0, 9]}, None, {"s": {"values": {"1": "Yes", "9": "Refused"}, "missing": [9]}})
    assert info["s"]["missing"] == ["Refused"] and "“Refused” is an answer here" in told(add)


def test_a_number_that_differs_only_in_its_code_for_refused(add):
    got, info, _ = add({"age": [20.0, 98]}, {"age": [45.0, 60, 99]}, {"age": {"values": {"98": "Refused"}, "missing": [98]}}, {"age": {"values": {"99": "Refused"}, "missing": [99]}})
    assert got == {"age": [20, 98, 45, 60, 98]} and info["age"]["missing"] == [98]


def test_a_missing_code_the_other_file_does_not_mark_is_said(add):
    _, info, _ = add({"age": [40.0, 99]}, {"age": [50.0, 99]}, {"age": {"missing": [99]}})
    assert info["age"]["missing"] == [99] and "In age, 99 is no answer here and an answer there" in told(add)


def test_a_range_of_missing_codes_comes_across(add):
    _, info, _ = add({"q": [1.0]}, {"q": [2.0, -8, -9]}, None, {"q": {"missing_range": [-99, -1]}})
    assert sorted(info["q"]["missing"]) == [-9, -8]


# ---------------------------------------------------------------- which wave a case came from

def test_waves_are_marked_and_a_third_joins_them(add, files):
    got, info, say = add({"a": [1.0, 2]}, {"a": [3.0]}, mark="wave", here="2024", there="2025")
    assert got["wave"] == [1, 1, 2] and info["wave"]["values"] == {"1": "2024", "2": "2025"} and info["wave"]["measure"] == "ordinal"
    assert "wave tells “2024” and “2025” apart" in say
    got, info, _ = add(got, {"a": [4.0]}, {"wave": info["wave"]}, mark="wave", there="2026")
    assert got["wave"] == [1, 1, 2, 3] and info["wave"]["values"] == {"1": "2024", "2": "2025", "3": "2026"}


def test_a_file_name_marks_a_wave_not_named(add):
    assert add({"a": [1.0]}, {"a": [3.0]}, mark="wave")[1]["wave"]["values"] == {"1": "Wave 1", "2": "Wave 2"}


def test_a_year_marks_waves_by_its_own_number(add):
    assert add({"a": [1.0, 2], "year": [2024.0, 2025]}, {"a": [3.0]}, mark="year", there="2026")[0]["year"] == [2024, 2025, 2026]
    with pytest.raises(Problem, match="give the number for the added cases, such as 2026"):
        add({"a": [1.0, 2], "year": [2024.0, 2025]}, {"a": [3.0]}, mark="year")


@pytest.mark.parametrize("o, why", [({"mark": "a"}, "already has a variable called a"), ({"mark": "2nd"}, "starts with a letter"), ({"mark": "wave", "here": "x", "there": "X "}, "different names")])
def test_a_mark_that_would_not_tell_them_apart(add, o, why):
    with pytest.raises(Problem, match=why):
        add({"a": [1.0]}, {"a": [3.0]}, **o)


# ---------------------------------------------------------------- what is said

def test_a_weight_the_added_cases_lack_is_said(add):
    add({"a": [1.0, 2], "wt": [1.0, 2]}, {"a": [3.0], "weight": [1.0]}, meta={"weight": "wt"})
    assert "Weighted results will leave them out" in told(add) and "Only in the added file, so missing for the cases here: weight" in told(add)


def test_scales_of_another_length_are_said(add):
    add({"q": [1.0, 2, 3, 4, 5] * 4}, {"q": [0.0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]})
    assert "same scale: q (1 to 5 here, 0 to 10 there)" in told(add)


def test_the_same_people_again_are_noticed(add):
    add({"id": np.arange(50.0), "a": 1.0}, {"id": np.arange(5, 55.0), "a": 2.0})
    assert "the same people asked again" in told(add)


def test_files_with_nothing_in_common(add):
    add({"a": [1.0]}, {"b": [1.0]})
    assert "no variable that lines up" in told(add)


# ---------------------------------------------------------------- variables beside these

def test_a_blank_key_matches_nothing(add):
    got, _, say = add({"id": [1.0, None, 3]}, {"id": [1.0, None], "b": [5.0, 6]}, how="add_variables", keys=["id"])
    assert got["b"] == [5, None, None] and "1 of 3 cases found a match" in say
    assert "1 case has no id" in told(add)


def test_the_same_question_again_beside_the_first(add):
    here, there = {"id": [1.0, 2], "sat": [1.0, 2]}, {"id": [2.0, 1], "sat": [4.0, 3]}
    got, info, _ = add(here, there, {"sat": {"values": SAT}}, {"sat": {"values": SAT}}, how="add_variables", keys=["id"], ending="_w2")
    assert got == {"id": [1, 2], "sat": [1, 2], "sat_w2": [3, 4]} and info["sat_w2"]["values"] == SAT
    with pytest.raises(Problem, match="give them an ending"):
        add(here, there, how="add_variables", keys=["id"])


def test_cases_that_match_twice_are_said(add):
    got, _, say = add({"id": [1.0, 2]}, {"id": [1.0, 1], "b": [5.0, 6]}, how="add_variables", keys=["id"])
    assert got["b"] == [5, 6, None] and "the file now has 3 cases" in say and add.look["rows"] == 3


def test_keys_called_and_written_differently_still_match(add, files):
    here = {"Student_number": ["001234", "000077", "004321", None], "course": ["a", "b", "c", "d"]}
    there = {"Student_No": [77.0, 1234, 999], "mark": [61.0, 48, 70]}
    got, info, say = add(here, there, how="add_variables", keys=["Student_number"], named={"Student_number": "Student_No"})
    assert got["mark"] == [48, 61, None, None]
    assert list(got) == ["Student_number", "course", "mark"] and got["Student_number"][0] == "001234"
    assert "2 of 4 cases found a match. Student_number was matched however it was written, such as 001234 and 1234." in say


def test_a_key_is_left_as_written_where_loosening_would_make_one_of_two(add):
    got, _, say = add({"code": ["007", "7", "a"]}, {"code": ["7", "A"], "b": [1.0, 2]}, how="add_variables", keys=["code"])
    assert got["b"] == [None, 1, None] and "however" not in say
    with pytest.raises(Problem, match="some of its values differ only in how they are written"):
        add({"code": ["007", "7", "a"]}, {"code": [7.0, 8], "b": [1.0, 2]}, how="add_variables", keys=["code"])


def looked(files, here: dict, there: dict, **o):
    a, b = files.create("Here", pd.DataFrame(here), {}), files.create("There", pd.DataFrame(there), {})
    return waves.look(files, files.read_meta(a["id"]), {"other": b["id"], **o})


STUDENTS = {"Student_number": [f"{i * 37:06d}" for i in range(1, 41)], "course": ["law", "history"] * 20}


def test_more_about_the_same_people_is_told_from_more_people(files):
    marks = {"Student_No": [float(i * 37) for i in range(6, 46)], "mark": [float(40 + i % 30) for i in range(40)]}
    found = looked(files, STUDENTS, marks)
    assert found["beside"] == {"key": "Student_number", "there": "Student_No"}
    asked = looked(files, STUDENTS, marks, how="add_variables", keys=["Student_number"])
    assert asked["unnamed"] == ["Student_number"] and [n["name"] for n in asked["names"]] == ["Student_No", "mark"]
    done = looked(files, STUDENTS, marks, how="add_variables", keys=["Student_number"], named={"Student_number": "Student_No"})
    assert done["notes"][0].startswith("1 variable to add from There; 35 of 40 cases found a match.")
    # a school's own figures, many pupils to each
    schools = {"School": [f"School {i}" for i in range(8)], "places": [float(100 + i) for i in range(8)]}
    assert looked(files, {"pupil": [float(i) for i in range(80)], "school": [f"school {i % 8}" for i in range(80)]}, schools)["beside"] == {"key": "school", "there": "School"}


@pytest.mark.parametrize("there", [
    {"Student_number": [f"{i * 37:06d}" for i in range(1, 41)], "course": ["law", "art"] * 20},                      # the same questions: another wave
    {"Student_No": [f"{i * 41 + 7}" for i in range(1, 41)], "mark": [float(i) for i in range(40)]},                  # nobody in both
    {"row": [float(i * 37) for i in range(1, 41)], "mark": [float(i) for i in range(40)]},                           # numbers alike by chance
])
def test_nothing_is_taken_for_a_key_that_may_not_be_one(files, there):
    assert "beside" not in looked(files, STUDENTS, there)


@pytest.mark.parametrize("names, turn", [
    (["Member survey November 2026", "Member survey October 2026"], [1, 0]), (["staff_2026-11-02", "staff_2026-10-29"], [1, 0]), (["Survey 2026", "Survey 2025"], [1, 0]),
    (["3 November 2026", "29 October 2026"], [1, 0]), (["Spring 2025", "Autumn 2024"], [1, 0]), (["Staff wave 10", "Staff wave 9"], [1, 0]), (["After the launch", "Before the launch"], [1, 0]),
    (["Jan-26", "Dec-25"], [1, 0]), (["Jan", "Dec"], None), (["Leeds", "York"], None), (["Good", "Bad"], None), (["October 2026", "2026"], None), (["results 2", "results 1"], None), (["2026", "2026 "], None),
])
def test_names_that_say_when_a_wave_was(names, turn):
    assert ratings.by_when(names) == (turn and [names[i] for i in turn])


def test_an_earlier_wave_added_to_a_later_one_comes_first(files):
    """November was open, and October was added to it: it did not go down since November."""
    one, two, three = (files.adopt(n, pd.DataFrame({"use": [x] * 30 + ["No"] * 20, "area": ["a", "b"] * 25}), {}, {"kind": "upload"}) for n, x in (("November 2026", "Yes"), ("October 2026", "No"), ("September 2026", "No")))
    made = transforms.apply(files, one["id"], "merge", {"other": two["id"], "how": "add_cases", "mark": "wave", "here": "November 2026", "there": "October 2026"})["meta"]
    wave = next(v for v in made["variables"] if v["name"] == "wave")
    assert wave["values"] == {"1": "October 2026", "2": "November 2026"} and files.read_frame(made)["wave"].tolist() == [2.0] * 50 + [1.0] * 50
    made = transforms.apply(files, one["id"], "merge", {"other": three["id"], "how": "add_cases", "mark": "wave", "there": "September 2026"})["meta"]
    table = next(b for b in procedures.run("wave_change", {"slots": {"vars": ["use"], "by": ["wave"]}}, files, made)["blocks"] if b["type"] == "table")
    assert [c["label"] for c in table["columns"][2:5]] == ["September 2026", "October 2026", "November 2026"] and table["rows"][0]["change"] == 60


FIVE = ["Not at all confident", "Slightly confident", "Moderately confident", "Very confident", "Extremely confident"]


def twice_asked(files, **after):
    """Forms of the same people before and after a course, who type their name as they please."""
    r = np.random.default_rng(8)
    who = [f"{a} {b}" for a in ("Ann", "Ben", "Cat", "Dev", "Eve", "Fay") for b in ("Lee", "Khan", "Roy", "Bell", "Shah")]
    form = lambda names, best: pd.DataFrame({"ID": range(1, len(names) + 1), "Email": "anonymous", "Name": names, "How confident are you?": [FIVE[i] for i in r.integers(0, best, len(names))], "Hours": r.integers(0, 9, len(names)).astype(float)})
    known = {"How confident are you?": {"label": "How confident are you?"}}
    a = files.adopt("before", form(who[:28], 4), known, {"kind": "upload"})
    b = files.adopt("after", form([n.lower() for n in who[4:]], 5).sample(frac=1, random_state=2).reset_index(drop=True), known, {"kind": "upload"})
    return a, b


def test_the_same_people_asked_twice_are_put_side_by_side(files):
    a, b = twice_asked(files)
    look = waves.look(files, a, {"other": b["id"], "how": "add_cases", "mark": "wave", "here": "before", "there": "after"})
    assert look["twice"] == {"key": "Name", "there": "Name", "matched": 24, "of": 26} and not any("same people" in n for n in look["notes"])
    how = {"other": b["id"], "how": "add_variables", "keys": ["Name"], "ending": "_after", "called": {"here": "before", "there": "after"}}
    notes = " ".join(waves.look(files, a, how)["notes"])
    assert "24 of 28 cases found a match" in notes and "fay bell and fay shah have no match here, so they are left out." in notes and "Left out, as every answer there is the same or blank: Email." in notes
    made = transforms.apply(files, a["id"], "merge", how)["meta"]
    asked = [v["name"] for v in made["variables"] if v["label"].startswith("How")]
    assert [next(v["label"] for v in made["variables"] if v["name"] == n) for n in asked] == ["How confident are you? (before)", "How confident are you? (after)"]
    there = files.read_frame(b).set_index("Name")[asked[0]]
    got = files.read_frame(made)
    assert [x if isinstance(x, str) else None for x in got[asked[1]]] == [there.get(n.lower()) for n in got["Name"]]


def test_what_was_done_to_the_first_answers_is_done_to_the_second(files):
    a, b = twice_asked(files)
    asked = next(v["name"] for v in a["variables"] if v["label"].startswith("How"))
    transforms.apply(files, a["id"], "autorecode", {"vars": [asked]})
    made = transforms.apply(files, a["id"], "merge", {"other": b["id"], "how": "add_variables", "keys": ["Name"], "ending": "_after", "called": {"here": "before", "there": "after"}})
    known = {v["name"]: v for v in made["meta"]["variables"]}
    both = [n for n in known if known[n]["values"]]
    assert len(both) == 2 and known[both[0]]["values"].items() <= known[both[1]]["values"].items() and "The change you made here is made to the added answers too." in made["say"]


def test_numbers_that_only_count_the_answers_are_no_people(files):
    """Microsoft Forms numbers the answers of every form from 1."""
    a, b = twice_asked(files)
    one, two = (files.adopt(n, files.read_frame(m).drop(columns="Name"), {}, {"kind": "upload"}) for n, m in (("June", a), ("July", b)))
    assert "twice" not in waves.look(files, one, {"other": two["id"], "how": "add_cases"})


@pytest.mark.parametrize("a, b, like", [
    ("jon smith", "john smith", True), ("smith, john", "john smith", True), ("j smith", "john smith", True), ("john paul smith", "john smith", True), ("catherine moss", "katherine moss", True), ("ann-marie o'neil", "ann-marie o'neill", True),
    ("ann lee", "ben lee", False), ("p101", "p102", False), ("ann lee 2", "anne lee 3", False), ("ann.lee@example.org", "ann.leee@example.org", True), ("sam", "pam", False), ("dan clark", "dan evans", False),
])
def test_names_that_may_be_one_person(a, b, like):
    assert waves._nearly(a, b) is like and waves._nearly(b, a) is like


def test_a_name_spelt_another_way_is_asked_of_and_matched_once_ticked(files):
    names = [f"{a} {b}" for a in ("Amy", "Bilal", "Cara", "Dan") for b in ("Ahmed", "Brown", "Clark", "Dean", "Evans")]
    before = files.adopt("before", pd.DataFrame({"Full name": names, "Sure": range(20)}), {}, {"kind": "upload"})
    theirs = [n.lower() if i == 3 else n for i, n in enumerate(names)]
    theirs[5], theirs[19] = "Billal Ahmed", "Zed Young"
    after = files.adopt("after", pd.DataFrame({"Full name": theirs, "Sure": range(20, 40)}), {}, {"kind": "upload"})
    ask = {"other": after["id"], "how": "add_variables", "keys": ["Full_name"], "ending": "_after"}
    found = waves.look(files, before, ask)
    assert found["near"] == [{"here": "Bilal Ahmed", "there": "Billal Ahmed"}] and "Billal Ahmed and Zed Young have no match here, so they are left out." in found["notes"]
    ticked = waves.look(files, before, ask | {"same": {"Billal Ahmed": "Bilal Ahmed"}})
    assert ticked["near"] == found["near"] and "Zed Young has no match here, so that case is left out." in ticked["notes"] and "19 of 20 cases found a match" in ticked["notes"][0]
    said = transforms.apply(files, before["id"], "merge", ask | {"same": {"Billal Ahmed": "Bilal Ahmed"}})["say"]
    assert "Taken as the same: “Billal Ahmed” as “Bilal Ahmed”." in said
    d = files.read_frame(files.read_meta(before["id"]))
    assert d.loc[d["Full_name"] == "Bilal Ahmed", "Sure_after"].tolist() == [25] and d["Sure_after"].isna().sum() == 1 and "Billal Ahmed" not in set(d["Full_name"])
