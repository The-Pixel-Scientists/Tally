# SPDX-License-Identifier: Apache-2.0
"""Several tables in one text file, one under another with an empty line
between them, as reports from Zoom, Teams and many banks and shops have."""

from __future__ import annotations

import csv
import io
import itertools
import os

from .layout import MOST, NOTE, blank, number

MOST_BYTES = 8_000_000          # a longer file is a table, and not a report
MOST_TABLES = 40
ON = " \u203a "                 # Sheet1 › Sales by region


def _is_date(c) -> bool:
    from .textfiles import DATE

    return isinstance(c, str) and bool(DATE.match(c))


def _word(c) -> bool:
    return isinstance(c, str) and not blank(c) and number(c) is None and not _is_date(c)


def _kinds(rows: list[list], width: int) -> list[bool | None]:
    """Of each column, whether it holds words and nothing else."""
    held = [[r[j] for r in rows[:200] if j < len(r) and not blank(r[j])] for j in range(width)]
    return [all(_word(c) for c in col) if col else None for col in held]


def tables(rows: list[list]) -> list[tuple[str, int, int]]:
    """Each table in these rows: (its title or "", the row of its headings,
    the row after its last). None at all where it is one table with gaps in
    it: every part has to have headings of its own over other things."""
    full = [sum(not blank(c) for c in r) for r in rows]
    parts, title, found = [], "", []
    for some, at in itertools.groupby(range(len(rows)), lambda i: full[i] > 0):
        if some:
            at = list(at)
            parts.append((at[0], at[-1] + 1))
    if len(parts) < 2 or len(parts) > 3 * MOST_TABLES:
        return []
    for first, end in parts:
        said = []
        while first < end and full[first] == 1:
            said.append(next(str(c).strip() for c in rows[first] if not blank(c)))
            first += 1
        if first == end or max(full[first:end]) <= 2:              # a title by itself, a note, or a list such as Meeting, Team catch up
            title = said[-1] if said and not NOTE.match(said[-1]) else rows[first][0].strip() if first < end and end - first == 1 and full[first] == 1 else title if first < end else ""
            continue
        heads = [c for c in rows[first] if not blank(c)]
        body = [r for r in rows[first + 1:end]]
        width = max(map(len, rows[first:end]))
        if not body or not all(_word(c) for c in heads) or len({c.strip().casefold() for c in heads}) < len(heads) or len(heads) < sorted(full[first + 1:end])[len(body) // 2]:
            return []
        kinds = _kinds(body, width)
        if all(k is not False for k in kinds) or any(str(r[j]).strip().casefold() == str(rows[first][j]).strip().casefold() for r in body for j in range(min(len(r), len(rows[first]))) if not blank(r[j])):
            return []                                              # nothing tells its headings from answers, or they are answers too
        found.append((said[-1] if said else title, first, end, tuple(h.strip().casefold() for h in heads), kinds))
        title = ""
    if not 2 <= len(found) <= MOST_TABLES or len({f[3] for f in found}) < len(found):
        return []
    # Dan, absent after a gap is a case, where the columns go on holding what they did. With a
    # title over it, or words over two columns of figures, it is headings.
    if any(not b[0] and b[4].count(False) < 2 and len(a[3]) == len(b[3]) and all(x is None or y is None or x == y for x, y in zip(a[4], b[4])) for a, b in itertools.pairwise(found)):
        return []
    return [f[:3] for f in found]


def beside(rows: list[list]) -> list[tuple[str, list[list]]]:
    """Tables side by side with an empty column between them: (its title or
    "", its rows from its headings on). None where it may be one table with a
    gap down it: they have to end in different rows, or say a heading again."""
    width = max(map(len, rows), default=0)
    if not 4 <= width <= 500 or len(rows) < 4:
        return []
    held = [any(j < len(r) and not blank(r[j]) for r in rows) for j in range(width)]
    found, ends = [], []
    for some, at in itertools.groupby(range(width), lambda j: held[j]):
        if not some:
            continue
        at = list(at)
        mine = [[r[j] if j < len(r) else None for j in at] for r in rows]
        full = [sum(not blank(c) for c in r) for r in mine]
        while full and not full[-1]:
            mine.pop(), full.pop()
        first, title = next(i for i, n in enumerate(full) if n), ""
        while first < len(mine) - 1 and full[first] <= 1 and len(at) > 1:
            title = next((str(c).strip() for c in mine[first] if not blank(c)), title)
            first += 1
        heads, body = mine[first], mine[first + 1:]
        if len(at) < 2 or len(body) < 2 or 0 in full[first:] or not all(_word(c) for c in heads) or len({c.strip().casefold() for c in heads}) < len(heads) or all(k is not False for k in _kinds(body, len(at))):
            return []
        by = [str(r[0]).strip().casefold() for r in body if not blank(r[0]) and number(r[0]) is None]
        if len(by) < len(body) or len(set(by)) < len(by):            # each says what its own rows are; Score and Rank of the people further left do not
            return []
        found.append((title, mine[first:]))
        ends.append((first, len(mine)))
    said = [c.strip().casefold() for _, r in found for c in r[0]]
    return found if 2 <= len(found) <= MOST_TABLES and (len(set(ends)) > 1 or len(set(said)) < len(said)) else []


def apart(rows: list[list]) -> list[tuple[str, list[list]]]:
    """The tables in these rows, whichever way they lie: (title, rows from the headings on)."""
    return [(title, rows[first:end]) for title, first, end in tables(rows)] or beside(rows)


def _short(said: str) -> str:
    return said if len(said) <= 60 else said[:59].rstrip() + "…"


def names(titles: list[str]) -> list[str]:
    """What each table is called: by its title, or its place in the file."""
    out: list[str] = []
    for i, title in enumerate(titles, 1):
        name = _short(title) or f"Table {i}"
        out.append(name if name not in out else f"{name} ({i})")
    return out


def _written(rows: list[list]) -> str:
    out = io.StringIO(newline="")
    csv.writer(out).writerows(rows)
    return out.getvalue()


def in_text(path: str, encoding) -> dict[str, tuple[str, list[str], int]] | None:
    """The tables of a text file by their names: (its text, its headings, how
    many rows are under them). None where it holds one. encoding: gives how
    the file's letters are written."""
    if os.path.getsize(path) > MOST_BYTES:
        return None
    with open(path, encoding=encoding(path)[0], newline="") as f:
        text = f.read()
    lines = text.splitlines(keepends=True)
    gap = any(not line.strip(" \t,;\r\n\"") for line in lines[1:-1])
    side = len(lines) <= MOST and any(two in line for line in lines[:3] for two in (",,", ";;", "\t\t"))
    if not gap and not side:
        return None
    for sep in ("\t", ",", ";"):
        if sep not in text:
            continue
        rows, ends = [], []
        try:
            read = csv.reader(io.StringIO(text, newline=""), delimiter=sep)
            for row in read:
                rows.append(row)
                ends.append(read.line_num)
        except csv.Error:
            continue
        if not (found := tables(rows) if gap else []):
            if not (found := beside(rows) if side else []):
                continue
            return {name: (_written(held), [c for c in held[0] if not blank(c)], len(held) - 1) for name, (_, held) in zip(names([t for t, _ in found]), found)}
        out: dict[str, tuple[str, list[str], int]] = {}
        for name, (_, first, end) in zip(names([t for t, _, _ in found]), found):
            begin = ends[first - 1] if first else 0
            out[name] = ("".join(io.StringIO(text, newline="").readlines()[begin:ends[end - 1]]), [c for c in rows[first] if not blank(c)], end - first - 1)
        return out
    return None


def note(use: str, held: dict[str, tuple[str, list[str], int]]) -> str:
    """What to say of the tables that were not opened."""
    others = [f"“{n}” ({rows:,} {'row' if rows == 1 else 'rows'} of {', '.join(heads[:3])}{' and more' if len(heads) > 3 else ''})" for n, (_, heads, rows) in held.items() if n != use]
    return f"This file holds {len(held)} tables. This is “{use}”. Left out: {'; '.join(others[:4])}{f' and {len(others) - 4} more' if len(others) > 4 else ''}."
