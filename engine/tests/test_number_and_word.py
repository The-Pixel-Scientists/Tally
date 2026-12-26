"""A number and a word in one answer, 41F and SW 4; a plate reader's page; and Hours/wk."""

import pandas as pd
import pytest

from tally_engine import amounts, chooser, datasets, quality
from tally_engine.datasets import Problem
from tally_engine.transforms import apply
from tally_engine.worded import number_and_word


@pytest.mark.parametrize("label, answers, held, names, word_first", [
    ("Age/Sex", ["41F", "65 M", "70/F", "33yo M"], [(41, "F"), (65, "M"), (70, "F"), (33, "M")], ("Age", "Sex"), False),
    ("Sex/Age", ["F41", "Male, 33", "F (20)"], [(41, "F"), (33, "M"), (20, "F")], ("Age", "Sex"), True),
    ("Patient", ["41-year-old woman", "65-year-old man", "8-year-old boy"], [(41, "F"), (65, "M"), (8, "M")], ("Age", "Sex"), False),
    ("Wind", ["SW 4", "N2", "Calm", "west-north-west 5"], [(4, "SW"), (2, "N"), (0, None), (5, "WNW")], ("speed", "direction"), True),
    ("Wind", ["12 mph SW", "5 mph N", "7 mph var"], [(12, "SW"), (5, "N"), (7, "Variable")], ("speed (mph)", "direction"), False),
])
def test_both_are_read(label, answers, held, names, word_first):
    assert number_and_word(answers, label) == (dict(zip(answers, held)), names, word_first)


@pytest.mark.parametrize("label, answers", [
    ("Postcode area", ["N1", "SW4", "E17", "W1"]),                          # parts of London
    ("Age", ["12M", "18M", "24M"]),                                       # months
    ("Patient", ["M001", "F002", "M203", "F204"]),
    ("Wind", ["SW 12 mph", "N 5 knots", "E 7 mph"]),
    ("Subject", ["M01", "M02", "F01", "F02"]),
    ("Gender Pos", ["M 59", "F 3", "M 60"]),
    ("Case", ["12A", "13F", "14M", "15B"]),
])
def test_other_codes_are_not(label, answers):
    assert number_and_word(answers, label) is None


def test_the_check_gives_each_its_own_variable_and_the_guide_uses_the_right_one(study):
    s = study(pd.DataFrame({"Age_Sex": ["41F", "65M", "70F", "33M", None, "Refused"] * 5, "Wind": ["SW 4", "N 2", "Calm", *(f"{p} {i}" for p in ("E", "W", "S") for i in range(1, 10))], "Rain": range(30)}))
    finding, = [f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "number_and_word"]
    assert [v["name"] for v in finding["vars"]] == ["Age_Sex", "Wind"] and finding["vars"][0]["note"] == "such as “41F”, 41 as the age and F as the sex"
    before, = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Rain"], "groups": ["Wind"]}) if c["kind"] == "number_and_word"]
    assert before["becomes"] == "Wind_direction" and before["fix"] == {"op": "split_pair", "vars": ["Wind"]}
    made = apply(s.files, s.meta["id"], finding["fix"]["op"], finding["fix"]["args"])["meta"]
    assert [v["name"] for v in made["variables"]] == ["Age_Sex", "Age", "Sex", "Wind", "Wind_direction", "Wind_speed", "Rain"]
    df = s.files.read_frame(made)
    assert df["Age"].iloc[:4].tolist() == [41, 65, 70, 33] and df["Age"].iloc[4:6].isna().all() and df["Sex"].iloc[4:6].isna().all()
    assert df["Wind_speed"].iloc[:3].tolist() == [4, 2, 0] and pd.isna(df["Wind_direction"].iloc[2])
    assert not [f for f in quality.check(made, df)["findings"] if f["id"] == "number_and_word"]
    after, = [c for c in chooser.cautions(s.files, made, "relate", {"vars": ["Wind", "Rain"]}) if c["kind"] == "number_and_word"]
    assert after["becomes"] == "Wind_speed" and "fix" not in after


PLATE = ",".join(["", *map(str, range(1, 13))]) + "\n" + "".join(",".join([r, *(f"{i + c / 100:.2f}" for c in range(1, 13))]) + "\n" for i, r in enumerate("ABCDEFGH"))


def test_a_plate_gets_a_row_for_each_well(files, tmp_path):
    def opened(text):
        (tmp_path / "t.csv").write_text(text)
        df, known, details = datasets.read_upload(str(tmp_path / "t.csv"), "t.csv")
        return files.adopt("t", df, known, details, dates=True)

    meta = opened(PLATE)
    finding, = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "on_a_plate"]
    assert finding["title"] == "This is a plate of 96 wells, and not a row for each case"
    assert [c["kind"] for c in chooser.cautions(files, meta, "describe", {"vars": ["v1"]})] == ["on_a_plate"]
    df = files.read_frame(files.read_meta(apply(files, meta["id"], finding["fix"]["op"], finding["fix"]["args"])["new_file"]["id"]))
    assert list(df.columns) == ["Well", "Row", "Column", "Reading"] and len(df) == 96
    assert df.set_index("Well")["Reading"][["A1", "A12", "H7"]].tolist() == [0.01, 0.12, 7.07]
    for other in (PLATE.replace("\nH,", "\nZ,"), PLATE.replace(",12\n", ",Mean\n"), "\n".join(PLATE.splitlines()[:7]) + "\n"):
        meta = opened(other)
        assert not [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "on_a_plate"]
        with pytest.raises(Problem, match="no plate"):
            apply(files, meta["id"], "restructure", {"to": "wells"})


def test_hours_in_a_week_after_a_stroke_are_hours():
    hours = ["37", "37.5", "22h 12m"]
    assert amounts.read(hours, "Hours/wk") == amounts.read(hours, "Hours each week") == ({"37": 37, "37.5": 37.5, "22h 12m": 22.2}, "hours")
    assert amounts._asked_in("Age/years") == "years"


def test_right_and_left_in_logmar_are_no_march():
    from tally_engine.ratings import side_by_side
    assert side_by_side(["VA RE (logMAR)", "VA LE (logMAR)"]) and not side_by_side(["Score (Jan)", "Score (Mar)"])


def test_yes_and_how_many_are_two_things(files):
    from tally_engine.worded import number_and_word
    said = ["Yes (20)", "No", "Yes (10)", "Ex (5)", "No", "Not known", "yes 15", "No"]
    meta = files.adopt("t", pd.DataFrame({"Age": range(31, 39), "Smoker": said}), {})
    finding, = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "number_and_word"]
    assert "20 as the amount and Yes as the answer" in finding["vars"][0]["note"]
    caution, = [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["Age"], "groups": ["Smoker"]}) if c["kind"] == "number_and_word"]
    assert caution["becomes"] == "Smoker_answer"
    apply(files, meta["id"], finding["fix"]["op"], finding["fix"]["args"])
    df = files.read_frame(files.read_meta(meta["id"]))
    assert list(df.columns) == ["Age", "Smoker", "Smoker_answer", "Smoker_amount"]
    assert df["Smoker_answer"].fillna("").tolist() == ["Yes", "No", "Yes", "Ex", "No", "", "Yes", "No"] and df["Smoker_amount"].dropna().tolist() == [20, 10, 5, 15]
    assert number_and_word(["Yes - 14 units", "Yes - 6 units", "Yes 20 units", "No"], "Alcohol")[1] == ("amount (units)", "answer")
    assert number_and_word(["Yes (2019)", "Yes (2020)", "Y 2017", "N"], "Had it before")[1][0] == "year"
    for other in (["Yes (1)", "No (2)"], ["Y1", "Y2", "Y3", "No"], ["No 1", "No 2", "No 3", "No"], ["Yes 5 a day", "Yes 20 a week", "Yes 3 a day", "No"]):         # codes, years at school, numbers, two units
        assert number_and_word(other, "Smoker") is None
