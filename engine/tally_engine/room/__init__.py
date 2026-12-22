"""The sealed room's pieces, as the engine hands them out.

The room is a page of its own in a hidden frame of Tally's window, where a
plugin's code runs (plugins.py says why). Two things shut it in, and both are
the browser's, so nothing the plugin's Python does can undo them:

    sandbox           the page has no origin, so it cannot reach Tally's page,
                      its storage or the shell's commands
    the policy below  nothing in it can make a connection of any kind, or load
                      a script, a picture or a frame from anywhere

Blocking parts of Python would not do: ctypes reaches the browser from inside
it. The page and its headers are served here, not by the shell, so the app, the
development page and the tests all meet the same walls (../tests/test_room.py,
app/e2e/plugins.spec.ts).

Python for the room is Pyodide, an add-on a person downloads once (addons.py):
a folder called pyodide with Pyodide's own files and the wheels of the libraries
a plugin may ask for, as pyodide-lock.json lists them.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
NAME = "plugin-room"                        # the add-on's


def _hash(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


@lru_cache(maxsize=1)
def page() -> tuple[str, dict[str, str]]:
    """The room's page and the headers that shut it in. 'unsafe-eval' is for
    Pyodide, which needs it to load a library's compiled parts; blob: is for
    the worker and the parts the room is handed. Neither reaches outside."""
    script, worker = ((HERE / name).read_text(encoding="utf-8") for name in ("room.js", "worker.js"))
    html = f'<!doctype html><meta charset="utf-8"><title>Plugin</title><script type="text/plain" id="worker">{worker}</script><script>{script}</script>'
    policy = ["sandbox allow-scripts", "default-src 'none'", f"script-src {_hash(script)} 'unsafe-eval' blob:", "worker-src blob:", "connect-src 'none'", "base-uri 'none'", "form-action 'none'"]
    return html, {"Content-Security-Policy": "; ".join(policy), "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}


def folder(env=os.environ) -> Path | None:
    """Where the room's Python is, if it has been downloaded."""
    for place in str(env.get("TALLY_ADDONS_PATH") or "").split(os.pathsep):
        found = Path(place) / "pyodide"
        if place.strip() and all((found / name).is_file() for name in CORE):
            return found
    return None


@lru_cache(maxsize=4)
def _lock(path: str, _changed: int) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def lock(where: Path) -> dict:
    path = where / "pyodide-lock.json"
    return _lock(str(path), path.stat().st_mtime_ns)


def _plain(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parts(libraries: list[str], where: Path) -> list[str] | None:
    """The files the room needs for these libraries and all they depend on, or
    None when this download does not hold one of them."""
    packages = {_plain(k): v for k, v in lock(where)["packages"].items()}
    files, waiting, seen = list(CORE), [_plain(n) for n in libraries], set()
    while waiting:
        name = waiting.pop()
        if name in seen:
            continue
        seen.add(name)
        found = packages.get(name)
        if found is None or not (where / found["file_name"]).is_file():
            return None
        files.append(found["file_name"])
        waiting += [_plain(d) for d in found.get("depends") or []]
    return files


def part(name: str, where: Path) -> Path | None:
    """One of the room's files by its name, and nothing else on the disk."""
    known = name in CORE or any(p["file_name"] == name for p in lock(where)["packages"].values())
    return where / name if known and "/" not in name and "\\" not in name and (where / name).is_file() else None
