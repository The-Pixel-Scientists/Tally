# SPDX-License-Identifier: Apache-2.0
"""Tables laid out for people to read, not to count.

A spreadsheet made to be looked at has more in it than its cases: a Total at
the foot or under each group, a note below, one cell merged down the rows it
speaks for. Read as they stand, the total is one more case, hundreds of
times the size of the others, and the merged cell is blank in every row but
its first. Here those rows are found, and left out with a word to the
person, only where nothing else can be meant: a total has to say so and add
up. What is above the headings is textfiles.headings_at's.
"""

from __future__ import annotations

import re
import statistics

import numpy as np

MOST, CELLS = 20_000, 1_000_000                         # rows and cells past which a file was not laid out by hand
TOTAL = re.compile(r"((grand|overall)\s|sub-?\s?)?totals?:?|.{1,60}\s(sub-?\s?)?totals?:?|(grand\s|sub-?\s?)?totals?\s(?P<of>.{1,60})", re.I)
MIDDLE = re.compile(r"((overall|column|class|group)\s)?(averages?|mean|median)(\s(scores?|marks?))?:?|overall", re.I)       # and only at the foot: "Average" is also an answer
_HINT = re.compile(r"total|average|mean|median|overall", re.I)
NOTE = re.compile(r"^\W*(notes?|sources?|key|n\.?b\.?|please note|prepared by|last updated|updated|data (from|as of)|figures|excludes?|includes?)\b|^\*", re.I)
_NUMBER = re.compile(r"^\(?-?[£$€]?\s?-?\d[\d,]*(?:\.\d+)?\s?%?\)?$|^-?[£$€]?\s?\.\d+%?$")


def blank(c) -> bool:
    return c is None or c != c or (isinstance(c, str) and not c.strip())


def number(c) -> float | None:
    """A cell as the number it holds, however it is written."""
    if isinstance(c, bool) or blank(c):
        return None
    if isinstance(c, (int, float)):
        return float(c)
    if not isinstance(c, str) or not _NUMBER.match(c.strip()):
        return None
    said = c.strip()
    value = float(re.sub(r"[^\d.]", "", said))
    return -value if "-" in said or said.startswith("(") else value


def _near(c) -> float:
    """How far off a rounded cell can be from what it rounds."""
    said = repr(c) if isinstance(c, float) and not c.is_integer() else str(c)
    places = len(re.sub(r"\D+$", "", said.split(".", 1)[1])) if "." in said and "e" not in said and not (isinstance(c, float) and c.is_integer()) else 0
    return 0.51 * 10.0 ** -min(places, 9)


def _figures(row: list, over: list[list]) -> dict[int, float]:
    """The numbers in a row, by column, but for one that only counts the rows: 1 and 2 are 3 there."""
    here = {j: v for j, c in enumerate(row) if (v := number(c)) is not None}
    return {j: v for j, v in here.items() if any((a is None) != (b is None) or a is not None and b - a != 1 for a, b in zip([number(r[j]) for r in over], [*(number(r[j]) for r in over[1:]), v]))}


def _adds_up(row: list, over: list[list]) -> bool:
    """Whether at least half the numbers in this row are the sums of the rows it is over."""
    here = _figures(row, over)
    good = 0
    for j, value in here.items():
        have = [x for r in over if (x := number(r[j])) is not None]
        good += bool(value) and len(have) > 1 and abs(value - sum(have)) <= max(_near(row[j]), 1e-9 * abs(value))
    return good >= 1 and 2 * good >= len(here)


def _in_the_middle(row: list, over: list[list]) -> bool:
    """The same for their means or medians, which one answer can equal by chance: a figure between two whole ones, or several."""
    here = _figures(row, over)
    good = sure = 0
    for j, value in here.items():
        have = [x for r in over if (x := number(r[j])) is not None]
        if len(have) > 2 and any(abs(value - m) <= (1e-9 * abs(value) if float(value).is_integer() else _near(row[j])) for m in (statistics.fmean(have), statistics.median(have))):
            good += 1
            sure += not float(value).is_integer()
    return 2 * good >= len(here) and (sure >= 1 or good >= 2)


def not_cases(rows: list[list]) -> tuple[list[int], list[int], list[str]]:
    """Of the rows under the headings: those that only sum up others, those
    under the table with nothing but a note, and what the notes say."""
    if not 3 <= len(rows) <= MOST or (width := max(len(r) for r in rows)) * len(rows) > CELLS:
        return [], [], []
    rows = [[*r, *[None] * (width - len(r))] for r in rows]
    full = [sum(not blank(c) for c in r) for r in rows]
    some = sorted(n for n in full if n)
    if not some or (usual := some[len(some) // 2]) < 2:
        return [], [], []

    # What is under the table: a line of words in the first cell, after an empty row or plainly a note.
    end, under, said, pending = len(rows), [], [], []
    for i in range(len(rows) - 1, 0, -1):
        if full[i] == 0:
            under, end, pending = [*pending, *under, i], i, []
            continue
        words = str(rows[i][0]).strip() if full[i] == 1 and isinstance(rows[i][0], str) else ""
        if usual < 3 or " " not in words or number(words) is not None:
            break
        if NOTE.match(words):
            under, end, pending = [*pending, *under, i], i, []
        elif len(words) > 25 or words.endswith((".", ":")):
            pending.append(i)               # only if an empty row, or a note, turns out to stand above it
        else:
            break
    under = sorted(under)
    said = [str(rows[i][0]).strip() for i in under if full[i]]
    if not said:                            # empty rows alone are the data check's to speak of
        under, end = [], len(rows)

    totals: list[int] = []
    start = tried = 0
    for i in range(2, end):
        if not _HINT.search("\n".join([c for c in rows[i] if isinstance(c, str)])):
            continue
        words = [(j, c.strip()) for j, c in enumerate(rows[i]) if isinstance(c, str) and c.strip() and number(c) is None]
        if not words:
            continue
        j, word = words[-1]
        if not (TOTAL.fullmatch(word) or MIDDLE.fullmatch(word)):
            continue
        tried += 1
        if tried > 500:                     # a word people answer with, and not the foot of anything
            return [], under, said
        # Beside its name a total can say again which group it is under, and nothing else.
        if any(rows[i][k] != rows[i - 1][k] for k, _ in words[:-1]):
            continue
        above = [rows[k] for k in range(i) if full[k] and k not in totals]
        block = [rows[k] for k in range(start, i) if full[k]]
        if m := TOTAL.fullmatch(word):
            least = 4 if m["of"] else 2         # "Total nonsense" is an answer too
            if any(len(over) >= least and _adds_up(rows[i], over) for over in (block, above)) or full[i] == 1 and not m["of"] and (usual >= 3 or j == 0 and not any(full[i + 1:end])):       # its sums were not saved
                totals.append(i)
                start = i + 1
        elif MIDDLE.fullmatch(word) and end - i <= 5 and sum(str(r[j]).strip() == word for r in rows) == 1 and len(above) > 2 and _in_the_middle(rows[i], above):
            totals.append(i)
    if 2 * len(totals) > end:               # a table of totals
        totals = []
    return totals, under, said


def _listed(numbers: list[int]) -> str:
    some = [f"{n:,}" for n in numbers[:5]]
    return ", ".join(some) + f" and {len(numbers) - 5:,} more" if len(numbers) > 5 else " and ".join([", ".join(some[:-1]), some[-1]]) if len(some) > 1 else some[0]


def said_of(totals: list[int], notes: list[str], first: int) -> list[str]:
    """What was left out, in words. first: the row of the sheet the first case is in."""
    out = []
    if totals:
        rows = [first + i for i in totals]
        out.append(f"Row {rows[0]:,} only sums up the rows above it, so it is not counted as a case." if len(rows) == 1 else f"Rows {_listed(rows)} only sum up others, so they are not counted as cases.")
    if notes:
        words = notes[0] if len(notes[0]) <= 120 else f"{notes[0][:117].rstrip()}…"
        out.append(f"The line under the table is not counted as a case: “{words}”" if len(notes) == 1 else f"The {len(notes):,} lines under the table are not counted as cases. The first says “{words}”")
    return out


# A formula whose answer is empty text says so (t="str"), and is no gap.
_NO_ANSWER = re.compile(rb'<(?:\w+:)?c\s(?![^>]*\bt="str")[^>]*?\br="[A-Z]+(\d+)"[^>]*>\s*<(?:\w+:)?f(?:\s[^>]*)?(?:/>|>[^<]*</(?:\w+:)?f>)\s*(?:<(?:\w+:)?v\s*/>|<(?:\w+:)?v>\s*</(?:\w+:)?v>)?\s*</(?:\w+:)?c>')


_HIDDEN = re.compile(rb'<(?:\w+:)?row\s(?=[^>]*?\bhidden="(?:1|true)")[^>]*?\br="(\d+)"')


def looks_in_sheet(stream) -> tuple[list[tuple[int, int, int, int]], list[int], list[tuple[int, int]]]:
    """From the XML of an Excel sheet: the cells merged over more than one
    row, as (first row, last row, first column, last column) from 1, the
    row of each formula that has no answer saved with it, and the rows that
    are hidden, as (first, last)."""
    merged, unanswered, hidden, held = [], [], [], b""
    while True:
        more = stream.read(1 << 20)
        text = held + more
        # What is cut off at the end of a piece is looked at with the next.
        last = text.rfind(b"</c>")
        cut = len(text) if not more or last < 0 and len(text) > 1 << 24 else last + 4 if last >= 0 else 0
        piece, held = text[:cut], text[cut:]
        for a, b, c, d in re.findall(rb'<(?:\w+:)?mergeCell\s[^>]*?ref="([A-Z]+)(\d+):([A-Z]+)(\d+)"', piece):
            if int(d) > int(b):
                merged.append((int(b), int(d), _column(a), _column(c)))
        unanswered += [int(row) for row in _NO_ANSWER.findall(piece)]
        hidden += _hidden(piece)
        if not more:
            return merged, unanswered, hidden


def _hidden(xml: bytes) -> list[tuple[int, int]]:
    return [(int(row), int(row)) for row in _HIDDEN.findall(xml)] if b"hidden=" in xml else []


def hidden_rows(stream) -> list[tuple[int, int]]:
    """The rows of an Excel sheet that are hidden, as (first, last): all that is looked for in a long one."""
    hidden, held = [], b""
    while more := stream.read(1 << 20):
        text = held + more
        cut = text.rfind(b">") + 1
        hidden += _hidden(text[:cut])
        held = text[cut:]
    return hidden


def _column(letters: bytes) -> int:
    n = 0
    for c in letters:
        n = n * 26 + c - 64
    return n


def fill_merged(rows: list[list], merged: list[tuple[int, int, int, int]], first: int) -> list[int]:
    """Puts what a cell merged down the sheet says in every row it covers.
    first: the row of the sheet that rows[0] is. Gives the columns that had
    any, counted from 0."""
    done = set()
    for top, bottom, left, _ in merged:
        j, i = left - 1, top - first
        if i < 0 or i >= len(rows) or j >= len(rows[i]) or blank(rows[i][j]):
            continue
        for k in range(i + 1, min(bottom - first + 1, len(rows))):
            if j < len(rows[k]) and blank(rows[k][j]):
                rows[k][j] = rows[i][j]
                done.add(j)
    return sorted(done)


# ------------------------------------------------ a group's name on its first row only

FIRSTS = 0.8            # of the names, how many have a blank under them
UNEVEN = 0.7            # the spread of the blocks' lengths over their average: gaps left at random spread about as much as they last


def written_once(read, names: list[str], rows: int) -> list[str]:
    """The variables that name a group on its first row and leave the rest of
    it blank, as a pivot table and a person both write one: North, blank,
    blank, South. They come first in the table, and everything that is not
    blank there starts a new group. read(name) gives a column with its missing
    answers set aside.

    An answer few people gave looks a little like this, so it has to be the
    first columns, filled on the first row, never the same twice running, and
    in blocks of about a length."""
    found = []
    for n in names[:-1] if rows >= 4 else []:
        col = read(n)
        at = np.flatnonzero(col.notna().to_numpy())
        if len(at) < 2 or at[0] != 0 or len(at) > rows * 0.6:
            break
        said = col.iloc[at].astype(str).to_numpy()
        if any(re.fullmatch(r"\s*-?\d+\.\d*[1-9]0*\s*", s) for s in said):         # 268208.71 is a measurement, and names nothing
            break
        blocks = np.diff([*at, rows])
        if (said[1:] == said[:-1]).any() and not found or (blocks > 1).mean() < FIRSTS or len(at) > 4 and blocks.std() > UNEVEN * blocks.mean():
            break
        found.append(n)
    return found


def section_rows(read, names: list[str], rows: int) -> list[int]:
    """The rows that only name the part of the table under them, as a budget
    has Staff, then its items, then Premises: something in the first column
    and nothing in any other. read(name) gives a column with its missing
    answers set aside.

    People who sent a form back empty look a little like this. So the table
    has to open with one, two never run together, no name comes twice, the
    rows between them are filled, and there are at least twice as many of
    those."""
    if not 6 <= rows <= MOST or len(names) < 2:
        return []
    first = read(names[0])
    if not first.notna().all():
        return []
    held = np.zeros(rows, dtype=int)
    for n in names[1:]:
        held += read(n).notna().to_numpy()
        if held[0]:                         # most files are told here, by their first row
            return []
    at = np.flatnonzero(held == 0)
    between = np.diff([*at, rows]) - 1
    if len(at) < 2 or between.min() < 1 or rows - len(at) < 2 * len(at):
        return []
    said = first.iloc[at].astype(str).str.strip().str.casefold()
    return [int(i) for i in at] if said.nunique() == len(at) else []
