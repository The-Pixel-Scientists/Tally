# SPDX-License-Identifier: Apache-2.0
"""A file the person removed is kept for a week, whole, and comes back as it
was; after that, or when they say so, it is gone."""

import datetime as dt
import json

import pytest
from conftest import data
from fastapi.testclient import TestClient

from tally_engine import datasets
from tally_engine.app import create_app
from tally_engine.storage import LocalStore


@pytest.fixture
def store(tmp_path):
    return LocalStore(tmp_path / "store")


@pytest.fixture
def client(store):
    return TestClient(create_app(store))


@pytest.fixture
def file(client):
    f = client.post("/files/paste", json={"text": "age\tsex\n30\tF\n40\tM\n50\tF\n61\tM\n", "name": "Clinic"}).json()["file"]
    client.post(f"/files/{f['id']}/transform", json={"op": "compute", "target": "twice", "expr": "age * 2"})
    client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["sex"]}}})
    return f["id"]


def whole(store, base):
    return {k.split("/", 2)[2]: store.read(k) for k in store.list(base)}


def test_it_comes_back_with_its_results_and_its_undo_steps(client, store, file):
    before = whole(store, f"files/{file}")
    assert client.get("/removed").json() == {"files": [], "days": 7}
    assert client.delete(f"/files/{file}").json()["name"] == "Clinic"
    assert client.get("/files").json()["files"] == [] and client.get(f"/files/{file}").status_code == 404
    [kept] = client.get("/removed").json()["files"]
    assert (kept["name"], kept["rows"], kept["variables"], kept["results"]) == ("Clinic", 4, 3, 1) and kept["size"] > 0
    assert client.post(f"/removed/{file}").json()["file"]["id"] == file
    assert whole(store, f"files/{file}") == before and store.list("removed") == []
    assert "twice" not in {v["name"] for v in client.post(f"/files/{file}/undo").json()["file"]["variables"]}


def test_it_goes_for_good_when_the_person_says_so(client, store, file):
    client.delete(f"/files/{file}")
    assert client.delete(f"/removed/{file}").json()["files"] == []
    assert store.list("removed") == [] and store.list("files") == []
    r = client.post(f"/removed/{file}")
    assert r.status_code == 404 and "not kept any more" in r.json()["error"]


def test_it_goes_after_a_week_and_not_before(client, store, file, monkeypatch):
    client.delete(f"/files/{file}")
    today = datasets.now()
    monkeypatch.setattr(datasets, "now", lambda: today + dt.timedelta(days=6, hours=23))
    assert len(TestClient(create_app(store)).get("/removed").json()["files"]) == 1
    monkeypatch.setattr(datasets, "now", lambda: today + dt.timedelta(days=7, minutes=1))
    assert TestClient(create_app(store)).get("/removed").json()["files"] == [] and store.list("removed") == []


def test_what_a_late_run_left_behind_is_not_in_the_way(client, store, file):
    client.delete(f"/files/{file}")
    store.write(f"files/{file}/check.json", b"{}")
    client.post(f"/removed/{file}")
    assert len(client.get(f"/files/{file}/output").json()["results"]) == 1


def test_a_damaged_one_is_not_offered_and_does_not_hide_the_others(client, store, file):
    other = client.post("/files/paste", json={"text": "a\n1\n2\n", "name": "Other"}).json()["file"]["id"]
    for f in (file, other):
        client.delete(f"/files/{f}")
    store.write(f"removed/{file}/gone.json", b"\x00\x00")
    assert [f["name"] for f in client.get("/removed").json()["files"]] == ["Other"]


def test_an_address_that_is_no_file(client):
    assert client.post("/removed/..%2Ffiles").status_code == 404 and client.delete("/removed/nothing").status_code == 404


def test_with_no_room_left_a_file_can_still_be_removed(client, store, file, monkeypatch):
    def full(*_a, **_k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(store, "write", full)
    r = client.delete(f"/files/{file}")
    assert r.status_code == 200 and r.json()["kept"] is False and store.list("files") == [] and store.list("removed") == []


def test_what_another_program_holds_is_not_taken_for_a_full_disk(client, store, file, monkeypatch):
    before = whole(store, f"files/{file}")

    def held(*_a, **_k):
        raise PermissionError(13, "Access is denied")
    monkeypatch.setattr(store, "write", held)
    assert client.delete(f"/files/{file}").status_code >= 400
    assert whole(store, f"files/{file}") == before


def test_windows_can_refuse_to_move_a_folder_that_is_being_read(client, store, file, monkeypatch):
    from pathlib import Path

    before = whole(store, f"files/{file}")
    was = Path.rename

    def busy(self, to):
        if self.is_dir():
            raise PermissionError(13, "in use")
        return was(self, to)
    monkeypatch.setattr(Path, "rename", busy)
    client.delete(f"/files/{file}")
    assert client.get("/files").json()["files"] == []
    client.post(f"/removed/{file}")
    assert whole(store, f"files/{file}") == before
    assert json.loads(before["output.json"])
