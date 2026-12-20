"""How the desktop shell starts the engine: python -m tally_engine.

The shell picks a free port and a new token at each launch and passes them
in the environment:

  TALLY_ENGINE_HOST    where to listen: 127.0.0.1 (the default). Only an
                       address on this machine is accepted.
  TALLY_ENGINE_PORT    the port the shell picked
  TALLY_ENGINE_TOKEN   at least 32 characters; every request must carry it
                       as "Authorization: Bearer <token>"
  TALLY_DATA_DIR       optional: the folder the person's files are kept in
                       (storage.py has the default)
  TALLY_ADDONS_PATH    optional: folders that may each hold an add-on, such
                       as DuckDB for very large files (addons.py)
  TALLY_DUCKDB         optional: "never" keeps every step in pandas, "always"
                       sends DuckDB every step it can take (duck.py);
                       left out, only steps on very large files go to it

The engine stops when its standard input closes, so it goes when the shell
goes, even if the shell was killed and could not stop it. The shell keeps
the engine's standard input open and never writes to it. To cancel a long
analysis, the shell stops the process and starts another.
"""

from __future__ import annotations

import os
import sys
import threading

LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _exit_when_stdin_closes() -> None:
    try:
        while sys.stdin.buffer.read(4096):
            pass
    except (OSError, ValueError):
        pass
    os._exit(0)


def settings(env=os.environ) -> tuple[str, int, str]:
    """The launch's host, port and token, or SystemExit saying what is wrong."""
    host = env.get("TALLY_ENGINE_HOST", "127.0.0.1")
    if host not in LOOPBACK:
        raise SystemExit("TALLY_ENGINE_HOST must be an address on this machine (127.0.0.1).")
    try:
        port = int(env.get("TALLY_ENGINE_PORT", ""))
    except ValueError:
        raise SystemExit("Set TALLY_ENGINE_PORT to the port to listen on.") from None
    if not 1 <= port <= 65535:
        raise SystemExit("TALLY_ENGINE_PORT must be between 1 and 65535.")
    token = env.get("TALLY_ENGINE_TOKEN", "")
    if len(token) < 32:
        raise SystemExit("Set TALLY_ENGINE_TOKEN to a secret of at least 32 characters.")
    return host, port, token


def main() -> None:
    host, port, token = settings()
    from . import addons

    addons.load()
    import uvicorn

    from .app import create_app

    if sys.stdin is not None:
        threading.Thread(target=_exit_when_stdin_closes, name="stdin-watch", daemon=True).start()
    app = create_app(token=token, port=port)
    # No access log: a request's address can carry a file's id, and the
    # engine logs nothing about what a person is working on.
    uvicorn.run(app, host=host, port=port, log_level="warning", access_log=False, server_header=False, date_header=False)


if __name__ == "__main__":
    main()
