"""More ways in (readers.py): OpenDocument spreadsheets, jamovi files, JSON
and JSON Lines, and a table pasted from the clipboard."""

import json
import zipfile

import openpyxl
import pandas as pd
import pytest

from conftest import data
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
    assert [t["name"] for t in asked.value.extra["choose_table"]["tables"]] == ["One", "Two"]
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
    assert df["x"].tolist() == [1, 1, 1, 2] and df["y"].tolist() == ["a", "a", "a", "b"], "the empty row inside goes, as an empty case would"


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
        assert df["where.town"].tolist() == ["Leeds", "Hull"] and df["tags"].tolist() == ['["a", "b"]', "[]"], name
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
