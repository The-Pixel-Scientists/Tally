"""What a teacher keeps of a test: the marks for each question, over what each is out of."""

import random

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, datasets, layout, textfiles
from tally_engine.export import table_cells

HEADS = ["Pupil", "Class", "Q1a", "Q1b", "Q2", "Total"]
MARKS = ["Q1a", "Q1b", "Q2"]


def pupils(n=30):
    r = random.Random(4)
    for i in range(n):
        marks = [r.randint(0, 2), r.randint(1, 3), r.randint(0, 9)]
        yield [f"P{i + 1}", "11A" if i % 2 else "11B", *map(str, marks), str(sum(marks))]


@pytest.fixture
def read(tmp_path):
    def of(*under):
        (tmp_path / "a.csv").write_text("\n".join(",".join(x) for x in [HEADS, *under, *pupils()]) + "\n")
        (tmp_path / "a.xlsx").unlink(missing_ok=True)
        pd.DataFrame([[float(c) if c.isdigit() else c or None for c in x] for x in [*under, *pupils()]], columns=HEADS).to_excel(tmp_path / "a.xlsx", index=False)
        return [datasets.read_upload(str(tmp_path / f), f) for f in ("a.csv", "a.xlsx")]
    return of


@pytest.mark.parametrize("under", [[["", "Max mark", "2", "3", "12", "17"]], [["Marks available:", "", "2", "3", "12", "17"]], [["", "", "", "Manual Posting", "", "(read only)"], ["    Points Possible", "", "2", "3", "12", "17"]]])
def test_what_each_question_is_out_of_is_no_pupil(read, files, under):
    for df, known, _ in read(*under):
        assert len(df) == 30 and list(df.iloc[0, :2]) == ["P1", "11B"]
        meta = files.adopt("a", df, known, {"kind": "upload"}, dates=True)
        said = {v["name"]: (v["label"], v["measure"]) for v in meta["variables"]}
        assert [said[m] for m in MARKS] == [("Q1a (out of 2)", "scale"), ("Q1b (out of 3)", "scale"), ("Q2 (out of 12)", "scale")]


@pytest.mark.parametrize("under", [["", "Max mark", "1", "1", "2", "4"], ["Max", "11B", "2", "3", "7", "12"][:2] + ["", "", "5", ""], ["", "Mean mark", "2", "3", "12", "17"]])
def test_a_row_that_does_not_say_so_is_kept(read, under):
    for df, _, _ in read(under):
        assert len(df) == 31


def test_a_mark_is_set_against_the_most_it_could_be(files):
    df = pd.DataFrame({"Q1": [2, 1, 2, 2, 1, 2] * 5, "Q2": [5, 4, 6, 3, 7, 5] * 5, "Q3": [1, 2, 3, 2, 1, 3] * 5}).astype("float64")
    labels = {"Q1": {"label": "Q1 (out of 2)"}, "Q2": {"label": "Q2 /12"}, "Q3": {"label": "Q3 (out of 4)"}}
    s = Study(files, df.copy(), known=labels)
    assert [v["measure"] for v in s.meta["variables"]] == ["scale"] * 3
    r = s.run("descriptives", {"chart": True}, vars=["Q1", "Q2", "Q3"])
    table = next(b for b in r.result["blocks"] if b["type"] == "table")
    assert [row[-1] for row in table_cells(table)] == ["83.3%", "41.7%", "50.0%"]
    assert r.plain()[0] == "Set against the most each could be, the averages run from 42% for Q2 /12 to 83% for Q1 (out of 2)."
    assert [c["series"][0]["values"][0] for c in r.charts()] == [pytest.approx(83.33, abs=0.01)]
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Q1", "Q2", "Q3"]})[0]
    assert first["procedure"] == "descriptives"
    # All out of the same, or one past what it is said to be out of: the averages stand as they are.
    for other in ({"Q2": {"label": "Q2 /2"}}, {"Q1": {"label": "Q1"}}):
        s = Study(files, df.copy(), known={**labels, **other})
        assert s.run("descriptives", {}, vars=["Q1", "Q2", "Q3"]).plain()[0].startswith("On average, Q1")


def test_no_of_bags_is_a_count_and_a_few_things_are_counted_with_many(files):
    assert all(map(textfiles.a_count, ("No_of_bags\nNo. of bags", "# of visits", "Nr of errors"))) and not textfiles.a_count("There is no of late")
    r = random.Random(7)
    df = pd.DataFrame({"bottles": [r.randint(0, 60) for _ in range(48)], "cans": [r.randint(0, 40) for _ in range(48)], "wipes": [r.randint(0, 9) for _ in range(48)], "bags": [r.randint(1, 5) for _ in range(48)]}).astype("float64")
    df.loc[0] = [0, 0, 0, 1]
    s = Study(files, df, known={"bags": {"label": "No. of bags"}})
    assert [v["measure"] for v in s.meta["variables"]] == ["scale", "scale", "ordinal", "scale"]
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["bottles", "cans", "wipes"]})[0]
    assert first["procedure"] == "descriptives" and first["slots"]["vars"] == ["bottles", "cans", "wipes"]


def test_layout_says_which_row_it_left_out():
    gone, notes, units = layout.left_out(HEADS, [["", "Max mark", "2", "3", "12", "17"], *pupils()], 2)
    assert gone == {0} and units == {2: "out of 2", 3: "out of 3", 4: "out of 12", 5: "out of 17"}
    assert notes == ["Row 2 says what each mark is out of, so it is not counted as a case. The marks are in the labels."]
