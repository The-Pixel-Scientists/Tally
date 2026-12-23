"""Project files: one .tally file that holds a piece of work.

A .tally file is a zip with four members and nothing else:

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

The working copy stays in the engine's own folder (storage.py): opening a
project makes a file there, and saving writes that file out to the
project's path. The path is kept on the file (meta["project"]) so Save
needs no dialog the second time, with a fingerprint of what was saved, so
the interface can tell an unsaved change (unsaved()).

A project may come from someone else, so opening one trusts nothing in it:
the members are read with size limits, only the parts of the description
Tally knows are kept, the variables are described again from the data, and
the results must be a list of objects. The data check's answer is not
saved but worked out again. Nor are the copies Undo goes back to, so the
changes in a project are listed when it is opened, and cannot be undone.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import zipfile

import pandas as pd

from . import __version__
from .datasets import BASES, MOST_EARLIER, UPLOAD_LIMIT, Files, Problem, clean_name, iso, new_id
from .storage import give_mode
from .theme import kept_theme, read_theme

FORMAT = "tally-project"
VERSION = 1
EXTENSION = ".tally"
MEMBERS = ("tally.json", "meta.json", "data.parquet", "output.json")
MOST_JSON = 256 * 1024 * 1024         # meta.json or output.json, unpacked: a full Report of big charts and tables
MOST_RESULTS = 1000
MOST_SAID = 2000                      # characters of one change's description
KEPT = ("name", "variables", "weight", "design", "filter", "split", "sets", "base", "report")


def is_project(path: str) -> bool:
    return path.lower().endswith(EXTENSION)


def save(files: Files, file_id: str, path: str | None) -> dict:
    """Write the file out as a project, to path or to where it was last
    saved. Written beside the target first and then moved into place, so a
    failed save never leaves half a project where a whole one was."""
    with files.changing(file_id):
        return _save(files, file_id, path)


def _save(files: Files, file_id: str, path: str | None) -> dict:
    meta = files.read_meta(file_id)
    target = path or (meta.get("project") or {}).get("path")
    if not target:
        raise Problem("Choose where to save the project.")
    target = os.path.abspath(os.path.expanduser(target))
    if not is_project(target):
        target += EXTENSION
    folder = os.path.dirname(target)
    if not os.path.isdir(folder):
        raise Problem("That folder is not there. Choose another.", 404)
    p = files.paths(file_id)
    if files.store.size(files.data_key(meta)) is None:
        raise Problem("That file's data is not here.", 404)
    saved_at = iso()
    output = files.read_output(file_id)
    described = {k: meta.get(k) for k in KEPT if k in meta}
    described["steps"] = [*(meta.get("earlier") or []), *(meta.get("steps") or [])]
    results = json.dumps(output, ensure_ascii=False).encode("utf-8")
    if len(results) > MOST_JSON:        # it would save, and then not open
        raise Problem(f"This Report is too large to save in a project ({len(results) // 2 ** 20:,} MB of results; the most is {MOST_JSON // 2 ** 20:,} MB). Remove some results with large charts or tables first.")
    head = {"format": FORMAT, "version": VERSION, "engine": __version__, "saved_at": saved_at}
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tally-", suffix=".part")
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("tally.json", json.dumps(head, indent=2))
            z.writestr("meta.json", json.dumps(described, ensure_ascii=False))
            with z.open(zipfile.ZipInfo("data.parquet", date_time=_now_tuple()), "w", force_zip64=True) as out:   # stored: Parquet is compressed already
                files.store.copy_into(files.data_key(meta), out)
            z.writestr("output.json", results)
        give_mode(tmp, target)
        os.replace(tmp, target)
    except PermissionError:
        raise Problem("Tally may not write there. Choose another folder, or close the project in any other program.", 403) from None
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    meta["project"] = {"path": target, "saved_at": saved_at, "print": fingerprint(files, meta, output)}
    files.write_meta(meta)
    return meta


def _now_tuple():
    import time

    return time.localtime()[:6]


def _member(z: zipfile.ZipFile, name: str, most: int) -> bytes:
    try:
        info = z.getinfo(name)
    except KeyError:
        raise Problem(f"That project is missing a part ({name}). It may be damaged.") from None
    if info.file_size > most:
        raise Problem("That project is larger than Tally can open.")
    with z.open(info) as f:
        data = f.read(most + 1)
    if len(data) > most:
        raise Problem("That project is larger than Tally can open.")
    return data


def _json(z: zipfile.ZipFile, name: str):
    try:
        return json.loads(_member(z, name, MOST_JSON))
    except (ValueError, UnicodeDecodeError):
        raise Problem(f"That project's {name} cannot be read. It may be damaged.") from None


def read_steps(given) -> list[dict]:
    """The changes listed in a project, with only what Tally shows of each kept."""
    steps = []
    for s in given if isinstance(given, list) else []:
        if isinstance(s, dict) and isinstance(s.get("say"), str) and s["say"].strip():
            at = s.get("at")
            steps.append({"id": new_id()[:12], "op": str(s.get("op") or "change")[:40], "say": s["say"][:MOST_SAID], "at": at if isinstance(at, str) and len(at) <= 40 else "",
                          **({"by": "assistant"} if s.get("by") == "assistant" else {})})
    return steps[-MOST_EARLIER:]


def open_project(files: Files, path: str) -> dict:
    """A project read into a new file of Tally's."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise Problem("That is not a Tally project, or it is damaged.") from None
    with z:
        head = _json(z, "tally.json")
        if not isinstance(head, dict) or head.get("format") != FORMAT:
            raise Problem("That is not a Tally project.")
        if not isinstance(head.get("version"), int) or head["version"] > VERSION:
            raise Problem("That project was saved by a newer Tally. Update Tally to open it.")
        given = _json(z, "meta.json")
        output = _json(z, "output.json")
        raw = _member(z, "data.parquet", UPLOAD_LIMIT)
    if not isinstance(given, dict) or not isinstance(given.get("variables"), list):
        raise Problem("That project's description cannot be read. It may be damaged.")
    if not isinstance(output, list) or not all(isinstance(r, dict) for r in output):
        raise Problem("That project's results cannot be read. It may be damaged.")
    try:
        df = pd.read_parquet(io.BytesIO(raw))
    except Exception:
        raise Problem("That project's data cannot be read. It may be damaged.") from None
    known = {v["name"]: v for v in given["variables"] if isinstance(v, dict) and isinstance(v.get("name"), str)}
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
        extra["sets"] = [s for s in given["sets"] if isinstance(s, dict) and isinstance(s.get("vars"), list)]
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
    meta = files.create(name, df, known, {"kind": "project", "file_name": os.path.basename(path)}, **extra)
    if output:
        files.write_output(meta["id"], output[-MOST_RESULTS:])
    meta["project"] = {"path": os.path.abspath(path), "saved_at": head.get("saved_at") if isinstance(head.get("saved_at"), str) else None,
                       "print": fingerprint(files, meta)}
    files.write_meta(meta)
    return meta


def fingerprint(files: Files, meta: dict, output: list[dict] | None = None) -> str:
    """What a project would hold if saved now, in a few characters: the
    data's tag (new at every change to the data), the description and the
    results kept, in their order, with the person's headings and notes,
    their changes to charts, what is left out of the report, and the
    report's theme (#98). output: the results, when they are already read."""
    kept = [[r.get("id"), r.get("text"), r.get("note"), r.get("chart_edits"), r.get("left_out")] for r in (files.read_output(meta["id"]) if output is None else output)]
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
