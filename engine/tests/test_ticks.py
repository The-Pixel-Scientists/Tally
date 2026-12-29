# SPDX-License-Identifier: Apache-2.0
"""Questions where people choose all that apply, as Microsoft Forms, Google
Forms, SurveyMonkey and Qualtrics write them: found by the data check, and
made into a tick for each answer."""

import csv
import io
import json
import struct

import numpy as np
import openpyxl
import pandas as pd
import pyreadstat
import pytest
from conftest import Study, run_shown

from tally_engine import chooser, textfiles, ticks
from tally_engine.datasets import Problem, build_variables, read_in_pieces, read_upload
from tally_engine.quality import check
from tally_engine.transforms import apply

USED = ["Bus", "Train", "Car, or other vehicle", "Bicycle"]


def chosen(n=80, answers=USED, seed=3):
    rng = np.random.default_rng(seed)
    return [[a for a in answers if rng.random() < 0.45] for _ in range(n)]


def found(files, s, which):
    meta = files.read_meta(s.meta["id"])
    return next((f for f in check(meta, files.read_frame(meta))["findings"] if f["id"] == which), None)


def fixed(files, s, which):
    """The data check's own button pressed; the file after it, and what it said."""
    fix = found(files, s, which)["fix"]
    done = apply(files, s.meta["id"], fix["op"], json.loads(json.dumps(fix["args"])))
    meta = files.read_meta(s.meta["id"])
    return meta, files.read_frame(meta), done["say"]


@pytest.mark.parametrize("write", [
    lambda some: "".join(f"{a};" for a in some),        # Microsoft Forms
    lambda some: ", ".join(some),                       # Google Forms
    lambda some: "|".join(some),
    lambda some: "\n".join(some),
])
def test_everything_in_one_cell_becomes_a_tick_for_each_answer(files, write):
    people = chosen()
    s = Study(files, pd.DataFrame({"id": range(80), "How do you travel?": [write(p) or None for p in people]}))
    meta, d, said = fixed(files, s, "several_answers")
    [question] = meta["sets"]
    labels = {v["name"]: v["label"] for v in meta["variables"]}
    assert [labels[n] for n in question["vars"]] == USED, "in the order of the question"
    assert question["kind"] == "dichotomy" and question["counted"] == 1
    for name, answer in zip(question["vars"], USED):
        assert d[name].tolist() == pytest.approx([float(answer in p) if p else np.nan for p in people], nan_ok=True)
    none = sum(not p for p in people)
    assert f"{none} cases with no answer are missing in all of them." in said
    assert found(files, s, "several_answers") is None, "it is not asked again"
    files.undo(s.meta["id"])
    assert not files.read_meta(s.meta["id"]).get("sets") and found(files, s, "several_answers")


def test_the_question_is_offered_and_named_as_one(files):
    people = chosen(answers=["Bus", "Train", "Walking"])
    s = Study(files, pd.DataFrame({"way": [";".join(p) or None for p in people], "sex": ["a", "b"] * 40}), known={"way": {"label": "How do you travel?"}})
    meta, _, _ = fixed(files, s, "several_answers")
    vs = meta["sets"][0]["vars"]
    first = chooser.fitting(meta, "describe", {"vars": vs, "by": ["sex"]})[0]
    assert first["procedure"] == "multiple_response" and "“How do you travel?”" in first["why"]
    assert first["slots"] == {"vars": vs, "by": ["sex"]} and first["options"]["counted"] == "1"
    assert [f["procedure"] for f in chooser.fitting(meta, "describe", {"vars": vs})].count("multiple_response") == 1
    out = s.run("multiple_response", first["options"], **first["slots"]).result
    assert "How do you travel?" in [b.get("title") for b in out["blocks"]]
    assert any("For “How do you travel?”, the option chosen most often" in b.get("text", "") for b in out["blocks"])


def test_a_question_is_compared_between_groups_in_one_table(files):
    rng = np.random.default_rng(5)
    sex = np.array(["Women", "Men"] * 100)
    people = [[a for a, p in (("Bus", 0.8 if s == "Women" else 0.3), ("Train", 0.5), ("Walking", 0.5)) if rng.random() < p] for s in sex]
    s = Study(files, pd.DataFrame({"way": [";".join(p) or None for p in people], "sex": sex, "coin": rng.permutation(["Heads", "Tails"] * 100)}), known={"way": {"label": "How do you travel?"}})
    meta, d, _ = fixed(files, s, "several_answers")
    vs = meta["sets"][0]["vars"]
    for goal, roles in (("groups", {"outcome": vs, "groups": ["sex"]}), ("relate", {"vars": [*vs, "sex"]}), ("relate", {"vars": ["sex", *vs]})):
        first = chooser.fitting(meta, goal, roles)[0]
        assert first["procedure"] == "multiple_response" and first["slots"] == {"vars": vs, "by": ["sex"]} and first["options"]["letters"] == "bonferroni"
    assert "multiple_response" not in [f["procedure"] for f in chooser.fitting(meta, "relate", {"vars": vs})], "nothing to compare them by"
    said = lambda by: " ".join(b["text"] for b in s.run("multiple_response", first["options"], vars=vs, by=[by]).result["blocks"] if b["type"] == "sentence")
    took = d[d[vs].any(axis=1)].groupby("sex")[vs[0]].mean() * 100
    assert f"The groups of sex are furthest apart on “Bus”: {took['Women']:.1f}% of “Women” chose it and {took['Men']:.1f}% of “Men”, a gap wider than chance would explain." in said("sex")
    table = lambda by: next(b for b in s.run("multiple_response", first["options"], vars=vs, by=[by]).result["blocks"] if b["type"] == "table" and "each option" in b["title"])
    marks = [r for r in table("sex")["rows"] if r["stat"] == "Higher than"]
    assert marks[0]["option"] == "Bus" and "A" in marks[0].values() and len(marks) < 3, "only an option that differs has a line of letters"
    assert "stat" not in table("coin")["rows"][0] and "No group has a higher figure" in table("coin")["footnotes"][0]
    assert "No option clearly sets the groups of coin apart." in said("coin")


def test_answers_one_person_typed_are_put_together_unless_they_are_wanted(files):
    people = chosen(answers=["Bus", "Train", "Walking"])
    people[0].append("Horse")
    people[1].append("Unicycle")
    s = Study(files, pd.DataFrame({"way": [";".join(p) or None for p in people]}))
    apply(files, s.meta["id"], "split_answers", {"vars": ["way"], "rare": False})
    assert {"Horse", "Unicycle"} <= {v["label"] for v in files.read_meta(s.meta["id"])["variables"]}
    files.undo(s.meta["id"])
    meta, d, said = fixed(files, s, "several_answers")
    rest = next(v["name"] for v in meta["variables"] if v["label"] == ticks.REST)
    assert d[rest].sum() == 2 and d[rest][0] == 1 and "2 answers that one person each gave are together" in said


def test_codes_with_commas_are_answers_and_not_a_number(files):
    rng = np.random.default_rng(1)
    cells = [",".join(str(k) for k in range(1, 6) if rng.random() < 0.5) or None for _ in range(60)]
    s = Study(files, pd.DataFrame({"Q4": pd.Series(cells, dtype=object)}))
    meta, d, _ = fixed(files, s, "several_answers")
    assert [v["label"] for v in meta["variables"][1:]] == ["1", "2", "3", "4", "5"]
    assert found(files, s, "numbers_as_text") is None


@pytest.mark.parametrize("cells", [
    ["Leeds, UK", "York, UK", "Hull, UK", "Lyon, France", "Paris, France"] * 6,
    ["Smith, John", "Jones, Ann", "Patel, Asha", "Smith, Ann"] * 6,
    ["1,250", "3,400", "12,000", "1,250", "9,999"] * 6,
    ["3,5", "4,5", "2,5", "3,0", "4,0", "5,5"] * 6,
    ["It was slow, and dear", "Fine, thanks", "No, nothing", "Good, but busy", "Yes, all of it"] * 6,
    ["2025/11/01, 09:00", "2025/11/02, 09:00", "2025/11/02, 10:00"] * 6,
    ["Bus", "Train", "Car"] * 10,
    ["Very satisfied; would come again"] * 30,
    ["a, b"] * 20 + ["a"] * 20,
])
def test_text_that_only_has_commas_in_it_is_left_alone(files, cells):
    s = Study(files, pd.DataFrame({"said": cells, "id": range(len(cells))}))
    assert found(files, s, "several_answers") is None


def test_an_answer_with_a_comma_or_brackets_is_one_answer():
    assert ticks.parts_of("Bus; Other (tram; ferry);", ";") == ["Bus", "Other (tram; ferry)"]
    assert ticks.parts_of('["Bus","Train, or tram"]', ",") == ["Bus", "Train, or tram"]
    assert ticks.split_cells(["Yes, often, Post", "Yes, sometimes, Post", "Post", "Yes, often"], ",") == [["Yes, often", "Post"], ["Yes, sometimes", "Post"], ["Post"], ["Yes, often"]]
    mixes = ["Excel, Tableau, Power BI", "R, Tableau, Power BI", "Tableau, Power BI, SPSS", "Tableau, Power BI", "Excel, R, Tableau, Power BI", "Excel, Tableau, Power BI, SPSS", "R, SPSS"]
    assert ticks.split_cells(mixes, ",")[1:3] == [["R", "Tableau, Power BI"], ["Tableau, Power BI", "SPSS"]]
    assert ticks.split_cells([*mixes, "Tableau"], ",")[1] == ["R", "Tableau", "Power BI"]         # once by itself, so an answer of its own


def test_what_it_cannot_split_it_says(files):
    s = Study(files, pd.DataFrame({"way": ["Bus", "Train"] * 5, "age": range(10), "free": [f"{i}, {i + 1}, {i + 2}" + "x" * i for i in range(10)]}))
    for asked, words in [
        ({}, "Choose a question"), ({"vars": ["nope"]}, "no variable called nope"), ({"vars": ["age"]}, "does not hold text"),
        ({"vars": ["way"]}, "do not look like several"), ({"vars": ["way"], "sep": ";"}, "has semicolons in it"), ({"groups": "x", "vars": "y"}, "Choose a question"),
    ]:
        with pytest.raises(Problem, match=words):
            apply(files, s.meta["id"], "split_answers", asked)
    s = Study(files, pd.DataFrame({"way": [f"word{i};word{i % 90}" for i in range(180)]}))
    with pytest.raises(Problem, match="different answers"):
        apply(files, s.meta["id"], "split_answers", {"vars": ["way"], "sep": ";", "rare": False})


# ---------------------------------------------------------------- two rows of headings, as SurveyMonkey writes them

def monkey(n=60):
    rng = np.random.default_rng(2)
    ways = ["Email", "Phone", "Post"]
    rows = [["Respondent ID", "How satisfied are you?", "How did you reach us? Tick all that apply.", "", "", "", "How much do you agree?", "", "Anything else?"],
            ["", "Response", *ways, "Other (please specify)", "Staff were polite", "I was seen on time", "Open-Ended Response"]]
    for i in range(n):
        rows.append([str(100 + i), str(rng.integers(1, 6)), *[w if rng.random() < 0.5 else "" for w in ways], ["", "", "Fax", "Letter"][i % 4], *[["Agree", "Disagree"][rng.integers(2)] for _ in range(2)], "More, please" if i % 3 else ""])
    return rows


def as_csv(rows) -> bytes:
    f = io.StringIO()
    csv.writer(f).writerows(rows)
    return f.getvalue().encode()


def as_xlsx(rows) -> bytes:
    book, f = openpyxl.Workbook(), io.BytesIO()
    for r in rows:
        book.active.append([int(c) if c.isdigit() else c or None for c in r])
    book.save(f)
    return f.getvalue()


@pytest.mark.parametrize("name, write", [("m.csv", as_csv), ("m.xlsx", as_xlsx)])
def test_two_rows_of_headings_are_put_together(files, tmp_path, name, write):
    rows = monkey()
    (tmp_path / name).write_bytes(write(rows))
    df, known, _ = read_upload(str(tmp_path / name), name)
    assert len(df) == 60
    labels = [(known.get(c) or {}).get("label") or c for c in df.columns]
    assert labels[1:7] == ["How satisfied are you?", "How did you reach us? Tick all that apply: Email", "How did you reach us? Tick all that apply: Phone",
                           "How did you reach us? Tick all that apply: Post", "How did you reach us? Tick all that apply: Other (please specify)", "How much do you agree?: Staff were polite"]
    assert pd.api.types.is_numeric_dtype(df[df.columns[1]]), "no word from the second row is left among the answers"
    class s:
        meta = files.adopt("m", df, known)
    meta, d, said = fixed(files, s, "ticks_as_words")
    made = d[meta["sets"][0]["vars"]]
    assert meta["sets"][0]["label"] == "How did you reach us? Tick all that apply" and made.shape[1] == 4
    for i, r in enumerate(rows[2:]):
        given = [bool(c) for c in r[2:6]]
        assert made.iloc[i].tolist() == ([float(g) for g in given] if any(given) else pytest.approx([np.nan] * 4, nan_ok=True))
    assert found(files, s, "ticks_as_words") is None


@pytest.mark.parametrize("rows", [
    [["id", "q1", "note"], ["", "2", "x"], ["2", "3", ""], ["3", "1", ""]],                  # a case with no number
    [["id", "q1", ""], ["1", "2", "x"], ["2", "3", ""]],                                       # a column with no heading
    [["id", "q1", "q2"], ["", "Response", "x"], ["", "3", ""]],                               # nothing numbers the cases
    [["id", "", ""], ["", "", "x"], ["1", "3", ""]],
    [["id", "q"], ["", "Response"]],
])
def test_a_case_is_not_taken_for_headings(rows):
    assert textfiles.two_rows(rows) is None


def test_the_time_google_forms_writes_is_a_date():
    s = pd.Series([f"2025/11/{d:02d} 9:00:11 {half} {zone}" for d, half, zone in [(1, "am", "GMT"), (2, "pm", "GMT+1"), (3, "am", "GMT-5:30")]])
    got, _, _ = textfiles.dates(s)
    assert [str(x) for x in got] == ["2025-11-01 09:00:11", "2025-11-02 21:00:11", "2025-11-03 09:00:11"], "as the clock on the wall said it"

@pytest.mark.parametrize("name, write", [("m.csv", as_csv), ("m.xlsx", as_xlsx)])
def test_few_questions_over_many_answers_are_not_taken_for_a_title(tmp_path, name, write):
    ways = ["Email", "Phone", "Post", "Letter", "Text", "Fax", "Shop"]
    rows = [["Respondent ID", "How many calls did you make?", "How did you reach us?", *[""] * 6], ["", "Response", *ways]]
    rows += [[str(100 + i), str(i % 7), *[w if (i + k) % 3 else "" for k, w in enumerate(ways)]] for i in range(40)]
    assert textfiles.headings_at(rows) == 1, "the first row alone looks like one"
    (tmp_path / name).write_bytes(write(rows))
    df, known, details = read_upload(str(tmp_path / name), name)
    assert len(df) == 40 and df.shape[1] == 9 and details["notes"] == [textfiles.TWO_ROWS]
    assert [known[c]["label"] for c in df.columns[2:4]] == ["How did you reach us?: Email", "How did you reach us?: Phone"]


# ---------------------------------------------------------------- the question, once some of its answers are left out, and between groups

def test_somebody_whose_only_answer_is_left_out_still_answered(files):
    people = [["Bus", "Walking"]] + [["Bus"]] * 39 + [["Train"]] * 30 + [["Walking"]] * 30 + [[]] * 10
    s = Study(files, pd.DataFrame({"way": [";".join(p) or None for p in people], "sex": ["a", "b"] * 55}))
    apply(files, s.meta["id"], "split_answers", {"vars": ["way"], "sep": ";"})
    meta = files.read_meta(s.meta["id"])
    vs = meta["sets"][0]["vars"]
    for kept in (vs, vs[1:]):
        out = s.run("multiple_response", {"counted": "1"}, vars=kept, by=["sex"])
        rows = {r["option"]: r for r in out.tables()[0]["rows"]}
        assert rows["Train"]["pct_cases"] == pytest.approx(30.0) and "100 cases gave at least one answer; 10 gave none" in out.tables()[0]["footnotes"][0]
        assert next(r for r in out.tables()[1]["rows"] if r["option"] == "Train")["g0"] == pytest.approx(30.0), "and so between groups"
        assert 100 * run_shown(out.result["code"], files.read_frame(meta))["ticked"].mean()["way_Train"] == pytest.approx(30.0), "the short Python says the same"
        asked = s.run("multiple_response", {"counted": "1"}, vars=kept).result["r"]
        assert ("asked <-" in asked) == (kept is not vs), "and the R keeps them too"


def test_the_sentence_and_the_letters_do_not_deny_each_other(files):
    # Two groups of 100, and six options: on the first the gap has p = .02, enough for a letter on its own line and too little for six lines.
    n = 100
    d = pd.DataFrame({"sex": ["m"] * n + ["w"] * n, **{f"q{k}": [1.0] * (46 if k == 0 else 50) + [0.0] * (n - (46 if k == 0 else 50)) + [1.0] * (30 if k == 0 else 50) + [0.0] * (n - (30 if k == 0 else 50)) for k in range(5)}, "all": 1.0})
    s = Study(files, d)
    out = s.run("multiple_response", {"counted": "1", "letters": "bonferroni"}, vars=[*(f"q{k}" for k in range(5)), "all"], by=["sex"])
    said = " ".join(b["text"] for b in out.result["blocks"] if b["type"] == "sentence")
    table = out.tables()[1]
    assert [r["option"] for r in table["rows"] if r.get("stat") == "Higher than"] == ["q0"]
    assert "furthest apart on “q0”: 46.0% of “m” chose it and 30.0% of “w”. With 6 options looked at, chance alone could leave one gap as wide." in said
    assert "not adjusted for the 6 options" in " ".join(table["footnotes"])


# ---------------------------------------------------------------- the sets an SPSS file holds

def with_sets(path, text):
    """SPSS's record of multiple response sets, put before the one that ends a file's dictionary; pyreadstat reads it and cannot write it."""
    raw, body = path.read_bytes(), text.encode()
    at = raw.index(struct.pack("<ii", 999, 0))
    path.write_bytes(raw[:at] + struct.pack("<iiii", 7, 7, 1, len(body)) + body + raw[at:])


def test_the_sets_in_an_spss_file_are_kept(files, tmp_path):
    path = tmp_path / "ways.sav"
    pyreadstat.write_sav(pd.DataFrame({"To": [1.0, 0, 1], "train": [0.0, 1, 1], "first": [1.0, 2, 3], "second": [2.0, 1, 1], "a": ["Y", "N", "Y"], "b": ["N", "N", "Y"]}), str(path), column_labels={"To": "Bus"})
    with_sets(path, "$ways=D1 1 18 How do you travel? to train\n$rank=C 0  first second\n$word=D1 Y 5 Words a b\n$gone=D1 1 4 Gone train nobody\n")
    df, known, details = read_upload(str(path), "ways.sav")
    pieces = read_in_pieces(str(path), "ways.sav")
    for meta in (files.adopt("w", df, known, {"kind": "upload", **details}), files.adopt("w", pieces, pieces.known, {"kind": "upload", **pieces.details})):
        names = [v["name"] for v in meta["variables"]]
        assert meta["sets"] == [{"name": "ways", "label": "How do you travel?", "kind": "dichotomy", "vars": names[:2], "counted": 1},
                                {"name": "rank", "label": "rank", "kind": "category", "vars": names[2:4], "counted": None}]
        assert "sets" not in meta["source"]
        assert chooser.fitting(meta, "describe", {"vars": names[:2]})[0]["options"]["counted"] == "1"


# ---------------------------------------------------------------- a column for each answer, as other tools write them

WAYS = ["Bus", "Train", "Walking"]
YES_OR_NO = lambda yes, no: lambda way, took: yes if took else no       # noqa: E731
STYLES = {      # the heading of each answer's column, what a cell holds, the finding, and the question it is known by
    "LimeSurvey": (lambda k, way: f"How do you travel? [{way}]", YES_OR_NO("Yes", "No"), "ticks_apart", "How do you travel?"),
    "REDCap with labels": (lambda k, way: f"How do you travel? (choice={way})", YES_OR_NO("Checked", "Unchecked"), "ticks_apart", "How do you travel?"),
    "REDCap": (lambda k, way: f"travel___{k + 1}", YES_OR_NO("1", "0"), "ticks_apart", "travel"),
    "KoboToolbox": (lambda k, way: f"trips/travel/{way.lower()}", YES_OR_NO("1", "0"), "ticks_apart", "trips/travel"),
    "KoboToolbox with labels": (lambda k, way: f"How do you travel?/{way}", YES_OR_NO("TRUE", "FALSE"), "ticks_apart", "How do you travel?"),
    "Typeform": (lambda k, way: way, lambda way, took: way if took else "", "ticks_as_words", "Bus, Train or Walking"),
    "Qualtrics, words": (lambda k, way: f"How do you travel? - Selected Choice - {way}", lambda way, took: way if took else "", "ticks_as_words", "How do you travel?"),
    "Qualtrics, codes": (lambda k, way: f"How do you travel? - Selected Choice - {way}", lambda way, took: "1" if took else "", "ticks_as_words", "How do you travel?"),
}


@pytest.mark.parametrize("tool", STYLES)
def test_a_column_for_each_answer_becomes_one_question(files, tmp_path, tool):
    heading, cell, which, question = STYLES[tool]
    people = chosen(answers=WAYS)
    rows = [["Response", *(heading(k, w) for k, w in enumerate(WAYS)), "Age"], *([str(i), *(cell(w, w in p) for w in WAYS), "18-24" if i % 2 else "65+"] for i, p in enumerate(people))]
    (tmp_path / "x.csv").write_bytes(as_csv(rows))
    df, known, _ = read_upload(str(tmp_path / "x.csv"), "x.csv")

    class s:
        meta = files.adopt("x", df, known)
    before = len(s.meta["variables"])
    meta, d, _ = fixed(files, s, which)
    kept = meta["sets"][0]
    assert kept["label"] == question and len(kept["vars"]) == 3
    blank = "" in {cell(w, False) for w in WAYS}
    for k, w in enumerate(WAYS):
        assert d[kept["vars"][k]].tolist() == pytest.approx([np.nan if blank and not p else float(w in p) for p in people], nan_ok=True)
    label = {v["name"]: v["label"] for v in meta["variables"]}
    if tool != "REDCap":                        # which only numbers its answers
        assert [label[v].casefold() for v in kept["vars"]] == [w.casefold() for w in WAYS]
    assert (len(meta["variables"]) == before) == (cell("Bus", True) in ("1", "TRUE") and not blank), "columns of 0 and 1 are kept as they are"
    assert found(files, s, which) is None, "and it is not asked again"


def test_the_words_typed_for_other_are_a_tick_too(files):
    people = chosen(answers=WAYS)
    d = pd.DataFrame({f"q{k}": ["Yes" if w in p else "No" for p in people] for k, w in enumerate(WAYS)} | {"q3": ["By boat" if i == 3 else "Horse" if i == 5 else "Mule" if i == 7 else None for i in range(80)]})
    s = Study(files, d, known={f"q{k}": {"label": f"How? [{w}]"} for k, w in enumerate([*WAYS, "Other"])})
    meta, out, _ = fixed(files, s, "ticks_apart")
    assert out[meta["sets"][0]["vars"]].sum().tolist() == [*(sum(w in p for p in people) for w in WAYS), 3]


@pytest.mark.parametrize("columns, labels", [
    ({"a": ["Yes", "No"], "b": ["No", "Yes"]}, ["Do you smoke?", "Do you drink?"]),               # two questions
    ({"a": ["Yes", "Maybe"], "b": ["No", "Yes"]}, ["How? [Bus]", "How? [Train]"]),                 # not yes or no
    ({"a": ["Agree", "Disagree"], "b": ["Agree", "Disagree"]}, ["Views [Polite]", "Views [Quick]"]),
    ({"a": ["Yes", "Yes"], "b": ["Yes", "Yes"]}, ["How? [Bus]", "How? [Train]"]),                  # nobody said no
    ({"a": [1.0, 0.0], "b": [0.0, 1.0]}, ["Tea and/or coffee", "Bread and/or butter"]),
    ({"a": ["Yes", "No"], "b": ["1", "0"]}, ["How? [Bus]", "How? [Train]"]),                       # not said the same way
])
def test_other_yes_and_no_questions_are_left_alone(files, columns, labels):
    s = Study(files, pd.DataFrame({k: v * 30 for k, v in columns.items()}), known={k: {"label": label} for k, label in zip(columns, labels)})
    assert found(files, s, "ticks_apart") is None and found(files, s, "ticks_as_words") is None


@pytest.mark.parametrize("said, meant", [
    ("Nov 1, 2025", "2025-11-01 00:00:00"), ("November 21st, 2025 2:05 PM", "2025-11-21 14:05:00"),       # Jotform
    ("2025-11-01T10:07:00.123+01:00", "2025-11-01 10:07:00"), ("2025-11-01 10:07:00-0530", "2025-11-01 10:07:00"),       # KoboToolbox
])
def test_the_times_other_tools_write_are_dates(said, meant):
    got, _, _ = textfiles.dates(pd.Series([said] * 3))
    assert [str(x) for x in got] == [meant] * 3


def test_yes_and_no_can_be_the_answers_themselves():
    """A box each for "Yes", "No" and "Not sure", blank where not chosen, is not a yes or a no to each."""
    words = ["Yes", "No", "Not sure"]
    d = pd.DataFrame({f"q{i}": [w if (at + i) % 3 != 0 else None for at in range(30)] for i, w in enumerate(words)})
    df = ticks.split_answers({"variables": build_variables(d, {f"q{i}": {"label": f"Would you go again? - {w}"} for i, w in enumerate(words)})}, d, {"groups": [["q0", "q1", "q2"]]})["df"]
    assert [int(df[f"q{i}_tick"].sum()) for i in range(3)] == [int(d[f"q{i}"].notna().sum()) for i in range(3)]


def test_one_no_among_the_answers_is_enough_wherever_it_is():
    d = pd.DataFrame({"a": ["Yes"] * 10, "b": ["Yes"] * 10, "c": ["Yes", "No"] * 5})
    df = ticks.split_answers({"variables": build_variables(d, {n: {"label": f"Which do you use? [{w}]"} for n, w in zip("abc", ["Bus", "Train", "Walking"])})}, d, {"groups": [["a", "b", "c"]]})["df"]
    assert [df[f"{n}_tick"].mean() for n in "abc"] == [1, 1, 0.5]


def test_a_yes_or_no_left_empty_is_missing_and_not_a_no():
    d = pd.DataFrame({"a": ["Yes", "No", "Yes", None] * 5, "b": ["No", None, "Yes", None] * 5})
    df = ticks.split_answers({"variables": build_variables(d, {n: {"label": f"Do you have these? [{w}]"} for n, w in zip("ab", ["Car", "Bike"])})}, d, {"groups": [["a", "b"]]})["df"]
    assert df["b_tick"].iloc[:4].tolist()[0] == 0 and df["b_tick"].iloc[:4].isna().tolist() == [False, True, False, True]
    assert df["a_tick"].iloc[:4].isna().tolist() == [False, False, False, True]


def test_questions_in_a_kobotoolbox_group_are_not_one_question():
    def found(a, b):
        return ticks.columns_of_yes_and_no([{"name": n, "label": f"household/{w}", "type": "text"} for n, w in (("a", "electricity"), ("b", "water"))], {"a": a, "b": b})
    assert found({"yes", "no"}, {"yes", "no"}) == []
    assert found({"1", "0"}, {"1", "0"}) == [("household", ["a", "b"])] == found({"true", "false"}, {"true"})


@pytest.mark.parametrize("cells, things, first", [
    (["2 adults, 1 child", "1 adult", "2 adults and 3 children", "3 adults", "1 adult, 2 children"], {"adults", "children"}, {"adult": 2, "child": 1}),
    (["Adult x2, Child x1", "Adult x1", "Family ticket (2+2)", "Child x3"], {"Adult", "Child", "Family ticket (2+2)"}, {"adult": 2, "child": 1}),
    (["1x Tea + 2x Cake", "2 x Tea", "1x Tea, 1x Cake", "3x Cake"], {"Tea", "Cake"}, {"tea": 1, "cake": 2}),
])
def test_how_many_of_each_in_a_cell(cells, things, first):
    held, called = ticks.so_many(cells)
    assert set(called.values()) == things and held[cells[0]] == first


@pytest.mark.parametrize("cells", [
    ["2 years, 3 months", "1 year, 4 months", "3 years", "2 years"],
    ["3 March, 4 April", "5 March, 6 April", "2 March, 4 April"],
    ["12 High Street, Leeds", "3 High Street, York", "4 Park Road, York"],
    ["Email, Phone", "Email", "Phone, Post"],
    ["Band 5, Band 6", "Band 5", "Band 6, Band 7"],
])
def test_other_lists_are_not_counts(cells):
    assert ticks.so_many(cells) is None


def test_a_household_becomes_numbers(files):
    s = Study(files, pd.DataFrame({"home": ["2 adults, 1 child", "1 adult", None, "2 adults, 2 children", "3 adults"] * 6, "rent": range(30)}))
    assert found(files, s, "several_answers") is None and "2 for adults and 1 for children" in found(files, s, "counted_in_words")["vars"][0]["note"]
    meta, df, said = fixed(files, s, "counted_in_words")[:3]
    assert df["home_children"].tolist()[:2] == [1, 0] and np.isnan(df["home_in_all"][2]) and df["home_in_all"][3] == 4
    assert found(files, s, "counted_in_words") is None


def test_the_guide_goes_by_how_many_there_are_in_all(files):
    s = Study(files, pd.DataFrame({"home": ["2 adults, 1 child", "1 adult", "2 adults, 2 children", "3 adults"] * 6, "own": ["yes", "no", "no"] * 8}))
    (said,) = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["home"], "groups": ["own"]}) if c["kind"] == "counted_in_words"]
    assert said["fix"] == {"op": "split_answers", "vars": ["home"]}
    assert not any(c["kind"] == "counted_in_words" for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["own"], "groups": ["home"]}))


def test_numbers_made_already_are_used_again(files):
    s = Study(files, pd.DataFrame({"home": ["2 adults, 1 child", "1 adult", "2 adults, 2 children", "3 adults"] * 6, "own": ["yes", "no", "no"] * 8}))
    meta, _, said = fixed(files, s, "counted_in_words")[:3]
    (told,) = [c for c in chooser.cautions(files, meta, "describe", {"vars": ["home"]}) if c["kind"] == "counted_in_words"]
    assert "fix" not in told and told["fills"] == {"vars": ["home_adults", "home_children", "home_in_all"]}
