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

import itertools
import re
import statistics

import numpy as np
import pandas as pd

from . import published

MOST, CELLS = 20_000, 1_000_000                         # rows and cells past which a file was not laid out by hand
TOTAL = re.compile(r"((grand|overall)\s|sub-?\s?)?totals?:?|.{1,60}\s(sub-?\s?)?totals?:?|(grand\s|sub-?\s?)?totals?\s(?P<of>.{1,60})", re.I)
MIDDLE = re.compile(r"((overall|column|class|group)\s)?(averages?|mean|median)(\s(scores?|marks?))?:?|overall", re.I)       # and only at the foot: "Average" is also an answer
_HINT = re.compile(r"total|average|mean|median|overall", re.I)
NOTE = re.compile(r"^\[\w{1,3}\]|^(?:\S{1,3}|n/a)\s*=\s|^\W*(notes?|sources?|key|n\.?b\.?|please note|prepared by|last updated|updated|data (from|as of)|figures|excludes?|includes?)\b|^\*", re.I)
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


def _of_heading(row: list, of: str, over: list[list], j: int) -> bool:
    """Whether Total Overheads sums up the rows since the one that says Overheads and nothing else."""
    at = next((k for k in range(len(over) - 1, -1, -1) if isinstance(over[k][j], str) and over[k][j].strip().casefold() == of.strip().casefold()), None)
    if at is None or at == len(over) - 1 or sum(not blank(c) for c in over[at]) != 1:
        return False
    here = {k: v for k, c in enumerate(row) if (v := number(c)) is not None}
    return bool(here) and 2 * sum(abs(v - sum(number(r[k]) or 0 for r in over[at + 1:])) <= max(_near(row[k]), 1e-9 * abs(v)) for k, v in here.items()) >= len(here) and any(here.values())


def _twice(row: list, over: list[list]) -> bool:
    """Whether it sums up rows that hold their own totals as well: each figure counted twice, North and its towns."""
    here = _figures(row, over)
    good = sum(bool(v) and len(have := [x for r in over if (x := number(r[j])) is not None]) > 5 and any(abs(n * v - sum(have)) <= n * max(_near(row[j]), 1e-9 * abs(v)) for n in (2, 3)) for j, v in here.items())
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


_COUNTED = re.compile(r"((?:total|number|no\.?|count|entries|records|members)\b[^\d]{0,40}?)\s*[:=]?\s*(\d[\d,]*)?\s*$", re.I)


def _how_many(cells: list) -> float | None:
    """What "Total members" with 14 beside it, or "Count: 14", says there are."""
    if not 1 <= len(cells) <= 2 or not isinstance(cells[0], str) or not (m := _COUNTED.fullmatch(cells[0].strip())) or (m[2] is None) == (len(cells) == 1):
        return None
    return number(m[2] if len(cells) == 1 else cells[1])


_OF_THE_TOTAL = re.compile(r"(?:percent(?:age)?|per cent|%|shares?|proportions?)\s?(?:\(%\)\s)?(?:of|in|to)?\s?(?:the\s)?(?:grand\s|overall\s)?totals?:?|(?:as )?(?:a )?(?:%|percent(?:age)?)", re.I)


def _shares_of_the_total(row: list, total: list) -> bool:
    """Whether a last row says what percentage of the whole each total is,
    as the reports of an accounts program do under their totals."""
    words = [c.strip() for c in row if isinstance(c, str) and c.strip() and number(c) is None]
    if len(words) != 1 or not _OF_THE_TOTAL.fullmatch(words[0]):
        return False
    pairs = [(share, whole) for a, b in zip(row, total) if (share := number(a)) is not None and (whole := number(b)) is not None]
    most = max((abs(whole) for _, whole in pairs), default=0)
    return len(pairs) > 1 and most > 0 and all(min(abs(share - n * whole / most) / n for n in (1, 100)) <= 0.0051 for share, whole in pairs)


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
        if usual < 3:                       # Key West, and no rate for it, is a case; Source: ONS is not, once an empty row turns out to stand above it
            if not (NOTE.match(words) and re.search(r"[:=*]|^\[", words)):
                break
            pending.append(i)
            continue
        if " " not in words or number(words) is not None:
            break
        if NOTE.match(words):
            under, end, pending = [*pending, *under, i], i, []
        elif len(words) > 25 or words.endswith((".", ":")) or pending and usual >= 4:          # Pipeline by owner, over who made the report
            pending.append(i)               # only if an empty row, or a note, turns out to stand above it
        else:
            break
    under = sorted(under)
    said = [str(rows[i][0]).strip() for i in under if full[i]]
    if not said and usual >= 4:             # a remark written across the foot, a few words to a row, some of them where a number or a date belongs
        foot = list(itertools.takewhile(lambda i: full[i] <= 2 and all(blank(c) or isinstance(c, str) for c in rows[i]), range(len(rows) - 1, 0, -1)))[::-1]
        alone = [i for i in foot if full[i] == 1]
        while foot and full[foot[0]] == 2 and len(alone) < 2:               # Dan, absent: a case
            foot = foot[1:]
        at = [(i, j) for i in foot for j, c in enumerate(rows[i]) if not blank(c)]
        body = rows[:foot[0]] if foot else []
        if 0 < len(at) <= 12 and any(full[i] == 1 and _word(rows[i][j]) and len(held := [r[j] for r in body if not blank(r[j])]) >= 3 and not any(_word(c) for c in held) for i, j in at):
            under, end, said = foot, foot[0], [" ".join(str(rows[i][j]).strip() for i, j in at)]
    last = max((i for i in range(end) if full[i]), default=0)
    if usual >= 3 and last > 2 and _how_many([c for c in rows[last] if not blank(c)]) == sum(1 for n in full[:last] if n):          # Total members, 14
        said = [" ".join(str(int(c) if isinstance(c, float) and c == int(c) else c).strip() for c in rows[last] if not blank(c)), *said]
        while last and not full[last - 1]:
            last -= 1
        under, end = sorted({*under, *range(last, end)}), last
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
            if any(len(over) >= least and _adds_up(rows[i], over) for over in (block, above)) or m["of"] and _of_heading(rows[i], m["of"], above, j) or not any(full[i + 1:end]) and _twice(rows[i], above) or full[i] == 1 and not m["of"] and (usual >= 3 or j == 0 and not any(full[i + 1:end])):       # its sums were not saved
                totals.append(i)
                start = i + 1
        elif MIDDLE.fullmatch(word) and end - i <= 5 and sum(str(r[j]).strip() == word for r in rows) == 1 and len(above) > 2 and _in_the_middle(rows[i], above):
            totals.append(i)
    # The sum of them all with no word beside it, above the first case or under the last, as web analytics write it: ,,28114,15233
    for i in (next((i for i in range(end) if full[i]), 0), last):
        rest = [r for k, r in enumerate(rows[:end]) if full[k] and k != i and k not in totals]
        named = isinstance(rows[i][0], str) and bool(m := TOTAL.fullmatch(rows[i][0].strip())) and not m["of"]                  # Total,,,917060 over the videos
        if i not in totals and i < end and (blank(rows[i][0]) or named) and full[i] > 1 and len(rest) > 2 and not any(_word(c) and any(x.isalpha() for x in c) for c in rows[i][named:]) and not any(blank(r[0]) for r in rest) and _adds_up(rows[i], rest):
            totals.append(i)
    totals.sort()
    if totals and (after := [i for i in range(totals[-1] + 1, end) if full[i]]) and len(after) == 1 and _shares_of_the_total(rows[after[0]], rows[totals[-1]]):
        totals.append(after[0])
    if 2 * len(totals) > end:               # a table of totals
        totals = []
    return totals, under, said


_BASE = re.compile(r"\W*((un)?weighted |effective |total |all )?(bases?|sample|sample size|respondents|number of (people|respondents|responses|cases|participants))( size)?( ?\((un)?weighted\)| ?\(n\))?\W*|\W*((un)?weighted )?n( ?=)?\W*", re.I)


def bases(rows: list[list]) -> list[int]:
    """The rows of a table of percentages that say how many people each
    column is of: Base, 1020, 1011 under 45%, 43%. As a case it would be
    averaged with them."""
    out = []
    for i, r in enumerate(rows):
        words = [c.strip() for c in r if isinstance(c, str) and c.strip() and number(c) is None]
        if len(words) == 1 and _BASE.fullmatch(words[0]) and number(r[0]) is None:
            out.append(i)
    if not out or len(rows) - len(out) < 2 or len(out) > 3:
        return []
    rest = [r for i, r in enumerate(rows) if i not in out]
    at = {j for i in out for j, c in enumerate(rows[i]) if number(c) is not None}
    for j in at:
        held = [r[j] for r in rest if j < len(r) and not blank(r[j])]
        shares = [number(c) for c in held]
        counts = [number(rows[i][j]) for i in out if j < len(rows[i]) and not blank(rows[i][j])]
        if len(held) < 2 or any(v is None for v in (*shares, *counts)) or any(isinstance(rows[i][j], str) and "%" in rows[i][j] for i in out if j < len(rows[i])):
            return []
        if not (all(isinstance(c, str) and "%" in c for c in held) or max(shares) <= 100 < min(counts)):
            return []
    return out if at else []


def _listed(numbers: list[int]) -> str:
    some = [f"{n:,}" for n in numbers[:5]]
    return ", ".join(some) + f" and {len(numbers) - 5:,} more" if len(numbers) > 5 else " and ".join([", ".join(some[:-1]), some[-1]]) if len(some) > 1 else some[0]


def left_out(heads: list, rows: list[list], first: int) -> tuple[set[int], list[str], dict[int, str]]:
    """Everything in a table that is no case: the rows of these, what to say
    of them, and the unit of each column where a row under the headings gives
    them. first: the row of the sheet the first case is in."""
    if not 3 <= len(rows) <= MOST or max(map(len, [heads, *rows])) * len(rows) > CELLS:
        return set(), [], {}
    gone, notes, units = _other_headings(heads, rows, first)
    if of := bases([r if i not in gone else [] for i, r in enumerate(rows)]):
        some = [f"{int(v):,}" for c in rows[of[0]] if (v := number(c)) is not None]
        notes.append(f"Row {_listed([first + i for i in of])} says how many people the percentages are of ({', '.join(some[:4])}{' and so on' if len(some) > 4 else ''}), so it is not counted as a case." if len(of) == 1 else
                     f"Rows {_listed([first + i for i in of])} say how many people the percentages are of, so they are not counted as cases.")
        gone |= set(of)
    kept = [i for i in range(len(rows)) if i not in gone]
    totals, under, said = not_cases([rows[i] for i in kept])
    spaces = set()                          # the empty row between the last case and the total under it, or between a total and what follows
    for i in totals:
        for step in (-1, 1):
            j = i + step
            while 0 <= j < len(kept) and all(blank(c) for c in rows[kept[j]]):
                spaces.add(j)
                j += step
    return gone | {kept[i] for i in (*totals, *under, *spaces)}, notes + said_of([kept[i] for i in totals], said, first), units


# What a row of units holds. "absent" in the row of somebody with no name is none of them.
_A_UNIT = re.compile(r"\(.{1,14}\)|\[.{1,14}\]|.*[%£$€°²³/].*|[kmcµu]?g|[kmcµn]?m|m?l|[mk]?wh|tonnes?|lbs?|st|stones?|oz|ft|feet|in|inch(es)?|mi|miles?|yards?|lit(re|er)s?|s|secs?|seconds?|mins?|minutes?|h|hrs?|hours?|days?|weeks?|months?|years?|yrs?|(deg ?)?[cf]|bpm|mmhg|[kmg]?w|v|a|hz|db|ppm|ppb|no\.?|n|number|count|score|points?", re.I)


def _word(c) -> bool:
    return isinstance(c, str) and not blank(c) and number(c) is None


def _measured(cells: list, most: bool = False) -> bool:
    """Figures, some of them with a mark beside them or in their place: 110.3* and ---.
    most: nearly all will do, as a sensor writes ERR now and then."""
    plain = sum(number(c) is not None for c in cells)
    if most and plain >= max(5, 0.8 * len(cells)):
        return True
    return plain == len(cells) or plain >= 2 and 2 * plain >= len(cells) and all(number(c) is not None or isinstance(c, str) and published.A_MARK.fullmatch(c.strip()) for c in cells)


# What stands beside the marks there were to be had, under the questions of a test
_MARKS_TO_BE_HAD = re.compile(r"\W*(?:(?:max(?:imum)?|total|highest|full|possible|available)\.?\s+(?:possible\s+|available\s+)?(?:marks?|scores?|points?)(?:\s+(?:available|possible))?|(?:marks?|points?|scores?)\s+(?:available|possible)|max(?:imum)?|out of)\W*", re.I)


def _out_of(heads: list, rows: list[list]) -> tuple[int, dict[int, str]] | None:
    """The row under the headings that says what each question of a test is
    out of (Max mark, 2, 3, 5), and what that is for each: a teacher's own
    sheet, and what Canvas saves. As a case it would be the best pupil there."""
    for i in range(min(2, len(rows) - 3)):
        if i and any(number(c) is not None for c in rows[0]):
            return None                     # a case stands over it
        said = [c for c in rows[i] if _word(c) and c.strip().casefold() != "(read only)"]
        if len(said) > 2 or not any(_MARKS_TO_BE_HAD.fullmatch(c) for c in said):
            continue
        most = {j: v for j, c in enumerate(rows[i]) if (v := number(c)) is not None and v > 0 and not blank(heads[j])}
        given = {j: [v for r in rows[i + 1:] if (v := number(r[j])) is not None] for j in most}
        if len(most) >= 2 and all(given.values()) and sum(max(v) <= most[j] for j, v in given.items()) >= 0.8 * len(most):
            return i, {j: f"out of {v:g}" for j, v in most.items() if max(given[j]) <= v and not (isinstance(rows[i][j], str) and "%" in rows[i][j])}
    return None


def _other_headings(heads: list, rows: list[list], first: int) -> tuple[set[int], list[str], dict[int, str]]:
    """Headings that are not at the top: the units under them, the same ones
    again on each printed page, and those of a second table lower down. That
    table is left out, as its columns are other ones, and the person is told
    where it starts."""
    width, notes, units = max(map(len, [heads, *rows])), [], {}
    heads, rows = [*heads, *[None] * (width - len(heads))], [[*r, *[None] * (width - len(r))] for r in rows]
    gone: set[int] = set()

    # (kg) and (cm), under Weight and Length and over nothing but numbers
    given = {j: rows[0][j].strip() for j in range(1, width) if _word(rows[0][j])}
    if given and not blank(rows[1][0]) and (blank(rows[0][0]) or str(rows[0][0]).strip().casefold() in ("unit", "units")) and sum(not blank(c) for c in rows[0][1:]) == len(given):
        under = {j: [r[j] for r in rows[1:200] if not blank(r[j])] for j in given}
        if all(_A_UNIT.fullmatch(u) and len(under[j]) >= 2 and not blank(heads[j]) and _measured(under[j], most=True) for j, u in given.items()):
            gone.add(0)
            units = {j: u.strip("()[] ") for j, u in given.items()}
            notes.append(f"Row {first:,} gives the units, so it is not counted as a case. They are in the labels.")

    names = [None if blank(h) else str(h).strip() for h in heads]
    if not gone and (found := _out_of(heads, rows)):
        gone |= set(range(found[0] + 1))
        units = found[1]
        notes.append(f"Row {first + found[0]:,} says what each mark is out of, so it is not counted as a case. The marks are in the labels.")
    if sum(n is not None for n in names) >= 2:
        at = next(j for j, n in enumerate(names) if n is not None)
        again = [i for i, r in enumerate(rows) if isinstance(r[at], (str, int, float)) and str(r[at]).strip() == names[at] and [None if blank(c) else str(c).strip() for c in r] == names]
        titled = stacked(heads, rows)
        if again:
            for i in again:                                     # and the gap between the pages
                gone.add(i)
                if i in titled:
                    while rows[i - 1] and all(blank(c) for c in rows[i - 1]):
                        gone.add(i := i - 1)
                    gone.add(i := i - 1)
                while i and all(blank(c) for c in rows[i - 1]):
                    gone.add(i := i - 1)
            notes.append(f"{len(again) + 1} tables with the same headings stand one under the other. They were opened together, and a variable at the end says which each case is from." if titled else
                         f"Row {first + again[0]:,} says the headings again, so it is not counted as a case." if len(again) == 1 else f"Rows {_listed([first + i for i in again])} say the headings again, so they are not counted as cases.")

    tried = 0
    for i in range(3, len(rows) - 2):
        if not all(blank(c) for c in rows[i - 1]) or i in gone or all(blank(c) for c in rows[i]):
            continue
        top = i
        if sum(not blank(c) for c in rows[i]) == 1:             # its own title
            i += 1
        filled = [j for j, c in enumerate(rows[i]) if not blank(c)]
        if len(filled) < 2 or not all(_word(rows[i][j]) for j in filled) or len({rows[i][j].strip().casefold() for j in filled}) < len(filled):
            continue
        tried += 1
        if tried > 50:                                          # gaps among answers in words, and no tables
            break
        above = [r for k, r in enumerate(rows[:top - 1]) if k not in gone]
        below = list(itertools.takewhile(lambda r: not all(blank(c) for c in r), rows[i + 1:]))
        figures = lambda part: {j for j in range(width) if (have := [r[j] for r in part if not blank(r[j])]) and len(have) >= 2 and all(number(c) is not None for c in have)}
        a, b = figures(above), figures(below)
        if not a & set(filled) or not b & set(filled):
            continue
        if any(str(r[j]).strip().casefold() == rows[i][j].strip().casefold() for part in (above, below) for r in part for j in filled[1:]):        # a heading is not an answer too
            continue
        # "Dan, absent" after a gap is a case. A table of its own has a column more, or one that holds something else.
        if not any(blank(heads[j]) or (j in a) != (j in b) and all(sum(not blank(r[j]) for r in part) >= 2 for part in (above, below)) for j in filled) \
                and not (len(below) >= 3 and [names[j] for j in filled] != [rows[i][j].strip() for j in filled] and all({j for j, c in enumerate(r) if not blank(c)} == set(filled) for r in below)
                         and all(sum(not blank(c) for c in r) > len(filled) for r in above if not all(blank(c) for c in r))):          # pages and eight figures for each, and then days and one
            continue
        gone |= set(range(top - 1, len(rows)))
        while top > 1 and all(blank(c) for c in rows[top - 2]):
            gone.add(top := top - 1)
        notes.append(f"A second table starts in row {first + i:,}, under the headings {', '.join(rows[i][j].strip()[:40] for j in filled[:3])}{' and more' if len(filled) > 3 else ''}. "
                     "Only the first was opened. To work on the other, put it on a sheet or in a file of its own.")
        break
    return gone, notes, units


def stacked(heads: list, rows: list[list]) -> dict[int, str]:
    """Tables with the same headings one under the other, each after a gap
    and with a title of its own: the row of each one's headings, and its
    title. {} where any has none, as the pages of one long table have not."""
    names = [None if blank(h) else str(h).strip() for h in heads]
    if sum(n is not None for n in names) < 2:
        return {}
    out = {}
    for i, r in enumerate(rows):
        if [None if blank(c) else str(c).strip() for c in [*r, *[None] * (len(names) - len(r))]] != names:
            continue
        at = next((k for k in range(i - 1, 0, -1) if not all(blank(c) for c in rows[k])), 0)
        said = [c for c in rows[at] if not blank(c)]
        if at < 2 or len(said) != 1 or not _word(said[0]) or not all(blank(c) for c in rows[at - 1]):
            return {}
        out[i] = said[0].strip()
    return out if len(set(out.values())) == len(out) else {}


def which_table(heads: list, rows: list[list], above: list[list]) -> tuple[str, list[str]] | None:
    """A heading, and which of the stacked tables each row is in. above: the rows over the headings, the last of them the first one's title."""
    titled = stacked(heads, rows)
    if not titled:
        return None
    over = [said[0] for r in above if len(said := [c for c in r if not blank(c)]) == 1 and _word(said[0])]
    now, each = over[-1].strip() if over and over[-1].strip() not in titled.values() else "First table", []
    for i in range(len(rows)):
        now = titled.get(i, now)
        each.append("" if all(blank(c) for c in rows[i]) else now)
    taken = {str(h).strip().casefold() for h in heads if not blank(h)}
    return next(n for n in ("Table", "Which table", "Which table it is from") if n.casefold() not in taken), each


def with_unit(label: str, unit: str) -> str:
    return label if unit.casefold() in label.casefold().split() or f"({unit.casefold()})" in label.casefold() else f"{label} ({unit})"


def said_of(totals: list[int], notes: list[str], first: int) -> list[str]:
    """What was left out, in words. first: the row of the sheet the first case is in."""
    out = []
    if totals:
        rows = [first + i for i in totals]
        out.append(f"Row {rows[0]:,} only sums up the rows {'above' if totals[0] else 'under'} it, so it is not counted as a case." if len(rows) == 1 else f"Rows {_listed(rows)} only sum up others, so they are not counted as cases.")
    if notes:
        words = notes[0] if len(notes[0]) <= 120 else f"{notes[0][:117].rstrip()}…"
        out.append(f"What is written under the table is not counted as a case: “{words}”" if len(notes) == 1 else f"The {len(notes):,} lines under the table are not counted as cases. The first says “{words}”")
    return out


# A formula whose answer is empty text says so (t="str"), and is no gap.
_NO_ANSWER = re.compile(rb'<(?:\w+:)?c\s(?![^>]*\bt="str")[^>]*?\br="[A-Z]+(\d+)"[^>]*>\s*<(?:\w+:)?f(?:\s[^>]*)?(?:/>|>[^<]*</(?:\w+:)?f>)\s*(?:<(?:\w+:)?v\s*/>|<(?:\w+:)?v>\s*</(?:\w+:)?v>)?\s*</(?:\w+:)?c>')


_HIDDEN = re.compile(rb'<(?:\w+:)?row\s(?=[^>]*?\bhidden="(?:1|true)")[^>]*?\br="(\d+)"')


_WRONG = re.compile(rb'<(?:\w+:)?c\s([^>]*\bt="e"[^>]*)>(?:(?!</(?:\w+:)?c>).)*?<(?:\w+:)?v>(#[^<]{1,20})<', re.S)
_ITS_ROW = re.compile(rb'\br="[A-Z]+(\d+)"')


def looks_in_sheet(stream) -> tuple[list[tuple[int, int, int, int]], list[int], list[tuple[int, int]], list[tuple[int, str]]]:
    """From the XML of an Excel sheet: the cells merged over more than one
    row, as (first row, last row, first column, last column) from 1, the
    row of each formula that has no answer saved with it, the rows that are
    hidden, as (first, last), and each cell with an error, as (row, #DIV/0!)."""
    merged, unanswered, hidden, wrong, held = [], [], [], [], b""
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
        if b't="e"' in piece:
            wrong += [(int(row), what.decode("ascii", "replace")) for cell, what in _WRONG.findall(piece) if (row := _ITS_ROW.search(cell)) and (row := row[1])]
        if not more:
            return merged, unanswered, hidden, wrong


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


def on_the_first_row(read, names: list[str], rows: int) -> tuple[str, list[str]] | None:
    """The variable that says whose each row is, and those given on the first
    of its rows only: a shop writes an order so, with a row for each thing in
    it, and who bought it and when beside the first."""
    if not 12 <= rows <= MOST:
        return None
    for key in names[:3]:
        col = read(key)
        if col.isna().any():
            continue
        whose = col.astype(str)
        first = (whose != whose.shift()).to_numpy()
        if first.sum() < 5 or (~first).sum() < 3 or first.sum() != whose.nunique():             # the rows of each are together
            continue
        held = {n: read(n).notna().to_numpy() for n in names if n != key}
        once = [n for n, has in held.items() if not has[~first].any() and has[first].any()]
        if sum(held[n][first].mean() >= 0.95 for n in once) >= 2 and any(has[~first].mean() >= 0.95 for has in held.values()):
            return key, once
    return None


def parts_above(read, names: list[str], rows: int) -> list[int]:
    """The rows that name a group and hold its totals, over the rows they sum
    up, as Excel writes a pivot table: North, then its four quarters. Every
    row has to be one or under one, and most columns of figures have to say so."""
    if not 6 <= rows <= MOST or len(names) < 2:
        return []
    first = read(names[0])
    if not first.notna().all() or first.nunique() == rows and rows < 9:
        return []
    held = [col.fillna(0).to_numpy(dtype=float) for n in names[1:] if pd.api.types.is_numeric_dtype(col := read(n)) and not pd.api.types.is_bool_dtype(col)]
    if not held or len(held) > 200:
        return []
    figures = np.column_stack(held)
    need = figures.shape[1] / 2
    found, i, sure = [], 0, 0
    while i < rows:
        sums = np.cumsum(figures[i + 1:], axis=0)
        same = (np.abs(sums - figures[i]) <= 1e-6 * np.maximum(1, np.abs(figures[i]))) & (figures[i] != 0)
        good = np.flatnonzero(same.sum(axis=1) >= need)
        if not len(good):
            return []
        end = i + 1 + int(good[0]) + 1
        while end < rows and not figures[end].any():                # a row of noughts is under this one too
            end += 1
        found.append(i)
        sure += good[0] > 0                                         # with one row under it the two are only alike
        i = end
        if len(found) == 1 and rows - end < 2:
            return []
    said = first.iloc[found].astype(str)
    return found if len(found) > 1 and 2 * sure > len(found) and said.nunique() == len(found) else []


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
