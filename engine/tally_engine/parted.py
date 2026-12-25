# SPDX-License-Identifier: Apache-2.0
"""Several tables in one text file, one under another with an empty line
between them, as reports from Zoom, Teams and many banks and shops have."""

from __future__ import annotations

import csv
import io
import itertools
import os
import re

from .layout import MOST, NOTE, blank, number

MOST_BYTES = 8_000_000          # a longer file is a table, and not a report
MOST_TABLES = 40
ON = " \u203a "                 # Sheet1 › Sales by region


# What stands in place of a figure for somebody who has none: Dan, absent
_NONE = re.compile(r"(was |is |not |did not |no |non|off |on )?(absent|away|sick|ill|sick leave|leave|left|withdr[ea]wn?|dropped( out)?|missing|missed|refused|excused|exempt|void|voided|cancell?ed|closed|pending|awaited|awaiting|late|"
                   r"tb[acd]|unknown|none|nil|null|na|n/?a|nd|applicable|available|known|recorded|given|measured|attended|answer(ed)?|show|response|data|result|score|test(ed)?|taken|sat|start(ed)?|finish(ed)?|complete[d]?|"
                   r"fail(ed)?|pass(ed)?|error|dn[sfc]|ds?q|disqualified|scr|ret(ired)?|trace|low|high|yes|no|y|n|x)[ .!?*]*", re.I)


def _is_date(c) -> bool:
    from .textfiles import DATE

    return isinstance(c, str) and bool(DATE.match(c))


def _word(c) -> bool:
    return isinstance(c, str) and not blank(c) and number(c) is None and not _is_date(c)


def _kinds(rows: list[list], width: int) -> list[bool | None]:
    """Of each column, whether it holds words and nothing else."""
    held = [[r[j] for r in rows[:200] if j < len(r) and not blank(r[j])] for j in range(width)]
    return [all(_word(c) for c in col) if col else None for col in held]


_FOR_ALL = re.compile(r"((grand |sub-?)?totals?|sum|count|n|averages?|mean|median|mode|min(imum)?|max(imum)?|lowest|highest|range|(std|standard|st\.?) ?dev(iation)?\.?|sd|variance)\W*", re.I)


def _pairs(rows: list[list]) -> list[list] | None:
    """The names and the answers of a list, Meeting, Team catch up over People, 14: one case on its side."""
    held = [[c for c in r if not blank(c)] for r in rows]
    if not 2 <= len(rows) <= 40 or any(not r or len(r) < 2 and i == 0 or blank(rows[i][0]) or not _word(r[0]) for i, r in enumerate(held)) or len({r[0].strip().casefold() for r in held}) < len(held):
        return None
    return [[r[0] for r in held], [r[1] if len(r) > 1 else None for r in held]]


def tables(rows: list[list]) -> list[tuple[str, int, int]]:
    """Each table in these rows: (its title or "", the row of its headings,
    the row after its last). None at all where it is one table with gaps in
    it: every part has to have headings of its own over other things. A list
    of names and answers over a table, or of totals under it, is one too."""
    full = [sum(not blank(c) for c in r) for r in rows]
    parts, title, found, lists = [], "", [], []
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
        two = first < end and max(full[first:end]) == 2
        if first == end or max(full[first:end]) < 2 or two and not _counts(rows[first:end]):              # a title by itself, a note, or a list such as Meeting, Team catch up
            if two and _pairs(rows[first:end]):
                lists.append((said[-1] if said else title, first, end))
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
    if len(found) == 1 and lists:
        _, first, end, heads, _ = found[0]
        wide, by = len(rows[first]), [r[0] for r in rows[first + 1:end]]
        over = [x for x in lists if x[2] <= first and max(map(len, rows[x[1]:x[2]])) < wide]              # lined up with the table it is above, it is read as its title
        under = [x for x in lists if x[1] >= end and len(heads) > 2 and all(_FOR_ALL.fullmatch(r[0].strip()) for r in rows[x[1]:x[2]]) and not any(isinstance(b, str) and _FOR_ALL.fullmatch(b.strip()) for b in by)]
        return sorted([found[0][:3], *over, *under], key=lambda x: x[1]) if len(over) + len(under) == len(lists) else []
    if not 2 <= len(found) <= MOST_TABLES or len({f[3] for f in found}) < len(found):
        return []
    # Dan, absent after a gap is a case, where the columns go on holding what they did. With a
    # title over it, words over two columns of figures, or one that is not said of somebody with none, it is headings.
    named = lambda t: t[4].count(False) > 1 or any(k is False and j < len(rows[t[1]]) and _word(c := rows[t[1]][j]) and c.strip()[:1].isupper() and not _NONE.fullmatch(c.strip()) for j, k in enumerate(t[4]))
    if any(not b[0] and not named(b) and len(a[3]) == len(b[3]) and all(x is None or y is None or x == y for x, y in zip(a[4], b[4])) for a, b in itertools.pairwise(found)):
        return []
    return [f[:3] for f in found]


def _counts(rows: list[list]) -> bool:
    """Whether two columns are a table and no list: Site, Count over Leeds, 4 and York, 5."""
    body = [r for r in rows[1:] if len(r) > 1]
    return len(rows) > 2 and len(body) == len(rows) - 1 and len(rows[0]) > 1 and _word(rows[0][0]) and _word(rows[0][1]) and all(_word(r[0]) and number(r[1]) is not None for r in body) and not _FOR_ALL.fullmatch(rows[0][0].strip())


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
    found = tables(rows)
    return [(title, rows[first:end] if not on_its_side(rows, found, first, end) else _pairs(rows[first:end])) for title, first, end in found] or beside(rows)


def on_its_side(rows: list[list], found: list[tuple[str, int, int]], first: int, end: int) -> bool:
    """Whether one of the tables found is a list of names and answers."""
    full = lambda a, z: max(sum(not blank(c) for c in r) for r in rows[a:z])
    return full(first, end) == 2 and not _counts(rows[first:end]) and _pairs(rows[first:end]) is not None and any(full(a, z) > 2 or _counts(rows[a:z]) for _, a, z in found)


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
            if on_its_side(rows, found, first, end):
                held = _pairs(rows[first:end])
                out[name] = (_written(held), held[0], 1)
                continue
            begin = ends[first - 1] if first else 0
            out[name] = ("".join(io.StringIO(text, newline="").readlines()[begin:ends[end - 1]]), [c for c in rows[first] if not blank(c)], end - first - 1)
        return out
    return None


def note(use: str, held: dict[str, tuple[str, list[str], int]]) -> str:
    """What to say of the tables that were not opened."""
    others = [f"“{n}” ({rows:,} {'row' if rows == 1 else 'rows'} of {', '.join(heads[:3])}{' and more' if len(heads) > 3 else ''})" for n, (_, heads, rows) in held.items() if n != use]
    return f"This file holds {len(held)} tables. This is “{use}”. Left out: {'; '.join(others[:4])}{f' and {len(others) - 4} more' if len(others) > 4 else ''}."
