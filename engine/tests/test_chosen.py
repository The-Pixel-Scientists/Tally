# SPDX-License-Identifier: Apache-2.0
"""The cases in use, said in words, and that the words are of the same cases."""

import pandas as pd
import pytest

from conftest import Study, data
from test_compare import KNOWN

from tally_engine import chosen, transforms

VARS = [
    {"name": "End_date", "label": "End date", "type": "date"}, {"name": "age", "label": "Age", "type": "number"}, {"name": "pay", "label": "Pay (£)", "type": "number"},
    {"name": "region", "label": "Region", "type": "number", "values": {"1": "North", "2": "South", "3": "East"}}, {"name": "status", "label": "", "type": "text"},
    {"name": "q1", "label": "How satisfied are you?", "type": "number", "values": {"4": "Fairly", "5": "Very"}}, {"name": "note", "label": "Comment", "type": "text"},
    {"name": "sample_", "label": "Random sample of 100 cases", "type": "number", "values": {"0": "Not selected", "1": "Selected"}},
    {"name": "filter_", "label": "age >= 18 (FILTER)", "type": "number", "values": {"0": "Not Selected", "1": "Selected"}},
]


@pytest.mark.parametrize("expr, words", [
    ('days_between("2026-12-29", End_date) >= 0 or missing(End_date)', "End date is 29 Dec 2026 or later, or missing"),
    ('days_between("2026-12-29", End_date) > 30', "End date is after 28 Jan 2027"),
    ('days_between(End_date, "2026-12-29") > 30', "End date is before 29 Nov 2026"),
    ('End_date < "2026-01-05"', "End date is before 5 Jan 2026"),
    ('End_date >= "2026-01-01" and End_date <= "2026-03-31"', "End date is from 1 Jan 2026 to 31 Mar 2026"),
    ('days_between("2026-01-05", End_date) < 1', "End date is 5 Jan 2026 or earlier"),
    ('(End_date >= "2026-01-01" and days_between("2026-03-31", End_date) < 1) or missing(End_date)', "End date is from 1 Jan 2026 to 31 Mar 2026, or missing"),
    ("range(age, 18, 24) or missing(age)", "Age is from 18 to 24, or missing"), ("not any(region, 1) or missing(region)", "Region is not “North”, or missing"), ('status = ""', "status is blank"),
    ("year(End_date) = 2026", "End date is in 2026"), ("month(End_date) <> 3", "End date is not in March"),
    ("age >= 18", "Age is 18 or more"), ("age < 18", "Age is under 18"), ("18 <= age", "Age is 18 or more"), ("age > -1.5", "Age is over -1.5"),
    ("age >= 18 and age <= 24", "Age is from 18 to 24"), ("18 <= age <= 24", "Age is from 18 to 24"), ("range(age, 18, 24)", "Age is from 18 to 24"),
    ("pay > 25000", "Pay (£) is over 25,000"), ("age = 1", "Age is 1"),
    ("region = 1", "Region is “North”"), ("any(region, 1, 3)", "Region is “North” or “East”"), ("region = 1 or region = 2 or region = 3", "Region is “North”, “South” or “East”"),
    ("region <> 1 and region <> 2", "Region is not “North” or “South”"), ("not any(region, 1, 2)", "Region is not “North” or “South”"), ("not (region = 1)", "Region is not “North”"),
    ('status != "Withdrawn"', "status is not “Withdrawn”"), ("not missing(age)", "Age is not missing"),
    ("q1 >= 4", "“How satisfied are you?” is “Fairly” (4) or more"),
    ('contains(note, "risk")', "Comment contains “risk”"), ('contains(note, "risk") or contains(note, "safe")', "Comment contains “risk” or “safe”"), ('not contains(note, "risk")', "Comment does not contain “risk”"),
    ("age >= 18 and region = 1", "Age is 18 or more, and Region is “North”"), ("region = 1 and age > 18", "Region is “North” and Age is over 18"),
    ("(region = 1 or region = 2) and age > 18 and not missing(pay)", "Age is over 18, Pay (£) is not missing, and Region is “North” or “South”"),
    ("any(region, 1, 2, 3) and age > 18 and not missing(pay)", "Region is “North”, “South” or “East”; Age is over 18; and Pay (£) is not missing"),
    ("region = 1 or age > 65", "Region is “North” or Age is over 65"),
    ("sample_ = 1", "Random sample of 100 cases"), ("filter_ = 1", "age >= 18"), ("sample_ = 0", "Random sample of 100 cases is “Not selected”"),
])
def test_a_condition_in_words(expr, words):
    assert chosen.in_words(expr, VARS) == words


@pytest.mark.parametrize("expr", [
    None, "", "age", "age +", "gone = 1", "age * 2 > 10", "(region = 1 or age > 65) and pay > 1", "(region = 1 and age > 65) or pay > 1", "not (18 <= age <= 24)", "age > pay", 'status > "B"',
    'End_date > "soon"', "End_date > 5", 'days_between("2026-12-29", End_date) >= 0.5', "rownum() < 5", "month(End_date) = 13", 'contains(note, "a") and contains(note, "b")', "True", "mean(age, pay) > 3",
    " or ".join(f'status = "{"x" * 40}{i}"' for i in range(20)),
])
def test_what_has_no_plain_words_is_left_as_it_is(expr):
    assert chosen.in_words(expr, VARS) is None


def test_a_result_and_the_file_say_it(study):
    study = study(data("study"), known=KNOWN)
    from tally_engine import transforms
    from tally_engine.results import context_words

    def chosen_by(expr):
        study.meta = transforms.apply(study.files, study.meta["id"], "select", {"expr": expr})["meta"]

    chosen_by("region = 1")
    r = study.run("frequencies", {}, vars=["gender"]).result
    assert r["context"]["filter"] == "region = 1" and r["context"]["filter_words"].startswith("Region")
    assert context_words(r["context"]) == f"cases selected: {r['context']['filter_words']}"
    chosen_by("region * 1 = 1")
    r = study.run("frequencies", {}, vars=["gender"]).result
    assert "filter_words" not in r["context"] and context_words(r["context"]) == "cases selected: region * 1 = 1"


@pytest.mark.parametrize("expr, boxes", [
    ("region = 1", [{"var": "region", "answers": [1]}]), ("any(region, 1, 3) or missing(region)", [{"var": "region", "missing": True, "answers": [1, 3]}]),
    ("not any(region, 1, 3)", [{"var": "region", "leave": [1, 3]}]), ("region <> 1 or missing(region)", [{"var": "region", "missing": True, "leave": [1]}]),
    ("region = 1 and age >= 18", [{"var": "region", "answers": [1]}, {"var": "age", "from": 18}]),
    ("age >= 18 and age <= 24", [{"var": "age", "from": 18, "to": 24}]), ("(age >= 18 and age <= 24) or missing(age)", [{"var": "age", "missing": True, "from": 18, "to": 24}]), ("age <= -2.5", [{"var": "age", "to": -2.5}]),
    ('End_date >= "2026-01-01" and days_between("2026-03-31", End_date) < 1', [{"var": "End_date", "from": "2026-01-01", "to": "2026-03-31"}]),
    ('days_between("2026-12-29", End_date) >= 0 or missing(End_date)', [{"var": "End_date", "missing": True, "from": "2026-12-29"}]),
    ('contains(note, "risk")', [{"var": "note", "contains": "risk"}]), ("missing(age)", [{"var": "age", "missing": True, "answers": []}]), ("not missing(age)", [{"var": "age", "leave": []}]),
    ("age > 18", None), ("region = 1 or age >= 65", None), ("(region = 1 or region = 2) and region <> 1", None), ("year(End_date) = 2026", None), ("age * 2 > 10", None), ("age", None), ("", None),
])
def test_a_condition_as_boxes_ticked(expr, boxes):
    assert chosen.picked(expr, VARS) == boxes


def test_what_choosing_cases_shows(files):
    import numpy as np
    import pandas as pd
    from conftest import Study

    from tally_engine.datasets import Problem

    d = pd.DataFrame({"Region": [1.0, 2, 2, 9, None, 1], "Pay": [10.5, 20, None, 40, 50, 60], "When": pd.to_datetime(["2026-01-05 10:30", "2026-01-05 00:00", "2026-02-01", None, "2026-03-01", "2026-04-01"], format="mixed"),
                      "Town": ["york", "Bath", None, "Bath", "Ely", "York"]})
    s = Study(files, d, known={"Region": {"values": {"1": "North", "2": "South", "9": "Refused"}, "missing": [9], "measure": "nominal"}, "Pay": {"measure": "scale"}})
    look = lambda **o: chosen.look(files, s.meta, o)  # noqa: E731
    assert look(var="Region") == {"missing": 2, "least": 1, "most": 2, "by": "answers", "answers": [{"value": 1, "label": "North", "n": 2}, {"value": 2, "label": "South", "n": 2}]}
    pay = look(var="Pay")
    assert (pay["by"], pay["least"], pay["most"], pay["missing"], len(pay["answers"])) == ("range", 10.5, 60, 1, 5)
    assert look(var="When") == {"missing": 1, "by": "range", "least": "2026-01-05", "most": "2026-04-01"}
    assert [a["value"] for a in look(var="Town")["answers"]] == ["Bath", "Ely", "york", "York"]
    # Up to the 5th takes in what happened during the 5th
    assert look(expr='days_between("2026-01-05", When) < 1') == {"n": 2, "of": 6, "words": "When is 5 Jan 2026 or earlier"}
    assert look(expr="any(Region, 1, 9)")["n"] == 2 and look(expr="not any(Region, 1) or missing(Region)")["n"] == 4 and look(expr="rownum() < 3")["n"] == 2
    for wrong in ({"expr": "Region ="}, {"expr": "Gone = 1"}, {"var": "Gone"}):
        with pytest.raises(Problem):
            look(**wrong)
    long = pd.DataFrame({"Name": [f"Person {i}" for i in range(300)], "Score": np.arange(300)})
    t = Study(files, long)
    assert chosen.look(files, t.meta, {"var": "Name"}) == {"missing": 0, "by": "contains"} and "answers" not in chosen.look(files, t.meta, {"var": "Score"})


def test_the_cases_set_aside_are_known_in_the_table(store):
    from starlette.testclient import TestClient

    from tally_engine.app import create_app

    client = TestClient(create_app(store))
    f = client.post("/files/paste", json={"text": "a\tb\n1\tx\n2\ty\n3\tz\n4\tx"}).json()["file"]
    url = f"/files/{f['id']}"
    assert "aside" not in client.get(f"{url}/rows").json()
    assert client.post(f"{url}/transform", json={"op": "select", "expr": "a >= 3"}).status_code == 200
    assert client.get(f"{url}/rows").json()["aside"] == [0, 1] and client.get(f"{url}/rows?sort=0&desc=1").json()["aside"] == [2, 3]
    assert client.get(f"{url}/rows?offset=1&limit=2").json()["aside"] == [0]
    # Those in use first, which finding goes by too
    wide = len(client.get(url).json()["file"]["variables"])
    first = client.get(f"{url}/rows?sort={wide}").json()
    assert first["case"] == [3, 4, 1, 2] and first["aside"] == [2, 3]
    assert [client.post(f"{url}/find", json={"text": "x", "sort": wide, "from": {"row": r, "column": 1}, "go": "here"}).json()["case"] for r in (0, 2)] == [4, 1]
    assert client.get(f"{url}/rows?sort={wide + 1}").status_code == 400
    assert client.post(f"{url}/choosing", json={"expr": "a = 1"}).json()["n"] == 1
    assert client.get(url).json()["file"]["filter"]["picked"] == [{"var": "a", "from": 3}]
    # What stands for no answer is changed, and the cases in use change with it
    client.post(f"{url}/transform", json={"op": "select", "expr": "a >= 2"})
    name = client.get(url).json()["file"]["variables"][0]["name"]
    client.post(f"{url}/transform", json={"op": "variable", "name": name, "missing": [4]})
    assert client.get(f"{url}/rows").json()["aside"] == [0, 3]


def test_what_a_formula_comes_to(files):
    import pandas as pd
    from conftest import Study

    from tally_engine import transforms
    from tally_engine.datasets import Problem

    s = Study(files, pd.DataFrame({"Income": [100.0, 200, None, 50], "Costs": [50.0, 0, 10, 100]}))
    assert chosen.look(files, s.meta, {"value": "Income - Costs"}) == {"missing": 1, "least": -50, "most": 200, "average": 200 / 3}
    # Nothing divided by 0 is a figure, there or in the variable made
    assert chosen.look(files, s.meta, {"value": "100 * Income / Costs"}) == {"missing": 2, "least": 50, "most": 200, "average": 125}
    made = transforms.apply(files, s.meta["id"], "compute", {"target": "share", "expr": "100 * Income / Costs"})["meta"]
    assert files.read_frame(made)["share"].notna().sum() == 2
    assert chosen.look(files, s.meta, {"value": "Costs / 0"}) == {"missing": 4}
    assert chosen.look(files, s.meta, {"value": "Income > 60"})["average"] == pytest.approx(2 / 3)
    assert chosen.look(files, s.meta, {"value": "text(Costs)"}) == {"missing": 0, "by": "contains"}
    with pytest.raises(Problem):
        chosen.look(files, s.meta, {"value": "Income -"})


def test_answers_of_several_questions_and_codes_marked_as_missing(files):
    import pandas as pd
    from conftest import Study

    from tally_engine.datasets import Problem

    s = Study(files, pd.DataFrame({"q1": [1.0, 2, 9, None], "q2": [3.0, 3, 1, 9], "Town": ["a", "B", "c", "a"]}), known={q: {"values": {"1": "No", "2": "Yes", "9": "Refused"}, "missing": [9]} for q in ("q1", "q2")})
    look = lambda **o: chosen.look(files, s.meta, o)  # noqa: E731
    assert look(var="q1", also=["q2", "Town"])["answers"] == [{"value": 1, "label": "No", "n": 2}, {"value": 2, "label": "Yes", "n": 1}, {"value": 3, "label": None, "n": 2}]
    assert [a["value"] for a in look(var="q1", also=["q2"], marked=True)["answers"]] == [1, 2, 3, 9]
    assert [a.get("already") for a in look(var="q1", also=["q2"], marked=True)["answers"]] == [None, None, None, True]
    with pytest.raises(Problem):
        look(var="q1", also=["gone"])


def test_the_bands_a_number_would_be_cut_into(files):
    import pandas as pd
    from conftest import Study

    from tally_engine.datasets import Problem

    s = Study(files, pd.DataFrame({"Age": [18.0, 24, 25, 40, 44, 45, 70, None]}))
    got = chosen.look(files, s.meta, {"bands": {"var": "Age", "method": "cutpoints", "cuts": ["24", 44]}})
    assert got == {"missing": 1, "answers": [{"value": 1, "label": "24 or less", "n": 2}, {"value": 2, "label": "25 to 44", "n": 3}, {"value": 3, "label": "45 or more", "n": 2}]}
    assert "_the_bands" not in s.files.read_frame(s.meta) and len(chosen.look(files, s.meta, {"bands": {"var": "Age", "method": "quantiles", "n": 2}})["answers"]) == 2
    with pytest.raises(Problem, match="not a number"):
        chosen.look(files, s.meta, {"bands": {"var": "Age", "method": "cutpoints", "cuts": ["old"]}})


@pytest.mark.parametrize("expr, answers, label", [
    ("pay > 25000", {"1": "Yes", "0": "No"}, "Pay (£) is over 25,000"),
    ("if(pay > 25000, 1, 0)", {"1": "Yes", "0": "No"}, "if(pay > 25000, 1, 0)"),
    ("pay * 2", {}, "pay * 2"),
    ("if(pay > 25000, 2, 0)", {}, "if(pay > 25000, 2, 0)"),
])
def test_a_condition_makes_a_yes_or_a_no(files, expr, answers, label):
    s = Study(files, pd.DataFrame({"pay": [20000.0, 30000, None, 26000]}), known={"pay": {"label": "Pay (£)"}})
    new = transforms.apply(files, s.meta["id"], "compute", {"target": "x", "expr": expr})["meta"]["variables"][-1]
    assert (new.get("values") or {}, new["label"]) == (answers, label)
    assert transforms.apply(files, s.meta["id"], "compute", {"target": "pay", "expr": "pay > 25000"})["meta"]["variables"][0].get("values") in (None, {}), "a variable that was there keeps what is said of it"


def test_a_filter_that_no_longer_works_empties_nothing_and_says_so():
    """A project saved with one (#521): the table came up grey and empty."""
    variables = [{"name": "Which_room", "type": "text", "values": {}}]
    said = chosen.as_said({"expr": 'any(Room, "Garden", "Harbour")'}, variables)
    assert "no longer works, as there is no variable called Room" in said["words"] and "picked" not in said
    assert "no longer works" not in chosen.as_said({"expr": 'any(Which_room, "Garden", "Harbour")'}, variables)["words"]
    meta = {"id": "x", "rows": 5, "variables": variables, "filter": {"expr": 'Room = "Garden"'}}

    class Shelf:
        def read_frame(self, meta, names):
            return pd.DataFrame({n: ["Garden"] * 5 for n in names})

    assert list(chosen.order(Shelf(), meta, 1)) == [0, 1, 2, 3, 4]
