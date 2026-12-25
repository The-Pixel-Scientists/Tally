# SPDX-License-Identifier: Apache-2.0
"""A .zip file of parts of one table: an export for each month, school or
year, all with the same headings. They can be opened together, as the sheets
of a workbook can (sheets.py)."""

from __future__ import annotations

import os
import tempfile
import zipfile

import pandas as pd

from . import memory, readers, sheets
from .datasets import MOST_ROWS_TOGETHER, MOST_TOGETHER, Problem, as_written, read_upload

TEXT = ("csv", "tsv", "txt")
A_LOOK = 1 << 16                    # of a text file, enough for its headings
SMALL_BOOKS = 10_000_000            # bytes of workbooks that are read to see their headings


def _ending(name: str) -> str:
    return name.rpartition(".")[2].lower()


def _headings(path: str, name: str, part: zipfile.ZipInfo, place: str) -> list:
    """The names of a file's columns: none where it holds several tables, or cannot be read."""
    to = os.path.join(place, f"look.{_ending(name)}")
    try:
        if _ending(name) in TEXT:
            with zipfile.ZipFile(path) as z, z.open(part) as f:
                start = f.read(A_LOOK)
            with open(to, "wb") as out:
                out.write(start if len(start) < A_LOOK else start[:start.rfind(b"\n") + 1] or start)
        else:
            readers.unpack(path, part, to)
        return list(read_upload(to, name)[0].columns)
    except (Problem, readers.ReadError, *readers.UNREADABLE):
        return []


def alike(path: str, held: dict[str, zipfile.ZipInfo]) -> list[str]:
    """The files of a .zip with the same headings, by name: none where they
    differ, or are more than this computer can hold at once."""
    of = {n: i for n, i in held.items() if _ending(n) in TEXT}
    books = {n: i for n, i in held.items() if _ending(n) in readers.BOOKS}
    if sum(i.file_size for i in books.values()) <= SMALL_BOOKS:
        of |= books
    if not 2 <= len(of) <= MOST_TOGETHER or sum(memory.needed(i.file_size, _ending(n)) for n, i in of.items()) > (memory.available() or 0) / 2:
        return []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        same = sheets.alike([(n, _headings(path, n, i, place)) for n, i in of.items()], files=True)
    parts = [n for n in same if not sheets._NOT_A_PART.fullmatch(n.rpartition("/")[2].rpartition(".")[0])]
    return parts if len(parts) > 1 else []


def offered(names: list[str], every: bool) -> dict:
    """The choice to open them together, beside each by itself."""
    label = "Both files together" if every and len(names) == 2 else f"{'All ' if every else ''}{len(names):,} files together"
    return {"name": sheets.TOGETHER, "group": "", "label": label, "rows": None, "current": None, "history": False,
            "about": f"{sheets._some(names)} have the same headings, so they can be one file, with a variable that says which file each row is from."}


def together(path: str, held: dict[str, zipfile.ZipInfo], names: list[str]) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """Those files one under another, as read_upload gives a file."""
    stems = [n.rpartition(".")[0].replace("/", " ") for n in names]
    short = dict(zip(names, sheets.told_apart(stems) if len(set(stems)) == len(stems) else names))
    read = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        for n in sorted(names, key=lambda n: sheets.in_turn(short[n])):
            to = os.path.join(place, f"part.{_ending(n)}")
            readers.unpack(path, held[n], to)
            df, known, details = read_upload(to, n)
            read.append((short[n], df, known, list(details.get("notes") or [])))
    if sum(len(df) for _, df, _, _ in read) > MOST_ROWS_TOGETHER:
        raise Problem(f"Together those files have more than {MOST_ROWS_TOGETHER:,} rows. Open them one at a time.")
    kinds: dict[str, set[str]] = {}
    for _, df, _, _ in read:
        for c in df.columns:
            if df[c].notna().any():
                kinds.setdefault(sheets._plain(c), set()).add("number" if pd.api.types.is_numeric_dtype(df[c]) else "date" if pd.api.types.is_datetime64_any_dtype(df[c]) else "text")
    for _, df, _, _ in read:
        for c in df.columns:
            if len(kinds.get(sheets._plain(c), ())) > 1:                # numbers here and words there: words, for the data check to speak of
                df[c] = as_written(df[c])
    df, known, notes = sheets.together(read, [n for n in held if n not in names], "File")
    return df, known, {"format": f"{len(names):,} files", "notes": notes, "table": sheets.TOGETHER}
