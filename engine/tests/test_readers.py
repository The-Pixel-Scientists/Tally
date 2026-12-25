"""More ways in (readers.py): OpenDocument spreadsheets, jamovi files, JSON
and JSON Lines, and a table pasted from the clipboard."""

import csv
import gc
import io
import json
import os
import shutil
import zipfile

import openpyxl
import numpy as np
import pandas as pd
import pytest

from conftest import DATA, data
from tally_engine import readers
from tally_engine.datasets import Problem, export_frame, read_upload
from test_engine import client, upload  # noqa: F401  (client is a fixture)

NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
      'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')


def cell(value=None, kind=None, repeat=1):
    rep = f' table:number-columns-repeated="{repeat}"' if repeat > 1 else ""
    if value is None:
        return f"<table:table-cell{rep}/>"
    if kind == "float":
        return f'<table:table-cell office:value-type="float" office:value="{value}"{rep}><text:p>{value}</text:p></table:table-cell>'
    if kind == "date":
        return f'<table:table-cell office:value-type="date" office:date-value="{value}"{rep}><text:p>{value}</text:p></table:table-cell>'
    if kind == "boolean":
        return f'<table:table-cell office:value-type="boolean" office:boolean-value="{value}"{rep}><text:p>x</text:p></table:table-cell>'
    return f'<table:table-cell office:value-type="string"{rep}><text:p>{value}</text:p></table:table-cell>'


def row(*cells, repeat=1):
    rep = f' table:number-rows-repeated="{repeat}"' if repeat > 1 else ""
    return f"<table:table-row{rep}>{''.join(cells)}</table:table-row>"


def ods(path, sheets: dict, mimetype=b"application/vnd.oasis.opendocument.spreadsheet", extra=""):
    """A spreadsheet laid out as LibreOffice saves one: the sheet padded to
    its edge with repeated empty cells and rows."""
    tables = "".join(f'<table:table table:name="{name}">{"".join(rows)}</table:table>' for name, rows in sheets.items())
    content = f'<?xml version="1.0" encoding="UTF-8"?>{extra}<office:document-content {NS}><office:body><office:spreadsheet>{tables}</office:spreadsheet></office:body></office:document-content>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", mimetype)
        z.writestr("content.xml", content)
        z.writestr("META-INF/manifest.xml", '<?xml version="1.0"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>')
    return str(path)


EDGE = row(cell(None, repeat=1024), repeat=1048570)


def test_an_ods_sheet_arrives_with_its_kinds(tmp_path):
    path = ods(tmp_path / "s.ods", {
        "Notes": [row(cell("read me"))],
        "Survey": [row(cell("id"), cell("age"), cell("smoker"), cell("seen"), cell("town"), cell(None, repeat=16379)),
                   row(cell(1, "float"), cell(34, "float"), cell("true", "boolean"), cell("2026-03-01", "date"), cell("Leeds"), cell(None, repeat=16379)),
                   row(cell(2, "float"), cell(None), cell("false", "boolean"), cell("2026-04-12", "date"), cell("Hull &amp; York"), cell(None, repeat=16379)),
                   row(cell(3, "float", repeat=1), cell(51.5, "float"), cell(None), cell(None), cell("Leeds")),
                   EDGE],
    })
    df, known, details = read_upload(path, "s.ods", "Survey")
    assert details["sheets"] == ["Notes", "Survey"] and details["sheet"] == "Survey" and details["format"] == "OpenDocument spreadsheet"
    assert list(df.columns) == ["id", "age", "smoker", "seen", "town"] and len(df) == 3
    assert df["age"].dtype.kind == "f" and df["age"].isna().tolist() == [False, True, False]
    assert df["town"].tolist() == ["Leeds", "Hull & York", "Leeds"] and pd.Timestamp(df["seen"][0]) == pd.Timestamp("2026-03-01")
    titled = ods(tmp_path / "t.ods", {"S": [row(cell("Staff survey 2025")), row(cell(None)), row(cell("id"), cell("score")), row(cell(1, "float"), cell(4, "float")), row(cell(2, "float"), cell(5, "float")), EDGE]})
    df, _, details = read_upload(titled, "t.ods", None)
    assert df["score"].tolist() == [4, 5] and "The headings are in row 3" in details["notes"][0]
    first, _, told = read_upload(path, "s.ods", None)
    assert told["sheet"] == "Survey" and list(first.columns) == ["id", "age", "smoker", "seen", "town"], "a sheet with nothing under its first line holds no data"


def workbook(path, sheets: dict, hidden=()):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for r in rows:
            sheet.append(r)
        sheet.sheet_state = "hidden" if name in hidden else "visible"
    book.save(path)
    return str(path)


NORTH, SOUTH = [["id", "score"], [1, 4], [2, 5]], [["id", "score", "town"], [7, 1, "Hull"]]


def test_a_workbook_with_several_sheets_asks_which(tmp_path, client):
    path = workbook(tmp_path / "Survey.xlsx", {"Read me": [["What this is"]], "North": NORTH, "South": [["Survey, south"], [], *SOUTH], "Old": NORTH, "Empty": []}, hidden=["Old"])
    asked = client.post("/files/open", json={"path": path})
    offer = asked.json()["choose_table"]
    assert asked.status_code == 409 and offer["kind"] == "sheet" and client.get("/files").json()["files"] == []
    assert [(t["name"], t["about"]) for t in offer["tables"]] == [("North", "id, score"), ("South", "id, score, town"), ("Old", "Hidden in the workbook. id, score")]
    north = client.post("/files/open", json={"path": path, "table": "North"}).json()["file"]
    assert north["name"] == "Survey (North)" and north["rows"] == 2
    assert client.post("/files/open", json={"path": path, "table": "North"}).json()["already_open"]
    south = client.post("/files/open", json={"path": path, "table": "South"}).json()["file"]
    assert south["name"] == "Survey (South)" and south["rows"] == 1
    assert "choose_table" in client.post("/files/open", json={"path": path}).json(), "and another can always be chosen"


def test_a_workbook_with_one_sheet_of_data_asks_nothing(tmp_path, client):
    path = workbook(tmp_path / "Survey.xlsx", {"Read me": [["What this is"]], "North": NORTH, "Old": SOUTH}, hidden=["Old"])
    got = client.post("/files/open", json={"path": path}).json()["file"]
    assert got["name"] == "Survey" and got["rows"] == 2
    assert client.post("/files/open", json={"path": path}).json()["already_open"]


def test_a_workbook_tally_made_opens_at_its_data(tmp_path):
    path = tmp_path / "s.xlsx"
    df = pd.DataFrame({"id": [1, 2], "score": [4, 5]})
    meta = {"variables": [{"name": n, "label": "", "measure": "scale", "type": "number", "values": {}, "missing": []} for n in df], "name": "s"}
    path.write_bytes(export_frame(df, meta, "xlsx", False)[0])
    assert openpyxl.load_workbook(path).sheetnames == ["Data", "Variables"]
    got, _, details = read_upload(str(path), "s.xlsx")
    assert list(got.columns) == ["id", "score"] and "table" not in details


def test_a_spreadsheet_with_several_sheets_asks_which(tmp_path):
    sheet = [row(cell("id"), cell("score")), row(cell(1, "float"), cell(4, "float")), EDGE]
    path = ods(tmp_path / "s.ods", {"One": sheet, "Two": sheet, "Three": [EDGE]})
    with pytest.raises(Problem) as asked:
        read_upload(path, "s.ods")
    assert [t["name"] for t in asked.value.extra["choose_table"]["tables"]] == ["*", "One", "Two"], "the two are alike, so they can be opened together"
    assert read_upload(path, "s.ods", table="*")[0]["Sheet"].tolist() == ["One", "Two"]
    assert read_upload(path, "s.ods", table="Two")[2]["table"] == "Two"


def omv(path, columns, rows, labels=None, words=None, **changes):
    """A jamovi file as jamovi's own page describes the format. columns: (values as
    stored, type, and whatever else its field says)."""
    import struct

    pack = {"integer": lambda v: struct.pack("<i", -2147483648 if v is None else v), "number": lambda v: struct.pack("<d", float("nan") if v is None else v),
            "string": lambda v: struct.pack("<i", v)}
    told = [{"id": i + 1, "columnType": "Data", "dataType": "Integer", "measureType": "Nominal", "missingValues": [], "description": "", **about, "type": kind}
            for i, (values, kind, about) in enumerate(columns)]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\nData-Archive-Version: 1.0.2\njamovi-Archive-Version: 11.0\nCreated-By: a test\n")
        z.writestr("metadata.json", json.dumps({"dataSet": {"rowCount": rows, "columnCount": len(told), "removedRows": [], "addedRows": [], "fields": told, "transforms": [], **changes}}))
        z.writestr("xdata.json", json.dumps({k: {"labels": v} for k, v in (labels or {}).items()}))
        z.writestr("data.bin", b"".join(pack[kind](v) for values, kind, _ in columns for v in values))
        if words is not None:
            z.writestr("strings.bin", b"".join(w.encode() + b"\0" for w in words))
    return str(path)


def jamovi_study(path):
    return omv(path, [
        ([0, 3, 6, 7, 10], "string", {"name": "ref", "dataType": "Text", "measureType": "ID"}),
        ([1, 2, 1, None, None], "integer", {"name": "sex", "description": "Sex of respondent"}),
        ([0, 1, 2, 0, None], "integer", {"name": "town", "dataType": "Text"}),
        ([1, 5, 99, 98, None], "integer", {"name": "How happy?", "measureType": "Ordinal", "missingValues": ["== 99", ">= '98'"]}),
        ([1.5, None, -9.0, 2.25, None], "number", {"name": "score", "dataType": "Decimal", "measureType": "Continuous", "columnType": "Computed", "formula": "x / 2", "missingValues": ["< 0"]}),
        ([1, 0, 1, 1, 0], "integer", {"name": "Filter 1", "columnType": "Filter", "filterNo": 0, "active": True}),
        ([0, 0, 1, 1, 0], "integer", {"name": "Filter 2", "columnType": "Filter", "filterNo": 1, "active": False}),
        ([None] * 5, "integer", {"name": "", "columnType": "None", "measureType": "None"}),
    ], 5, {"sex": [[1, "Female", "1"], [2, "Male", "2"]], "town": [[0, "Leeds", "Leeds"], [1, "Not said", "N/A"], [2, "Zürich", "Zürich"]],
           "How happy?": [[1, "1", "1"], [5, "Very", "5"], [98, "98", "98"], [99, "99", "99"]]}, ["r1", "r2", "", "r4", ""])


def test_a_jamovi_file_brings_its_data_and_what_it_says_of_it(tmp_path):
    df, known, details = read_upload(jamovi_study(tmp_path / "s.omv"), "s.omv")
    assert details == {"format": "jamovi", "filter_columns": [5]}
    assert list(df.columns) == ["ref", "sex", "town", "How happy?", "score", "Filter 1", "Filter 2"] and len(df) == 4, "the empty row and the unused column are not data"
    assert df["ref"].tolist() == ["r1", "r2", None, "r4"] and df["town"].tolist() == ["Leeds", "N/A", "Zürich", "Leeds"]
    assert df["sex"].tolist()[:3] == [1, 2, 1] and pd.isna(df["sex"][3]) and df["score"].fillna(0).tolist() == [1.5, 0, -9, 2.25]
    assert known["sex"] == {"label": "Sex of respondent", "measure": "nominal", "values": {"1": "Female", "2": "Male"}}
    assert known["town"]["values"] == {"N/A": "Not said"}
    assert known["How happy?"] == {"label": "", "measure": "ordinal", "values": {"5": "Very"}, "missing": [99.0], "missing_range": [98.0, None]}
    assert known["score"]["measure"] == "scale" and known["score"]["missing_range"][0] is None and -1e-300 < known["score"]["missing_range"][1] < 0


def test_a_jamovi_files_filter_stays_on(client, tmp_path):
    url = f"/files/{client.post('/files/open', json={'path': jamovi_study(tmp_path / 's.omv')}).json()['file']['id']}"
    file = client.get(url).json()["file"]
    assert file["filter"]["expr"] == "Filter_1 = 1" and "filter_columns" not in file["source"] and file["rows"] == 4
    kept = {v["name"]: v for v in file["variables"]}
    assert kept["How_happy"]["label"] == "How happy?" and kept["How_happy"]["missing_range"] == [98, None] and kept["sex"]["values"] == {"1": "Female", "2": "Male"}


def test_answers_in_words_keep_the_order_jamovi_gives_them(client, tmp_path):
    path = omv(tmp_path / "o.omv", [([0, 1, 2, 3, None, 0], "integer", {"name": "risk", "dataType": "Text", "measureType": "Ordinal", "missingValues": ["== 'N/A'"]}),
                                    ([0, 0, 1, 1, 1, 0], "integer", {"name": "x"})], 6,
               {"risk": [[0, "Low", "Low"], [1, "Middling", "Medium"], [2, "High", "High"], [3, "N/A", "N/A"]]})
    df, known, _ = read_upload(path, "o.omv")
    assert df["risk"].fillna(0).tolist() == [1, 2, 3, 4, 0, 1] and known["risk"]["measure"] == "ordinal" and known["risk"]["missing"] == [4.0]
    assert known["risk"]["values"] == {"1": "Low", "2": "Middling", "3": "High", "4": "N/A"}


def test_many_missing_values_stay_missing_when_the_variable_is_edited(client, tmp_path):
    n = 60
    path = omv(tmp_path / "m.omv", [([float(i) for i in range(n)], "number", {"name": "a", "dataType": "Decimal", "measureType": "Continuous", "missingValues": ["< 5", ">= 20"]})], n)
    file = client.post("/files/open", json={"path": path}).json()["file"]
    url = f"/files/{file['id']}"
    assert file["variables"] == 1 and client.post(f"{url}/transform", json={"op": "variable", "name": "a", "label": "Again", "missing": client.get(url).json()["file"]["variables"][0]["missing"]}).status_code == 200
    a = client.get(url).json()["file"]["variables"][0]
    assert a["label"] == "Again" and len(a["missing"]) == 40 and a["missing_range"][0] is None
    many = readers.MOST_MISSING + 10
    df, known, _ = read_upload(omv(tmp_path / "b.omv", [([float(i) for i in range(many)], "number", {"name": "a", "dataType": "Decimal", "missingValues": ["!= 1"]})], many), "b.omv")
    assert "missing" not in known["a"] and df["a"].dropna().tolist() == [1.0] and len(df) == many, "more than Tally lists as codes: blank"


@pytest.mark.parametrize("told, number, expect", [
    (["== 'N/A'", "!= 'x'"], False, {"missing": ["N/A", "y"]}), (["== 9", "== '8'", "nonsense", "== nan"], True, {"missing": [9.0, 8.0]}),
    (["<= 0"], True, {"missing_range": [None, 0.0]}), (["< 0", "> 90"], True, {"missing": [95.0], "missing_range": [None, -5e-324]}), ([], True, {})])
def test_what_jamovi_counts_as_missing(told, number, expect):
    assert readers._jamovi_missing(told, pd.Series([1.0, 95.0, None] if number else ["x", "y", None])) == expect


def test_a_jamovi_file_that_does_not_add_up_is_refused_in_words(tmp_path):
    column = [([1, 2], "integer", {"name": "a"})]
    for bad, says in ((omv(tmp_path / "a.omv", column, 3), "damaged, or from a version"), (omv(tmp_path / "b.omv", [([0, 1], "string", {"name": "a"})], 2, words=["only one"]), "could not read the text"),
                      (omv(tmp_path / "c.omv", [], 2, fields=[{"name": "a", "type": "complex"}]), "damaged, or from a version")):
        with pytest.raises(Problem, match=says):
            read_upload(bad, "x.omv")
    (tmp_path / "d.omv").write_bytes(b"not a zip")
    with pytest.raises(Problem, match="not a jamovi file"):
        read_upload(str(tmp_path / "d.omv"), "d.omv")


def test_repeated_rows_and_an_empty_row_inside_the_table_are_kept(tmp_path):
    path = ods(tmp_path / "r.ods", {"S": [row(cell("x"), cell("y")), row(cell(1, "float"), cell("a"), repeat=3), row(cell(None, repeat=2)),
                                         row(cell(2, "float"), cell("b")), EDGE]})
    df, _, _ = read_upload(path, "r.ods", None)
    assert df["x"].fillna(0).tolist() == [1, 1, 1, 0, 2] and df["y"].fillna("").tolist() == ["a", "a", "a", "", "b"], "the empty row inside stays, as it does from Excel, for the data check to speak of"


@pytest.mark.parametrize("make, says", [
    (lambda p: p.write_bytes(b"not a zip"), "not an OpenDocument spreadsheet"),
    (lambda p: ods(p, {"S": [row(cell("x"))]}, mimetype=b"application/vnd.oasis.opendocument.text"), "not an OpenDocument spreadsheet"),
    (lambda p: ods(p, {"S": [row(cell("x"))]}, extra='<!DOCTYPE x [<!ENTITY a "aaaa">]>'), "will not read"),
    (lambda p: ods(p, {"S": []}), "empty"),
])
def test_an_ods_that_is_not_what_it_says_is_refused_plainly(tmp_path, make, says):
    path = tmp_path / "bad.ods"
    make(path)
    with pytest.raises(Problem) as told:
        read_upload(str(path), "bad.ods", None)
    assert says in str(told.value)


def test_json_in_its_usual_shapes(tmp_path):
    records = [{"id": 1, "age": 30, "where": {"town": "Leeds", "region": 1}, "tags": ["a", "b"]}, {"id": 2, "age": None, "where": {"town": "Hull", "region": 2}, "tags": []}]
    for name, text in (("records.json", json.dumps(records)), ("wrapped.json", json.dumps({"data": records})),
                       ("lines.jsonl", "\n".join(json.dumps(r) for r in records) + "\n")):
        (tmp_path / name).write_text(text, encoding="utf-8")
        df, _, details = read_upload(str(tmp_path / name), name, None)
        assert list(df.columns) == ["id", "age", "tags", "where.town", "where.region"], name
        assert df["where.town"].tolist() == ["Leeds", "Hull"] and df["tags"].iloc[0] == "a; b" and df["tags"].isna().tolist() == [False, True], name
    (tmp_path / "cols.json").write_text(json.dumps({"a": [1, 2, 3], "b": ["x", "y", "z"]}))
    assert read_upload(str(tmp_path / "cols.json"), "cols.json", None)[0].shape == (3, 2)
    (tmp_path / "rows.json").write_text(json.dumps([["a", "b"], [1, "x"], [2, "y"]]))
    assert read_upload(str(tmp_path / "rows.json"), "rows.json", None)[0]["b"].tolist() == ["x", "y"]


@pytest.mark.parametrize("text, says", [("{", "could not be read"), ('"just a string"', "no records"), ("[1, 2, 3]", "not a table"),
                                        ('{"a": [1, 2], "b": [1]}', "not a table")])
def test_json_that_is_not_a_table_is_refused_plainly(tmp_path, text, says):
    (tmp_path / "x.json").write_text(text)
    with pytest.raises(Problem) as told:
        read_upload(str(tmp_path / "x.json"), "x.json", None)
    assert says in str(told.value)


def test_a_table_pasted_from_a_spreadsheet(client):
    text = "Region\tScore\tWhen\r\nNorth\t3.5\t2026-01-05\r\nSouth\t4\t2026-02-09\r\n"
    got = client.post("/files/paste", json={"text": text, "name": "From Excel"})
    assert got.status_code == 200, got.text
    f = client.get(f"/files/{got.json()['file']['id']}").json()["file"]
    kinds = {v["name"]: v["type"] for v in f["variables"]}
    assert f["name"] == "From Excel" and f["rows"] == 2 and kinds == {"Region": "text", "Score": "number", "When": "date"}
    assert f["source"] == {"kind": "pasted"}
    commas = client.post("/files/paste", json={"text": "a,b\n1,2\n3,4"}).json()["file"]
    assert commas["name"] == "Pasted data" and commas["rows"] == 2 and commas["variables"] == 2


@pytest.mark.parametrize("text", ["", "   \n ", "only,a,header"])
def test_pasting_nothing_useful_says_so(client, text):
    got = client.post("/files/paste", json={"text": text})
    assert got.status_code == 400 and got.json()["error"]


def test_the_new_kinds_open_by_path_and_upload(client, tmp_path):
    path = tmp_path / "Wave.json"
    path.write_text(data("binary").to_json(orient="records"))
    opened = client.post("/files/open", json={"path": str(path)})
    assert opened.status_code == 200 and opened.json()["file"]["rows"] == len(data("binary"))
    (tmp_path / "x.exe").write_bytes(b"MZ")
    assert "OpenDocument (.ods)" in client.post("/files/open", json={"path": str(tmp_path / "x.exe")}).json()["error"]
    cat = client.get("/catalogue").json()["limits"]["file_types"]
    assert {"ods", "json", "jsonl"} <= set(cat)


def test_ods_reader_holds_a_large_sheet_to_its_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "MOST_CELLS", 100)
    path = ods(tmp_path / "big.ods", {"S": [row(cell("x"), cell("y"))] + [row(cell(i, "float"), cell(i, "float")) for i in range(80)]})
    with pytest.raises(Problem) as told:
        read_upload(path, "big.ods", None)
    assert "larger than Tally can open" in str(told.value)
    path = ods(tmp_path / "few.ods", {"S": [row('<table:table-cell office:value-type="float" office:value="1" table:number-columns-repeated="50"/>', repeat=50)]})
    with pytest.raises(Problem, match="larger than Tally can open"):
        read_upload(path, "few.ods", None)


def test_a_spreadsheet_libreoffice_saved_reads_as_its_csv_does():
    """tests/data/study50.ods is the first 50 cases of study.csv, saved by
    LibreOffice Calc: the real layout, not one written by hand."""
    from conftest import DATA

    got, _, _ = read_upload(str(DATA / "study50.ods"), "study50.ods", None)
    want = pd.read_csv(DATA / "study.csv").head(50)
    assert list(got.columns) == list(want.columns) and len(got) == 50
    for col in want.columns:
        if want[col].dtype.kind in "if":
            assert got[col].astype(float).tolist() == pytest.approx(want[col].astype(float).tolist(), nan_ok=True), col
        else:
            assert got[col].astype(str).tolist() == want[col].astype(str).tolist(), col


def test_headings_with_accents_or_none_become_plain_names(client, tmp_path):
    """Région is named Region, not R_gion; a column with no heading is
    column_3, labelled "Column 3 (no heading)", not pandas' "Unnamed: 2".
    The label keeps the heading as it was (#208)."""
    path = tmp_path / "Accents.csv"
    path.write_text("Région,Øre,,Straße,naïve café\nNord,1,2,3,4\nSud,5,6,7,8\n", encoding="utf-8")
    opened = client.post("/files/open", json={"path": str(path)}).json()["file"]
    got = [(v["name"], v["label"]) for v in client.get(f"/files/{opened['id']}").json()["file"]["variables"]]
    assert got == [("Region", "Région"), ("Ore", "Øre"), ("column_3", "Column 3 (no heading)"), ("Strasse", "Straße"), ("naive_cafe", "naïve café")]
    pasted = client.post("/files/paste", json={"text": "Ålesund\t\n1\t2\n3\t4"}).json()["file"]
    assert [v["name"] for v in client.get(f"/files/{pasted['id']}").json()["file"]["variables"]] == ["Alesund", "column_2"]


def test_every_statistics_file_opens(tmp_path):
    """No SAS file opened at all: its readers do not take the choice about
    value labels that the others do."""
    import inspect

    import pyreadstat

    from tally_engine.datasets import STATS_READERS, _stats_reader, adopt_frame, read_in_pieces

    for ext in STATS_READERS:
        reader, kwargs = _stats_reader(ext)
        inspect.signature(reader).bind("a." + ext, usecols=["A"], disable_datetime_conversion=True, metadataonly=True, **kwargs)
    df = pd.DataFrame({"AGE": [31.0, 45.0, None], "REGION": ["North", "South", "East"]})
    for ext, write in (("sav", pyreadstat.write_sav), ("por", pyreadstat.write_por), ("dta", pyreadstat.write_dta), ("xpt", pyreadstat.write_xport)):
        path = str(tmp_path / f"a.{ext}")
        write(df, path, column_labels={"AGE": "Age in years", "REGION": "Region"})
        got, known, _ = read_upload(path, f"a.{ext}")
        pieces = read_in_pieces(path, f"a.{ext}")
        for data in (adopt_frame(got, known)[0], adopt_frame(pieces.take(["AGE", "REGION"]), pieces.known)[0]):
            assert data["AGE"].tolist()[:2] == [31, 45] and data["AGE"].isna().tolist() == [False, False, True] and data["REGION"].tolist() == ["North", "South", "East"], ext
        assert known["AGE"]["label"] == "Age in years", ext


def test_a_time_longer_than_a_day_is_a_length_of_time(tmp_path):
    """SPSS holds a time as seconds, and 30:01:01 was read as 06:01:01."""
    import pyreadstat

    from tally_engine.datasets import adopt_frame, read_in_pieces

    df = pd.DataFrame({"away": [30 * 3600 + 61.0, 5000, None], "began": [9 * 3600.0, 10 * 3600, 7], "wait": [60.0, 2 * 86400 + 30, 120]})
    path = str(tmp_path / "t.sav")
    pyreadstat.write_sav(df, path, variable_format={"away": "TIME8", "began": "TIME8", "wait": "DTIME12"})
    got, known, _ = read_upload(path, "t.sav")
    pieces = read_in_pieces(path, "t.sav")
    for data, variables in (adopt_frame(got, known), adopt_frame(pieces.take(pieces.columns), pieces.known)):
        assert data["away"].tolist()[:2] == pytest.approx([1801 + 1 / 60, 83 + 1 / 3], abs=1e-5) and data["wait"].tolist() == [1, 2880.5, 2]
        assert data["began"].tolist() == ["09:00:00", "10:00:00", "00:00:07"]
        assert [v["label"] for v in variables] == ["away (minutes)", "", "wait (minutes)"]


@pytest.fixture
def stata(tmp_path):
    """A Stata file as a survey has it: whole numbers with gaps, .a and .b, a
    top code and yes and no with words."""
    import pyreadstat

    df = pd.DataFrame({"kids": [1, 2, None, 3] * 5, "q1": [1, 2, "a", "b"] * 5, "pay": ["a", *range(1_000, 20_000, 1_000)], "when": [pd.Timestamp("2024-01-05"), None] * 10, "region": ["North", "South"] * 10})
    path = str(tmp_path / "s.dta")
    pyreadstat.write_dta(df.assign(kids=df["kids"].astype("Int64")), path, variable_value_labels={"q1": {1: "Yes", 2: "No", "a": "Refused"}, "pay": {19_000: "19,000 or more", "a": "Refused"}}, missing_user_values={"q1": ["a", "b"], "pay": ["a"]})
    return path


def test_a_stata_file_with_gaps_keeps_its_numbers_and_its_reasons(files, stata):
    """A whole number with a gap in it came in as text and lost its labels,
    and so did any with .a to .z."""
    from tally_engine.datasets import apply_missing, read_in_pieces

    df, known, details = read_upload(stata, "s.dta")
    for meta in (files.adopt("s", df, known, details), files.adopt("s", pieces := read_in_pieces(stata, "s.dta"), pieces.known, pieces.details)):
        v, data = {x["name"]: x for x in meta["variables"]}, files.read_frame(meta)
        assert {n: x["type"] for n, x in v.items()} == {"kids": "number", "q1": "number", "pay": "number", "when": "date", "region": "text"}
        assert v["q1"]["values"] == {"1": "Yes", "2": "No", "-1": "Refused", "-2": "No answer (.b)"} and v["q1"]["missing"] == [-1, -2]
        assert v["pay"]["measure"] == "scale", "one word for the top does not make an income a list of categories"
        left = apply_missing(data, meta)
        assert left["q1"].value_counts().to_dict() == {1: 5, 2: 5} and left["pay"].min() == 1_000 and data["kids"].isna().sum() == 5
        assert sum(n.startswith("Stata's own codes") for n in meta["source"]["notes"]) == 1


def test_a_transport_file_with_several_data_sets_offers_them(tmp_path):
    """The reader took the second data set for more cases of the first."""
    import pyreadstat

    for name, df in (("PEOPLE", pd.DataFrame({"AGE": [31.0, 45.0]})), ("VISITS", pd.DataFrame({"WHERE": ["Leeds", "Hull", "York"], "LONG": [90_000.0, 60.0, 120.0]}))):
        pyreadstat.write_xport(df, str(tmp_path / name), table_name=name, file_format_version=5, variable_format={"LONG": "TIME8."} if "LONG" in df else None)
    people, visits = (tmp_path / "PEOPLE").read_bytes(), (tmp_path / "VISITS").read_bytes()
    path = tmp_path / "both.xpt"
    path.write_bytes(people + visits[240:])
    with pytest.raises(Problem) as asked:
        read_upload(str(path), "both.xpt")
    assert [(t["name"], t["about"]) for t in asked.value.extra["choose_table"]["tables"]] == [("PEOPLE", "AGE"), ("VISITS", "WHERE, LONG")]
    got, _, details = read_upload(str(path), "both.xpt", table="VISITS")
    assert got["WHERE"].tolist() == ["Leeds", "Hull", "York"] and got["LONG"].tolist() == [pd.Timedelta(hours=25), pd.Timedelta(minutes=1), pd.Timedelta(minutes=2)] and details["table"] == "VISITS"
    assert read_upload(str(path), "both.xpt", table="PEOPLE")[0]["AGE"].tolist() == [31, 45]


WEB_PAGE = """<html><head><meta charset="utf-8"></head><body><table><tr><td><table><tr><th>Name</th><th colspan="2">Score</th></tr>
<tr><td rowspan="2">Zoë</td><td>12</td><td>13/04/2024</td></tr><tr><td>6</td><td>14/04/2024</td></tr></table></td></tr></table></body></html>"""


def test_a_file_is_read_as_what_it_is_and_not_what_it_is_called(tmp_path):
    """Websites' downloads named .xls are often a web page or text."""
    from openpyxl import Workbook

    def said(name, content):
        (tmp_path / name).write_bytes(content)
        df, _, details = read_upload(str(tmp_path / name), name)
        return df, " ".join(details["notes"])

    rows = "Club,Score\nHarriers,12\nStriders,9\n"
    for name, content, kind in (("a.xls", rows.encode(), "text"), ("b.xlsx", rows.replace(",", "\t").encode("utf-16"), "text"), ("c.xls", WEB_PAGE.encode(), "web page")):
        df, notes = said(name, content)
        assert f"It was read as the {kind} it is." in notes and df.iloc[:, 1].tolist() == ([12, 6] if kind == "web page" else [12, 9])
    assert df["Name"].tolist() == ["Zoë", "Zoë"]
    book = Workbook()
    for row in csv.reader(io.StringIO(rows)):
        book.active.append(row)
    book.save(tmp_path / "d.xlsx")
    assert said("d.csv", (tmp_path / "d.xlsx").read_bytes())[0]["Club"].tolist() == ["Harriers", "Striders"]
    for content, words in ((b"<html><body>Log in</body></html>", "no table in it"), (b'<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"/>', "old form"),
                           (bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 600 + "EncryptedPackage".encode("utf-16-le"), "has a password"), (b"\0\1\2\3" * 200, "could not be read as Excel")):
        with pytest.raises(Problem, match=words):
            said("e.xls", content)


@pytest.fixture
def old_workbook():
    return str(DATA / "old.xls")


def test_an_old_workbook_opens(old_workbook):
    with pytest.raises(Problem) as asked:
        read_upload(old_workbook, "old.xls")
    assert [t["name"] for t in asked.value.extra["choose_table"]["tables"]] == ["Sales", "Staff"]
    df, _, details = read_upload(old_workbook, "old.xls", table="Sales")
    assert details["format"] == "Excel" and df["Region"].tolist() == ["North", "North", "South", "South"], "a cell merged over two rows is given in both"
    assert df["Sold"].tolist() == [10, 20, 30, 40] and df["On"].iloc[0] == pd.Timestamp("2024-01-31") and "only sums up the rows above it" in " ".join(details["notes"])


def test_the_data_file_in_a_zip_opens(tmp_path, old_workbook):
    from fastapi.testclient import TestClient

    from tally_engine.app import create_app
    from tally_engine.storage import LocalStore

    client = TestClient(create_app(LocalStore(tmp_path / "store")))

    def opened(files, **more):
        with zipfile.ZipFile(tmp_path / "Survey_export.zip", "w") as z:
            for name, content in files.items():
                z.writestr(name, content)
        return client.post("/files/open", json={"path": str(tmp_path / "Survey_export.zip"), **more})

    clutter = {"__MACOSX/._Answers.csv": "x", "Read me.pdf": "x", "CSV/.hidden.csv": "a,b\n1,2\n"}
    one = opened({**clutter, "CSV/Answers.csv": "Age,Region\n31,North\n45,South\n"}).json()["file"]
    assert one["name"] == "Answers" and one["rows"] == 2 and one["source"]["file_name"] == "Answers.csv"
    several = {"Answers.csv": "Age\n31\n45\n", "old.xls": open(old_workbook, "rb").read()}
    asked = opened(several)
    assert asked.status_code == 409 and [(t["name"], t["about"]) for t in asked.json()["choose_table"]["tables"]] == [("Answers.csv", "CSV"), ("old.xls", "Excel")]
    assert opened(several, table="Answers.csv").json()["file"]["name"] == "Answers"
    assert client.post("/files/open", json={"path": str(tmp_path / "Survey_export.zip"), "table": "Answers.csv"}).json()["already_open"] is True
    sheets = opened(several, table="old.xls").json()["choose_table"]["tables"]
    assert [t["name"] for t in sheets] == ["old.xls/Sales", "old.xls/Staff"]
    assert opened(several, table="old.xls/Staff").json()["file"]["name"] == "old (Staff)"
    assert "no data file" in opened({"Read me.pdf": "x"}).json()["error"]
    (tmp_path / "Survey_export.zip").write_bytes(b"PK\3\4 cut short")
    assert "damaged" in client.post("/files/open", json={"path": str(tmp_path / "Survey_export.zip")}).json()["error"]


@pytest.mark.skipif(not os.path.isdir("/proc/self/fd"), reason="only Linux says which files are open")
@pytest.mark.parametrize("name", ["old.xls", "two.xlsx", "one.xlsx", "book.csv", "study50.ods", "answers.rds", "workspace.RData", "clinic.db", "study.csv"])
def test_no_file_is_held_open_once_it_is_read(tmp_path, name, old_workbook):
    """On Windows a file still open cannot be moved, deleted or saved over."""
    path = tmp_path / name
    if name in ("two.xlsx", "one.xlsx", "book.csv"):
        book = openpyxl.Workbook()
        for sheet in [book.active, *([book.create_sheet("More")] if name == "two.xlsx" else [])]:
            for row_of in (["Age", "Town"], [31, "Hull"], [45, "Leeds"]):
                sheet.append(row_of)
        book.save(tmp_path / "made.xlsx")
        (tmp_path / "made.xlsx").rename(path)
    else:
        shutil.copy(DATA / name, path)
    gc.disable()                # which would close them sooner or later
    try:
        said = read_upload(str(path), name)
    except Problem as e:
        said = e
    finally:
        still = [f for f in os.listdir("/proc/self/fd") if os.path.exists(f"/proc/self/fd/{f}") and os.readlink(f"/proc/self/fd/{f}") == str(path)]
        gc.enable()
    assert not still and said is not None


@pytest.mark.parametrize("held, table", [
    ({"meta": {"page": 1}, "payload": {"responses": [{"x": 1}, {"x": 2}], "errors": []}}, {"x": [1, 2]}),
    ({"schema": {"fields": [{"name": "index", "type": "integer"}, {"name": "x", "type": "integer"}, {"name": "y", "type": "string"}]}, "data": [{"x": 1}, {"x": 2}]}, {"x": [1, 2]}),
    ({"data": [{"x": 1}], "included": [{"z": 1}, {"z": 2}]}, {"x": [1]}),
    ({"p1": {"a": 1, "seen": [{"on": 1}]}, "p2": {"a": 3, "seen": []}}, {"id": ["p1", "p2"], "a": [1, 3], "seen": ['[{"on": 1}]', None]}),
    ({"columns": ["a", "b"], "index": [0, 1], "data": [[1, "x"], [2, "y"]]}, {"a": [1, 2], "b": ["x", "y"]}),
    ({"p1": {"a": 1, "b": 2}, "p2": {"a": 3, "b": 4}}, {"id": ["p1", "p2"], "a": [1, 3], "b": [2, 4]}),
    ([{"who": {"home": {"city": "Leeds"}}}, {"who": {"home": {"city": "Hull"}}}, {"who": None}], {"who.home.city": ["Leeds", "Hull", None]}),
])
def test_json_as_other_programs_wrap_it(tmp_path, held, table):
    path = tmp_path / "a.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    df = read_upload(str(path), "a.json")[0]
    assert df.astype(object).where(df.notna(), None).to_dict("list") == table


def test_json_with_two_lists_of_records_asks_which(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps({"payload": {"responses": [{"x": 1}, {"x": 2}], "people": [{"who": "a"}, {"who": "b"}, {"who": "c"}]}}), encoding="utf-8")
    with pytest.raises(Problem) as told:
        read_upload(str(path), "a.json")
    assert [(t["name"], t["about"], t["rows"]) for t in told.value.extra["choose_table"]["tables"]] == [("payload.responses", "x", 2), ("payload.people", "who", 3)]
    df, _, details = read_upload(str(path), "a.json", table="payload.people")
    assert df["who"].tolist() == ["a", "b", "c"] and details["table"] == "payload.people"


def test_json_that_is_no_table_says_so(tmp_path):
    for held in ({"a": 1, "b": 2}, [1, 2, 3], {"a": {"x": 1}, "b": {"y": 2}}, []):
        (tmp_path / "a.json").write_text(json.dumps(held), encoding="utf-8")
        with pytest.raises(Problem, match="JSON"):
            read_upload(str(tmp_path / "a.json"), "a.json")


def spanned(value, down):
    return cell(value).replace("<table:table-cell ", f'<table:table-cell table:number-rows-spanned="{down}" table:number-columns-spanned="1" ', 1)


def timed(length):
    return f'<table:table-cell office:value-type="time" office:time-value="{length}"><text:p>shown</text:p></table:table-cell>'


def wrong(shown):
    """A formula that came to an error, as LibreOffice saves one."""
    return f'<table:table-cell table:formula="of:=1/0" office:value-type="string" office:string-value="" xmlns:calcext="urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0" calcext:value-type="error"><text:p>{shown}</text:p></table:table-cell>'


def test_an_ods_sheet_gets_what_an_excel_one_does(tmp_path):
    covered = "<table:covered-table-cell/>"
    path = ods(tmp_path / "m.ods", {"S": [
        row(cell("Team"), cell("Score"), cell("Began"), cell("Ran for")),
        row(spanned("North", 3), cell(4, "float"), timed("PT08H30M00S"), timed("PT01H30M00S")),
        row(covered, wrong("#DIV/0!"), timed("PT09H00M00S"), timed("PT26H00M00S")),
        row(covered, cell(6, "float"), timed("PT17H45M30S"), timed("PT00H00M30S")),
        row(spanned("South", 2), cell(7, "float"), timed("PT07H15M00S"), timed("PT02H00M00S")),
        row(covered, cell(9, "float"), timed("PT08H00M00S"), cell(None)), EDGE]})
    df, known, details = read_upload(path, "m.ods")
    assert df["Team"].tolist() == ["North"] * 3 + ["South"] * 2, "merged cells are filled down"
    assert df["Score"].fillna(-1).tolist() == [4, -1, 6, 7, 9], "an error is a gap, and the rest are numbers"
    assert df["Began"].astype(str).tolist() == ["08:30:00", "09:00:00", "17:45:30", "07:15:00", "08:00:00"]
    assert (df["Ran for"].dropna() / pd.Timedelta(minutes=1)).tolist() == [90, 1560, 0.5, 120], "one of them is over a day, so all are lengths of time"
    assert any("merged" in n.lower() for n in details["notes"])


def test_an_ods_sheet_that_repeats_its_way_past_the_limit_is_refused(tmp_path):
    path = ods(tmp_path / "wide.ods", {"S": [row(cell("x", repeat=16000), repeat=1000000)]})
    with pytest.raises(Problem, match="larger than Tally can open"):
        read_upload(path, "wide.ods")


def test_numbers_kept_in_single_precision_are_the_ones_that_were_typed(files, tmp_path):
    """A dose of 0.1 came in as 0.10000000149011612: a filter for 0.1 found
    nobody, and a group was called by all seventeen figures."""
    from tally_engine.datasets import read_in_pieces

    r = np.random.default_rng(1)
    df = pd.DataFrame({"dose": r.choice([0.1, 0.2, np.nan], 60).astype("float32"), "weight": r.normal(70, 9, 60).astype("float32"), "exact": r.normal(size=60)})
    path = str(tmp_path / "doses.dta")
    df.to_stata(path, write_index=False)
    whole, known, details = read_upload(path, "doses.dta")
    for meta in (files.adopt("d", whole, known, details), files.adopt("d", pieces := read_in_pieces(path, "doses.dta"), pieces.known, pieces.details)):
        got = files.read_frame(meta)
        assert set(got["dose"].dropna()) == {0.1, 0.2} and got["dose"].isna().sum() == df["dose"].isna().sum()
        assert (got["weight"] == df["weight"].astype("float64")).all() and (got["exact"] == df["exact"]).all(), "a measurement kept in full is left as it is"
