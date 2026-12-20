"""The engine's HTTP API.

Tally's interface is the only caller: the desktop shell starts the engine on
an address on this machine and hands both sides a token. Until the local
storage work lands (issue #5), a caller still names whose files it means in
the X-Stats-User header, as the web version this engine came from did.

    GET    /catalogue                        the analyses, their dialogs, the goals
    GET    /files                            the person's files
    POST   /uploads                          start an upload
    PUT    /uploads/<id>/chunk               (a local run only) one piece of it
    POST   /uploads/<id>/finish              read the upload into a file
    GET    /files/<id>                       its description (and moves the 30 days on)
    PATCH  /files/<id>                       rename
    DELETE /files/<id>
    POST   /files/<id>/duplicate
    GET    /files/<id>/rows                  a window of the data
    GET    /files/<id>/check                 the data check: what is worth a look before analysing
    GET    /files/<id>/download              as CSV, Excel, SPSS or Parquet
    POST   /files/<id>/transform             Compute, Recode, Select cases ...
    POST   /files/<id>/undo
    POST   /files/<id>/suggest               which analysis fits these variables
    POST   /files/<id>/run                   run an analysis; kept in the output
    POST   /run                              an analysis that needs no file
    GET    /files/<id>/output                the results run on the file
    DELETE /files/<id>/output[/<result>]
    POST   /files/<id>/output/export         as Word, Excel, a web page, or a Python script that runs it again (alone, or zipped with the engine)
"""

from __future__ import annotations

import json
import base64
import binascii
import logging
import os
import re
import secrets
import tempfile
import time
import traceback

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from . import chooser, export as exporting, quality, replay, transforms
from .datasets import (FILE_TYPES, RETENTION_DAYS, UPLOAD_LIMIT, Files, Problem, adopt_frame, base_of_file, clean_name, iso, json_value,
                       maybe_dates, read_upload, summary)
from .expressions import FUNCTION_HELP
from .procedures import FAMILIES, load_all, run as run_procedure
from .storage import create_store

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}$")
UPLOAD_RE = re.compile(r"^[0-9a-f]{24}$")
OUTPUT_LIMIT = 300


def attachment(data: bytes, content_type: str, file_name: str) -> StreamingResponse:
    """A file to download, sent in pieces, so a large data file is never
    held twice in memory on its way out."""
    step = 1024 * 1024
    pieces = (data[i: i + step] for i in range(0, len(data), step))
    return StreamingResponse(pieces, media_type=content_type, headers={"Content-Disposition": f'attachment; filename="{file_name}"', "Cache-Control": "no-store", "X-File-Bytes": str(len(data))})


def raised_at(e: BaseException) -> str:
    """Where an error came from: the last few steps inside this code, as
    file:line (function), innermost first."""
    frames = traceback.extract_tb(e.__traceback__)
    ours = [f for f in frames if "/engine/" in f.filename.replace("\\", "/")] or list(frames)
    return " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} ({f.name})" for f in reversed(ours[-4:])) or "an unknown place"


def create_app(store=None) -> FastAPI:
    app = FastAPI(title="Tally engine", docs_url=None, redoc_url=None, openapi_url=None)
    store = store or create_store()
    cache_dir = os.environ.get("STATS_CACHE_DIR")

    def files_for(request: Request) -> Files:
        email = (request.headers.get("x-stats-user") or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise Problem("Say whose files these are.", 401)
        return Files(store, email, cache_dir)

    @app.exception_handler(Problem)
    async def problem(_request, e: Problem):
        return JSONResponse({"error": str(e), **e.extra}, status_code=e.status)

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

    async def body(request: Request) -> dict:
        """What the request sent. A route that waits for it (async def) runs
        on the one event loop, and while it works nobody else is answered. So
        such a route hands whatever takes time (reading or writing a data
        file, an analysis, an export) to a thread with run_in_threadpool, as
        a plain def route is given one without asking."""
        try:
            data = await request.json()
        except Exception:
            raise Problem("That request could not be read.")
        if not isinstance(data, dict):
            raise Problem("That request could not be read.")
        return data

    # ------------------------------------------------------------ what there is
    @app.get("/health")
    def health():
        return {"ok": True, "storage": store.kind}

    @app.get("/catalogue")
    def catalogue():
        procs = load_all()
        return {
            "families": [{"id": a, "label": b} for a, b in FAMILIES],
            "procedures": [p.to_dict() for p in procs.values()],
            "goals": chooser.goals(),
            "functions": [{"name": a, "example": b, "about": c} for a, b, c in FUNCTION_HELP],
            "limits": {"upload_bytes": UPLOAD_LIMIT, "retention_days": RETENTION_DAYS, "file_types": sorted(FILE_TYPES)},
        }

    @app.get("/files")
    def list_files(request: Request):
        return {"files": files_for(request).list(), "retention_days": RETENTION_DAYS}

    # ------------------------------------------------------------ uploads
    def check_upload(data: dict) -> tuple[str, int]:
        name = clean_name(str(data.get("fileName") or "").replace("\\", "/").rsplit("/", 1)[-1], 200)
        size = data.get("size")
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if not name:
            raise Problem("Choose a file.")
        if ext not in FILE_TYPES:
            raise Problem("Tally opens CSV, Excel (.xlsx), SPSS (.sav, .zsav, .por), Stata (.dta), SAS (.sas7bdat, .xpt) and Parquet files.")
        if not isinstance(size, int) or size < 1:
            raise Problem("That file is empty. Choose another file.")
        if size > UPLOAD_LIMIT:
            raise Problem(f"The file must be {UPLOAD_LIMIT // (1024 * 1024)} MB or smaller.")
        return name, size

    @app.post("/uploads")
    async def start_upload(request: Request):
        files = files_for(request)
        data = await body(request)
        _name, size = check_upload(data)
        upload = secrets.token_hex(12)
        # Whose upload it is, so that nobody else can finish it (the folder's
        # code, never the address).
        store.write(f"staging/{upload}/owner", files.root.encode("utf-8"))
        return {"id": upload, "url": f"uploads/{upload}/chunk", "direct": False, "size": size}

    def own_upload(files: Files, upload: str) -> bool:
        return bool(UPLOAD_RE.match(upload)) and store.read(f"staging/{upload}/owner") == files.root.encode("utf-8")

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
                    df, known, details = read_upload(path, name, data.get("sheet"))
                finally:
                    store.delete_prefix(f"staging/{upload}")
            if details["format"] in ("CSV", "tab-separated text", "text", "Excel"):
                df = maybe_dates(df)
            df, variables = adopt_frame(df, known)
            if not len(df):
                raise Problem("That file has column names but no rows of data.")
            title = clean_name(data.get("name") or re.sub(r"\.[A-Za-z0-9]+$", "", name)) or "Untitled"
            meta = files.create(title, df, {v["name"]: v for v in variables}, {"kind": "upload", "file_name": name, **details})
            return {"file": summary(meta)}
        return await run_in_threadpool(work)

    # ------------------------------------------------------------ one file
    def describe(files: Files, meta: dict) -> dict:
        return {**meta, "base": base_of_file(meta), "can_undo": files.can_undo(meta["id"]), "delete_after": summary(meta)["delete_after"]}

    @app.get("/files/{file_id}")
    def get_file(file_id: str, request: Request):
        files = files_for(request)
        meta = files.opened(files.read_meta(file_id))
        return {"file": describe(files, meta)}

    @app.patch("/files/{file_id}")
    async def rename_file(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        name = clean_name(data.get("name"))
        if not name:
            raise Problem("Type a name for the file.")
        meta["name"] = name
        files.write_meta(meta)
        return {"file": describe(files, meta)}

    @app.delete("/files/{file_id}")
    def delete_file(file_id: str, request: Request):
        files = files_for(request)
        meta = files.read_meta(file_id)
        files.delete(file_id)
        return {"ok": True, "id": file_id, "name": meta["name"]}

    @app.post("/files/{file_id}/duplicate")
    def duplicate_file(file_id: str, request: Request):      # a plain def: it reads no body, and is given a thread
        files = files_for(request)
        return {"file": summary(files.duplicate(file_id))}

    @app.get("/files/{file_id}/rows")
    def rows(file_id: str, request: Request, offset: int = 0, limit: int = 200, first: int = 0, count: int = 60):
        """A window of the data: `limit` cases from `offset`, and `count`
        variables from the one at position `first`. The Data view asks for
        a window at a time as the person scrolls, so only that much of the
        file is read (Files.read_window). Variables are asked for by
        position, not by name, so that no name from someone's data is ever
        part of an address (addresses are kept in request logs)."""
        files = files_for(request)
        meta = files.read_meta(file_id)
        names = [v["name"] for v in meta["variables"]]
        first = max(0, first)
        want = names[first: first + max(1, min(200, count))]
        offset = max(0, offset)
        limit = max(1, min(1000, limit))
        df = files.read_window(meta, want, offset, limit)
        return {"offset": offset, "total": meta["rows"], "cols": want, "rows": [[json_value(v) for v in row] for row in df.itertuples(index=False, name=None)]}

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
        if int(meta.get("rows") or 0) * len(names) <= quality.WHOLE:
            table = files.read_frame(meta)
        else:               # a very large file: a batch of variables at a time
            table = quality.Columns(names, meta["rows"], lambda wanted: files.read_frame(meta, list(wanted)))
        answer = quality.check(meta, table)
        files.write_check(file_id, answer)
        return {"check": answer}

    @app.get("/files/{file_id}/download")
    def download(file_id: str, request: Request, format: str = "csv", labels: int = 0):
        from .datasets import export_frame

        files = files_for(request)
        meta = files.read_meta(file_id)
        data, ctype, ext = export_frame(files.read_frame(meta), meta, format, bool(labels))
        name = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", meta["name"]).strip() or "data"
        return attachment(data, ctype, f"{name}.{ext}")

    @app.post("/files/{file_id}/transform")
    async def transform(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)

        def work():
            out = transforms.apply(files, file_id, str(data.get("op") or ""), data)
            out["file"] = describe(files, out.pop("meta"))
            return out
        return await run_in_threadpool(work)

    @app.post("/files/{file_id}/undo")
    def undo(file_id: str, request: Request):
        files = files_for(request)
        files.read_meta(file_id)
        meta = files.undo(file_id)
        return {"file": describe(files, meta), "say": "The last change was undone."}

    @app.post("/files/{file_id}/suggest")
    async def suggest(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)
        meta = files.read_meta(file_id)
        return {"suggestions": chooser.suggest(meta, str(data.get("goal") or ""), data.get("slots") or {})}

    # ------------------------------------------------------------ analyses and their output
    def stamp(result: dict, file_name: str | None = None) -> dict:
        """A result's id and time, and the Python script that works it out
        again (replay.py): what "Show the code" shows and a person can keep."""
        result["id"] = secrets.token_hex(6)
        result["at"] = iso()
        result["script"] = replay.script([result], file_name)
        return result

    @app.post("/files/{file_id}/run")
    async def run_on_file(file_id: str, request: Request):
        files = files_for(request)
        data = await body(request)

        def work():
            meta = files.read_meta(file_id)
            started = time.monotonic()
            result = stamp(run_procedure(str(data.get("procedure") or ""), data.get("spec") or {}, files, meta, keep=True), meta["name"])
            result["seconds"] = round(time.monotonic() - started, 2)
            if data.get("keep", True):
                items = files.read_output(file_id)
                items.append(result)
                files.write_output(file_id, items[-OUTPUT_LIMIT:])
            out = {"result": result}
            if result.get("saved"):                 # the analysis added variables: the page needs the file again
                out["file"] = describe(files, files.read_meta(file_id))
            return out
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

    @app.delete("/files/{file_id}/output")
    def clear_output(file_id: str, request: Request):
        files = files_for(request)
        files.read_meta(file_id)
        files.write_output(file_id, [])
        return {"ok": True}

    @app.delete("/files/{file_id}/output/{result_id}")
    def delete_result(file_id: str, result_id: str, request: Request):
        files = files_for(request)
        files.read_meta(file_id)
        items = files.read_output(file_id)
        left = [r for r in items if r.get("id") != result_id]
        if len(left) == len(items):
            raise Problem("That result has already gone.", 404)
        files.write_output(file_id, left)
        return {"ok": True}

    @app.post("/files/{file_id}/output/export")
    async def export_output(file_id: str, request: Request):
        """The output as Word, Excel, a web page or a Python script that works
        it out again. The page sends the charts it has drawn as PNG pictures
        (images: {"<result id>/<block>": data URL})."""
        files = files_for(request)
        data = await body(request)

        def work():
            meta = files.read_meta(file_id)
            items = files.read_output(file_id)
            only = data.get("only")
            if only:
                items = [r for r in items if r.get("id") == only]
            if not items:
                raise Problem("There is no output to download yet.")
            name = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", meta["name"]).strip() or "output"
            if data.get("format") in ("py", "pyzip"):
                title = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", items[0].get("title") or "").strip() if only else ""
                if data.get("format") == "pyzip":       # the script with the engine it runs on, to run anywhere
                    return attachment(replay.bundle(items, meta["name"], f"{name} {title or 'output'}"), "application/zip", f"{name} {title or 'output'}.zip")
                return attachment(replay.script(items, meta["name"]).encode("utf-8"), "text/x-python; charset=utf-8", f"{name} {title or 'output'}.py")
            images = {}
            sent = data.get("images") if isinstance(data.get("images"), dict) else {}
            for key, url in list(sent.items())[:300]:
                if isinstance(url, str) and url.startswith("data:image/png;base64,") and len(url) < 3_000_000:
                    try:
                        png = base64.b64decode(url.split(",", 1)[1], validate=True)
                    except (binascii.Error, ValueError):
                        continue
                    if png[:8] == b"\x89PNG\r\n\x1a\n":
                        images[str(key)] = png
            out, ctype, ext = exporting.export(items, meta, str(data.get("format") or "docx"), images)
            return attachment(out, ctype, f"{name} output.{ext}")
        return await run_in_threadpool(work)

    return app


def app_factory() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app()
