"""School grades: known by their letters, shown from A* down and numbered from U up."""
import pandas as pd
import pytest

from tally_engine import chooser, ratings, transforms

GRADES = ["A*", "A", "B", "C", "D", "E", "U"]


@pytest.mark.parametrize("best_first, asked", [
    ("A*;A;B;C;D;E;U", ""), ("A;B;C;D;F", "Final grade"), ("A;B;C;U", "gcse_maths"), ("A;B;C;D;E;F;G", "EPC rating"), ("D*;D;M;P;U", ""), ("D*D*;D*D;DD;DM;MM;MP;PP", ""), ("DDD;DDM;DMM;MMM;MMP;MPP;PPP", ""),
    ("1st;2:1;2:2;3rd;Fail", ""), ("First;Upper second;Lower second;Third", ""), ("AAA;AA;A;BBB;BB", ""),
])
def test_grades_are_known_and_run_from_the_best(best_first, asked):
    steps = tuple(best_first.split(";"))
    found = ratings.grades(steps[::-1], asked)
    assert found.steps == steps and ratings.as_asked(found, asked).steps == steps[::-1]


@pytest.mark.parametrize("words, asked", [("A;B;C;D", "School"), ("A;B;C;D;E", "Upgraded to"), ("D;M;P", ""), ("DDP;DMM;MMM;PPP", ""), ("3-;3=;3+", ""), ("Low;Medium;High", "Grade"), ("Blue;Rare;Medium;Well done", "")])
def test_letters_that_are_no_grades_are_left_alone(words, asked):
    assert ratings.grades(tuple(words.split(";")), asked) is None


def test_a_distinction_beside_a_u(files):
    assert ratings.in_order(("Distinction*", "Distinction", "Merit", "Pass", "U")).steps == ("U", "Pass", "Merit", "Distinction", "Distinction*")


def opened(files):
    f = pd.DataFrame({"Predicted": [GRADES[i % 7] for i in range(70)], "Final": [GRADES[min(6, i % 7 + i % 2)] for i in range(70)], "Mock": [float(90 - 10 * (i % 7) + i % 3) for i in range(70)], "Form": ["13A", "13B"] * 35})
    return files.adopt("exam", f, {}, {"kind": "upload"})


@pytest.mark.parametrize("goal, slots, then", [
    ("relate", {"vars": ["Predicted", "Final"]}, "correlations"), ("relate", {"vars": ["Mock", "Final"]}, "correlations"), ("repeated", {"measures": ["Predicted", "Final"]}, "wilcoxon"),
    ("groups", {"outcome": ["Final"], "groups": ["Form"]}, "mann_whitney"), ("predict", {"outcome": ["Final"], "predictors": ["Mock"]}, "regression_ordinal"),
])
def test_the_guide_offers_to_number_them_and_then_goes_by_their_order(files, goal, slots, then):
    meta = opened(files)
    one = next(c for c in chooser.cautions(files, meta, goal, slots) if c["kind"] == "order_unused")
    assert "from the lowest, U, to the highest, A*" in one["text"]
    transforms.apply(files, meta["id"], "autorecode", {k: v for k, v in one["fix"].items() if k != "op"})
    meta = files.read_meta(meta["id"])
    assert next(v for v in meta["variables"] if v["name"] == "Final")["values"]["7"] == "A*"
    assert chooser.suggest_tried(files, meta, goal, slots)[0]["procedure"] == then


def test_an_exam_not_sat_is_no_grade(files):
    meta = files.adopt("gcse", pd.DataFrame({"English grade": ["A", "B", "C", "D", "X", "E"] * 5}), {}, {"kind": "upload"})
    name = meta["variables"][0]["name"]
    said = transforms.apply(files, meta["id"], "autorecode", {"vars": [name], "replace": True})["say"]
    assert "from 1 (E) to 5 (A)" in said and "“X” comes last and counts as no answer" in said


@pytest.mark.parametrize("words, asked", [(["0", "1-2", "3-4", "5+"], "Number the bands, lowest first"), (["Would not buy", "Might buy", "Would buy"], "Number its answers, lowest first")])
def test_bands_and_what_people_would_do_run_in_order_too(files, words, asked):
    f = pd.DataFrame({"Often": [words[(i % 3 + i % 2) % len(words)] for i in range(60)], "Plan": ["Monthly", "Annual"] * 30})
    meta = files.adopt("gym", f, {}, {"kind": "upload"})
    slots = {"outcome": ["Often"], "groups": ["Plan"]}
    one = next(c for c in chooser.cautions(files, meta, "groups", slots) if c["kind"] == "order_unused")
    assert one["fix_label"] == asked
    transforms.apply(files, meta["id"], "autorecode", {k: v for k, v in one["fix"].items() if k != "op"})
    assert chooser.suggest_tried(files, files.read_meta(meta["id"]), "groups", slots)[0]["procedure"] == "mann_whitney"


def test_months_and_bands_beside_brands_are_left(files):
    f = pd.DataFrame({"Joined": ["Jan", "Feb", "Mar", "Apr"] * 15, "Often": ["0", "1-2", "3+"] * 20, "Shop": ["Leeds", "York", "Hull"] * 20})
    meta = files.adopt("shops", f, {}, {"kind": "upload"})
    kinds = lambda goal, **slots: [c["kind"] for c in chooser.cautions(files, meta, goal, slots)]
    assert "order_unused" not in kinds("groups", outcome=["Joined"], groups=["Shop"]) + kinds("relate", vars=["Often", "Shop"])
