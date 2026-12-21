r"""Where data files are kept: a folder on the person's own disk.

Layout inside the folder:

  files/<id>/data-<tag>.parquet
                            the data, one column per variable, under a
                            new name at each save (so a read never stands
                            in a save's way); the description names it
  files/<id>/meta.json      its name, variables, labels, weight, filter
                            and dates
  files/<id>/output.json    the results run on it
  files/<id>/check.json     the data check's last answer
  files/<id>/undo/...       the description, and the data if it changed,
                            as they were before the last change
  staging/<upload id>/...   a file on its way in; cleared at each start

The folder is TALLY_DATA_DIR when the shell sets it, and otherwise the
system's usual place for an application's data (platformdirs):

  Windows   %LOCALAPPDATA%\Tally\engine
  macOS     ~/Library/Application Support/Tally/engine
  Linux     ~/.local/share/Tally/engine  ($XDG_DATA_HOME if set)

Nothing is deleted behind the person's back: a file stays until they
delete it. Every write goes to a ".part" file first and is then moved into
place, so a crash mid-write leaves the old copy whole.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import stat
from pathlib import Path

KEY_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._/-]*$")


def _umask() -> int:
    old = os.umask(0)
    os.umask(old)
    return old


UMASK = _umask()        # read once, at start-up: setting it is not safe while other threads make files


def give_mode(tmp: str, target: str) -> None:
    """Before a file written aside is moved over target (#257): give it the
    mode a file saved there would have. mkstemp makes every file readable
    by its owner alone, so a report or project saved to a shared or synced
    folder could be opened by nobody else, and saving over a file took
    away what others could do with it. An existing file keeps its mode; a
    new one gets the person's usual (0o666 less the umask). Windows keeps
    no such modes."""
    if os.name == "nt":
        return
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode)
    except FileNotFoundError:
        mode = 0o666 & ~UMASK
    os.chmod(tmp, mode)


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

    def write_with(self, key: str, fill) -> int:
        """Write a file by handing fill() a path to write it to, so a large
        file goes straight to disk and is never held in memory as bytes.
        Moved into place once whole; gives its size."""
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        try:
            fill(str(tmp))
            size = tmp.stat().st_size
            tmp.replace(p)
        finally:
            tmp.unlink(missing_ok=True)
        return size

    def keep_copy(self, src: str, dst: str) -> bool:
        """dst becomes a copy of src as it is now, without reading it: a
        second name for the same file where the disk allows (a hard link,
        which costs nothing; src is only ever replaced, never changed in
        place, so the two stay apart), and a copy where it does not."""
        a, b = self._path(src), self._path(dst)
        if not a.is_file():
            return False
        b.parent.mkdir(parents=True, exist_ok=True)
        b.unlink(missing_ok=True)
        try:
            os.link(a, b)
        except OSError:
            tmp = b.with_name(b.name + ".part")
            shutil.copyfile(a, tmp)
            tmp.replace(b)
        return True

    def local_path(self, key: str) -> Path:
        """Where the file is on disk, to read it in place."""
        return self._path(key)

    def copy_into(self, key: str, out) -> None:
        """The file's bytes written to an open file, a piece at a time."""
        with open(self._path(key), "rb") as f:
            shutil.copyfileobj(f, out, 1024 * 1024)

    def move(self, src: str, dst: str) -> bool:
        a, b = self._path(src), self._path(dst)
        if not a.is_file():
            return False
        b.parent.mkdir(parents=True, exist_ok=True)
        os.replace(a, b)
        return True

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
    """The store this process uses: TALLY_DATA_DIR, or the system's place
    for an application's data."""
    return LocalStore(data_dir())


def data_dir() -> Path:
    folder = os.environ.get("TALLY_DATA_DIR")
    if folder:
        return Path(folder)
    from platformdirs import user_data_dir

    return Path(user_data_dir("Tally", appauthor=False)) / "engine"
