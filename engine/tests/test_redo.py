# SPDX-License-Identifier: Apache-2.0
"""Redo: a change undone by mistake, or one Undo too many, comes back."""

import json

import pytest
from conftest import data
from test_engine import ME, client, upload  # noqa: F401 (client is a fixture)

from tally_engine import datasets
from tally_engine.datasets import Problem


def say(meta):
    return [s["say"] for s in meta["steps"]]


@pytest.fixture
def made(study, files):
    """A file with four changes: x0 to x3 made."""
    meta = study(data("binary")).meta
    for n in range(4):
        df = files.read_frame(meta)
        df[f"x{n}"] = n
        meta = files.save(meta, df, step={"op": "compute", "say": f"x{n} made."})
    return meta


def has(files, meta):
    return [c for c in files.read_frame(files.read_meta(meta["id"])).columns if c.startswith("x")]


def test_what_was_undone_is_done_again_a_step_at_a_time_or_all_at_once(files, made):
    before = json.loads(json.dumps(files.read_meta(made["id"])))
    for _ in range(3):
        files.undo(made["id"])
    assert has(files, made) == ["x0"] and files.can_redo(files.read_meta(made["id"])) == "x1 made."
    assert say(files.redo(made["id"])) == ["x0 made.", "x1 made."] and has(files, made) == ["x0", "x1"]
    after = files.redo(made["id"], 2)
    assert files.can_redo(after) is None
    assert {k: v for k, v in after.items() if k not in ("changed_at", "opened_at")} == {k: v for k, v in before.items() if k not in ("changed_at", "opened_at")}
    # going back several at once, and part of the way forward, then back again
    files.undo(made["id"], to=before["steps"][1]["id"])
    assert has(files, made) == ["x0"]
    files.redo(made["id"])
    files.undo(made["id"])
    assert has(files, made) == ["x0"] and say(files.redo(made["id"], 20)) == say(before), "as many as there are"
    with pytest.raises(Problem, match="nothing to redo"):
        files.redo(made["id"])
    for _ in range(4):
        files.undo(made["id"])
    assert has(files, made) == [] and not files.can_undo(made["id"])


def test_a_new_change_leaves_nothing_to_redo(files, made):
    files.undo(made["id"])
    meta = files.read_meta(made["id"])
    df = files.read_frame(meta)
    df["other"] = 1
    meta = files.save(meta, df)
    assert files.can_redo(meta) is None and not files._undone(made["id"])


def test_a_name_and_a_project_saved_since_stay(files, made):
    files.undo(made["id"])
    files.write_meta({**files.read_meta(made["id"]), "name": "Renamed", "project": {"path": "/x.tally", "print": "p"}})
    meta = files.redo(made["id"])
    assert meta["name"] == "Renamed" and meta["project"]["path"] == "/x.tally" and has(files, made)[-1] == "x3"


def test_an_undo_cut_short_offers_no_redo_and_the_next_one_works(files, made, monkeypatch):
    real = files.write_meta
    monkeypatch.setattr(files, "write_meta", lambda meta: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(OSError):
        files.undo(made["id"])
    monkeypatch.setattr(files, "write_meta", real)
    assert has(files, made) == ["x0", "x1", "x2", "x3"] and files.can_redo(files.read_meta(made["id"])) is None
    files.undo(made["id"])
    assert has(files, made) == ["x0", "x1", "x2"]
    files.redo(made["id"])
    assert has(files, made) == ["x0", "x1", "x2", "x3"] and not files._undone(made["id"])


def test_a_damaged_or_missing_one_is_not_offered(files, made):
    files.undo(made["id"])
    key = files._undone(made["id"])[-1]
    files.store.write(key, b"{", "application/json")
    assert files.can_redo(files.read_meta(made["id"])) is None
    with pytest.raises(Problem, match="nothing to redo"):
        files.redo(made["id"])


def test_a_file_described_afresh_is_as_it_was_left_and_not_as_it_was_before_the_undo(files, made):
    for _ in range(4):
        files.undo(made["id"])
    files.store.write(files.paths(made["id"]).meta, b"\x00" * 40)
    meta = files.read_meta(made["id"])
    assert meta["name"] == "Recovered file" and has(files, meta) == []


def test_twenty_changes_can_be_undone_and_done_again(files, made):
    meta = made
    for n in range(4, 24):
        meta = files.save(meta, files.read_frame(meta).assign(**{f"x{n}": n}), step={"op": "compute", "say": f"x{n} made."})
    for _ in range(datasets.UNDO_LEVELS):
        files.undo(made["id"])
    meta = files.redo(made["id"], datasets.UNDO_LEVELS)
    assert len(meta["steps"]) == datasets.UNDO_LEVELS and len(meta["earlier"]) == 4 and has(files, made)[-1] == "x23"


def test_through_the_engine(client):  # noqa: F811
    f = upload(client, data("study"), name="Redo.csv")
    url = f"/files/{f['id']}"
    for o in ({"op": "weight", "var": "wt"}, {"op": "compute", "target": "half", "expr": "age / 2"}):
        assert client.post(f"{url}/transform", json=o, headers=ME).status_code == 200
    whole = client.get(url, headers=ME).json()["file"]
    assert whole["redo"] is None
    undone = client.post(f"{url}/undo", json={"to": whole["steps"][0]["id"]}, headers=ME).json()
    assert undone["file"]["steps"] == [] and undone["file"]["redo"] == whole["steps"][0]["say"]
    one = client.post(f"{url}/redo", headers=ME).json()
    assert one["say"] == f"Done again: {whole['steps'][0]['say']}" and one["file"]["weight"] == "wt" and one["file"]["redo"] == whole["steps"][1]["say"]
    client.post(f"{url}/undo", headers=ME)
    both = client.post(f"{url}/redo", json={"times": 2}, headers=ME).json()
    assert both["say"] == "2 changes were done again." and both["file"]["steps"] == whole["steps"] and both["file"]["variables"] == whole["variables"]
    assert client.post(f"{url}/redo", headers=ME).json()["error"] == "There is nothing to redo."
    for bad in (0, -1, 21, True, "2"):
        assert client.post(f"{url}/redo", json={"times": bad}, headers=ME).status_code == 400
