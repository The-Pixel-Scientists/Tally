"""The engine's plumbing: formulas, reading uploads, Data menu changes, the
HTTP API as the interface calls it, the file store, the chooser and the
downloads."""

import datetime as dt
import io
import re
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import data, figures_only
from fastapi.testclient import TestClient
from scipy import stats

from tally_engine import chooser, datasets, transforms
from tally_engine.app import create_app
from tally_engine.expressions import FormulaError, evaluate, mask
from tally_engine.procedures import load_all

ME: dict = {}      # no request says whose files it means: there is one person


# ---------------------------------------------------------------- formulas

def first(result: dict, kind: str) -> dict:
    """The first block of one kind in a result (a result with one finding opens with its sentence)."""
    return [b for b in result["blocks"] if b["type"] == kind and not b.get("plain")][0]


def test_formulas_compute():
    df = pd.DataFrame({"a": [1.0, 2.0, np.nan, 4.0], "b": [10.0, 20.0, 30.0, 40.0], "t": ["x", "Yes", None, "yes "]})
    assert evaluate("a + b * 2", df).tolist()[:2] == [21.0, 42.0]
    assert np.isnan(evaluate("a + b", df)[2])
    assert evaluate("mean(a, b)", df).tolist() == [5.5, 11.0, 30.0, 22.0]              # mean of what is there
    assert evaluate("if(a >= 2, 1, 0)", df).tolist()[:2] == [0.0, 1.0]
    assert evaluate("lower(trim(t))", df).tolist()[3] == "yes"
    assert mask("a > 1 AND b < 40", df).tolist() == [False, True, False, False]        # a case a test cannot be made for is not selected
    assert mask("a <> 1", df).tolist() == [False, True, False, True]
    assert mask("missing(a) | a = 4", df).tolist() == [False, False, True, True]


def test_a_test_on_a_missing_value_is_missing():
    """Neither true nor false, as in SPSS: a question a person was never
    asked must not become an answer of "no" when a variable is computed from
    it. Where a yes or no is needed for every case (Select cases), missing
    counts as no."""
    df = pd.DataFrame({"a": [1.0, 2.0, np.nan, 4.0], "b": [10.0, 20.0, 30.0, np.nan], "t": ["x", "Yes", None, "yes "]})
    same = lambda formula, want: np.testing.assert_array_equal(evaluate(formula, df).to_numpy(dtype="float64"), np.array(want, dtype="float64"), err_msg=formula)
    gap = np.nan
    same("if(a = 1, 1, 0)", [1, 0, gap, 0])                  # the fault this guards: it used to give 0 for the third case
    same("a = 1", [1, 0, gap, 0])
    same("a <> 1", [0, 1, gap, 1])
    same("1 if a > 1 else 0", [0, 1, gap, 1])
    same("if(a > 1, 5)", [gap, 5, gap, 5])
    same("a in (1, 4)", [1, 0, gap, 1])
    same("a not in (1, 4)", [0, 1, gap, 0])
    same("any(a, 1, 2)", [1, 1, gap, 0])
    same("range(a, 1, 2)", [1, 1, gap, 0])
    same("1 < a <= 4", [0, 1, gap, 1])
    same("t = 'x'", [1, 0, gap, 0])
    same("contains(t, 'yes')", [0, 1, gap, 1])
    # and, or and not: false and anything is false, true or anything is true, and the rest is missing
    same("a >= 2 and b < 40", [0, 1, gap, gap])
    same("a < 2 and b < 40", [1, 0, gap, 0])
    same("a >= 2 or b < 40", [1, 1, 1, 1])
    same("a > 5 or b > 40", [0, 0, gap, gap])
    same("not (a = 1)", [0, 1, gap, 1])
    # tests add up as numbers, and a sum of them skips what cannot be said
    same("(a = 1) + (b = 10)", [2, 0, gap, gap])
    same("sum(a = 1, b = 10)", [2, 0, 0, 0])
    # the way to give such cases a value is to ask for them by name
    same("missing(a)", [0, 0, 1, 0])
    same("if(missing(a), 0, a)", [1, 2, 0, 4])
    same("if(missing(a), 0, if(a = 1, 1, 0))", [1, 0, 0, 0])
    assert evaluate("if(t = 'x', 'one', 'other')", df).isna().tolist() == [False, False, True, False]
    for formula in ("a = 1", "not (a = 1)", "a > 5 or b > 40", "a in (1, 4)", "a not in (1, 4)"):
        assert not mask(formula, df)[2], f"Select cases must not pick up a case that {formula} cannot be said of"


def test_one_of_a_list_that_holds_variables():
    df = pd.DataFrame({"q1": [1.0, 2, 3, None, 5], "q2": [1.0, 1, None, 1, None], "q3": [0.0, 2, 4, 1, None], "t": ["a", "b", "c", None, "e"], "u": ["a", "x", None, "d", "e"]})
    for formula, want in (("any(q1, q2, q3)", [1, 1, 0, None, None]), ("q1 in (q2, q3)", [1, 1, 0, None, None]), ("q1 not in (q2, q3)", [0, 0, 1, None, None]), ("any(1, q1, q2, q3)", [1, 1, 0, 1, 0]),
                          ("q1 in (q2, 3)", [1, 0, 1, None, 0]), ("t in (u, 'b')", [1, 1, 0, None, 1]), ("any('a', t, u)", [1, 0, 0, 0, 0]), ("range(q1, q2, q3)", [0, 1, None, None, None]), ("any(2, 1, 2)", [1] * 5)):
        assert [None if pd.isna(v) else v for v in evaluate(formula, df)] == want, formula


def test_a_formula_with_dates_counts_days_or_says_no():
    df = pd.DataFrame({"a": pd.to_datetime(["2024-01-31", "2023-12-25", None]), "b": pd.to_datetime(["2024-02-29", None, "2024-01-01"]), "n": [1.0, 2, None], "t": ["a", None, "bc"], "u": ["A", "x", "d"]})
    for formula, want in (("b - a", [29, None, None]), ("days_between(a, b)", [29, None, None]), ("range(a, '2024-01-01', '2024-12-31')", [1, 0, None]), ("a in ('2024-01-31', b)", [1, 0, None]), ("nvalid(a, b, n, t)", [4, 2, 2]),
                          ("nmiss(a, b, n, t)", [0, 2, 2]), ("contains(u, t)", [1, None, 0]), ("n in (2)", [0, 1, None]), ("(-8) ** (1 / 3)", [None] * 3), ("ln(0)", [None] * 3), ("if(missing(n / 0), 5, 1)", [5, 5, 5])):
        assert [None if pd.isna(v) else v for v in evaluate(formula, df)] == want, formula
    for formula, why in (("b + 1", "days_between"), ("mean(a, b)", "days_between"), ("round(a)", "days_between"), ("not a", "days_between"), ("number(a)", "days_between"), ("year(n)", "where a date is needed"), ("days_between(n, a)", "where a date is needed"),
                         ("ntile(n, 0)", "at least one group"), ("lag(3)", "give it one"), ("substr(t, 0, 2)", "from 1"), ("mean()", "wrong number of values")):
        with pytest.raises(FormulaError, match=why):
            evaluate(formula, df)


def test_rounding_is_what_a_person_would_do():
    """Halves go away from nought, as in SPSS and Excel, and a sum the computer holds a hair short of a whole number has reached it."""
    df = pd.DataFrame({"x": [0.58, 1.005, -2.5, 2.5, -0.3, 57.9999, 9007199254740991, 4503599627370497, np.nan, np.inf]})
    long = [9007199254740991, 4503599627370497, None, None]
    for formula, want in (("round(x)", [1, 1, -3, 3, 0, 58, *long]), ("trunc(x)", [0, 1, -2, 2, 0, 57, *long]), ("trunc(x * 100)", [58, 100, -250, 250, -30, 5799]), ("round(x, 2)", [0.58, 1.01, -2.5, 2.5, -0.3, 58])):
        got = [None if pd.isna(v) else v for v in evaluate(formula, df)]
        assert got[: len(want)] == want, formula
    assert not np.signbit(evaluate("round(x)", df)[4]), "nought has no minus"


@pytest.mark.parametrize("bad", ["__import__('os').system('id')", "a.real", "(lambda: 1)()", "a[0]", "[x for x in a]", "open('f')", "a; b", "f'{a}'", "exec('1')", "nosuch + 1"])
def test_formulas_refuse_anything_but_arithmetic(bad):
    with pytest.raises(FormulaError):
        evaluate(bad, pd.DataFrame({"a": [1.0], "b": [2.0]}))


# ---------------------------------------------------------------- reading files

def test_reads_csv_excel_and_spss(tmp_path):
    import pyreadstat

    df = pd.DataFrame({"id": [1, 2, 3], "sex": [1, 2, 9], "when": ["2026-01-05", "2026-02-11", "2026-03-20"], "note": ["a", "", "c"]})
    df.to_csv(tmp_path / "f.csv", index=False)
    got, known, details = datasets.read_upload(str(tmp_path / "f.csv"), "f.csv", None)
    got = datasets.maybe_dates(got)
    frame, variables = datasets.adopt_frame(got, known)
    kinds = {v["name"]: v["type"] for v in variables}
    assert kinds == {"id": "number", "sex": "number", "when": "date", "note": "text"} and details["format"] == "CSV" and pd.isna(frame["note"][1])
    df.to_excel(tmp_path / "f.xlsx", index=False)
    got, _, details = datasets.read_upload(str(tmp_path / "f.xlsx"), "f.xlsx", None)
    assert len(got) == 3 and details["format"] == "Excel"
    pyreadstat.write_sav(df[["id", "sex"]], str(tmp_path / "f.sav"), column_labels=["Person", "Sex of respondent"], variable_value_labels={"sex": {1: "Female", 2: "Male", 9: "Refused"}}, missing_ranges={"sex": [9]})
    got, known, details = datasets.read_upload(str(tmp_path / "f.sav"), "f.sav", None)
    frame, variables = datasets.adopt_frame(got, known)
    sex = [v for v in variables if v["name"] == "sex"][0]
    assert sex["label"] == "Sex of respondent" and sex["values"] == {"1": "Female", "2": "Male", "9": "Refused"} and sex["missing"] == [9.0] and sex["measure"] == "nominal"
    assert frame["sex"].tolist() == [1.0, 2.0, 9.0]                # the code stays in the data; analyses set it aside


def test_refuses_what_it_cannot_read(tmp_path):
    (tmp_path / "bad.sav").write_bytes(b"this is not an SPSS file")
    with pytest.raises(datasets.Problem):
        datasets.read_upload(str(tmp_path / "bad.sav"), "bad.sav", None)


# ---------------------------------------------------------------- the API

@pytest.fixture()
def client(store, tmp_path, monkeypatch):
    return TestClient(create_app(store))


def upload(client, df: pd.DataFrame, name="survey.csv", headers=ME) -> dict:
    raw = df.to_csv(index=False).encode()
    start = client.post("/uploads", json={"fileName": name, "size": len(raw)}, headers=headers).json()
    assert start["direct"] is False
    half = len(raw) // 2
    first = client.put(f"/uploads/{start['id']}/chunk", content=raw[:half], headers={**headers, "content-range": f"bytes 0-{half - 1}/{len(raw)}"})
    assert first.status_code == 308 and first.headers["range"] == f"bytes=0-{half - 1}"
    last = client.put(f"/uploads/{start['id']}/chunk", content=raw[half:], headers={**headers, "content-range": f"bytes {half}-{len(raw) - 1}/{len(raw)}"})
    assert last.status_code == 200
    done = client.post(f"/uploads/{start['id']}/finish", json={"fileName": name, "size": len(raw)}, headers=headers)
    assert done.status_code == 200, done.text
    return done.json()["file"]


def test_the_engine_keeps_files_where_it_is_told(tmp_path, monkeypatch):
    """app_factory builds the app from the environment: the files go in
    TALLY_DATA_DIR, and the data is read where it is kept."""
    from tally_engine import __version__
    from tally_engine.app import app_factory

    monkeypatch.setenv("TALLY_DATA_DIR", str(tmp_path / "data"))
    c = TestClient(app_factory())
    from tally_engine import addons

    assert c.get("/health").json() == {"status": "ok", "version": __version__, "storage": "local", "addons": addons.installed()}
    assert c.get("/catalogue").json()["procedures"]
    f = upload(c, data("binary"))
    kept = [p.name for p in (tmp_path / "data" / "files" / f["id"]).glob("data*.parquet")]
    assert len(kept) == 1 and kept[0].startswith("data-"), kept
    assert c.get(f"/files/{f['id']}/rows?limit=1").status_code == 200


def test_a_fault_is_logged_without_anything_from_the_data(store, tmp_path, monkeypatch, capsys):
    """An error nobody planned for can quote a value from the file in its own
    words ("could not convert string to float: 'Jane Smith'"). The person is
    told plainly that it went wrong; the log gets the kind of error and
    where it was raised, and not those words."""
    from tally_engine import app as engine_app

    def broken(*_a, **_k):
        raise ValueError("could not convert string to float: 'Jane Smith, 14 High Street'")

    # The test client raises any error that reaches the server's own handler
    # (the one that would write it out in full), so a 500 here shows the
    # error was caught before it.
    c = TestClient(engine_app.create_app(store=store))
    f = upload(c, data("study"))
    monkeypatch.setattr(engine_app, "run_procedure", broken)
    capsys.readouterr()
    r = c.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME)
    assert r.status_code == 500 and "Jane" not in r.text and "Something went wrong" in r.json()["error"]
    logged = capsys.readouterr()
    line = json.loads([l for l in logged.out.splitlines() if l.startswith("{")][-1])
    assert line["severity"] == "ERROR" and "ValueError" in line["message"] and "app.py:" in line["message"], line
    assert "Jane" not in logged.out + logged.err and "High Street" not in logged.out + logged.err


def test_catalogue_lists_every_analysis(client):
    cat = client.get("/catalogue", headers=ME).json()
    ids = {p["id"] for p in cat["procedures"]}
    assert len(ids) == len(load_all()) >= 55 and {"frequencies", "ttest_independent", "regression_logistic", "cox", "arima", "power"} <= ids
    assert {g["id"] for g in cat["goals"]} >= {"describe", "groups", "predict"}
    assert all(p["family"] in {f["id"] for f in cat["families"]} for p in cat["procedures"])
    for p in cat["procedures"]:
        assert p["title"] and p["question"].endswith("?"), p["id"]


def test_a_look_at_the_data_reads_only_the_cases_asked_for(client, monkeypatch):
    """A big file is stored in blocks of cases, and a window of the Data
    view opens only the blocks it falls in, wherever in the file it is."""
    import pyarrow.parquet as pq

    monkeypatch.setattr(datasets, "ROW_GROUP", 1000)
    n = 3500
    f = upload(client, pd.DataFrame({"case": np.arange(1, n + 1), "x": np.arange(n) * 2.0, "g": np.where(np.arange(n) % 2, "a", "b")}), "big.csv")
    opened = []
    real = pq.ParquetFile.read_row_groups
    monkeypatch.setattr(pq.ParquetFile, "read_row_groups", lambda self, groups, **kw: (opened.append(list(groups)), real(self, groups, **kw))[1])
    for offset, limit, blocks in ((0, 100, [0]), (950, 100, [0, 1]), (2000, 100, [2]), (3450, 100, [3])):
        opened.clear()
        got = client.get(f"/files/{f['id']}/rows?offset={offset}&limit={limit}&first=0&count=2", headers=ME).json()
        assert got["offset"] == offset and got["cols"] == ["case", "x"]
        assert [r[0] for r in got["rows"]] == list(range(offset + 1, min(n, offset + limit) + 1)), offset
        assert got["rows"][0][1] == offset * 2.0
        assert opened == [blocks], (offset, opened)
    past = client.get(f"/files/{f['id']}/rows?offset=9999&limit=100", headers=ME).json()
    assert past["rows"] == [] and past["total"] == n


def test_upload_open_run_and_download(client):
    f = upload(client, data("study"))
    assert f["rows"] == 600 and f["name"] == "survey"
    listed = client.get("/files", headers=ME).json()
    assert [x["id"] for x in listed["files"]] == [f["id"]]
    opened = client.get(f"/files/{f['id']}", headers=ME).json()["file"]
    assert {v["name"] for v in opened["variables"]} >= {"region", "score1"} and "delete_after" not in opened
    names = [v["name"] for v in opened["variables"]]
    rows = client.get(f"/files/{f['id']}/rows?offset=10&limit=5&first=0&count=2", headers=ME).json()
    assert rows["total"] == 600 and rows["cols"] == names[:2] == ["id", "region"] and rows["rows"][0][0] == 11 and len(rows["rows"]) == 5
    later = client.get(f"/files/{f['id']}/rows?first={names.index('score1')}&count=1&limit=1", headers=ME).json()
    assert later["cols"] == ["score1"] and len(later["rows"][0]) == 1
    run = client.post(f"/files/{f['id']}/run", json={"procedure": "ttest_independent", "spec": {"slots": {"vars": ["score1"], "by": ["gender"]}}}, headers=ME)
    assert run.status_code == 200, run.text
    result = run.json()["result"]
    assert result["title"] == "Independent-samples t-test" and result["id"] and "import pandas" in result["code"]
    bad = client.post(f"/files/{f['id']}/run", json={"procedure": "ttest_independent", "spec": {"slots": {"vars": ["score1"]}}}, headers=ME)
    assert bad.status_code == 400 and "Groups to compare" in bad.json()["error"]
    out = client.get(f"/files/{f['id']}/output", headers=ME).json()["results"]
    assert [r["id"] for r in out] == [result["id"]]
    for fmt, magic in (("docx", b"PK"), ("xlsx", b"PK"), ("html", b"<!doctype html>")):
        got = client.post(f"/files/{f['id']}/output/export", json={"format": fmt}, headers=ME)
        assert got.status_code == 200 and got.content.startswith(magic) and f"survey output.{fmt}" in got.headers["content-disposition"]
    assert "Welch" in client.post(f"/files/{f['id']}/output/export", json={"format": "html"}, headers=ME).text
    assert client.delete(f"/files/{f['id']}/output/{result['id']}", headers=ME).json()["ok"] is True
    assert client.get(f"/files/{f['id']}/output", headers=ME).json()["results"] == []
    csv = client.get(f"/files/{f['id']}/download?format=csv", headers=ME)
    assert pd.read_csv(io.BytesIO(csv.content)).shape == (600, 22)
    sav = client.get(f"/files/{f['id']}/download?format=sav", headers=ME)
    assert sav.status_code == 200 and sav.content[:4] == b"$FL2"


def test_an_export_takes_chart_pictures_from_the_page(client):
    import base64

    f = upload(client, data("study"))
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = [i for i, b in enumerate(result["blocks"]) if b["type"] == "chart"][0]
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    page = client.post(f"/files/{f['id']}/output/export", json={"format": "html", "images": {f"{result['id']}/{at}": "data:image/png;base64," + base64.b64encode(png).decode(), "x/1": "data:text/html;base64,PGI+"}}, headers=ME).text
    assert page.count("<img ") == 1 and "data:text/html" not in page
    word = client.post(f"/files/{f['id']}/output/export", json={"format": "docx", "images": {f"{result['id']}/{at}": "data:image/png;base64," + base64.b64encode(png).decode()}}, headers=ME)
    assert word.status_code == 200 and b"media/image" in word.content


def test_each_chart_is_described_with_its_data_in_every_export(client):
    """The page sends the words and the table it shows under each chart.
    Word gives the picture that description as its alternative text and
    puts the table under it; the web page does the same with a "Data
    behind the chart" section; Excel, which has no pictures, has them in
    place of the chart. Without them each export is as before."""
    import base64
    import zipfile

    from openpyxl import load_workbook

    f = upload(client, data("study"))
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = [i for i, b in enumerate(result["blocks"]) if b["type"] == "chart"][0]
    key = f"{result['id']}/{at}"
    png = "data:image/png;base64," + base64.b64encode(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")).decode()
    said = {"description": "A bar chart: North has the most people, at 31%.",
            "table": {"caption": "Region", "columns": ["Region", "Per cent"], "rows": [["North", "31"], ["=South", "24"]], "note": "Shows the first 2 of 4 bars."}}
    charts = {key: said, "x/1": {"description": 5}, "y/2": "words"}
    url = f"/files/{f['id']}/output/export"

    page = client.post(url, json={"format": "html", "images": {key: png}, "charts": charts}, headers=ME).text
    assert f'alt="{said["description"]}"' in page and "<summary>Data behind the chart</summary>" in page
    assert "<caption>Region</caption>" in page and "<th scope=\"row\" class=\"t\">North</th>" in page and "Shows the first 2 of 4 bars." in page
    bare = client.post(url, json={"format": "html", "charts": {key: {"description": "<b>bold</b>", "table": None}}}, headers=ME).text
    assert "<p>&lt;b&gt;bold&lt;/b&gt;</p>" in bare and "[Chart:" not in bare and "<details>" not in bare, "no picture: the words stand in its place"
    own = client.post(url, json={"format": "html"}, headers=ME).text
    assert "[Chart:" not in own and "<details>" not in own and "A bar chart of region, as a percentage" in own, "without the page's words, the engine's own stand in"
    assert "<strong>“1” was the most common answer for region</strong>" in own and "Source: survey · N = 600" in own

    word = client.post(url, json={"format": "docx", "images": {key: png}, "charts": charts}, headers=ME).content
    body = zipfile.ZipFile(io.BytesIO(word)).read("word/document.xml").decode()
    assert f'descr="{said["description"]}"' in body and body.count(said["description"]) == 2, "alternative text, and a line under the picture"
    assert all(t in body for t in ("Region", "North", "=South", "Shows the first 2 of 4 bars."))
    assert "“1” was the most common answer for region" in body and "Source: survey · N = 600" in body

    book = load_workbook(io.BytesIO(client.post(url, json={"format": "xlsx", "charts": charts}, headers=ME).content))
    cells = [(c.value, c.data_type) for row in book.worksheets[0].iter_rows() for c in row if c.value is not None]
    values = [v for v, _ in cells]
    assert said["description"] in values and "Shows the first 2 of 4 bars." in values and not any(str(v).startswith("[Chart:") for v in values)
    assert "“1” was the most common answer for region" in values and "Source: survey · N = 600" in values
    start = values.index(said["description"])
    assert values[start + 1: start + 8] == ["Region", "Region", "Per cent", "North", 31, "=South", 24]
    assert ("=South", "s") in cells, "a value that looks like a formula stays text"

    long = {key: {"description": "x" * 5000, "table": {"caption": "c", "columns": ["a"] * 80, "rows": [["1"] * 80] * 900}}}
    assert client.post(url, json={"format": "xlsx", "charts": long}, headers=ME).status_code == 200
    from tally_engine.export import chart_words

    cut = chart_words(long)[key]
    assert len(cut["description"]) == 2000 and len(cut["table"]["columns"]) == 50 and len(cut["table"]["rows"]) == 500 and len(cut["table"]["rows"][0]) == 50
    assert chart_words(charts).keys() == {key} and chart_words("nonsense") == {}


def test_a_kept_result_runs_again_on_another_file(client):
    """The page's "Run these on another file" posts each kept result's analysis and spec to the other
    file as they were kept. So a kept spec must be one the run call takes, and give the same answer on
    the same data."""
    study = data("study")
    a = upload(client, study, name="first wave.csv")
    b = upload(client, study.drop(columns=["income"]), name="second wave.csv")
    asks = [("frequencies", {"slots": {"vars": ["region"]}, "options": {"ci": True}}),
            ("crosstabs", {"slots": {"rows": ["transport"], "cols": ["region"]}, "options": {"col_pct": True, "compare": True}}),
            ("ttest_independent", {"slots": {"vars": ["score1"], "by": ["gender"]}}),
            ("regression_linear", {"slots": {"dependent": ["score1"], "covariates": ["age", "income"]}, "options": {"robust": True}})]
    for procedure, spec in asks:
        assert client.post(f"/files/{a['id']}/run", json={"procedure": procedure, "spec": spec}, headers=ME).status_code == 200, procedure
    kept = client.get(f"/files/{a['id']}/output", headers=ME).json()["results"]
    assert [r["procedure"] for r in kept] == [p for p, _ in asks], "oldest first, which is the order the page repeats them in"
    again = [client.post(f"/files/{b['id']}/run", json={"procedure": r["procedure"], "spec": r["spec"]}, headers=ME) for r in kept]
    assert [r.status_code for r in again] == [200, 200, 200, 400]
    for was, now in zip(kept[:3], again[:3]):
        assert figures_only(now.json()["result"]["blocks"], "source") == figures_only(was["blocks"], "source"), was["procedure"]
        assert {c["chart"]["footer"]["source"] for c in now.json()["result"]["blocks"] if c["type"] == "chart"} <= {"second wave"}
        assert now.json()["result"]["spec"] == was["spec"]
    assert "income" in again[3].json()["error"], "the variable the second file lacks is named, for the page to pass on"
    there = client.get(f"/files/{b['id']}/output", headers=ME).json()["results"]
    assert [r["procedure"] for r in there] == [p for p, _ in asks[:3]], "kept with the file they were run on"
    assert len(client.get(f"/files/{a['id']}/output", headers=ME).json()["results"]) == 4, "and nothing changes on the first"


def test_the_whole_output_runs_again_on_another_file_and_says_what_it_could_not(client):
    """One call runs a file's kept analyses on another: each as it was
    asked, the person's headings and notes coming too, and one the other
    file cannot run is listed with the reason instead of stopping the rest.
    The other file's data is never changed."""
    study = data("study")
    a = upload(client, study, name="first wave.csv")
    b = upload(client, study.drop(columns=["income"]), name="second wave.csv")
    asks = [("frequencies", {"slots": {"vars": ["region"]}, "options": {"ci": True}}),
            ("regression_linear", {"slots": {"dependent": ["score1"], "covariates": ["age", "income"]}}),
            ("ttest_independent", {"slots": {"vars": ["score1"], "by": ["gender"]}})]
    ran = [client.post(f"/files/{a['id']}/run", json={"procedure": p, "spec": s}, headers=ME).json()["result"] for p, s in asks]
    head = client.post(f"/files/{a['id']}/output", json={"kind": "heading", "text": "Wave one"}, headers=ME).json()["item"]
    client.patch(f"/files/{a['id']}/output", json={"order": [head["id"]] + [r["id"] for r in ran]}, headers=ME)
    client.patch(f"/files/{a['id']}/output/{ran[2]['id']}", json={"note": "Women score higher."}, headers=ME)
    client.patch(f"/files/{a['id']}/output/{ran[2]['id']}", json={"left_out": True}, headers=ME)
    before = client.get(f"/files/{b['id']}", headers=ME).json()["file"]
    out = client.post(f"/files/{b['id']}/output/replay", json={"from": a["id"]}, headers=ME).json()
    assert [r.get("kind") or r["procedure"] for r in out["results"]] == ["heading", "frequencies", "ttest_independent"]
    assert out["skipped"] == [{"id": ran[1]["id"], "title": ran[1]["title"], "reason": out["skipped"][0]["reason"]}] and "income" in out["skipped"][0]["reason"]
    assert figures_only(out["results"][1]["blocks"], "source") == figures_only(ran[0]["blocks"], "source") and out["results"][2]["note"] == "Women score higher."
    assert [bool(r.get("left_out")) for r in out["results"]] == [False, False, True], "what is left out of that report is left out of this one"
    assert out["results"][0]["id"] != head["id"] and out["results"][1]["id"] != ran[0]["id"], "each is a new item of this file's"
    assert client.get(f"/files/{b['id']}/output", headers=ME).json()["results"] == out["results"]
    after = client.get(f"/files/{b['id']}", headers=ME).json()["file"]
    assert after["tag"] == before["tag"] and after["steps"] == [], "the data is as it was"
    some = client.post(f"/files/{b['id']}/output/replay", json={"from": a["id"], "ids": [ran[0]["id"]]}, headers=ME).json()
    assert [r["procedure"] for r in some["results"]] == ["frequencies"] and some["skipped"] == []
    none = client.post(f"/files/{b['id']}/output/replay", json={"from": a["id"], "ids": [head["id"], ran[1]["id"]]}, headers=ME).json()
    assert none["results"] == [] and len(none["skipped"]) == 1, "nothing ran, so not even the heading is added"
    assert client.post(f"/files/{b['id']}/output/replay", json={"from": "nope"}, headers=ME).status_code == 404


def test_headings_and_notes_go_among_the_results_and_into_each_download(client):
    import zipfile

    from openpyxl import load_workbook

    f = upload(client, data("study"))
    url = f"/files/{f['id']}/output"
    first = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    second = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["gender"]}}}, headers=ME).json()["result"]
    head = client.post(url, json={"kind": "heading", "text": "  Where\tpeople live  "}, headers=ME).json()
    assert head["item"]["text"] == "Where people live" and head["results"][-1]["id"] == head["item"]["id"]
    note = client.post(url, json={"kind": "note", "text": "Most are in the North.\n\n\n\nSee the map.", "after": first["id"]}, headers=ME).json()["item"]
    assert note["text"] == "Most are in the North.\n\nSee the map."
    order = [r["id"] for r in client.get(url, headers=ME).json()["results"]]
    assert order == [first["id"], note["id"], second["id"], head["item"]["id"]]
    for bad in ({"kind": "chart", "text": "x"}, {"kind": "note", "text": "   "}, {"kind": "note", "text": "x", "after": "gone"}):
        assert client.post(url, json=bad, headers=ME).status_code in (400, 404), bad
    for bad in (order[:-1], order + [order[0]], order[:-1] + ["other"], "all"):
        assert client.patch(url, json={"order": bad}, headers=ME).status_code == 400, bad
    want = [head["item"]["id"], first["id"], note["id"], second["id"]]
    assert [r["id"] for r in client.patch(url, json={"order": want}, headers=ME).json()["results"]] == want
    assert client.patch(f"{url}/{note['id']}", json={"text": "Most live in the North."}, headers=ME).json()["item"]["text"] == "Most live in the North."
    assert client.patch(f"{url}/{first['id']}", json={"text": "x"}, headers=ME).status_code == 400, "a result's own words are the analysis's"
    assert client.patch(f"{url}/{note['id']}", json={"note": "x"}, headers=ME).status_code == 400
    assert client.patch(f"{url}/{second['id']}", json={"note": "Evenly split."}, headers=ME).json()["item"]["note"] == "Evenly split."
    assert client.patch(f"{url}/gone", json={"note": "x"}, headers=ME).status_code == 404
    page = client.post(f"{url}/export", json={"format": "html"}, headers=ME).text
    at = [page.index(t) for t in ("Where people live", first["title"], "Most live in the North.", "Evenly split.")]
    assert at == sorted(at) and "2 results." in page
    word = client.post(f"{url}/export", json={"format": "docx"}, headers=ME).content
    body = zipfile.ZipFile(io.BytesIO(word)).read("word/document.xml").decode()
    at = [body.index(t) for t in ("Where people live", "Most live in the North.", "Evenly split.")]
    assert at == sorted(at) and "2 results." in body
    book = load_workbook(io.BytesIO(client.post(f"{url}/export", json={"format": "xlsx"}, headers=ME).content))
    cells = [[c.value for c in row if c.value is not None] for ws in book.worksheets for row in ws.iter_rows()]
    flat = [v for row in cells for v in row]
    assert len(book.worksheets) == 2 and flat[0] == "Where people live" and "Most live in the North." in flat and "Evenly split." in flat
    script = client.post(f"{url}/export", json={"format": "py"}, headers=ME).text
    assert "Where people live" not in script and "Evenly split" not in script
    assert client.patch(f"{url}/{second['id']}", json={"note": ""}, headers=ME).json()["item"].get("note") is None


def test_a_chart_keeps_the_changes_a_person_made_to_it(client):
    """Issue #87: the page sends a chart's edits; the engine keeps them with
    the result, checked and cut to length, and gives them back."""
    f = upload(client, data("study"))
    url = f"/files/{f['id']}/output"
    ran = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = next(i for i, b in enumerate(ran["blocks"]) if b["type"] == "chart")
    edits = {"headline": "  The North\tled  ", "order": ["East", 3], "highlight": ["North"], "notes": [{"at": "North", "text": "New clinic"}, {"at": "South", "text": " "}, "x"],
             "size": "slide", "colour": "red", "x_label": "Region"}
    item = client.patch(f"{url}/{ran['id']}", json={"chart": at, "edits": edits}, headers=ME).json()["item"]
    assert item["chart_edits"] == {str(at): {"headline": "The North led", "x_label": "Region", "order": ["East"], "highlight": ["North"], "notes": [{"at": "North", "text": "New clinic"}], "size": "slide"}}
    kept = next(r for r in client.get(url, headers=ME).json()["results"] if r["id"] == ran["id"])
    assert kept["chart_edits"] == item["chart_edits"]
    for bad in ({"chart": 0, "edits": {}}, {"chart": at, "edits": "x"}, {"chart": 99, "edits": {}}):
        assert client.patch(f"{url}/{ran['id']}", json=bad, headers=ME).status_code == 400, bad
    assert "chart_edits" not in client.patch(f"{url}/{ran['id']}", json={"chart": at, "edits": None}, headers=ME).json()["item"]


def test_only_some_kinds_of_file_are_taken(client):
    r = client.post("/uploads", json={"fileName": "virus.exe", "size": 10}, headers=ME)
    assert r.status_code == 400 and "CSV, Excel" in r.json()["error"]
    from tally_engine.datasets import UPLOAD_LIMIT

    over = client.post("/uploads", json={"fileName": "big.csv", "size": UPLOAD_LIMIT + 1}, headers=ME)
    assert over.status_code == 400 and "an eighth of its memory" in over.json()["error"]


def test_data_menu_changes_and_undo(client):
    f = upload(client, data("study"))
    url = f"/files/{f['id']}/transform"
    done = client.post(url, json={"op": "compute", "target": "older", "expr": "if(age >= 50, 1, 0)", "label": "Aged 50 or more"}, headers=ME).json()
    older = [v for v in done["file"]["variables"] if v["name"] == "older"][0]
    assert older["label"] == "Aged 50 or more" and done["file"]["can_undo"] is True
    bad = client.post(url, json={"op": "compute", "target": "x", "expr": "__import__('os')"}, headers=ME)
    assert bad.status_code == 400
    client.post(url, json={"op": "recode", "vars": ["region"], "into": ["half"], "rules": [{"from": {"lo": 1, "hi": 2}, "to": 1}, {"from": "else", "to": 2}], "value_labels": {"1": "North or South", "2": "East or West"}}, headers=ME)
    client.post(url, json={"op": "variable", "name": "gender", "values": {"1": "Women", "2": "Men"}, "measure": "nominal", "label": "Gender"}, headers=ME)
    said = client.post(url, json={"op": "select", "expr": "older = 1"}, headers=ME).json()
    assert "cases are in use" in said["say"] and said["file"]["filter"] == {"expr": "older = 1", "words": "Aged 50 or more is “Yes”", "picked": [{"var": "older", "answers": [1]}]}
    client.post(url, json={"op": "weight", "var": "wt"}, headers=ME)
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["half"], "cols": ["gender"]}}}, headers=ME).json()["result"]
    assert result["context"] == {"weight": "wt", "filter": "older = 1", "split": [], "filter_words": "Aged 50 or more is “Yes”"}
    table = first(result, "table")
    assert {r["row"] for r in table["rows"]} >= {"North or South", "East or West"} and any(c["label"] == "Women" for c in table["columns"])
    client.post(url, json={"op": "delete_variables", "vars": ["half"]}, headers=ME)
    back = client.post(f"/files/{f['id']}/undo", headers=ME).json()["file"]
    assert "half" in {v["name"] for v in back["variables"]} and back["can_undo"] is True, "the earlier changes can still be undone"
    assert [s["op"] for s in back["steps"]] == ["compute", "recode", "variable", "select", "weight"]
    # Undo takes back the last change and only that one, whether it changed the data or the settings.
    client.post(url, json={"op": "compute", "target": "twice", "expr": "age * 2"}, headers=ME)
    split = client.post(url, json={"op": "split", "vars": ["gender"]}, headers=ME).json()["file"]
    assert split["split"] == ["gender"] and split["can_undo"] is True
    client.patch(f"/files/{f['id']}", json={"name": "Renamed since"}, headers=ME)
    back = client.post(f"/files/{f['id']}/undo", headers=ME).json()["file"]
    assert back["split"] == [] and back["weight"] == "wt" and "twice" in {v["name"] for v in back["variables"]} and back["name"] == "Renamed since"
    assert back["can_undo"] is True and back["steps"][-1]["op"] == "compute"
    at = [v["name"] for v in back["variables"]].index("twice")
    assert client.get(f"/files/{f['id']}/rows?offset=0&limit=1&first={at}&count=1", headers=ME).json()["cols"] == ["twice"]
    for _ in range(6):
        gone = client.post(f"/files/{f['id']}/undo", headers=ME).json()["file"]
    assert gone["steps"] == [] and gone["can_undo"] is False and gone["weight"] is None and "older" not in {v["name"] for v in gone["variables"]}
    assert client.post(f"/files/{f['id']}/undo", headers=ME).status_code == 400
    made = client.post(url, json={"op": "aggregate", "by": ["region"], "measures": [{"var": "score1", "fn": "mean"}]}, headers=ME).json()
    assert made["new_file"]["name"].endswith("(aggregated)") and len(client.get("/files", headers=ME).json()["files"]) == 2


def test_rename_duplicate_delete(client):
    f = upload(client, data("binary"))
    assert client.patch(f"/files/{f['id']}", json={"name": "  Yes and no  "}, headers=ME).json()["file"]["name"] == "Yes and no"
    assert client.patch(f"/files/{f['id']}", json={"name": ""}, headers=ME).status_code == 400
    copy = client.post(f"/files/{f['id']}/duplicate", headers=ME).json()["file"]
    assert copy["id"] != f["id"] and copy["rows"] == f["rows"]
    assert client.delete(f"/files/{f['id']}", headers=ME).json()["name"] == "Yes and no"
    assert [x["id"] for x in client.get("/files", headers=ME).json()["files"]] == [copy["id"]]


def test_an_analysis_with_no_file(client):
    r = client.post("/run", json={"procedure": "power", "spec": {"options": {"test": "anova", "solve": "n", "effect": 0.25, "groups": 4}}}, headers=ME)
    assert r.status_code == 200 and "needs 45 cases in each group" in first(r.json()["result"], "sentence")["text"]
    assert client.post("/run", json={"procedure": "frequencies", "spec": {}}, headers=ME).status_code == 400


def test_slow_work_is_kept_off_the_event_loop(client, monkeypatch):
    """A route that waits for the request's body runs on the one event loop,
    and while it works nobody else is answered. So reading an upload, a
    change to the data, an analysis, a copy, a wave and an export are each
    handed to a thread, where no loop is running."""
    import asyncio

    from tally_engine import app as engine_app
    from tally_engine import export as exporting

    reached, on_loop = set(), []

    def watch(owner, name):
        real = getattr(owner, name)

        def watched(*a, **k):
            reached.add(name)
            try:
                asyncio.get_running_loop()
                on_loop.append(name)
            except RuntimeError:            # no loop in this thread: it is a worker's
                pass
            return real(*a, **k)
        monkeypatch.setattr(owner, name, watched)

    slow = ((engine_app, "read_upload"), (transforms, "apply"), (engine_app, "run_procedure"), (datasets.Files, "duplicate"), (exporting, "export"))
    for owner, name in slow:
        watch(owner, name)
    f = upload(client, data("binary"))
    url = f"/files/{f['id']}"
    for path, sent in ((f"{url}/transform", {"op": "compute", "target": "d", "expr": "a + b"}), (f"{url}/run", {"procedure": "frequencies", "spec": {"slots": {"vars": ["a"]}}}),
                       ("/run", {"procedure": "power", "spec": {"options": {"test": "anova", "solve": "n", "effect": 0.25, "groups": 4}}}),
                       (f"{url}/duplicate", {}), (f"{url}/output/export", {"format": "xlsx"})):
        r = client.post(path, json=sent, headers=ME)
        assert r.status_code == 200, (path, r.text)
    assert reached == {name for _, name in slow}
    assert on_loop == [], f"ran on the event loop, where it holds up every other request: {on_loop}"


def test_a_save_while_the_data_is_being_read_does_not_get_in_its_way(study, files):
    """The page asks for a file's cases and its data check together, and a
    change can land while either is reading. Each save writes the data under
    a new name, so a read that has the old file open carries on, and the old
    file goes once nothing points at it."""
    from pathlib import Path

    s = study(data("binary"))
    old = Path(files.local_parquet(s.meta))
    with open(old, "rb") as reading:            # a read part-way through
        df = files.read_frame(s.meta)
        df["d"] = df["a"]
        meta = files.save(s.meta, df)
        new = Path(files.local_parquet(meta))
        assert new != old and new.is_file()
        assert reading.read(4) == b"PAR1"
    assert len(files.read_frame(meta)) == 600 and "d" in files.read_frame(meta).columns
    files._sweep(meta)
    assert sorted(p.name for p in new.parent.glob("data*.parquet")) == sorted([new.name, old.name]), "the old one is kept for Undo"
    files.undo(meta["id"])
    assert sorted(p.name for p in new.parent.glob("data*.parquet")) == sorted([new.name, old.name]), "and the new one for Redo, until the next change"
    files.record_step(files.read_meta(meta["id"]), {"op": "variables"})
    assert sorted(p.name for p in new.parent.glob("data*.parquet")) == [old.name]



def test_an_excel_download_keeps_text_that_starts_with_an_equals_sign_as_text(study):
    """openpyxl writes "=2+3" as a formula, and Excel would work it out when
    the download is opened. An answer someone typed is text and stays text,
    in the data, in the list of variables and in the results."""
    from openpyxl import load_workbook

    from tally_engine import export as exporting

    typed = ["=2+3", '=HYPERLINK("https://example.invalid/?"&A2,"note")', "plain"]
    s = study(pd.DataFrame({"answer": typed, "n": [1.0, 2.0, 3.0]}))
    s.meta["variables"][0]["label"] = "=1+1"
    book = load_workbook(io.BytesIO(datasets.export_frame(s.files.read_frame(s.meta), s.meta, "xlsx", False)[0]))
    assert [(c.value, c.data_type) for c in book["Data"]["A"][1:]] == [(t, "s") for t in typed]
    assert (book["Variables"]["B2"].value, book["Variables"]["B2"].data_type) == ("=1+1", "s")
    result = {"title": typed[0], "blocks": [{"type": "sentence", "text": typed[0]}, {"type": "table", "title": typed[0], "columns": [{"key": "k", "label": typed[0], "format": "text"}], "rows": [{"k": t} for t in typed], "footnotes": [typed[0]]}]}
    sheet = load_workbook(io.BytesIO(exporting.export([result], {"name": typed[0]}, "xlsx")[0])).worksheets[0]
    cells = [c for row in sheet.iter_rows() for c in row if c.value is not None]
    assert {c.data_type for c in cells} == {"s"} and typed[1] in [c.value for c in cells]


def test_compute_leaves_a_question_that_was_not_asked_missing(client):
    """A follow-up put to some people only. "Said yes" worked out from it is
    1 or 0 for those who were asked and missing for the rest, so its mean is
    a share of the people asked and not of everyone."""
    df = pd.DataFrame({"id": np.arange(1.0, 11.0), "asked": [1.0] * 6 + [0.0] * 4, "follow": [1.0, 1.0, 2.0, 2.0, 2.0, 98.0] + [np.nan] * 4})
    f = upload(client, df, "followup.csv")
    url = f"/files/{f['id']}"
    client.post(f"{url}/transform", json={"op": "variable", "name": "follow", "missing": [98]}, headers=ME)
    for target, expr in (("yes", "if(follow = 1, 1, 0)"), ("yes2", "follow = 1"), ("yes3", "if(missing(follow), 0, follow = 1)")):
        assert client.post(f"{url}/transform", json={"op": "compute", "target": target, "expr": expr}, headers=ME).status_code == 200
    window = client.get(f"{url}/rows?offset=0&limit=20", headers=ME).json()
    col = lambda name: [None if row[window["cols"].index(name)] is None else float(row[window["cols"].index(name)]) for row in window["rows"]]
    assert col("yes") == col("yes2") == [1.0, 1.0, 0.0, 0.0, 0.0, None, None, None, None, None]      # "don't know" and "not asked" stay missing
    assert col("yes3") == [1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]                        # unless they are asked for by name
    mean = lambda v: first(client.post(f"{url}/run", json={"procedure": "descriptives", "spec": {"slots": {"vars": [v]}}}, headers=ME).json()["result"], "table")["rows"][0]
    assert mean("yes")["mean"] == pytest.approx(0.4) and mean("yes")["n"] == 5 and mean("yes3")["mean"] == pytest.approx(0.2)


def test_aggregate_reads_the_file_as_an_analysis_does(files):
    """Its weight, its filter and its marked codes. The file it makes agrees
    with the Means analysis run on the file it was made from."""
    from conftest import Study
    from test_compare import KNOWN

    st = Study(files, data("study"), known={**KNOWN, "visits": {"missing": [0]}}, weight="wt")
    asks = [{"var": "score1", "fn": fn} for fn in ("mean", "median", "sum", "sd", "min", "max", "n", "pct_gt0")] + [{"var": "visits", "fn": "mean"}, {"var": "transport", "fn": "first"}]
    done = transforms.apply(files, st.meta["id"], "aggregate", {"by": ["region"], "measures": asks})
    assert "weighted by wt" in done["say"] and "counts of cases are not weighted" in done["say"]
    made = files.read_meta(done["new_file"]["id"])
    out = files.read_frame(made)
    labels = {v["name"]: v.get("label") for v in made["variables"]}
    assert labels["score1_mean"].startswith("Weighted mean of") and labels["score1_min"].startswith("Minimum of") and labels["N_weighted"] == "Weighted number of cases (sum of wt)"
    means = st.run("means", {"stats": ["n", "mean", "median", "sd", "sum", "min", "max"]}, vars=["score1", "visits"], by=["region"])
    df = data("study")
    for i, region in enumerate(sorted(df.region.unique())):
        part = df[df.region == region]
        row = [r for r in means.table("score1")["rows"] if not r.get("_total")][i]
        got = out.iloc[i]
        assert got["N_cases"] == len(part) and got["N_weighted"] == pytest.approx(part.wt.sum())
        for stat in ("mean", "median", "sd", "sum", "min", "max"):
            assert got[f"score1_{stat}"] == pytest.approx(row[stat], rel=1e-9), (region, stat)
        assert got["score1_n"] == row["n"] and got["score1_mean"] == pytest.approx(np.average(part.score1, weights=part.wt))
        seen = part[part.visits != 0]
        assert got["visits_mean"] == pytest.approx(np.average(seen.visits, weights=seen.wt)), "a marked code is left out of a summary"
        assert got["score1_mean"] != pytest.approx(part.score1.mean(), rel=1e-4), "the weight must make a difference in the made-up study, or this proves nothing"
    # with a filter on, only its cases; with the weight off, plain means and no weighted count
    transforms.apply(files, st.meta["id"], "select", {"mode": "filter", "expr": "gender = 1"})
    done = transforms.apply(files, st.meta["id"], "aggregate", {"by": ["region", "satisfied"], "measures": [{"var": "score1", "fn": "mean"}]})
    out = files.read_frame(files.read_meta(done["new_file"]["id"]))
    women = df[df.gender == 1]
    assert "Only the cases where gender = 1 were used." in done["say"] and out["N_cases"].sum() == len(women) and len(out) == women.groupby(["region", "satisfied"]).ngroups
    one = women[(women.region == out.region[0]) & (women.satisfied == out.satisfied[0])]
    assert out.score1_mean[0] == pytest.approx(np.average(one.score1, weights=one.wt))
    transforms.apply(files, st.meta["id"], "select", {"mode": "all"})
    transforms.apply(files, st.meta["id"], "weight", {"var": None})
    done = transforms.apply(files, st.meta["id"], "aggregate", {"by": ["region"], "measures": [{"var": "score1", "fn": "mean"}, {"var": "score1", "fn": "sd"}]})
    made = files.read_meta(done["new_file"]["id"])
    out = files.read_frame(made)
    assert "weighted" not in done["say"] and "N_weighted" not in out.columns and [v.get("label") for v in made["variables"] if v["name"] == "score1_mean"][0].startswith("Mean of")
    assert out.score1_mean.tolist() == pytest.approx(df.groupby("region").score1.mean().tolist()) and out.score1_sd.tolist() == pytest.approx(df.groupby("region").score1.std().tolist())
    # a frequency weight counts each case that many times
    counted = Study(files, pd.DataFrame({"g": [1.0, 1.0, 2.0], "x": [10.0, 20.0, 5.0], "k": [3.0, 1.0, 2.0]}), weight="k", design={"kind": "frequency", "strata": None, "cluster": None})
    done = transforms.apply(files, counted.meta["id"], "aggregate", {"by": ["g"], "measures": [{"var": "x", "fn": "mean"}, {"var": "x", "fn": "sd"}]})
    out = files.read_frame(files.read_meta(done["new_file"]["id"]))
    assert out.N_cases.tolist() == [4.0, 2.0] and out.x_mean.tolist() == pytest.approx([12.5, 5.0]) and out.x_sd[0] == pytest.approx(np.std([10, 10, 10, 20], ddof=1)) and "counted k times" in done["say"]


def test_a_change_with_a_variable_twice_or_none_works_or_says_so(files):
    """What random choices in the Data menu's dialogs found: each used to stop with an error nobody planned for."""
    from conftest import Study

    st = Study(files, data("study"), weight="wt")
    fid = st.meta["id"]

    def frame_of(done):
        return files.read_frame(files.read_meta(done["new_file"]["id"]))

    # a file Aggregate made is aggregated again, by its own count of cases, which is also what is summarised
    once = transforms.apply(files, fid, "aggregate", {"by": ["region", "gender", "region"], "measures": []})
    first_made = frame_of(once)
    assert list(first_made.columns) == ["region", "gender", "N_cases", "N_weighted"]
    again = frame_of(transforms.apply(files, once["new_file"]["id"], "aggregate", {"by": ["N_cases"], "measures": [{"var": "N_cases", "fn": "mean"}]}))
    assert list(again.columns) == ["N_cases", "N_cases_2", "N_cases_mean"] and again.N_cases_mean.tolist() == again.N_cases.tolist() == sorted(first_made.N_cases.unique())
    # weighted, summarising the variable it groups by
    own = frame_of(transforms.apply(files, fid, "aggregate", {"by": ["gender"], "measures": [{"var": "gender", "fn": "mean"}]}))
    assert own.gender_mean.tolist() == pytest.approx(own.gender.tolist())

    transforms.apply(files, fid, "sort", {"by": [{"var": "age", "dir": "desc"}, {"var": "age", "dir": "asc"}]})
    ages = files.read_frame(files.read_meta(fid)).age.dropna()
    assert ages.is_monotonic_decreasing, "a variable given twice sorts by its first place"
    transforms.apply(files, fid, "reorder", {"order": ["age", "wt", "age"]})
    assert [v["name"] for v in files.read_meta(fid)["variables"]][:3] == ["age", "wt", next(c for c in data("study").columns if c not in ("age", "wt"))]

    for op, o, says in [
        ("restructure", {"to": "long", "id": ["score1"], "vars": ["score1", "score2"]}, "score1 is chosen both as"),
        ("restructure", {"to": "wide", "id": ["region"], "index": "region", "vars": ["score1"]}, "region is chosen both as"),
        ("restructure", {"to": "wide", "id": ["region"], "vars": ["score1"]}, "says which measurement a row is"),
        ("aggregate", {"by": ["region"], "measures": [{"fn": "mean"}]}, "variable to summarise"),
        ("autorecode", {"into": "x"}, "Choose a variable"),
        ("dummies", {}, "Choose a variable"),
        ("sort", {"by": [{"dir": "asc"}]}, "variable to sort by"),
        ("recode", {"vars": ["age"], "into": ["band"], "rules": [{"from": {"lo": "young", "hi": 30}, "to": 1}]}, "“young” is not one"),
        ("bins", {"var": "age", "into": "band", "method": "cutpoints", "cuts": ["30", "old"]}, "“old” is not a number"),
        ("bins", {"var": "age", "into": "band", "n": "a few"}, "between 2 and 20 bands"),
        ("select", {"mode": "sample", "n": 10, "seed": -1}, "seed is a whole number"),
        ("select", {"mode": "sample", "n": 10, "seed": 0.5}, "seed is a whole number"),
        ("select", {"mode": "sample", "n": 10, "seed": "0.5"}, "seed is a whole number"),
        ("standardise", {"vars": []}, "at least one variable to standardise"),
    ]:
        with pytest.raises(datasets.Problem, match=says):
            transforms.apply(files, fid, op, o)


def test_the_seed_of_a_random_sample_is_used_as_it_is_given(files):
    """Two seeds beyond what a float can tell apart (2 to the 53) are two
    samples, and the same seed, typed or sent as a number, is the same one."""
    from conftest import Study

    def picked(seed):
        st = Study(files, data("study"))
        transforms.apply(files, st.meta["id"], "select", {"mode": "sample", "n": 50, "seed": seed})
        return files.read_frame(files.read_meta(st.meta["id"]))["sample_"].tolist()

    big = 2 ** 53
    assert picked(big) != picked(big + 1) and picked(big + 1) == picked(str(big + 1))
    assert picked(7) == picked("7") == picked(7.0)


# ---------------------------------------------------------------- the chooser

def test_chooser_follows_the_textbook(files):
    from conftest import Study
    from test_compare import KNOWN

    meta = Study(files, data("study"), known={**KNOWN, "worry": {"measure": "ordinal"}, "satisfied": {"measure": "nominal"}}).meta
    first = lambda goal, **slots: (chooser.suggest(meta, goal, slots) or [{"procedure": None}])[0]["procedure"]
    assert first("groups", outcome=["score1"], groups=["gender"]) == "ttest_independent"
    assert first("groups", outcome=["score1"], groups=["region"]) == "anova_oneway"
    assert first("groups", outcome=["worry"], groups=["gender"]) == "mann_whitney"
    assert first("groups", outcome=["worry"], groups=["region"]) == "kruskal_wallis"
    assert first("groups", outcome=["satisfied"], groups=["region"]) == "crosstabs"
    assert first("groups", outcome=["score1"], groups=["region", "gender"]) == "anova_factorial"
    assert first("groups", outcome=["score1"], groups=["region"], allow=["age"]) == "anova_factorial"
    assert first("repeated", measures=["score1", "score2"]) == "ttest_paired"
    assert first("repeated", measures=["score1", "score2", "score3"]) == "anova_repeated"
    assert first("repeated", measures=["q1", "q2", "q3"]) in ("anova_repeated", "friedman")
    assert first("relate", vars=["score1", "age"]) == "correlations"
    assert first("relate", vars=["region", "transport"]) == "crosstabs"
    assert first("predict", outcome=["satisfied"], predictors=["age", "gender"]) == "regression_logistic"
    assert first("predict", outcome=["score1"], predictors=["age", "gender"]) == "regression_linear"
    assert first("predict", outcome=["worry"], predictors=["age"]) == "regression_ordinal"
    assert first("predict", outcome=["transport"], predictors=["age"]) == "regression_multinomial"
    assert first("predict", outcome=["score1"], predictors=["age"], cluster=["clinic"]) == "mixed"
    assert first("predict", outcome=["satisfied"], predictors=["age"], cluster=["clinic"]) == "mixed"
    assert first("survival", time=["time"], event=["event"], by=["gender"]) == "kaplan_meier"
    assert first("survival", time=["time"], event=["event"], by=["gender", "age"]) == "cox"
    assert first("scale", items=["q1", "q2", "q3"]) == "reliability"
    assert first("groups", outcome=["score1"]) is None                                      # a role is still empty
    procs = load_all()
    for goal in chooser.goals():
        for s in chooser.suggest(meta, goal["id"], {"vars": ["score1", "score2", "age"], "outcome": ["score1"], "groups": ["region"], "measures": ["score1", "score2"], "predictors": ["age", "gender"],
                                                    "items": ["q1", "q2", "q3"], "time": ["time"], "event": ["event"], "series": ["score1"]}):
            p = procs[s["procedure"]]
            assert set(s["slots"]) <= {x.id for x in p.slots} and set(s["options"]) <= {x.id for x in p.options}, s
            assert s["why"].endswith((".", "?"))


def test_on_a_weighted_file_the_chooser_prefers_what_can_use_the_weight(files):
    """A test on ranks has no weighted form. On a weighted survey it describes
    the sample, so it is not the recommendation while something else can use
    the weight, and it says why. A question with a few ordered answers is
    compared as shares first, in a crosstab whose test allows for the weight."""
    from conftest import Study
    from test_compare import KNOWN

    from tally_engine.procedures import load_all

    known = {**KNOWN, "worry": {"measure": "ordinal"}, "satisfied": {"measure": "nominal"}}
    plain, weighted = Study(files, data("study"), known=known).meta, Study(files, data("study"), known=known, weight="wt").meta
    order = lambda meta, **slots: [s["procedure"] for s in chooser.suggest(meta, "groups", slots)]
    assert order(weighted, outcome=["worry"], groups=["gender"]) == ["crosstabs", "ttest_independent", "means", "mann_whitney"]
    assert order(weighted, outcome=["worry"], groups=["region"]) == ["crosstabs", "anova_oneway", "means", "kruskal_wallis"]
    assert order(weighted, outcome=["score1"], groups=["gender"]) == ["ttest_independent", "means", "equivalence_independent", "mann_whitney", "bayes_ttest_independent"]
    assert order(plain, outcome=["worry"], groups=["gender"]) == ["mann_whitney", "ttest_independent", "means", "crosstabs"], "with no weight the textbook order stands, and the crosstab is offered last"
    assert order(plain, outcome=["score1"], groups=["gender"]) == ["ttest_independent", "mann_whitney", "means", "equivalence_independent", "bayes_ttest_independent"]
    procs = load_all()
    slots = {"vars": ["score1", "worry"], "outcome": ["worry"], "groups": ["gender"], "measures": ["q1", "q2", "q3"], "predictors": ["age", "gender"], "items": ["q1", "q2", "q3"],
             "time": ["time"], "event": ["event"], "by": ["gender"], "series": ["score1"]}
    for goal in chooser.goals():
        got = chooser.suggest(weighted, goal["id"], slots)
        assert [s["best"] for s in got] == [True] + [False] * (len(got) - 1) if got else True, goal["id"]
        unweighted = [procs[s["procedure"]].weights == "ignored" for s in got]
        assert unweighted == sorted(unweighted), f"{goal['id']}: an analysis that cannot use the weight is above one that can"
        for s in got:
            assert ("cannot use the weight (wt)" in s["why"]) == (procs[s["procedure"]].weights == "ignored"), s["procedure"]
            assert "_unweighted" not in s
    assert not any("cannot use the weight" in s["why"] for goal in chooser.goals() for s in chooser.suggest(plain, goal["id"], slots))
    # a frequency weight is honoured by every analysis, so nothing is moved or warned about
    counted = Study(files, data("study").assign(k=2.0), known=known, weight="k", design={"kind": "frequency", "strata": None, "cluster": None}).meta
    assert order(counted, outcome=["worry"], groups=["gender"]) == order(plain, outcome=["worry"], groups=["gender"])


def test_every_suggestion_runs(files):
    """Whatever the chooser recommends must run as it stands."""
    from conftest import Study
    from test_compare import KNOWN

    from tally_engine.procedures import run

    st = Study(files, data("study"), known={**KNOWN, "worry": {"measure": "ordinal"}})
    asks = [("describe", {"vars": ["score1", "region"]}), ("describe", {"vars": ["score1", "region"], "by": ["gender"]}), ("groups", {"outcome": ["score1", "score2"], "groups": ["region"]}), ("groups", {"outcome": ["worry"], "groups": ["gender"]}),
            ("repeated", {"measures": ["score1", "score2", "score3"]}), ("repeated", {"measures": ["score1", "score2"]}), ("value", {"vars": ["score1"]}), ("value", {"vars": ["satisfied"]}), ("value", {"vars": ["transport"]}),
            ("relate", {"vars": ["score1", "age"]}), ("relate", {"vars": ["score1", "score2"], "allow": ["age"]}), ("relate", {"vars": ["region", "transport"]}), ("predict", {"outcome": ["score1"], "predictors": ["age", "income"]}),
            ("predict", {"outcome": ["satisfied"], "predictors": ["age", "gender"]}), ("predict", {"outcome": ["score1"], "predictors": ["age"], "cluster": ["clinic"]}), ("scale", {"items": ["q1", "q2", "q3", "q4"]}),
            ("structure", {"vars": ["score1", "score2", "score3", "age"]}), ("survival", {"time": ["time"], "event": ["event"], "by": ["gender"]}), ("missing", {"vars": ["score2", "income", "age"]})]
    ran = 0
    for goal, slots in asks:
        suggestions = chooser.suggest(st.meta, goal, slots)
        assert suggestions, (goal, slots)
        for s in suggestions:
            asked = {s["ask"]["option"]: s["ask"].get("start", 1)} if "ask" in s else {}        # what the guide asks the person for first
            out = run(s["procedure"], {"slots": s["slots"], "options": {**s["options"], **asked, "samples": 200, "m": 3}}, files, st.meta)
            assert out["blocks"], s["procedure"]
            json.dumps(out)
            ran += 1
    assert ran > 40


@pytest.mark.parametrize("how", [
    {"weight": "wt", "design": {"kind": "survey", "cluster": "clinic"}},
    {"split": ["gender"], "filter": {"expr": "age >= 30"}},
    {"weight": "wt", "split": ["region"]},
])
def test_every_suggestion_runs_on_a_weighted_split_or_filtered_file_and_its_charts_say_their_finding(files, how):
    """The chooser's suggestions again, on a file with a weight and its
    clusters, a split and a filter, or a weight and a split. Each runs, and
    every chart says its finding and the cases behind it (chart description,
    version 2), a split group of one included."""
    from conftest import Study
    from test_compare import KNOWN

    from tally_engine.procedures import run

    st = Study(files, data("study"), known={**KNOWN, "worry": {"measure": "ordinal"}}, **how)
    asks = [("describe", {"vars": ["score1", "region"], "by": ["gender"]}), ("groups", {"outcome": ["score1", "score2"], "groups": ["region"]}), ("groups", {"outcome": ["worry"], "groups": ["gender"]}),
            ("repeated", {"measures": ["score1", "score2", "score3"]}), ("value", {"vars": ["satisfied"]}), ("relate", {"vars": ["score1", "age"]}), ("relate", {"vars": ["region", "transport"]}),
            ("predict", {"outcome": ["score1"], "predictors": ["age", "income"]}), ("predict", {"outcome": ["satisfied"], "predictors": ["age", "gender"]}), ("scale", {"items": ["q1", "q2", "q3", "q4"]}),
            ("survival", {"time": ["time"], "event": ["event"], "by": ["gender"]}), ("missing", {"vars": ["score2", "income", "age"]})]
    charts = 0
    for goal, slots in asks:
        for s in chooser.suggest(st.meta, goal, slots):
            out = run(s["procedure"], {"slots": s["slots"], "options": {**s["options"], "samples": 200, "m": 3}}, files, st.meta)
            json.dumps(out)
            for b in out["blocks"]:
                if b["type"] == "chart":
                    assert b["chart"].get("headline") and isinstance((b["chart"].get("footer") or {}).get("n"), int), (s["procedure"], b["chart"].get("title"))
                    charts += 1
    assert charts > 20


def test_the_catalogue_is_in_the_form_the_page_reads():
    """Options the page shows only sometimes, and the ones that name a
    category, point at things that exist."""
    for p in load_all().values():
        d = p.to_dict()
        options = {o["id"]: o for o in d["options"]}
        slots = {s["id"] for s in d["slots"]}
        for o in d["options"]:
            assert o["type"] in ("check", "checks", "select", "number", "text", "targets", "groups", "paths"), (p.id, o["id"])
            if o["type"] in ("select", "checks"):
                assert o["choices"], (p.id, o["id"])
            for other, values in (o["show_if"] or {}).items():
                assert other in options and isinstance(values, list) and values, (p.id, o["id"])
                if options[other]["type"] == "select":
                    assert set(values) <= {c["value"] for c in options[other]["choices"]}, (p.id, o["id"])
            if o["type"] == "targets":
                assert o["of"] in slots and (o["start_from"] or o["of"]) in slots and set(o["crossed_when"]) <= set(options), (p.id, o["id"])
            if o["type"] in ("groups", "paths"):
                assert o["of"] in slots, (p.id, o["id"])
            assert o["levels_of"] == "" or (o["levels_of"] in slots and o["type"] == "text"), (p.id, o["id"])


# ---------------------------------------------------------------- the page shows a number as the exports do

def test_a_result_with_one_finding_opens_with_it():
    from tally_engine.results import Result, answer_first

    one = Result("x").table("t", [], []).sentence("The answer.").chart({"kind": "bar"}).to_dict()["blocks"]
    assert [b["type"] for b in one] == ["sentence", "table", "chart"]
    several = [{"type": "table"}, {"type": "sentence", "text": "a"}, {"type": "table"}, {"type": "sentence", "text": "b"}]
    assert answer_first(several) is several and answer_first([]) == []



def test_text_is_tidied_the_same_whichever_way_it_arrives():
    """tidy_frame reads a column of text all at once (fast) and anything
    else a value at a time; both must give the same: blanks and spaces are
    missing, everything else is kept as typed. Text alone is kept as pandas'
    own text type, which takes far less memory than a Python object a value."""
    raw = ["Leeds", " ", "", None, float("nan"), " Hull ", "007"]
    want = ["Leeds", None, None, None, None, " Hull ", "007"]
    for column in (pd.Series(raw, dtype=object), pd.Series(raw, dtype="str"), pd.Series(raw + [3], dtype=object)):
        got = datasets.tidy_frame(pd.DataFrame({"x": column}))["x"]
        assert [None if pd.isna(v) else v for v in got.tolist()[:7]] == want, column.dtype
        assert got.dtype in (object, "str"), got.dtype           # text, compact (str) or not; never numbers


def test_each_change_is_a_step_and_undo_goes_back_any_number_of_them(client):
    """The file keeps the changes made to it, newest last, in the words each
    change answered with. Undo takes back the newest, or, given a step,
    that step and every one after it; renaming the file is not a change."""
    f = upload(client, data("study"))
    url = f"/files/{f['id']}"
    assert client.get(url, headers=ME).json()["file"]["steps"] == [], "an opened file starts with no steps"
    said = []
    for n in range(4):
        done = client.post(f"{url}/transform", json={"op": "compute", "target": f"v{n}", "expr": f"age + {n}"}, headers=ME).json()
        said.append(done["say"])
        assert [s["say"] for s in done["file"]["steps"]] == said
    client.patch(url, json={"name": "Renamed"}, headers=ME)
    steps = client.get(url, headers=ME).json()["file"]["steps"]
    assert len(steps) == 4 and {s["op"] for s in steps} == {"compute"} and all(s["id"] and s["at"] for s in steps)
    assert len({s["id"] for s in steps}) == 4
    back = client.post(f"{url}/undo", json={"to": steps[1]["id"]}, headers=ME).json()
    assert back["say"] == "The last 3 changes were undone."
    assert back["file"]["steps"] == steps[:1] and back["file"]["name"] == "Renamed" and back["file"]["can_undo"] is True
    assert {"v0"} == {v["name"] for v in back["file"]["variables"]} & {"v0", "v1", "v2", "v3"}
    assert client.get(f"{url}/rows?offset=0&limit=2", headers=ME).status_code == 200
    assert client.post(f"{url}/undo", json={"to": steps[3]["id"]}, headers=ME).status_code == 404, "a step already undone"
    assert client.post(f"{url}/undo", json={"to": 3}, headers=ME).status_code == 400
    copy = client.post(f"{url}/duplicate", headers=ME).json()["file"]
    made = client.get(f"/files/{copy['id']}", headers=ME).json()["file"]
    assert made["steps"] == [] and made["can_undo"] is False, "a copy has nothing to undo"


def test_undo_keeps_twenty_changes_and_no_more(study, files):
    s = study(data("binary"))
    meta = s.meta
    for n in range(23):
        df = files.read_frame(meta)
        df[f"x{n}"] = n
        meta = files.save(meta, df, step={"op": "compute", "say": f"x{n} made."})
    assert len(meta["steps"]) == datasets.UNDO_LEVELS == 20 and meta["steps"][0]["say"] == "x3 made."
    base = Path(files.local_parquet(meta)).parent
    assert len(list(base.glob("data*.parquet"))) == 21, "the file now and the twenty before it"
    for _ in range(20):
        meta = files.undo(meta["id"])
    assert meta["steps"] == [] and not files.can_undo(meta["id"])
    assert [c for c in files.read_frame(meta).columns if c.startswith("x")] == ["x0", "x1", "x2"]
    assert len(list(base.glob("data*.parquet"))) == 21, "kept for Redo"
    df = files.read_frame(meta)
    df["other"] = 1
    files.save(meta, df)
    assert len(list(base.glob("data*.parquet"))) == 2, "until another change takes their place"


def test_undo_keeps_fewer_changes_when_they_would_fill_the_disk(study, files, monkeypatch):
    monkeypatch.setattr(datasets, "UNDO_BYTES", 1)
    s = study(data("binary"))
    meta = s.meta
    for n in range(3):
        df = files.read_frame(meta)
        df[f"x{n}"] = n
        meta = files.save(meta, df)
    assert files.can_undo(meta["id"]) and len(files._snapshots(meta["id"])) == 1, "always the newest"
    assert [st["op"] for st in meta["steps"]] == ["change"]
    meta = files.undo(meta["id"])
    assert "x1" in files.read_frame(meta).columns and "x2" not in files.read_frame(meta).columns
    assert not files.can_undo(meta["id"]) and meta["steps"] == [], "no step is shown that cannot be undone"


def test_each_chart_says_its_finding_who_was_counted_and_where_it_came_from(client):
    """Chart description, version 2 (#78): over each chart its finding in a
    headline, under it who was counted, and below it the file and the
    number of cases; the chart in words for those who cannot see it. A
    difference the test does not find is not given as a finding."""
    f = upload(client, data("study"), name="Wave one.csv")
    url = f"/files/{f['id']}"
    client.post(f"{url}/transform", json={"op": "weight", "var": "wt"}, headers=ME)

    def chart(proc, **slots):
        result = client.post(f"{url}/run", json={"procedure": proc, "spec": {"slots": slots}}, headers=ME).json()["result"]
        return [b["chart"] for b in result["blocks"] if b["type"] == "chart"][0]

    freq = chart("frequencies", vars=["region"])
    assert freq["version"] == 2 and freq["title"] == "region", "the plain label stays"
    assert freq["headline"] == "“1” was the most common answer for region" and freq["subtitle"] == "weighted by wt"
    assert freq["footer"] == {"source": "Wave one", "n": 600}
    assert freq["description"].startswith("A bar chart of region, as a percentage of the 600 cases with an answer: “1” 37.8%, “3” 22.3%")
    spread = chart("frequencies", vars=["age"])
    assert spread["kind"] == "hist" and "from 18 to 80." in spread["description"] and spread["footer"]["n"] == 592
    cross = chart("crosstabs", rows=["transport"], cols=["region"])
    assert cross["headline"] == "No clear difference in transport between the groups of region" and "22.0% among “3” against 12.1% among “1”" in cross["description"]
    assert chart("crosstabs", rows=["satisfied"], cols=["gender"])["headline"].startswith("The share answering “")
    assert chart("means", vars=["score1"], by=["region"])["headline"] == "score1 was highest on average for “4”"
    assert chart("means", vars=["score1"], by=["worry"])["headline"] == "No clear difference in score1 between the groups of worry"
    two = chart("ttest_independent", vars=["score1"], by=["gender"])
    assert two["headline"] == "score1 was lower for “1” than for “2”" and "(p < .001)" in two["description"]
    many = chart("anova_oneway", vars=["score1"], by=["region"])
    assert many["headline"] == "score1 differed between the groups of region, highest for “4”" and many["footer"]["n"] == 600
    assert chart("ttest_independent", vars=["q1"], by=["gender"])["headline"] == "No clear difference in q1 between “1” and “2”"
    client.post(f"{url}/transform", json={"op": "select", "expr": "age >= 30"}, headers=ME)
    assert chart("frequencies", vars=["region"])["subtitle"] == "weighted by wt; cases selected: age is 30 or more"


def test_relationships_and_models_say_their_findings_without_ranking_unlike_units(client):
    """Chart description, version 2, for Relationships and Predict: a
    relationship the test does not find is not headlined as one, and a
    model's terms are named by which way they move the outcome, not ranked
    against each other, as their units differ."""
    f = upload(client, data("study"), name="Wave one.csv")

    def charts(proc, options=None, **slots):
        result = client.post(f"/files/{f['id']}/run", json={"procedure": proc, "spec": {"slots": slots, "options": options or {}}}, headers=ME).json()["result"]
        return [b["chart"] for b in result["blocks"] if b["type"] == "chart"]

    pair = charts("correlations", vars=["score1", "age"])[0]
    assert pair["headline"] == "age tended to rise as score1 rose" and "r = 0.17, p < .001" in pair["description"] and pair["footer"]["n"] == 592
    grid = charts("correlations", vars=["score1", "score2", "age", "q1"])[0]
    assert grid["headline"] == "score1 and score2 were the most closely related" and "n" not in grid["footer"], "pairwise: no one number of cases"
    effects, check = charts("regression_linear", dependent=["score1"], covariates=["age", "income"])
    assert effects["kind"] == "forest" and effects["headline"].startswith("The one clear difference in score1 was with 18 more of age: ") and effects["footer"]["n"] == 572
    assert check["kind"] == "residuals" and check["headline"].startswith("Checks of the model of score1: ") and check["footer"]["n"] == 572
    forest, roc = charts("regression_logistic", dependent=["satisfied"], covariates=["age", "score1"])
    assert forest["headline"] == "age and score1 raised the odds of “1”" and "2 of the 2 intervals miss 1." in forest["description"]
    assert roc["headline"] == "How well the model told “1” from “0”: AUC 0.705"
    one = charts("glm", {"family": "poisson"}, dependent=["visits"], covariates=["age"])[0]
    assert one["headline"] == "age raised visits (rate ratio 1.01)" and "each of the 1 term in" in one["description"]


def test_tests_without_assumptions_survival_and_gaps_say_their_findings(client):
    """Chart description, version 2, for Non-parametric tests, Missing data
    and Time to event."""
    f = upload(client, data("study"), name="Wave one.csv")

    def chart(proc, **slots):
        result = client.post(f"/files/{f['id']}/run", json={"procedure": proc, "spec": {"slots": slots}}, headers=ME).json()["result"]
        return [b["chart"] for b in result["blocks"] if b["type"] == "chart"][0]

    assert chart("chisquare_gof", vars=["region"])["headline"] == "“4” was furthest from what was expected for region"
    assert chart("normality", vars=["age"])["footer"]["n"] == 592
    mw = chart("mann_whitney", vars=["score1"], by=["gender"])
    assert mw["headline"] == "score1 was lower for “1” than for “2”" and "the median is 58.60 for “1” and 61.50 for “2”" in mw["description"]
    assert chart("kruskal_wallis", vars=["score1"], by=["region"])["headline"] == "score1 differed between the groups of region"
    km = chart("kaplan_meier", time=["time"], event=["event"], by=["gender"])
    assert km["headline"] == "How long cases went without the event, by gender" and "483 of 600 cases had the event." in km["description"] and km["footer"]["n"] == 600
    cox = chart("cox", time=["time"], event=["event"], covariates=["age"])
    assert cox["headline"] == "age raised the hazard of the event (hazard ratio 1.01)" and cox["footer"]["n"] == 592, "the cases with every variable"
    gaps = chart("missing_analysis", vars=["age", "income", "q1"])
    assert gaps["headline"].endswith("%") and "had the most missing" in gaps["headline"] and gaps["footer"]["n"] == 600


def test_scales_classify_time_series_and_planning_say_their_findings(client):
    """Chart description, version 2, for the last four families: a time
    series counts periods and a meta-analysis studies, not cases."""
    f = upload(client, data("study"), name="Wave one.csv")

    def charts(proc, options=None, **slots):
        result = client.post(f"/files/{f['id']}/run", json={"procedure": proc, "spec": {"slots": slots, "options": options or {}}}, headers=ME).json()["result"]
        return [b["chart"] for b in result["blocks"] if b["type"] == "chart"]

    rel = charts("reliability", {"chart": True}, items=["q1", "q2", "q3", "q4", "q5", "q6"])[0]
    assert rel["headline"] == "The 6 items formed a scale of questionable reliability (α = 0.68)" and rel["footer"]["n"] == 590
    assert charts("factor", {"chart": True}, vars=["q1", "q2", "q3", "q4", "q5", "q6"])[0]["headline"] == "2 components explained 67.3% of the variance"
    assert charts("kmeans", vars=["score1", "score2", "age"])[0]["headline"] == "577 cases sorted into 3 clusters of 204, 196 and 177"
    diagram, tree = charts("tree", dependent=["satisfied"], covariates=["age", "income", "score1"])
    assert diagram["headline"] == "The first split was on age; the tree ends in 7 groups" and diagram["footer"]["n"] == tree["footer"]["n"]
    assert tree["headline"] == "age did most of the tree's work (79.0%)" and "“score1” 19.2%" in tree["description"]
    assert charts("roc", tests=["score1", "age"], state=["satisfied"])[0]["headline"] == "Of the 2 scores, age had the largest area under the curve (0.690)"
    acf = charts("autocorrelation", series=["score1"])[0]
    assert acf["headline"] == "No autocorrelations stood out from zero" and acf["footer"]["n_label"] == "periods"
    # a real monthly series, whose trend does not end on a half (56.725 rounds
    # either way, depending on how the processor adds up: issue #118)
    s = upload(client, data("series"), name="Monthly.csv")

    def series_charts(proc):
        result = client.post(f"/files/{s['id']}/run", json={"procedure": proc, "spec": {"slots": {"series": ["sales"], "time": ["month"]}}}, headers=ME).json()["result"]
        return [b["chart"] for b in result["blocks"] if b["type"] == "chart"]

    (parts,) = series_charts("decomposition")
    assert parts["headline"] == "The trend rose from 209.15 to 310.72, with a strong season highest in January and lowest in September" and len(parts["panels"]) == 4
    assert series_charts("arima")[0]["headline"].startswith("The forecast for Dec 2026 is ")
    assert series_charts("autocorrelation")[1]["headline"] == "Partial autocorrelations stood out at lags 1, 2, 4, 8, 9, 10, 13"
    assert charts("power")[0]["headline"] == "64 cases in each group give 80.1% power"
    forest = charts("meta_analysis", effect=["score1"], se=["wt"])[0]
    assert forest["footer"]["n"] == 600 and forest["footer"]["n_label"] == "studies"
    balance = charts("propensity", treatment=["satisfied"], covariates=["age", "income"])[0]
    assert balance["headline"].startswith("Every variable was balanced after matching") and balance["footer"]["n"] == 328


def test_the_data_view_sorts_by_a_column_without_changing_the_file(client, monkeypatch):
    """Issue #154: the cases grid sorts by a column header. The engine
    gives the cases in that variable's order, missing values last both
    ways and ties in file order, with each case's own number, and leaves
    the file and its steps alone. The order is kept until the data
    changes."""
    from tally_engine import datasets

    monkeypatch.setattr(datasets, "ROW_GROUP", 100)
    n = 450
    rng = np.random.default_rng(3)
    x = rng.integers(0, 20, n).astype(float)
    x[rng.choice(n, 30, replace=False)] = np.nan
    words = rng.choice(["pear", "apple", "fig", ""], n)
    f = upload(client, pd.DataFrame({"case": np.arange(1, n + 1), "x": x, "w": words}), "sorting.csv")
    url = f"/files/{f['id']}"
    before = client.get(url, headers=ME).json()["file"]

    def whole(sort, desc):
        got, offset = [], 0
        while offset < n:
            page = client.get(f"{url}/rows?offset={offset}&limit=128&first=0&count=3&sort={sort}&desc={desc}", headers=ME).json()
            assert page["case"] == [r[0] for r in page["rows"]] and page["sort"] == {"by": sort, "desc": bool(desc)}
            got += page["rows"]
            offset += 128
        return got

    frame = pd.DataFrame({"case": np.arange(1, n + 1), "x": x, "w": np.where(words == "", None, words)})
    for col, sort in (("x", 1), ("w", 2)):
        for desc in (0, 1):
            seen = frame[frame[col].notna()].sort_values(col, ascending=not desc, kind="stable")
            want = seen["case"].tolist() + frame[frame[col].isna()]["case"].tolist()
            assert [r[0] for r in whole(sort, desc)] == want, (col, desc)

    plain = client.get(f"{url}/rows?offset=5&limit=3", headers=ME).json()
    assert plain["case"] == [6, 7, 8] and "sort" not in plain
    after = client.get(url, headers=ME).json()["file"]
    assert after.get("steps") == before.get("steps") and after["rows"] == n

    # a change to the data makes the kept order stale
    r = client.post(f"{url}/transform", json={"op": "compute", "target": "x", "expr": "0 - x"}, headers=ME)
    assert r.status_code == 200, r.text
    first = client.get(f"{url}/rows?offset=0&limit=1&sort=1", headers=ME).json()
    assert first["rows"][0][1] == -19.0
    assert client.get(f"{url}/rows?sort=99", headers=ME).status_code == 400


def test_charts_on_a_weighted_clustered_file_count_cases_and_draw_design_based_intervals(client):
    """Issue #86: with weights, strata or clusters on, every chart's footer
    gives the unweighted number of cases, never the weighted total, and
    every interval a chart draws is the design-based one its table gives."""
    f = upload(client, data("study"), name="Wave one.csv")
    r = client.post(f"/files/{f['id']}/transform", json={"op": "weight", "var": "wt", "kind": "survey", "cluster": "clinic"}, headers=ME)
    assert r.status_code == 200, r.text

    def run(proc, options=None, **slots):
        got = client.post(f"/files/{f['id']}/run", json={"procedure": proc, "spec": {"slots": slots, "options": options or {}}}, headers=ME).json()["result"]
        return [b for b in got["blocks"] if b["type"] == "table"], [b["chart"] for b in got["blocks"] if b["type"] == "chart"]

    tables, (bars,) = run("frequencies", {"ci": True}, vars=["region"])
    shown = [row for row in tables[0]["rows"] if not row.get("_total") and row.get("lo") is not None]
    assert bars["errors"] == [[[row["lo"], row["hi"]] for row in shown]] and bars["footer"]["n"] == 600
    assert "logit scale from linearised standard errors" in " ".join(tables[0]["footnotes"])
    # A mean's interval: the design-based standard error the table gives, times t on the
    # degrees of freedom of the group's own clusters, less one (survey::degf of the domain,
    # as tests/test_design.py checks against R), not on the number of cases.
    study = data("study")
    for proc, by in (("ttest_independent", "gender"), ("means", "region")):
        tables, charts = run(proc, vars=["score1"], by=[by])
        groups = [g for g in tables[0]["rows"] if not g.get("_total")]
        clusters = study.dropna(subset=["score1", by]).groupby(by)["clinic"].nunique().tolist()
        assert len(charts[0]["errors"][0]) == len(groups) == len(clusters) >= 2, proc
        for (lo, hi), g, mean, k in zip(charts[0]["errors"][0], groups, charts[0]["series"][0]["values"], clusters):
            t = stats.t.ppf(0.975, k - 1)
            assert mean == pytest.approx(g["mean"], rel=1e-12) and (hi - mean) == pytest.approx(t * g["se"], rel=1e-9) and (mean - lo) == pytest.approx(t * g["se"], rel=1e-9), proc
    unweighted = 0
    for proc, slots in (("frequencies", {"vars": ["region"]}), ("crosstabs", {"rows": ["region"], "cols": ["gender"]}), ("anova_oneway", {"vars": ["score1"], "by": ["region"]}),
                        ("correlations", {"vars": ["score1", "age"]}), ("regression_linear", {"dependent": ["score1"], "covariates": ["age"]}),
                        ("regression_logistic", {"dependent": ["satisfied"], "covariates": ["age"]}), ("multiple_response", {"vars": ["q1", "q2"]})):
        for chart in run(proc, **slots)[1]:
            n = chart["footer"]["n"]
            assert isinstance(n, int) and n <= 600, (proc, n)          # the weights add up to 1,114
            assert chart["subtitle"] == "weighted by wt (clusters clinic)", proc
            unweighted += 1
    assert unweighted >= 9


def test_only_columns_with_few_values_are_stored_as_dictionaries(tmp_path):
    """Text and answer codes are stored as a dictionary of their values; a
    measure with a different value for nearly every case is not, which made
    writing a large file a third slower. Either way the file reads back as
    it was written."""
    import pyarrow.parquet as pq

    rng = np.random.default_rng(2)
    n = 30_000
    df = pd.DataFrame({"income": rng.normal(30000, 9000, n), "q1": rng.integers(1, 6, n).astype(float),
                       "town": rng.choice(["Leeds", "Hull", "York"], n), "when": pd.to_datetime("2026-01-01") + pd.to_timedelta(rng.integers(0, 30, n), unit="D")})
    df.loc[::7, "q1"] = np.nan
    path = str(tmp_path / "d.parquet")
    datasets.write_parquet(df, path)
    meta = pq.ParquetFile(path).metadata
    encoded = {meta.schema.column(i).name: "RLE_DICTIONARY" in str(meta.row_group(0).column(i).encodings) for i in range(meta.num_columns)}
    assert encoded == {"income": False, "q1": True, "town": True, "when": True}
    back = pd.read_parquet(path)
    pd.testing.assert_frame_equal(back, df, check_dtype=False)
    assert back["income"].equals(df["income"])


def test_the_output_as_report_blocks_says_what_the_word_file_says(client):
    """format "blocks" answers the output as the plain blocks the shell lays
    out as a PDF (#96), with every word the Word file has, in the same
    order, and each chart keyed for the page to fill in its picture."""
    from docx import Document

    f = upload(client, data("study"))
    run = [client.post(f"/files/{f['id']}/run", json={"procedure": p, "spec": {"slots": s}}, headers=ME).json()["result"]
           for p, s in (("frequencies", {"vars": ["region"]}), ("crosstabs", {"rows": ["region"], "cols": ["gender"]}), ("descriptives", {"vars": ["score1"]}))]
    at = [i for i, b in enumerate(run[0]["blocks"]) if b["type"] == "chart"][0]
    key = f"{run[0]['id']}/{at}"
    charts = {key: {"description": "A bar chart: North has the most.", "table": {"caption": "Region", "columns": ["Region", "Per cent"], "rows": [["North", "31"], ["South"]]}}}
    url = f"/files/{f['id']}/output/export"
    got = client.post(url, json={"format": "blocks", "charts": charts}, headers=ME)
    assert got.status_code == 200 and got.headers["content-type"].startswith("application/json")
    report = got.json()
    assert report["title"] == f["name"] and report["subtitle"] == "3 results, made with Tally."
    blocks = report["blocks"]
    assert {b["kind"] for b in blocks} <= {"heading", "paragraph", "note", "table", "chart"}
    for b in blocks:
        if b["kind"] == "table":
            assert all(len(r) == len(b["columns"]) for r in b["rows"]) and len(b.get("align", b["columns"])) == len(b["columns"])
        if b["kind"] == "chart":
            assert isinstance(b["description"], str) and b["svg"] == "" and "/" in b["key"]
    chart = next(b for b in blocks if b["kind"] == "chart" and b["key"] == key)
    assert chart["description"] == "A bar chart: North has the most." and chart["source"] == "Source: survey · N = 600"
    after = blocks[blocks.index(chart) + 1]
    assert after["kind"] == "table" and after["rows"] == [["North", "31"], ["South", ""]], "the data under the chart, short rows filled out"

    words = []
    for b in blocks:
        words += [b.get(k) or "" for k in ("text", "caption", "description", "source", "note")]
        words += b.get("columns", []) + [c for r in b.get("rows", []) for c in r]
    said = " \n".join(words + [report["title"], report["subtitle"]])
    doc = Document(io.BytesIO(client.post(url, json={"format": "docx", "charts": charts}, headers=ME).content))
    in_word = [p.text for p in doc.paragraphs if p.text.strip()] + [c.text for t in doc.tables for row in t.rows for c in row.cells if c.text.strip()]
    assert in_word and [w for w in in_word if w not in said] == []
    from tally_engine import export
    bare = export.to_blocks([{"id": "r", "title": "T", "blocks": [{"type": "chart", "chart": {"kind": "bar", "title": "Region"}}]}], {"name": "f"}, {})
    assert bare["blocks"][-1]["description"] == "", "no words to read out: left empty for the PDF export to refuse, not filled with the title"
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>'
    drawn = client.post(url, json={"format": "blocks", "charts": charts, "pictures": {key: {"light": svg, "dark": svg}}}, headers=ME).json()
    assert next(b for b in drawn["blocks"] if b.get("key") == key)["svg"] == svg, "the light picture the page sent, when it sent one"
    only = client.post(url, json={"format": "blocks", "only": run[2]["id"]}, headers=ME).json()
    assert only["subtitle"] == "1 result, made with Tally." and only["blocks"][0] == {"kind": "heading", "level": 1, "text": run[2]["title"]}


def test_the_output_as_slides_gives_each_chart_a_slide_that_reads_in_order(client):
    """Issue #100: slides say what the report blocks say. Each chart has its
    own slide titled with its headline, its picture carries the description
    as alternative text, the shapes are in reading order (title, picture,
    source), long tables carry on over more slides, and the deck uses only
    the default layouts, text boxes, pictures and tables."""
    import base64

    from pptx import Presentation

    f = upload(client, data("study"))
    run = [client.post(f"/files/{f['id']}/run", json={"procedure": p, "spec": {"slots": s, "options": o}}, headers=ME).json()["result"]
           for p, s, o in (("frequencies", {"vars": ["region"]}, {}), ("crosstabs", {"rows": ["region"], "cols": ["gender"]}, {"percentages": ["row", "col", "total"]}),
                           ("frequencies", {"vars": ["score1"]}, {}))]
    at = next(i for i, b in enumerate(run[0]["blocks"]) if b["type"] == "chart")
    key = f"{run[0]['id']}/{at}"
    charts = {key: {"description": "A bar chart: North has the most.", "table": {"caption": "Region", "columns": ["Region", "Per cent"], "rows": [["North", "31"]]}}}
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    url = f"/files/{f['id']}/output/export"
    got = client.post(url, json={"format": "pptx", "charts": charts, "images": {key: "data:image/png;base64," + base64.b64encode(png).decode()}}, headers=ME)
    assert got.status_code == 200 and "presentationml" in got.headers["content-type"]
    deck = Presentation(io.BytesIO(got.content))
    slides = list(deck.slides)
    assert deck.slide_width * 9 == deck.slide_height * 16
    assert slides[0].shapes.title.text == f["name"] and "made with Tally" in slides[0].shapes[1].text_frame.text

    pictured = [s for s in slides if any(sh.shape_type == 13 for sh in s.shapes)]
    assert len(pictured) == 1
    s = pictured[0]
    order = [sh.shape_type for sh in s.shapes]
    assert s.shapes[0] == s.shapes.title and order[1] == 13, "read as title, then picture, then source"
    assert s.shapes[1]._element.nvPicPr.cNvPr.get("descr") == "A bar chart: North has the most."
    assert s.shapes[2].text_frame.text == "Source: survey · N = 600"
    assert s.notes_slide.notes_text_frame.text == "A bar chart: North has the most.\n\nRegion\nRegion: North, Per cent: 31", "what was drawn, for whoever speaks to it or cannot see it"
    for sl in slides:
        assert sl.slide_layout.name == "Title Only"
        assert {sh.shape_type for sh in sl.shapes} <= {14, 17, 13, 19}, "placeholder, text box, picture, table: nothing PowerPoint alone draws"
    empty = [p for sl in slides for sh in sl.shapes if sh.has_table for row in sh.table.rows for c in row.cells for p in c._tc.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}p") if not c.text]
    assert empty and all(int(p.endParaRPr.get("sz")) <= 1400 for p in empty), "an empty cell does not make its row taller than the others"

    def said(sl):
        words = []
        for sh in sl.shapes:
            if sh.has_text_frame:
                words += [p.text for p in sh.text_frame.paragraphs]
            if sh.has_table:
                words += [c.text for row in sh.table.rows for c in row.cells]
        return words + ([sl.notes_slide.notes_text_frame.text] if sl.has_notes_slide else [])
    on_slides = " \n".join(w for sl in slides for w in said(sl))
    report = client.post(url, json={"format": "blocks", "charts": charts}, headers=ME).json()
    for b in report["blocks"]:
        rows = b.get("rows", [])[:36]                 # a table stops after three slides, and says so
        for w in [b.get(k) or "" for k in ("text", "caption", "source", "note")] + b.get("columns", []) + [c for r in rows for c in r]:
            assert w in on_slides, w
    undrawn = [sl for sl in slides if any(w.startswith("[Chart: ") for w in said(sl))]
    assert undrawn, "a chart with no picture is named on its slide"
    long = next(b for b in report["blocks"] if b["kind"] == "table" and 12 < len(b["rows"]) <= 36)
    assert any(sl.shapes.title.text == long["caption"] + " (continued)" for sl in slides)
    longest = next(b for b in report["blocks"] if b["kind"] == "table" and len(b["rows"]) > 36)
    assert len(slides) == 14, "a title, what each result found, and its tables and charts: none for a line of small print"
    assert sum(sl.shapes.title.text.startswith(longest["caption"]) for sl in slides) == 3
    assert f"The first 36 of {len(longest['rows'])} rows: the whole table is in the Word and Excel downloads." in on_slides


def test_a_report_with_headings_of_its_own_is_laid_out_by_them(client):
    """A Report that opens with a heading is called by it. The results under
    the ones that follow go a level down, so a reader can find their way by
    the headings; on slides each has a slide, and what was drawn, the small
    print and the person's words are where a speaker would look."""
    from docx import Document
    from pptx import Presentation

    f = upload(client, data("study"))
    url = f"/files/{f['id']}/output"

    def add(kind, text):
        assert client.post(url, json={"kind": kind, "text": text}, headers=ME).status_code == 200

    def run(procedure, **slots):
        client.post(f"/files/{f['id']}/run", json={"procedure": procedure, "spec": {"slots": slots}}, headers=ME).raise_for_status()
    add("heading", "Life in four regions")
    add("note", "What we asked.")
    add("heading", "Who answered")
    run("frequencies", vars=["region"])
    add("heading", "What they said")
    run("crosstabs", rows=["region"], cols=["gender"])

    def get(fmt):
        return client.post(f"{url}/export", json={"format": fmt}, headers=ME)
    doc = Document(io.BytesIO(get("docx").content))
    titles = [(p.style.name, p.text) for p in doc.paragraphs if p.style.name.startswith(("Title", "Heading"))]
    assert titles[:5] == [("Title", "Life in four regions"), ("Heading 1", "Who answered"), ("Heading 2", "Frequencies"), ("Heading 1", "What they said"), ("Heading 2", "Crosstabs")]
    assert not [p for i, p in enumerate(doc.paragraphs[:-1]) if not p.text.strip() and not p._p.xpath(".//w:drawing")], "no empty paragraph, where a screen reader would stop"
    blocks = get("blocks").json()
    assert blocks["title"] == "Life in four regions" and blocks["blocks"][0] == {"kind": "paragraph", "text": "What we asked."}
    assert [(b["level"], b["text"]) for b in blocks["blocks"] if b["kind"] == "heading"][:3] == [(1, "Who answered"), (2, "Frequencies"), (1, "What they said")]
    assert not any("of" in b for b in blocks["blocks"]), "only the slides are told whose each block is: the shell refuses a key it does not know"
    page = get("html").text
    assert "<h1>Life in four regions</h1>" in page and "<h3>Frequencies</h3>" in page
    slides = list(Presentation(io.BytesIO(get("pptx").content)).slides)
    names = [s.shapes.title.text for s in slides]
    assert names[:4] == ["Life in four regions", "Life in four regions", "Who answered", "Frequencies"]
    assert slides[1].shapes[1].text_frame.text == "What we asked." and len(slides[2].shapes) == 1
    assert "most common answer" in slides[3].shapes[1].text_frame.paragraphs[0].text, "what was found comes before the small print"

    # A first heading with results under it, and more headings after, is a section like the others.
    client.delete(f"{url}/{client.get(url, headers=ME).json()["results"][0]["id"]}", headers=ME)
    client.delete(f"{url}/{client.get(url, headers=ME).json()["results"][0]["id"]}", headers=ME)
    blocks = get("blocks").json()
    assert blocks["title"] == f["name"] and blocks["blocks"][0]["text"] == "Who answered"


def test_each_chart_on_a_slide_keeps_its_own_line_on_how_cases_were_counted():
    """Two charts with nothing said between them: the second's subtitle is
    under the second, not in what is said about the first."""
    from tally_engine.export import slide_parts, to_blocks

    def chart(n):
        return {"type": "chart", "chart": {"headline": f"Chart {n}", "subtitle": f"weighted by w{n}", "source": "survey"}}
    said = {"description": "Bars.", "table": {"caption": "Data", "columns": ["a"], "rows": [["1"]], "note": ""}}
    items = [{"id": "r", "title": "Crosstabs", "blocks": [chart(1), chart(2), {"type": "notice", "text": "Mind this."}, chart(3)]}]
    blocks = to_blocks(items, {"name": "f"}, {f"r/{i}": said for i in (0, 1, 3)}, marked=True)["blocks"]
    seen = [x for p in slide_parts(blocks) for x in p["seen"]]
    assert [(x["caption"], f"weighted by w{n}" in x["source"], x["say"]) for n, x in enumerate(seen, 1)] == [(f"Chart {n}", True, ["Data\na: 1"]) for n in (1, 2, 3)]


def test_a_long_table_carries_on_at_the_start_of_a_group():
    from tally_engine.export import slide_rows

    grouped = [[name if not k else "", str(k)] for name in "abcdef" for k in range(5)]
    assert [len(p) for p in slide_rows(grouped)] == [10, 10, 10]
    assert [len(p) for p in slide_rows([["", "x"]] * 30)] == [12, 12, 6], "one long group is cut where the slide ends"
    assert [len(p) for p in slide_rows([[str(i)] for i in range(25)])] == [12, 12, 1] and slide_rows([]) == [[]]
    assert [len(p) for p in slide_rows([[str(i)] for i in range(26)], (), [1.0] * 26, 14)] == [12, 14], "no slide of the last two rows alone"
    assert [len(p) for p in slide_rows([[str(i)] for i in range(27)], (), [1.0] * 27, 14)] == [12, 12, 3]
    assert [len(p) for p in slide_rows([[str(i)] for i in range(9)], (), [3.0] * 9, 14)] == [4, 4, 1], "rows of three lines each"


def test_rows_of_several_lines_stay_on_their_slide():
    """Long questions take two lines or more in a slide's table: no table
    runs into the caption or the small print under it, or off the slide."""
    from pptx import Presentation

    from tally_engine.export import export, lines_taken

    asked = "How satisfied were you with the information you were given before the course began, and with the way it was sent to you?"

    def table(title, rows, first="Item"):
        return {"type": "table", "title": title, "columns": [{"key": "a", "label": first, "format": "text"}, {"key": "b", "label": "Mean", "format": "num"}],
                "rows": [{"a": words, "b": 1.5} for words in rows], "footnotes": ["A note."]}
    items = [{"id": "a", "title": "Items", "blocks": [table("Nine", [asked] * 9), table("Two", ["x", "y"])]},
             {"id": "b", "title": "Short", "blocks": [table("One", [asked]), table("Another", ["x"]), table("A third", [asked, "y"])]},
             {"id": "c", "title": "Said", "blocks": [table("Answers", [(asked + " ") * (1 + i % 4) for i in range(12)])]}]
    deck = Presentation(io.BytesIO(export(items, {"name": "made up"}, "pptx")[0]))
    told = 0
    for sl in deck.slides:
        shapes = sorted(sl.shapes, key=lambda sh: sh.top)
        for above, below in zip(shapes[1:], shapes[2:]):
            assert above.top + above.height <= below.top + 1
        assert all(sh.top + sh.height <= deck.slide_height for sh in shapes)
        for sh in shapes:
            if sh.has_table:
                size = sh.table.cell(1, 0).text_frame.paragraphs[0].runs[0].font.size.pt
                told += len(sh.table.rows) - 1
                for row in list(sh.table.rows)[1:]:
                    lines = lines_taken(row.cells[0].text, sh.table.columns[0].width.pt - 14.5, size * 0.9, "Calibri")
                    assert row.height.pt >= lines * size * 1.2 + 7
    assert told == 9 + 2 + 1 + 1 + 2 + 12
    assert len(deck.slides) < 10, "and the short ones share a slide"


def test_the_output_as_latex_source_compiles_with_any_engine_and_keeps_its_figures(client):
    """Issue #106: a zip of report.tex and the charts as PNG figures, for
    the person's own LaTeX. It says what the report blocks say; every
    character LaTeX reads as a command is escaped; the signs statistics use
    are written so pdflatex has them; a chart with a picture is a figure
    that names its file, with its description as alternative text."""
    import base64
    import re
    import zipfile

    from tally_engine.latex import alt, tex

    f = upload(client, data("study"))
    run = [client.post(f"/files/{f['id']}/run", json={"procedure": p, "spec": {"slots": s}}, headers=ME).json()["result"]
           for p, s in (("frequencies", {"vars": ["region"]}), ("crosstabs", {"rows": ["region"], "cols": ["gender"]}))]
    at = next(i for i, b in enumerate(run[0]["blocks"]) if b["type"] == "chart")
    key = f"{run[0]['id']}/{at}"
    charts = {key: {"description": "A bar chart: North has the most, 37% & rising.", "table": None}}
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    url = f"/files/{f['id']}/output/export"
    got = client.post(url, json={"format": "tex", "charts": charts, "images": {key: "data:image/png;base64," + base64.b64encode(png).decode()}}, headers=ME)
    assert got.status_code == 200 and got.headers["content-type"] == "application/zip"
    assert got.headers["content-disposition"].endswith('output.zip"')
    z = zipfile.ZipFile(io.BytesIO(got.content))
    assert sorted(z.namelist()) == ["figures/figure-01.png", "report.tex"] and z.read("figures/figure-01.png") == png
    source = z.read("report.tex").decode("utf-8")
    assert source.count(r"\begin{document}") == 1 and source.rstrip().endswith(r"\end{document}")
    body = source.split(r"\begin{document}")[1]
    assert r"\TallyPicture{figures/figure-01.png}{A bar chart: North has the most, 37 rising.}" in body
    assert r"37\% \& rising" in body, "the description is printed under the picture, escaped"
    assert body.count(r"\TallyPicture") == 1, "a chart with no picture keeps its caption and words, with no figure"
    assert "χ" not in body and r"\ensuremath{\chi}" in body, "χ² is written so pdflatex has it"
    assert "~=~" in body, "a figure is tied to what it is of"
    unescaped = re.sub(r"\\[A-Za-z]+|\\[{}$&#%_^~ ,;!]|\\\\", "", re.sub(r"~(=|\\textless\{\}|\\textgreater\{\})~", " ", body))
    for ch in "$&#%_^~":
        assert ch not in unescaped.replace("@{}", "").replace(" & ", " "), ch       # a table's own column breaks aside
    depth = 0
    for ch in re.sub(r"\\[{}]", "", body):
        depth += {"{": 1, "}": -1}.get(ch, 0)
        assert depth >= 0
    assert depth == 0, "braces balance"
    report = client.post(url, json={"format": "blocks", "charts": charts}, headers=ME).json()
    for b in report["blocks"]:
        for w in [b.get(k) or "" for k in ("text", "caption", "source", "note")] + b.get("columns", []):
            assert tex(w) in body or all(tex(x) in body for x in w.split()), w
    assert tex("a_b {c} 50% $5 #1 ~ ^ \\ ≤ −2 η²") == (r"a\_b \{c\} 50\% \$5 \#1 \textasciitilde{} \textasciicircum{} \textbackslash{} "
                                                     r"\ensuremath{\leq} \ensuremath{-}2 \ensuremath{\eta}\textsuperscript{2}")
    assert tex("Zürich “λ” 東京") == r"Zürich “\ensuremath{\lambda}” \TallyOther{東}\TallyOther{京}", "xelatex and lualatex show what pdflatex has no font for"
    assert alt("χ² {x} 5% & y") == "chi2 x 5 y"
    assert tex("Ħamrun\x07 ŷ") == r"\TallyOther{Ħ}amrun  ŷ", "a letter its fonts lack, and a control character, do not stop pdflatex"


def test_a_latex_table_never_runs_off_the_page():
    """What does not fit wraps, and what still does not is cut into parts
    that each name the rows. LaTeX would only have warned in its log."""
    import re

    from tally_engine import latex

    def source(columns, rows, align):
        out: list[str] = []
        latex.table({"caption": "Wide", "columns": columns, "rows": rows, "align": align, "note": "Said once."}, out)
        return "\n".join(out)

    question = "How confident do you feel about speaking up on safety at work, thinking about your own team?"
    one = source(["Answer", "", "Women", "Men"], [["Yes", f"% within {question}", "1.0%", "2.0%"]], ["start", "start", "end", "end"])
    widths = [float(w) for w in re.findall(r"p\{([\d.]+)pt\}", one)]
    assert len(widths) == 1 and widths[0] < latex.PAGE and "part 1" not in one
    many = source(["Answer", *(f"Country {i}" for i in range(40))], [["Yes", *(str(1000 + i) for i in range(40))]], ["start", *["end"] * 40])
    parts = many.split(r"\begin{longtable}")[1:]
    assert len(parts) > 1 and all("Yes & " in p for p in parts) and r"\tiny" not in many and many.count("Said once.") == 1
    assert [int(n) for n in re.findall(r"& (\d{4})", many)] == [1000 + i for i in range(40)], "every figure is there, in order"
    odd = source(["Answer", "N"], [["Yes", "1"], ["[Refused]", "2"], ["* Provisional", "3"]], ["start", "end"])
    assert "{}[Refused] & 2" in odd and "{}* Provisional & 3" in odd, "or LaTeX reads them as part of the line break before"


def test_the_word_file_is_built_to_be_read_out(client):
    """Issue #97: headings are Word headings, tables are tables whose first
    row is marked as their header, every table and chart is named by a
    caption, charts carry their description as alternative text, and the
    document says its title and that it is in UK English."""
    import base64

    from docx import Document
    from docx.oxml.ns import qn

    f = upload(client, data("study"))
    run = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = next(i for i, b in enumerate(run["blocks"]) if b["type"] == "chart")
    key = f"{run['id']}/{at}"
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    charts = {key: {"description": "A bar chart: North has the most.", "table": {"caption": "Region", "columns": ["Region", "Per cent"], "rows": [["North", "31"]]}}}
    got = client.post(f"/files/{f['id']}/output/export", json={"format": "docx", "charts": charts,
                      "images": {key: "data:image/png;base64," + base64.b64encode(png).decode()}}, headers=ME)
    doc = Document(io.BytesIO(got.content))
    assert doc.core_properties.title == f["name"] and doc.core_properties.language == "en-GB"
    assert doc.styles["Normal"].element.rPr.find(qn("w:lang")).get(qn("w:val")) == "en-GB"
    styles = [p.style.name for p in doc.paragraphs]
    assert styles[0] == "Title" and "Heading 1" in styles
    assert len(doc.tables) == 2
    for t in doc.tables:
        assert t.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None, "the first row is the header"
        before = t._tbl.getprevious()
        assert before.tag == qn("w:p") and before.pPr.pStyle.val == "Caption", "named by a caption just above it"
    captions = [p.text for p in doc.paragraphs if p.style.name == "Caption"]
    assert run["blocks"][at]["chart"]["headline"] in captions
    [picture] = doc.inline_shapes
    assert picture._inline.docPr.get("descr") == "A bar chart: North has the most."


def test_a_word_report_keeps_titles_with_what_they_name(client):  # noqa: F811
    """No title is left at the foot of a page with its chart or table on the next, and Word does not open the file in Compatibility Mode (#327)."""
    import base64

    from docx import Document
    from docx.oxml.ns import qn

    f = upload(client, data("study"), "study.csv")
    url = f"/files/{f['id']}"
    result = client.post(f"{url}/run", json={"procedure": "anova_oneway", "spec": {"slots": {"vars": ["score1"], "by": ["region"]}, "options": {"chart": True}}}).json()["result"]
    at = next(i for i, b in enumerate(result["blocks"]) if b["type"] == "chart")
    key = f"{result['id']}/{at}"
    png = base64.b64encode(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")).decode()
    charts = {key: {"description": "Averages by region.", "table": {"caption": "The averages", "columns": ["Region", "Mean"], "rows": [["North", "1"]], "note": None}}}
    doc = Document(io.BytesIO(client.post(f"{url}/output/export", json={"format": "docx", "images": {key: "data:image/png;base64," + png}, "charts": charts}).content))
    body = list(doc.element.body)
    names = {p._p: p for p in doc.paragraphs}
    before_tables = [names[body[i - 1]] for i, x in enumerate(body) if x.tag == qn("w:tbl")]
    assert len(before_tables) >= 2 and all(p.paragraph_format.keep_with_next for p in before_tables), [p.text for p in before_tables]
    (picture,) = [i for i, p in enumerate(doc.paragraphs) if p._p.findall(".//" + qn("wp:inline"))]
    chart = result["blocks"][at]["chart"]
    above = [p for p in doc.paragraphs[:picture] if p.text in (chart["headline"], chart.get("subtitle"))]
    assert above and above[-1]._p.getnext() is doc.paragraphs[picture]._p and all(p.paragraph_format.keep_with_next for p in above)
    short = doc.tables[0]
    held = [[p.paragraph_format.keep_with_next for c in row.cells for p in c.paragraphs] for row in short.rows]
    assert all(all(row) for row in held[:-1]) and not any(held[-1]), "a short table is never split across pages (#350)"
    assert all(row._tr.trPr.find(qn("w:cantSplit")) is not None for t in doc.tables for row in t.rows)
    modes = [x.get(qn("w:val")) for x in doc.settings.element.iter(qn("w:compatSetting")) if x.get(qn("w:name")) == "compatibilityMode"]
    assert modes == ["15"]


def test_the_column_that_names_the_rows_lines_up_at_the_start_in_every_export(client):
    """Issue #271: the first column names each row ("a", "Total valid"), so
    it lines up at the start as on the page, whatever its format; the
    figures line up at the end."""

    from docx import Document
    from openpyxl import load_workbook
    from pptx import Presentation

    from tally_engine import export
    item = {"id": "r", "title": "Counts", "blocks": [{"type": "table", "title": "Counts", "columns": [
        {"key": "value", "label": "Value", "format": "auto"}, {"key": "count", "label": "Count", "format": "int"}, {"key": "note", "label": "Note", "format": "text"}],
        "rows": [{"value": 1, "count": 5, "note": "x"}, {"value": "Total valid", "count": 5, "note": "", "_total": True}]}]}
    meta = {"name": "f"}
    table = next(b for b in export.to_blocks([item], meta, {})["blocks"] if b["kind"] == "table")
    assert table["align"] == ["start", "end", "start"]
    doc = Document(io.BytesIO(export.export([item], meta, "docx")[0]))
    assert [[str(c.paragraphs[0].alignment) for c in row.cells] for row in doc.tables[0].rows] == [["LEFT (0)", "RIGHT (2)", "LEFT (0)"]] * 3
    ws = load_workbook(io.BytesIO(export.export([item], meta, "xlsx")[0])).active
    cells = [c for row in ws.iter_rows() for c in row if c.value in ("Value", "Count", 1, 5, "Total valid")]
    assert {c.value: c.alignment.horizontal for c in cells} == {"Value": "left", "Count": "right", 1: "left", 5: "right", "Total valid": "left"}
    page = export.export([item], meta, "html")[0].decode()
    assert '<th scope="col" class="t">Value</th>' in page and '<th scope="row" class="t">1</th>' in page and '<td>5</td>' in page
    assert '<body><main>' in page and '</main></body>' in page                                  # what a screen reader jumps to (#99)
    bare = [{**item, "blocks": [{**item["blocks"][0], "columns": [{"key": "value", "label": "", "format": "auto"}, *item["blocks"][0]["columns"][1:]]}]}]
    assert '<thead><tr><td class="t"></td><th scope="col">Count</th>' in export.export(bare, meta, "html")[0].decode()     # no empty headings
    deck = Presentation(io.BytesIO(export.export([item], meta, "pptx")[0]))
    grid = next(sh.table for sl in deck.slides for sh in sl.shapes if sh.has_table)
    assert [str(grid.cell(1, j).text_frame.paragraphs[0].alignment) for j in range(3)] == ["LEFT (1)", "RIGHT (3)", "LEFT (1)"]


def test_a_long_report_keeps_every_chart(monkeypatch):
    """The pictures and words past the 300th were left out, and nothing said so."""
    from tally_engine import export
    said = {f"r{i}/0": {"description": f"Chart {i}", "table": None} for i in range(1200)}
    drawn = {f"r{i}/0": {"light": "<svg/>", "dark": "<svg/>"} for i in range(1200)}
    assert len(export.chart_words(said)) == len(export.svg_pictures(drawn)) == 1200
    monkeypatch.setattr(export, "MOST_CHARTS", 1000)
    with pytest.raises(datasets.Problem, match="Leave some results out"):
        export.chart_words(said)


def test_a_long_chart_table_stays_out_of_printed_reports(client):
    """Issue #272: a scatter plot's 200 points filled pages of the PDF and
    most of a deck. Past 25 rows a chart's data stays out of the PDF, Word
    and slides, which say where it is; Excel and the web page keep it."""
    from docx import Document
    from openpyxl import load_workbook

    f = upload(client, data("study"))
    run = client.post(f"/files/{f['id']}/run", json={"procedure": "correlations", "spec": {"slots": {"vars": ["score1", "score2"]}}}, headers=ME).json()["result"]
    at = next(i for i, b in enumerate(run["blocks"]) if b["type"] == "chart")
    key = f"{run['id']}/{at}"
    points = [[f"{i}.5", f"{200 - i}.25"] for i in range(200)]
    charts = {key: {"description": "Points rising together.", "table": {"caption": "Points", "columns": ["score1", "score2"], "rows": points}}}
    url = f"/files/{f['id']}/output/export"
    blocks = client.post(url, json={"format": "blocks", "charts": charts}, headers=ME).json()["blocks"]
    at_chart = next(i for i, b in enumerate(blocks) if b.get("key") == key)
    assert blocks[at_chart + 1] == {"kind": "note", "text": "The data behind this chart, 200 rows, is in the Excel download and the web page."}
    assert not any(b["kind"] == "table" and b["caption"] == "Points" for b in blocks)
    word = Document(io.BytesIO(client.post(url, json={"format": "docx", "charts": charts}, headers=ME).content))
    assert "199.5" not in "".join(c.text for t in word.tables for row in t.rows for c in row.cells)
    assert any("200 rows, is in the Excel download" in p.text for p in word.paragraphs)
    book = load_workbook(io.BytesIO(client.post(url, json={"format": "xlsx", "charts": charts}, headers=ME).content))
    assert sum(c.value == 199.5 for ws in book.worksheets for row in ws.iter_rows() for c in row) == 1
    assert "<th scope=\"row\" class=\"t\">199.5</th>" in client.post(url, json={"format": "html", "charts": charts}, headers=ME).text
    short = {key: {**charts[key], "table": {**charts[key]["table"], "rows": points[:25]}}}
    kept = client.post(url, json={"format": "blocks", "charts": short}, headers=ME).json()["blocks"]
    assert any(b["kind"] == "table" and b["caption"] == "Points" and len(b["rows"]) == 25 for b in kept)


def test_a_new_run_keeps_the_changes_made_to_its_charts(client):
    """Issue #88: running a Report again on another file brings each chart's
    changes to the same chart of the new run. Changes that no longer have a
    chart are named under the result, not dropped quietly."""
    from tally_engine.app import carry_chart_edits

    study = data("study")
    a = upload(client, study, name="first wave.csv")
    b = upload(client, study, name="second wave.csv")
    ran = client.post(f"/files/{a['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = next(i for i, blk in enumerate(ran["blocks"]) if blk["type"] == "chart")
    client.patch(f"/files/{a['id']}/output/{ran['id']}", json={"chart": at, "edits": {"headline": "The North led"}}, headers=ME)
    out = client.post(f"/files/{b['id']}/output/replay", json={"from": a["id"]}, headers=ME).json()["results"]
    assert out[0]["chart_edits"] == {str(at): {"headline": "The North led"}}

    chart = {"type": "chart", "chart": {"kind": "bar", "title": "region"}}
    before = {"blocks": [{"type": "table"}, chart, {"type": "chart", "chart": {"kind": "box", "title": "age"}}],
              "chart_edits": {"1": {"title": "Where"}, "2": {"title": "Ages"}}}
    moved = {"blocks": [chart, {"type": "table"}]}
    carry_chart_edits(before, moved)
    assert moved["chart_edits"] == {"0": {"title": "Where"}}
    assert moved["blocks"][-1] == {"type": "notice", "level": "info", "text": "Your changes to “age” were not kept: this run has no such chart."}
    renamed = {"blocks": [{"type": "chart", "chart": {"kind": "bar", "title": "region (wave 2)"}}]}
    carry_chart_edits({"blocks": [chart], "chart_edits": {"0": {"title": "Where"}}}, renamed)
    assert renamed["chart_edits"] == {"0": {"title": "Where"}} and len(renamed["blocks"]) == 1

    # Every group of a split file has a chart of the same name: one group's changes never go to another's.
    def waves(*names):
        return {"context": {"split": ["wave"]}, "blocks": [b for n in names for b in ({"type": "heading", "text": f"Wave = {n}"}, {"type": "heading", "text": "region"}, chart)]}
    second = waves("Second", "Third")
    carry_chart_edits({**waves("First", "Second"), "chart_edits": {"2": {"headline": "The North led"}, "5": {"headline": "The South led"}}}, second)
    assert second["chart_edits"] == {"2": {"headline": "The South led"}} and "“region” were not kept" in second["blocks"][-1]["text"]


def test_a_web_page_has_each_chart_as_a_picture_in_both_colour_schemes(client):
    """Issue #95: the page sends each chart as SVG in light and dark; the web
    page shows the one the reader's system asks for, with the description as
    its alternative text. Anything that is not an SVG document is left out,
    and the headline a person gave the chart (#87) names it."""
    import base64
    import zipfile

    f = upload(client, data("study"))
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = next(i for i, b in enumerate(result["blocks"]) if b["type"] == "chart")
    client.patch(f"/files/{f['id']}/output/{result['id']}", json={"chart": at, "edits": {"headline": "The North leads"}}, headers=ME)
    light, dark = '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#fff"/></svg>', '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#000"/></svg>'
    key = f"{result['id']}/{at}"
    page = client.post(f"/files/{f['id']}/output/export", json={
        "format": "html",
        "pictures": {key: {"light": light, "dark": dark}, "x/1": {"light": "<b>hi</b>", "dark": dark}},
        "charts": {key: {"description": "Bars of region.", "table": None}},
    }, headers=ME).text
    assert page.count("<picture>") == 1 and page.count("<img ") == 1
    assert base64.b64encode(dark.encode()).decode() in page and base64.b64encode(light.encode()).decode() in page
    assert 'media="screen and (prefers-color-scheme: dark)"' in page and 'alt="Bars of region."' in page
    assert "prefers-color-scheme:dark" in page and "<strong>The North leads</strong>" in page
    word = client.post(f"/files/{f['id']}/output/export", json={"format": "docx"}, headers=ME)
    assert b"The North leads" in zipfile.ZipFile(io.BytesIO(word.content)).read("word/document.xml")


def test_every_export_draws_a_note_as_written(client):
    """Issue #93: a note written in the editor keeps its bold, lists and
    links in the web page and Word, and its words in Excel."""
    import zipfile

    import openpyxl

    f = upload(client, data("study"))
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    text = "Men worry **less**.\n\n- North\n- [South](https://example.org)"
    client.patch(f"/files/{f['id']}/output/{result['id']}", json={"note": text}, headers=ME)
    client.post(f"/files/{f['id']}/output", json={"kind": "note", "text": "1. *first*\n2. second"}, headers=ME)
    url = f"/files/{f['id']}/output/export"
    page = client.post(url, json={"format": "html"}, headers=ME).text
    assert "<p class=\"note\">Men worry <strong>less</strong>.</p>" in page
    assert "<li><a href=\"https://example.org\">South</a></li>" in page and "<ol><li><em>first</em></li><li>second</li></ol>" in page
    word = zipfile.ZipFile(io.BytesIO(client.post(url, json={"format": "docx"}, headers=ME).content)).read("word/document.xml").decode()
    assert "<w:b/>" in word and "ListBullet" in word and "(https://example.org)" in word and "**" not in word
    sheet = client.post(url, json={"format": "xlsx"}, headers=ME)
    cells = [c.value for ws in openpyxl.load_workbook(io.BytesIO(sheet.content)) for row in ws.iter_rows() for c in row if c.value]
    assert "• North" in cells and "1. first" in cells


def test_a_figure_in_a_note_follows_its_result_to_a_new_run(client):
    """Issue #94: a note quotes a figure by its place in a result's table.
    Every export shows what that place holds, and running the Report on
    another file points the figure at the new result, so the words follow
    the new data."""
    from tally_engine.results import format_value

    study = data("study")
    a = upload(client, study, name="first wave.csv")
    b = upload(client, study[study["gender"] == 1], name="second wave.csv")
    ran = client.post(f"/files/{a['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    at = next(i for i, blk in enumerate(ran["blocks"]) if blk["type"] == "table")
    table = ran["blocks"][at]
    key = next(c["key"] for c in table["columns"] if c["format"] in ("n", "int"))
    token = f"{{{{figure:{ran['id']}/{at}/0/{key}}}}}"
    client.post(f"/files/{a['id']}/output", json={"kind": "note", "text": f"The first group had **{token}** people."}, headers=ME)
    page = client.post(f"/files/{a['id']}/output/export", json={"format": "html"}, headers=ME).text
    fmt = next(c["format"] for c in table["columns"] if c["key"] == key)
    first = format_value(table["rows"][0][key], fmt)
    assert f"<p>The first group had <strong>{first}</strong> people.</p>" in page
    laid = client.post(f"/files/{a['id']}/output/export", json={"format": "blocks", "charts": {}}, headers=ME).json()
    assert {"kind": "paragraph", "text": f"The first group had {first} people."} in laid["blocks"]

    out = client.post(f"/files/{b['id']}/output/replay", json={"from": a["id"]}, headers=ME).json()["results"]
    new = next(r for r in out if r.get("procedure") == "frequencies")
    note = next(r for r in out if r.get("kind") == "note")
    assert note["text"] == f"The first group had **{{{{figure:{new['id']}/{at}/0/{key}}}}}** people."
    again = client.post(f"/files/{b['id']}/output/export", json={"format": "html"}, headers=ME).text
    second = format_value(new["blocks"][at]["rows"][0][key], fmt)
    assert second != first and f"<strong>{second}</strong>" in again
    client.delete(f"/files/{b['id']}/output/{new['id']}", headers=ME)
    assert "[figure no longer in the output]" in client.post(f"/files/{b['id']}/output/export", json={"format": "html"}, headers=ME).text


def test_an_item_left_out_of_the_report_stays_in_the_output_but_out_of_exports(client):
    """Issue #93: a result or a note can be kept in the output and left out
    of the report; every export skips it, and it can be put back."""
    f = upload(client, data("study"))
    url = f"/files/{f['id']}/output"
    kept = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME).json()["result"]
    out = client.post(f"/files/{f['id']}/run", json={"procedure": "descriptives", "spec": {"slots": {"vars": ["age"]}}}, headers=ME).json()["result"]
    item = client.patch(f"{url}/{out['id']}", json={"left_out": True}, headers=ME).json()["item"]
    assert item["left_out"] is True
    assert len(client.get(url, headers=ME).json()["results"]) == 2
    page = client.post(f"{url}/export", json={"format": "html"}, headers=ME).text
    assert kept["title"] in page and "<h2>Descriptives</h2>" not in page
    laid = client.post(f"{url}/export", json={"format": "blocks", "charts": {}}, headers=ME).json()
    assert {"kind": "heading", "level": 1, "text": "Descriptives"} not in laid["blocks"]
    # A note may still quote a figure from a result left out of the report.
    at = next(i for i, b in enumerate(out["blocks"]) if b["type"] == "table")
    key = next(c["key"] for c in out["blocks"][at]["columns"] if c["format"] != "text")
    quoted = client.post(url, json={"kind": "note", "text": f"Quoted: {{{{figure:{out['id']}/{at}/0/{key}}}}}."}, headers=ME).json()["item"]
    page = client.post(f"{url}/export", json={"format": "html"}, headers=ME).text
    assert "Quoted: " in page and "no longer in the output" not in page
    # One result downloaded on its own still comes, left out or not.
    assert "Descriptives" in client.post(f"{url}/export", json={"format": "html", "only": out["id"]}, headers=ME).text
    assert client.patch(f"{url}/{out['id']}", json={"left_out": "yes"}, headers=ME).status_code == 400
    assert "left_out" not in client.patch(f"{url}/{out['id']}", json={"left_out": False}, headers=ME).json()["item"]
    for every in (kept, out, quoted):
        client.patch(f"{url}/{every['id']}", json={"left_out": True}, headers=ME)
    assert "all of it is left out" in client.post(f"{url}/export", json={"format": "html"}, headers=ME).json()["error"]


ACME = {
    "name": "Acme",
    "light": {"ink": "#14213d", "muted": "#4a5568", "grid": "#e2e8f0", "paper": "#ffffff", "accent": "#0b5d1e"},
    "dark": {"ink": "#f1f5f9", "muted": "#a0aec0", "grid": "#2d3748", "paper": "#10141c", "accent": "#7bd88f"},
    "type": {"body": "Source Sans 3", "headings": "Fraunces; } body {"},
    "logo": {"light": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#0b5d1e"/></svg>', "alt": "Acme Ltd",
             "png": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="},
}


def test_a_theme_sets_the_colours_type_and_logo_of_word_and_the_web_page(client):
    """Issue #102: a theme file's colours, type and logo reach the downloads.
    A font name that is not a plain name is dropped, not written into CSS."""
    import zipfile

    f = upload(client, data("study"))
    client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME)
    url = f"/files/{f['id']}/output/export"
    page = client.post(url, json={"format": "html", "theme": ACME}, headers=ME).text
    assert "--accent:#0b5d1e" in page and "--paper:#10141c" in page and '"Source Sans 3"' in page
    assert "Fraunces" not in page and 'alt="Acme Ltd"' in page and page.index('class="logo"') < page.index("<h1>")
    plain = client.post(url, json={"format": "html"}, headers=ME).text
    assert "#0b5d1e" not in plain and 'class="logo"' not in plain
    word = zipfile.ZipFile(io.BytesIO(client.post(url, json={"format": "docx", "theme": ACME}, headers=ME).content))
    styles = word.read("word/styles.xml").decode()
    assert "Source Sans 3" in styles and "0B5D1E" in styles
    header = next(n for n in word.namelist() if n.startswith("word/header"))
    assert 'descr="Acme Ltd"' in word.read(header).decode() and any(n.startswith("word/media/") for n in word.namelist())


def test_a_theme_is_the_slides_own(client):
    """Issue #335: the deck's own theme takes the report theme's colours and
    fonts, so a slide added in PowerPoint matches; the logo is on the first
    slide, named; a table's words are drawn on colours checked for contrast."""
    import zipfile

    from pptx import Presentation

    f = upload(client, data("study"))
    client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME)
    url = f"/files/{f['id']}/output/export"
    series = ["#1f5fa8", "#b8430b", "#2f7d32", "#7b3fa0", "#9c6b00", "#00727a", "#a3214b", "#4c5a6b"]
    theme = {**ACME, "light": {**ACME["light"], "paper": "#fffaf0", "series": series}}
    made = client.post(url, json={"format": "pptx", "theme": theme}, headers=ME).content
    drawn = zipfile.ZipFile(io.BytesIO(made)).read("ppt/theme/theme1.xml").decode()
    for slot, colour in (("dk1", "14213D"), ("lt1", "FFFAF0"), ("accent1", "0B5D1E"), ("accent2", "1F5FA8"), ("accent6", "9C6B00")):
        assert re.search(rf"<a:{slot}>\s*<a:srgbClr val=\"{colour}\"/>\s*</a:{slot}>", drawn), slot
    assert drawn.count('typeface="Source Sans 3"') == 2 and 'name="Acme"' in drawn
    deck = Presentation(io.BytesIO(made))
    first = deck.slides[0].shapes
    assert [s._element.nvPicPr.cNvPr.get("descr") for s in first if s.shape_type == 13] == ["Acme Ltd"]
    table = next(s.table for sl in deck.slides for s in sl.shapes if s.has_table)
    head, body = table.cell(0, 0), table.cell(1, 0)
    assert str(head.fill.fore_color.rgb) == "0B5D1E" and str(head.text_frame.paragraphs[0].runs[0].font.color.rgb) == "FFFAF0"
    assert str(body.fill.fore_color.rgb) == "FFFAF0" and str(body.text_frame.paragraphs[0].runs[0].font.color.rgb) == "14213D"
    plain = zipfile.ZipFile(io.BytesIO(client.post(url, json={"format": "pptx"}, headers=ME).content)).read("ppt/theme/theme1.xml").decode()
    assert "0B5D1E" not in plain


def test_a_theme_with_text_too_faint_to_read_or_a_logo_that_runs_is_refused(client):
    from tally_engine.theme import contrast, safe_svg

    assert round(contrast("#000000", "#ffffff"), 1) == 21.0 and round(contrast("#777777", "#ffffff"), 2) == 4.48
    f = upload(client, data("study"))
    client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME)
    url = f"/files/{f['id']}/output/export"
    faint = {**ACME, "dark": {**ACME["dark"], "muted": "#3a4150"}}
    got = client.post(url, json={"format": "html", "theme": faint}, headers=ME)
    assert got.status_code == 400 and "Quieter text in the dark colours" in got.json()["error"]
    for svg in ('<svg onload="alert(1)"/>', '<svg><script>x</script></svg>', '<svg><image href="https://example.com/a.png"/></svg>', '<svg><foreignObject/></svg>'):
        assert not safe_svg(svg)
        bad = client.post(url, json={"format": "html", "theme": {**ACME, "logo": {**ACME["logo"], "light": svg}}}, headers=ME)
        assert bad.status_code == 400 and "plain SVG" in bad.json()["error"]
    assert safe_svg('<svg><use href="#a"/><image href="data:image/png;base64,AA"/></svg>')
    no_alt = client.post(url, json={"format": "html", "theme": {**ACME, "logo": {"light": ACME["logo"]["light"], "alt": " "}}}, headers=ME)
    assert no_alt.status_code == 400 and "alternative text" in no_alt.json()["error"]
    assert client.post(url, json={"format": "html", "theme": {**ACME, "light": {**ACME["light"], "ink": "red"}}}, headers=ME).status_code == 400


def test_cautions_warn_about_variables_no_test_can_use_together(files):
    """Basic warns, never refuses (Aaron, 22 Dec 2026): a long labelled list
    marked ordinal, a variable that is constant among the cases answering
    all of them (a region asked in one country), and too few such cases."""
    from conftest import Study

    from tally_engine import chooser

    rng = np.random.default_rng(1)
    n = 2000
    country = rng.integers(1, 41, n).astype(float)
    region = np.where(country == 3, rng.integers(1, 6, n), np.nan)
    known = {"country": {"measure": "ordinal", "values": {str(i): f"Land {i}" for i in range(1, 41)}},
             "region": {"measure": "nominal", "values": {str(i): f"R{i}" for i in range(1, 6)}}}
    st = Study(files, pd.DataFrame({"country": country, "region": region, "age": rng.normal(40, 10, n)}), known=known)
    got = chooser.cautions(files, st.meta, "relate", {"vars": ["country", "region"]})
    kinds = {c["kind"]: c for c in got}
    assert kinds["long_ordered"]["fix"] == {"op": "variable", "name": "country", "measure": "nominal"}
    # Basic names the levels in plain words; Expert's check-spec keeps the standard terms (Aaron, 22 Dec 2026).
    assert "marked as groups in order" in kinds["long_ordered"]["text"] and kinds["long_ordered"]["fix_label"] == "Treat country as groups"
    expert = {c["kind"]: c for c in chooser.check_spec(files, st.meta, "crosstabs", {"rows": ["country"], "cols": ["region"]})}
    assert "marked as ordinal" in expert["long_ordered"]["text"] and expert["long_ordered"]["fix_label"] == "Treat country as nominal"
    assert "always “Land 3”" in kinds["constant"]["text"] and kinds["constant"]["variable"] == "country"
    assert "few_cases" not in kinds
    assert chooser.cautions(files, st.meta, "relate", {"vars": ["age", "region"]}) == []
    few = Study(files, pd.DataFrame({"a": [1.0, 2, 3, np.nan] * 5, "b": [np.nan, 1.0, 2, 3] * 5}))
    assert [c["kind"] for c in chooser.cautions(files, few.meta, "relate", {"vars": ["a", "b"]})] == ["few_cases"]
    apart = Study(files, pd.DataFrame({"a": [1.0, np.nan] * 20, "b": [np.nan, 2.0] * 20}))
    assert [c["kind"] for c in chooser.cautions(files, apart.meta, "relate", {"vars": ["a", "b"]})] == ["no_overlap"]


def test_the_cautions_route(client):
    f = upload(client, data("study"))
    got = client.post(f"/files/{f['id']}/cautions", json={"goal": "relate", "slots": {"vars": ["score1", "age"]}}, headers=ME)
    assert got.status_code == 200 and got.json() == {"cautions": []}


def test_expert_warns_about_an_analysis_on_unsuitable_variables_and_never_blocks(client):
    """Expert's dialog (POST check-spec) gets the cautions for the variables
    together and, for the analysis chosen: a variable measured otherwise
    than its slot expects, one in two slots, groups too small to say much
    about, and a weight on that the analysis does not use. The analysis
    still runs."""
    rng = np.random.default_rng(2)
    n = 200
    group = np.where(np.arange(n) < 3, 9.0, rng.integers(1, 3, n).astype(float))
    df = pd.DataFrame({"score": rng.normal(50, 10, n), "group": group, "rank": rng.integers(1, 6, n).astype(float), "wt": rng.uniform(0.5, 2, n)})
    f = upload(client, df, "warn.csv")
    url = f"/files/{f['id']}"
    client.post(f"{url}/transform", json={"op": "variable", "name": "group", "measure": "nominal", "values": {"1": "North", "2": "South", "9": "Islands"}}, headers=ME)
    client.post(f"{url}/transform", json={"op": "variable", "name": "rank", "measure": "ordinal"}, headers=ME)

    def warned(procedure, slots):
        got = client.post(f"{url}/check-spec", json={"procedure": procedure, "slots": slots}, headers=ME)
        assert got.status_code == 200
        return {w["kind"]: w for w in got.json()["warnings"]}

    assert warned("ttest_independent", {"vars": ["score"], "by": ["rank"]}) == {}
    few = warned("anova_oneway", {"vars": ["score"], "by": ["group"]})
    assert set(few) == {"few_in_group"} and few["few_in_group"]["slot"] == "by"
    assert "One group of group (“Islands”) has fewer than 5 cases" in few["few_in_group"]["text"]
    odd = warned("correlations", {"vars": ["score", "group"]})
    assert odd["measure"]["variable"] == "group" and "marked as nominal" in odd["measure"]["text"]
    twice = warned("ttest_paired", {"first": ["score"], "second": ["score"]})
    assert twice["twice"]["variable"] == "score"
    client.post(f"{url}/transform", json={"op": "weight", "var": "wt"}, headers=ME)
    ignored = warned("anova_repeated", {"measures": ["score", "rank"]})
    assert "does not use it" in ignored["weight_ignored"]["text"]
    assert "weight_ignored" not in warned("ttest_independent", {"vars": ["score"], "by": ["rank"]})
    assert client.post(f"{url}/check-spec", json={"procedure": "no_such", "slots": {}}, headers=ME).json() == {"warnings": []}
    ran = client.post(f"{url}/run", json={"procedure": "correlations", "spec": {"slots": {"vars": ["score", "group"]}}}, headers=ME)
    assert ran.status_code == 200, "a warning never stops the analysis"


def test_a_measure_that_never_varies_is_said_plainly_rather_than_tested(files):
    """A one-way ANOVA or a means table on a variable with one value says it
    could not be tested, rather than "did not differ" with blank figures."""
    from conftest import Study

    from tally_engine.procedures import run

    df = pd.DataFrame({"y": [3.0] * 40, "g": [1.0, 2.0, 3.0, 4.0] * 10})
    st = Study(files, df, known={"g": {"measure": "nominal"}})
    one = run("anova_oneway", {"slots": {"vars": ["y"], "by": ["g"]}, "options": {}}, files, st.meta)
    said = [b["text"] for b in one["blocks"] if b["type"] == "sentence"]
    assert said and "could not be compared" in said[0] and "did not differ" not in said[0]
    means = run("means", {"slots": {"vars": ["y"], "by": ["g"]}, "options": {"anova": True}}, files, st.meta)
    assert any(b["type"] == "notice" and b["text"].startswith("No ANOVA") for b in means["blocks"])
    assert not any(b["type"] == "table" and "ANOVA" in b["title"] for b in means["blocks"])


def test_a_word_tables_columns_fit_what_is_in_them():
    """A question beside ten narrow columns is not squeezed into a strip, and no word breaks where the page has room."""
    from tally_engine.export import column_widths
    lines = [["Question", "Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree", "High: Agree or Strongly agree", "Mean", "Std. deviation", "Cases"],
             ["I would recommend the clinic to a friend or relative", "7.8%", "23.4%", "37.1%", "25.1%", "6.6%", "31.7%", "2.994", "1.033", "167"]]
    widths = column_widths(lines, 482, 9)
    assert abs(sum(widths) - 482) < 1e-6 and widths[0] == max(widths)
    assert all(w >= 8 + 4.5 * max(len(x) for line in lines for x in line[j].split()) - 1e-9 for j, w in enumerate(widths))
    narrow = column_widths([["Group", "N"], ["Women", "287"]], 432, 9)
    assert abs(sum(narrow) - 432) < 1e-6 and narrow[0] > narrow[1] > 100, "a small table still fills the page"
    wide = column_widths([["Extraordinarily"] * 12] * 2, 432, 9)
    assert abs(sum(wide) - 432) < 1e-6 and max(wide) - min(wide) < 1e-6


def test_files_opened_at_once_with_the_same_headings_can_be_one(client):
    ids = [upload(client, pd.DataFrame({"Shop": ["Leeds", "York"], "Sales": [i, i + 1.5]}), f"till {m}.csv")["id"] for i, m in enumerate(["May", "June"])]
    assert client.post("/files/together", json={"files": ids, "look": True}, headers=ME).json() == {"alike": True}
    made = client.post("/files/together", json={"files": ids}, headers=ME).json()["file"]
    assert (made["name"], made["rows"]) == ("till", 4)
    other = upload(client, pd.DataFrame({"Name": ["A"], "Age": [3]}), "people.csv")["id"]
    assert client.post("/files/together", json={"files": [ids[0], other], "look": True}, headers=ME).json() == {"alike": False}
    assert client.post("/files/together", json={"files": [ids[0], other]}, headers=ME).status_code == 400
