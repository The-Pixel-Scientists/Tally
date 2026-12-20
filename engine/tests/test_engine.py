"""The engine's plumbing: formulas, reading uploads, Data menu changes, the
HTTP API as the interface calls it, the file store, the chooser and the
downloads."""

import datetime as dt
import io
import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from conftest import data
from tally_engine import chooser, datasets, transforms
from tally_engine.app import create_app
from tally_engine.expressions import FormulaError, evaluate, mask
from tally_engine.procedures import load_all

ME = {"x-stats-user": "someone@example.org"}
OTHER = {"x-stats-user": "another@example.org"}


# ---------------------------------------------------------------- formulas

def first(result: dict, kind: str) -> dict:
    """The first block of one kind in a result (a result with one finding opens with its sentence)."""
    return [b for b in result["blocks"] if b["type"] == kind][0]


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
    assert kinds == {"id": "number", "sex": "number", "when": "date", "note": "text"} and details["format"] == "CSV" and frame["note"][1] is None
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
    monkeypatch.setenv("STATS_CACHE_DIR", str(tmp_path / "cache"))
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


def test_the_service_needs_to_know_who_is_asking(client):
    assert client.get("/files").status_code == 401
    assert client.get("/files", headers={"x-stats-user": "not an address"}).status_code == 401
    assert client.get("/health").json()["ok"] is True


def test_the_service_starts_the_way_the_image_starts_it(tmp_path, monkeypatch):
    """app_factory builds the app from the environment. With a folder for a
    store it starts and answers."""
    from tally_engine.app import app_factory

    monkeypatch.setenv("STATS_DIR", str(tmp_path / "store"))
    c = TestClient(app_factory())
    assert c.get("/health").json() == {"ok": True, "storage": "local"}
    assert c.get("/catalogue", headers=ME).json()["procedures"]


def test_a_fault_is_logged_without_anything_from_the_data(store, tmp_path, monkeypatch, capsys):
    """An error nobody planned for can quote a value from the file in its own
    words ("could not convert string to float: 'Jane Smith'"). The person is
    told plainly that it went wrong; the log gets the kind of error and
    where it was raised, and not those words."""
    from tally_engine import app as engine_app

    def broken(*_a, **_k):
        raise ValueError("could not convert string to float: 'Jane Smith, 14 High Street'")

    monkeypatch.setenv("STATS_CACHE_DIR", str(tmp_path / "cache"))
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
    assert [x["id"] for x in listed["files"]] == [f["id"]] and listed["retention_days"] == 30
    opened = client.get(f"/files/{f['id']}", headers=ME).json()["file"]
    assert {v["name"] for v in opened["variables"]} >= {"region", "score1"} and opened["delete_after"]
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
        assert now.json()["result"]["blocks"] == was["blocks"], was["procedure"]
        assert now.json()["result"]["spec"] == was["spec"]
    assert "income" in again[3].json()["error"], "the variable the second file lacks is named, for the page to pass on"
    there = client.get(f"/files/{b['id']}/output", headers=ME).json()["results"]
    assert [r["procedure"] for r in there] == [p for p, _ in asks[:3]], "kept with the file they were run on"
    assert len(client.get(f"/files/{a['id']}/output", headers=ME).json()["results"]) == 4, "and nothing changes on the first"


def test_only_some_kinds_of_file_are_taken(client):
    r = client.post("/uploads", json={"fileName": "virus.exe", "size": 10}, headers=ME)
    assert r.status_code == 400 and "CSV, Excel" in r.json()["error"]
    assert client.post("/uploads", json={"fileName": "big.csv", "size": 301 * 1024 * 1024}, headers=ME).status_code == 400


def test_each_person_sees_only_their_own_files(client):
    mine = upload(client, data("binary"))
    assert client.get("/files", headers=OTHER).json()["files"] == []
    for call in (lambda: client.get(f"/files/{mine['id']}", headers=OTHER), lambda: client.get(f"/files/{mine['id']}/rows", headers=OTHER), lambda: client.delete(f"/files/{mine['id']}", headers=OTHER),
                 lambda: client.post(f"/files/{mine['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["a"]}}}, headers=OTHER), lambda: client.get(f"/files/{mine['id']}/download", headers=OTHER)):
        assert call().status_code == 404
    assert client.get(f"/files/{mine['id']}", headers=ME).status_code == 200
    assert client.get("/files/..%2F..%2Fetc", headers=ME).status_code in (400, 404)


def test_no_address_is_in_an_object_name(client, store):
    upload(client, data("binary"))
    keys = store.list("")
    assert keys and all("someone" not in k and "@" not in k for k in keys)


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
    assert "cases are in use" in said["say"] and said["file"]["filter"] == {"expr": "older = 1"}
    client.post(url, json={"op": "weight", "var": "wt"}, headers=ME)
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["half"], "cols": ["gender"]}}}, headers=ME).json()["result"]
    assert result["context"] == {"weight": "wt", "filter": "older = 1", "split": []}
    table = first(result, "table")
    assert {r["row"] for r in table["rows"]} >= {"North or South", "East or West"} and any(c["label"] == "Women" for c in table["columns"])
    client.post(url, json={"op": "delete_variables", "vars": ["half"]}, headers=ME)
    back = client.post(f"/files/{f['id']}/undo", headers=ME).json()["file"]
    assert "half" in {v["name"] for v in back["variables"]} and back["can_undo"] is False
    # Undo takes back the last change and only that one, whether it changed the data or the settings.
    client.post(url, json={"op": "compute", "target": "twice", "expr": "age * 2"}, headers=ME)
    split = client.post(url, json={"op": "split", "vars": ["gender"]}, headers=ME).json()["file"]
    assert split["split"] == ["gender"] and split["can_undo"] is True
    client.patch(f"/files/{f['id']}", json={"name": "Renamed since"}, headers=ME)
    back = client.post(f"/files/{f['id']}/undo", headers=ME).json()["file"]
    assert back["split"] == [] and back["weight"] == "wt" and "twice" in {v["name"] for v in back["variables"]} and back["name"] == "Renamed since"
    assert back["can_undo"] is False and client.post(f"/files/{f['id']}/undo", headers=ME).status_code == 400
    at = [v["name"] for v in back["variables"]].index("twice")
    assert client.get(f"/files/{f['id']}/rows?offset=0&limit=1&first={at}&count=1", headers=ME).json()["cols"] == ["twice"]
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


def test_a_file_unopened_for_thirty_days_goes(client, store, monkeypatch):
    f = upload(client, data("binary"))
    real = datasets.now()
    monkeypatch.setattr(datasets, "now", lambda: real + dt.timedelta(days=29, hours=23))
    assert client.get("/files", headers=ME).json()["files"][0]["id"] == f["id"]
    monkeypatch.setattr(datasets, "now", lambda: real + dt.timedelta(days=30, minutes=1))
    assert client.get("/files", headers=ME).json()["files"] == []
    gone = client.get(f"/files/{f['id']}", headers=ME)
    assert gone.status_code == 404 and "30 days" in gone.json()["error"]
    assert not [k for k in store.list("") if f["id"] in k]


def test_opening_a_file_moves_the_thirty_days_on(client, monkeypatch):
    f = upload(client, data("binary"))
    real = datasets.now()
    monkeypatch.setattr(datasets, "now", lambda: real + dt.timedelta(days=20))
    assert client.get(f"/files/{f['id']}", headers=ME).status_code == 200            # opened on day 20
    monkeypatch.setattr(datasets, "now", lambda: real + dt.timedelta(days=45))
    assert client.get(f"/files/{f['id']}", headers=ME).status_code == 200            # so still here on day 45
    monkeypatch.setattr(datasets, "now", lambda: real + dt.timedelta(days=80))
    assert client.get(f"/files/{f['id']}", headers=ME).status_code == 404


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

    from tally_engine import app as engine_app, export as exporting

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


def test_two_requests_for_one_files_data_do_not_collide(study, files, tmp_path, monkeypatch):
    """The page asks for a file's cases and its data check together. Each
    fetches the data under a name of its own, so neither takes the other's
    away, and a file that goes while the cache is being trimmed is passed
    over."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    s = study(data("binary"))
    together = threading.Barrier(2)
    real = files.store.download_to

    def fetch(key, path):
        together.wait(timeout=10)           # both are part-way through at once
        return real(key, path)

    monkeypatch.setattr(files.store, "download_to", fetch)
    with ThreadPoolExecutor(2) as pool:
        got = [job.result() for job in [pool.submit(files.local_parquet, s.meta) for _ in range(2)]]
    assert got[0] == got[1] and len(files.read_frame(s.meta)) == 600
    assert not list(Path(got[0]).parent.glob("*.part"))
    monkeypatch.setattr(files, "cache_dir", type("Scan", (), {"rglob": lambda self, _pattern: [tmp_path / "gone.parquet", Path(got[0])]})())
    files._trim_cache()
    assert Path(got[0]).is_file()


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
    from tally_engine.procedures import load_all
    from test_compare import KNOWN

    known = {**KNOWN, "worry": {"measure": "ordinal"}, "satisfied": {"measure": "nominal"}}
    plain, weighted = Study(files, data("study"), known=known).meta, Study(files, data("study"), known=known, weight="wt").meta
    order = lambda meta, **slots: [s["procedure"] for s in chooser.suggest(meta, "groups", slots)]
    assert order(weighted, outcome=["worry"], groups=["gender"]) == ["crosstabs", "ttest_independent", "means", "mann_whitney"]
    assert order(weighted, outcome=["worry"], groups=["region"]) == ["crosstabs", "anova_oneway", "means", "kruskal_wallis"]
    assert order(weighted, outcome=["score1"], groups=["gender"]) == ["ttest_independent", "means", "mann_whitney"]
    assert order(plain, outcome=["worry"], groups=["gender"]) == ["mann_whitney", "ttest_independent", "means", "crosstabs"], "with no weight the textbook order stands, and the crosstab is offered last"
    assert order(plain, outcome=["score1"], groups=["gender"]) == ["ttest_independent", "mann_whitney", "means"]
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
    from tally_engine.procedures import run
    from test_compare import KNOWN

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
            out = run(s["procedure"], {"slots": s["slots"], "options": {**s["options"], "samples": 200, "m": 3}}, files, st.meta)
            assert out["blocks"], s["procedure"]
            json.dumps(out)
            ran += 1
    assert ran > 40


def test_nobody_else_can_finish_an_upload(client):
    raw = data("binary").to_csv(index=False).encode()
    start = client.post("/uploads", json={"fileName": "mine.csv", "size": len(raw)}, headers=ME).json()
    theirs = client.put(f"/uploads/{start['id']}/chunk", content=raw, headers={**OTHER, "content-range": f"bytes 0-{len(raw) - 1}/{len(raw)}"})
    assert theirs.status_code == 404
    assert client.put(f"/uploads/{start['id']}/chunk", content=raw, headers={**ME, "content-range": f"bytes 0-{len(raw) - 1}/{len(raw)}"}).status_code == 200
    stolen = client.post(f"/uploads/{start['id']}/finish", json={"fileName": "mine.csv", "size": len(raw)}, headers=OTHER)
    assert stolen.status_code == 400 and client.get("/files", headers=OTHER).json()["files"] == []
    assert client.post(f"/uploads/{start['id']}/finish", json={"fileName": "mine.csv", "size": len(raw)}, headers=ME).status_code == 200


def test_the_catalogue_is_in_the_form_the_page_reads():
    """Options the page shows only sometimes, and the ones that name a
    category, point at things that exist."""
    for p in load_all().values():
        d = p.to_dict()
        options = {o["id"]: o for o in d["options"]}
        slots = {s["id"] for s in d["slots"]}
        for o in d["options"]:
            assert o["type"] in ("check", "checks", "select", "number", "text"), (p.id, o["id"])
            if o["type"] in ("select", "checks"):
                assert o["choices"], (p.id, o["id"])
            for other, values in (o["show_if"] or {}).items():
                assert other in options and isinstance(values, list) and values, (p.id, o["id"])
                if options[other]["type"] == "select":
                    assert set(values) <= {c["value"] for c in options[other]["choices"]}, (p.id, o["id"])
            assert o["levels_of"] == "" or (o["levels_of"] in slots and o["type"] == "text"), (p.id, o["id"])


# ---------------------------------------------------------------- the page shows a number as the exports do

def test_a_result_with_one_finding_opens_with_it():
    from tally_engine.results import Result, answer_first

    one = Result("x").table("t", [], []).sentence("The answer.").chart({"kind": "bar"}).to_dict()["blocks"]
    assert [b["type"] for b in one] == ["sentence", "table", "chart"]
    several = [{"type": "table"}, {"type": "sentence", "text": "a"}, {"type": "table"}, {"type": "sentence", "text": "b"}]
    assert answer_first(several) is several and answer_first([]) == []

