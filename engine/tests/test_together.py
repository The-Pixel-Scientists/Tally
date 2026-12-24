"""Things done to one file at the same moment: each must hold, and none may
leave the file or its results broken. The person's own clicks can overlap,
a long analysis leaves time to change the file, and a connected assistant
works from a process of its own."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import HERE, data
from fastapi.testclient import TestClient

from tally_engine import transforms
from tally_engine.app import create_app
from tally_engine.datasets import Files, Problem
from tally_engine.procedures import REGISTRY, load_all
from tally_engine.storage import Busy, LocalStore, without_prefix


@pytest.fixture()
def client(store):
    return TestClient(create_app(store), raise_server_exceptions=False)


@pytest.fixture()
def file_id(files):
    return files.create("Study", data("study"))["id"]


def at_once(*jobs):
    """Run these on threads that start together; their answers, in order."""
    gate = threading.Barrier(len(jobs))

    def go(job):
        gate.wait()
        return job()
    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(go, jobs))


NAMES = ["q1", "q2", "q3", "q4", "q5", "q6", "age", "income"]


def test_changes_made_at_once_all_hold(client, files, file_id):
    jobs = [lambda n=n: client.post(f"/files/{file_id}/transform", json={"op": "variable", "name": n, "label": f"New {n}"}) for n in NAMES[:4]]
    jobs += [lambda n=n: client.post(f"/files/{file_id}/transform", json={"op": "compute", "target": f"z_{n}", "expr": f"{n} + 1"}) for n in NAMES[4:]]
    assert [r.status_code for r in at_once(*jobs)] == [200] * 8
    meta = files.read_meta(file_id)
    variables = {v["name"]: v for v in meta["variables"]}
    assert [variables[n]["label"] for n in NAMES[:4]] == [f"New {n}" for n in NAMES[:4]]
    assert {f"z_{n}" for n in NAMES[4:]} <= set(variables)
    assert len(meta["steps"]) == 8
    df = files.read_frame(meta)
    assert (df["z_age"].dropna() == df["age"].dropna() + 1).all()


def test_results_kept_at_once_all_hold(client, file_id):
    def frequencies(name):
        return client.post(f"/files/{file_id}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": [name]}, "options": {}}})
    notes = [lambda i=i: client.post(f"/files/{file_id}/output", json={"kind": "note", "text": f"Note {i}"}) for i in range(4)]
    answers = at_once(*[lambda n=n: frequencies(n) for n in NAMES], *notes)
    assert [r.status_code for r in answers] == [200] * 12
    kept = client.get(f"/files/{file_id}/output").json()["results"]
    assert len(kept) == 12 and len({r["id"] for r in kept}) == 12


def test_a_write_never_mixes_with_another(store):
    texts = [bytes([65 + i]) * (200_000 + 1000 * i) for i in range(8)]
    for _ in range(5):
        at_once(*[lambda t=t: store.write("files/one", t) for t in texts])
        assert store.read("files/one") in texts
    assert not list(store.dir.rglob("*.part"))


def test_a_read_during_writes_gets_one_of_them_whole(store):
    texts = [bytes([65 + i]) * 50_000 for i in range(4)]
    store.write("files/one", texts[0])

    def write(t):
        for _ in range(25):
            store.write("files/one", t)

    def read():
        return [store.read("files/one") in texts for _ in range(100)]

    answers = at_once(*[lambda t=t: write(t) for t in texts], read, read)
    assert all(answers[-1]) and all(answers[-2])


def test_a_copy_is_kept_where_the_disk_has_no_hard_links(store, monkeypatch):
    def refuse(*_):
        raise OSError("not on this disk")
    monkeypatch.setattr("os.link", refuse)
    store.write("files/one", b"first")
    assert store.keep_copy("files/one", "files/two")
    store.write("files/one", b"second")
    assert store.read("files/two") == b"first" and not list(store.dir.rglob("*.part"))


def test_a_path_windows_answers_for_a_file_being_replaced():
    """Seen on Windows: the folder's own file was taken for one outside it."""
    assert without_prefix("\\\\?\\C:\\Users\\a\\Tally\\files\\one") == "C:\\Users\\a\\Tally\\files\\one"
    assert without_prefix("\\\\?\\UNC\\server\\share\\one") == "\\\\server\\share\\one"
    assert without_prefix("C:\\Users\\a") == "C:\\Users\\a" and without_prefix("/home/a") == "/home/a"


def saver(monkeypatch, during):
    """Factor analysis saving its scores, with during() called once it has
    worked them out and before it saves."""
    load_all()
    proc = REGISTRY["cfa"]
    real = proc.fn

    def fn(*args):
        res = real(*args)
        during()
        return res
    monkeypatch.setattr(proc, "fn", fn)
    items = NAMES[:6]
    return {"procedure": "cfa", "spec": {"slots": {"items": items}, "options": {"factors": [{"name": "First", "items": items[:3]}, {"name": "Second", "items": items[3:]}], "save": True}}}


def test_a_label_changed_while_an_analysis_ran_is_kept_with_what_it_saves(client, files, file_id, monkeypatch):
    ask = saver(monkeypatch, lambda: transforms.apply(files, file_id, "variable", {"name": "age", "label": "Age last birthday"}))
    r = client.post(f"/files/{file_id}/run", json=ask).json()
    assert r["result"]["saved"] == ["First", "Second"]
    variables = {v["name"]: v for v in r["file"]["variables"]}
    assert variables["age"]["label"] == "Age last birthday" and "First" in variables


def test_a_filter_set_while_an_analysis_ran_is_not_said_to_be_in_its_result(client, files, file_id, monkeypatch):
    ask = saver(monkeypatch, lambda: transforms.apply(files, file_id, "select", {"expr": "age >= 30"}))
    r = client.post(f"/files/{file_id}/run", json=ask).json()
    assert r["result"]["saved"] == ["First", "Second"]
    assert not r["result"]["context"].get("filter") and not r["result"]["reading"].get("filter")
    assert files.read_meta(file_id)["filter"]["expr"] == "age >= 30"


def test_scores_are_not_saved_beside_cases_that_changed_meanwhile(client, files, file_id, monkeypatch):
    ask = saver(monkeypatch, lambda: transforms.apply(files, file_id, "sort", {"by": [{"var": "age", "dir": "desc"}]}))
    r = client.post(f"/files/{file_id}/run", json=ask).json()
    assert "saved" not in r["result"] and "file" not in r
    assert any("data changed while this was running" in b.get("text", "") for b in r["result"]["blocks"])
    names = [v["name"] for v in files.read_meta(file_id)["variables"]]
    assert "First" not in names and len(client.get(f"/files/{file_id}/output").json()["results"]) == 1


def test_a_result_for_a_file_deleted_meanwhile_leaves_nothing_behind(client, store, file_id, monkeypatch, files):
    ask = saver(monkeypatch, lambda: files.delete(file_id))
    ask["spec"]["options"]["save"] = False
    assert client.post(f"/files/{file_id}/run", json=ask).status_code == 404
    assert not store.list(f"files/{file_id}")


def test_a_file_deleted_as_a_result_is_kept_goes_whole(client, store, file_id, monkeypatch, files):
    """The deletion comes between the result's look at the file and its writing."""
    ask = saver(monkeypatch, lambda: None)
    ask["spec"]["options"]["save"] = False
    write, others = Files.add_to_output, []

    def slowly(self, fid, *rest):
        others.append(threading.Thread(target=files.delete, args=(fid,)))
        others[0].start()
        others[0].join(0.3)
        write(self, fid, *rest)

    monkeypatch.setattr(Files, "add_to_output", slowly)
    client.post(f"/files/{file_id}/run", json=ask)
    others[0].join(10)
    assert not store.list(f"files/{file_id}")


ANOTHER = """
import sys
from tally_engine.datasets import Files
from tally_engine.storage import LocalStore
from tally_engine import transforms
files = Files(LocalStore(sys.argv[1]))
print("ready", flush=True)
sys.stdin.readline()
for i in range(10):
    transforms.apply(files, sys.argv[2], "compute", {"target": f"theirs{i}", "expr": "age + 1"}, by="assistant")
"""


def test_another_process_takes_its_turn(files, store, file_id):
    other = subprocess.Popen([sys.executable, "-c", ANOTHER, str(store.dir), file_id], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=HERE.parent)
    assert other.stdout.readline().strip() == "ready"
    other.stdin.write("\n")
    other.stdin.flush()
    for i in range(10):
        transforms.apply(files, file_id, "compute", {"target": f"mine{i}", "expr": "age + 1"})
    assert other.wait(120) == 0
    names = {v["name"] for v in files.read_meta(file_id)["variables"]}
    assert {f"mine{i}" for i in range(10)} | {f"theirs{i}" for i in range(10)} <= names


def test_waiting_ends(store, files, file_id):
    held, done = threading.Event(), threading.Event()

    def holder():
        with files.changing(file_id):
            held.set()
            done.wait(30)
    t = threading.Thread(target=holder)
    t.start()
    held.wait(30)
    try:
        with pytest.raises(Problem, match="still under way"):
            with files.changing(file_id, wait=0.05):
                pass
        with files.changing_output(file_id):            # results do not wait for the data
            pass
        with pytest.raises(Busy):                       # nor does a second store on the folder get in, as another process would not
            with LocalStore(store.dir).hold(f"files/{file_id}", wait=0.05):
                pass
        assert Files(LocalStore(store.dir)).read_meta(file_id)["id"] == file_id      # reading never waits
    finally:
        done.set()
        t.join()
    with files.changing(file_id, wait=1), files.changing(file_id, wait=1):            # and the same thread may take it twice
        pass


def test_what_a_crash_left_is_cleared_and_what_is_being_written_is_not(tmp_path):
    import os

    store = LocalStore(tmp_path)
    store.write("files/a/meta.json", json.dumps({}).encode())
    old, new = tmp_path / "files/a/meta.json.0a.part", tmp_path / "files/a/output.json.0b.part"
    old.write_bytes(b"x")
    new.write_bytes(b"y")
    os.utime(old, (1, 1))
    store.clear_parts()
    assert not old.exists() and new.exists()


def test_a_result_taken_out_can_be_put_back_where_it_was(client, file_id):
    ids = [client.post(f"/files/{file_id}/output", json={"kind": "note", "text": f"Note {i}"}).json()["item"]["id"] for i in range(5)]
    def there():
        return [r["id"] for r in client.get(f"/files/{file_id}/output").json()["results"]]
    def out(i):
        assert client.delete(f"/files/{file_id}/output/{ids[i]}").status_code == 200
    def back(i):
        return client.post(f"/files/{file_id}/output/{ids[i]}/restore")
    out(2)
    assert there() == [ids[0], ids[1], ids[3], ids[4]]
    assert [r["id"] for r in back(2).json()["results"]] == ids == there()
    assert back(2).status_code == 404 and there() == ids             # once only
    out(1), out(2)                                                   # its neighbour went too: after the nearest still there
    back(2)
    assert there() == [ids[0], ids[2], ids[3], ids[4]]
    out(0)
    assert [r["id"] for r in back(0).json()["results"]][0] == ids[0]


def test_a_result_taken_out_can_be_put_back_after_the_engine_restarts(client, store, file_id):
    """Stopping an analysis restarts it."""
    kept = client.post(f"/files/{file_id}/output", json={"kind": "note", "text": "Mine"}).json()["item"]["id"]
    client.delete(f"/files/{file_id}/output/{kept}")
    again = TestClient(create_app(store))
    assert [r["id"] for r in again.post(f"/files/{file_id}/output/{kept}/restore").json()["results"]] == [kept]


def test_nothing_drops_off_a_full_report_to_make_room_for_one_put_back(client, files, file_id):
    from tally_engine.app import OUTPUT_LIMIT

    files.write_output(file_id, [{"id": f"n{i}", "kind": "note", "text": "x"} for i in range(OUTPUT_LIMIT)])
    client.delete(f"/files/{file_id}/output/n0")
    extra = client.post(f"/files/{file_id}/output", json={"kind": "note", "text": "One more"}).json()["item"]["id"]
    r = client.post(f"/files/{file_id}/output/n0/restore")
    assert r.status_code == 400 and "Remove some first" in r.text
    client.delete(f"/files/{file_id}/output/{extra}")
    assert [x["id"] for x in client.post(f"/files/{file_id}/output/n0/restore").json()["results"]] == [f"n{i}" for i in range(OUTPUT_LIMIT)]


def test_a_full_report_refuses_a_new_result_and_keeps_every_old_one(client, files, file_id):
    """It used to drop the oldest, saying nothing."""
    from tally_engine.app import OUTPUT_LIMIT
    from tally_engine.project import MOST_RESULTS

    assert OUTPUT_LIMIT >= MOST_RESULTS         # or a run in a large project, opened again, would cost it results
    full = [{"id": f"n{i}", "kind": "note", "text": "x"} for i in range(OUTPUT_LIMIT)]
    files.write_output(file_id, full)
    before = files.read_meta(file_id)["variables"]
    ask = {"procedure": "kmeans", "spec": {"slots": {"vars": ["age", "income"]}, "options": {"save": True}}}
    r = client.post(f"/files/{file_id}/run", json=ask)
    assert r.status_code == 400 and "Remove some first" in r.text
    assert client.post(f"/files/{file_id}/output/replay", json={"from": file_id, "ids": ["n0"]}).status_code == 400
    assert client.post(f"/files/{file_id}/output", json={"kind": "note", "text": "One more"}).status_code == 400
    assert files.read_output(file_id) == full and files.read_meta(file_id)["variables"] == before
    # A preview keeps nothing, so it needs no room.
    ask["spec"]["options"]["save"] = False
    assert client.post(f"/files/{file_id}/run", json={**ask, "keep": False}).status_code == 200


def test_a_result_goes_after_what_is_kept_as_it_is(client, store, files, file_id):
    """The results there already are not written out afresh, however they were written."""
    key, ask = f"files/{file_id}/output.json", {"procedure": "frequencies", "spec": {"slots": {"vars": ["gender"]}, "options": {}}, "keep": True}
    for there in (None, b"[]", b"[ ]\n", '[{"id": "a", "kind": "note", "text": "Café ]"}]\n '.encode()):
        store.write(key, there) if there is not None else files.write_output(file_id, [])
        before = files.read_output(file_id)
        made = [client.post(f"/files/{file_id}/run", json=ask).json()["result"]["id"] for _ in range(2)]
        now = files.read_output(file_id)
        assert now[: len(before)] == before and [r["id"] for r in now[len(before):]] == made


def test_a_damaged_report_does_not_keep_the_person_from_their_data(client, store, file_id):
    store.write(f"files/{file_id}/output.json", b'[{"id": "a"}]}, {"id"')
    items = client.get(f"/files/{file_id}/output").json()["results"]
    assert [i["kind"] for i in items] == ["note"] and "damaged" in items[0]["text"]
    assert client.get(f"/files/{file_id}/output").json()["results"] == items
    aside = [k for k in store.list(f"files/{file_id}") if "output-damaged" in k]
    assert len(aside) == 1 and store.read(aside[0]).startswith(b'[{"id": "a"}]}')
