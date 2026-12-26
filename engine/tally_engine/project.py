"""Project files: one .tally file that holds a piece of work.

A .tally file is a zip with five members and nothing else:

  tally.json     what the file is: {"format": "tally-project", "version": 1,
                 "engine": <engine version>, "saved_at": <time>}
  meta.json      the file's description, as datasets.py keeps it: its name,
                 variables with their labels and missing codes, weight,
                 sampling design, filter, split, sets and base, the
                 report's theme (#98), and the changes made to the data,
                 oldest first (#331)
  data.parquet   the data
  output.json    the results kept on it, each with what it was given and
                 the script that repeats it, in the report's order, with the
                 person's headings, notes, chart changes and what is left
                 out of the report: so it reopens as the finished report
  figures.json   the same results as a reader sees them, for a document to
                 take figures from and keep up with (figures.py, #407).
                 Written at every save and never read back by Tally: a
                 project without it opens just the same

The working copy stays in the engine's own folder (storage.py): opening a
project makes a file there, and saving writes that file out to the
project's path. The path is kept on the file (meta["project"]) so Save
needs no dialog the second time, with a fingerprint of what was saved, so
the interface can tell an unsaved change (unsaved()).

A project may come from someone else, so opening one trusts nothing in it:
the members are read with size limits, only the parts of the description
Tally knows are kept, the variables are described again from the data, and
the results must each have the shape of one. A project that was damaged
(each member carries a checksum) opens with whatever can still be read, as
long as its data can: it says what is missing, and forgets the path, so
that Save does not write over the damaged one. One that was saved
somewhere else since it was opened here is not saved over without asking. The data check's answer is not
saved but worked out again. Nor are the copies Undo goes back to, so the
changes in a project are listed when it is opened, and cannot be undone.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import zipfile

import pandas as pd

from . import __version__, figures, fresh, later
from .datasets import BASES, MOST_EARLIER, UPLOAD_LIMIT, Files, Problem, clean_name, iso, new_id, raised_at
from .readers import UNREADABLE
from .saving import whole
from .theme import kept_theme, read_theme

log = logging.getLogger(__name__)

FORMAT = "tally-project"
VERSION = 1
EXTENSION = ".tally"
MEMBERS = ("tally.json", "meta.json", "data.parquet", "output.json", figures.MEMBER)
MOST_JSON = 256 * 1024 * 1024         # meta.json or output.json, unpacked: a full Report of big charts and tables
MOST_RESULTS = 1000
MOST_SAID = 2000                      # characters of one change's description
KEPT = ("name", "variables", "weight", "design", "filter", "split", "sets", "base", "report")


def is_project(path: str) -> bool:
    return path.lower().endswith(EXTENSION)


def save(files: Files, file_id: str, path: str | None, over: bool = False, charts=None, drawings=None) -> dict:
    """Write the file out as a project, to path or to where it was last
    saved. Written beside the target first and then moved into place, so a
    failed save never leaves half a project where a whole one was.
    over: save where it was last saved even when someone else has saved
    there since, or the project has gone from there. Both are refused
    otherwise, with "over" saying which, so that the person can choose.
    charts, drawings: what the page says of each chart in the Report and its
    picture as SVG, for figures.json. Without them the project holds the
    figures and names its charts, with no pictures of them."""
    with files.changing(file_id):
        return _save(files, file_id, path, over, charts, drawings)


class Marked:
    """An open file that keeps a SHA-256 of what is written to it."""

    def __init__(self, out):
        self.out, self.sha = out, hashlib.sha256()

    def write(self, data) -> int:
        self.sha.update(data)
        return self.out.write(data)


def saved_when(path: str) -> str | None:
    """When the project at path was saved, as it says itself; None when
    there is none, or it does not say."""
    try:
        with zipfile.ZipFile(path) as z:
            said = _json(z, "tally.json").get("saved_at")
    except (Problem, AttributeError, *UNREADABLE):
        return None
    return said if isinstance(said, str) else None


def _save(files: Files, file_id: str, path: str | None, over: bool, charts=None, drawings=None) -> dict:
    meta = files.read_meta(file_id)
    target = path or (meta.get("project") or {}).get("path")
    if not target:
        raise Problem("Choose where to save the project.")
    target = os.path.abspath(os.path.expanduser(target))
    if not is_project(target):
        target += EXTENSION
    last = meta.get("project") or {}
    if not over and last.get("saved_at") and os.path.isdir(os.path.dirname(target)) and os.path.normcase(last.get("path") or "") == os.path.normcase(target):
        if not os.path.exists(target):
            raise Problem(f"{os.path.basename(target)} is no longer where it was last saved. It may have been moved, renamed or deleted, and saving it there again could leave you with two.", 409, elsewhere=True, over="gone")
        there = saved_when(target)
        if there and there not in (last["saved_at"], files.unnoted.get((file_id, os.path.normcase(target)))):
            raise Problem(f"{os.path.basename(target)} has been saved by someone else, or from another copy of Tally, since you last opened or saved it here. Saving over it would lose what they did.", 409, elsewhere=True, over="changed")
    files.check_data(meta)              # never a damaged file over a good project
    saved_at = iso()
    output = files.read_output(file_id)
    described = {k: meta.get(k) for k in KEPT if k in meta}
    # What the codes for people were made with stays here: with it, anybody could try a name and see whose code it gives.
    described["steps"] = [s | {"o": {k: v for k, v in s["o"].items() if k != "key"}} if s.get("op") == "codes_for_people" and s.get("o") else s for s in [*(meta.get("earlier") or []), *(meta.get("steps") or [])]]
    results = json.dumps(output, ensure_ascii=False).encode("utf-8")
    if len(results) > MOST_JSON:        # it would save, and then not open
        raise Problem(f"This Report is too large to save in a project ({len(results) // 2 ** 20:,} MB of results; the most is {MOST_JSON // 2 ** 20:,} MB). Remove some results with large charts or tables first.")
    head = {"format": FORMAT, "version": VERSION, "engine": __version__, "saved_at": saved_at}
    with whole(target) as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("tally.json", json.dumps(head, indent=2))
        z.writestr("meta.json", json.dumps(described, ensure_ascii=False))
        with z.open(zipfile.ZipInfo("data.parquet", date_time=_now_tuple()), "w", force_zip64=True) as out:   # stored: Parquet is compressed already
            data = Marked(out)
            files.store.copy_into(files.data_key(meta), data)
        z.writestr("output.json", results)
        z.writestr(figures.MEMBER, _figures(files, meta, output, charts, drawings, data.sha.hexdigest(), saved_at))
    meta["project"] = {"path": target, "saved_at": saved_at, "print": fingerprint(files, meta, output)}
    try:
        files.write_meta(meta)
    except OSError as e:
        files.unnoted[file_id, os.path.normcase(target)] = saved_at         # or the next save would take it for someone else's
        raise Problem("The project is saved. But Tally could not note that in its own folder, so it will still ask you to save: its disk may be full, or that folder read-only.", 507) from e
    return meta


def _figures(files: Files, meta: dict, output: list[dict], charts, drawings, data: str, saved_at: str) -> bytes:
    """figures.json. It is there for other programs, so nothing about it may
    stop a person's work being saved: when it cannot be made it says so,
    and the project is whole."""
    try:
        return figures.packed({**figures.build(meta, output, fresh.out_of_date(files, meta, output), charts, drawings, data), "saved_at": saved_at})
    except Exception as e:      # a project from anyone can hold a result of any shape
        # never the error's own words, which can hold someone's data: people send the log with a report
        log.error("The figures for documents could not be written with the project: %s at %s", type(e).__name__, raised_at(e))
        why = str(e) if isinstance(e, Problem) else "Tally could not write the figures of this project for a document."
        return figures.packed({**figures.build(meta, []), "saved_at": saved_at, "problem": why})


def _now_tuple():
    import time

    return time.localtime()[:6]


class Damaged(Problem):
    """A part of a project that is not there or cannot be read."""


def _member(z: zipfile.ZipFile, name: str, most: int) -> bytes:
    try:
        info = z.getinfo(name)
    except KeyError:
        raise Damaged(f"That project is missing a part ({name}). It may be damaged.") from None
    if info.file_size > most:
        raise Problem("That project is larger than Tally can open.")
    try:
        with z.open(info) as f:
            data = f.read(most + 1)
    except MemoryError:
        raise
    except UNREADABLE:
        raise Damaged(f"That project is damaged: a part of it ({name}) cannot be read. Look for an earlier copy of it in your backups, or in your cloud folder's version history.") from None
    if len(data) > most:
        raise Problem("That project is larger than Tally can open.")
    return data


def _json(z: zipfile.ZipFile, name: str):
    try:
        return json.loads(_member(z, name, MOST_JSON))
    except (ValueError, RecursionError):
        raise Damaged(f"That project's {name} cannot be read. It may be damaged.") from None


def read_steps(given) -> list[dict]:
    """The changes listed in a project, with only what Tally shows of each kept."""
    steps = []
    for s in given if isinstance(given, list) else []:
        if isinstance(s, dict) and isinstance(s.get("say"), str) and s["say"].strip():
            at = s.get("at")
            steps.append({"id": new_id()[:12], "op": str(s.get("op") or "change")[:40], "say": s["say"][:MOST_SAID], "at": at if isinstance(at, str) and len(at) <= 40 else "",
                          **({"by": "assistant"} if s.get("by") == "assistant" else {}), **({"o": s["o"]} if isinstance(s.get("o"), dict) and len(json.dumps(s["o"])) <= later.KEPT else {})})
    return steps[-MOST_EARLIER:]


def _code(v) -> bool:
    return isinstance(v, (str, int, float)) and not isinstance(v, bool)


def read_variable(given: dict) -> dict:
    """What a project says of a variable, with anything that is not of the
    kind it should be left out: datasets.build_variables fills those in."""
    out = dict(given)
    values = given.get("values")
    out["values"] = {k: str(v) for k, v in values.items() if _code(v)} if isinstance(values, dict) else {}
    out["missing"] = [c for c in given["missing"] if _code(c)] if isinstance(given.get("missing"), list) else []
    ends = given.get("missing_range")
    whole_range = isinstance(ends, list) and len(ends) == 2 and all(e is None or _code(e) and not isinstance(e, str) for e in ends)
    out["missing_range"] = ends if whole_range else None
    if not isinstance(given.get("label"), str):
        out["label"] = ""
    return out


def read_result(given) -> bool:
    """Whether this is an item of a Report as Tally writes them."""
    if not isinstance(given, dict) or not isinstance(given.get("id"), str):
        return False
    if given.get("kind") in ("heading", "note"):
        return isinstance(given.get("text"), str)
    blocks = given.get("blocks")
    return isinstance(given.get("title"), str) and isinstance(given.get("at", ""), str) and isinstance(blocks, list) and all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in blocks)


def open_project(files: Files, path: str) -> dict:
    """A project read into a new file of Tally's."""
    lost = []                           # what could not be read, in words
    try:
        z = zipfile.ZipFile(path)
    except UNREADABLE:
        raise Problem("That is not a Tally project, or it is damaged.") from None
    with z:
        head = _json(z, "tally.json")
        if not isinstance(head, dict) or head.get("format") != FORMAT:
            raise Problem("That is not a Tally project.")
        if not isinstance(head.get("version"), int) or head["version"] > VERSION:
            raise Problem("That project was saved by a newer Tally. Update Tally to open it.")
        raw = _member(z, "data.parquet", UPLOAD_LIMIT)
        try:
            given = _json(z, "meta.json")
            if not isinstance(given, dict) or not isinstance(given.get("variables"), list):
                raise Damaged("not a description")
        except Damaged:
            given = {"variables": []}
            lost.append("its labels, missing codes, weight and filter")
        try:
            output = _json(z, "output.json")
            if not isinstance(output, list):
                raise Damaged("not a Report")
        except Damaged:
            output = []
            lost.append("its Report")
    sound = [r for r in output if read_result(r)]
    if len(sound) < len(output):
        lost.append("part of its Report")
        output = sound
    try:
        df = pd.read_parquet(io.BytesIO(raw))
    except Exception:
        raise Problem("That project's data cannot be read. It may be damaged.") from None
    known = {v["name"]: read_variable(v) for v in given["variables"] if isinstance(v, dict) and isinstance(v.get("name"), str)}
    extra = {}
    if isinstance(given.get("weight"), str):
        extra["weight"] = given["weight"]
    if isinstance(given.get("design"), dict):
        extra["design"] = {k: given["design"].get(k) for k in ("kind", "strata", "cluster") if isinstance(given["design"].get(k), (str, type(None)))}
    if isinstance(given.get("filter"), dict) and isinstance(given["filter"].get("expr"), str):
        extra["filter"] = {"expr": given["filter"]["expr"]}
    if isinstance(given.get("split"), list):
        extra["split"] = [s for s in given["split"] if isinstance(s, str)]
    if isinstance(given.get("sets"), list):
        extra["sets"] = [s for s in given["sets"] if isinstance(s, dict) and isinstance(s.get("name"), str) and isinstance(s.get("vars"), list) and all(isinstance(v, str) for v in s["vars"])]
    if given.get("base") in BASES:
        extra["base"] = given["base"]
    if steps := read_steps(given.get("steps")):
        extra["earlier"] = steps
    report = given.get("report")
    if isinstance(report, dict) and report.get("theme") is not None:
        try:                                        # checked as if sent: a project may come from anyone
            extra["report"] = {"theme": kept_theme(read_theme(report["theme"]))}
        except Problem:
            pass                                    # a theme that fails the checks is left behind; the report keeps Fairfold
    name = clean_name(given.get("name")) or clean_name(os.path.splitext(os.path.basename(path))[0]) or "Untitled"
    source = {"kind": "project", "file_name": os.path.basename(path)}
    if lost:
        source["notes"] = [f"That project was damaged, so {' and '.join(lost)} could not be read. Everything else is here. Save it under a new name to keep it."]
    meta = files.create(name, df, known, source, **extra)
    if output:
        files.write_output(meta["id"], output[-MOST_RESULTS:])
    if not lost:
        meta["project"] = {"path": os.path.abspath(path), "saved_at": head.get("saved_at") if isinstance(head.get("saved_at"), str) else None,
                           "print": fingerprint(files, meta)}
        files.write_meta(meta)
    return meta


def fingerprint(files: Files, meta: dict, output: list[dict] | None = None) -> str:
    """What a project would hold if saved now, in a few characters: the
    data's tag (new at every change to the data), the description and the
    results kept, in their order and as last run (#399), with the person's headings and notes,
    their changes to charts, what is left out of the report, and the
    report's theme (#98). output: the results, when they are already read."""
    kept = [[r.get("id"), r.get("text"), r.get("note"), r.get("chart_edits"), r.get("left_out"), *([r["again"]] if r.get("again") else [])] for r in (files.read_output(meta["id"]) if output is None else output)]
    described = {k: meta.get(k) for k in KEPT}
    described["report"] = (meta.get("report") or {}).get("theme")       # Fairfold chosen, or never changed from: the same report
    seen = json.dumps([meta.get("tag"), described, kept], sort_keys=True, default=str)
    return hashlib.sha256(seen.encode("utf-8")).hexdigest()[:16]


def unsaved(files: Files, meta: dict) -> bool | None:
    """True when the file has changed since it was last saved as a
    project; None when it has never been saved as one."""
    project = meta.get("project")
    if not isinstance(project, dict):
        return None
    return project.get("print") != fingerprint(files, meta)
