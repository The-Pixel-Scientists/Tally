"""The data written as SPSS (spss.py): what SPSS holds comes back the same,
and what it has no room for is changed as little as can be, and said."""

import json
import math
from urllib.parse import unquote

import numpy as np
import pandas as pd
import pyreadstat
import pytest
from test_engine import client, upload  # noqa: F401  (client is a fixture)

from tally_engine import spss
from tally_engine.datasets import export_frame


def variable(name="a", type="number", measure="nominal", **about):
    return {"name": name, "label": "", "type": type, "measure": measure, "values": {}, "missing": [], "missing_range": None, "decimals": 0, **about}


def written(tmp_path, df, *variables):
    data, notes = spss.to_sav(df, {"variables": list(variables)})
    path = tmp_path / "out.sav"
    path.write_bytes(data)
    back, about = pyreadstat.read_sav(str(path), user_missing=True)
    return back, about, notes


def test_every_name_becomes_one_that_spss_takes(tmp_path):
    odd = ["Q1", "my var", "my-var", "1st", "_x", "$pend", "all", "ends.", "Größe", "é" * 50, "q1", "???", "日本", "v1st", "a" * 80, "a" * 79]
    new = spss.names(odd)
    assert [new[n] for n in ("Q1", "my var", "my-var", "1st", "all", "ends.", "Größe", "日本", "v1st")] == ["Q1", "my_var", "my_var_2", "v1st_2", "all_", "ends", "Größe", "日本", "v1st"]
    assert len({n.lower() for n in new.values()}) == len(odd) and all(len(n.encode()) <= 64 for n in new.values())
    df = pd.DataFrame({n: [float(i)] for i, n in enumerate(odd)})
    back, about, notes = written(tmp_path, df, *(variable(n) for n in odd))
    assert list(back.columns) == [new[n] for n in odd] and back.iloc[0].tolist() == list(range(len(odd)))
    assert about.column_names_to_labels["my_var"] == "my var" and not about.column_names_to_labels["Q1"], "the name it had is its label"
    assert notes == ["SPSS does not take some of the names, so “my var” is now “my_var”, “my-var” is now “my_var_2”, “1st” is now “v1st_2”, “_x” is now “x”, “$pend” is now “v$pend” and 7 more."]


def test_missing_codes_spss_has_room_for_and_those_it_has_not():
    def fitted(codes, answers, **about):
        return spss.missing(variable(missing=codes, **about), pd.Series(answers, dtype=float))
    assert fitted([7, 8, 9], [1, 2]) == ([7, 8, 9], [])
    assert fitted([96, 97, 98, 99], [1, 2, 97]) == ([{"lo": 96, "hi": 99}], []), "a range, with no answer inside it"
    assert fitted([-1, 96, 97, 98, 99], [1, 2]) == ([{"lo": 96, "hi": 99}, -1], []), "or a range and one more"
    assert fitted([-1, 96, 97, 98, 99], [1, 2], values={"97.5": "An answer"}) == ([-1, 96, 97], ["98", "99"]), "never over an answer"
    assert fitted([-1], [1, 2], missing_range=[90, None]) == ([{"lo": 90, "hi": math.inf}, -1], [])
    assert fitted([-1, -2, 95], [1, 2], missing_range=[90, None]) == ([{"lo": 90, "hi": math.inf}, -2], ["-1"])
    text = variable(type="text", missing=[99.0, "Not applicable"])
    assert spss.missing(text, pd.Series(["Leeds", "99"])) == (["99"], ["Not applicable"])


def test_numbers_dates_and_long_words(tmp_path):
    df = pd.DataFrame({"id": [1.0, 123456789012.0], "score": [1.25, np.nan], "day": pd.to_datetime(["2024-03-01", None]), "at": pd.to_datetime(["2024-03-01 10:30", None]),
                       "said": ["é" * 20000, None], "nothing": pd.Series([None, None], dtype=object)})
    back, about, notes = written(tmp_path, df, variable("id"), variable("score", measure="scale", decimals=2, label="é" * 200), variable("day", "date", "scale", values={"2024-03-01": "Start"}, missing=["2099-12-31"]),
                                 variable("at", "date", "scale"), variable("said", "text"), variable("nothing", "text"))
    assert {k: about.original_variable_types[k] for k in ("id", "score", "day", "at")} == {"id": "F13.0", "score": "F8.2", "day": "DATE11", "at": "DATETIME20"}
    assert back.id.tolist() == [1, 123456789012] and str(back.day[0]) == "2024-03-01" and str(back["at"][0]) == "2024-03-01 10:30:00"
    assert back.said[0] == "é" * 16383 and about.column_names_to_labels["score"] == "é" * 128, "cut between letters"
    assert notes == ["SPSS has no room for some missing codes, which are ordinary values there: day (2099-12-31).", "The labels on dates are left out: day.",
                     "Words longer than SPSS holds were cut in score and said."]


def test_a_csv_comes_back_from_spss_as_it_was(client, tmp_path):
    df = pd.DataFrame({"Home town?": ["Leeds", "York", "99", None] * 3, "To": [1, 2, 9, 1] * 3, "Seen on": ["2024-01-05", "2024-02-06", None, "2024-03-07"] * 3})
    url = f"/files/{upload(client, df, 'visits.csv')['id']}"
    for change in ({"name": "Home_town", "missing": ["99"]}, {"name": "To", "label": "Satisfaction", "measure": "ordinal", "values": {"1": "Very", "2": "Not very", "9": "Refused"}, "missing": [9]}):
        assert client.post(f"{url}/transform", json={"op": "variable", **change}).status_code == 200
    sent = client.get(f"{url}/download?format=sav")
    note = "SPSS does not take some of the names, so “To” is now “To_”."
    assert json.loads(unquote(sent.headers["x-notes"])) == [note]
    path = tmp_path / "visits back.sav"
    assert client.post(f"{url}/download", json={"format": "sav", "path": str(path)}).json() == {"saved": str(path), "notes": [note]}
    back = client.get(f"/files/{client.post('/files/open', json={'path': str(path)}).json()['file']['id']}").json()["file"]
    kept = {v["name"]: v for v in back["variables"]}
    assert [v["type"] for v in back["variables"]] == ["text", "number", "date"]
    assert kept["Home_town"]["label"] == "Home town?" and kept["Home_town"]["missing"] == ["99"]
    asked = kept["To"]
    assert (asked["label"], asked["measure"], asked["values"], asked["missing"]) == ("Satisfaction", "ordinal", {"1": "Very", "2": "Not very", "9": "Refused"}, [9])
    assert "x-notes" not in client.get(f"{url}/download?format=xlsx").headers


@pytest.mark.parametrize("labels", [False, True])
def test_the_excel_file_says_every_missing_code_and_takes_any_character(labels):
    import io

    from openpyxl import load_workbook
    df = pd.DataFrame({"a": [1.0, 95.0], "t": ["one\x0btwo", None], "none": pd.Series([None, None], dtype=object), "self": ["x", "y"]})
    meta = {"variables": [variable("a", values={"1": "Yes"}, missing=[-1.0], missing_range=[90, None]), variable("t", "text"), variable("none", "text", values={"x": "Ex"}), variable("self", "text")]}
    book = load_workbook(io.BytesIO(export_frame(df, meta, "xlsx", labels)[0]))
    assert [c.value for c in book["Data"][2]] == ["Yes" if labels else 1, "one two", None, "x"]
    assert labels or book["Variables"]["E2"].value == "-1 and 90 and above"


def test_a_csv_keeps_the_time_of_day_and_the_labels_on_dates(client, tmp_path):
    from tally_engine import datasets

    at = pd.to_datetime(["2024-03-01 00:00:00", "2024-03-02 10:30:00", None])
    df = pd.DataFrame({"at": at, "fine": at + pd.to_timedelta([0, 250, 0], unit="ms"), "day": at.normalize(), "none": pd.Series([pd.NaT] * 3)})
    plain = ["at,fine,day,none", "2024-03-01 00:00:00,2024-03-01 00:00:00.000,2024-03-01,", "2024-03-02 10:30:00,2024-03-02 10:30:00.250,2024-03-02,", ",,,"]
    lines = lambda raw: raw.decode("utf-8-sig").replace('"', "").splitlines()     # noqa: E731
    assert lines(datasets.csv_bytes(df, {})) == plain
    small, datasets.CSV_BATCH = datasets.CSV_BATCH, 1       # a batch holding only midnights is written like the rest
    try:
        assert lines(datasets.csv_bytes(df, {})) == plain
    finally:
        datasets.CSV_BATCH = small
    named = datasets.csv_bytes(df, {"day": {"values": {"2024-03-01": "Start"}}})
    assert [line.split(",")[2] for line in lines(named)] == ["day", "Start", "2024-03-02", ""]
    url = f"/files/{upload(client, df, 'times.csv')['id']}"
    assert lines(client.get(f"{url}/download?format=csv").content)[2].startswith("2024-03-02 10:30:00,"), "and read from disk, as the download is"
