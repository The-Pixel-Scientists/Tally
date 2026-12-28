"""Files as survey forms and official statistics write them: headings that
name a note, the two ends of a scale under its question, and grids."""

import pytest
from tally_engine import chooser, layout, quality, textfiles, transforms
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


@pytest.mark.parametrize("at_the_top", [True, False])
def test_a_total_with_no_word_beside_it_is_no_case(at_the_top):
    days = [[f"202601{d:02d}", way, f"{way_n + d}", f"0.{d:02d}", f"{d}"] for d in range(1, 21) for way, way_n in (("Direct", 100), ("Email", 20))]
    total = [None, None, str(sum(int(r[2]) for r in days)), "0.11", str(sum(int(r[4]) for r in days))]
    at = 0 if at_the_top else len(days)
    assert layout.not_cases([*days[:at], total, *days[at:]])[0] == [at]
    assert ("the rows under it" if at_the_top else "the rows above it") in layout.said_of([at], [], 11)[0]
    unlike = [None, None, "7", "0.11", "3"]
    assert layout.not_cases([*days[:at], unlike, *days[at:]])[0] == [], "a case with nobody's name"


def test_the_arm_given_at_the_first_visit_is_filled_in_and_that_visits_ticks_are_not(files):
    rows = [{"record_id": f"R{i}", "event": e, "sex": 1 + i % 2 if k == 0 else None, "arm": 1 + i // 3 % 3 if k == 0 else None, "dob": f"19{50 + i}-03-02" if k == 0 else None,
             "symptoms___1": i % 2 if k == 0 else None, "phq9": 20 - i % 7 - k} for i in range(20) for k, e in enumerate(("baseline", "month_3", "month_6"))]
    meta = files.adopt("trial", pd.DataFrame(rows), {}, {"kind": "upload"})
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "named_once")
    assert found["fix"]["args"] == {"vars": ["sex", "arm", "dob"], "by": "record_id"}
    transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    df = files.read_frame(files.read_meta(meta["id"]))
    assert df["arm"].notna().all() and df["symptoms___1"].isna().sum() == 40


def trial(files):
    """Forty people, three visits each, in two arms, one of which gets better by more."""
    rows = [{"record_id": f"R{i:02d}", "event": e, "arm": "Drug" if i % 2 else "Placebo", "score": 20 + i * 7 % 11 - k * (4 if i % 2 else 1) + (i * 5 + k * 3) % 4, "weight": 60 + i * 13 % 30 + (i + k * 5) % 3, "age": 30.5 + i * 7 % 41}
            for i in range(40) for k, e in enumerate(("Baseline", "Month 3", "Month 6"))]
    return files.adopt("trial", pd.DataFrame(rows), {}, {"kind": "upload"})


def asked(files, meta, goal, slots):
    return next(c for c in chooser.cautions(files, meta, goal, slots) if c.get("fix"))


def test_arms_at_each_visit_are_asked_about_with_a_row_for_each_person(files):
    meta = trial(files)
    for groups in (["arm", "event"], ["event", "arm"]):
        said = asked(files, meta, "groups", {"outcome": ["score"], "groups": groups})
        assert (said["kind"], said["goal"], said["fills"]["groups"]) == ("same_people", "repeated", ["arm"]) and "changed differently in the groups of arm" in said["text"]
    assert not [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["age"], "groups": ["arm", "event"]}) if c["kind"] == "same_people"], "the same at every visit"
    made = transforms.apply(files, meta["id"], said["fix"]["op"], {k: v for k, v in said["fix"].items() if k != "op"})
    wide = files.read_meta(made["new_file"]["id"])
    best = chooser.suggest_tried(files, wide, "repeated", said["fills"])[0]
    assert wide["rows"] == 40 and best["procedure"] == "anova_repeated", best


def test_people_are_known_by_the_name_redcap_gives_them(files):
    said = asked(files, trial(files), "groups", {"outcome": ["score"], "groups": ["arm"]})
    assert said["kind"] == "several_each" and "only 40" in said["text"]


def test_two_groupings_of_different_people_are_left_to_the_test_of_both(files):
    df = pd.DataFrame({"record_id": range(120), "arm": ["A", "B"] * 60, "event": ["One", "Two", "Three"] * 40, "score": [i * 7 % 23 for i in range(120)]})
    meta = files.adopt("apart", df, {}, {"kind": "upload"})
    assert not [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["score"], "groups": ["arm", "event"]}) if c["kind"] == "same_people"]
