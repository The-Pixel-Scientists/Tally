r"""Where data files are kept: a folder on the person's own disk.

Layout inside the folder:

  files/<id>/data-<tag>.parquet
                            the data, one column per variable, under a
                            new name at each save (so a read never stands
                            in a save's way); the description names it
  files/<id>/meta.json      its name, variables, labels, weight, filter
                            and dates
  files/<id>/output.json    the results run on it
  files/<id>/removed.json   the last few taken out of them, for Undo; gone a day later
  files/<id>/rerun.json     results as they were before they were last run again, for Undo; gone a day later
  files/<id>/check.json     the data check's last answer
  files/<id>/undo/...       the description, and the data if it changed,
                            as they were before the last change
  files/<id>/redo/...       the same as they were before an undo; gone at
                            the next change
  removed/<id>/...          a file the person removed, whole, with gone.json
                            saying when; deleted a week later, or when
                            they say so
  staging/<upload id>/...   a file on its way in; cleared at each start
  locks/...                 empty files, held while something is changed, so
                            that two changes at once take turns (hold)

The folder is TALLY_DATA_DIR when the shell sets it, and otherwise the
system's usual place for an application's data (platformdirs):

  Windows   %LOCALAPPDATA%\Tally\engine
  macOS     ~/Library/Application Support/Tally/engine
  Linux     ~/.local/share/Tally/engine  ($XDG_DATA_HOME if set)

Nothing is deleted behind the person's back: a file stays until they
remove it. Every write goes to a ".part" file of its own first and is then
moved into place, so a crash mid-write leaves the old copy whole, and two
writes at once leave one or the other and never a mixture. It is put on the
disk itself before it is moved (settle), so a power cut does no more.
"""

from __future__ import annotations

import datetime as dt
import errno
import hashlib
import os
import re
import secrets
import shutil
import stat
import threading
import time
from contextlib import contextmanager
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


def settle(f) -> None:
    """Everything written to the open file f put on the disk itself, before
    the file takes the place of another. Without it a power cut soon after
    can leave an empty file under the old one's name. A disk that has no
    such thing (some network folders) is taken at its word."""
    f.flush()
    try:
        os.fsync(f.fileno())
    except OSError as e:
        if e.errno not in (errno.EINVAL, errno.ENOTSUP, errno.ENOSYS):
            raise


def check_key(key: str) -> str:
    if not isinstance(key, str) or not KEY_RE.match(key) or any(p in ("", ".", "..") for p in key.split("/")):
        raise ValueError(f"bad storage key: {key!r}")
    return key


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def part(p: Path) -> Path:
    """Where a write is made ready before it is moved to p: a name no other
    write has."""
    return p.with_name(f"{p.name}.{secrets.token_hex(4)}.part")


def _patiently(do):
    """do() to a file that something else may have open, or be moving into
    place, at this moment. Windows refuses then, so there it is tried again
    for a second."""
    for left in range(50 if os.name == "nt" else 1, 0, -1):
        try:
            return do()
        except PermissionError:
            if left == 1:
                raise
            time.sleep(0.02)


def without_prefix(path: str) -> str:
    """A Windows path as it is usually written. Python's resolve() asks
    Windows for a file's path twice, and when the file is replaced between
    the two it leaves the \\\\?\\ that Windows put in front."""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    return path[4:] if path.startswith("\\\\?\\") else path


class Busy(Exception):
    """Something else is still changing what was asked for."""


LOCKS = 64              # lock files of each kind; two files of a person's may share one, and then only wait for each other
STALE_PART = 24 * 3600  # seconds after which a ".part" file is what a crash left behind


def _try_lock(f) -> bool:
    """Whether this process now holds the open file f against every other."""
    try:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        return False
    return True


def _unlock(f) -> None:
    if os.name == "nt":
        import msvcrt

        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(f, fcntl.LOCK_UN)


class LocalStore:
    kind = "local"

    def __init__(self, folder: str | os.PathLike):
        self.dir = Path(folder).resolve()
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
        except OSError:         # the engine starts all the same, and says so when it is asked to keep something (saving.py)
            pass
        self._turns = [threading.RLock() for _ in range(2 * LOCKS)]
        self._held = [0] * 2 * LOCKS        # how many times over the thread that has the turn has taken it

    @contextmanager
    def hold(self, name: str, wait: float = 600, quick: bool = False):
        """Take turns: one holder of this name at a time, among this
        process's threads and among the processes that share the folder
        (the engine, and the assistant's server beside it). The same thread
        may take it again inside. Never take a second name inside a first,
        but for a quick one inside one that is not.
        quick: held for moments only, and so never made to wait behind one
        that is not. Raises Busy when the turn has not come within wait
        seconds."""
        i = int(hashlib.sha256(name.encode("utf-8")).hexdigest(), 16) % LOCKS + (LOCKS if quick else 0)
        until = time.monotonic() + wait
        if not self._turns[i].acquire(timeout=wait):
            raise Busy(name)
        f = None
        try:
            if not self._held[i]:
                p = self._path(f"locks/{i:03d}")
                try:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    f = open(p, "a+b")
                    while not _try_lock(f):
                        if time.monotonic() >= until:
                            f.close()
                            raise Busy(name)
                        time.sleep(0.02)
                except OSError:         # a disk with no locks (some network folders), or one with no room for them: turns are kept within this process only
                    if f is not None:
                        f.close()
                    f = None
            self._held[i] += 1
            try:
                yield
            finally:
                self._held[i] -= 1
        finally:
            if f is not None and not f.closed:
                try:
                    _unlock(f)
                finally:
                    f.close()
            self._turns[i].release()

    def clear_parts(self) -> None:
        """What writes cut short by a crash left behind, and results taken
        out of a Report, or run again, too long ago for Undo to be on offer still."""
        for p in [*self.dir.rglob("*.part"), *self.dir.glob("files/*/removed.json"), *self.dir.glob("files/*/rerun.json")]:
            try:
                if time.time() - p.stat().st_mtime > STALE_PART:
                    p.unlink()
            except OSError:
                pass

    def _path(self, key: str) -> Path:
        p = (self.dir / check_key(key)).resolve()
        if os.name == "nt":
            p = Path(without_prefix(str(p)))
        if p != self.dir and self.dir not in p.parents:
            raise ValueError("key escapes the store")
        return p

    def read(self, key: str) -> bytes | None:
        p = self._path(key)
        return _patiently(lambda: p.read_bytes() if p.is_file() else None)

    def write(self, key: str, data: bytes, content_type: str | None = None) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = part(p)
        try:
            with open(tmp, "wb") as f:
                f.write(data)
                settle(f)
            _patiently(lambda: tmp.replace(p))
        finally:
            tmp.unlink(missing_ok=True)

    def size(self, key: str) -> int | None:
        p = self._path(key)
        return p.stat().st_size if p.is_file() else None

    def changed(self, key: str) -> dt.datetime:
        """When a file or folder was last written to; now, if it is not there."""
        try:
            return dt.datetime.fromtimestamp(self._path(key).stat().st_mtime, dt.timezone.utc)
        except OSError:
            return dt.datetime.now(dt.timezone.utc)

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
        tmp = part(p)
        try:
            fill(str(tmp))
            with open(tmp, "r+b") as f:
                settle(f)
            size = tmp.stat().st_size
            _patiently(lambda: tmp.replace(p))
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
            tmp = part(b)
            try:
                shutil.copyfile(a, tmp)
                _patiently(lambda: tmp.replace(b))
            finally:
                tmp.unlink(missing_ok=True)
        return True

    def move_folder(self, src: str, dst: str) -> None:
        """A folder and all in it, to another place in the store."""
        a, b = self._path(src), self._path(dst)
        if not a.is_dir():
            return
        b.parent.mkdir(parents=True, exist_ok=True)
        try:
            _patiently(lambda: a.rename(b))
        except PermissionError:         # Windows, while something in it is being read: all of it is copied, and what can go goes
            for key in self.list(src):
                self.keep_copy(key, dst + key[len(src):])
            self.delete_prefix(src)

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
