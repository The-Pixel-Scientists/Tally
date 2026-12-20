"""Tally for an assistant the person brings themselves, over MCP (issue #128).

Tally has no AI in it. Someone who wants an assistant to help can connect
their own: the assistant's app starts this server,

    python -m tally_engine.assistant

with TALLY_DATA_DIR set as the engine has it, and talks to it over its
standard input and output with the Model Context Protocol. The command to
paste is in GET /assistant (app.py).

What it promises:

- Off until the person switches it on (Preferences, PUT /assistant). Off,
  every tool answers that it is off.
- Results and summaries only, never the data itself (Aaron, 20 December
  2026). The tools give the files' descriptions, the analyses on offer, and
  what an analysis finds: its sentences, its tables and the words about its
  charts. Never a row of data, a chart's points, or a table that lists
  single cases. Whatever the assistant reads, its own provider may see.
- Read only. It runs analyses but keeps nothing: no result is added to a
  file, no variable saved, no file made or changed.
- Every call it answers is written to an activity list beside the data
  (GET /assistant/activity), so the person can see what was run.

The protocol is written out here rather than taken from an MCP library, so
the base install grows by nothing. It speaks both the stateless revision
(2026-07-28: server/discover, the version in each request's _meta) and the
earlier ones that open with initialize, so older assistant apps can
connect. tests/test_assistant.py speaks to it as an assistant's app does;
it was also checked against the official MCP Python client (2.4.0) in all
three of its ways to connect: discover, initialize, and a fixed version.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from . import __version__
from .datasets import Files, Problem, json_value

MODERN = ("2026-07-28",)
HANDSHAKE = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
SERVER_KEY = "io.modelcontextprotocol/serverInfo"
SERVER = {"name": "tally", "title": "Tally", "version": __version__}

SETTINGS = "assistant/settings.json"
ACTIVITY = "assistant/activity.jsonl"
ACTIVITY_KEPT = 500
MOST_ROWS = 200                 # rows of any one table an assistant is given

INSTRUCTIONS = (
    "Tally is a statistics app on this person's computer. Use list_files to see their data files, describe_file for a "
    "file's variables, list_analyses and describe_analysis to choose an analysis and see what it needs, and "
    "run_analysis to run it. You are given results and summaries only, never the data's rows. Running an analysis "
    "here keeps nothing: the person can run it in Tally to keep it."
)

OFF = "Tally's assistant connection is switched off. The person can switch it on in Tally, under Preferences."


# ---------------------------------------------------------------- settings and activity, kept beside the data

def settings(store) -> dict:
    raw = store.read(SETTINGS)
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        got = {}
    return {"enabled": got.get("enabled") is True}


def set_settings(store, enabled: bool) -> dict:
    store.write(SETTINGS, json.dumps({"enabled": bool(enabled)}).encode(), "application/json")
    return settings(store)


def note(store, tool: str, arguments: dict, outcome: str) -> None:
    """One call, for the activity list: what was asked for and how it went.
    The newest ACTIVITY_KEPT are kept."""
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tool": tool, "arguments": arguments, "outcome": outcome}
    lines = activity(store, ACTIVITY_KEPT - 1, raw=True) + [json.dumps(entry, ensure_ascii=False)]
    store.write(ACTIVITY, ("\n".join(lines) + "\n").encode("utf-8"), "application/x-ndjson")


def activity(store, most: int = 200, raw: bool = False) -> list:
    data = store.read(ACTIVITY)
    lines = [ln for ln in (data or b"").decode("utf-8", "replace").splitlines() if ln.strip()][-most:] if most > 0 else []
    if raw:
        return lines
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


# ---------------------------------------------------------------- what an assistant is given

def summary_of(result: dict) -> dict:
    """A result as an assistant may have it: the findings, the tables (but
    none that lists single cases, and at most MOST_ROWS rows of any), the
    words about each chart but not its points, and the script."""
    blocks = []
    for b in result.get("blocks") or []:
        kind = b.get("type")
        if kind in ("sentence", "text", "notice", "heading"):
            blocks.append({"type": "finding" if kind == "sentence" else kind, "text": b.get("text", "")})
        elif kind == "table":
            cols = b.get("columns") or []
            if any(c.get("key") == "case" for c in cols):
                blocks.append({"type": "notice", "text": f"The table “{b.get('title', '')}” lists single cases, so it is not shared: Tally gives an assistant results and summaries only."})
                continue
            rows = b.get("rows") or []
            blocks.append({
                "type": "table", "title": b.get("title", ""), "columns": [c.get("label") or c.get("key") for c in cols],
                "rows": [[json_value(r.get(c["key"])) for c in cols] for r in rows[:MOST_ROWS]],
                "notes": list(b.get("footnotes") or []) + ([f"The first {MOST_ROWS} of {len(rows)} rows."] if len(rows) > MOST_ROWS else []),
            })
        elif kind == "chart":
            c = b.get("chart") or {}
            blocks.append({"type": "chart", "title": c.get("title", ""), "headline": c.get("headline"), "subtitle": c.get("subtitle"),
                           "description": c.get("description"), "n": (c.get("footer") or {}).get("n")})
    out = {"title": result.get("title", ""), "analysis": result.get("procedure"), "blocks": blocks}
    if result.get("code"):
        out["script"] = result["code"]
    return out


def variable_of(v: dict) -> dict:
    return {k: v.get(k) for k in ("name", "label", "type", "measure", "values", "missing", "missing_range") if v.get(k) not in (None, "", [], {})}


class Tools:
    """The tools, over the person's files as the engine keeps them."""

    def __init__(self, files: Files):
        self.files = files

    def file(self, args: dict) -> dict:
        wanted = str(args.get("file") or "")
        for f in self.files.list():
            if wanted in (f["id"], f["name"]):
                return self.files.read_meta(f["id"])
        raise Problem(f"There is no file called “{wanted}”. list_files gives the files there are.")

    def list_files(self, args: dict) -> dict:
        return {"files": [{"file": f["id"], "name": f["name"], "cases": f.get("rows", 0), "variables": f.get("variables", 0), "weight": f.get("weight")}
                          for f in self.files.list()]}

    def describe_file(self, args: dict) -> dict:
        meta = self.file(args)
        return {"file": meta["id"], "name": meta["name"], "cases": meta.get("rows", 0), "weight": meta.get("weight"),
                "filter": (meta.get("filter") or {}).get("expr"), "split": meta.get("split") or [],
                "variables": [variable_of(v) for v in meta["variables"]]}

    def list_analyses(self, args: dict) -> dict:
        from .procedures import load_all

        family = str(args.get("family") or "")
        return {"analyses": [{"analysis": p.id, "family": p.family, "title": p.title, "question": p.question}
                             for p in load_all().values() if not family or p.family == family]}

    def describe_analysis(self, args: dict) -> dict:
        from .procedures import load_all

        p = load_all().get(str(args.get("analysis") or ""))
        if p is None:
            raise Problem("There is no analysis by that name. list_analyses gives them.")
        d = p.to_dict()
        return {"analysis": p.id, "title": p.title, "question": p.question, "about": d.get("about"),
                "slots": [{k: s[k] for k in ("id", "label", "measures", "types", "min", "max", "hint")} for s in d["slots"]],
                "options": [{k: o_[k] for k in ("id", "label", "type", "default", "choices", "hint", "min", "max")} for o_ in d["options"]]}

    def run_analysis(self, args: dict) -> dict:
        from .procedures import run

        meta = self.file(args)
        slots, options = args.get("slots") or {}, args.get("options") or {}
        if not isinstance(slots, dict) or not isinstance(options, dict):
            raise Problem("slots and options are each an object, as describe_analysis shows.")
        result = run(str(args.get("analysis") or ""), {"slots": slots, "options": options}, self.files, meta, keep=False)
        return summary_of(result)

    def read_results(self, args: dict) -> dict:
        meta = self.file(args)
        kept = []
        for item in self.files.read_output(meta["id"]):
            if item.get("kind") in ("heading", "note"):
                kept.append({"type": item["kind"], "text": item.get("text", "")})
            elif item.get("blocks") is not None:
                kept.append(summary_of(item) | ({"note": item["note"]} if item.get("note") else {}))
        return {"file": meta["id"], "name": meta["name"], "results": kept}


FILE_ARG = {"file": {"type": "string", "description": "The file's id or its name, as list_files gives them."}}
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

TOOLS = [
    {"name": "list_files", "title": "List the data files", "description": "The data files open in Tally, with how many cases and variables each has.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "describe_file", "title": "Describe a file", "description": "A file's variables: names, labels, kinds, value labels and missing codes. Never its data.",
     "inputSchema": {"type": "object", "properties": FILE_ARG, "required": ["file"], "additionalProperties": False}},
    {"name": "list_analyses", "title": "List the analyses", "description": "The analyses Tally can run, each with the question it answers.",
     "inputSchema": {"type": "object", "properties": {"family": {"type": "string", "description": "Only this family, such as describe, compare or predict."}}, "additionalProperties": False}},
    {"name": "describe_analysis", "title": "Describe an analysis", "description": "What an analysis needs: its slots (which variables go where) and its options.",
     "inputSchema": {"type": "object", "properties": {"analysis": {"type": "string"}}, "required": ["analysis"], "additionalProperties": False}},
    {"name": "run_analysis", "title": "Run an analysis",
     "description": "Run an analysis on a file and give its findings, tables, the words about its charts and the Python script that repeats it. Nothing is kept on the file.",
     "inputSchema": {"type": "object", "properties": {**FILE_ARG, "analysis": {"type": "string"},
                                                       "slots": {"type": "object", "description": "Slot id to a list of variable names, as describe_analysis shows.", "additionalProperties": {"type": "array", "items": {"type": "string"}}},
                                                       "options": {"type": "object", "description": "Option id to value. Left out, each option keeps its default."}},
                     "required": ["file", "analysis", "slots"], "additionalProperties": False}},
    {"name": "read_results", "title": "Read the kept results", "description": "The results the person has kept on a file in Tally, with their headings and notes.",
     "inputSchema": {"type": "object", "properties": FILE_ARG, "required": ["file"], "additionalProperties": False}},
]
for t in TOOLS:
    t["annotations"] = READ_ONLY


# ---------------------------------------------------------------- the protocol

class Server:
    """One assistant app's connection: JSON-RPC messages in, answers out."""

    def __init__(self, files: Files):
        self.files = files
        self.tools = Tools(files)

    def answer(self, message: Any) -> dict | None:
        """The answer to one message, or None for a notification."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
        if "id" not in message:
            return None                                  # notifications/initialized and the rest: nothing to answer
        rid, method = message["id"], message["method"]
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        asked = (params.get("_meta") or {}).get(VERSION_KEY) if isinstance(params.get("_meta"), dict) else None
        if asked is not None and asked not in MODERN:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32022, "message": "Unsupported protocol version",
                                                            "data": {"supported": list(MODERN + HANDSHAKE), "requested": asked}}}
        modern = asked is not None or method == "server/discover"
        try:
            result = self.handle(method, params, modern)
        except RpcError as e:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": e.code, "message": str(e)}}
        if modern:
            result = {**result, "resultType": "complete", "_meta": {SERVER_KEY: SERVER}}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def handle(self, method: str, params: dict, modern: bool) -> dict:
        capabilities = {"tools": {"listChanged": False}}
        if method == "initialize":
            asked = params.get("protocolVersion")
            return {"protocolVersion": asked if asked in HANDSHAKE else HANDSHAKE[-1], "capabilities": capabilities,
                    "serverInfo": SERVER, "instructions": INSTRUCTIONS}
        if method == "server/discover":
            return {"supportedVersions": list(MODERN + HANDSHAKE), "capabilities": capabilities, "instructions": INSTRUCTIONS,
                    "ttlMs": 0, "cacheScope": "private"}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS} | ({"ttlMs": 60_000, "cacheScope": "private"} if modern else {})
        if method == "tools/call":
            return self.call(str(params.get("name") or ""), params.get("arguments") or {})
        raise RpcError(-32601, "Method not found")

    def call(self, name: str, args: Any) -> dict:
        if name not in {t["name"] for t in TOOLS}:
            raise RpcError(-32602, f"Unknown tool: {name}")
        if not isinstance(args, dict):
            raise RpcError(-32602, "arguments must be an object")
        store = self.files.store
        if not settings(store)["enabled"]:
            note(store, name, args, "refused: switched off")
            return {"content": [{"type": "text", "text": OFF}], "isError": True}
        try:
            got = getattr(self.tools, name)(args)
        except Problem as e:
            note(store, name, args, f"refused: {e}")
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}
        except Exception as e:  # noqa: BLE001 -- an analysis that failed is said, and the connection goes on
            note(store, name, args, "failed")
            return {"content": [{"type": "text", "text": f"Tally could not do that ({type(e).__name__})."}], "isError": True}
        note(store, name, args, "done")
        return {"content": [{"type": "text", "text": json.dumps(got, ensure_ascii=False)}], "structuredContent": got}


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def serve(files: Files, stdin=None, stdout=None) -> None:
    """Answer messages, one JSON object a line, until the input closes."""
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    server = Server(files)
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            real, sys.stdout = sys.stdout, sys.stderr          # a stray print would break the protocol
            try:
                reply = server.answer(message)
            finally:
                sys.stdout = real
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False, default=str) + "\n")
            stdout.flush()


def main() -> None:
    import warnings

    from .storage import create_store

    warnings.simplefilter("ignore")                  # nothing but the protocol may go to standard output
    serve(Files(create_store()))


if __name__ == "__main__":
    main()
