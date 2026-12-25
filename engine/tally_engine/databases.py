"""A table out of an SQLite database (.sqlite, .db), as survey apps, field
collection tools and Python keep their data in.

The file is opened for reading alone and as it stands, so nothing beside it
or in it is changed, even while another program has it open. Its tables and
its saved views can be opened; a view is a query somebody else wrote, so it
runs with SQLite's own safe functions only, and not for ever."""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

import pandas as pd

from . import memory, textfiles
from .readers import ReadError

HEADER = b"SQLite format 3\x00"
DAMAGED = "That database is damaged, or another program was in the middle of writing to it. Close that program and open the file again."
LONGEST = 120                       # seconds a view may take
ROWS = 50_000                       # read at a time, so the values are never all held twice
MOST_TABLES = 500
PLAIN = re.compile(r"-?(0|[1-9]\d{0,14})(\.\d+)?")      # a number written as a number is, and not a code such as 00077 or a long ID
EXACT = 2 ** 53                     # a whole number past this loses its last figures as a number of Tally's


def quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class Database:
    def __init__(self, path: str):
        with open(path, "rb") as f:
            head = f.read(20)
        if not head.startswith(HEADER):
            raise ReadError("That file is not an SQLite database, or it is encrypted. If it is another program's database, export the table as CSV from that program and open that.")
        self.unfinished = head[18:20] == b"\x02\x02" and Path(f"{path}-wal").is_file() and Path(f"{path}-wal").stat().st_size > 0
        self.db = sqlite3.connect(f"{Path(path).absolute().as_uri()}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        self.db.text_factory = lambda b: b.decode("utf-8", "replace")
        self.db.execute("PRAGMA trusted_schema = OFF")
        self._until = 0.0
        self.db.set_progress_handler(lambda: time.monotonic() > self._until, 100_000)
        self.kinds = self._look()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *_) -> None:
        self.db.close()

    def run(self, query: str) -> sqlite3.Cursor:
        self._until = time.monotonic() + LONGEST
        return self.db.execute(query)

    def _look(self) -> dict[str, str]:
        """Every table and view by name, without the ones SQLite keeps for itself."""
        kept = dict(self.run("SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite^_%' ESCAPE '^'").fetchall())
        shadows = {name for _, name, kind, *_ in self.run("PRAGMA table_list").fetchall() if kind == "shadow"}
        return {n: k for n, k in sorted(kept.items(), key=lambda x: (x[1], x[0].lower())) if n not in shadows}

    def columns(self, table: str) -> list[str]:
        return [c[1] for c in self.run(f"PRAGMA table_info({quoted(table)})").fetchall()]

    def size(self, table: str) -> int | None:
        """How many rows a table has. A view's would have to be worked out."""
        return None if self.kinds[table] == "view" else self.run(f"SELECT count(*) FROM {quoted(table)}").fetchone()[0]

    def holds(self) -> list[tuple[str, list[str], int | None, str]]:
        """What there is to open: each table's name, columns, rows and what to say of it first."""
        out = []
        for name in list(self.kinds)[:MOST_TABLES]:
            try:
                out.append((name, self.columns(name), self.size(name), "A saved query. " if self.kinds[name] == "view" else ""))
            except sqlite3.OperationalError:        # needs an extension, or draws on a table that is gone
                continue
            except sqlite3.DatabaseError:
                raise ReadError(DAMAGED)
        return out

    def read(self, table: str) -> tuple[pd.DataFrame, list[str]]:
        """One table, and what to say of what could not come with it."""
        view = self.kinds[table] == "view"
        held, room = 0, (memory.available() or memory.SMALLEST_UPLOAD * 4) // 3
        try:
            found = self.run(f"SELECT * FROM {quoted(table)}")
            names = _apart([str(c[0]) for c in found.description])
            parts, left = [], set()
            while rows := found.fetchmany(ROWS):
                if not view:                            # a table ends, but a saved query may not, however fast its rows come
                    self._until = time.monotonic() + LONGEST
                part = {}
                for name, values in zip(names, zip(*rows)):
                    kinds = set(map(type, values))              # a column of SQLite's can hold any mixture
                    if bytes in kinds:
                        left.add(name)
                    elif not kinds <= {int, float, type(None)}:
                        part[name] = pd.Series(values, dtype=object)
                    elif int in kinds and max(abs(v) for v in values if type(v) is int) > EXACT:
                        part[name] = pd.Series([None if v is None else str(v) for v in values], dtype=object)
                    else:
                        part[name] = pd.Series(values, dtype="float64")
                parts.append(pd.DataFrame(part, columns=names))
                if view:
                    held += int(parts[-1].memory_usage(deep=True).sum())
                    if held > room:
                        raise ReadError(f"“{table}” is a saved query with more rows than this computer has the memory for: it was stopped after {sum(map(len, parts)):,}. Open the tables it draws on instead.")
        except sqlite3.OperationalError as e:
            if "interrupted" in str(e):
                raise ReadError(f"“{table}” is a saved query that took more than {LONGEST // 60} minutes. Open the tables it draws on instead.")
            raise ReadError(f"“{table}” could not be read from that database: {str(e)[:200]}.")
        except sqlite3.DatabaseError:
            raise ReadError(DAMAGED)
        df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=names)
        nobody: list[str] = []
        for c in df.columns:                        # words in some rows and numbers in others, or an ID too long for a number: words throughout
            if df[c].dtype == object:
                df[c] = settle(c, pd.Series([_as_words(v) for v in df[c]], dtype=object), nobody)
        notes = textfiles.none_note(nobody)
        if left:
            df = df.drop(columns=list(left))
            many = [c for c in names if c in left]
            notes.append(f"{', '.join(many[:5])}{f' and {len(many) - 5} more' if len(many) > 5 else ''} {'holds' if len(many) == 1 else 'hold'} pictures or other files and not answers, so {'it is' if len(many) == 1 else 'they are'} left out.")
        if self.unfinished:
            notes.append("Another program has this database open, and its latest changes are not in the file yet. Close that program and open the file again to have them.")
        return df, notes


def settle(name: str, s: pd.Series, noughts: list[str]) -> pd.Series:
    """A column of words with those that mean "no answer" made missing. It is
    numbers if every other one is written as a number, as a table made from
    a CSV often holds them. If any is a code, all stay as they are."""
    if s.dtype != object or not s.notna().any():
        return s
    said = s.dropna().str.strip()
    none = said.isin(["", *textfiles.BLANKS, *textfiles.NONE])
    rest = said[~none]
    if len(rest) and rest.map(lambda v: bool(PLAIN.fullmatch(v))).all():
        numbers = pd.to_numeric(rest).astype("float64")
        out, nobody = numbers.reindex(s.index), said.isin(textfiles.NONE)
        if nobody.any() and textfiles.is_nobody(name, numbers):
            out[nobody.index[nobody]] = 0.0
            noughts.append(name)
        return out
    if len(rest) and pd.to_numeric(rest, errors="coerce").notna().all():
        return s.mask(s.index.isin(none.index[none]))
    return textfiles.settle(name, s, typed=True, noughts=noughts)


def _as_words(v) -> str | None:
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return str(v)
    return None if v != v else f"{v:.0f}" if v.is_integer() else repr(v)


def _apart(names: list[str]) -> list[str]:
    """Column names with no two alike, as a query can give."""
    out: list[str] = []
    for n in names:
        k, name = 2, n
        while name in out:
            name, k = f"{n}_{k}", k + 1
        out.append(name)
    return out
