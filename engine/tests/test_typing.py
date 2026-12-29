"""An empty file, and typing and pasting into the grid (#401)."""

import pandas as pd
import pytest
from conftest import Study
from test_engine import client  # noqa: F401  (client is a fixture)

from tally_engine import transforms
from tally_engine.cells import cells_of


@pytest.fixture
def new(client):
    r = client.post("/files/new")
    assert r.status_code == 200, r.text
    return f"/files/{r.json()['file']['id']}"


def put(client, url, row, column, status=200, **o):
    r = client.post(f"{url}/transform", json={"op": "cells", "at": {"row": row, "column": column}, **o})
    assert r.status_code == status, r.text
    return r.json()


def held(client, url):
    """The names, and the cases as the grid gets them."""
    file = client.get(url).json()["file"]
    return [v["name"] for v in file["variables"]], client.get(f"{url}/rows", params={"limit": 200}).json()["rows"]


def test_a_file_is_started_empty_and_filled_by_typing(client, new):
    file = client.get(new).json()["file"]
    assert (file["rows"], [v["name"] for v in file["variables"]]) == (1, ["var1"])
    assert client.get(f"{new}/check").json()["check"]["findings"] == []            # an empty page is no fault
    put(client, new, 0, 0, value="34")
    put(client, new, 0, 1, value="Women")
    said = put(client, new, 1, 0, value="51")["say"]
    assert said == "1 case added."
    assert held(client, new) == (["var1", "var2"], [[34, "Women"], [51, None]])
    for i in range(12):
        put(client, new, 2 + i, 0, value=str(20 + i))
    kinds = {v["name"]: (v["type"], v["measure"]) for v in client.get(new).json()["file"]["variables"]}
    assert kinds == {"var1": ("number", "scale"), "var2": ("text", "nominal")}         # and not what its first answer looked like
    assert client.post(f"{new}/undo").status_code == 200
    assert client.get(new).json()["file"]["rows"] == 13


def test_a_value_typed_further_on_makes_what_is_between(client, new):
    assert put(client, new, 3, 2, value="7")["say"] == "3 cases and 2 variables added."
    assert held(client, new) == (["var1", "var2", "var3"], [[None] * 3] * 3 + [[None, None, 7]])
    put(client, new, 1_000_000, 0, status=400, value="1")
    put(client, new, -1, 0, status=400, value="1")


def test_a_block_goes_in_at_a_cell_with_one_undo(client, new):
    out = put(client, new, 0, 0, text='Age\tWhere they live\tWhen\r\n34\tNorth\t24/12/2026\r\n51\t"South,\neast"\t25/12/2026\r\n\tNorth\t\r\n')
    assert out["say"] == "Pasted 3 rows of 3 columns. 2 cases and 2 variables added. The first row gave the names."
    names, rows = held(client, new)
    assert names == ["Age", "Where_they_live", "When"] and [r[:2] for r in rows] == [[34, "North"], [51, "South,\neast"], [None, "North"]]
    file = client.get(new).json()["file"]
    assert [v["type"] for v in file["variables"]] == ["number", "text", "date"] and file["variables"][1]["label"] == "Where they live"
    # On top of what is there and past its end; the kinds are now settled, so the words are values.
    out = put(client, new, 2, 0, text="60\tWest\n61\tEast\n")
    assert out["say"] == "Pasted 2 rows of 2 columns. 1 case added."
    assert [r[:2] for r in held(client, new)[1]] == [[34, "North"], [51, "South,\neast"], [60, "West"], [61, "East"]]
    client.post(f"{new}/undo")
    client.post(f"{new}/undo")
    assert held(client, new) == (["var1"], [[None]])


def test_a_block_that_does_not_fit_changes_nothing(client, new):
    put(client, new, 0, 0, text="1\n2\n3")
    before = held(client, new)
    assert put(client, new, 1, 0, status=400, text="4\nfive\n")["error"] == "Case 3: var1 holds numbers; “five” is not one."
    put(client, new, 0, 0, status=400, text="\n\n")
    assert held(client, new) == before


def test_a_label_stands_for_its_code(client, new):
    put(client, new, 0, 0, text="1\n2\n1")
    client.post(f"{new}/transform", json={"op": "variable", "name": "var1", "values": {"1": "Yes", "2": "No"}})
    put(client, new, 3, 0, text="no\n2\n")
    assert [r[0] for r in held(client, new)[1]] == [1, 2, 1, 2, 2]
    client.post(f"{new}/transform", json={"op": "cells", "cells": [{"row": 0, "var": "var1", "value": "No"}]})
    assert held(client, new)[1][0] == [2]


def test_words_that_could_be_answers_are_not_taken_for_names(client, new):
    put(client, new, 0, 0, text="Anna\tLeeds\nBob\tYork\nCath\tHull")
    names, rows = held(client, new)
    assert names == ["var1", "var2"] and rows[0] == ["Anna", "Leeds"]


def test_labels_given_before_the_answers_are_kept(client, new):
    client.post(f"{new}/transform", json={"op": "variable", "name": "var1", "values": {"1": "Yes", "2": "No"}, "label": "Do you own a car?"})
    put(client, new, 0, 0, text="Yes\n2\n")
    v = client.get(new).json()["file"]["variables"][0]
    assert v["values"] == {"1": "Yes", "2": "No"} and v["label"] == "Do you own a car?" and [r[0] for r in held(client, new)[1]] == [1, 2]


def test_a_survey_that_was_opened_grows_the_same_way(client):
    url = f"/files/{client.post('/files/paste', json={'text': 'q1\tq2\n1\tred\n2\tblue\n5\tred'}).json()['file']['id']}"
    measure = client.get(url).json()["file"]["variables"][0]["measure"]
    assert put(client, url, 3, 1, value="green")["say"] == "1 case added."
    assert put(client, url, 0, 2, text="10\n20\n30\n40")["say"] == "Pasted 4 rows of 1 column. 1 variable added."
    assert held(client, url) == (["q1", "q2", "var1"], [[1, "red", 10], [2, "blue", 20], [5, "red", 30], [None, "green", 40]])
    assert client.get(url).json()["file"]["variables"][0]["measure"] == measure


def test_cells_are_read_as_a_spreadsheet_copies_them():
    assert cells_of('a\t"b\tc"\n\t\nd\n') == [["a", "b\tc"], ["", ""], ["d"]]
    assert cells_of("one, two") == [["one, two"]] and cells_of(" \n") == []


def test_true_typed_for_one_case_is_true_of_that_case_alone(client):
    fid = client.post("/files/paste", json={"text": "n\n" + "\n".join(map(str, range(20))), "name": "longer"}).json()["file"]["id"]
    put(client, f"/files/{fid}", 3, 1, value="TRUE")
    names, rows = held(client, f"/files/{fid}")
    assert [r[1] for r in rows] == [None] * 3 + [1.0] + [None] * 16


def test_what_was_said_of_a_variable_before_it_held_anything_stays(client, new):
    client.post(f"{new}/transform", json={"op": "variable", "name": "var1", "missing": [99]})
    for row, value in enumerate(["99", "4", "5"]):
        put(client, new, row, 0, value=value)
    var = client.get(new).json()["file"]["variables"][0]
    assert (var["missing"], var["stats"]["said"]["valid"]) == ([99.0], 2)
    put(client, new, 0, 1, value="7")
    client.post(f"{new}/transform", json={"op": "cells", "cells": [{"row": 0, "var": "var2", "value": ""}]})
    client.post(f"{new}/transform", json={"op": "variable", "name": "var2", "measure": "scale"})
    put(client, new, 0, 1, value="2")
    assert client.get(new).json()["file"]["variables"][1]["measure"] == "scale"


def test_a_column_is_named_from_its_heading(client, new):
    """Issue 414: over the name there, or over an empty column, which makes it."""
    def head(column, name, status=200):
        r = client.post(f"{new}/transform", json={"op": "cells", "heading": {"column": column, "name": name}})
        assert r.status_code == status, r.text
        return r.json()

    assert head(0, "age")["say"] == "var1 renamed age."
    assert head(2, "How often do you go out?")["say"] == "How_often_do_you_go_out added. Your words are its label."
    names, rows = held(client, new)
    assert names == ["age", "var1", "How_often_do_you_go_out"] and rows == [[None] * 3]
    file = client.get(new).json()["file"]
    assert file["variables"][2]["label"] == "How often do you go out?"
    # What is typed below then says what kind it is, and the label stays.
    put(client, new, 0, 2, value="Weekly")
    var = client.get(new).json()["file"]["variables"][2]
    assert (var["type"], var["label"]) == ("text", "How often do you go out?")
    assert "already a variable called Age" in str(head(1, "Age", 400))
    head(1, "  ", 400), head(5_000, "far", 400), head(True, "far", 400)
    assert head(0, "in")["say"] == "age renamed in_."                   # a word that formulas use
    assert head(1, "var1")["say"] == "var1 keeps its name."
    assert client.post(f"{new}/undo").status_code == 200


def test_the_same_question_twice_makes_two_names(client, new):
    """Names are compared without regard to capitals, typed over a heading or
    pasted above some answers."""
    for column in (0, 1):
        client.post(f"{new}/transform", json={"op": "cells", "heading": {"column": column, "name": "How often do you go out?"}}).raise_for_status()
    assert held(client, new)[0] == ["How_often_do_you_go_out", "How_often_do_you_go_out_2"]
    put(client, new, 0, 2, text="How often do you go out?\tAge\n3\t44\n1\t31\n")
    names = held(client, new)[0]
    assert names[2:] == ["How_often_do_you_go_out_3", "Age"]


def test_the_codes_found_are_there_to_be_labelled(client, new):
    put(client, new, 0, 0, text="2\n1\n2\n9\n")
    assert client.get(new).json()["file"]["variables"][0]["stats"]["few"] == [1, 2, 9]


def test_numbers_as_people_type_them(client, new):
    put(client, new, 0, 0, text="12\n9\n15")
    client.post(f"{new}/transform", json={"op": "variable", "name": "var1", "label": "Weight (kg)"})
    for typed, held_as in (("1,204", 1204), ("£5", 5), ("-£2.50", -2.5), ("12%", 12), ("12,5", 12.5), ("5 kg", 5), ("1 204.5", 1204.5), ("=2*(3+4)", 14), ("n/a", None), ("−3", -3)):
        put(client, new, 1, 0, value=typed)
        assert held(client, new)[1][1][0] == held_as, typed
    for typed, why in (("5 lb", "is not one"), ("1/2", "is not one"), ("12.5.", "is not one"), ("=9**9**9", "is not one"), ("=1/0", "is not one"), ("=SUM(A1:A3)", "keeps no formulas"), ("none", "Type 0")):
        assert why in put(client, new, 1, 0, status=400, value=typed)["error"], typed
    client.post(f"{new}/transform", json={"op": "variable", "name": "var1", "label": "Tips"})
    put(client, new, 1, 0, value="none")
    assert held(client, new)[1][1][0] == 0


def test_a_day_typed_with_no_year_goes_beside_the_others(client, new):
    put(client, new, 0, 0, text="20/12/2025\n28/12/2025\n30/12/2025")
    for typed, day in (("29 Dec", "2025-12-29"), ("5 Jan", "2026-01-05"), ("Jan 6", "2026-01-06"), ("31/12", "2025-12-31")):
        put(client, new, 1, 0, value=typed)
        assert str(held(client, new)[1][1][0]).startswith(day), typed
    for typed in ("31/02", "closed", "12"):
        put(client, new, 1, 0, status=400, value=typed)


def test_a_column_of_numbers_can_be_let_hold_words(client, new):
    put(client, new, 0, 0, text="12\n9.5\n15")
    put(client, new, 1, 0, status=400, value="closed")
    said = put(client, new, 1, 0, value="closed", words=True)["say"]
    assert "var1 now holds words." in said and [r[0] for r in held(client, new)[1]] == ["12", "closed", "15"]
    client.post(f"{new}/undo")
    r = client.post(f"{new}/transform", json={"op": "cells", "words": True, "cells": [{"row": 0, "var": "var1", "value": "lots"}]})
    assert r.status_code == 200 and [r[0] for r in held(client, new)[1]] == ["lots", "9.5", "15"]


@pytest.mark.parametrize("was, typed, name, label", [
    ("Sign-ups", "Registrations", "Registrations", ""),                       # the old heading does not stay on as its label
    ("Sign-ups", "Joined online", "Joined_online", "Joined online"),
    ("Spend (£)", "Cost", "Cost", "Cost (£)"),                                # it is money still
    ("Spend (£)", "Cost (€)", "Cost", "Cost (€)"),
    ("Sign-ups", "Sign ups", "Sign_ups", "Sign ups"),
])
def test_a_new_heading_takes_the_place_of_the_old_one(files, was, typed, name, label):
    s = Study(files, pd.DataFrame({was: [3, 4, 5]}), known={was: {"label": was}})
    done = transforms.apply(files, s.meta["id"], "cells", {"heading": {"column": 0, "name": typed}})["meta"]["variables"][0]
    assert (done["name"], done.get("label") or "") == (name, label)


def test_a_label_that_says_more_than_the_name_stays(files):
    s = Study(files, pd.DataFrame({"q1": [3, 4, 5]}), known={"q1": {"label": "How often do you go out?"}})
    done = transforms.apply(files, s.meta["id"], "cells", {"heading": {"column": 0, "name": "outings"}})["meta"]["variables"][0]
    assert (done["name"], done["label"]) == ("outings", "How often do you go out?")
