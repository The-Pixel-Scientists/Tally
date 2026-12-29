"""The engine's HTTP API.

Tally's interface is the only caller. The desktop shell starts the engine
(python -m tally_engine, __main__.py) on an address on this machine, picks
the port and hands both sides a one-time token. With a token set, every
request must carry it ("Authorization: Bearer <token>") and be addressed to
127.0.0.1 or localhost on that port; anything else is refused before it
reaches a route (guard below). The person's files are their own folder
(storage.py), so no route asks whose they are.

    GET    /health                           {"status": "ok", "addons": {...}, ...}: the shell polls it until the engine is up
    GET    /assistant                        whether an assistant may connect over MCP, and the command to connect it
    PUT    /assistant                        switch it on or off, {"enabled": true}, and allow changes to data, {"changes": true}
    GET    /assistant/activity               what a connected assistant has asked for
    GET    /catalogue                        the analyses, their dialogs, the goals
    GET    /plugins                          the plugins installed, and whether they are allowed here (plugins.py)
    POST   /plugins/look                     what a plugin's file holds, before it is kept ({path} or {data: base64})
    POST   /plugins                          keep it, naming the sha256 that look gave
    DELETE /plugins/<id>
    GET    /plugins/room                     the sealed room's page: the one address that needs no token, as a frame cannot send one
    GET    /plugins/room/<part>              a file of the room's Python
    GET    /files                            the person's files
    POST   /files/open                       read a file on this computer, by its path, into a file of Tally's; a Fairfold
                                             snapshot answers 409 with its tables until one is named ({path, table, history})
    POST   /files/paste                      a table pasted from the clipboard into a new file
    POST   /files/new                        an empty file, to type or paste into
    POST   /uploads                          start an upload (for a file the interface holds, not a path)
    PUT    /uploads/<id>/chunk               one piece of it
    POST   /uploads/<id>/finish              read the upload into a file
    GET    /files/<id>                       its description
    PATCH  /files/<id>                       rename
    PUT    /files/<id>/report                the report's theme, kept on the file and in its project ({theme}, null for Fairfold)
    DELETE /files/<id>
    POST   /files/<id>/save                  save it as a project (.tally): to a path, or where it was last saved
    POST   /files/<id>/duplicate
    GET    /files/<id>/rows                  a window of the data
    POST   /files/<id>/find                  the next cell that holds something: { text, from: {row, column}, go }
    GET    /files/<id>/check                 the data check: what is worth a look before analysing
    GET    /files/<id>/download              as CSV, Excel, SPSS or Parquet
    POST   /files/<id>/download              the same, written to a path on this computer ({format, labels, path})
    POST   /files/<id>/transform             Compute, Recode, Select cases ...
    POST   /files/<id>/syntax                what SPSS syntax would do, line by line; the change "syntax" does it
    POST   /files/<id>/answers               the different answers to a text question, to sort by hand; the change "sort_answers" keeps the sorting
    GET    /files/<id>/later                 the open file this one is the same as, downloaded again later (later.py); the change "later" brings in what is new
    POST   /files/<id>/line-up               how another file's cases or variables would line up with these; the change "merge" adds them
    POST   /files/<id>/undo                  take back the last change, or {"to": a step's id} and all after it
    POST   /files/<id>/redo                  do again the change undone last, or {"times": n} of them
    POST   /files/<id>/choosing              a variable's answers, or how many cases a condition leaves, for Select cases
    POST   /files/<id>/suggest               which analysis fits these variables
    POST   /files/<id>/cautions              what to know before testing them together
    POST   /files/<id>/check-spec            the same for one analysis in Expert ({procedure, slots} -> {warnings})
    POST   /files/<id>/run                   run an analysis; kept in the output
    POST   /files/<id>/plugin/prepare        check a plugin's analysis and give what the sealed room needs to run it
    POST   /files/<id>/plugin/finish         the room's answer, checked and kept in the output
    POST   /run                              an analysis that needs no file
    GET    /files/<id>/output                the results run on the file
    POST   /files/<id>/output                a heading or a note of the person's own among the results
    PATCH  /files/<id>/output                put the output in a new order
    PATCH  /files/<id>/output/<item>         retype a heading or note, or set the note under a result
    DELETE /files/<id>/output[/<result>]
    POST   /files/<id>/output/replay         run another file's analyses on this one
    POST   /files/<id>/codebook              every variable with its labels, missing codes and counts
    POST   /files/<id>/groups                the groups of a variable, to make a report for each
    POST   /files/<id>/output/group          the report run again on one group's cases, held for its download
    POST   /files/<id>/output/export         as Word, Excel, slides, a web page, LaTeX source (a zip, #106), the figures for a document (figures.py, #407), or a Python script that runs it again (alone, or zipped with the engine); with "path", written there
"""

from __future__ import annotations

import json
import base64
import binascii
import hashlib
import logging
import os
import re
import secrets
import tempfile
import time
import sys
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from . import addons, assistant, bygroup, cells, chooser, chosen, codebook, export as exporting, figures, find, fresh, later, memory, notes, opentext, parted, plugins, project, quality, readers, replay, room, saving, syntax, transforms, waves, zipped
from .datasets import (FILE_TYPES, KEPT_DAYS, OPENS, UNDO_LEVELS, UPLOAD_LIMIT, Files, Problem, adopt_frame, base_of_file, clean_name, iso, json_value, raised_at,
                       read_in_pieces, read_sent, read_upload, summary)
from .expressions import FUNCTION_HELP, FormulaError
from .preview import Previews
from .procedures import FAMILIES, load_all, run as run_procedure
from . import __version__
from .storage import create_store
from .sheets import TOGETHER
from .theme import kept_theme, read_theme

UPLOAD_RE = re.compile(r"^[0-9a-f]{24}$")
OUTPUT_LIMIT = project.MOST_RESULTS     # a Report holds as many as a project does, so opening one never costs a result
REMOVED_KEPT = 20       # results taken out that can still be put back
ROOM = "/plugins/room"
OWN_ITEMS = {"heading": 200, "note": 5000}       # what a person may add among the results, and its most characters


def attachment(data: bytes, content_type: str, file_name: str) -> StreamingResponse:
    """A file to download, sent in pieces, so a large data file is never
    held twice in memory on its way out."""
    step = 1024 * 1024
    pieces = (data[i: i + step] for i in range(0, len(data), step))
    return StreamingResponse(pieces, media_type=content_type, headers={"Content-Disposition": f'attachment; filename="{file_name}"', "Cache-Control": "no-store", "X-File-Bytes": str(len(data))})


def attachment_file(path: str, content_type: str, file_name: str) -> StreamingResponse:
    """A file on disk to download, sent in pieces and deleted once sent (or
    once the download is abandoned)."""
    size = os.path.getsize(path)

    def pieces():
        try:
            with open(path, "rb") as f:
                while chunk := f.read(1024 * 1024):
                    yield chunk
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
    return StreamingResponse(pieces(), media_type=content_type, headers={"Content-Disposition": f'attachment; filename="{file_name}"', "Cache-Control": "no-store", "X-File-Bytes": str(size)})


def write_to(path, ext: str, fill, keep_out: str | None = None) -> str:
    """Write a download straight to a place on this computer that the
    desktop app's save dialog chose, so a large file never passes back
    through the app. Written beside the target first and moved into place
    whole. fill(f) writes to an open binary file. Gives where it went."""
    if not isinstance(path, str) or not os.path.isabs(os.path.expanduser(path)):
        raise Problem("Give the whole path of the place to save to.")
    target = os.path.abspath(os.path.expanduser(path))
    if not target.lower().endswith("." + ext):
        target += "." + ext
    if keep_out:
        try:
            inside = os.path.commonpath([os.path.realpath(target), os.path.realpath(keep_out)]) == os.path.realpath(keep_out)
        except ValueError:          # another drive, on Windows
            inside = False
        if inside:
            raise Problem("Tally keeps its own files there. Choose another folder.")
    with saving.whole(target) as f:
        fill(f)
    return target


# The interface's own addresses: the Tauri web view on each system, and Vite's
# development server.
ORIGINS = ["tauri://localhost", "http://tauri.localhost", "https://tauri.localhost", "http://localhost:5173"]


class Guard:
    """Lets a request through only with the launch's token, addressed to this
    machine on the engine's own port. The Host check stops a web page in the
    person's browser from reaching the engine by pointing a name of its own
    at 127.0.0.1 (DNS rebinding); the token stops everything else. CORS sits
    outside this, so a browser's preflight (which carries no token) is
    answered there, and only for the interface's own origins."""

    def __init__(self, app, token: str, port: int | None):
        self.app = app
        self.token = f"Bearer {token}".encode("latin-1")
        self.hosts = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()} if port else None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        if self.hosts is not None and headers.get(b"host", b"").lower() not in self.hosts:
            return await JSONResponse({"error": "Misdirected request."}, status_code=421)(scope, receive, send)
        # A frame's address cannot carry the token. The room's page is the same for everyone and holds nothing of anyone's.
        if scope["method"] == "GET" and scope["path"] == ROOM:
            return await self.app(scope, receive, send)
        if not secrets.compare_digest(headers.get(b"authorization", b""), self.token):
            return await JSONResponse({"error": "Not allowed."}, status_code=401)(scope, receive, send)
        return await self.app(scope, receive, send)


def carry_chart_edits(before: dict, after: dict) -> None:
    """A person's changes to a result's charts, moved to the same charts
    of a new run of it (#88). A chart is the same one when it is of the
    same kind with the same title, else the same kind in the same place
    among charts of that kind, and on a split file of the same group.
    Changes with no such chart are not dropped quietly: a notice under
    the result names them."""
    edits = before.get("chart_edits")
    if not isinstance(edits, dict) or not edits:
        return
    def charts(result):
        return [(i, b["chart"], group) for i, (b, group) in enumerate(zip(result.get("blocks") or [], notes.split_groups(result))) if b.get("type") == "chart" and isinstance(b.get("chart"), dict)]
    old, new = charts(before), charts(after)
    taken: set[int] = set()
    kept, lost = {}, []
    for i, chart, group in old:
        if str(i) not in edits:
            continue
        kind, title = chart.get("kind"), chart.get("title")
        same = [j for j, c, g in new if j not in taken and g == group and c.get("kind") == kind and c.get("title") == title]
        if not same:
            rank = [k for k, c, g in old if g == group and c.get("kind") == kind].index(i)
            of_kind = [j for j, c, g in new if g == group and c.get("kind") == kind]
            same = [of_kind[rank]] if rank < len(of_kind) and of_kind[rank] not in taken else []
        if same:
            taken.add(same[0])
            kept[str(same[0])] = edits[str(i)]
        else:
            lost.append(title or "a chart")
    if kept:
        after["chart_edits"] = kept
    if lost:
        names = ", ".join(f"“{t}”" for t in lost)
        after.setdefault("blocks", []).append({"type": "notice", "level": "info",
            "text": f"Your changes to {names} were not kept: this run has no such chart."})


def create_app(store=None, *, token: str | None = None, port: int | None = None) -> FastAPI:
    """token and port: the launch's, from __main__.py. Without a token (the
    tests, and a run by hand for development) nothing is guarded, so never
    serve an unguarded app on an address another machine can reach."""
    app = FastAPI(title="Tally engine", docs_url=None, redoc_url=None, openapi_url=None)
    store = store or create_store()
    store.delete_prefix("staging")      # uploads a closed or crashed run left half done
    store.clear_parts()
    the_files = Files(store)
    the_files.forget_old()
    the_plugins = plugins.Plugins(store)
    previews = Previews()
    for_groups = bygroup.Held()
    if token:
        app.add_middleware(Guard, token=token, port=port)

    def files_for(_request: Request) -> Files:
        return the_files

    @app.exception_handler(Problem)
    async def problem(_request, e: Problem):
        return JSONResponse({"error": str(e), **e.extra}, status_code=e.status)

    @app.exception_handler(OSError)
    async def disk(_request, e: OSError):
        """A full disk, or one that may not be written to (saving.py)."""
        said = saving.in_the_store(e)
        if said is None:
            raise e
        return await problem(_request, said)

    @app.middleware("http")
    async def crash(request: Request, call_next):
        """An error nobody planned for. It is caught here, inside the
        server's own handler, because that one writes the error out in full,
        and an error's own words can quote a value or a variable name from
        someone's data. The log gets one line: the kind of error and where
        in this code it was raised."""
        try:
            return await call_next(request)
        except Exception as e:
            print(json.dumps({"severity": "ERROR", "message": f"[tally-engine] {type(e).__name__} on {request.method} {request.url.path} at {raised_at(e)}"}), flush=True)
            return JSONResponse({"error": "Something went wrong working that out. Try again; if it happens again, report it on the Tally issue tracker, saying what you were doing (never attach your data)."}, status_code=500)

    HEAVY = re.compile(r"^/(uploads/[^/]+/finish|files/open|files/paste|files/[^/]+(/(transform|later|line-up|answers|undo|redo|check|download|codebook|run|save|duplicate|output/replay|output/group|plugin/prepare))?)$")

    @app.middleware("http")
    async def tidy(request: Request, call_next):
        """After a step that may have used a lot of memory, hand back what
        it no longer needs (memory.give_back), on a thread of its own once
        the answer has gone, so nobody waits for it."""
        response = await call_next(request)
        if HEAVY.match(request.url.path) and request.method != "OPTIONS":
            import asyncio

            asyncio.get_running_loop().run_in_executor(None, memory.give_back)
        return response

    # Added last, so that it is outside all of the above: a window may read only an answer that says it may,
    # and without this on an answer from crash() the app takes the engine to have stopped (#520)
    app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["*"], allow_headers=["Authorization", "Content-Type", "Content-Range"],
                       expose_headers=["Content-Disposition", "X-File-Bytes", "X-Notes", "Range"])

    async def body(request: Request) -> dict:
        """What the request sent. A route that waits for it (async def) runs
        on the one event loop, and while it works nobody else is answered. So
        such a route hands whatever takes time (reading or writing a data
        file, an analysis, an export) to a thread with run_in_threadpool, as
        a plain def route is given one without asking."""
        try:
            data = read_sent(await request.body())
        except Exception:
            raise Problem("That request could not be read.")
        if not isinstance(data, dict):
            raise Problem("That request could not be read.")
        return data

    # ------------------------------------------------------------ what there is
    @app.get("/health")
    def health():
        return {"status": "ok", "version": __version__, "storage": store.kind, "addons": addons.installed()}

    @app.get("/assistant")
    def assistant_settings():
        """The assistant connection (assistant.py): whether it is on, and
        what to paste into an assistant's app to connect it."""
        command, args = sys.executable, ["-I", "-m", "tally_engine.assistant"]
        env = {"TALLY_DATA_DIR": str(store.dir)} if getattr(store, "dir", None) else {}
        return {**assistant.settings(store), "command": command, "args": args, "env": env,
                "config": {"mcpServers": {"tally": {"command": command, "args": args, "env": env}}}}

    @app.put("/assistant")
    async def assistant_switch(request: Request):
        """Switch the assistant connection on or off, {"enabled": true},
        and whether it may change data, {"changes": true}: either or both."""
        data = await body(request)
        given = {k: data[k] for k in ("enabled", "changes") if k in data}
        if not given or not all(isinstance(v, bool) for v in given.values()):
            raise Problem("Say whether the assistant connection is on (enabled) or may change data (changes): true or false.")
        return {**assistant.set_settings(store, **given)}

    @app.get("/assistant/activity")
    def assistant_activity():
        """What a connected assistant has asked Tally for, newest last."""
        return {"activity": assistant.activity(store)}

    @app.get("/catalogue")
    def catalogue():
        procs = load_all()
        return {
            "families": [{"id": a, "label": b} for a, b in FAMILIES],
            "procedures": [p.to_dict() for p in procs.values()],
            "goals": chooser.goals(),
            "functions": [{"name": a, "example": b, "about": c} for a, b, c in FUNCTION_HELP],
            "limits": {"upload_bytes": UPLOAD_LIMIT, "memory_bytes": memory.total(), "file_types": sorted(FILE_TYPES)},
        }

    # ------------------------------------------------------------ plugins: their code never runs here (plugins.py)
    @app.get("/plugins")
    def list_plugins():
        return the_plugins.to_dict()

    @app.post("/plugins/look")
    async def look_at_plugin(request: Request):
        data = await body(request)
        return await run_in_threadpool(lambda: the_plugins.look(plugins.file_given(data)))

    @app.post("/plugins")
    async def install_plugin(request: Request):
        data = await body(request)
        return await run_in_threadpool(lambda: the_plugins.install(plugins.file_given(data), str(data.get("sha256") or "")))

    @app.get(ROOM)
    def plugin_room():
        html, headers = room.page()
        return Response(html, media_type="text/html; charset=utf-8", headers=headers)

    @app.get("/plugins/room/{name}")
    def plugin_room_part(name: str):
        where = room.folder()
        path = where and room.part(name, where)
        if not path:
            raise Problem("The plugin download does not have that part. Download it again under Preferences.", 404)
        return FileResponse(path, media_type="application/octet-stream")

    @app.delete("/plugins/{plugin_id}")
    def remove_plugin(plugin_id: str):
        return the_plugins.remove(plugin_id)

    @app.get("/files")
    def list_files(request: Request):
        return {"files": files_for(request).list()}

    # ------------------------------------------------------------ uploads
    def check_upload(data: dict) -> tuple[str, int]:
        name = clean_name(str(data.get("fileName") or "").replace("\\", "/").rsplit("/", 1)[-1], 200)
        size = data.get("size")
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if not name:
            raise Problem("Choose a file.")
        if ext not in FILE_TYPES:
            raise Problem(readers.not_opened(ext) or OPENS)
        if not isinstance(size, int) or size < 1:
            raise Problem("That file is empty. Choose another file.")
        if size > UPLOAD_LIMIT:
            raise Problem(f"That file is {memory.gb(size)}. On this computer Tally opens files of up to "
                          f"{memory.gb(UPLOAD_LIMIT)}, an eighth of its memory, because the work on a file "
                          f"takes several times its size. Open a smaller part of it (fewer columns or rows).")
        return name, size

    def warn_if_too_big(name: str, size: int, data: dict) -> None:
        """Before a file is read: one that may not fit in the memory free
        now is not opened until the person says to open it anyway, so they
        hear it before Tally runs out, not after."""
        if data.get("anyway") is True:
            return
        warning = memory.too_big(size, name.rsplit(".", 1)[-1])
        if warning:
            raise Problem(warning.pop("message"), 409, too_big=warning)

    @app.post("/uploads")
    async def start_upload(request: Request):
        files = files_for(request)
        data = await body(request)
        name, size = check_upload(data)
        warn_if_too_big(name, size, data)
        upload = secrets.token_hex(12)
        store.write(f"staging/{upload}/started", b"")
        return {"id": upload, "url": f"uploads/{upload}/chunk", "direct": False, "size": size}

    def own_upload(files: Files, upload: str) -> bool:
        return bool(UPLOAD_RE.match(upload)) and store.size(f"staging/{upload}/started") is not None

    @app.put("/uploads/{upload}/chunk")
    async def upload_chunk(upload: str, request: Request):
        files = files_for(request)
        if not own_upload(files, upload):
            raise Problem("Not found", 404)
        m = re.match(r"^bytes (?:(\d+)-(\d+)|\*)/(\d+)$", request.headers.get("content-range") or "")
        total = int(m.group(3)) if m else -1
        if not m or not 1 <= total <= UPLOAD_LIMIT:
            raise Problem("Bad Content-Range.")
        key = f"staging/{upload}/file"
        size = store.size(key) or 0
        if m.group(1) is not None:
            start, end = int(m.group(1)), int(m.group(2))
            data = await request.body()
            if end < start or end >= total or len(data) != end - start + 1:
                raise Problem("Bad Content-Range.")
            size = store.write_at(key, data, start)
        if size >= total:
            return {"ok": True, "size": size}
        headers = {"Range": f"bytes=0-{size - 1}"} if size > 0 else {}
        return Response(status_code=308, headers=headers)

    @app.post("/uploads/{upload}/finish")
    async def finish_upload(upload: str, request: Request):
        files = files_for(request)
        data = await body(request)

        def work():
            if not own_upload(files, upload):
                raise Problem("This upload has expired. Please start it again.")
            name, size = check_upload(data)
            key = f"staging/{upload}/file"
            have = store.size(key)
            if have is None:
                raise Problem("The file did not arrive. Please try the upload again.")
            if have != size:
                store.delete_prefix(f"staging/{upload}")
                raise Problem("Only part of the file arrived. Please try the upload again.")
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "upload." + name.rsplit(".", 1)[-1].lower())
                store.download_to(key, path)
                try:
                    return {"file": summary(take_in(files, path, name, data))}
                finally:
                    store.delete_prefix(f"staging/{upload}")
        return await run_in_threadpool(work)

    TYPELESS = ("CSV", "tab-separated text", "text", "Excel", "OpenDocument spreadsheet", "JSON", "JSON Lines", "SQLite database")     # dates are found in these

    def table_asked(data: dict) -> tuple[str | None, bool]:
        """The table of a Fairfold snapshot to open, and whether with every
        version of its rows: {"table": "fct_commitment", "history": true}."""
        table = data.get("table")
        return (table if isinstance(table, str) and table else None), data.get("history") is True

    def take_out(files: Files, path: str, zip_name: str, data: dict) -> dict:
        """The data file in a .zip read into a new file. Of several the
        person chooses, and then of the sheets in the one they chose: that
        choice is "survey.xlsx/Sheet 2"."""
        try:
            held = readers.packed(path, FILE_TYPES.keys() - {"zip"})
            pick, _ = table_asked(data)
            name = next(iter(held)) if len(held) == 1 else next((n for n in held if pick and (pick == n or pick.startswith(f"{n}/"))), None)
            if name is None:
                same = zipped.alike(path, held)
                if same and pick == TOGETHER:                                  # every month's export, one under another
                    df, known, details = zipped.together(path, held, same)
                    return files.adopt(clean_name(data.get("name") or re.sub(r"\.zip$", "", zip_name, flags=re.I)) or "Untitled", df, known,
                                       {"kind": "upload", "file_name": zip_name, **details}, dates=True)
                raise Problem("Choose what to open: that file holds more than one.", 409, choose_table={"kind": "file", "tables": [
                    *([zipped.offered(same, len(same) == len(held))] if same else []), *(
                    {"name": n, "group": "", "label": n, "about": FILE_TYPES[n.rpartition(".")[2].lower()], "rows": None, "current": None, "history": False} for n in held)]})
            inside = f"{name}/" if len(held) > 1 else ""
            name_in, size = check_upload({"fileName": name, "size": held[name].file_size})
            warn_if_too_big(name_in, size, data)
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
                to = os.path.join(place, "file." + name.rpartition(".")[2].lower())
                readers.unpack(path, held[name], to)
                try:
                    meta = take_in(files, to, name_in, {**data, "table": (pick or "")[len(inside):] or None})
                except Problem as e:
                    if inside and (choice := e.extra.get("choose_table")):
                        choice["tables"] = [{**t, "name": inside + t["name"]} for t in choice["tables"]]
                    raise
        except readers.ReadError as e:
            raise Problem(str(e))
        if inside:
            meta["source"]["table"] = inside + (meta["source"].get("table") or "") if meta["source"].get("table") else name
            files.write_meta(meta)
        return meta

    def take_in(files: Files, path: str, name: str, data: dict) -> dict:
        """A data file read into a new file of Tally's: from an upload, or
        straight from the person's disk."""
        title = clean_name(data.get("name") or re.sub(r"\.[A-Za-z0-9]+$", "", name)) or "Untitled"
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext == "zip":
            return take_out(files, path, name, data)
        # A file whose reading would take more than half the memory free is
        # read a batch of columns at a time (a pass over the file for each),
        # with the same result; any other is read whole, which is quicker.
        if memory.needed(os.path.getsize(path), ext) > (memory.available() or 0) / 2:
            pieces = read_in_pieces(path, name)
            if pieces is not None:
                dates = pieces.details["format"] in TYPELESS
                return files.adopt(title, pieces, pieces.known, {"kind": "upload", "file_name": name, **pieces.details}, dates=dates)
        df, known, details = read_upload(path, name, data.get("sheet"), *table_asked(data))
        if not len(df):
            raise Problem("That file has column names but no rows of data.")
        if details.get("table") == TOGETHER:                                   # every month of a workbook is the workbook
            pass
        elif details.get("table") and not data.get("name") and not details.get("table_label"):       # one sheet of many: Survey 2026 (Leeds)
            title = clean_name(f"{title} ({str(details['table']).rpartition(parted.ON)[2]})")
        elif details.get("table") and not data.get("name"):    # one table of many: Awards (northfield)
            funder = re.sub(r"[-_ ]*warehouse[-_ ]*snapshot", "", title) or title
            title = clean_name(f"{details['table_label']}{', every version' if details['history'] else ''} ({funder})")
        filters = details.pop("filter_columns", [])
        meta = files.adopt(title, df, known, {"kind": "upload", "file_name": name, **details}, dates=details["format"] in TYPELESS)
        if filters:                         # the cases a jamovi file has set aside stay set aside
            meta["filter"] = {"expr": " and ".join(f"{meta['variables'][i]['name']} = 1" for i in filters)}
            files.write_meta(meta)
        return meta

    @app.post("/files/open")
    async def open_path(request: Request):
        """A file on this computer, chosen in the shell's Open dialog. It is
        read where it is and copied into Tally's folder; the original is never
        changed. Its full path is not kept, only its name. A Tally project
        (.tally) is opened as one (project.py), and keeps its path so that
        Save can write back to it; a project already open is not opened
        twice."""
        files = files_for(request)
        data = await body(request)
        given = data.get("path")
        if not isinstance(given, str) or not given.strip():
            raise Problem("Choose a file.")
        path = os.path.abspath(os.path.expanduser(given))
        if not os.path.isfile(path):
            raise Problem("That file is not there. It may have been moved or deleted.", 404)
        if project.is_project(path):
            def work_project():
                for f in files.list():
                    if f.get("project_path") and os.path.normcase(f["project_path"]) == os.path.normcase(path):
                        return {"file": f, "already_open": True}
                return {"file": summary(project.open_project(files, path))}
            return await run_in_threadpool(work_project)
        name, size = check_upload({"fileName": os.path.basename(path), "size": os.path.getsize(path)})
        # The same file opened again (a second double-click, Open Recent) is
        # the copy already open, unless it has changed on disk since, or a
        # name of its own is asked for (#189). The path itself is still not
        # kept: only a hash of it, beside the file's size and time.
        stat = os.stat(path)
        seen = {"path_hash": hashlib.sha256(os.path.normcase(path).encode("utf-8")).hexdigest(), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
        # The tables of one snapshot or workbook are files of their own, so opening a second is not opening the first again.
        table, history = table_asked(data)
        choosing = not table and (name.lower().endswith(".sql") or any((f.get("source") or {}).get("path_hash") == seen["path_hash"] and f["source"].get("table") for f in files.list()))
        if not data.get("name") and not choosing:
            same = [f for f in files.list() if (src := f.get("source") or {}).get("path_hash") == seen["path_hash"]
                    and (src.get("table"), bool(src.get("history"))) == (table, history)]
            for f in same:
                src = f["source"]
                if src.get("size") == seen["size"] and src.get("mtime_ns") == seen["mtime_ns"]:
                    return {"file": f, "already_open": True}
            if same:
                taken = {f["name"] for f in files.list()}
                stem = min((f["name"] for f in same), key=len) if table else clean_name(re.sub(r"\.[A-Za-z0-9]+$", "", name)) or "Untitled"
                n = 2
                while f"{stem} ({n})" in taken:
                    n += 1
                data = {**data, "name": f"{stem} ({n})"}
        warn_if_too_big(name, size, data)

        def work():
            meta = take_in(files, path, os.path.basename(path), data)
            meta["source"] = {**meta.get("source", {}), **seen}
            files.write_meta(meta)
            return {"file": summary(meta)}
        return await run_in_threadpool(work)

    @app.post("/files/paste")
    async def paste(request: Request):
        """A table pasted from the clipboard: tab-separated as a spreadsheet
        copies it, or commas. The first row names the columns."""
        files = files_for(request)
        data = await body(request)
        text = data.get("text")
        if not isinstance(text, str):
            raise Problem("There is nothing on the clipboard to make a table from.")
        if len(text) > UPLOAD_LIMIT:
            raise Problem(f"That is more than {UPLOAD_LIMIT // (1024 * 1024)} MB of text. Save it as a file and open that.")

        def work():
            try:
                df, known, notes = readers.read_pasted(text)
            except readers.ReadError as e:
                raise Problem(str(e)) from None
            if not len(df):
                raise Problem("That text has column names but no rows of data.")
            name = clean_name(data.get("name")) or "Pasted data"
            return {"file": summary(files.adopt(name, df, known, {"kind": "pasted", "notes": notes}, dates=True))}
        return await run_in_threadpool(work)

    @app.post("/files/new")
    async def start_empty(request: Request):
        """A file to type or paste into (#401): one empty variable and case, which the grid adds to."""
        files = files_for(request)
        return await run_in_threadpool(lambda: {"file": summary(files.create("New file", cells.blank_file(), None, {"kind": "blank"}))})

    # ------------------------------------------------------------ one file
    def told(steps: list | None) -> list[dict]:
        """The steps as the page shows them: their settings (later.py) stay here."""
        return [{k: v for k, v in s.items() if k != "o"} for s in steps or []]

    def describe(files: Files, meta: dict) -> dict:
        return {**meta, "filter": chosen.as_said(meta.get("filter"), meta.get("variables") or []), "base": base_of_file(meta), "steps": told(meta.get("steps")), "earlier": told(meta.get("earlier")), "can_undo": files.can_undo(meta["id"]), "redo": files.can_redo(meta), "unsaved": project.unsaved(files, meta)}

    @app.post("/files/together")
    async def put_together(request: Request):
        """Files opened at once with the same headings, as one new file:
        {"files": [ids], "look": true} only asks whether they can be."""
        data, files = await body(request), files_for(request)
        ids = [i for i in data.get("files") or [] if isinstance(i, str)]

        def work():
            made = files.together(ids, look=data.get("look") is True)
            if data.get("look") is True:
                return {"alike": made is not None}
            if made is None:
                raise Problem("Those files do not have the same headings, so they cannot be put one under another.")
            return {"file": summary(made)}
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/save")
    async def save_project(file_id: str, request: Request):
        """Save the file as a project: to "path" (Save as), or to where it
        was last saved (Save). With "over": true, even when
        the project there has changed or gone since. The page sends what it
        says of each chart and its drawing (charts as in output/export;
        drawings: {"<result id>/<block>": SVG}), which the project keeps for
        documents that take figures from it (figures.py)."""
        files = files_for(request)
        data = await body(request)
        path = data.get("path")
        if path is not None and (not isinstance(path, str) or not path.strip()):
            raise Problem("Choose where to save the project.")
        meta = await run_in_threadpool(project.save, files, file_id, path, data.get("over") is True, data.get("charts"), data.get("drawings"))
        return {"file": describe(files, meta)}

    @app.get("/files/{file_id}")
    def get_file(file_id: str, request: Request):
        files = files_for(request)
        meta = files.opened(files.read_meta(file_id))
        return {"file": describe(files, meta)}

    @app.patch("/files/{file_id}")
    async def rename_file(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)
        name = clean_name(data.get("name"))

        def work():
            with files.changing(file_id):
                meta = files.read_meta(file_id)
                if not name:
                    raise Problem("Type a name for the file.")
                meta["name"] = name
                files.write_meta(meta)
            return {"file": describe(files, meta)}
        return await run_in_threadpool(work)

    @app.put("/files/{file_id}/report")
    async def set_report(file_id: str, request: Request):
        """{theme}: the report's theme, kept on the file and saved in its
        project (#98), checked as a download's is (theme.read_theme); null
        is Fairfold, kept as a choice, so that it is told apart from a file
        no theme was ever chosen for. A download that sends no theme uses it."""
        files = files_for(request)
        data = await body(request)
        files.read_meta(file_id)
        if "theme" not in data:
            raise Problem("Send the report's theme, or null for Fairfold.")
        theme = read_theme(data["theme"])

        def work():
            with files.changing(file_id):
                meta = files.read_meta(file_id)
                meta["report"] = {"theme": kept_theme(theme) if theme else None}
                files.write_meta(meta)
            return {"file": describe(files, meta)}
        return await run_in_threadpool(work)

    @app.delete("/files/{file_id}")
    def delete_file(file_id: str, request: Request):
        """Out of the list. It is kept for a week, with its results, and can
        be brought back until then."""
        files = files_for(request)
        meta = files.read_meta(file_id)
        return {"ok": True, "id": file_id, "name": meta["name"], "kept": files.remove(file_id)}

    @app.get("/removed")
    def removed_files(request: Request):
        return {"files": files_for(request).removed_files(), "days": KEPT_DAYS}

    @app.post("/removed/{file_id}")
    def bring_back(file_id: str, request: Request):
        return {"file": summary(files_for(request).bring_back(file_id))}

    @app.delete("/removed/{file_id}")
    def forget_removed(file_id: str, request: Request):
        files = files_for(request)
        files.forget(file_id)
        return {"files": files.removed_files(), "days": KEPT_DAYS}

    @app.post("/files/{file_id}/duplicate")
    def duplicate_file(file_id: str, request: Request):      # a plain def: it reads no body, and is given a thread
        files = files_for(request)
        return {"file": summary(files.duplicate(file_id))}

    @app.get("/files/{file_id}/rows")
    def rows(file_id: str, request: Request, offset: int = 0, limit: int = 200, first: int = 0, count: int = 60, sort: int | None = None, desc: int = 0):
        """A window of the data: `limit` cases from `offset`, and `count`
        variables from the one at position `first`. The Data view asks for
        a window at a time as the person scrolls, so only that much of the
        file is read (Files.read_window). Variables are asked for by
        position, not by name, so that no name from someone's data is ever
        part of an address (addresses are kept in request logs).

        `sort` (a variable's position, or one past the last for the cases in use
        before those set aside) and `desc=1` show the cases in that
        variable's order, missing values last and ties in file order
        (Files.case_order). It is a view: the file is not changed. `case`
        gives each row's own case number, counted from 1."""
        files = files_for(request)
        meta = files.read_meta(file_id)
        names = [v["name"] for v in meta["variables"]]
        first = max(0, first)
        want = names[first: first + max(1, min(200, count))]
        offset = max(0, offset)
        limit = max(1, min(1000, limit))
        if sort is None:
            df = files.read_window(meta, want, offset, limit)
            case = list(range(offset + 1, offset + len(df) + 1))
        else:
            if not 0 <= sort < len(names) + bool(meta.get("filter")):
                raise Problem("There is no variable at that position to sort by.", 400)
            at = chosen.order(files, meta, sort, bool(desc))[offset: offset + limit]
            df = files.read_cases(meta, want, at)
            case = [int(p) + 1 for p in at]
        answer = {"offset": offset, "total": meta["rows"], "cols": want, "case": case, "rows": [[json_value(v) for v in row] for row in df.itertuples(index=False, name=None)]}
        if meta.get("filter"):
            try:
                used = chosen.in_use(files, meta)
                answer["aside"] = [i for i, n in enumerate(case) if not used[n - 1]]
            except (FormulaError, KeyError, IndexError):        # a filter that no longer works is said where it is used
                pass
        if sort is not None:
            answer["sort"] = {"by": sort, "desc": bool(desc)}
        return answer

    @app.post("/files/{file_id}/find")
    async def find_in_data(file_id: str, request: Request):
        """Find in the data (find.py). What is looked for goes in the body
        and never in an address, as addresses are kept in request logs."""
        o = await body(request)
        def work():
            files = files_for(request)
            return find.find(files, files.read_meta(file_id), o)
        return await run_in_threadpool(work)

    @app.get("/files/{file_id}/check")
    def check(file_id: str, request: Request):
        """The data check: what in the file is worth a look before it is
        analysed (quality.py). It is worked out once for each change to the
        file and kept beside the data until the next one."""
        files = files_for(request)
        meta = files.read_meta(file_id)
        kept = files.read_check(file_id)
        if kept and kept.get("signature") == quality.signature(meta) and kept.get("rules") == quality.RULES:
            return {"check": kept}
        names = [v["name"] for v in meta["variables"]]
        if int(meta.get("rows") or 0) * len(names) <= min(quality.WHOLE, memory.whole_cells()):
            table = files.read_frame(meta)
        else:               # a very large file: a batch of variables at a time
            table = quality.Columns(names, meta["rows"], lambda wanted: files.read_frame(meta, list(wanted)))
        answer = quality.check(meta, table)
        files.write_check(file_id, answer)
        return {"check": answer}

    def keep_out(files) -> str | None:
        """The folder Tally keeps its own files in, never a place to save to."""
        return str(files.store.dir) if getattr(files.store, "dir", None) else None

    def send(files, data: bytes, ctype: str, file_name: str, path, notes=()):
        """The download to the browser, or with path written there. notes:
        what a person should know about the file, in words: beside where it
        was saved, or in a header of the download."""
        if path is None:
            sent = attachment(data, ctype, file_name)
            if notes:
                sent.headers["X-Notes"] = quote(json.dumps(list(notes), ensure_ascii=False))
            return sent
        saved = write_to(path, file_name.rsplit(".", 1)[-1], lambda f: f.write(data), keep_out(files))
        return {"saved": saved, **({"notes": list(notes)} if notes else {})}

    def download_data(files, file_id: str, format: str, labels: bool, path=None):
        from .datasets import export_frame

        meta = files.read_meta(file_id)
        name = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", meta["name"]).strip() or "data"
        if format == "csv" and path is not None:
            return {"saved": write_to(path, "csv", lambda f: files.write_csv_to(meta, labels, f), keep_out(files))}
        if format == "csv":
            # Read and written a batch of cases at a time, through a file
            # beside the data, so the whole file is never in memory.
            out = tempfile.NamedTemporaryFile(prefix="download-", suffix=".csv", delete=False)
            try:
                with out:
                    files.write_csv_to(meta, bool(labels), out)
                return attachment_file(out.name, "text/csv; charset=utf-8", f"{name}.csv")
            except BaseException:
                os.unlink(out.name)
                raise
        if format == "sav":
            from .spss import to_sav

            data, notes = to_sav(files.read_frame(meta), meta)
            return send(files, data, "application/octet-stream", f"{name}.sav", path, notes)
        data, ctype, ext = export_frame(files.read_frame(meta), meta, format, bool(labels))
        return send(files, data, ctype, f"{name}.{ext}", path)

    @app.get("/files/{file_id}/download")
    def download(file_id: str, request: Request, format: str = "csv", labels: int = 0):
        return download_data(files_for(request), file_id, format, bool(labels))

    @app.post("/files/{file_id}/download")
    async def download_to(file_id: str, request: Request):
        """{format, labels, path}: the same download, written to path on this
        computer (a path is never put in an address, which is logged)."""
        files = files_for(request)
        data = await body(request)
        if not isinstance(data.get("path"), str):
            raise Problem("Give the whole path of the place to save to.")
        return await run_in_threadpool(download_data, files, file_id, str(data.get("format") or "csv"), bool(data.get("labels")), data["path"])

    @app.post("/files/{file_id}/codebook")
    async def file_codebook(file_id: str, request: Request):
        """{format, path?, theme?}: every variable with its labels, missing
        codes and counts (codebook.py), as Word, a web page or an Excel
        workbook, or as the blocks the page lays out as a PDF ("blocks").
        With no theme sent it takes the report's."""
        files = files_for(request)
        data = await body(request)

        def work():
            meta = codebook.about(files.read_meta(file_id))
            fmt = str(data.get("format") or "docx")
            if fmt not in ("docx", "html", "xlsx", "blocks"):
                raise Problem("A codebook downloads as Word (docx), a web page (html) or Excel (xlsx).")
            items = codebook.results(files, meta, sheets=fmt == "xlsx")
            if fmt == "blocks":
                return exporting.to_blocks(items, meta, {})
            theme = read_theme(data["theme"] if "theme" in data else (meta.get("report") or {}).get("theme"))
            out, ctype, ext = exporting.export(items, meta, fmt, theme=theme)
            name = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", meta["name"]).strip() or "data"
            return send(files, out, ctype, f"{name} codebook.{ext}", data.get("path"))
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/transform")
    async def transform(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)

        def work():
            out = transforms.apply(files, file_id, str(data.get("op") or ""), data)
            out["file"] = describe(files, out.pop("meta"))
            return out
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/syntax")
    async def read_syntax(file_id: str, request: Request):
        """What SPSS syntax would do to the file, line by line ({text} ->
        {done, left}). Nothing is changed: the change "syntax" does it."""
        files = files_for(request)
        data = await body(request)

        def work():
            meta = files.read_meta(file_id)
            return syntax.look(meta, lambda: files.read_window(meta, [v["name"] for v in meta["variables"]], 0, syntax.FIRST), data)
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/answers")
    async def answers(file_id: str, request: Request):
        """The different answers to a text question, most given first, and
        the categories each is in ({var, into?} -> see opentext.look)."""
        files = files_for(request)
        data = await body(request)
        return await run_in_threadpool(lambda: opentext.look(files, files.read_meta(file_id), data))

    @app.get("/files/{file_id}/later")
    async def later_of(file_id: str, request: Request):
        """The open file this one is a later download of ({later: {id, name, here, new}}), or null; and where it is
        none, one with the same questions that has been worked on
        ({same: {id, name, changes, results}}), or null."""
        files = files_for(request)

        def work():
            meta = files.read_meta(file_id)
            found = later.of(files, meta)
            return {"later": found, "same": None if found else later.worked_on(files, meta)}
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/line-up")
    async def line_up(file_id: str, request: Request):
        """What adding another file would do ({other, how, answers, keys, ...}
        -> {shared, asks, notes, rows}). Nothing is changed: the change
        "merge" does it."""
        files = files_for(request)
        data = await body(request)
        return await run_in_threadpool(lambda: waves.look(files, files.read_meta(file_id), data))

    @app.post("/files/{file_id}/undo")
    async def undo(file_id: str, request: Request):
        """Take back the newest change, or with {"to": a step's id} that
        step and every one after it."""
        files = files_for(request)
        data = await body(request) if await request.body() else {}
        to = data.get("to") if isinstance(data, dict) else None
        if to is not None and not isinstance(to, str):
            raise Problem("Say which step to go back to.")

        def work():
            with files.changing(file_id):
                was = files.read_meta(file_id).get("steps") or []
                meta = files.undo(file_id, to)
            gone = len(was) - len(meta.get("steps") or [])
            last = str(was[-1].get("say") or "") if was else ""
            say = f"The last {gone} changes were undone." if gone > 1 else f"Undone: {last}" if last else "The last change was undone."
            return {"file": describe(files, meta), "say": say}
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/redo")
    async def redo(file_id: str, request: Request):
        """Do again the change undone last, or with {"times": n} the last n."""
        files = files_for(request)
        data = await body(request) if await request.body() else {}
        times = data.get("times", 1) if isinstance(data, dict) else 1
        if not isinstance(times, int) or isinstance(times, bool) or not 1 <= times <= UNDO_LEVELS:
            raise Problem("Say how many changes to do again.")

        def work():
            with files.changing(file_id):
                before = len(files.read_meta(file_id).get("steps") or [])
                meta = files.redo(file_id, times)
            steps = meta.get("steps") or []
            back = len(steps) - before
            return {"file": describe(files, meta), "say": f"{back} changes were done again." if back > 1 else f"Done again: {steps[-1].get('say') or ''}"}
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/suggest")
    async def suggest(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        return {"suggestions": await run_in_threadpool(chooser.suggest_tried, files, meta, str(data.get("goal") or ""), data.get("slots") or {})}

    @app.post("/files/{file_id}/check-spec")
    async def check_spec(file_id: str, request: Request):
        """What to know before running this analysis on these variables, for
        Expert's dialog (chooser.check_spec): {procedure, slots} answers
        {warnings: [{kind, text, slot?, variable?, fix?, fix_label?}]}.
        Warnings only: the analysis runs whatever they say."""
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        return {"warnings": await run_in_threadpool(chooser.check_spec, files, meta, str(data.get("procedure") or ""), data.get("slots") or {})}

    @app.post("/files/{file_id}/cautions")
    async def cautions(file_id: str, request: Request):
        """What to know before testing these variables together (chooser.cautions):
        a variable with one value among the cases that answer them all, no or few
        such cases, a long list marked as ordered. Warnings only; nothing is refused."""
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        return {"cautions": await run_in_threadpool(chooser.cautions, files, meta, str(data.get("goal") or ""), data.get("slots") or {})}

    @app.post("/files/{file_id}/choosing")
    async def choosing(file_id: str, request: Request):
        """What Select cases shows as it is filled in: the answers a variable
        holds, or how many cases a condition leaves (chosen.look)."""
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        return await run_in_threadpool(chosen.look, files, meta, data)

    @app.post("/files/{file_id}/in-use")
    async def in_use(file_id: str, request: Request):
        """With a filter on, how many cases it leaves, and how many of them
        answered each of these variables, with how many different answers."""
        files = files_for(request)
        data = await body(request)
        names = [n for n in data.get("vars") or [] if isinstance(n, str)]
        meta = files.read_meta(file_id)
        return {"in_use": await run_in_threadpool(chooser.counts_in_use, files, meta, names)}

    @app.post("/files/{file_id}/shares")
    async def category_shares(file_id: str, request: Request):
        """The categories of these variables, or of their combinations
        (crossed), with how many cases and what share of them each has: what
        a dialog that asks for population figures lays out."""
        files = files_for(request)
        data = await body(request)
        names = [n for n in data.get("vars") or [] if isinstance(n, str)]
        meta = files.read_meta(file_id)
        from .procedures.weighting import shares

        return {"margins": await run_in_threadpool(shares, files, meta, names, bool(data.get("crossed")), data.get("start") or None)}

    # ------------------------------------------------------------ analyses and their output
    def stamp(result: dict, file_name: str | None = None) -> dict:
        """A result's id and time, and the Python script that works it out
        again (replay.py): what "Copy script" copies and a person can keep."""
        result["id"] = secrets.token_hex(6)
        result["at"] = iso()
        result["script"] = replay.script([result], file_name)
        return result

    def add_results(files: Files, file_id: str, new: list[dict]) -> None:
        """New results at the end of the file's output, unless the file was
        deleted while they were worked out."""
        with files.changing_output(file_id):
            files.read_meta(file_id)
            if new:
                files.add_to_output(file_id, new, lambda items: room_for(items, len(new)))

    def one_again(files: Files, meta: dict, item: dict, step: dict | None = None) -> dict:
        """A result made afresh on a file, with its own variables and
        options. It never saves variables or makes files, unless that is the
        step the person took from under it (Result.then): its options and
        slots go over the ones the result had. Raises Problem with the
        reason when it cannot be."""
        if item.get("plugin"):
            raise Problem(f"It came from the plugin {plugins.plain_words(item['plugin'].get('name'), 80)}. Run it again from Analyse.")
        if not item.get("procedure") or not isinstance(item.get("spec"), dict):
            raise Problem("This result does not say how it was made, so it cannot be run again.")
        started = time.monotonic()
        item = fresh.by_its_names_now(item, meta)
        spec = later.with_new_answers(item["spec"], item.get("reading"), meta, item["procedure"])
        if step:
            spec = {**spec, **{part: {**(spec.get(part) or {}), **step[part]} for part in ("slots", "options") if part in step}}
        result = stamp(run_procedure(item["procedure"], spec, files, meta, keep=bool(step)), meta["name"])
        if result.get("saved"):
            meta = files.read_meta(meta["id"])
        if not meta.get("within"):                  # a report for one group is held for its download, and never goes out of date
            fresh.note(files, meta, result)
        result["seconds"] = round(time.monotonic() - started, 2)
        return result

    def run_again(files: Files, meta: dict, items: list[dict]) -> tuple[list[dict], list[dict]]:
        """A Report's items made afresh on a file: each analysis run with its
        own variables and options, each tried on its own. Answers what was
        made, in order with the headings and notes, and what was skipped
        with the reason. Empty when no analysis ran."""
        made, skipped, ran = [], [], []
        for item in items:
            if item.get("kind") in OWN_ITEMS:
                made.append({**item, "id": secrets.token_hex(6), "at": iso()})
                continue
            title = item.get("title") or "Result"
            try:
                result = one_again(files, meta, item)
            except Problem as e:
                skipped.append({"id": item.get("id"), "title": title, "reason": str(e)})
                continue
            for key in ("note", "left_out"):
                if item.get(key):
                    result[key] = item[key]
            carry_chart_edits(item, result)
            made.append(result)
            ran.append((item, result))
        if not ran and skipped:
            made = []                           # nothing ran: headings alone are no report
        # Figures quoted in the notes follow their results to the new run (#94).
        runs = {old.get("id"): (old, new) for old, new in ran}
        for item in made:
            for key in ("text", "note") if item.get("kind") == "note" else ("note",):
                if item.get(key):
                    item[key] = notes.moved_figures(item[key], runs)
        return made, skipped

    def room_for(items: list[dict], more: int = 1) -> None:
        """Refuse what the Report has no room for. The oldest results are
        never dropped to make some: a person may not see that they went."""
        if more and len(items) + more > OUTPUT_LIMIT:
            raise Problem(f"The Report holds {OUTPUT_LIMIT:,} items at most, and this would make {len(items) + more:,}. Remove some first, or work on a copy of the file.")

    @app.post("/files/{file_id}/run")
    async def run_on_file(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)

        def work():
            meta = files.read_meta(file_id)
            if data.get("keep", True):              # before the work, and before it saves anything to the file
                room_for(files.read_output(file_id))
            started = time.monotonic()
            asked = str(data.get("procedure") or ""), data.get("spec") or {}
            keeping = bool(data.get("keep", True))
            if keeping:
                result = previews.take(meta, *asked) or run_procedure(*asked, files, meta, keep=True)
            else:
                result = previews.show(meta, *asked, lambda offers: run_procedure(*asked, files, meta, offers=offers))
            result = stamp(result, meta["name"])
            if keeping:
                fresh.note(files, meta, result)
            result["seconds"] = round(time.monotonic() - started, 2)
            if keeping:
                add_results(files, file_id, [result])
            out = {"result": result}
            if result.get("saved"):                 # the analysis added variables: the page needs the file again
                out["file"] = describe(files, files.read_meta(file_id))
            return out
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/plugin/prepare")
    async def prepare_plugin(file_id: str, request: Request):
        """The first half of running a plugin's analysis. The page runs the
        second in the sealed room and sends its answer to finish."""
        files = files_for(request)
        data = await body(request)

        def work():
            meta = files.read_meta(file_id)
            room_for(files.read_output(file_id))
            return the_plugins.prepare(str(data.get("procedure") or ""), data.get("spec") or {}, files, meta)
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/plugin/finish")
    async def finish_plugin(file_id: str, request: Request):
        """answer: what the room gave, as text; seconds: how long it took."""
        files = files_for(request)
        data = await body(request)

        def work():
            meta = files.read_meta(file_id)
            result = stamp(the_plugins.finish(str(data.get("run") or ""), data.get("answer"), file_id), meta["name"])
            seconds = data.get("seconds")
            result["seconds"] = round(float(seconds), 2) if isinstance(seconds, (int, float)) and 0 <= seconds < 1e6 else None
            if data.get("keep", True):
                fresh.note(files, meta, result)
                add_results(files, file_id, [result])
            return {"result": result}
        return await run_in_threadpool(work)

    @app.post("/run")
    async def run_alone(request: Request):
        files_for(request)
        data = await body(request)
        procs = load_all()
        proc = procs.get(str(data.get("procedure") or ""))
        if proc is None or proc.needs_file:
            raise Problem("That analysis needs a file. Open one first.")
        return {"result": await run_in_threadpool(lambda: stamp(run_procedure(proc.id, data.get("spec") or {})))}

    @app.get("/files/{file_id}/output")
    def output(file_id: str, request: Request):
        files = files_for(request)
        files.read_meta(file_id)
        return {"results": files.read_output(file_id)}

    @app.get("/files/{file_id}/output/changed")
    def changed_since(file_id: str, request: Request):
        """{"changed": {a result's id: what has changed in the file since it
        ran, in one line}}, for each result that no longer says what the
        file says (#399)."""
        files = files_for(request)
        meta = files.read_meta(file_id)
        return {"changed": fresh.out_of_date(files, meta, files.read_output(file_id))}

    @app.post("/files/{file_id}/output/again")
    async def output_again(file_id: str, request: Request):
        """{ids}: run these results again on the file as it is now, each in
        its place and under its own id, with its note, its chart edits and
        whether it is left out. One that cannot be run stays as it was, and
        is in skipped with the reason. {ids: [one], step: n}: with the nth of
        the steps offered under it taken. {undo: true}: put back the results
        the last such run replaced."""
        files = files_for(request)
        data = await body(request)
        wanted = data.get("ids")
        if data.get("undo") is not True and (not isinstance(wanted, list) or not wanted or not all(isinstance(i, str) for i in wanted)):
            raise Problem("Name the results to run again by their ids.")
        step = data.get("step")

        def taken(item: dict) -> dict | None:
            if step is None:
                return None
            offered = item.get("next") or []
            if len(wanted) != 1 or not isinstance(step, int) or not 0 <= step < len(offered) or not {"slots", "options"} & set(offered[step]):
                raise Problem("That is no longer offered under this result.")
            return offered[step]

        def put(items: list[dict], new: dict[str, dict]) -> None:
            """These results in the places of the ones with their ids, and
            the figures quoted in the notes with them (#94)."""
            runs = {}
            for i, was in enumerate(items):
                if was.get("id") in new:
                    items[i] = new[was["id"]]
                    runs[was["id"]] = (was, items[i])
            for item in items:
                for key in ("text", "note") if item.get("kind") == "note" else ("note",):
                    if item.get(key):
                        item[key] = notes.moved_figures(item[key], runs)

        def back():
            files.read_meta(file_id)
            with files.changing_output(file_id):
                items = files.read_output(file_id)
                here = {r.get("id"): r for r in items}
                old = {k["item"]["id"]: k["item"] for k in files.read_rerun(file_id) if (here.get(k["item"].get("id")) or {}).get("again") == k.get("again")}
                if not old:
                    raise Problem("Those results can no longer be put back.", 404)
                for i, item in old.items():         # what the person wrote under it since is theirs to keep
                    for key in ("note", "left_out"):
                        item.pop(key, None)
                        if here[i].get(key):
                            item[key] = here[i][key]
                put(items, old)
                files.write_output(file_id, items)
                files.write_rerun(file_id, [])
            return {"results": items, "skipped": []}

        def work():
            if data.get("undo") is True:
                return back()
            meta = files.read_meta(file_id)
            made, skipped = {}, []
            for item in files.read_output(file_id):
                if item.get("id") not in wanted or item.get("kind") in OWN_ITEMS:
                    continue
                try:
                    made[item["id"]] = {**one_again(files, meta, item, taken(item)), "id": item["id"], "again": secrets.token_hex(4)}
                except Problem as e:
                    skipped.append({"id": item["id"], "title": item.get("title") or "Result", "reason": str(e)})
            with files.changing_output(file_id):
                items = files.read_output(file_id)          # it may have changed while they ran
                before = {r["id"]: r for r in items if r.get("id") in made}
                for i, was in before.items():
                    for key in ("note", "left_out"):
                        if was.get(key):
                            made[i][key] = was[key]
                    carry_chart_edits(was, made[i])
                if before:
                    files.write_rerun(file_id, [{"item": json.loads(json.dumps(was)), "again": made[i]["again"]} for i, was in before.items()])
                    put(items, made)
                    files.write_output(file_id, items)
            out = {"results": items, "skipped": skipped, "ran": len(before)}
            if any(r.get("saved") for r in made.values()):          # the step added variables: the page needs the file again
                out["file"] = describe(files, files.read_meta(file_id))
            return out
        return await run_in_threadpool(work)

    @app.delete("/files/{file_id}/output")
    def clear_output(file_id: str, request: Request):
        files = files_for(request)
        files.read_meta(file_id)
        with files.changing_output(file_id):
            files.write_output(file_id, [])
            files.write_removed(file_id, [])
            files.write_rerun(file_id, [])
        return {"ok": True}

    @app.delete("/files/{file_id}/output/{result_id}")
    def delete_result(file_id: str, result_id: str, request: Request):
        """Take one item out of the output. The newest few are kept beside
        it for a day, so that one can be put back (restore)."""
        files = files_for(request)
        files.read_meta(file_id)
        with files.changing_output(file_id):
            items = files.read_output(file_id)
            left = [r for r in items if r.get("id") != result_id]
            if len(left) == len(items):
                raise Problem("That result has already gone.", 404)
            at = next(i for i, r in enumerate(items) if r.get("id") == result_id)
            files.write_removed(file_id, [*files.read_removed(file_id), {"item": items[at], "before": [r.get("id") for r in items[:at]]}][-REMOVED_KEPT:])
            files.write_output(file_id, left)
        return {"ok": True}

    @app.post("/files/{file_id}/output/{result_id}/restore")
    def restore_result(file_id: str, result_id: str, request: Request):
        """Put back an item just taken out: after the nearest of those that
        came before it and are still there."""
        files = files_for(request)
        files.read_meta(file_id)
        with files.changing_output(file_id):
            removed = files.read_removed(file_id)
            items = files.read_output(file_id)
            places = {r.get("id"): i for i, r in enumerate(items)}
            back = next((r for r in removed if r["item"].get("id") == result_id), None)
            if back is None or result_id in places:
                raise Problem("That can no longer be put back.", 404)
            room_for(items)
            at = next((places[i] + 1 for i in reversed(back["before"]) if i in places), 0)
            items.insert(at, back["item"])
            files.write_output(file_id, items)
            files.write_removed(file_id, [r for r in removed if r is not back])
        return {"results": items}

    def clean_text(text, most: int) -> str:
        """A person's own words: a note keeps its line breaks, nothing else
        that is not text."""
        lines = [clean_name(line, most) for line in str(text or "").replace("\r\n", "\n").split("\n")]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:most]

    def chart_edits(edits) -> dict:
        """A person's changes to a chart, as the page sends them (#87): words,
        an order, a highlight, notes and a size, each checked and cut to
        length. Anything else is left out, so a saved file holds only these."""
        if not isinstance(edits, dict):
            raise Problem("A chart's edits are a set of changes.")
        out: dict = {}
        for key, most in (("headline", 200), ("title", 200), ("x_label", 100), ("y_label", 100)):
            if isinstance(edits.get(key), str):
                out[key] = clean_name(edits[key], most)
        for key in ("order", "highlight"):
            if isinstance(edits.get(key), list):
                out[key] = [clean_name(v, 200) for v in edits[key][:200] if isinstance(v, str)]
        if isinstance(edits.get("notes"), list):
            out["notes"] = [{"at": clean_name(n["at"], 200), "text": clean_name(n["text"], 120)} for n in edits["notes"][:20]
                            if isinstance(n, dict) and isinstance(n.get("at"), str) and isinstance(n.get("text"), str) and n["text"].strip()]
        if edits.get("size") in ("report", "slide", "social"):
            out["size"] = edits["size"]
        return out

    def written(text, most: int, what: str) -> str:
        text = clean_text(text, most) if what == "note" else clean_name(text, most)
        if not text:
            raise Problem(f"Type the {what}.")
        return text

    @app.post("/files/{file_id}/output")
    async def add_to_output(file_id: str, request: Request):
        """A heading or a note of the person's own among the results: after
        the item named, or at the end."""
        files = files_for(request)
        data = await body(request)
        files.read_meta(file_id)
        kind = data.get("kind")
        if kind not in OWN_ITEMS:
            raise Problem("Add a heading or a note.")
        item = {"id": secrets.token_hex(6), "kind": kind, "text": written(data.get("text"), OWN_ITEMS[kind], kind), "at": iso()}
        with files.changing_output(file_id):
            items = files.read_output(file_id)
            at = len(items)
            if data.get("after") is not None:
                ids = [r.get("id") for r in items]
                if data["after"] not in ids:
                    raise Problem("That result has already gone.", 404)
                at = ids.index(data["after"]) + 1
            room_for(items)
            items.insert(at, item)
            files.write_output(file_id, items)
        return {"item": item, "results": items}

    @app.patch("/files/{file_id}/output")
    async def reorder_output(file_id: str, request: Request):
        """Put the output in this order: every item, each once."""
        files = files_for(request)
        data = await body(request)
        files.read_meta(file_id)
        order = data.get("order")
        with files.changing_output(file_id):
            items = files.read_output(file_id)
            by_id = {r.get("id"): r for r in items}
            if not isinstance(order, list) or len(order) != len(items) or set(order) != set(by_id) or len(set(order)) != len(order):
                raise Problem("The Report has changed since, so nothing was moved. Try again.")
            items = [by_id[i] for i in order]
            files.write_output(file_id, items)
        return {"results": items}

    @app.patch("/files/{file_id}/output/{item_id}")
    async def edit_output_item(file_id: str, item_id: str, request: Request):
        """{text}: change a heading's or a note's words. {note}: the note
        under a result ("" takes it away). {chart, edits}: a person's changes
        to the result's chart at block number `chart` (#87), kept with the
        result as the page sent them; edits null takes them away.
        {left_out}: true keeps the item in the output but out of every
        export, false puts it back (#93)."""
        files = files_for(request)
        data = await body(request)
        files.read_meta(file_id)
        with files.changing_output(file_id):
            items = files.read_output(file_id)
            item = next((r for r in items if r.get("id") == item_id), None)
            if item is None:
                raise Problem("That result has already gone.", 404)
            if "text" in data:
                if item.get("kind") not in OWN_ITEMS:
                    raise Problem("Only a heading or a note can be retyped. A result takes a note under it instead.")
                item["text"] = written(data.get("text"), OWN_ITEMS[item["kind"]], item["kind"])
            elif "edits" in data:
                block = data.get("chart")
                blocks = item.get("blocks") or []
                if item.get("kind") in OWN_ITEMS or not isinstance(block, int) or not 0 <= block < len(blocks) or blocks[block].get("type") != "chart":
                    raise Problem("There is no such chart to change.")
                kept = dict(item.get("chart_edits") or {})
                if data.get("edits") is None:
                    kept.pop(str(block), None)
                else:
                    kept[str(block)] = chart_edits(data.get("edits"))
                if kept:
                    item["chart_edits"] = kept
                else:
                    item.pop("chart_edits", None)
            elif "left_out" in data:
                if not isinstance(data["left_out"], bool):
                    raise Problem("Say whether to leave it out: true or false.")
                if data["left_out"]:
                    item["left_out"] = True
                else:
                    item.pop("left_out", None)
            elif "note" in data:
                if item.get("kind") in OWN_ITEMS:
                    raise Problem("A note goes under a result.")
                note = clean_text(data.get("note"), OWN_ITEMS["note"])
                if note:
                    item["note"] = note
                else:
                    item.pop("note", None)
            else:
                raise Problem("Send the text, the note, a chart's edits, or whether to leave it out.")
            files.write_output(file_id, items)
        return {"item": item}

    @app.post("/files/{file_id}/output/replay")
    async def replay_output(file_id: str, request: Request):
        """Run another file's analyses on this one, the same analyses with
        the same variables and options, and keep them here with that file's
        headings and notes, one left out of its downloads still left out. Each is tried on its own: one this file cannot
        run (a variable it lacks, say) is listed in skipped with the reason,
        and the rest still run. Where they use what was made in that file
        and nothing has been changed in this one, the same changes are made
        here first, as one that Undo takes back ({say, file})."""
        files = files_for(request)
        data = await body(request)
        source = str(data.get("from") or "")
        wanted = data.get("ids")
        if wanted is not None and (not isinstance(wanted, list) or not all(isinstance(i, str) for i in wanted)):
            raise Problem("Name the results to run again by their ids.")

        def work():
            meta = files.read_meta(file_id)
            files.read_meta(source)
            theirs = files.read_output(source)
            if wanted is not None:
                theirs = [r for r in theirs if r.get("id") in set(wanted)]
            room_for(files.read_output(file_id), len(theirs))
            said = None
            here = {v["name"] for v in meta["variables"]}
            needs = {n for r in theirs for names in ((r.get("spec") or {}).get("slots") or {}).values() for n in names if n not in here}
            if needs and not meta.get("steps") and not meta.get("earlier"):         # they need what was made there
                try:
                    out = transforms.apply(files, file_id, "same_work", {"other": source})
                    meta, said = out["meta"], out["say"]
                except Problem:
                    pass                            # each result says for itself what it lacks
            made, skipped = run_again(files, meta, theirs)
            add_results(files, file_id, made)
            return {"results": made, "skipped": skipped, **({"say": said, "file": describe(files, meta)} if said else {})}
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/groups")
    async def file_groups(file_id: str, request: Request):
        """{var}: the groups of a variable among the cases selected, with how
        many cases each has (bygroup.groups)."""
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        return await run_in_threadpool(bygroup.groups, files, meta, str(data.get("var") or ""))

    @app.post("/files/{file_id}/output/group")
    async def group_output(file_id: str, request: Request):
        """{var, at}: this file's own Report run again on the cases of one
        group (bygroup.py). Answers {made, title, results, skipped, alike}:
        alike the results with nothing to compare in the group, made
        names it for output/export, which takes the charts the page draws
        from results. The file's own output and data stay as they are."""
        files = files_for(request)
        data = await body(request)

        def work():
            meta = bygroup.only(files, files.read_meta(file_id), str(data.get("var") or ""), str(data.get("at") or ""))
            items = bygroup.in_report(files.read_output(file_id))
            if not any(i.get("kind") not in OWN_ITEMS and not i.get("left_out") for i in items):
                raise Problem("There are no results in the report to make again.")
            made, skipped = run_again(files, meta, [bygroup.told_of_everyone(i) for i in items])
            if not any(i.get("kind") not in OWN_ITEMS and not i.get("left_out") for i in made):
                made = []                       # only what a note quotes ran, which is no report
            shown = [r for r in made if not r.get("left_out")]
            return {"made": for_groups.keep(file_id, meta, made) if made else None, "title": meta["titled"], "results": shown, "skipped": skipped,
                    "alike": bygroup.alike(files, meta, [r for r in shown if r.get("kind") not in OWN_ITEMS])}
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/output/export")
    async def export_output(file_id: str, request: Request):
        """The output as Word, Excel, slides, a web page, LaTeX source ("tex":
        a zip of report.tex and the charts as PNG figures, latex.py) or a
        Python script that works it out again, or as the blocks of a report for the page to lay out
        ("blocks": export.to_blocks, answered as JSON). basic: true gives each
        result in the words and order of Basic's page. The page sends the charts it has drawn as PNG pictures
        (images: {"<result id>/<block>": data URL}), and the words and table
        it shows under each (charts: {"<result id>/<block>": {description,
        table: {caption, columns, rows, note?} | null}}). A web page takes
        the charts as SVG in both colour schemes instead (pictures:
        {"<result id>/<block>": {light, dark}}, #95). A theme (#102, see
        theme.py) sets the colours, type and logo of Word, slides and the web
        page. "figures" is the file a document keeps up with (figures.py),
        with the charts as drawings: {"<result id>/<block>": SVG}. made: a report run for one group (output/group), in place of
        the file's own."""
        files = files_for(request)
        data = await body(request)
        path = data.get("path")
        if path is not None and not isinstance(path, str):
            raise Problem("Give the whole path of the place to save to.")

        def work():
            meta = files.read_meta(file_id)
            if data.get("made") is not None:
                meta, items = for_groups.get(file_id, str(data["made"]))
            else:
                items = files.read_output(file_id)
            everything = items
            only = data.get("only")
            if only:
                items = [r for r in items if r.get("id") == only]
            else:
                items = [r for r in items if not r.get("left_out")]     # left out of the report (#93)
            if not items:
                raise Problem("There is no output to download yet, or all of it is left out of the report.")
            name = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", meta["name"]).strip() or "output"
            if data.get("format") in ("py", "pyzip"):
                items = [fresh.by_its_names_now(r, meta) for r in items]        # to run on the file as it is
                title = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", items[0].get("title") or "").strip() if only else ""
                if data.get("format") == "pyzip":       # the script with the engine it runs on, to run anywhere
                    return send(files, replay.bundle(items, meta["name"], f"{name} {title or 'output'}"), "application/zip", f"{name} {title or 'output'}.zip", path)
                return send(files, replay.script(items, meta["name"]).encode("utf-8"), "text/x-python; charset=utf-8", f"{name} {title or 'output'}.py", path)
            if data.get("format") == "figures":     # for a document to keep up with (#407), without the data
                if data.get("made") is not None:
                    raise Problem("The figures for a document are of the whole file's report.")
                made = figures.build(meta, items, fresh.out_of_date(files, meta, items), data.get("charts"), data.get("drawings"))
                return send(files, figures.packed(made), "application/json; charset=utf-8", f"{name} figures.json", path)
            if data.get("basic") is True:           # scripts and the figures for a document are the same from either mode
                items = exporting.for_basic(items)
            images = {}
            sent = data.get("images") if isinstance(data.get("images"), dict) else {}
            for key, url in exporting.within_reason(sent).items():
                if isinstance(url, str) and url.startswith("data:image/png;base64,") and len(url) < 3_000_000:
                    try:
                        png = base64.b64decode(url.split(",", 1)[1], validate=True)
                    except (binascii.Error, ValueError):
                        continue
                    if png[:8] == b"\x89PNG\r\n\x1a\n":
                        images[str(key)] = png
            charts = exporting.chart_words(data.get("charts"))
            pictures = exporting.svg_pictures(data.get("pictures"))
            if data.get("format") == "blocks":      # for the page to lay out as a PDF (#96): words, no file
                return exporting.to_blocks(*exporting.named_first(exporting.edited(items), meta), charts, pictures, exporting.figures_of(everything))
            theme = read_theme(data["theme"] if "theme" in data else (meta.get("report") or {}).get("theme"))
            out, ctype, ext = exporting.export(items, meta, str(data.get("format") or "docx"), images, charts, pictures, everything, theme)
            return send(files, out, ctype, f"{name} output.{ext}", path)
        return await run_in_threadpool(work)

    return app


def app_factory() -> FastAPI:
    """An unguarded app for development: uvicorn tally_engine.app:app_factory
    --factory --port 8090. It listens on 127.0.0.1 unless told otherwise;
    keep it that way."""
    logging.basicConfig(level=logging.INFO)
    return create_app()
