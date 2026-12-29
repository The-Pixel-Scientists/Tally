"""Tally on one person's computer: the files kept in their own folder, a
file opened straight from their disk, and the engine guarded so that only
the interface the shell started can reach it (app.py, __main__.py)."""

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from conftest import data
from tally_engine import __main__ as launch
from tally_engine.app import create_app
from tally_engine.storage import LocalStore
from test_engine import client, upload  # noqa: F401  (client is a fixture)

ENGINE = Path(__file__).resolve().parent.parent


def data_in(base: Path) -> Path:
    """The data file a file's description names (each save writes a new
    one; those Undo can bring back stay beside it)."""
    tag = json.loads((base / "meta.json").read_text())["tag"]
    found = base / f"data-{tag}.parquet"
    assert found.is_file(), list(base.glob("data*.parquet"))
    return found


# ---------------------------------------------------------------- the folder

def test_open_change_undo_and_delete_in_the_persons_own_folder(client, store):
    f = upload(client, data("study"))
    base = store.dir / "files" / f["id"]
    assert data_in(base).is_file() and (base / "meta.json").is_file()
    assert not [p for p in store.dir.rglob("*") if "users" in p.parts], "no per-person folders"
    assert not (store.dir / "staging").exists() or not any((store.dir / "staging").iterdir()), "an upload leaves nothing behind"
    url = f"/files/{f['id']}"
    first = data_in(base)
    client.post(f"{url}/transform", json={"op": "compute", "target": "twice", "expr": "age * 2"})
    assert first.is_file() and data_in(base) != first and len(list((base / "undo").iterdir())) == 1
    back = client.post(f"{url}/undo").json()["file"]
    assert "twice" not in {v["name"] for v in back["variables"]} and data_in(base) == first
    assert not list((base / "undo").glob("*")) and len(list(base.glob("data*.parquet"))) == 2, "what was undone is kept, for Redo"
    assert client.post(f"{url}/transform", json={"op": "variables", "vars": ["age"], "folder": "About you"}).status_code == 200
    assert list(base.glob("data*.parquet")) == [first], "and only until the next change"
    client.post(f"{url}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}})
    assert (base / "output.json").is_file()
    assert client.delete(url).status_code == 200 and not base.exists()
    assert client.get("/files").json()["files"] == []


def test_a_file_stays_however_long_it_is_left(client, monkeypatch):
    """The web version deleted a file after 30 days unopened. Here a file
    stays until the person deletes it."""
    from tally_engine import datasets

    f = upload(client, data("binary"))
    real = datasets.now()
    monkeypatch.setattr(datasets, "now", lambda: real.replace(year=real.year + 3))
    assert [x["id"] for x in client.get("/files").json()["files"]] == [f["id"]]
    assert client.get(f"/files/{f['id']}").status_code == 200


def test_a_half_done_upload_is_cleared_at_the_next_start(tmp_path):
    store = LocalStore(tmp_path / "store")
    store.write("staging/0123456789abcdef01234567/file", b"half a file")
    create_app(store)
    assert store.list("staging") == []


def test_an_upload_that_was_never_started_cannot_be_finished(client):
    raw = data("binary").to_csv(index=False).encode()
    fake = "0123456789abcdef01234567"
    assert client.put(f"/uploads/{fake}/chunk", content=raw, headers={"content-range": f"bytes 0-{len(raw) - 1}/{len(raw)}"}).status_code == 404
    assert client.post(f"/uploads/{fake}/finish", json={"fileName": "x.csv", "size": len(raw)}).status_code == 400


def test_a_file_is_opened_from_where_it_is(client, tmp_path):
    original = tmp_path / "My survey.csv"
    data("study").to_csv(original, index=False)
    before = original.read_bytes()
    got = client.post("/files/open", json={"path": str(original)})
    assert got.status_code == 200, got.text
    f = got.json()["file"]
    assert f["name"] == "My survey" and f["rows"] == 600 and f["source"]["file_name"] == "My survey.csv"
    assert str(tmp_path) not in got.text, "the full path is not kept"
    assert original.read_bytes() == before, "the original is never changed"
    named = client.post("/files/open", json={"path": str(original), "name": "Wave one"}).json()["file"]
    assert named["name"] == "Wave one"


def test_a_file_opened_again_is_the_copy_already_open(client, tmp_path):
    """#189: a second double-click, or Open Recent, switches to the open
    copy; once the file has changed on disk it opens as a new copy with a
    name that tells the two apart."""
    original = tmp_path / "survey.csv"
    data("study").to_csv(original, index=False)
    first = client.post("/files/open", json={"path": str(original)}).json()
    again = client.post("/files/open", json={"path": str(original)}).json()
    assert again.get("already_open") is True and again["file"]["id"] == first["file"]["id"]
    assert str(tmp_path) not in json.dumps(again), "the full path is still not kept"
    assert [f["name"] for f in client.get("/files").json()["files"]].count("survey") == 1
    data("study").head(10).to_csv(original, index=False)
    changed = client.post("/files/open", json={"path": str(original)}).json()
    assert not changed.get("already_open") and changed["file"]["id"] != first["file"]["id"]
    assert changed["file"]["name"] == "survey (2)" and changed["file"]["rows"] == 10
    assert client.post("/files/open", json={"path": str(original)}).json()["file"]["id"] == changed["file"]["id"]


def test_opening_a_path_says_what_is_wrong(client, tmp_path):
    assert client.post("/files/open", json={}).status_code == 400
    assert client.post("/files/open", json={"path": str(tmp_path / "gone.csv")}).status_code == 404
    (tmp_path / "notes.txt.exe").write_bytes(b"MZ")
    told = client.post("/files/open", json={"path": str(tmp_path / "notes.txt.exe")})
    assert told.status_code == 400 and "CSV, Excel" in told.json()["error"]


# ---------------------------------------------------------------- the guard

TOKEN = secrets.token_hex(32)
PORT = 51234


@pytest.fixture()
def guarded(store, tmp_path):
    return TestClient(create_app(store, token=TOKEN, port=PORT), base_url=f"http://127.0.0.1:{PORT}")


def test_every_request_needs_the_launchs_token(guarded):
    for path in ("/health", "/files", "/catalogue"):
        assert guarded.get(path).status_code == 401, path
        assert guarded.get(path, headers={"Authorization": "Bearer " + "0" * 64}).status_code == 401, path
        assert guarded.get(path, headers={"Authorization": TOKEN}).status_code == 401, path
    ok = guarded.get("/health", headers={"Authorization": f"Bearer {TOKEN}"})
    assert ok.status_code == 200 and ok.json()["status"] == "ok"


def test_a_request_for_another_host_is_refused(guarded):
    """A web page that points a name of its own at 127.0.0.1 (DNS
    rebinding) sends that name as the Host. With the token or without, it
    gets nothing."""
    auth = {"Authorization": f"Bearer {TOKEN}"}
    for host in ("evil.example", f"evil.example:{PORT}", "127.0.0.1:1", f"0.0.0.0:{PORT}", "127.0.0.1"):
        assert guarded.get("/health", headers={**auth, "Host": host}).status_code == 421, host
    assert guarded.get("/health", headers={**auth, "Host": f"localhost:{PORT}"}).status_code == 200


def test_only_the_interface_may_call_from_a_web_view(guarded):
    for origin in ("tauri://localhost", "http://tauri.localhost", "https://tauri.localhost", "http://localhost:5173"):
        pre = guarded.options("/files", headers={"Origin": origin, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
        assert pre.status_code == 200 and pre.headers["access-control-allow-origin"] == origin, origin
        assert "authorization" in pre.headers["access-control-allow-headers"].lower()
    pre = guarded.options("/files", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in pre.headers
    got = guarded.get("/files", headers={"Origin": "https://evil.example", "Authorization": f"Bearer {TOKEN}"})
    assert "access-control-allow-origin" not in got.headers


def test_the_window_may_read_an_error_nobody_planned_for(guarded, monkeypatch, capsys):
    """An answer without the header for it cannot be read by the window,
    which then says the engine stopped when it did not (#520)."""
    def broken():
        raise TypeError("a value from someone's data")

    monkeypatch.setattr("tally_engine.app.load_all", broken)
    for origin in ("tauri://localhost", "http://tauri.localhost"):
        got = guarded.get("/catalogue", headers={"Origin": origin, "Authorization": f"Bearer {TOKEN}"})
        assert got.status_code == 500 and got.json()["error"].startswith("Something went wrong working that out")
        assert got.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-origin" not in guarded.get("/catalogue", headers={"Origin": "https://evil.example", "Authorization": f"Bearer {TOKEN}"}).headers
    log = capsys.readouterr().out
    assert "TypeError on GET /catalogue" in log and "someone's data" not in log


# ---------------------------------------------------------------- the launch

def test_the_launch_settings_are_checked():
    good = {"TALLY_ENGINE_PORT": "5000", "TALLY_ENGINE_TOKEN": TOKEN}
    assert launch.settings(good) == ("127.0.0.1", 5000, TOKEN)
    for bad in ({**good, "TALLY_ENGINE_HOST": "0.0.0.0"}, {**good, "TALLY_ENGINE_PORT": "x"}, {**good, "TALLY_ENGINE_PORT": "70000"},
                {"TALLY_ENGINE_PORT": "5000"}, {**good, "TALLY_ENGINE_TOKEN": "short"}):
        with pytest.raises(SystemExit):
            launch.settings(bad)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_engine_starts_as_the_shell_starts_it_and_goes_with_it(tmp_path):
    """python -m tally_engine, with the port and token in the environment:
    it answers /health with the token, and stops when its standard input
    closes, as it does when the shell goes."""
    port = free_port()
    env = {**os.environ, "TALLY_ENGINE_PORT": str(port), "TALLY_ENGINE_TOKEN": TOKEN, "TALLY_DATA_DIR": str(tmp_path / "data"),
           "PYTHONPATH": str(ENGINE)}
    proc = subprocess.Popen([sys.executable, "-m", "tally_engine"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=str(tmp_path))
    try:
        url, answer = f"http://127.0.0.1:{port}/health", None
        for _ in range(300):
            try:
                answer = httpx.get(url, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=1)
                break
            except httpx.TransportError:
                assert proc.poll() is None, proc.stderr.read().decode()[-2000:]
                time.sleep(0.1)
        assert answer is not None and answer.status_code == 200 and answer.json()["status"] == "ok"
        assert httpx.get(url, timeout=2).status_code == 401
        assert (tmp_path / "data").is_dir()
        proc.stdin.close()
        assert proc.wait(timeout=20) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_a_change_that_fails_while_writing_leaves_the_file_as_it_was(client, store, monkeypatch):
    """The data is written beside the file and moved into place only when
    whole, and a change that fails leaves nothing to undo; Undo brings back
    the old file itself, never a copy read through memory."""
    from tally_engine import datasets

    f = upload(client, data("binary"))
    base = store.dir / "files" / f["id"]
    before = data_in(base).read_bytes()

    def broken(table, path):
        with open(path, "wb") as out:
            out.write(b"half a file")
        raise OSError("disk full")

    monkeypatch.setattr(datasets, "write_table", broken)                # every write of the data comes through here
    for change in ({"op": "compute", "target": "d", "expr": "a + b"},      # a change to one column
                   {"op": "sort", "by": [{"var": "a", "dir": "desc"}]}):   # and one to the whole file
        failed = client.post(f"/files/{f['id']}/transform", json=change)
        assert failed.status_code == 500, change
        assert data_in(base).read_bytes() == before and not list(base.glob("*.part"))
        assert client.get(f"/files/{f['id']}").json()["file"]["can_undo"] is False, "a change that failed is not a step"
    monkeypatch.undo()
    assert data_in(base).read_bytes() == before and not list(base.glob("*.part"))
    assert client.get(f"/files/{f['id']}/rows?limit=3").status_code == 200
    kept = data_in(base)
    client.post(f"/files/{f['id']}/transform", json={"op": "compute", "target": "d", "expr": "a + b"})
    assert kept.read_bytes() == before and data_in(base).read_bytes() != before
    client.post(f"/files/{f['id']}/undo")
    assert data_in(base) == kept and kept.read_bytes() == before


# ---------------------------------------------------------------- downloads

def test_a_csv_download_keeps_every_value_and_labels_each_code():
    """The CSV is written a batch at a time by pyarrow. What it holds reads
    back as the data was: every number to the last digit, text with commas,
    quotes and line breaks, dates, gaps; and with labels, each code's label
    (a code with none stays a plain number)."""
    import io

    import numpy as np
    import pandas as pd

    from tally_engine import datasets

    df = pd.DataFrame({
        "x": [1.0, -2.5, np.nan, 0.1 + 0.2, 1e20, 1e-7],
        "id": [123456789012.0, 1, 2, 3, 4, np.nan],
        "t": pd.Series(["a,b", 'say "hi"', None, "two\nlines", "£€", "=1+2"], dtype=object),
        "d": pd.to_datetime(["2026-12-20", None, "1900-01-01", "2099-12-31", "2024-02-29", "2026-01-01"]),
        "c": [1.0, 2, 9, np.nan, 3, 1],
    })
    raw = datasets.csv_bytes(df, {})
    assert raw.startswith(b"\xef\xbb\xbfx,id,t,d,c\n") and b"123456789012," in raw and b"2026-12-20" in raw
    back = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig", keep_default_na=False, na_values=[""])
    assert back["x"].equals(df["x"]) and back["id"].equals(df["id"]) and back["c"].equals(df["c"])
    assert back["t"].tolist()[:2] + back["t"].tolist()[3:] == ["a,b", 'say "hi"', "two\nlines", "£€", "=1+2"] and pd.isna(back["t"][2])
    assert pd.to_datetime(back["d"]).equals(df["d"])
    named = datasets.csv_bytes(df, {"c": {"values": {"1": "Yes", "2": "No"}}})
    assert pd.read_csv(io.BytesIO(named), encoding="utf-8-sig")["c"].tolist()[:3] == ["Yes", "No", "9"]
    small = datasets.CSV_BATCH
    try:
        datasets.CSV_BATCH = 4                  # several batches, one header
        assert datasets.csv_bytes(df, {}) == raw
    finally:
        datasets.CSV_BATCH = small
    assert datasets.csv_bytes(df.iloc[:0], {}) == b"\xef\xbb\xbfx,id,t,d,c\n"


# ---------------------------------------------------------------- this computer's memory

def test_the_limits_come_from_this_computers_memory():
    from tally_engine import memory

    GB = memory.GB
    assert memory.total() and memory.available() and memory.available() <= memory.total() * 1.01
    assert memory.upload_limit(16 * GB) == 2 * GB
    assert memory.upload_limit(1 * GB) == memory.SMALLEST_UPLOAD and memory.upload_limit(256 * GB) == memory.LARGEST_UPLOAD
    assert memory.upload_limit(0) == memory.SMALLEST_UPLOAD                  # memory unknown: the old limit
    assert memory.too_big(100 * memory.MB, "csv", free=8 * GB) is None
    assert memory.too_big(1 * GB, "csv", free=4 * GB) is None, "read in pieces, a CSV takes about twice its size"
    warn = memory.too_big(2 * GB, "csv", free=4 * GB)
    assert warn["needed_bytes"] == 5 * GB and "5.0 GB of memory" in warn["message"] and "4.0 GB free" in warn["message"]
    assert memory.too_big(600 * memory.MB, "parquet", free=4 * GB)          # Parquet unpacks to far more than its size
    assert memory.too_big(300 * memory.MB, "parquet", free=4 * GB) is None
    assert memory.needed(1 * GB, "csv") == 5 * GB, "reading it whole still counts for choosing to read it in pieces"
    assert memory.peak(1 * GB, "xlsx") == memory.needed(1 * GB, "xlsx"), "a kind not measured is taken at reading it whole"
    assert memory.whole_cells(free=16 * GB) == 20_000_000 and memory.whole_cells(free=2 * GB) < 10_000_000 and memory.whole_cells(free=1) == 1_000_000
    assert memory.most_clustered(free=16 * GB) == memory.MOST_CLUSTERED and memory.most_clustered(free=GB // 2) < 10_000


def test_a_file_that_may_not_fit_is_named_before_it_is_opened(client, tmp_path, monkeypatch):
    """The person hears that a file may be too big before Tally runs out
    of memory reading it, and may open it anyway."""
    from tally_engine import memory

    path = tmp_path / "big.csv"
    path.write_text("a,b\n" + "1,2\n" * 400, encoding="utf-8")
    monkeypatch.setattr(memory, "available", lambda: 1000)                 # a computer with almost nothing free
    warned = client.post("/files/open", json={"path": str(path)})
    assert warned.status_code == 409 and "memory" in warned.json()["error"]
    assert warned.json()["too_big"]["available_bytes"] == 1000
    started = client.post("/uploads", json={"fileName": "big.csv", "size": 1000})
    assert started.status_code == 409 and started.json()["too_big"]
    assert client.post("/files/open", json={"path": str(path), "anyway": True}).json()["file"]["rows"] == 400
    assert client.post("/uploads", json={"fileName": "big.csv", "size": 1000, "anyway": True}).status_code == 200


# ---------------------------------------------------------------- the catalogue's rules

def test_the_catalogue_says_when_one_of_two_boxes_must_be_filled(client):
    """Predictors that are measures and predictors that are groups are each
    optional, but a model needs one of them. The catalogue says so, so the
    interface can explain it before Run, and the engine says the same if it
    is asked anyway (issue #58)."""
    from test_engine import data

    procs = {p["id"]: p for p in client.get("/catalogue").json()["procedures"]}
    needing = {"regression_linear", "regression_logistic", "glm", "regression_multinomial", "regression_ordinal", "gee", "tree", "cox", "propensity", "key_drivers", "nonresponse"}
    assert {i for i, p in procs.items() if p["one_of"]} == needing | {"path_model"}          # which needs a factor's questions, or a variable as it is
    assert all(p["one_of"] == [{"slots": ["covariates", "factors"], "message": p["one_of"][0]["message"]}] for i, p in procs.items() if i in needing)
    assert procs["mixed"]["one_of"] == []                       # a model with no predictors is a fair question there
    f = upload(client, data("study"))
    for pid in ("regression_linear", "tree"):
        got = client.post(f"/files/{f['id']}/run", json={"procedure": pid, "spec": {"slots": {"dependent": ["score1"]}}})
        assert got.status_code == 400 and got.json()["error"] == "Add at least one predictor."


def test_memory_is_handed_back_at_most_every_few_seconds():
    from tally_engine import memory

    memory._last_given = 0.0
    assert memory.give_back() is True
    assert memory.give_back() is False                  # straight after: not again
    assert memory.give_back(every=0) is True


# ---------------------------------------------------------------- reading text files

def test_a_text_file_is_split_at_the_right_character(tmp_path):
    """The separator is found from the file's first lines, among the usual
    ones. A one-column file stays one column: pandas' own guess split a
    header such as "Country" at its "y"."""
    from tally_engine.textfiles import look_at_file

    cases = {
        "one.csv": ("Country\nWales\nPeru\n", ["Country"]),
        "semi.csv": ("a;b;c\n1,5;x;3\n2,5;y;4\n", ["a", "b", "c"]),
        "tab.txt": ("a\tb\n1\t2\n", ["a", "b"]),
        "bar.csv": ("a|b\n1|2\n", ["a", "b"]),
        "quoted.csv": ('"name, full",b\n"Smith, Jo",2\n', ["name, full", "b"]),
    }
    for name, (text, columns) in cases.items():
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        df = look_at_file(str(path), name.rsplit(".", 1)[-1]).read()
        assert list(df.columns) == columns, name
    assert look_at_file(str(tmp_path / "semi.csv"), "csv").read()["a"].tolist() == ["1,5", "2,5"]


def test_a_csv_download_read_from_disk_in_batches_matches_the_whole_file(client, store, monkeypatch):
    """The download reads the file a batch of cases at a time; the bytes are
    the same as writing the whole file at once, with labels or without, and
    nothing is left behind."""
    import tempfile as tf

    from tally_engine import datasets
    from test_engine import data

    f = upload(client, data("study"))
    files = datasets.Files(store)
    meta = files.read_meta(f["id"])
    monkeypatch.setattr(datasets, "CSV_BATCH", 7)         # many batches, one of them short
    for labels in (0, 1):
        got = client.get(f"/files/{f['id']}/download?format=csv&labels={labels}")
        labelled = {v["name"]: v for v in meta["variables"]} if labels else {}
        assert got.status_code == 200 and got.content == datasets.csv_bytes(files.read_frame(meta), labelled)
        assert int(got.headers["x-file-bytes"]) == len(got.content)
    assert not list(Path(tf.gettempdir()).glob("download-*.csv"))


# ---------------------------------------------------------------- changes on the columns they touch

COMPUTES = [
    {"target": "twice", "expr": "age * 2"},
    {"target": "age", "expr": "age + 1"},                                        # replaces a variable
    {"target": "band", "expr": "if(age > 50, 'older', 'younger')", "label": "Age band"},
    {"target": "q_mean", "expr": "mean(q1, q2, q3)"},
    {"target": "keen", "expr": "1", "if": "satisfied = 1"},                       # a condition, no variable in the formula
    {"target": "score1", "expr": "score1 * 10", "if": "region = 2"},             # changes some cases only
    {"target": "word", "expr": "concat(transport, '-', region)"},
    {"target": "flag", "expr": "missing(income)"},
]


CHANGES = [("compute", o) for o in COMPUTES] + [
    ("recode", {"vars": ["region"], "into": ["half"], "rules": [{"from": {"lo": 1, "hi": 2}, "to": 1}, {"from": "else", "to": 2}], "value_labels": {"1": "North or South", "2": "East or West"}}),
    ("recode", {"vars": ["q1", "q2"], "rules": [{"from": 5, "to": 4}, {"from": "else", "to": "copy"}]}),     # into the same variables
    ("autorecode", {"var": "transport", "into": "transport_code"}),
    ("bins", {"var": "income", "into": "income_band", "method": "quantiles", "n": 4}),
    ("standardise", {"vars": ["score1", "score2"]}),
    ("standardise", {"vars": ["score1"]}),                                       # Zscore1 is taken now: the whole-file way names it
    ("rank", {"var": "score3", "into": "score3_rank", "by": ["region"]}),
    ("count", {"vars": ["q1", "q2", "q3"], "into": "fives", "values": ["5"]}),
    ("scale", {"vars": ["q1", "q2", "q3"], "into": "content", "reverse": ["q3"], "score": "mean", "least": 2}),
    ("scale", {"vars": ["q1", "q2"], "into": "from_nought", "score": "percent"}),
    ("dummies", {"var": "gender"}),
    ("tidy_text", {"vars": ["transport"]}),
    ("fill_down", {"vars": ["income"]}),
    ("compute", {"target": "typed", "expr": "concat(age, ' years')"}),
    ("as_numbers", {"vars": ["typed"]}),
    ("recode", {"vars": ["q3"], "into": ["age"], "rules": [{"from": "else", "to": "copy"}]}),     # a name already taken: refused alike
]


def test_changes_on_their_own_columns_match_the_whole_file_way(store, monkeypatch):
    """Compute, Recode, Bins and the like read only the variables they use
    and write only the ones they change. The file and its description come
    out exactly as they did when the whole file went through memory, change
    after change and on undo; a change refused one way is refused the
    other, with the same words (#110)."""
    from tally_engine import datasets, transforms
    from test_engine import data

    def run(narrow: bool):
        files = datasets.Files(store)
        df, variables = datasets.adopt_frame(data("study"), {})
        meta = files.create("study", df, {v["name"]: v for v in variables})
        meta["variables"][3]["missing"] = [99]                                    # a missing code on age
        files.count_said(meta)
        files.write_meta(meta)
        if not narrow:
            monkeypatch.setattr(transforms, "narrow_change", lambda *a: None)
        else:
            real = datasets.Files.save_columns
            monkeypatch.setattr(datasets.Files, "save_columns", lambda self, *a, **k: (narrowed.append(1), real(self, *a, **k))[1])
        out = []
        for op, o in CHANGES:
            try:
                meta = transforms.apply(files, meta["id"], op, json.loads(json.dumps(o)))["meta"]
            except datasets.Problem as e:
                out.append((str(e), None))
                continue
            out.append((files.read_frame(meta), [{k: v for k, v in var.items()} for var in meta["variables"]]))
        undone = files.undo(meta["id"])
        out.append((files.read_frame(undone), undone["variables"]))
        monkeypatch.undo()
        return out

    narrowed: list = []
    narrow, whole = run(True), run(False)
    assert len(narrowed) == len(CHANGES) - 3        # all but the two refused and the second Zscore1 (a name to find)
    assert len(narrow) == len(CHANGES) + 1 and sum(isinstance(a, str) for a, _ in whole) == 2      # tidy_text finds nothing to tidy; "age" is taken
    for (op, _), (a, va), (b, vb) in zip(CHANGES + [("undo", None)], narrow, whole):
        if isinstance(b, str):
            assert a == b, op
            continue
        pd.testing.assert_frame_equal(a, b, obj=op)
        assert va == vb, op


def test_opening_a_batch_of_columns_at_a_time_matches_the_whole_file_way(store, tmp_path):
    """Files.adopt takes a file just read a few columns at a time. The file
    and its description are the same as adopting it whole and saving it."""
    import numpy as np

    from tally_engine import datasets
    from tally_engine.datasets import adopt_frame, maybe_dates, read_upload

    DATA = Path(__file__).resolve().parent / "data"
    mixed = pd.DataFrame({
        "a b": [1, 2, 3, 4], "a_b": [True, False, None, True], "3rd": ["x", " ", None, "y"],
        "when": pd.to_datetime(["2026-01-01", None, "2026-03-01", "2026-04-01"]).tz_localize("UTC"),
        "cat": pd.Categorical(["lo", "hi", None, "lo"]), "odd": pd.Series([1, "two", 3.5, None], dtype=object),
        "price": [1.5, np.nan, 2.25, 3.0], 7: ["n", "u", "m", "s"],
    })
    frames = [(mixed, {"price": {"label": "Price paid", "values": {"1.5": "cheap"}}})]
    for name in ("study.csv", "gaps.csv", "series.csv", "study50.ods"):
        df, known, details = read_upload(str(DATA / name), name)
        frames.append((maybe_dates(df) if details["format"] != "SPSS" else df, known))
    for df, known in frames:
        files = datasets.Files(store)
        whole_df, variables = adopt_frame(df.copy(), known)
        whole = files.create("x", whole_df, {v["name"]: v for v in variables}, {"kind": "upload"})
        batched = files.adopt("x", df.copy(), known, {"kind": "upload"}, batch=3)
        pd.testing.assert_frame_equal(files.read_frame(batched), files.read_frame(whole))
        assert batched["variables"] == whole["variables"] and batched["rows"] == whole["rows"]
        assert {k for k in batched if k not in ("id", "tag", "bytes", "created_at", "opened_at", "changed_at")} == {k for k in whole if k not in ("id", "tag", "bytes", "created_at", "opened_at", "changed_at")}


def test_a_file_too_big_to_read_whole_is_read_a_batch_of_columns_at_a_time(client, store, tmp_path, monkeypatch):
    """When reading a file whole would take more than half the memory free,
    it is read a few columns at a time, a pass over the file for each. The
    file Tally keeps, its description and where it came from are the same
    as reading it whole (#110)."""
    import numpy as np
    import pyreadstat

    from tally_engine import datasets, memory

    DATA = Path(__file__).resolve().parent / "data"
    rng = np.random.default_rng(4)
    frame = pd.DataFrame({"id": np.arange(1, 301), "score": rng.normal(50, 10, 300).round(3), "group": rng.integers(1, 4, 300).astype(float),
                          "town": rng.choice(["Leeds", "Hull", " ", "York"], 300), "when": rng.choice(["2026-01-05", "2026-02-11"], 300)})
    paths = [DATA / "study.csv", DATA / "gaps.csv", DATA / "series.csv"]
    frame.to_csv(tmp_path / "semi.csv", sep=";", index=False)
    frame.set_index("id").to_parquet(tmp_path / "indexed.parquet")
    numbers = frame.drop(columns=["when"])
    pyreadstat.write_sav(numbers, str(tmp_path / "survey.sav"), column_labels={"score": "Test score"},
                         variable_value_labels={"group": {1.0: "A", 2.0: "B", 3.0: "C"}}, missing_ranges={"group": [3.0]})
    pyreadstat.write_dta(numbers, str(tmp_path / "survey.dta"))
    paths += [tmp_path / "semi.csv", tmp_path / "indexed.parquet", tmp_path / "survey.sav", tmp_path / "survey.dta"]
    files = datasets.Files(store)
    for path in paths:
        whole = client.post("/files/open", json={"path": str(path)}).json()["file"]
        monkeypatch.setattr(memory, "available", lambda: 1000)                # nothing free: read in pieces
        read = []
        real = datasets.read_in_pieces

        def spy(*a):
            got = real(*a)
            read.append(got is not None)
            return got
        monkeypatch.setattr(datasets, "read_in_pieces", spy)
        monkeypatch.setattr("tally_engine.app.read_in_pieces", spy)
        pieces = client.post("/files/open", json={"path": str(path), "anyway": True, "name": "In pieces"}).json()["file"]   # a copy of its own (#189)
        monkeypatch.undo()
        assert read == [True], path.name
        a, b = files.read_meta(pieces["id"]), files.read_meta(whole["id"])
        pd.testing.assert_frame_equal(files.read_frame(a), files.read_frame(b), obj=path.name)
        assert a["variables"] == b["variables"] and a["source"] == b["source"], path.name


def test_a_download_is_written_where_the_save_dialog_chose(client, store, tmp_path):
    """In the desktop app the engine writes a download to the place the
    person chose, so a large file never passes back through the app, and
    answers where it went."""
    import zipfile

    f = upload(client, data("study"))
    url = f"/files/{f['id']}"
    client.post(f"{url}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}})
    out = tmp_path / "Reports"
    out.mkdir()
    sent = client.get(f"{url}/download?format=csv").content
    saved = client.post(f"{url}/download", json={"format": "csv", "path": str(out / "wave one.csv")}).json()
    assert saved == {"saved": str(out / "wave one.csv")} and (out / "wave one.csv").read_bytes() == sent
    saved = client.post(f"{url}/download", json={"format": "sav", "path": str(out / "wave one")}).json()
    assert saved["saved"] == str(out / "wave one.sav") and (out / "wave one.sav").stat().st_size > 0, "the format's ending is added when missing"
    word = client.post(f"{url}/output/export", json={"format": "docx", "path": str(out / "Report.docx")}).json()
    assert word == {"saved": str(out / "Report.docx")} and zipfile.is_zipfile(out / "Report.docx")
    script = client.post(f"{url}/output/export", json={"format": "py", "path": str(out / "again.py")}).json()
    assert (out / "again.py").read_text(encoding="utf-8") == client.post(f"{url}/output/export", json={"format": "py"}).text and script["saved"].endswith("again.py")
    assert not [p for p in out.iterdir() if p.name.endswith(".part")], "nothing half written is left"
    refused = [
        client.post(f"{url}/download", json={"format": "csv", "path": "relative.csv"}),
        client.post(f"{url}/download", json={"format": "csv"}),
        client.post(f"{url}/download", json={"format": "csv", "path": str(tmp_path / "missing" / "x.csv")}),
        client.post(f"{url}/download", json={"format": "csv", "path": str(store.dir / "files" / "x.csv")}),
        client.post(f"{url}/output/export", json={"format": "html", "path": 7}),
        client.post(f"{url}/output/export", json={"format": "pdf", "path": str(out / "r.pdf")}),
    ]
    assert [r.status_code for r in refused] == [400, 400, 404, 400, 400, 400]
    assert "keeps its own files" in refused[3].json()["error"]
    assert not list(store.dir.rglob("x.csv")) and not (out / "r.pdf").exists()


def test_an_add_on_is_found_in_the_folders_the_shell_names(tmp_path, monkeypatch):
    """The shell names the folders an add-on may be installed in; the
    engine takes those that exist, ahead of its own packages, and says
    which add-ons it has, with their versions (issue #137). Tried with a
    made-up add-on, as the real one may or may not be installed here."""
    import sys

    from tally_engine import addons

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(addons, "KNOWN", ("tally_test_addon",))
    assert addons.installed() == {"tally_test_addon": None}
    folder = tmp_path / "addons" / "tally_test_addon"
    (folder / "tally_test_addon").mkdir(parents=True)
    (folder / "tally_test_addon" / "__init__.py").write_text("WHERE = 'add-on'\n")
    (folder / "tally_test_addon-2.0.1.dist-info").mkdir()
    (folder / "tally_test_addon-2.0.1.dist-info" / "METADATA").write_text("Metadata-Version: 2.1\nName: tally_test_addon\nVersion: 2.0.1\n")
    missing = tmp_path / "not yet"
    added = addons.load({"TALLY_ADDONS_PATH": os.pathsep.join([str(missing), str(folder), ""])})
    assert added == [str(folder)] and sys.path[0] == str(folder) and str(missing) not in sys.path
    assert addons.load({"TALLY_ADDONS_PATH": str(folder)}) == [], "once only"
    assert addons.load({}) == []
    assert addons.installed() == {"tally_test_addon": "2.0.1"}
    app = TestClient(create_app(LocalStore(tmp_path / "store")))
    assert app.get("/health").json()["addons"] == {"tally_test_addon": "2.0.1"}
    assert "tally_test_addon" not in sys.modules, "nothing imports an add-on until a step needs it"


def test_the_maths_libraries_are_told_to_rest_before_they_are_loaded():
    """Helpers that spin while they wait made a test take 40 times as long on a busy computer."""
    said = subprocess.run([sys.executable, "-c", "import sys, os; from tally_engine.__main__ import share_the_computer; share_the_computer(); "
                           "print('numpy' in sys.modules, os.environ['OPENBLAS_THREAD_TIMEOUT'], os.environ['OMP_WAIT_POLICY'])"], capture_output=True, text=True, check=True,
                          env={k: v for k, v in os.environ.items() if k not in ("OPENBLAS_THREAD_TIMEOUT", "OMP_WAIT_POLICY")}).stdout.split()
    assert said == ["False", "4", "PASSIVE"]
    env = {"OPENBLAS_THREAD_TIMEOUT": "20"}
    launch.share_the_computer(env)
    assert env["OPENBLAS_THREAD_TIMEOUT"] == "20"             # what the person set stands
