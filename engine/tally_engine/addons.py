"""Parts of Tally a person installs only if they want them (issue #137).

The desktop shell starts the engine with TALLY_ADDONS_PATH: folders,
separated as the system separates paths (":" or ";"), each of which may
hold one add-on as its wheel installs it (for DuckDB: duckdb/, the compiled
_duckdb module and the rest, with addon.json). A folder that is not there
yet is passed over. The engine runs with python -I, which ignores
PYTHONPATH, so it puts these folders on sys.path itself, once, at start-up:
the shell restarts the engine after an add-on is installed or removed.

The sealed room's Python (room/, a folder holding pyodide/) comes the same
way but runs in the window, not here, so its folder is left off sys.path.

Nothing here imports an add-on. Whatever uses one imports it only when a
step needs it, so an engine without it starts as fast as before.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from importlib import metadata

KNOWN = ("duckdb",)


def load(env=os.environ) -> list[str]:
    """Put the add-on folders that exist at the front of sys.path. Gives
    the folders added."""
    added = []
    for folder in reversed([f for f in str(env.get("TALLY_ADDONS_PATH") or "").split(os.pathsep) if f.strip()]):
        folder = os.path.abspath(folder)
        if os.path.isdir(folder) and folder not in sys.path and not os.path.isdir(os.path.join(folder, "pyodide")):
            sys.path.insert(0, folder)
            added.insert(0, folder)
    if added:
        importlib.invalidate_caches()
    return added


def installed() -> dict[str, str | None]:
    """Each add-on Tally knows, with its version, or None where it is not
    installed: for the shell to see that an install worked."""
    out: dict[str, str | None] = {}
    for name in KNOWN:
        if importlib.util.find_spec(name) is None:
            out[name] = None
            continue
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = "unknown"
    return out
