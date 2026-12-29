"""Project files (.tally, project.py): saved, opened again with everything
that makes it the same piece of work, saved back to the same place, and
safe to open when someone else made it."""

import io
import json
import zipfile

import pytest

from conftest import DATA, data
from test_engine import client, upload  # noqa: F401  (client is a fixture)


def worked_on(client):
    f = upload(client, data("study"), "Clinic survey.csv")
    url = f"/files/{f['id']}"
    for change in ({"op": "variable", "name": "gender", "label": "Gender", "values": {"1": "Women", "2": "Men"}, "missing": [9]},
                   {"op": "weight", "var": "wt"}, {"op": "select", "expr": "age >= 30"}):
        assert client.post(f"{url}/transform", json=change).status_code == 200, change
    r = client.post(f"{url}/run", json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["region"], "cols": ["gender"]}}})
    assert r.status_code == 200, r.text
    return f["id"], r.json()["result"]


def test_a_project_holds_the_whole_piece_of_work(client, tmp_path):
    fid, result = worked_on(client)
    assert client.get(f"/files/{fid}").json()["file"]["unsaved"] is None, "never saved as a project"
    saved = client.post(f"/files/{fid}/save", json={"path": str(tmp_path / "Clinic")})
    assert saved.status_code == 200, saved.text
    path = tmp_path / "Clinic.tally"
    assert path.is_file() and saved.json()["file"]["project"]["path"] == str(path) and saved.json()["file"]["unsaved"] is False
    with zipfile.ZipFile(path) as z:
        assert sorted(z.namelist()) == sorted(["tally.json", "meta.json", "data.parquet", "output.json", "figures.json"])
        assert json.loads(z.read("tally.json"))["format"] == "tally-project"
    client.delete(f"/files/{fid}")
    opened = client.post("/files/open", json={"path": str(path)})
    assert opened.status_code == 200, opened.text
    again = client.get(f"/files/{opened.json()['file']['id']}").json()["file"]
    gender = [v for v in again["variables"] if v["name"] == "gender"][0]
    assert gender["label"] == "Gender" and gender["values"] == {"1": "Women", "2": "Men"} and gender["missing"] == [9]
    assert again["weight"] == "wt" and again["filter"] == {"expr": "age >= 30", "words": "age is 30 or more", "picked": [{"var": "age", "from": 30}]} and again["rows"] == 600
    assert again["unsaved"] is False and again["project"]["path"] == str(path)
    kept = client.get(f"/files/{again['id']}/output").json()["results"]
    assert [r["id"] for r in kept] == [result["id"]] and kept[0]["script"] == result["script"]
    rerun = client.post(f"/files/{again['id']}/run", json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["region"], "cols": ["gender"]}}}).json()["result"]
    assert json.dumps(rerun["blocks"], sort_keys=True) == json.dumps(result["blocks"], sort_keys=True), "the same figures after a round trip"


def test_save_goes_back_to_the_same_place_and_says_when_there_is_more_to_save(client, tmp_path):
    fid, _ = worked_on(client)
    url = f"/files/{fid}"
    tmp_path = tmp_path / "Documents"
    tmp_path.mkdir()
    assert client.post(f"{url}/save", json={}).status_code == 400, "Save with no path yet asks where"
    client.post(f"{url}/save", json={"path": str(tmp_path / "Work.tally")})
    for change in ({"op": "weight", "var": None}, {"op": "compute", "target": "twice", "expr": "age * 2"}):
        client.post(f"{url}/transform", json=change)
        assert client.get(url).json()["file"]["unsaved"] is True, change
        assert client.post(f"{url}/save", json={}).json()["file"]["unsaved"] is False
    client.post(f"{url}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}})
    assert client.get(url).json()["file"]["unsaved"] is True, "a new result is something to save"
    client.post(f"{url}/save", json={})
    head = client.post(f"{url}/output", json={"kind": "heading", "text": "First look"}).json()["item"]
    assert client.get(url).json()["file"]["unsaved"] is True, "a heading of the person's own is something to save"
    client.post(f"{url}/save", json={})
    ids = [r["id"] for r in client.get(f"{url}/output").json()["results"]]
    for edit in (lambda: client.patch(f"{url}/output", json={"order": ids[::-1]}),
                 lambda: client.patch(f"{url}/output/{head['id']}", json={"text": "A first look"}),
                 lambda: client.patch(f"{url}/output/{ids[0]}", json={"note": "Mostly North."})):
        edit()
        assert client.get(url).json()["file"]["unsaved"] is True
        client.post(f"{url}/save", json={})
    client.delete(f"{url}/output/{head['id']}")
    client.post(f"{url}/save", json={})
    with zipfile.ZipFile(tmp_path / "Work.tally") as z:
        assert "twice" in json.loads(z.read("meta.json"))["variables"].__repr__() and len(json.loads(z.read("output.json"))) == 2
    assert [p.name for p in tmp_path.iterdir()] == ["Work.tally"], "nothing left beside it"
    back = client.post(f"{url}/undo").json()["file"]
    assert back["project"]["path"] == str(tmp_path / "Work.tally"), "undo does not forget where the project is"
    copy = client.post(f"{url}/duplicate").json()["file"]
    assert client.get(f"/files/{copy['id']}").json()["file"]["unsaved"] is None, "a copy is not the project"


def test_a_project_already_open_is_not_opened_twice(client, tmp_path):
    fid, _ = worked_on(client)
    client.post(f"/files/{fid}/save", json={"path": str(tmp_path / "Once.tally")})
    again = client.post("/files/open", json={"path": str(tmp_path / "Once.tally")}).json()
    assert again["already_open"] is True and again["file"]["id"] == fid
    assert len(client.get("/files").json()["files"]) == 1


def make(tmp_path, members: dict, name="x.tally"):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        for k, v in members.items():
            z.writestr(k, v if isinstance(v, bytes) else json.dumps(v))
    return path


def parquet_bytes():
    buf = io.BytesIO()
    data("binary").to_parquet(buf)
    return buf.getvalue()


@pytest.mark.parametrize("members, says", [
    ({}, "missing a part"),
    ({"tally.json": {"format": "something else"}, "meta.json": {}, "output.json": [], "data.parquet": b""}, "not a Tally project"),
    ({"tally.json": {"format": "tally-project", "version": 99}, "meta.json": {}, "output.json": [], "data.parquet": b""}, "newer Tally"),
    ({"tally.json": {"format": "tally-project", "version": 1}, "meta.json": {"variables": []}, "output.json": [], "data.parquet": b"not parquet"}, "data cannot be read"),
    ({"tally.json": {"format": "tally-project", "version": 1}, "meta.json": {"variables": []}, "output.json": {"a": 1}, "data.parquet": b""}, "data cannot be read"),
    ({"tally.json": b"{nope", "meta.json": {}, "output.json": [], "data.parquet": b""}, "cannot be read"),
])
def test_a_damaged_or_strange_project_is_refused_plainly(client, tmp_path, members, says):
    got = client.post("/files/open", json={"path": str(make(tmp_path, members))})
    assert got.status_code == 400 and says in got.json()["error"], got.text
    assert client.get("/files").json()["files"] == []


def test_a_project_from_someone_else_cannot_carry_anything_in(client, tmp_path):
    """Only the parts of a description Tally knows are kept; a weight or a
    split that names no variable goes; and a member that is not one of the
    four is never read."""
    meta = {"name": "Theirs", "variables": [{"name": "a", "label": "A"}], "weight": "nope", "split": ["nope", 3], "owner": "x",
            "project": {"path": "/etc/passwd"}, "id": "AAAAAAAAAAAAAAAAAAAAAA", "filter": {"expr": "a > 0", "evil": 1}}
    path = make(tmp_path, {"tally.json": {"format": "tally-project", "version": 1}, "meta.json": meta, "output.json": [{"id": "r1", "kind": "note", "text": "Theirs"}],
                           "data.parquet": parquet_bytes(), "../escape.txt": "x"})
    got = client.post("/files/open", json={"path": str(path)})
    assert got.status_code == 200, got.text
    f = client.get(f"/files/{got.json()['file']['id']}").json()["file"]
    assert f["id"] != "AAAAAAAAAAAAAAAAAAAAAA" and "owner" not in f and f["weight"] is None and f["split"] == []
    assert f["project"]["path"] == str(path) and f["filter"] == {"expr": "a > 0", "words": "A is over 0"} and f["name"] == "Theirs"
    assert not (tmp_path.parent / "escape.txt").exists()


def test_a_huge_member_is_not_unpacked(client, tmp_path, monkeypatch):
    from tally_engine import project

    monkeypatch.setattr(project, "MOST_JSON", 1000)
    path = make(tmp_path, {"tally.json": {"format": "tally-project", "version": 1}, "meta.json": {"variables": [], "pad": "x" * 5000},
                           "output.json": [], "data.parquet": parquet_bytes()})
    got = client.post("/files/open", json={"path": str(path)})
    assert got.status_code == 400 and "larger than Tally can open" in got.json()["error"]


def test_saving_where_it_cannot_says_so(client, tmp_path):
    fid, _ = worked_on(client)
    assert client.post(f"/files/{fid}/save", json={"path": str(tmp_path / "no such folder" / "x.tally")}).status_code == 404
    assert client.post(f"/files/{fid}/save", json={"path": ""}).status_code == 400


@pytest.mark.skipif(not hasattr(__import__("os"), "geteuid"), reason="Windows keeps no file modes")
def test_saved_files_get_the_usual_mode_and_keep_one_they_had(client, tmp_path):
    """Issue #257: a project or download written aside and moved into place
    was readable by its owner alone (mkstemp's 0600), so nobody else could
    open it in a shared folder, and saving over a file took its mode away."""
    import os
    import stat
    from pathlib import Path

    from tally_engine.app import write_to
    from tally_engine.storage import UMASK

    usual = 0o666 & ~UMASK
    fid, _ = worked_on(client)
    assert client.post(f"/files/{fid}/save", json={"path": str(tmp_path / "Clinic")}).status_code == 200
    project = tmp_path / "Clinic.tally"
    assert stat.S_IMODE(project.stat().st_mode) == usual
    os.chmod(project, 0o640)
    assert client.post(f"/files/{fid}/save", json={"path": str(project)}).status_code == 200
    assert stat.S_IMODE(project.stat().st_mode) == 0o640, "saving over it keeps what it had"

    report = write_to(str(tmp_path / "Report"), "docx", lambda f: f.write(b"words"))
    assert stat.S_IMODE(os.stat(report).st_mode) == usual
    os.chmod(report, 0o600)
    write_to(report, "docx", lambda f: f.write(b"more words"))
    assert stat.S_IMODE(os.stat(report).st_mode) == 0o600 and Path(report).read_bytes() == b"more words"


def test_the_reports_theme_is_not_a_change_to_the_data(client, tmp_path):
    """Undo leaves the theme as it is now, and a copy looks like what it was
    copied from, whatever was last chosen for another file."""
    from test_engine import ACME

    fid, _ = worked_on(client)
    url = f"/files/{fid}"
    def theme(of=url):
        report = client.get(of).json()["file"].get("report")
        return (report["theme"] or {}).get("name") if report else "never chosen"
    def change(name):
        assert client.post(f"{url}/transform", json={"op": "compute", "target": name, "expr": "age * 2"}).status_code == 200

    change("one")
    client.put(f"{url}/report", json={"theme": ACME})
    assert client.post(f"{url}/undo").status_code == 200
    assert theme() == "Acme", "chosen after the change, and still the choice"
    change("two")
    client.put(f"{url}/report", json={"theme": None})
    client.post(f"{url}/undo")
    assert theme() is None, "Fairfold too"

    copy = lambda: f"/files/{client.post(f'{url}/duplicate').json()['file']['id']}"
    assert theme(copy()) is None
    other = f"/files/{worked_on(client)[0]}"
    assert theme(other) == "never chosen"
    saved = client.post(f"{other}/save", json={"path": str(tmp_path / "Plain.tally")}).json()["file"]
    assert saved["unsaved"] is False and "report" not in saved
    client.put(f"{other}/report", json={"theme": None})
    assert client.get(other).json()["file"]["unsaved"] is False, "a project with no theme is already in Fairfold"
    url = other
    assert theme(copy()) is None, "and so is its copy"


def test_a_project_reopens_as_the_finished_report(client, tmp_path):
    """Issue #98: the report's order, headings, notes, chart changes, what
    is left out and its theme are all saved, each counts as an unsaved
    change, and the theme is checked again when a project is opened."""
    from test_engine import ACME

    series = ["#1f5fa8", "#b8430b", "#2f7d32", "#7b3fa0", "#9c6b00", "#00727a", "#a3214b", "#4c5a6b"]

    fid, result = worked_on(client)
    url = f"/files/{fid}"
    heading = client.post(f"{url}/output", json={"kind": "heading", "text": "Who answered"}).json()["item"]
    client.patch(f"{url}/output", json={"order": [heading["id"], result["id"]]})
    path = str(tmp_path / "Report.tally")
    assert client.post(f"{url}/save", json={"path": path}).json()["file"]["unsaved"] is False

    chart = next(i for i, b in enumerate(result["blocks"]) if b["type"] == "chart")
    for change in (lambda: client.patch(f"{url}/output/{result['id']}", json={"chart": chart, "edits": {"headline": "Most are in the North"}}),
                   lambda: client.patch(f"{url}/output/{result['id']}", json={"left_out": True}),
                   lambda: client.put(f"{url}/report", json={"theme": {**ACME, "light": {**ACME["light"], "series": series, "mark": "teal"}}})):
        assert change().status_code == 200
        assert client.get(url).json()["file"]["unsaved"] is True, "every part of the report counts as a change"
        assert client.post(f"{url}/save", json={}).json()["file"]["unsaved"] is False

    client.delete(url)                               # closed, so the project is read afresh
    opened = client.post("/files/open", json={"path": path}).json()["file"]
    opened = client.get(f"/files/{opened['id']}").json()["file"]
    assert opened["report"]["theme"]["name"] == "Acme" and opened["report"]["theme"]["logo"]["png"].startswith("data:image/png;base64,")
    light = opened["report"]["theme"]["light"]
    assert light["series"] == series and "mark" not in light, "the charts' colours are kept too, those that are colours"
    out = client.get(f"/files/{opened['id']}/output").json()["results"]
    assert [r.get("text") or r.get("title") for r in out] == ["Who answered", result["title"]]
    assert out[1]["chart_edits"] == {str(chart): {"headline": "Most are in the North"}} and out[1]["left_out"] is True
    client.patch(f"/files/{opened['id']}/output/{out[1]['id']}", json={"left_out": False})
    page = client.post(f"/files/{opened['id']}/output/export", json={"format": "html"}).text
    assert "--accent:#0b5d1e" in page, "a download that sends no theme uses the report's"
    assert "#0b5d1e" not in client.post(f"/files/{opened['id']}/output/export", json={"format": "html", "theme": None}).text

    assert client.put(f"/files/{opened['id']}/report", json={"theme": None}).json()["file"]["report"] == {"theme": None}, "Fairfold is a choice too"
    faint = {**ACME, "light": {**ACME["light"], "ink": "#fefefe"}}
    assert client.put(f"/files/{opened['id']}/report", json={"theme": faint}).status_code == 400

    with zipfile.ZipFile(path) as z:                 # a project whose theme fails the checks opens without it
        members = {n: z.read(n) for n in z.namelist()}
    meta = json.loads(members["meta.json"])
    meta["report"]["theme"]["logo"]["light"] = "<svg><script>alert(1)</script></svg>"
    members["meta.json"] = json.dumps(meta).encode()
    bad = tmp_path / "Tampered.tally"
    with zipfile.ZipFile(bad, "w") as z:
        for n, b in members.items():
            z.writestr(n, b)
    again = client.post("/files/open", json={"path": str(bad)}).json()["file"]
    assert "report" not in client.get(f"/files/{again['id']}").json()["file"]


def test_a_report_too_large_to_open_again_is_not_saved(client, tmp_path, monkeypatch):
    fid, _ = worked_on(client)
    path = tmp_path / "Clinic.tally"
    assert client.post(f"/files/{fid}/save", json={"path": str(path)}).status_code == 200
    before = path.read_bytes()
    monkeypatch.setattr("tally_engine.project.MOST_JSON", 1000)
    r = client.post(f"/files/{fid}/save", json={"path": str(path)})
    assert r.status_code == 400 and "too large to save" in r.text and path.read_bytes() == before


def test_a_project_keeps_the_changes_made_to_its_data(client, tmp_path):
    """Steps are the record of how the data came to be as they are (#331). They are listed when the project is opened, though Undo has nothing to go back to."""
    fid, _ = worked_on(client)
    url = f"/files/{fid}"
    for i in range(22):                              # more than Undo keeps
        assert client.post(f"{url}/transform", json={"op": "compute", "target": f"n{i}", "expr": f"age + {i}"}).status_code == 200
    now = client.get(url).json()["file"]
    assert len(now["steps"]) == 20 and len(now["earlier"]) == 5
    made = [s["say"] for s in now["earlier"] + now["steps"]]
    assert "n0" in made[3] and "n21" in made[-1]
    back = client.post(f"{url}/undo", json={"to": now["steps"][5]["id"]}).json()["file"]
    assert [s["say"] for s in back["earlier"] + back["steps"]] == made[:10], "Undo takes changes off the record, and no others"
    copy = client.post(f"{url}/duplicate", json={}).json()["file"]
    copy = client.get(f"/files/{copy['id']}").json()["file"]
    assert copy["steps"] == [] and [s["say"] for s in copy["earlier"]] == made[:10]

    path = tmp_path / "Clinic.tally"
    client.post(f"{url}/save", json={"path": str(path)})
    client.delete(url)
    opened = client.get(f"/files/{client.post('/files/open', json={'path': str(path)}).json()['file']['id']}").json()["file"]
    assert opened["steps"] == [] and [s["say"] for s in opened["earlier"]] == made[:10] and not opened["can_undo"] and opened["unsaved"] is False
    assert [s["at"] for s in opened["earlier"]] == [s["at"] for s in back["earlier"] + back["steps"]]
    # Changed and saved again, it holds the old changes and the new one, in order.
    url = f"/files/{opened['id']}"
    client.post(f"{url}/transform", json={"op": "compute", "target": "again", "expr": "age"})
    client.post(f"{url}/save", json={})
    with zipfile.ZipFile(path) as z:
        steps = json.loads(z.read("meta.json"))["steps"]
    assert [s["say"] for s in steps[:-1]] == made[:10] and "again" in steps[-1]["say"]
    assert client.post(f"{url}/undo", json={}).json()["file"]["steps"] == []
    assert client.post(f"{url}/undo", json={}).status_code == 400


def test_the_changes_in_a_project_are_checked_on_the_way_in(client, tmp_path):
    fid, _ = worked_on(client)
    path = tmp_path / "Clinic.tally"
    client.post(f"/files/{fid}/save", json={"path": str(path)})
    with zipfile.ZipFile(path) as z:
        members = {n: z.read(n) for n in z.namelist()}

    def opened(steps):
        meta = json.loads(members["meta.json"])
        meta["steps"] = steps
        bad = tmp_path / "Given.tally"
        with zipfile.ZipFile(bad, "w") as z:
            for n, b in {**members, "meta.json": json.dumps(meta).encode()}.items():
                z.writestr(n, b)
        r = client.post("/files/open", json={"path": str(bad)})
        assert r.status_code == 200, r.text
        got = client.get(f"/files/{r.json()['file']['id']}").json()["file"]
        client.delete(f"/files/{got['id']}")
        return got["earlier"]

    assert opened(None) == [] and opened("no") == [] and opened([1, None, {}, {"say": 3}, {"say": " "}]) == []
    (one,) = opened([{"id": "../../x", "op": ["a"], "say": "S" * 5000, "at": {"a": 1}, "by": "someone", "more": "x" * 9}])
    assert set(one) == {"id", "op", "say", "at"} and one["id"] != "../../x" and len(one["say"]) == 2000 and one["at"] == ""
    assert opened([{"say": "Made x.", "by": "assistant"}])[0]["by"] == "assistant"
    assert len(opened([{"say": f"Step {i}"} for i in range(1200)])) == 1000


# Figures that are found by searching, and are now found more closely than the first Tally found them.
CLOSER = {"mixed": 1e-4, "regression_ordinal": 1e-4}
# What the first Tally had wrong: it was too sure of few clusters and few studies, and of gaps it had filled (test_freedom.py).
TOO_SURE = {"gee": {"se", "stat", "p", "lo", "hi"}, "mixed": {"p", "lo", "hi"}, "meta_analysis": {"lo", "hi", "z", "p", "pi_lo", "pi_hi"}, "multiple_imputation": {"mean", "est", "b", "se", "stat", "df", "p", "lo", "hi", "fmi"}}


def test_a_project_the_first_tally_saved_opens_and_gives_the_same_figures(client):
    opened = client.post("/files/open", json={"path": str(DATA / "saved-by-0.1.0.tally")})
    assert opened.status_code == 200, opened.text
    url = f"/files/{opened.json()['file']['id']}"
    held = [r for r in client.get(f"{url}/output").json()["results"] if r.get("procedure")]
    assert len(held) == 44 and client.get(f"{url}/output/changed").json()["changed"] == {}
    for was in held:
        now = client.post(f"{url}/run", json={"procedure": was["procedure"], "spec": was["spec"]})
        assert now.status_code == 200, (was["procedure"], now.text)
        tables = {b.get("title"): b["rows"] for b in now.json()["result"]["blocks"] if b.get("rows") is not None}
        for b in was["blocks"]:
            if b.get("rows") is None or not b.get("columns"):
                continue
            rows = tables[b.get("title")]
            assert len(rows) == len(b["rows"]), (was["procedure"], b.get("title"))
            for before, after in zip(b["rows"], rows):
                for k, v in before.items():
                    if isinstance(v, (int, float)) and not k.startswith("_") and k not in TOO_SURE.get(was["procedure"], ()):
                        assert after[k] == pytest.approx(v, rel=CLOSER.get(was["procedure"], 1e-5), abs=1e-9), (was["procedure"], b.get("title"), k)
