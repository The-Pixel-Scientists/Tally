"""Where data files are kept: a folder on disk.

Layout inside the store:

  staging/<upload id>/file                 an upload on its way in
  users/<person>/files/<id>/data.parquet   the data, one column per variable
  users/<person>/files/<id>/meta.json      its name, variables, labels, weight,
                                           filter and dates
  users/<person>/files/<id>/output.json    the results run on it

The per-person folders and the 30-day rule came with the web version this
engine was adopted from; issue #5 replaces them with one person's own
folder and no deletion rule.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
from pathlib import Path

KEY_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._/-]*$")


def check_key(key: str) -> str:
    if not isinstance(key, str) or not KEY_RE.match(key) or any(p in ("", ".", "..") for p in key.split("/")):
        raise ValueError(f"bad storage key: {key!r}")
    return key


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class LocalStore:
    kind = "local"

    def __init__(self, folder: str | os.PathLike):
        self.dir = Path(folder).resolve()
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.dir / check_key(key)).resolve()
        if p != self.dir and self.dir not in p.parents:
            raise ValueError("key escapes the store")
        return p

    def read(self, key: str) -> bytes | None:
        p = self._path(key)
        return p.read_bytes() if p.is_file() else None

    def write(self, key: str, data: bytes, content_type: str | None = None) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        tmp.write_bytes(data)
        tmp.replace(p)

    def size(self, key: str) -> int | None:
        p = self._path(key)
        return p.stat().st_size if p.is_file() else None

    def list(self, prefix: str) -> list[str]:
        base = self._path(prefix.rstrip("/")) if prefix.strip("/") else self.dir
        if not base.is_dir():
            return []
        return sorted(str(p.relative_to(self.dir)).replace(os.sep, "/") for p in base.rglob("*") if p.is_file() and not p.name.endswith(".part"))

    def delete_prefix(self, prefix: str) -> None:
        p = self._path(prefix.rstrip("/"))
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.is_file():
            p.unlink()

    def touch_prefix(self, prefix: str) -> None:
        """Nothing to do on disk: the 30 days are counted from meta.json."""

    def download_to(self, key: str, path: str) -> bool:
        p = self._path(key)
        if not p.is_file():
            return False
        shutil.copyfile(p, path)
        return True

    # One piece of an upload, sent in order.
    def write_at(self, key: str, data: bytes, offset: int) -> int:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        have = p.stat().st_size if p.is_file() else 0
        if offset > have:
            raise ValueError("a piece is missing before this one")
        with open(p, "r+b" if p.is_file() else "wb") as f:
            f.seek(offset)
            f.truncate()
            f.write(data)
        return offset + len(data)


def create_store():
    """The store this process uses: STATS_DIR, or a folder beside the code
    for a run from a checkout."""
    folder = os.environ.get("STATS_DIR")
    if folder:
        return LocalStore(folder)
    return LocalStore(Path(__file__).resolve().parent.parent / ".stats")
