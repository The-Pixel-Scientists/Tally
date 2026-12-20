"""The assistant connection over MCP (issue #128): off until switched on,
read only, results and summaries only, and every call on the activity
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
    """The answers a real server process gives to these messages."""
    env = {**os.environ, "TALLY_DATA_DIR": str(store.dir)}
    lines = "".join(json.dumps(m) + "\n" for m in messages)
    done = subprocess.run([sys.executable, "-m", "tally_engine.assistant"], input=lines, capture_output=True, text=True, env=env, timeout=120, check=True)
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
    assert names == ["list_files", "describe_file", "list_analyses", "describe_analysis", "run_analysis", "read_results"]
    assert all(t["annotations"]["readOnlyHint"] for t in listed["result"]["tools"]) and listed["result"]["ttlMs"] >= 0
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
