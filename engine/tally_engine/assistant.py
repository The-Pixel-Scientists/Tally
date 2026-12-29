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
- Read only, unless the person also switches on changes. It runs analyses
  but keeps nothing: no result is added to a file, no variable saved, no
  file made. With changes on (a second switch, off by default), it may
  make the Data menu's gentler changes (CHANGES below): new and recoded
  variables, labels, missing codes, a filter, a weight, a split. Each is a
  step on the file marked as the assistant's, which Undo takes back. It
  can never delete cases or variables, type into cells, or merge, reshape
  or aggregate files.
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

from . import __version__, fresh
from .datasets import Files, Problem, json_value, read_sent
from .results import column_names
from .saving import in_the_store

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
    "here keeps nothing: the person can run it in Tally to keep it. If the person has allowed changes, list_changes and "
    "change_data make new or recoded variables and the like; each change shows in Tally's steps and can be undone."
)

OFF = "Tally's assistant connection is switched off. The person can switch it on in Tally, under Preferences."
NO_CHANGES = ("Changes to data are switched off for assistants. The person can allow them in Tally, under Preferences; "
              "until then, analyses run but nothing on a file changes.")

# The changes an assistant may make, with the options each takes. None deletes data or adds rows, and each is
# one step that Undo takes back. The Data menu's other changes (deleting cases or variables, typing into cells,
# Merge, Aggregate, Restructure) stay with the person.
CHANGES = {
    "compute": ("Compute a variable from a formula, for some cases or all", {"target": "twice", "expr": "age * 2", "if": "region = 2", "label": "Age doubled"}),
    "recode": ("Old values to new ones, into new variables or the same ones", {"vars": ["region"], "into": ["half"], "rules": [{"from": {"lo": 1, "hi": 2}, "to": 1}, {"from": "else", "to": 2}], "value_labels": {"1": "North or South", "2": "East or West"}}),
    "autorecode": ("Text answers to numbered codes with labels, lowest first where the words say so (Never to Always), the same codes for questions with the same answers", {"vars": ["transport"], "ending": "_code"}),
    "date_groups": ("Group dates by year, quarter, month, week, month_of_year, weekday or hour", {"var": "visited", "into": "visit_month", "by": "month"}),
    "time_between": ("Hours from one time of day to another (09:05 to 5:30 pm), or minutes where most are under an hour, or time from one date to another in minutes, hours, days, weeks, months or years, and whether the second has come; cases without it count to the last date there is (open: so_far) or are left out (leave); days can be counted with both ends (days: all) or as weekdays with both ends (days: weekdays), as for time off; with no end, how long ago each start was, up to a day (until) or today", {"start": "visited", "end": "returned", "unit": "days", "open": "so_far", "into": "days_away", "into_event": "came_back"}),
    "once_for_each": ("An amount written on every row of an order or an application, kept on the first row of each so that it is added up once", {"var": "order_total", "by": "order_no"}),
    "in_date": ("Whether certificates, checks or memberships were still in date on a day, or today, a yes or a no for each; lasts says that the dates are when each was last done, and for how many months that is good; blank says what no date is taken for, leave or no", {"vars": ["first_aid_expires"], "on": "2026-12-29", "blank": "no"}),
    "group_answers": ("Several answers put together under one name, into a new variable; no name leaves them out, and answers not spoken of stay as they are", {"vars": ["agreement"], "to": [{"from": [4, 5], "name": "Agree"}, {"from": [9], "name": ""}]}),
    "make_groups": ("Groups of your own, each with a name and a condition; a case is in the first that fits, and rest names everybody else, or is empty to leave them out", {"label": "Kind of customer", "groups": [{"name": "Young, in the North", "expr": "age < 25 and region = 1"}], "rest": "Everyone else"}),
    "ends_within": ("Which contracts, certificates or MOTs run out in the months from a day, or today, a yes or a no", {"var": "end_date", "months": 3}),
    "overdue": ("Which cases were due before a day, or today, and are not done, a yes or a no; finished lists the answers of the status that mean done", {"due": "due_date", "status": "status", "finished": ["Complete", "Cancelled"]}),
    "past_limit": ("Whether each number is past the limit held beside it, a yes or a no; how is above, at_or_above, below or at_or_below", {"var": "in_stock", "limit": "reorder_level", "how": "at_or_below"}),
    "on_time": ("Whether each case came by the day it was due, a yes or a no; one not come yet is late once that day has gone by. Where a number says how long each had from the first date, name it as within, with unit minutes, hours, days or weeks", {"due": "target_date", "came": "completed"}),
    "since_last": ("What was used between one reading of a meter and the next, by date, for each meter if there are several", {"var": "reading", "time": "read_on", "by": "site"}),
    "undilute": ("Colonies per ml, from the colonies on each plate, how it was diluted (10^-3, 1:1000, 0.001) and the ml plated", {"count": "colonies", "dilution": "dilution", "volume": "volume_ml"}),
    "codes_for_people": ("A code in place of each name, email address or phone number, the same one for the same answer", {"vars": ["email"]}),
    "first_part": ("Groups from how codes begin: the area of a postcode, the provider of an email address, or HR in HR0123", {"vars": ["postcode"]}),
    "age": ("Ages in whole years from dates of birth, on the day in another date (end) or on one day for everybody (on, today when left out)", {"start": "born", "on": "2025-06-30"}),
    "bins": ("Cut a number into bands: method quantiles, equal_width or cutpoints", {"var": "income", "into": "income_band", "method": "quantiles", "n": 4}),
    "standardise": ("z-scores of numbers, as new variables", {"vars": ["score1"]}),
    "rank": ("Rank cases on a number, within groups if given", {"var": "score3", "into": "score3_rank", "by": ["region"]}),
    "count": ("Count, for each case, how many of some variables hold given values", {"vars": ["q1", "q2", "q3"], "into": "fives", "values": ["5"]}),
    "averages": ("The same reading taken several times put together as its average, a new variable for each set", {"sets": {"WT": ["WT_1", "WT_2"], "KO": ["KO_1", "KO_2"]}}),
    "scale": ("One score from several questions, some turned round: score mean, sum or percent (0 to 100); least is how many must be answered", {"vars": ["q1", "q2", "q3"], "into": "content", "reverse": ["q3"], "score": "mean", "least": 2}),
    "dummies": ("A 0 or 1 variable for each category", {"var": "gender"}),
    "split_answers": ("Several answers in one cell, such as Email;Phone, to a 0 or 1 variable for each answer and a set of them for multiple_response; sep, one of ; , |, is worked out when left out. Where each says how many (2 adults, 1 child), a number for each and one for all", {"vars": ["contact"]}),
    "one_choice": ("A question with one answer each that has a variable of ticks or of 0 and 1 for each answer (region_north, region_south), put together as one variable of words", {"vars": ["region_north", "region_south"], "into": "region"}),
    "attendance": ("How often each person was there, as a number and a percentage, from a register: a row for each person, a column for each day or session, and marks such as P and A or / and N", {}),
    "as_numbers": ("Text that holds numbers, read as numbers", {"vars": ["word"]}),
    "as_dates": ("Text that is dates but for a word or two (On loan, Ongoing), read as dates, with a second variable that keeps the words. first (day, month or year) reads 25/12/19 or 251219 with that part first", {"vars": ["returned"]}),
    "tidy_text": ("Trim spaces and tidy the case of text answers", {"vars": ["transport"]}),
    "fill_down": ("Blanks take the last value above them, where a group is named on its first row only", {"vars": ["region"]}),
    "mark_answers": ("Marks a quiz whose right answers are a row of the file (KEY): 1 or 0 for each question, and the number right", {}),
    "section_names": ("Rows that only name the part of the table under them (Staff, then its items), taken out of the cases and made a variable, Section", {"var": "item"}),
    "first_row_names": ("Headings typed into the first row of a file started empty, taken out of the cases and made the names of the variables", {}),
    "split_pair": ("Two numbers or two dates in one answer (blood pressure as 120/80, or Jan 24 - Feb 24), each in a variable of its own", {"vars": ["pressure"]}),
    "one_date": ("A date from the year in one variable, the month in another and, if there is one, the day in a third; or a year and a quarter, as {year, quarter}; or a date and the time of day beside it, as {date, time}", {"year": "year", "month": "month"}),
    "clock_hours": ("Times of day (23:30, 5.30 pm) as hours after midnight in a new variable, to be averaged; times that run through the night go on past 24. Or, with unit, how long something was: 3:45 is 3.75 minutes or 3.75 hours", {"vars": ["bedtime"], "unit": "optional: minutes or hours"}),
    "study_effects": ("Each study's effect and standard error for a meta-analysis, from what papers report. gives: means (n1, mean1, sd1, n2, mean2, sd2), events (events1, n1, events2, n2), correlation (r, n), interval (estimate, low, high) or variance (estimate, variance). measure: smd or md; rr, or or rd; z; ratio or difference", {"gives": "events", "measure": "rr", "events1": "died_drug", "n1": "n_drug", "events2": "died_placebo", "n2": "n_placebo"}),
    "swap_dates": ("Swap day and month in dates read the wrong way round", {"vars": ["seen"]}),
    "variable": ("A variable's label, measure (nominal, ordinal, scale), value labels or missing codes", {"name": "age", "label": "Age in years", "measure": "scale", "missing": [99]}),
    "variables": ("The same measure, value labels, missing codes or folder for several variables, or with like the value labels and missing codes of another", {"vars": ["q2", "q3"], "like": "q1"}),
    "missing_codes": ("Mark codes as missing in several variables at once", {"items": [{"name": "q1", "codes": [9]}, {"name": "q2", "codes": [9]}]}),
    "select": ("Filter the cases in use (kept in the file), or a random sample; mode all uses every case again", {"mode": "filter", "expr": "age >= 30"}),
    "weight": ("Weight cases by a variable; no var turns the weight off", {"var": "wt"}),
    "split": ("Split output by up to three variables; an empty list turns it off", {"vars": ["region"]}),
    "base": ("What percentages are out of: valid (those with an answer) or asked (missing codes count as answers)", {"base": "asked"}),
    "sort": ("Sort the cases", {"by": [{"var": "age", "dir": "desc"}]}),
}


# ---------------------------------------------------------------- settings and activity, kept beside the data

def settings(store) -> dict:
    """enabled: an assistant may connect. changes: it may also change data
    (CHANGES), which counts only while enabled."""
    raw = store.read(SETTINGS)
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        got = {}
    enabled = got.get("enabled") is True
    return {"enabled": enabled, "changes": enabled and got.get("changes") is True}


def set_settings(store, enabled: bool | None = None, changes: bool | None = None) -> dict:
    """Switch either or both; the one not given stays as it was. Switching
    the connection off switches changes off too."""
    now = settings(store)
    on = now["enabled"] if enabled is None else bool(enabled)
    allow = on and (now["changes"] if changes is None else bool(changes))
    store.write(SETTINGS, json.dumps({"enabled": on, "changes": allow}).encode(), "application/json")
    return settings(store)


def note(store, tool: str, arguments: dict, outcome: str) -> None:
    """One call, for the activity list: what was asked for and how it went.
    The newest ACTIVITY_KEPT are kept."""
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tool": tool, "arguments": arguments, "outcome": outcome}
    lines = activity(store, ACTIVITY_KEPT - 1, raw=True) + [json.dumps(entry, ensure_ascii=False)]
    try:
        store.write(ACTIVITY, ("\n".join(lines) + "\n").encode("utf-8"), "application/x-ndjson")
    except OSError:         # a full disk: the call itself is still answered
        pass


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
        if b.get("plain"):              # Basic's everyday words (#275), which say the finding again
            continue
        if kind in ("sentence", "text", "notice", "heading"):
            blocks.append({"type": "finding" if kind == "sentence" else kind, "text": b.get("text", "")})
        elif kind == "table":
            cols = b.get("columns") or []
            if any(c.get("key") == "case" for c in cols):
                blocks.append({"type": "notice", "text": f"The table “{b.get('title', '')}” lists single cases, so it is not shared: Tally gives an assistant results and summaries only."})
                continue
            rows = b.get("rows") or []
            blocks.append({
                "type": "table", "title": b.get("title", ""), "columns": [name or c.get("key") for name, c in zip(column_names(b), cols)],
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
    return {k: v.get(k) for k in ("name", "label", "type", "measure", "values", "missing", "missing_range", "folder") if v.get(k) not in (None, "", [], {})}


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
        from .procedures import FORMS, load_all

        p = load_all().get(str(args.get("analysis") or ""))
        if p is None:
            raise Problem("There is no analysis by that name. list_analyses gives them.")
        d = p.to_dict()
        return {"analysis": p.id, "title": p.title, "question": p.question, "about": d.get("about"),
                "slots": [{k: s[k] for k in ("id", "label", "measures", "types", "min", "max", "hint")} | ({"two_answers_fit_too": True} if s.get("two") else {}) for s in d["slots"]],
                "options": [{**{k: o_[k] for k in ("id", "label", "type", "default", "choices", "hint", "min", "max")}, **({"form": FORMS[o_["type"]], "slot": o_["of"]} if o_["type"] in FORMS else {})} for o_ in d["options"]]}

    def run_analysis(self, args: dict) -> dict:
        from .procedures import run

        meta = self.file(args)
        slots, options = args.get("slots") or {}, args.get("options") or {}
        if not isinstance(slots, dict) or not isinstance(options, dict):
            raise Problem("slots and options are each an object, as describe_analysis shows.")
        result = run(str(args.get("analysis") or ""), {"slots": slots, "options": options}, self.files, meta, keep=False)
        return summary_of(result)

    def list_changes(self, args: dict) -> dict:
        return {"allowed": settings(self.files.store)["changes"],
                "changes": [{"change": op, "what": what, "example": example} for op, (what, example) in CHANGES.items()]}

    def change_data(self, args: dict) -> dict:
        from . import transforms

        if not settings(self.files.store)["changes"]:
            raise Problem(NO_CHANGES)
        op = str(args.get("change") or "")
        if op not in CHANGES:
            raise Problem("An assistant can make only the changes list_changes gives.")
        options = args.get("options") or {}
        if not isinstance(options, dict):
            raise Problem("options is an object, as list_changes shows.")
        if op == "select" and options.get("mode") not in (None, "filter", "sample", "all"):
            raise Problem("An assistant can filter cases or take a sample, never delete them.")
        meta = self.file(args)
        done = transforms.apply(self.files, meta["id"], op, options, by="assistant")
        after = done["meta"]
        step = (after.get("steps") or [{}])[-1]
        return {"file": after["id"], "done": done["say"], "step": step.get("id"), "cases": after.get("rows", 0),
                "variables": [v["name"] for v in after["variables"]], "filter": (after.get("filter") or {}).get("expr"),
                "weight": after.get("weight"), "split": after.get("split") or [], "undo": "The person can take this back with Undo in Tally."}

    def read_results(self, args: dict) -> dict:
        meta = self.file(args)
        kept = []
        items = self.files.read_output(meta["id"])
        old = fresh.out_of_date(self.files, meta, items)
        for item in items:
            if item.get("kind") in ("heading", "note"):
                kept.append({"type": item["kind"], "text": item.get("text", "")})
            elif item.get("blocks") is not None:
                kept.append(summary_of(item) | ({"note": item["note"]} if item.get("note") else {}) | ({"out_of_date": old[item["id"]]} if item.get("id") in old else {}))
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
     "description": "Run an analysis on a file and give its findings, tables, the words about its charts and a few lines of Python that show the method and say what they leave out. Nothing is kept on the file.",
     "inputSchema": {"type": "object", "properties": {**FILE_ARG, "analysis": {"type": "string"},
                                                       "slots": {"type": "object", "description": "Slot id to a list of variable names, as describe_analysis shows.", "additionalProperties": {"type": "array", "items": {"type": "string"}}},
                                                       "options": {"type": "object", "description": "Option id to value. Left out, each option keeps its default."}},
                     "required": ["file", "analysis", "slots"], "additionalProperties": False}},
    {"name": "read_results", "title": "Read the kept results", "description": "The results the person has kept on a file in Tally, with their headings and notes.",
     "inputSchema": {"type": "object", "properties": FILE_ARG, "required": ["file"], "additionalProperties": False}},
]
for t in TOOLS:
    t["annotations"] = READ_ONLY
TOOLS += [
    {"name": "list_changes", "title": "List the changes to data",
     "description": "The changes to a file's data an assistant may make, each with an example of its options, and whether the person has allowed changes.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}, "annotations": READ_ONLY},
    {"name": "change_data", "title": "Change a file's data",
     "description": "Make one change to a file: a computed or recoded variable, labels, missing codes, a filter, a weight and the like. "
                    "Only when the person has allowed changes in Tally's Preferences. It shows in Tally's steps, marked as the assistant's, and Undo takes it back. "
                    "Gives what was done and the file's variables after it, never its data.",
     "inputSchema": {"type": "object", "properties": {**FILE_ARG, "change": {"type": "string", "enum": list(CHANGES)},
                                                       "options": {"type": "object", "description": "The change's options, as list_changes shows."}},
                     "required": ["file", "change", "options"], "additionalProperties": False},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}},
]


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
            said = in_the_store(e) if isinstance(e, OSError) else None
            note(store, name, args, "failed")
            return {"content": [{"type": "text", "text": str(said) if said else f"Tally could not do that ({type(e).__name__})."}], "isError": True}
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
            message = read_sent(line)
        except (ValueError, RecursionError):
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
    # MCP is UTF-8. Left alone, Python takes up Windows' own character set there.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    serve(Files(create_store()))


if __name__ == "__main__":
    main()
