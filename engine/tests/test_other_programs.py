"""Files as survey forms and official statistics write them: headings that
name a note, the two ends of a scale under its question, and grids."""

import pytest
from tally_engine import chooser, textfiles
from tally_engine.datasets import name_and_label

pd = pytest.importorskip("pandas")


@pytest.mark.parametrize("heading, name, label", [
    ("Employment rate (%) [note 1]", "Employment_rate", "Employment rate (%)"),
    ("Pay [note 2, 3]", "Pay", ""), ("Pay [Notes 2 and note 3]", "Pay", ""),
    ("Pay [notes]", "Pay_notes", "Pay [notes]"), ("[note 1]", "note_1", "[note 1]"), ("Bank note 5", "Bank_note_5", "Bank note 5"),
])
def test_the_number_of_a_note_is_no_part_of_a_heading(heading, name, label):
    assert name_and_label(heading, set()) == (name, label)


def test_a_note_that_tells_two_columns_apart_is_kept():
    taken = set()
    assert [name_and_label(h, taken)[0] for h in ("Rate [note 1]", "Rate [note 2]")] == ["Rate", "Rate_note_2"]


@pytest.mark.parametrize("ends", ["0 - Not at all likely 10 - Extremely likely", "Not at all likely - 0 Extremely likely - 10"])
def test_what_the_ends_of_a_scale_mean_is_no_answer(ends):
    rows = [["ID", "Would you recommend us?", "Which do you use?", None], [None, ends, "Bus", "Tram"], ["1", "9", "Bus", None], ["2", "3", None, "Tram"]]
    assert textfiles.two_rows(rows)[1:] == [("Would you recommend us?",) * 2, ("Which do you use? Bus", "Which do you use?: Bus"), ("Which do you use? Tram", "Which do you use?: Tram")]


def grid(files, of):
    words = ["Poor", "Fair", "Good", "Very good", "Excellent"]
    return files.adopt("form", pd.DataFrame({name: [words[(i * (k + 2) + i // 7) % 5] for i in range(60)] for k, name in enumerate(of)}), {}, {"kind": "upload"})


def test_the_rows_of_a_grid_are_counted_and_not_asked_whether_they_agree(files):
    meta = grid(files, ["Rate the following [Food]", "Rate the following [Service]", "Rate the following [Value]"])
    names = [v["name"] for v in meta["variables"]]
    found = chooser.suggest_tried(files, meta, "repeated", {"measures": names})
    assert [s["procedure"] for s in found] == ["frequencies"] and found[0]["slots"] == {"vars": names}
    assert "ratings_as_words" in [c["kind"] for c in chooser.cautions(files, meta, "repeated", {"measures": names})]


def test_judges_named_in_brackets_are_still_judges(files):
    meta = grid(files, ["Grade [Rater 1]", "Grade [Rater 2]", "Grade [Rater 3]"])
    assert chooser.suggest_tried(files, meta, "repeated", {"measures": [v["name"] for v in meta["variables"]]})[0]["procedure"] == "agreement"
