"""The same file downloaded again later (engine/later.py): what is new comes
in, what was done here is done to it too, and nothing here is lost."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tally_engine import later, project, waves
from tally_engine.datasets import Files, Problem
from tally_engine.procedures import run
from tally_engine.storage import LocalStore
from tally_engine.transforms import apply

USED = ["Bus", "Train", "Walking", "Cycle"]
SAID = ["More parking", "Later buses", "Cheaper fares", "Nothing", "Safer lanes", "Warmer waiting rooms"]


def people(n: int, seed: int = 5) -> pd.DataFrame:
    """The first n people to answer a made-up form: more of them later are the same people and then others."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        some = [u for u in USED if rng.random() < 0.45]
        rows.append({"Timestamp": pd.Timestamp("2025-11-01 09:00") + pd.Timedelta(minutes=37 * i), "Age": ["18-24", "25-44", "45-64", "65+"][rng.integers(4)],
                     "Used": ";".join(some) or None, "Happy": float(rng.integers(1, 6)), "Km": float(np.round(rng.gamma(3, 4), 1)), "Wish": SAID[rng.integers(len(SAID))] if rng.random() < 0.7 else None})
    return pd.DataFrame(rows)


@pytest.fixture()
def shelf(tmp_path):
    files = Files(LocalStore(str(tmp_path)))
    return files, lambda name, df: files.adopt(name, df.copy(), source={"kind": "upload"}, dates=True)["id"]


def change(files, i, *changes) -> None:
    for op, o in changes:
        apply(files, i, op, o)


def frame(files, i) -> pd.DataFrame:
    return files.read_frame(files.read_meta(i))


def var(files, i, name) -> dict:
    return next(v for v in files.read_meta(i)["variables"] if v["name"] == name)


WORK = [
    ("split_answers", {"vars": ["Used"]}),
    ("sort_answers", {"var": "Wish", "into": "Wish_sorted", "many": False, "categories": [{"code": 1, "label": "Getting there"}, {"code": 2, "label": "Being there"}],
                      "answers": {"more parking": [1], "later buses": [1], "safer lanes": [1], "warmer waiting rooms": [2], "nothing": [2]}}),
    ("autorecode", {"vars": ["Age"], "into": "Age_n"}),
    ("bins", {"var": "Km", "into": "Km_band", "method": "quantiles", "n": 4}),
    ("compute", {"target": "Miles", "expr": "Km / 1.609"}),
    ("missing_codes", {"items": [{"name": "Happy", "codes": [5]}]}),
    ("recode", {"vars": ["Happy"], "into": ["Glad"], "rules": [{"from": {"lo": 1, "hi": 2}, "to": 0}, {"from": {"lo": 3, "hi": 5}, "to": 1}]}),
    ("standardise", {"vars": ["Km"]}),
    ("variable", {"name": "Miles", "rename": "Distance", "label": "Miles travelled"}),
    ("delete_variables", {"vars": ["Used"]}),
    ("date_groups", {"var": "Timestamp", "into": "Came_week", "by": "week"}),
]


def test_a_later_download_gives_what_the_whole_of_it_would_have(shelf):
    files, opened = shelf
    first, second, straight = opened("week 1", people(60)), opened("week 2", people(90)), opened("straight", people(90))
    change(files, first, *WORK)
    was = frame(files, first)
    look = waves.look(files, files.read_meta(first), {"other": second, "how": "add_cases"})["later"]
    assert (look["here"], look["new"], look["changed"], look["rows"]) == (60, 30, 0, 90), look
    apply(files, first, "later", {"other": second})
    got = frame(files, first)
    # The bands are cut where they were, and everything else is as if all ninety had been there from the start.
    change(files, straight, *[(op, o) for op, o in WORK if op != "bins"])
    want = frame(files, straight)
    for n in want.columns:
        pd.testing.assert_series_equal(got[n], want[n], check_dtype=False, obj=n)
    pd.testing.assert_series_equal(got["Km_band"].iloc[:60], was["Km_band"])
    assert got["Km_band"].iloc[60:].notna().all()
    assert var(files, first, "Distance")["label"] == "Miles travelled" and var(files, first, "Happy")["missing"] == [5]
    assert "Used" not in got.columns
    assert var(files, first, "Came_week")["values"] == {"20251027": "Week of 27 Oct 2025", "20251103": "Week of 3 Nov 2025"}
    meta = files.read_meta(first)
    assert meta["sets"][0]["vars"] == [n for n in got.columns if n.startswith("Used_")]
    files.undo(first)
    pd.testing.assert_frame_equal(frame(files, first), was)


def test_an_answer_nobody_gave_before_comes_with_the_later_download(shelf):
    files, opened = shelf
    more = people(90)
    more.loc[70:, "Used"] = "Scooter;Bus"
    more.loc[75, "Age"] = "Under 18"
    first, second = opened("a", people(60)), opened("b", more)
    change(files, first, *WORK[:3])
    assert list(var(files, first, "Age_n")["values"].values())[0] == "18-24"
    said = apply(files, first, "later", {"other": second})["say"]
    got, now = frame(files, first), var(files, first, "Age_n")["values"]
    assert now == {"1": "Under 18", "2": "18-24", "3": "25-44", "4": "45-64", "5": "65+"} and got["Age_n"].iloc[75] == 1          # in its place, and the rest a place up
    assert (got["Age_n"].map({float(c): w for c, w in now.items()}) == got["Age"]).all()
    assert "Nobody had said “Under 18” in Age_n before, so the answers there are numbered again, in order." in said and "have another answer" not in said
    assert got["Used_Scooter"].iloc[70:].eq(1).all() and got["Used_Scooter"].iloc[:60].dropna().eq(0).all()
    assert "Used_Scooter" in files.read_meta(first)["sets"][0]["vars"] and "Nobody here had given this answer before: “Scooter”." in said


def test_a_whole_question_is_still_whole_when_its_result_is_run_again(shelf):
    files, opened = shelf
    more = people(90)
    more.loc[70:, "Used"] = "Scooter;Bus"
    first = opened("a", people(60))
    change(files, first, WORK[0])
    meta = files.read_meta(first)
    old = meta["sets"][0]["vars"]
    spec = {"slots": {"vars": list(old), "by": ["Age"]}, "options": {}}
    reading = run("multiple_response", spec, files, meta)["reading"]
    assert later.with_new_answers(spec, reading, meta) == spec
    apply(files, first, "later", {"other": opened("b", more)})
    meta = files.read_meta(first)
    now = later.with_new_answers(spec, reading, meta)["slots"]
    assert now == {"vars": meta["sets"][0]["vars"], "by": ["Age"]} and len(now["vars"]) == len(old) + 1
    part = {"slots": {"vars": old[:2]}, "options": {}}
    assert later.with_new_answers(part, reading, meta)["slots"] == part["slots"], "some of its answers were chosen, and stay the ones chosen"


def test_what_was_done_by_hand_stands_and_later_answers_are_taken(shelf):
    files, opened = shelf
    later_one = people(90)
    later_one.loc[3, "Happy"] = {1.0: 2.0}.get(later_one.loc[3, "Happy"], 1.0)          # somebody went back to their answers
    first, second = opened("a", people(60)), opened("b", later_one)
    change(files, first, ("cells", {"cells": [{"row": 10, "var": "Km", "value": "999"}]}), ("sort", {"by": [{"var": "Km", "dir": "desc"}]}))
    was = frame(files, first)
    assert was["Km"].iloc[0] == 999
    said = apply(files, first, "later", {"other": second})["say"]
    got = frame(files, first)
    assert len(got) == 90 and got["Km"].iloc[0] == 999 and got["Timestamp"].is_unique
    assert "1 case that was here already has another answer in b, and takes the later one." in said
    assert got.set_index("Timestamp")["Happy"].sort_index().tolist() == later_one["Happy"].tolist()
    assert "999" not in str(files.read_meta(first)["steps"]), "no answer is kept in a step's settings"


def test_cases_and_variables_only_here_stay(shelf):
    files, opened = shelf
    first, second = opened("a", people(60)), opened("b", people(90).drop(index=[2, 5]).drop(columns=["Km"]))
    change(files, first, ("compute", {"target": "Far", "expr": "Km > 10"}))
    said = apply(files, first, "later", {"other": second})["say"]
    got = frame(files, first)
    assert len(got) == 90 and got["Km"].iloc[:60].tolist() == people(60)["Km"].tolist() and got["Km"].iloc[60:].isna().all() and got["Far"].iloc[60:].isna().all()
    assert "2 cases here are not in b, and stay as they are." in said and "Km and Far have nothing for the new cases" in said


def test_other_people_and_the_same_people_asked_again_are_not_a_later_download(shelf):
    files, opened = shelf
    first = opened("a", people(60))
    others = people(90, seed=8).assign(Timestamp=lambda d: d["Timestamp"] + pd.Timedelta(days=200))
    again = people(60, seed=9)                       # the same moments, and other answers
    fixed = pd.DataFrame({"a": [1.0, 2.0] * 30, "b": [1.0, 1.0, 2.0] * 20})
    same = opened("c", fixed)
    for mine, theirs in ((first, opened("o", others)), (first, opened("again", again)), (same, opened("d", fixed.sample(frac=1, random_state=1).reset_index(drop=True)))):
        assert "later" not in waves.look(files, files.read_meta(mine), {"other": theirs, "how": "add_cases"})
        with pytest.raises(Problem, match="does not look like a later download"):
            apply(files, mine, "later", {"other": theirs})


def test_a_form_with_no_times_or_numbers_is_told_by_its_order(shelf):
    files, opened = shelf
    d = people(90)[["Age", "Happy"]]
    first, newest_first = opened("a", d.iloc[:60]), opened("b", d.iloc[::-1].reset_index(drop=True))
    assert waves.look(files, files.read_meta(first), {"other": opened("c", d), "how": "add_cases"})["later"]["new"] == 30
    # Newest first in both downloads
    top = opened("top", d.iloc[:60].iloc[::-1].reset_index(drop=True))
    assert waves.look(files, files.read_meta(top), {"other": newest_first, "how": "add_cases"})["later"]["new"] == 30


def test_nothing_new_and_a_changed_download_are_said(shelf):
    files, opened = shelf
    first, same, changed = opened("a", people(60)), opened("b", people(60)), opened("c", people(90))
    change(files, changed, ("compute", {"target": "x", "expr": "Km * 2"}))
    with pytest.raises(Problem, match="nothing new in b"):
        apply(files, first, "later", {"other": same})
    with pytest.raises(Problem, match="c has been changed since it was opened"):
        apply(files, first, "later", {"other": changed})


def test_changes_from_before_settings_were_kept_leave_the_cases_here_alone(shelf):
    files, opened = shelf
    first, second = opened("a", people(60)), opened("b", people(90))
    change(files, first, ("recode", {"vars": ["Happy"], "rules": [{"from": 1, "to": 9}, {"from": "else", "to": "copy"}]}))
    meta = files.read_meta(first)
    for s in meta["steps"]:
        s.pop("o")
    files.write_meta(meta)
    was = frame(files, first)
    said = apply(files, first, "later", {"other": second})["say"]
    pd.testing.assert_frame_equal(frame(files, first).iloc[:60], was)
    assert "Some changes to this file could not be made again." in said


def test_it_works_from_a_project_opened_again(shelf, tmp_path):
    files, opened = shelf
    first, second = opened("a", people(60)), opened("b", people(90))
    change(files, first, *WORK)
    path = str(tmp_path / "a.tally")
    project.save(files, first, path)
    back = project.open_project(files, path)["id"]
    apply(files, back, "later", {"other": second})
    apply(files, first, "later", {"other": second})
    pd.testing.assert_frame_equal(frame(files, back), frame(files, first))


def test_it_can_be_done_every_week(shelf):
    files, opened = shelf
    first = opened("a", people(30))
    change(files, first, *WORK)
    for week in (50, 70, 90):
        apply(files, first, "later", {"other": opened(f"week {week}", people(week))})
    got, want = frame(files, first), people(90)
    assert got["Happy"].tolist() == want["Happy"].tolist() and got["Used_Bus"].notna().tolist() == want["Used"].notna().tolist()
    np.testing.assert_allclose(got["ZKm"], (want["Km"] - want["Km"].mean()) / want["Km"].std())


def test_a_new_file_says_which_open_file_it_is_again(shelf):
    files, opened = shelf
    first, other = opened("a", people(60)), opened("something else", pd.DataFrame({"x": range(60)}))
    second = opened("b", people(90))
    assert later.of(files, files.read_meta(second)) is None, "nothing has been done in it that would be lost"
    change(files, first, *WORK[:2])
    assert later.of(files, files.read_meta(second)) == {"id": first, "name": "a", "here": 60, "new": 30}
    assert later.of(files, files.read_meta(other)) is None and later.of(files, files.read_meta(first)) is None
    apply(files, first, "later", {"other": second})
    assert later.of(files, files.read_meta(second)) is None, "nothing in it is new now"


def test_no_answers_are_kept_in_the_settings_of_a_step(shelf):
    files, opened = shelf
    first = opened("a", people(60))
    change(files, first, *WORK[:3], ("cells", {"cells": [{"row": 1, "var": "Wish", "value": "Ask Jo Bloggs"}]}))
    kept = str([s.get("o") for s in files.read_meta(first)["steps"]]).lower()
    assert kept.count("none") == 0 and not any(w in kept for w in ("bloggs", "more parking", "train"))


def test_copies_deleted_here_are_deleted_from_the_later_download_too(shelf):
    files, opened = shelf
    d = people(90)
    twice = pd.concat([d.iloc[:60], d.iloc[[4, 9]], d.iloc[60:], d.iloc[[70]]], ignore_index=True)
    first, second = opened("a", twice.iloc[:62]), opened("b", twice)
    change(files, first, ("clean_cases", {"what": "duplicates"}), WORK[2])
    apply(files, first, "later", {"other": second})
    got = frame(files, first)
    assert len(got) == 90 and got["Timestamp"].is_unique and got["Age_n"].notna().all()


def test_codes_and_bands_stay_as_they_were_given_week_after_week(shelf):
    files, opened = shelf
    d = people(150)
    d["Way"] = np.where(np.arange(150) % 3 == 0, "Train", "Bus")
    d.loc[45:, "Way"] = np.where(np.arange(105) % 4 == 0, "Cycle", d["Way"].iloc[45:])
    d.loc[95:, "Way"] = np.where(np.arange(55) % 5 == 0, "Aeroplane", d["Way"].iloc[95:])
    first = opened("a", d.iloc[:40])
    change(files, first, ("autorecode", {"vars": ["Way"], "into": "Way_n"}), ("syntax", {"text": "AUTORECODE Way /INTO Way_s.\nRECODE Way_s (2=1) (ELSE=0) INTO By_train."}),
           ("bins", {"var": "Km", "into": "Band", "method": "quantiles", "n": 4}), ("bins", {"var": "Km", "into": "Wide", "method": "equal_width", "n": 3}),
           ("autorecode", {"vars": ["Way"], "into": "Gone"}), ("recode", {"vars": ["Gone"], "into": ["Kept"], "rules": [{"from": 2, "to": 1}, {"from": "else", "to": 0}]}),
           ("variable", {"name": "Way_n", "rename": "How", "values": {"1": "By bus", "2": "Train"}}), ("delete_cases", {"rows": [0, 1]}))
    was = frame(files, first)
    for n in (70, 95, 130, 150):
        apply(files, first, "later", {"other": opened(f"week {n}", d.iloc[:n])})
        got = frame(files, first)
        for c in ("How", "Way_s", "Band", "Wide", "By_train", "Kept"):
            pd.testing.assert_series_equal(got[c].iloc[:38], was[c], obj=f"{c} {n}")
        for c in ("How", "Way_s"):
            words = got[c].map({float(k): v for k, v in var(files, first, c)["values"].items()}).replace("By bus", "Bus")
            assert (words == got["Way"]).all(), (c, n)
        assert (got["By_train"] == (got["Way"] == "Train")).all()
        cuts = var(files, first, "Band")["cuts"]
        assert (got["Band"] == np.searchsorted(cuts, got["Km"], "left") + 1).all()
    assert var(files, first, "How")["values"] == {"1": "By bus", "2": "Train", "3": "Cycle", "4": "Aeroplane"}


def test_what_goes_by_a_typed_value_or_by_chance_stays_for_the_cases_here(shelf):
    files, opened = shelf
    d, e = people(60), people(90)
    e.loc[7, ["Km", "Happy"]] = [99.0, 1.0]
    first, second = opened("a", d), opened("b", e)
    change(files, first, ("cells", {"cells": [{"row": 3, "var": "Km", "value": "12"}]}), ("compute", {"target": "Miles", "expr": "Km / 1.609"}), ("compute", {"target": "Group", "expr": "if(uniform() < 0.5, 1, 2)"}),
           ("standardise", {"vars": ["Miles"]}), ("compute", {"target": "Place", "expr": "rownum()"}), ("compute", {"target": "Twice", "expr": "Happy * 2"}))
    was = frame(files, first)
    say = apply(files, first, "later", {"other": second})["say"]
    got = frame(files, first)
    for n in ("Km", "Miles", "Group", "ZMiles", "Place"):
        pd.testing.assert_series_equal(got[n].iloc[:60], was[n], obj=n)
        assert got[n].iloc[60:].notna().all()
    assert got.loc[7, "Twice"] == 2.0, "what goes by nothing typed follows the later answer"
    assert "Values were typed into Km here, so it stays as it is for the cases already here: 2 of them have another in b." in say
    assert "stay as they were for the cases already here" in say and "Group" in say


def test_nothing_new_still_says_what_was_not_taken(shelf):
    files, opened = shelf
    d, e = people(60), people(60)
    e.loc[[7, 8], "Km"] = 99.0
    first, second = opened("a", d), opened("b", e)
    change(files, first, ("cells", {"cells": [{"row": 3, "var": "Km", "value": "12"}]}))
    with pytest.raises(Problem, match="nothing new in b. Values were typed into Km here.* 3 of them have another"):
        apply(files, first, "later", {"other": second})


def test_cases_deleted_by_what_cannot_be_done_again_are_said(shelf):
    files, opened = shelf
    first, second = opened("a", people(60)), opened("b", people(90))
    change(files, first, ("compute", {"target": "Draw", "expr": "rownum()"}), ("select", {"mode": "delete", "expr": "Draw > 5"}))
    say = apply(files, first, "later", {"other": second})["say"]
    assert len(frame(files, first)) == 90 and "deleted from this file in a way Tally cannot do again" in say


@pytest.mark.parametrize("typed, kept", [("TBC", 20), ("2026-02-01", 24)])
def test_a_date_that_comes_as_words_or_numbers_later_is_said_and_stops_nothing(shelf, typed, kept):
    files, add = shelf
    df = pd.DataFrame({"ID": np.arange(24) + 100, "Seen": pd.date_range("2025-03-01", periods=24).astype(str), "Score": np.arange(24) * 1.5})
    here = add("a", df.iloc[:20])
    assert var(files, here, "Seen")["type"] == "date"
    words = df.assign(Seen=[*df["Seen"][:20], *[typed] * 4])
    there = add("a", words)
    plan = later.plan(files, files.read_meta(here), files.read_meta(there))
    assert plan.new == 4 and plan.df["Seen"].notna().sum() == kept and pd.api.types.is_datetime64_any_dtype(plan.df["Seen"])
    assert any("Seen" in n for n in plan.notes) == (typed == "TBC")
    numbers = add("a", df.assign(Seen=np.arange(24) + 0.5))
    plan = later.plan(files, files.read_meta(here), files.read_meta(numbers))
    assert plan.new == 4 and plan.df["Seen"].notna().sum() == 20 and any("Seen" in n for n in plan.notes)


def test_headings_made_a_variable_are_so_in_a_later_download_after_another_change(shelf):
    """The count of rows the later download is given looked like an answer beside every heading, so none was found and nothing was said."""
    files, opened = shelf

    def budget(more):
        rows = [("Staff", None, None), ("Wages", 5200, "Ann"), ("Training", 300, "Bob"), ("Travel", 150, "Ann"),
                ("Premises", None, None), ("Rent", 2400, "Bob"), ("Heating", 610, "Cat"), ("Cleaning", 220, "Cat"), ("Repairs", 90, "Bob"), *more]
        return pd.DataFrame(rows, columns=["Item", "Cost", "Who"])

    first, second = opened("a", budget([])), opened("b", budget([("Insurance", 480, "Ann"), ("Alarm", 75, "Cat")]))
    change(files, first, ("compute", {"target": "Monthly", "expr": "Cost / 12"}), ("section_names", {"var": "Item"}))
    apply(files, first, "later", {"other": second})
    got = frame(files, first)
    assert "Staff" not in set(got["Item"]) and got.set_index("Item")["Section"].reindex(["Wages", "Rent", "Insurance", "Alarm"]).tolist() == ["Staff", "Premises", "Premises", "Premises"]


def test_a_quiz_is_marked_again_when_late_papers_come_in(shelf):
    files, opened = shelf
    people = [(f"S{i}", "ABC"[i % 3], "BAC"[i % 3], "CCA"[i % 3]) for i in range(12)]

    def quiz(more):
        return pd.DataFrame([("KEY", "A", "B", "C"), *people, *more], columns=["Student", "Q1", "Q2", "Q3"])

    first, second = opened("a", quiz([])), opened("b", quiz([("Late", "A", "B", "A")]))
    change(files, first, ("mark_answers", {}))
    apply(files, first, "later", {"other": second})
    got = frame(files, first).set_index("Student")
    assert len(got) == 13 and "KEY" not in got.index and got.loc["Late", ["Q1_right", "Q3_right", "Number_right"]].tolist() == [1, 0, 2]


def test_a_rating_nobody_had_given_takes_its_place_on_the_scale(shelf):
    """The top answer of five is 5 whichever download it came with, and not 6 for coming late, with Did not attend on the 5."""
    files, opened = shelf
    steps = ["Not at all useful", "Not so useful", "Somewhat useful", "Very useful", "Extremely useful"]
    d = people(80)
    d["Talk"] = [[*steps[:2], *steps[3:4], "Did not attend"][i % 4] for i in range(60)] + [[*steps, "Did not attend"][i % 6] for i in range(20)]
    for late, place in ((("sets", {"sets": []}), {w: i + 1.0 for i, w in enumerate(steps)}), (("recode", {"vars": ["Talk"], "into": ["Liked"], "rules": [{"from": 3, "to": 1}, {"from": "else", "to": 0}]}), None)):
        first = opened("a", d.iloc[:60])
        change(files, first, ("autorecode", {"vars": ["Talk"], "replace": True}), late)
        assert var(files, first, "Talk")["values"]["4"] == "Did not attend"
        said = apply(files, first, "later", {"other": opened("b", d)})["say"]
        got, now = frame(files, first), var(files, first, "Talk")
        assert (got["Talk"].map({float(c): w for c, w in now["values"].items()}) == d["Talk"]).all() and "have another answer" not in said
        gone = next(float(c) for c, w in now["values"].items() if w == "Did not attend")
        assert now["missing"] == [gone]
        if place:
            assert {w: float(c) for c, w in now["values"].items()} == {**place, "Did not attend": 6.0} and "numbered again, in order" in said
        else:                       # 3 was Very useful when somebody made it Liked, and is still
            assert now["values"]["3"] == "Very useful" and got["Liked"].iloc[:60].eq((d["Talk"].iloc[:60] == "Very useful").astype(float)).all() and "later changes go by the numbers" in said


def test_one_spelling_stays_the_one_it_was(shelf):
    files, opened = shelf
    d = people(60)
    d["Best"] = ["The speaker", "The speakers", "The speaker", "Lunch"] * 10 + ["The speakers"] * 20
    first = opened("a", d.iloc[:40])
    change(files, first, ("tidy_text", {"vars": ["Best"], "slips": True}))
    assert set(frame(files, first)["Best"]) == {"The speaker", "Lunch"}
    said = apply(files, first, "later", {"other": opened("b", d)})["say"]
    assert set(frame(files, first)["Best"]) == {"The speaker", "Lunch"} and "another answer" not in said


def test_a_question_worded_anew_is_the_one_it_was(shelf):
    """The people in both gave it the same answers, so the new ones' go there too, in words or numbered here."""
    files, opened = shelf
    d = people(90)
    steps = ["Poor", "Fair", "Good", "Very good"]
    d["How was the food?"] = [steps[(i * 7) % 4] for i in range(90)]
    d["Where did you hear of us?"] = [["Friend", "Poster", "Web"][(i * 5) % 3] for i in range(90)]
    e = d.rename(columns={"How was the food?": "How was the food on the day?", "Where did you hear of us?": "Where did you hear about us?"})
    e["Will you come again?"] = [None] * 60 + ["Yes", "No"] * 15
    first = opened("a", d.iloc[:60])
    food, where = (next(v["name"] for v in files.read_meta(first)["variables"] if v["name"].startswith(x)) for x in ("How", "Where"))
    change(files, first, ("autorecode", {"vars": [food], "replace": True}))
    said = apply(files, first, "later", {"other": opened("b", e)})["say"]
    got, now = frame(files, first), var(files, first, food)
    assert len(got) == 90 and got[where].tolist() == d["Where did you hear of us?"].tolist()
    assert got[food].map({float(c): w for c, w in now["values"].items()}).tolist() == d["How was the food?"].tolist()
    assert "How was the food on the day?" in said and "in other words" in said and "another answer" not in said
    assert got.filter(like="Will_you").notna().sum().tolist() == [30]
    assert not [n for n in got if "on_the_day" in n or "about_us" in n]


def test_a_heading_with_no_word_in_common_goes_by_the_answers(shelf):
    files, opened = shelf
    d = people(90).assign(Area=[["North", "South"][(i * 7 // 3) % 2] for i in range(90)], Consent=["Yes"] * 90)
    d.loc[4, "Consent"] = "No"
    first = opened("a", d.iloc[:60])
    said = apply(files, first, "later", {"other": opened("b", d.rename(columns={"Area": "Where do you live?", "Consent": "Happy to go on?"}))})["say"]
    got = frame(files, first)
    assert got["Area"].tolist() == d["Area"].tolist() and "“Where do you live?” has the answers of Area" in said
    assert got["Consent"].notna().sum() == 60, "nearly everybody said Yes to both, which tells nothing"


def test_another_question_is_not_taken_for_one_that_went(shelf):
    """What was asked in its stead has other answers from the same people, or none."""
    files, opened = shelf
    d = people(90)
    d["How was the food?"] = [["Poor", "Fair", "Good"][(i * 7) % 3] for i in range(90)]
    e = d.rename(columns={"How was the food?": "How was the room?"})
    for answers in ([["Poor", "Fair", "Good"][(i // 4) % 3] for i in range(90)], [None] * 60 + ["Good", "Poor"] * 15):
        e["How was the room?"] = answers
        first = opened("a", d.iloc[:60])
        said = apply(files, first, "later", {"other": opened("b", e)})["say"]
        got = frame(files, first)
        assert "in other words" not in said and got.filter(like="food").notna().sum().tolist() == [60]
        assert got.filter(like="room").notna().sum().tolist() == [pd.Series(answers).notna().sum()]


def test_a_question_taken_out_stops_none_of_the_rest_from_being_read(shelf):
    files, opened = shelf
    steps = ["Poor", "Fair", "Good"]
    d = people(90).assign(Food=[steps[(i * 7) % 3] for i in range(90)], Room=[steps[(i // 3) % 3] for i in range(90)])
    first = opened("a", d.iloc[:60])
    change(files, first, ("autorecode", {"vars": ["Food", "Room"], "replace": True}))
    said = apply(files, first, "later", {"other": opened("b", d.drop(columns="Food"))})["say"]
    got = frame(files, first)
    names = {float(c): w for c, w in var(files, first, "Room")["values"].items()}
    assert got["Room"].map(names).tolist() == d["Room"].tolist() and got["Food"].notna().sum() == 60 and "Food has nothing for the new cases" in said


def test_a_result_run_again_is_about_the_same_answers_when_they_are_numbered_again(shelf):
    """Ages under 18 came later and took the 1, so the two groups compared, and the population's shares, were each those of the group before."""
    files, opened = shelf
    ages = ["Under 18", "18-34", "35-54", "55 and over"]
    d = people(120)
    d["Ages"] = [ages[1 + i % 3] if i < 80 else ages[i % 4] for i in range(120)]
    d["Score"] = [float(ages.index(a) * 10 + i % 7) for i, a in enumerate(d["Ages"])]
    first = opened("a", d.iloc[:80])
    change(files, first, ("autorecode", {"vars": ["Ages"], "replace": True}))
    code = {w: c for c, w in var(files, first, "Ages")["values"].items()}
    two = {"slots": {"vars": ["Score"], "by": ["Ages"]}, "options": {"group1": code["18-34"], "group2": code["55 and over"]}}
    shares = {"slots": {"vars": ["Ages"]}, "options": {"targets": [{"vars": ["Ages"], "cells": [{"at": [code[a]], "share": s} for a, s in zip(ages[1:], (20, 30, 50))]}]}}
    was = [run(p, s, files, files.read_meta(first)) for p, s in (("ttest_independent", two), ("rake", shares))]
    apply(files, first, "later", {"other": opened("b", d)})
    meta = files.read_meta(first)
    now = {c: w for c, w in var(files, first, "Ages")["values"].items()}
    assert now["1"] == "Under 18" and now[code["18-34"]] != "18-34"
    again = later.with_new_answers(two, was[0]["reading"], meta, "ttest_independent")
    assert [now[again["options"][g]] for g in ("group1", "group2")] == ["18-34", "55 and over"] and two["options"]["group1"] == code["18-34"]
    assert "18-34" in str(run("ttest_independent", again, files, meta)["blocks"]) and "35-54" not in str(run("ttest_independent", again, files, meta)["blocks"])
    cells = later.with_new_answers(shares, was[1]["reading"], meta, "rake")["options"]["targets"][0]["cells"]
    assert [(now[c["at"][0]], c["share"]) for c in cells] == [("18-34", 20), ("35-54", 30), ("55 and over", 50)]
    assert later.with_new_answers(again, run("ttest_independent", again, files, meta)["reading"], meta, "ttest_independent") is again, "nothing has moved since"
