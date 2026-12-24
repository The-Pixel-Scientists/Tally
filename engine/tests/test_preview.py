"""A run that follows a preview of the same thing takes its answer (preview.py)."""

import threading
import time

import pandas as pd
import pytest
from test_engine import ME, client, upload  # noqa: F401  (client is a fixture)

from tally_engine import app as the_app
from tally_engine.procedures import run as run_procedure

ASK = {"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}, "options": {}}}


def counting(monkeypatch, slow=0.0):
    ran = []

    def one(proc, *args, **kwargs):
        ran.append(proc)
        time.sleep(slow)
        return run_procedure(proc, *args, **kwargs)
    monkeypatch.setattr(the_app, "run_procedure", one)
    return ran


@pytest.fixture()
def study(client):
    f = upload(client, pd.DataFrame({"region": [1, 2, 2, 3, 1, 2] * 10, "a": range(60), "b": [x * x % 7 for x in range(60)]}))
    return f"/files/{f['id']}"


def test_a_run_takes_the_answer_of_its_preview(client, study, monkeypatch):
    ran = counting(monkeypatch)
    shown = client.post(f"{study}/run", json={**ASK, "keep": False}, headers=ME).json()["result"]
    assert client.get(f"{study}/output", headers=ME).json()["results"] == []
    kept = client.post(f"{study}/run", json=ASK, headers=ME).json()["result"]
    assert len(ran) == 1 and kept["blocks"] == shown["blocks"] and kept["id"] != shown["id"]
    assert [r["id"] for r in client.get(f"{study}/output", headers=ME).json()["results"]] == [kept["id"]]
    client.post(f"{study}/run", json=ASK, headers=ME)
    assert len(ran) == 2, "a preview is used once"


def test_a_run_waits_for_a_preview_still_being_worked_out(client, study, monkeypatch):
    ran = counting(monkeypatch, slow=0.5)
    first = threading.Thread(target=lambda: client.post(f"{study}/run", json={**ASK, "keep": False}, headers=ME))
    first.start()
    while not ran:
        time.sleep(0.01)
    assert client.post(f"{study}/run", json=ASK, headers=ME).status_code == 200
    first.join()
    assert len(ran) == 1


def test_a_preview_of_something_else_is_not_the_answer(client, study, monkeypatch):
    ran = counting(monkeypatch)
    look = lambda ask: client.post(f"{study}/run", json={**ask, "keep": False}, headers=ME)
    look(ASK)
    client.post(f"{study}/run", json={**ASK, "spec": {**ASK["spec"], "options": {"chart": False}}}, headers=ME)
    assert len(ran) == 2, "other choices"
    look(ASK)
    assert client.post(f"{study}/transform", json={"op": "select", "mode": "filter", "expr": "a < 30"}, headers=ME).status_code == 200
    kept = client.post(f"{study}/run", json=ASK, headers=ME).json()["result"]
    assert len(ran) == 4 and kept["context"]["filter"] == "a < 30", "the file has changed since"
    wrong = {"procedure": "frequencies", "spec": {"slots": {"vars": ["nowhere"]}}}
    assert look(wrong).status_code == client.post(f"{study}/run", json=wrong, headers=ME).status_code == 400


def test_a_preview_has_saved_nothing_so_a_run_that_saves_is_done_in_full(client, study, monkeypatch):
    ran = counting(monkeypatch)
    ask = {"procedure": "kmeans", "spec": {"slots": {"vars": ["a", "b"]}, "options": {"k": 2, "save": True}}}
    client.post(f"{study}/run", json={**ask, "keep": False}, headers=ME)
    made = client.post(f"{study}/run", json=ask, headers=ME).json()
    assert len(ran) == 2 and made["result"]["saved"] == ["Cluster"] and "Cluster" in [v["name"] for v in made["file"]["variables"]]
