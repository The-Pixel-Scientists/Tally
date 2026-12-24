"""The assistant connection over MCP (issue #128): off until switched on,
read only until changes are allowed too, results and summaries only, and every call on the activity
list. Spoken to here as an assistant's app speaks to it: JSON-RPC, one
message a line, over a real process's standard input and output."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from conftest import data
from fastapi.testclient import TestClient
from test_engine import upload

from tally_engine import assistant
from tally_engine.app import create_app
from tally_engine.storage import LocalStore

V = {"_meta": {assistant.VERSION_KEY: "2026-07-28"}}


@pytest.fixture()
def tally(tmp_path):
    store = LocalStore(tmp_path)
    client = TestClient(create_app(store))
    f = upload(client, data("study"), name="Wave one.csv", headers={})
    return store, client, f


def talk(store, *messages):
    """The answers a real server process gives to these messages, in UTF-8
    even where Python would speak Windows' own character set."""
    env = {**os.environ, "TALLY_DATA_DIR": str(store.dir), "PYTHONIOENCODING": "cp1252"}
    lines = "".join(json.dumps(m) + "\n" for m in messages)
    done = subprocess.run([sys.executable, "-m", "tally_engine.assistant"], input=lines, capture_output=True, encoding="utf-8", env=env, timeout=120, check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


def call(rid, name, arguments=None, modern=True):
    return {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}, **(V if modern else {})}}


def test_an_assistant_connects_in_either_era_and_is_refused_until_switched_on(tally):
    store, client, _ = tally
    found, listed, refused, old_hello, old_list = talk(
        store,
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": V},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": V},
        call(3, "list_files"),
        {"jsonrpc": "2.0", "id": 4, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/list", "params": {}},
    )
    d = found["result"]
    assert "2026-07-28" in d["supportedVersions"] and "2025-11-25" in d["supportedVersions"] and d["resultType"] == "complete"
    assert d["_meta"][assistant.SERVER_KEY]["name"] == "tally" and d["cacheScope"] == "private" and "tools" in d["capabilities"]
    names = [t["name"] for t in listed["result"]["tools"]]
    assert names == ["list_files", "describe_file", "list_analyses", "describe_analysis", "run_analysis", "read_results", "list_changes", "change_data"]
    assert [t["name"] for t in listed["result"]["tools"] if not t["annotations"]["readOnlyHint"]] == ["change_data"] and listed["result"]["ttlMs"] >= 0
    assert not any(t["annotations"]["destructiveHint"] for t in listed["result"]["tools"])
    assert refused["result"]["isError"] and "switched off" in refused["result"]["content"][0]["text"]
    assert old_hello["result"]["protocolVersion"] == "2025-06-18" and "resultType" not in old_hello["result"]
    assert old_list["result"]["tools"] and "resultType" not in old_list["result"]
    assert client.get("/assistant/activity").json()["activity"][-1] == {**client.get("/assistant/activity").json()["activity"][-1], "tool": "list_files", "outcome": "refused: switched off"}


def test_switched_on_it_shares_results_and_summaries_never_rows(tally):
    store, client, f = tally
    on = client.get("/assistant").json()
    assert on["enabled"] is False and on["args"][-1] == "tally_engine.assistant" and on["env"]["TALLY_DATA_DIR"] == str(store.dir)
    assert client.put("/assistant", json={"enabled": True}).json()["enabled"] is True
    before = client.get(f"/files/{f['id']}").json()["file"]
    files, about, analyses, needs, run, explore, kept, bad_version, unknown = talk(
        store,
        call(1, "list_files"),
        call(2, "describe_file", {"file": "Wave one"}),
        call(3, "list_analyses", {"family": "compare"}),
        call(4, "describe_analysis", {"analysis": "ttest_independent"}),
        call(5, "run_analysis", {"file": f["id"], "analysis": "ttest_independent", "slots": {"vars": ["score1"], "by": ["gender"]}}),
        call(6, "run_analysis", {"file": f["id"], "analysis": "explore", "slots": {"vars": ["score1"]}, "options": {"extremes": True}}),
        call(7, "read_results", {"file": f["id"]}),
        {"jsonrpc": "2.0", "id": 8, "method": "tools/list", "params": {"_meta": {assistant.VERSION_KEY: "2099-01-01"}}},
        call(9, "drop_tables"),
    )
    assert files["result"]["structuredContent"]["files"] == [{"file": f["id"], "name": "Wave one", "cases": 600, "variables": 22, "weight": None}]
    variables = about["result"]["structuredContent"]["variables"]
    assert {"name": "score1", "type": "number"}.items() <= variables[12].items() and "rows" not in about["result"]["structuredContent"]
    assert {a["analysis"] for a in analyses["result"]["structuredContent"]["analyses"]} >= {"ttest_independent", "anova_oneway"}
    assert [s["id"] for s in needs["result"]["structuredContent"]["slots"]] == ["vars", "by"]
    got = run["result"]["structuredContent"]
    assert "form" not in needs["result"]["structuredContent"]["options"][0]
    assert got["title"] == "Independent-samples t-test" and "import pandas" in got["script"]
    assert any(b["type"] == "finding" and "score1" in b["text"] for b in got["blocks"])
    assert any(b["type"] == "table" and b["rows"] for b in got["blocks"])
    chart = next(b for b in got["blocks"] if b["type"] == "chart")
    assert set(chart) == {"type", "title", "headline", "subtitle", "description", "n"}, "a chart's words, never its points"
    blocks = explore["result"]["structuredContent"]["blocks"]
    assert not any(b["type"] == "table" and "Case number" in b["columns"] for b in blocks)
    assert any(b["type"] == "notice" and "lists single cases" in b["text"] for b in blocks)
    assert kept["result"]["structuredContent"]["results"] == [], "running here keeps nothing"
    after = client.get(f"/files/{f['id']}").json()["file"]
    assert after["steps"] == before["steps"] and after["variables"] == before["variables"]
    assert bad_version["error"]["code"] == -32022 and bad_version["error"]["data"]["requested"] == "2099-01-01"
    assert unknown["error"]["code"] == -32602
    seen = client.get("/assistant/activity").json()["activity"]
    assert [a["tool"] for a in seen[-7:]] == ["list_files", "describe_file", "list_analyses", "describe_analysis", "run_analysis", "run_analysis", "read_results"]
    assert seen[-3]["arguments"]["slots"] == {"vars": ["score1"], "by": ["gender"]} and all(a["outcome"] == "done" for a in seen[-7:])


def test_a_mistake_is_said_to_the_assistant_and_the_connection_goes_on(tally):
    store, client, f = tally
    client.put("/assistant", json={"enabled": True})
    nofile, wrong, after = talk(
        store,
        call(1, "describe_file", {"file": "Nothing"}),
        call(2, "run_analysis", {"file": f["id"], "analysis": "ttest_independent", "slots": {"vars": ["nope"], "by": ["gender"]}}),
        call(3, "list_files"),
    )
    assert nofile["result"]["isError"] and "no file called “Nothing”" in nofile["result"]["content"][0]["text"]
    assert wrong["result"]["isError"] and after["result"]["structuredContent"]["files"]
    assert client.put("/assistant", json={"enabled": "yes"}).status_code == 400


def test_changes_need_a_second_switch_are_marked_as_the_assistants_and_undo(tally):
    store, client, f = tally
    assert client.put("/assistant", json={"enabled": True}).json() == {"enabled": True, "changes": False}
    listed, refused = talk(store, call(1, "list_changes"), call(2, "change_data", {"file": f["id"], "change": "compute", "options": {"target": "twice", "expr": "age * 2"}}))
    assert listed["result"]["structuredContent"]["allowed"] is False and "compute" in {c["change"] for c in listed["result"]["structuredContent"]["changes"]}
    assert refused["result"]["isError"] and "switched off for assistants" in refused["result"]["content"][0]["text"]
    assert "twice" not in [v["name"] for v in client.get(f"/files/{f['id']}").json()["file"]["variables"]]

    assert client.put("/assistant", json={"changes": True}).json() == {"enabled": True, "changes": True}
    made, banded, deleting, merging = talk(
        store,
        call(1, "change_data", {"file": "Wave one", "change": "compute", "options": {"target": "twice", "expr": "age * 2", "label": "Age doubled"}}),
        call(2, "change_data", {"file": f["id"], "change": "bins", "options": {"var": "income", "into": "income_band", "method": "quantiles", "n": 4}}),
        call(3, "change_data", {"file": f["id"], "change": "select", "options": {"mode": "delete", "expr": "age > 40"}}),
        call(4, "change_data", {"file": f["id"], "change": "merge", "options": {}}),
    )
    got = made["result"]["structuredContent"]
    assert "twice" in got["variables"] and got["cases"] == 600 and "Undo" in got["undo"]
    assert "income_band" in banded["result"]["structuredContent"]["variables"]
    assert deleting["result"]["isError"] and "never delete" in deleting["result"]["content"][0]["text"]
    assert merging["result"]["isError"] and merging["result"]["content"][0]["text"].startswith("An assistant can make only")
    assert "rows" not in json.dumps(got) and "57" not in json.dumps(got["variables"]), "what was done, never the data"
    meta = client.get(f"/files/{f['id']}").json()["file"]
    assert [(s["op"], s.get("by")) for s in meta["steps"][-2:]] == [("compute", "assistant"), ("bins", "assistant")]
    assert meta["rows"] == 600
    undone = client.post(f"/files/{f['id']}/undo", json={}).json()
    assert "income_band" not in [v["name"] for v in (undone.get("file") or undone)["variables"]]

    assert client.put("/assistant", json={"enabled": False}).json() == {"enabled": False, "changes": False}, "off is off for changes too"
    assert client.put("/assistant", json={"enabled": True}).json()["changes"] is False
    assert client.put("/assistant", json={}).status_code == 400 and client.put("/assistant", json={"changes": "yes"}).status_code == 400


def test_an_option_of_several_parts_says_what_it_takes():
    """An assistant that sends the wrong form gets the wrong model, or a refusal it cannot act on."""
    from tally_engine.procedures import FORMS, load_all

    takes = {o.type for p in load_all().values() for o in p.options}
    assert takes - {"check", "select", "number", "text", "checks"} == set(FORMS)
    said = next(o for o in assistant.Tools.describe_analysis(None, {"analysis": "cfa"})["options"] if o["id"] == "factors")
    assert said["slot"] == "items" and json.loads(said["form"].split("]: ")[0] + "]")[0] == {"name": "Trust", "items": ["q1", "q2", "q3"]}


def test_a_full_disk_is_said_to_the_assistant_too(tally, monkeypatch):
    import errno

    from tally_engine.datasets import Files

    store, client, _ = tally
    server = assistant.Server(Files(store))
    client.put("/assistant", json={"enabled": True, "changes": True})

    def full(*_a, **_k):
        raise OSError(errno.ENOSPC, "full")
    monkeypatch.setattr(LocalStore, "write", full)
    listed = server.call("list_files", {})
    assert not listed.get("isError"), "asking needs no room"
    file = listed["structuredContent"]["files"][0]["file"]
    changed = server.call("change_data", {"file": file, "change": "compute", "options": {"target": "twice", "expr": "age * 2"}})
    assert changed.get("isError") and "is full" in changed["content"][0]["text"], changed


def test_words_in_any_script_go_both_ways_and_half_an_emoji_ends_nothing(tally):
    store, client, f = tally
    assistant.set_settings(store, enabled=True, changes=True)
    label = "Χαρά ≥ 5, “très” 😀"
    changed, told, half, after = talk(store, call(1, "change_data", {"file": f["id"], "change": "variable", "options": {"name": "age", "label": label}}), call(2, "describe_file", {"file": f["id"]}),
                                      call(3, "describe_file", {"file": "wave \ud83d"}), call(4, "ping"))
    assert not changed["result"].get("isError")
    assert next(v for v in told["result"]["structuredContent"]["variables"] if v["name"] == "age")["label"] == label
    assert half["result"]["isError"] and "“wave ?”" in half["result"]["content"][0]["text"]
    assert after["id"] == 4, "it goes on"
    url = f"/files/{f['id']}/transform"
    assert client.post(url, content=b'{"op": "variable", "name": "age", "label": "Old \\ud83d", "values": {"\\uD83D": "x"}}').status_code == 200
    assert next(v for v in client.get(f"/files/{f['id']}").json()["file"]["variables"] if v["name"] == "age")["label"] == "Old ?"
    assert client.post(url, content=b'{"op": "\xed\xa0\xbd"}').status_code == 400
