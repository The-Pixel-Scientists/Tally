"""Sorting open-text answers into categories by hand (opentext.py)."""

import pandas as pd
import pytest

from tally_engine import opentext, transforms
from tally_engine.datasets import Problem, apply_missing
from tally_engine.procedures import run

WHY = ["Too expensive", "too  expensive", "Too far away", "Cost, and it is far", None, "  ", "Staff were rude", "TOO EXPENSIVE "]
CATS = [{"code": 1, "label": "Cost"}, {"code": 2, "label": "Distance"}]


@pytest.fixture
def why(files):
    return files.create("Survey", pd.DataFrame({"id": range(8), "why": WHY, "n": 1.0}), {"why": {"label": "Why did you stop?"}}, {"kind": "made"})


def sort(files, meta, answers, *, into="why_sorted", categories=CATS, **o):
    out = transforms.apply(files, meta["id"], "sort_answers", {"var": "why", "into": into, "categories": categories, "answers": answers, **o})
    after = files.read_meta(meta["id"])
    return out["say"], {v["name"]: v for v in after["variables"]}, files.read_frame(after), after


def test_answers_that_differ_only_in_capitals_and_spaces_are_one(files, why):
    out = opentext.look(files, why, {"var": "why"})
    assert [(a["text"], a["cases"]) for a in out["answers"]][0] == ("Too expensive", 3)
    assert out["cases"] == 6 and out["blank"] == 2 and out["sortings"] == [] and len(out["answers"]) == 4


def test_one_category_each(files, why):
    say, info, df, after = sort(files, why, {"too expensive": [1], "too far away": [2]})
    assert df["why_sorted"].fillna(-1).tolist() == [1, 1, 2, 99, -1, -1, 99, 1]
    v = info["why_sorted"]
    assert v["values"] == {"1": "Cost", "2": "Distance", "99": "Not sorted yet"} and v["missing"] == [99] and v["measure"] == "nominal" and v["label"] == "Why did you stop?"
    assert say == "why sorted into 2 categories, in why_sorted. 2 of 6 cases with an answer are not sorted yet and count as missing."
    assert list(df.columns) == ["id", "why", "why_sorted", "n"], "beside the answers"
    assert apply_missing(df, after)["why_sorted"].notna().sum() == 4


def test_taken_up_again_with_a_category_more(files, why):
    _, _, _, after = sort(files, why, {"too expensive": [1], "too far away": [2]})
    again = opentext.look(files, after, {"var": "why", "into": "why_sorted"})
    assert again["categories"] == CATS and {a["key"]: a["codes"] for a in again["answers"]} == {"too expensive": [1], "too far away": [2], "cost, and it is far": [], "staff were rude": []}
    given = {a["key"]: a["codes"] for a in again["answers"]} | {"staff were rude": [3], "cost, and it is far": [1]}
    say, info, df, _ = sort(files, after, given, categories=[*CATS, {"code": 3, "label": "Staff"}])
    assert "Every answer is sorted" in say and df["why_sorted"].dropna().tolist() == [1, 1, 2, 1, 3, 1]
    assert info["why_sorted"]["values"]["3"] == "Staff"


def test_as_many_categories_as_fit(files, why):
    given = {"too expensive": [1], "too far away": [2], "cost, and it is far": [1, 2]}
    _, info, df, after = sort(files, why, given, into="why_why", many=True)
    assert df["why_why_1"].fillna(-1).tolist() == [1, 1, 0, 1, -1, -1, 99, 1] and df["why_why_2"].fillna(-1).tolist() == [0, 0, 1, 1, -1, -1, 99, 0]
    assert info["why_why_1"]["label"] == "Cost" and after["sets"] == [{"name": "why_why", "label": "Why did you stop?", "kind": "dichotomy", "vars": ["why_why_1", "why_why_2"], "counted": 1}]
    again = opentext.look(files, after, {"var": "why", "into": "why_why"})
    assert again["many"] and again["categories"] == CATS and {a["key"]: a["codes"] for a in again["answers"] if a["codes"]} == given
    out = run("multiple_response", {"slots": {"vars": ["why_why_1", "why_why_2"]}, "options": {}}, files, after)
    assert next(b for b in out["blocks"] if b["type"] == "table")["rows"][0]["n"] == 4


def test_a_category_taken_out_takes_its_variable(files, why):
    _, _, _, after = sort(files, why, {"too expensive": [1], "too far away": [2]}, many=True)
    _, info, df, after = sort(files, after, {"too expensive": [1]}, categories=CATS[:1], many=True)
    assert "why_sorted_2" not in df and after["sets"] == []
    _, info, df, after = sort(files, after, {"too expensive": [1]})
    assert "why_sorted_1" not in df and "why_sorted" in df


def test_a_variable_renamed_keeps_its_sorting(files, why):
    _, _, _, after = sort(files, why, {"too expensive": [1]})
    transforms.apply(files, after["id"], "variable", {"name": "why_sorted", "rename": "reason"})
    transforms.apply(files, after["id"], "variable", {"name": "why", "rename": "words"})
    after = files.read_meta(after["id"])
    assert opentext.look(files, after, {"var": "words", "into": "reason"})["answers"][0]["codes"] == [1]


def test_cases_added_since_are_counted_as_not_in_the_sorting(files, why):
    """Every answer they give was sorted before, so there is nothing to sort, but there is something to save."""
    for many, codes in ((False, [1]), (True, [1, 2])):
        name = "many" if many else "one"
        _, _, _, after = sort(files, files.read_meta(why["id"]), {opentext.text_key(w): codes for w in WHY if w}, into=name, many=many)
        assert opentext.look(files, after, {"var": "why", "into": name})["behind"] == 0
    new = files.create("Next", pd.DataFrame({"id": [9, 10], "why": ["Too expensive", None]}), {}, {"kind": "made"})
    transforms.apply(files, why["id"], "merge", {"other": new["id"], "how": "add_cases"})
    for name in ("one", "many"):
        out = opentext.look(files, files.read_meta(why["id"]), {"var": "why", "into": name})
        assert out["behind"] == 1 and all(a["codes"] for a in out["answers"])
        sort(files, files.read_meta(why["id"]), {a["key"]: a["codes"] for a in out["answers"]}, into=name, many=out["many"])
        assert opentext.look(files, files.read_meta(why["id"]), {"var": "why", "into": name})["behind"] == 0


def test_a_new_wave_brings_answers_to_sort(files, why):
    _, _, _, after = sort(files, why, {"too expensive": [1]})
    new = files.create("Wave 2", pd.DataFrame({"id": [9.0, 10], "why": ["too expensive", "Moved house"]}), None, {"kind": "made"})
    out = transforms.apply(files, after["id"], "merge", {"other": new["id"], "how": "add_cases"})
    look = opentext.look(files, out["meta"], {"var": "why", "into": "why_sorted"})
    assert {a["key"]: (a["cases"], a["codes"]) for a in look["answers"]}["too expensive"] == (4, [1])
    from tally_engine import waves
    assert "still to be sorted: why_sorted" in " ".join(waves.look(files, after, {"other": new["id"]})["notes"])


@pytest.mark.parametrize("o, why_not", [
    ({"into": "n"}, "already a variable called n"), ({"into": "2nd"}, "starts with a letter"), ({"categories": []}, "at least one category"),
    ({"categories": [{"code": 1, "label": "Cost"}, {"code": 2, "label": "cost"}]}, "two categories called"), ({"categories": [{"code": 1, "label": " "}]}, "a name"),
    ({"categories": [{"code": 1, "label": "A"}, {"code": 1, "label": "B"}]}, "code of its own"), ({"answers": {"too far away": [1, 2]}}, "more than one category"),
])
def test_what_cannot_be_kept_is_refused(files, why, o, why_not):
    with pytest.raises(Problem, match=why_not):
        sort(files, why, **{"answers": {}, **o})


def test_numbers_are_not_sorted_here(files, why):
    with pytest.raises(Problem, match="does not hold text"):
        opentext.look(files, why, {"var": "n"})


def test_undo_takes_it_back(files, why):
    _, _, _, after = sort(files, why, {"too expensive": [1]})
    files.undo(after["id"]) if hasattr(files, "undo") else None
    assert "why_sorted" not in [v["name"] for v in files.read_meta(after["id"])["variables"]]


def test_a_marked_answer_is_no_answer(files):
    meta = files.create("S", pd.DataFrame({"why": ["Refused", "Cost"]}), {"why": {"missing": ["Refused"]}}, {"kind": "made"})
    assert [a["text"] for a in opentext.look(files, meta, {"var": "why"})["answers"]] == ["Cost"]
