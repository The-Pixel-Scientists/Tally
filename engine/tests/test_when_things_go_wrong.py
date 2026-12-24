"""A full disk, a folder that may not be written to, a file the disk
damaged, a project someone else saved over: nobody loses work, and nobody
is told only that something went wrong (saving.py)."""

import errno
import json
import os
import random
import shutil
import zipfile

import pandas as pd
import pytest

from conftest import DATA, data
from test_engine import client, upload  # noqa: F401  (client is a fixture)
from test_project import make, parquet_bytes, worked_on

NO = {"full": errno.ENOSPC, "read-only": errno.EROFS, "failing": errno.EIO}


@pytest.fixture()
def disk(monkeypatch):
    """disk("full"): from now on nothing more can be put on any disk. disk(None): it is put right."""
    real = os.fsync
    now = {"why": None}

    def fsync(fd):
        if now["why"]:
            raise OSError(NO[now["why"]], os.strerror(NO[now["why"]]))
        return real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    return lambda why: now.update(why=why)


def everything(client, fid):
    f = client.get(f"/files/{fid}").json()["file"]
    return f, client.get(f"/files/{fid}/output").json(), client.get(f"/files/{fid}/rows?offset=0&limit=50").json()


@pytest.mark.parametrize("why, says", [("full", "is full"), ("read-only", "may not write"), ("failing", "could not be read or written")])
def test_when_tallys_own_disk_will_take_no_more_the_person_is_told_and_keeps_what_they_had(client, disk, why, says):
    fid, _ = worked_on(client)
    url, before = f"/files/{fid}", everything(client, fid)
    disk(why)
    run = {"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}
    for method, path, body in [("post", f"{url}/run", run), ("post", f"{url}/transform", {"op": "compute", "target": "twice", "expr": "age * 2"}), ("post", f"{url}/transform", {"op": "weight", "var": None}),
                               ("post", f"{url}/output", {"kind": "note", "text": "A note"}), ("patch", url, {"name": "Another"}), ("post", f"{url}/duplicate", {}), ("post", "/files/paste", {"text": "a\tb\n1\t2"})]:
        got = getattr(client, method)(path, json=body)
        assert got.status_code == 507 and says in got.json()["error"], (path, got.text)
    assert client.get(f"{url}/check").status_code == 200, "a check that cannot be kept is still an answer"
    assert everything(client, fid) == before
    disk(None)
    assert everything(client, fid) == before and client.post(f"{url}/run", json=run).status_code == 200


@pytest.mark.parametrize("why, status, says", [("full", 507, "no room left"), ("read-only", 403, "may not write there"), ("failing", 507, "still connected")])
def test_a_place_that_will_not_have_a_file_is_named_as_the_trouble(client, tmp_path, disk, why, status, says):
    fid, _ = worked_on(client)
    place = tmp_path / "Documents"
    place.mkdir()
    (place / "Work.tally").write_bytes(b"the old one")
    disk(why)
    for path, body in [("save", {"path": str(place / "Work.tally")}), ("download", {"format": "csv", "path": str(place / "d.csv")}), ("download", {"format": "sav", "path": str(place / "d.sav")}),
                       ("output/export", {"format": "docx", "path": str(place / "r.docx")}), ("codebook", {"format": "xlsx", "path": str(place / "c.xlsx")})]:
        got = client.post(f"/files/{fid}/{path}", json=body)
        assert got.status_code == status and says in got.json()["error"] and got.json()["elsewhere"] is True, (path, got.text)
    assert [p.name for p in place.iterdir()] == ["Work.tally"], "nothing half written is left behind"
    assert (place / "Work.tally").read_bytes() == b"the old one"


def test_a_project_saved_while_tallys_own_disk_is_full_is_saved_and_says_so(client, tmp_path, monkeypatch):
    from tally_engine.storage import LocalStore

    fid, _ = worked_on(client)

    def full(*_a, **_k):
        raise OSError(errno.ENOSPC, "full")
    with monkeypatch.context() as m:
        m.setattr(LocalStore, "write", full)
        got = client.post(f"/files/{fid}/save", json={"path": str(tmp_path / "Kept.tally")})
    assert got.status_code == 507 and got.json()["error"].startswith("The project is saved.")
    client.delete(f"/files/{fid}")
    assert client.post("/files/open", json={"path": str(tmp_path / "Kept.tally")}).status_code == 200


def test_a_save_that_could_not_be_noted_is_not_taken_for_someone_elses(client, tmp_path, monkeypatch):
    from tally_engine import project
    from tally_engine.storage import LocalStore

    times = iter(f"2027-02-12T09:00:0{i}Z" for i in range(9))
    monkeypatch.setattr(project, "iso", lambda: next(times))
    fid, _ = worked_on(client)
    path = str(tmp_path / "Mine.tally")
    assert client.post(f"/files/{fid}/save", json={"path": path}).status_code == 200

    def full(*_a, **_k):
        raise OSError(errno.ENOSPC, "full")
    with monkeypatch.context() as m:
        m.setattr(LocalStore, "write", full)
        assert client.post(f"/files/{fid}/save", json={}).status_code == 507
    assert client.post(f"/files/{fid}/save", json={}).status_code == 200, "nobody else has touched it"


def test_the_engine_starts_when_its_folder_cannot_be_made(tmp_path):
    from fastapi.testclient import TestClient
    from tally_engine.app import create_app
    from tally_engine.storage import LocalStore

    (tmp_path / "in the way").write_text("a file where the folder should go")
    c = TestClient(create_app(LocalStore(tmp_path / "in the way" / "engine")))
    assert c.get("/health").status_code == 200 and c.get("/files").json() == {"files": []}


def test_saving_does_not_lose_what_someone_else_saved(client, tmp_path):
    fid, _ = worked_on(client)
    url, path = f"/files/{fid}", tmp_path / "Shared.tally"
    client.post(f"{url}/save", json={"path": str(path)})
    mine = path.read_bytes()
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts["tally.json"] = json.dumps({**json.loads(parts["tally.json"]), "saved_at": "2031-01-01T00:00:00Z"}).encode()
    theirs = make(tmp_path, parts, "Shared.tally").read_bytes()
    assert theirs != mine
    for body in ({}, {"path": str(path)}):
        got = client.post(f"{url}/save", json=body)
        assert got.status_code == 409 and got.json()["over"] == "changed" and got.json()["elsewhere"] is True, got.text
        assert "saved by someone else" in got.json()["error"] and path.read_bytes() == theirs
    assert client.post(f"{url}/save", json={"path": str(tmp_path / "Mine.tally")}).status_code == 200, "another place is never in question"
    client.post(f"{url}/save", json={"path": str(path)})
    make(tmp_path, parts, "Shared.tally")
    assert client.post(f"{url}/save", json={"over": True}).status_code == 200
    assert client.post(f"{url}/save", json={}).status_code == 200, "and it is this copy's own again"


def test_a_project_moved_away_is_not_quietly_made_twice(client, tmp_path):
    fid, _ = worked_on(client)
    url, folder = f"/files/{fid}", tmp_path / "Survey"
    folder.mkdir()
    client.post(f"{url}/save", json={"path": str(folder / "Work.tally")})
    (folder / "Work.tally").rename(folder / "Work, final.tally")
    got = client.post(f"{url}/save", json={})
    assert got.status_code == 409 and got.json()["over"] == "gone" and "no longer where" in got.json()["error"]
    assert not (folder / "Work.tally").exists()
    assert client.post(f"{url}/save", json={"over": True}).status_code == 200 and (folder / "Work.tally").exists()
    shutil.rmtree(folder)
    got = client.post(f"{url}/save", json={})
    assert got.status_code == 404 and got.json()["elsewhere"] is True and "over" not in got.json()


def test_a_zip_with_a_damaged_list_of_its_parts_is_called_damaged(client, tmp_path):
    """The list at the end of a zip says how each part is packed. A field of
    it that asks for something nobody has made yet is damage, and not a fault
    of Tally's: Python has another name for it in each place."""
    fid, _ = worked_on(client)
    client.post(f"/files/{fid}/save", json={"path": str(tmp_path / "good.tally")})
    shutil.copy(DATA / "study50.ods", tmp_path / "good.ods")
    frame = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    frame.to_excel(tmp_path / "good.xlsx", index=False)
    with zipfile.ZipFile(tmp_path / "good.omv", "w") as z:
        z.writestr("metadata.json", "{}")
    for kind in ("tally", "ods", "xlsx", "omv"):
        good = (tmp_path / f"good.{kind}").read_bytes()
        parts = [i for i in range(len(good)) if good.startswith(b"PK\x01\x02", i)]
        assert parts
        for at in parts:
            for field in (6, 8, 10):            # the version needed, the flags and the way it is packed
                bad = tmp_path / f"bad.{kind}"
                bad.write_bytes(good[:at + field] + b"\xff" + good[at + field + 1:])
                got = client.post("/files/open", json={"path": str(bad)})
                assert got.status_code in (200, 400) and "Something went wrong" not in got.text, (kind, field, got.text)
                if got.status_code == 200:
                    client.delete(f"/files/{got.json()['file']['id']}")


def test_whatever_a_damaged_project_holds_it_opens_or_says_why_not(client, tmp_path):
    fid, _ = worked_on(client)
    path = tmp_path / "Good.tally"
    client.post(f"/files/{fid}/save", json={"path": str(path)})
    good, r = path.read_bytes(), random.Random(4)
    for _ in range(60):
        bad = bytearray(good)
        for _ in range(r.choice([1, 3, 30])):
            bad[r.randrange(len(bad))] = r.randrange(256)
        (tmp_path / "Bad.tally").write_bytes(bytes(bad) if r.random() < 0.8 else bytes(bad[: r.randrange(len(bad))]))
        got = client.post("/files/open", json={"path": str(tmp_path / "Bad.tally")})
        assert got.status_code in (200, 400) and "Something went wrong" not in got.text, got.text
        if got.status_code == 200:
            client.delete(f"/files/{got.json()['file']['id']}")


SOUND = {"tally.json": {"format": "tally-project", "version": 1, "saved_at": "2026-01-01T00:00:00Z"}, "meta.json": {"name": "Kept", "variables": [{"name": "age", "label": "Age"}]},
         "output.json": [{"id": "n", "kind": "note", "text": "Mine"}]}


@pytest.mark.parametrize("change, says", [
    ({"meta.json": b"{half"}, "its labels, missing codes, weight and filter could not be read"),
    ({"output.json": None}, "its Report could not be read"),
    ({"output.json": [{"id": "n", "kind": "note", "text": "Mine"}, {"id": "r", "title": "T", "blocks": [3]}]}, "part of its Report could not be read"),
    ({"meta.json": [], "output.json": 3}, "its labels, missing codes, weight and filter and its Report could not be read"),
])
def test_a_project_damaged_in_part_opens_with_the_rest(client, tmp_path, change, says):
    members = {k: v for k, v in {**SOUND, "data.parquet": parquet_bytes(), **change}.items() if v is not None}
    path = make(tmp_path, members, "Hurt.tally")
    before = path.read_bytes()
    got = client.post("/files/open", json={"path": str(path)})
    assert got.status_code == 200, got.text
    f, output, rows = everything(client, got.json()["file"]["id"])
    assert says in f["source"]["notes"][0] and f["rows"] == len(data("binary")) and rows["rows"]
    if "output.json" not in change:
        assert [r["text"] for r in output["results"]] == ["Mine"]
    assert "project" not in f and client.post(f"/files/{f['id']}/save", json={}).status_code == 400, "Save asks where, and leaves the damaged one be"
    assert path.read_bytes() == before


def test_a_variable_described_oddly_costs_only_the_odd_part(client, tmp_path):
    name = str(data("binary").columns[0])
    odd = {"name": name, "label": {"a": 1}, "values": {"1": {"a": 1}, "0": "No"}, "missing": [{"a": 1}, 9], "missing_range": [3], "measure": ["x"]}
    path = make(tmp_path, {**SOUND, "meta.json": {"name": "Odd", "variables": [odd], "sets": [{"vars": ["x"]}, 3]}, "data.parquet": parquet_bytes()})
    f = client.get(f"/files/{client.post('/files/open', json={'path': str(path)}).json()['file']['id']}").json()["file"]
    v = f["variables"][0]
    assert v["label"] == "" and v["values"] == {"0": "No"} and v["missing"] == [9] and v["missing_range"] is None and f["sets"] == []
    assert client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": [name]}}}).status_code == 200


def folder_of(tmp_path, fid):
    return next(tmp_path.rglob(fid))


def test_a_file_whose_description_was_damaged_goes_back_one_change(client, tmp_path):
    fid, _ = worked_on(client)
    client.post(f"/files/{fid}/transform", json={"op": "compute", "target": "twice", "expr": "age * 2"})
    (folder_of(tmp_path, fid) / "meta.json").write_bytes(b"")
    assert [f["id"] for f in client.get("/files").json()["files"]] == [fid], "it does not vanish from the list"
    f, output, _ = everything(client, fid)
    assert f["weight"] == "wt" and "twice" not in [v["name"] for v in f["variables"]] and [v for v in f["variables"] if v["name"] == "gender"][0]["label"] == "Gender"
    assert "before the last change" in output["results"][0]["text"] and len(output["results"]) == 2
    assert len(f["steps"]) == 3 and client.post(f"/files/{fid}/undo", json={}).status_code == 200
    assert list(folder_of(tmp_path, fid).glob("meta-damaged-*.json")), "the damaged one is kept"


def test_a_file_whose_every_description_was_damaged_keeps_its_cases(client, tmp_path):
    f = upload(client, data("study"), "Clinic survey.csv")
    (folder_of(tmp_path, f["id"]) / "meta.json").write_bytes(b"\0" * 400)
    got, output, rows = everything(client, f["id"])
    assert got["rows"] == 600 and got["name"] == "Recovered file" and len(rows["rows"]) == 50 and "Every case is here" in output["results"][0]["text"]
    assert client.post(f"/files/{f['id']}/transform", json={"op": "compute", "target": "twice", "expr": "age * 2"}).status_code == 200


def test_a_description_is_mended_when_there_is_room_for_it(client, tmp_path, disk):
    fid, _ = worked_on(client)
    (folder_of(tmp_path, fid) / "meta.json").write_bytes(b"")
    disk("full")
    for _ in range(2):
        assert [f["id"] for f in client.get("/files").json()["files"]] == [fid], "it can be used meanwhile"
    assert (folder_of(tmp_path, fid) / "meta.json").exists()
    disk(None)
    f, output, _ = everything(client, fid)
    assert f["variables"] and "was damaged" in output["results"][0]["text"] and len(output["results"]) == 2, "said once"


@pytest.mark.parametrize("keep", [0, 0.5])
def test_damaged_data_is_said_to_be_and_never_saved_over_a_good_project(client, tmp_path, keep):
    fid, _ = worked_on(client)
    path = tmp_path / "Good.tally"
    client.post(f"/files/{fid}/save", json={"path": str(path)})
    good = path.read_bytes()
    file = next(folder_of(tmp_path, fid).glob("data*.parquet"))
    file.write_bytes(file.read_bytes()[: int(file.stat().st_size * keep)])
    for method, at, body in [("get", "rows?offset=0&limit=5", None), ("post", "run", {"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}), ("post", "transform", {"op": "compute", "target": "x", "expr": "age"}), ("post", "save", {})]:
        got = client.get(f"/files/{fid}/{at}") if body is None else client.post(f"/files/{fid}/{at}", json=body)
        assert got.status_code == 400 and "damaged on the disk" in got.json()["error"], (at, got.text)
    assert path.read_bytes() == good
    assert client.get(f"/files/{fid}/output").status_code == 200, "the Report is still there to read"
