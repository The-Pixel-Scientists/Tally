# SPDX-License-Identifier: Apache-2.0
"""Published statistics, as the office that made them hands them out.

They are tables, but not of cases as a survey is: a column for each year,
columns lined up with spaces, several headings in one cell, and a mark
beside a figure or in place of it (9.9 e, [c], :) to say that it is an
estimate or is held back. Here those are read for what they are."""

from __future__ import annotations

import collections
import csv
import io
import re

import pandas as pd

# In place of a figure: not available, held back, does not apply. A letter alone is an answer, so it needs its brackets.
IN_PLACE = re.compile(r"[!*:~†‡#]{1,3}|\[(?:[a-z]{1,2}|low)\]|\((?:D|S|X|Z|N|NA|c|x)\)|\.{1,3}|[-–—]{1,3}|:\s?[a-z]{1,2}")
A_LETTER = re.compile(r"[cxzuk]|low")             # the same without its brackets, as in the government's open data: taken for one only among many figures
_FIGURE = r"(?P<n>[-+\u2212]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
BESIDE = re.compile(rf"{_FIGURE}\s*(?P<mark>[*†‡#]{{1,3}}|\[[a-z]{{1,3}}\]|\s[a-z]{{1,2}})")
_PLAIN = re.compile(_FIGURE)
A_MARK = re.compile(f"{IN_PLACE.pattern}|{BESIDE.pattern}")
A_YEAR = re.compile(r"(?:19|20)\d\d(?:\s?[-/–]\s?(?:19|20)?\d\d)?")
MOST_LINED_UP = 200_000                 # lines of a file whose columns are lined up by hand or by an old program


def marked(s: pd.Series, heading: str) -> tuple[pd.Series, list[str], list[str]] | None:
    """A column of figures with marks among them, as numbers: (the numbers,
    marks that stood in place of one, figures that had one beside them).
    None where most of it is not plain figures. A letter after a figure is a
    mark in a column of decimals or under a year; 14 b is also a house."""
    have = s.dropna()
    fits = lambda a: (a := str(a).strip()) and (_PLAIN.fullmatch(a) or IN_PLACE.fullmatch(a) or BESIDE.fullmatch(a) or A_LETTER.fullmatch(a))
    if len(have) < 3 or not all(map(fits, have.iloc[:50])):        # most columns of words are told by their first few
        return None
    kinds = [str(a) for a in have.unique()]
    read, gaps, beside, plain, letters = {}, [], [], [], False
    for raw in kinds:
        a = raw.strip()
        if m := _PLAIN.fullmatch(a):
            plain.append(a)
        elif IN_PLACE.fullmatch(a) or A_LETTER.fullmatch(a):
            gaps.append(a)
            letters = letters or bool(A_LETTER.fullmatch(a))
            continue
        elif m := BESIDE.fullmatch(a):
            beside.append(a)
        else:
            return None
        read[raw] = float(m["n"].replace(",", "").replace("\u2212", "-"))
    year = bool(A_YEAR.fullmatch(heading.strip()))
    a_sign = all(a[-1] in "*†‡#" for a in beside)             # 57.5#, the hours of sun as a newer instrument has them: most of a long record may be so
    if not gaps and not beside or len(plain) < (1 if year else 2) or len(plain) < len(beside) and not year and not a_sign or any(re.match(r"0\d", a) for a in plain):
        return None
    if any(re.search(r"\s[a-z]{1,2}$", a) for a in beside) and not year and 2 * sum("." in a for a in plain) < len(plain):
        return None
    if letters and (len(plain) < 10 or have.isin(read).mean() < 0.6):          # c among a few numbers may be an answer
        return None
    if any("," in a for a in read) and not any(re.search(r",\d{3}(,\d{3}|\.\d)", a) or "," not in a and float(a) >= 1000 for a in map(str.strip, read) if _PLAIN.fullmatch(a)):
        return None                     # 1,234 could be one and a bit
    out = have.map(lambda a: read.get(str(a))).astype("float64").reindex(s.index)
    return out, gaps, beside


def marks_note(columns: list[str], gaps: collections.Counter, beside: list[str]) -> str:
    """What to say of those columns."""
    columns = [c.strip() for c in columns]
    some = f"{', '.join(f'“{c}”' for c in columns[:3])}{f' and {len(columns) - 3:,} more' if len(columns) > 3 else ''}"
    out = f"{some} {'holds' if len(columns) == 1 else 'hold'} figures with marks among them, as published statistics do, and {'was' if len(columns) == 1 else 'were'} read as numbers."
    if gaps:
        out += f" {' and '.join(f'“{g}”' for g, _ in gaps.most_common(3))} {'stands' if len(gaps) == 1 else 'stand'} in place of a figure, so {'it counts' if len(gaps) == 1 else 'they count'} as missing."
    if beside:
        out += f" A mark after a figure, as in {beside[0]}, was left out: see the notes of whoever published it for what it means."
    return out


def _spans(line: str, gap: str) -> list[tuple[int, int]]:
    return [m.span() for m in re.finditer(rf"\S+(?:(?!{gap})\s\S+)*", line)]


def _by_its_gaps(lines: list[str]) -> str | None:
    """The same where one space may be all that parts two columns, as in what
    R prints: columns are parted where every line has a space."""
    worded = lambda line: len(line.split()) > 1 and not any(_PLAIN.fullmatch(c) for c in line.split())
    figures = lambda line: any(_PLAIN.fullmatch(c) for c in line.split())
    top = next((i for i in range(min(20, len(lines) - 3)) if worded(lines[i]) and all(map(figures, lines[i + 1:i + 4]))), None)
    if top is None:
        return None
    rows = [line for line in lines[top:] if line.strip()]
    long = max(map(len, rows))
    ink = [any(at < len(r) and not r[at].isspace() for r in rows) for at in range(long)]
    starts = [at for at in range(long) if ink[at] and (at == 0 or not ink[at - 1])]
    heads = lines[top].split()
    held = lambda j, part: [x for r in part if (x := r[starts[j]:starts[j + 1] if j + 1 < len(starts) else long].strip())]
    while len(starts) > len(heads):                 # where every name happens to have a space in one place
        bare = next((j for j in range(len(starts) - 1) if not held(j, rows[:1])), None)
        if bare is None:
            return None
        if len(starts) == len(heads) + 1 and bare == 0 and (after := held(1, rows[1:])) and all(map(_PLAIN.fullmatch, after)):          # names of rows, with nothing over them
            break
        del starts[bare + 1]
    cells = [[r[a:b].strip() for a, b in zip(starts, [*starts[1:], long])] for r in rows]
    if len(starts) < 3 or [c for c in cells[0] if c] != heads or len(heads) < len(starts) - 1 or not all(cells[0][1:]):
        return None
    if sum(all(_PLAIN.fullmatch(r[j]) or IN_PLACE.fullmatch(r[j]) or r[j] in ("", "NA") for r in cells[1:]) for j in range(len(starts))) < len(starts) / 2:
        return None
    out = io.StringIO()
    csv.writer(out, delimiter="\t", lineterminator="\n").writerows([[x.strip()] for x in lines[:top] if x.strip()] + cells)
    return out.getvalue()


def lined_up(open_) -> str | None:
    """A text file whose columns are lined up with spaces, as tab-separated
    text: what stands above the table on lines of its own, then its headings,
    the units under them if there are any, and the rows. None for any other."""
    with open_() as f:
        lines = [line.rstrip("\r\n") for line, _ in zip(f, range(MOST_LINED_UP + 1))]
    if len(lines) > MOST_LINED_UP or not any("  " in line for line in lines[:200]):
        return None
    figures = lambda line: 2 * sum(bool(_PLAIN.fullmatch(c)) for c in line.split()) >= max(len(line.split()), 1)
    first = next((i for i, line in enumerate(lines) if line.strip() and figures(line)), 0)          # past the title and what is said of it
    for gap, least in ((r"\s", 0.98), ("", 1), (r"\s{2,}", 0.8), (r"\s", 0.8)):          # the surest way first
        if not gap:
            if found := _by_its_gaps(lines):
                return found
            continue
        widths = [len(_spans(line, gap)) for line in lines]
        body = [w for w in widths[first:] if w > 1]
        if not body:
            continue
        wide, many = collections.Counter(body).most_common(1)[0]
        if wide < 3 or many < min(least * len(body), len(body) - (len(body) > 4)):
            continue
        top = next((i for i, w in enumerate(widths) if w == wide), None)
        if top is None:
            continue
        worded = lambda i: not any(_PLAIN.fullmatch(c) and not A_YEAR.fullmatch(c) for c in lines[i].split())
        rows_named = not worded(top) and top > 0 and widths[top - 1] == wide - 1 and worded(top - 1)          # as R prints a table: nothing over the names of its rows
        top -= rows_named
        if not worded(top) and (top or min(widths) < wide or max(widths) > wide):          # figures for headings, where nothing else can be meant
            continue
        under = [lines[i][a:b] for i in range(top + 1, len(lines)) if widths[i] == wide for a, b in _spans(lines[i], gap)]
        if sum(bool(_PLAIN.fullmatch(c)) for c in under) < 0.3 * len(under) or len(under) < 3 * wide:
            continue
        heads = [(0, 0)] * rows_named + _spans(lines[top], gap)
        if any(widths[i] > wide and _spans(lines[i], gap)[wide][0] <= heads[-1][1] for i in range(top + 1, len(lines))):          # a word too many, and not at the end
            continue
        out = io.StringIO()
        write = csv.writer(out, delimiter="\t", lineterminator="\n").writerow
        more = max(widths[top:]) - wide                 # Provisional, after the last figure of a few rows
        for i, line in enumerate(lines):
            at = _spans(line, gap)
            cells = [""] * (rows_named and i == top) + [line[a:b] for a, b in at] + (["Note", *(f"Note {j}" for j in range(2, more + 1))][:more] if i == top else [])
            if i < top:
                write([line.strip()] if line.strip() else [])
                continue
            if i > top and 1 < len(cells) and len(cells) != wide:       # by where they stand, as a gap has nothing in it
                near = [min(range(wide), key=lambda j: abs(heads[j][1] - b) if a >= heads[0][0] else j) for a, b in at]
                if len(set(near[:wide])) == min(len(near), wide):
                    row = [""] * wide
                    for j, c in zip(near[:wide], cells):
                        row[j] = c
                    cells = row + cells[wide:]
            write(cells)
        return out.getvalue()
    return None


def several_in_first(open_, first: str) -> str | None:
    """Eurostat's own layout, with what the rows are in one cell: freq,unit,geo\\TIME_PERIOD, then a tab.
    The same text with a column for each."""
    if not re.fullmatch(r"\w+(?:,\w+)*\\\w+\s*", first):
        return None
    parts = first.count(",")
    out = []
    with open_() as f:
        for i, line in enumerate(f):
            head, tab, rest = line.partition("\t")
            if i == 0:
                head = head.rpartition("\\")[0]
            elif head.count(",") != parts and head.strip():
                return None
            out.append(head.replace(",", "\t") + tab + rest)
    return "".join(out)


# ---------------------------------------------------------------- a series from the Office for National Statistics

_ONS = {"Years": re.compile(r"\d{4}"), "Quarters": re.compile(r"(\d{4}) Q([1-4])"), "Months": re.compile(r"(\d{4}) (JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)")}


def ons_file(path: str) -> dict | None:
    with open(path, "rb") as f:
        if f.read(12).lstrip(b"\xef\xbb\xbf\"")[:5] != b"Title":
            return None
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        rows = [r for r, _ in zip(csv.reader(f), range(20_000))]
    return ons_series(rows) if len(rows) < 20_000 else None


def ons_series(rows: list[list[str]]) -> dict[str, tuple[pd.DataFrame, dict, str]] | None:
    """The time series the ONS hands out as CSV: what is known of each at the
    top, and under it the years, then the quarters, then the months, one
    after another in one column. Each as a table of its own: its data, what
    is known of its variables, and what to say. None for any other file."""
    if len(rows) < 8 or not rows[0] or rows[0][0].strip() != "Title" or not any(r and r[0].strip() == "CDID" for r in rows[1:4]):
        return None
    top = next((i for i, r in enumerate(rows) if r and any(x.fullmatch(r[0].strip()) for x in _ONS.values())), None)
    if top is None:
        return None
    about = {r[0].strip(): [c.strip() for c in r[1:]] for r in rows[:top] if r}
    wide = max(len(r) for r in rows)
    get = lambda what, j: (about.get(what) or [])[j] if j < len(about.get(what) or []) else ""
    out = {}
    for kind, shape in _ONS.items():
        held = [r for r in rows[top:] if r and shape.fullmatch(r[0].strip())]
        if not held:
            continue
        at = [r[0].strip() for r in held]
        one = kind[:-1]
        df = pd.DataFrame({one: pd.to_numeric(pd.Series(at)).astype("float64") if kind == "Years" else pd.to_datetime(pd.Series(at).str.title(), format="%Y %b") if kind == "Months" else at})
        known = {one: {"label": one, "measure": "scale" if kind != "Quarters" else "ordinal"}}
        for j in range(wide - 1):
            title, unit = get("Title", j), get("Unit", j)
            name = get("CDID", j) or title or f"Series {j + 1}"
            df[name] = pd.to_numeric(pd.Series([r[j + 1].strip() if j + 1 < len(r) else "" for r in held]), errors="coerce").astype("float64")
            known[name] = {"label": f"{title} ({unit})" if title and unit and unit.casefold() not in title.casefold() else title or name, "measure": "scale"}
        said = f"This is a series from the Office for National Statistics{f", released on {released}" if (released := get("Release date", 0)) else ""}. Its {kind.lower()} were opened, and what stands above them was left out."
        out[kind] = df, known, said
    return out or None


# ---------------------------------------------------------------- a column for each year

MOST_MEASURES = 40
MEASURE = re.compile(r"\b(indicator|series|measure|variable|statistic|item|unit)\b", re.I)


def said(v: dict) -> str:
    """A variable's heading, without the World Bank's second telling of the
    year: 2021 [YR2021]. Jan 2025 (£) is Jan 2025, and the £ is told apart."""
    return _head(v)[0]


_IN_BRACKETS = re.compile(r"(.*\S) \(([^()\d]{1,12})\)")


def _head(v: dict) -> tuple[str, str]:
    """A variable's heading, and the unit after it where it is a time: ("Jan 2025", "£")."""
    whole = re.sub(r"\s*\[YR\d{4}\]$", "", " ".join(str(v.get("label") or v["name"]).split()))
    return (m[1], m[2]) if (m := _IN_BRACKETS.fullmatch(whole)) and _a_time(m[1]) else (whole, "")


def _a_time(head: str) -> bool:
    from .ratings import _DAY_PART, DAYS, text_key
    from .sheets import called

    return called([head], ()) != "Sheet" or any(re.fullmatch(day, head.lower().rstrip(".")) for day in DAYS) or bool(_DAY_PART.match(text_key(head)) or _COUNTED.fullmatch(head))


_OF_YEARS = re.compile(r"(^|[^a-z])(years?|periods?|seasons?|sessions?|ay|fy|cohorts?)($|[^a-z])", re.I)


def school_years(df: pd.DataFrame, known: dict[str, dict]) -> list[str]:
    """Years that run across two, written 202122 as the Department for
    Education and the Treasury write them, are labelled 2021/22 and are in
    order. Otherwise they are numbers 101 apart. What to tell the person."""
    found = []
    for i, name in enumerate(df.columns):
        if not _OF_YEARS.search(str(name).replace("_", " ")) or known.get(name, {}).get("values"):
            continue
        s = df.iloc[:, i]
        if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
            continue
        have = s.dropna()
        if len(have) and 1900_01 <= have.iloc[0] <= 2099_99 and (have % 1 == 0).all() and have.nunique() >= 2 and have.between(1900_01, 2099_99).all() and (have % 100 == (have // 100 + 1) % 100).all():
            each = sorted(int(x) for x in have.unique())
            known[name] = {**known.get(name, {}), "values": {str(x): f"{x // 100}/{x % 100:02d}" for x in each}, "measure": "ordinal"}
            found.append(str(name))
    if not found:
        return []
    names = ", ".join(f"“{n}”" for n in found[:4]) + (f" and {len(found) - 4} more" if len(found) > 4 else "")
    return [f"{names} {'holds' if len(found) == 1 else 'hold'} years that run across two, such as 202122, so they are labelled 2021/22 and kept in order."]


def across_two(v: dict) -> bool:
    """Whether a variable holds years labelled 2021/22."""
    said = list((v.get("values") or {}).values())
    return v["type"] == "number" and len(said) > 1 and all(re.fullmatch(r"(19|20)\d\d/\d\d", str(x)) for x in said)


_CLOCK = re.compile(r"(\d{1,2})[:.]([0-5]\d)(?::00)?\s*([ap]m)?", re.I)
EACH = {"Time": "time of day", "Weekday": "day of the week"}                  # what a column is for, where that is not the name of the variable


_BY_WEEKDAY = tuple(re.compile(rf"(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+{x}\s*$", re.I) for x in (r"\d{1,2}[/.]\d{1,2}",))       # Mon 02/09


def days(variables: list[dict]) -> dict[str, pd.Timestamp]:
    """The day each variable is headed with, 06/01/2025 or Mon 6 Jan, as a
    rota or a register has them. Nothing where fewer than three are."""
    from . import textfiles

    at = {v["name"]: said(v) for v in variables if len(said(v)) <= 30 and re.search(r"\d", said(v))}
    for only in (lambda s: textfiles.DATE.match(s), lambda s: any(x.match(s) for x in (*textfiles._NO_YEAR, *_BY_WEEKDAY))):
        some = {n: s for n, s in at.items() if only(s)}
        if len(some) < 3:
            continue
        heads = pd.Series(list(some.values()), dtype=object)
        when = (textfiles.dates(heads) if textfiles.DATE.match(heads[0]) else textfiles.dates_with_no_year(heads) or (None,))[0]
        if when is not None and when.notna().all() and when.is_unique:
            return dict(zip(some, when))
    return {}


def clocks(variables: list[dict]) -> dict[str, int]:
    """The minutes after midnight each variable is headed with, as a smart
    meter's half hours are. Nothing unless six or more run through a day."""
    held = {v["name"]: m for v in variables if (m := _CLOCK.fullmatch(said(v)))}
    at = {n: (int(m[1]) % 12 + 12 * (m[3].lower() == "pm") if m[3] else int(m[1])) * 60 + int(m[2]) for n, m in held.items()}
    turn = list(at.values())
    return at if len(at) >= 6 and all(b > a for a, b in zip(turn, turn[1:-1])) and len(set(turn)) == len(turn) and max(turn) <= 24 * 60 else {}


def in_its_week(variables: list[dict], names: list[str], weeks: pd.Series, called: str) -> dict[str, int]:
    """How many days each of Mon to Sun is from the day its week is known by,
    which is the first of it, or the last under Week ending. Nothing where
    those are not all the same day of the week."""
    from .ratings import DAYS

    of = {v["name"]: said(v).lower().rstrip(".") for v in variables}
    at = {n: next((i for i, day in enumerate(DAYS) if re.fullmatch(day, of[n])), None) for n in names}
    have = weeks.dropna()
    if None in at.values() or not len(have) or have.dt.weekday.nunique() > 1:
        return {}
    by = int(have.iloc[0].weekday())
    ends = re.search(r"(?<![a-z])end", called, re.I)
    return {n: -((by - i) % 7) if ends else (i - by) % 7 for n, i in at.items()}


def through_a_day(v: dict) -> bool:
    """Whether a variable holds times of day, labelled 00:30 and so on."""
    said = list((v.get("values") or {}).values())
    return v["type"] == "number" and len(said) >= 6 and all(_CLOCK.fullmatch(str(x)) for x in said)


def periods(variables: list[dict]) -> tuple[str, list[str]] | None:
    """Columns that hold one measure at different times, headed 2019, 2020 and
    so on, or by months, quarters, days, days of the week or times of day: (what each is, their
    names in turn)."""
    from .ratings import _DAY_PART, _TERM, DAYS, calendar, terms, text_key
    from .sheets import called

    for kind, at in (("Day", days(variables)), ("Time", clocks(variables))):
        if len(at) >= 3 and len({v["type"] for v in variables if v["name"] in at} - {"date"}) == 1 and 2 * len(at) > sum(v["type"] == "number" for v in variables):
            return kind, sorted(at, key=at.get)
    number = [v for v in variables if v["type"] == "number"]
    week = {v["name"]: i for v in number for i, day in enumerate(DAYS) if re.fullmatch(day, said(v).lower().rstrip("."))}
    if len(week) >= 5 and len(set(week.values())) == len(week) and 2 * len(week) > len(number):
        return "Weekday", sorted(week, key=week.get)
    halves = {v["name"]: said(v) for v in number if _DAY_PART.match(text_key(said(v)))}                    # Mon am and Mon pm
    if len(halves) >= 4 and 2 * len(halves) > len(number) and (turn := calendar(list(halves.values()))) and len(set(turn.values())) == len(halves):
        return "Session", sorted(halves, key=lambda n: turn[halves[n]])
    shifts = {v["name"]: i for v in variables for i, day in enumerate(DAYS) if v["type"] == "text" and re.fullmatch(day, said(v).lower().rstrip("."))}      # a rota: E, L, N and Off
    if len(shifts) >= 5 and len(set(shifts.values())) == len(shifts) and 2 * len(shifts) > len(variables) - 2 and any((v.get("stats") or {}).get("distinct", 0) > 2 for v in variables if v["name"] in shifts):
        return "Weekday", sorted(shifts, key=shifts.get)
    school = {v["name"]: said(v) for v in number if _TERM.match(text_key(said(v)))}                          # Autumn, Spring and Summer
    if 2 * len(school) > len(number) and (turn := terms(list(school.values()))) and len(set(turn.values())) == len(school):
        return "Term", sorted(school, key=lambda n: turn[school[n]])
    dated = {said(v): v["name"] for v in number if not v.get("values") and re.search(r"(19|20)\d\d|^[a-z]{3,9}$", said(v), re.I)}
    kind = called([n for n in dated if (called([n], ()) in ("Year", "Month", "Quarter"))], ()) if dated else None
    if kind not in ("Year", "Month", "Quarter"):
        return None
    dated = {n: x for n, x in dated.items() if called([n], ()) in ("Year", "Month", "Quarter")}
    turn = {n: float(n) for n in dated} if all(re.fullmatch(r"\d{4}", n) for n in dated) else calendar(list(dated))
    if len(dated) < 3 or turn is None or len(set(turn.values())) < len(dated) or 2 * len(dated) <= len(number):
        return None
    return kind, sorted(dated.values(), key={x: turn[n] for n, x in dated.items()}.get)


_COUNTED = re.compile(r"(week|wk|day|month|mth|period|hour|hr|quarter|qtr|year|yr)[ _]*(\d{1,3})", re.I)
_IN_FULL = {"wk": "Week", "mth": "Month", "hr": "Hour", "qtr": "Quarter", "yr": "Year"}


def counted(variables: list[dict]) -> tuple[str, list[str]] | None:
    """Wk 1 to Wk 12, as periods() gives them. People asked again each week
    are laid out so too, and rightly, so this is only for somebody who has
    asked for a trend."""
    at = {v["name"]: m for v in variables if v["type"] == "number" and (m := _COUNTED.fullmatch(said(v)) or _COUNTED.fullmatch(v["name"]))}
    turn = {n: int(m[2]) for n, m in at.items()}
    words = {m[1].casefold() for m in at.values()}
    if len(at) < 3 or len(words) > 1 or len(set(turn.values())) < len(at):
        return None
    return _IN_FULL.get(word := words.pop(), word.capitalize()), sorted(at, key=turn.get)


def finding(df, variables: list[dict], found: tuple[str, list[str]] | None = None) -> dict | None:
    """What the data check says of a table with a column for each year, and
    the change that gives each year a row."""
    found = found or periods(variables)
    if not found:
        return None
    from .spans import added_up, left_out

    kind, names = found
    of = {v["name"]: v for v in variables}
    rest = [v["name"] for v in variables if v["name"] not in names and not df.one(v["name"]).isna().all()]
    whole = added_up(df.one, variables, [names]) if len(rest) > 1 and all(of[n]["type"] == "number" for n in names) else []
    rest = [n for n in rest if n not in whole]
    daily = kind in ("Day", "Time")             # one or nought under each day is a register, and under each year perhaps ticks in a survey
    if not any(of[n]["type"] == "text" or (daily or kind in ("Weekday", "Session")) and of[n]["type"] == "date" for n in rest) and len(df) > 1 or not daily and all(df.one(n).nunique() < 3 and len(df) > 5 for n in names):
        return None
    by = [n for n in rest if of[n]["type"] == "date"]
    weekly = f" Each row has its own date in it too, worked out from {said(of[by[0]])}." if kind == "Weekday" and len(by) == 1 and in_its_week(variables, names, df.one(by[0]), said(of[by[0]])) else ""
    word, index = EACH.get(kind, kind.lower()), {"Day": "Date", "Weekday": "Day"}.get(kind, kind)
    several = next((n for n in rest if of[n]["type"] == "text" and MEASURE.search(str(of[n].get("label") or n)) and 2 <= df.one(n).nunique() <= MOST_MEASURES and not df.one(n).isna().any()
                    and not pd.DataFrame({m: df.one(m) for m in rest}).duplicated().any()), None)
    label = next((str(df.one(n).dropna().iloc[0]) for n in rest if of[n]["type"] == "text" and MEASURE.search(str(of[n].get("label") or n)) and df.one(n).nunique() == 1 and " " in str(df.one(n).dropna().iloc[0])), "Value")
    a, z = (said(of[n]) for n in (names[0], names[-1]))
    units = {_head(of[n])[1] for n in names}
    unit = units.pop() if len(units) == 1 else ""
    return {"title": f"A column for each {word}", "names": names, "each": {n: said(of[n]) for n in names},
            "detail": f"{a} to {z} are {len(names)} columns of {'one measure' if not several else 'the same measures'}, a {word} in each. That is right for comparing one {word} with another. "
                      f"To {'compare the days as groups, or by anything else here,' if kind == 'Weekday' else 'chart it over time, or look for a trend,'} it takes a row for each {word}{f", and a column for each of the {df.one(several).nunique()} things under {of[several].get('label') or several}" if several else ""}. Tally can lay it out so in a new file, and leave this one as it is.{weekly}{left_out(whole)}",
            "fix": {"label": f"Make a row for each {word}", "op": "restructure",
                    "args": {"to": "long", "id": rest, "vars": names, "index_name": index, "value_name": "Value", "value_label": (label if not unit or f"({unit})" in label else f"{label or 'Value'} ({unit})")[:200], "periods": True, **({"measures_in": several} if several else {})}}}


# ---------------------------------------------------------------- everybody beside men and women

_FOR_ALL = re.compile(r"(?:grand |overall )?totals?|overall|combined|all|everyone|everybody|both|both sexes|both genders|all (?:the )?(?!of |the time|my |or )[^\W\d]+(?: [^\W\d]+)?|all ages?|(?:total|combined)[ :,(-].{1,40}|[^\W\d]+ total", re.I)
_BY_SEX = {"male", "female", "males", "females", "men", "women", "boys", "girls", "m", "f"}
_NATIONS = {"england", "scotland", "wales", "northern ireland"}
_AN_ANSWER = {"none", "some", "neither", "most", "never", "nobody", "no one", "a few", "part"}


# France among them, and the World is no country. A few that any table of the world's countries or of Europe's has.
_SOME_COUNTRIES = {*"france germany italy spain portugal poland austria belgium denmark finland sweden norway ireland greece hungary romania japan china india brazil mexico canada australia kenya nigeria ghana egypt chile peru colombia "
                   "argentina indonesia thailand malaysia pakistan bangladesh".split(), "united kingdom", "united states", "south africa", "new zealand", "netherlands"}
_THEIR_CODES = {*"FRA DEU ITA ESP PRT POL AUT BEL DNK FIN SWE NOR IRL GRC HUN ROU JPN CHN IND BRA MEX CAN AUS KEN NGA GHA EGY CHL PER COL ARG IDN THA MYS PAK BGD GBR USA ZAF NZL NLD".split()}
_EUROPES_CODES = {*"AT BE BG CY CZ DE DK EE EL ES FI FR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split()}
_SEVERAL_COUNTRIES = re.compile(
    r"(?:the )?(?:whole )?world(?: total| average)?|global(?: total| average)?|arab world|africa|asia|europe|oceania|(?:the )?americas|africa (?:eastern|western) (?:and|&) .*|sub-saharan africa.*|(?:north|northern|east|eastern|west|western|central|middle|southern) africa"
    r"|(?:north|central|latin) america(?: (?:and|&) .*)?|south america|(?:south|east|central|west|south-?east|southern|eastern|western|south-?eastern) asia(?: (?:and|&) .*)?|(?:the )?middle east.*|(?:central|east|eastern|west|western|north|northern|south|southern) europe(?: (?:and|&) .*)?"
    r"|(?:europe|asia)(?: (?:and|&) | )(?:central asia|(?:the )?pacific).*|euro ?(?:area|zone).*|european (?:union|economic area).*|(?:low|lower|high|upper|middle|low (?:and|&) middle|(?:low|lower|upper)[- ]middle)[- ]income(?: countries| economies)?|oecd.*|g7|g20|brics"
    r"|least developed countries.*|heavily indebted poor countries.*|fragile and conflict.*|ibrd only|ida .{1,25}|(?:pre|post|early|late)-demographic dividend|(?:caribbean |other |pacific island )?small states|(?:eu|ea)-?\d\d(?:[ _].*)?", re.I)
_THEIR_GROUPS_CODES = {*"AFE AFW ARB CEB CSS EAP EAR EAS ECA ECS EMU EUU FCS HIC HPC IBD IBT IDA IDB IDX LAC LCN LDC LIC LMC LMY LTE MEA MIC MNA NAC OED OSS PRE PSS PST SAS SSA SSF SST TEA TEC TLA TMN TSA TSS UMC WLD".split()}


def several_countries(answers) -> set[str]:
    """The answers that are groups of countries, in a list of countries: the
    World and High income beside France and Kenya, WLD beside FRA, and
    EU27_2020 beside AT."""
    held = {str(a) for a in answers}
    if len({h.strip().casefold() for h in held} & _SOME_COUNTRIES) >= 3:
        return {h for h in held if _SEVERAL_COUNTRIES.fullmatch(" ".join(h.split()))}
    if len(held & _THEIR_CODES) >= 3:
        return held & _THEIR_GROUPS_CODES
    if len(held & _EUROPES_CODES) >= 5:
        return {h for h in held if re.fullmatch(r"(?:EU|EA)(?:\d\d)?(?:_\d{4})?", h)}
    return set()


def widest(whole: set[str]) -> list[str]:
    """The World first, and the rest by name."""
    return sorted(whole, key=lambda a: (not re.search(r"\bworld$|^WLD$", a, re.I) or "rab" in a, a))


def of_countries(whole: set[str]) -> bool:
    """Whether what everybody_too found is groups of countries, not everybody."""
    return all(_SEVERAL_COUNTRIES.fullmatch(" ".join(a.split())) or a in _THEIR_GROUPS_CODES or re.fullmatch(r"EU|EA", a) for a in whole)


def for_all_of(answers) -> set[str]:
    """The answers that stand for all the others together: Persons beside Male
    and Female, All ages, Total, England among its counties and the United
    Kingdom among its nations."""
    keys = {a: " ".join(str(a).split()).casefold().rstrip(": ") for a in answers}
    held = set(keys.values())
    if places := several_countries(answers):
        return places if len(held) - len(places) > 1 else set()
    if len(held) < 3 or held & _AN_ANSWER or all(len(k) < 4 for k in held) and not held & _BY_SEX:          # ALL is Albania's money
        return set()
    whole = {k for k in held if _FOR_ALL.fullmatch(k)}
    if len(held & _BY_SEX) > 1:
        whole |= held & {"persons", "people", "all persons"}
    if {"m", "f"} <= held and len(held) < 6:            # as Eurostat and the OECD have it, and not the letters of the alphabet
        whole |= held & {"t", "_t"}
    if len(held & _NATIONS) > 2:
        whole |= held & {"united kingdom", "uk", "great britain", "gb", "england and wales"}
    elif len(held) > 5 and not held & (_NATIONS - {"england"}):
        whole |= held & {"england"}
    return {a for a, k in keys.items() if k in whole} if len(held) - len(whole) > 1 else set()


_YEARS = re.compile(r"year|time_?period", re.I)


_TOTALS = re.compile(r"(?:(?:grand|overall) )?totals?:?", re.I)


def everybody_too(read, variables: list[dict], names: list[str] | None = None) -> dict[str, set[str]]:
    """The variables in which some rows are for all of the others together, as
    a published table has a row for Persons beside those for Male and Female:
    {variable: its answers that are for all}. Only where the rest of the file
    is laid out as such a table is: the rows for all are for the same places
    and years as the others, and no two rows are for the same. In a survey
    "All" is an answer like another. read(names) gives a frame."""
    words = [v for v in variables if v["type"] == "text" and 3 <= (v.get("stats") or {}).get("distinct", 0) <= 2_000]
    if not words or len(variables) > 60 or not any(v["type"] == "number" for v in variables):
        return {}
    found = {}
    for v in words:
        if names is not None and v["name"] not in names:
            continue
        answers = read([v["name"]])[v["name"]].dropna()
        if whole := for_all_of(answers.unique()):
            found[v["name"]] = whole
    if not found:
        return {}
    keys = [v["name"] for v in variables if v["type"] in ("text", "date") or v["type"] == "number" and (v.get("measure") in ("nominal", "ordinal") or _YEARS.search(v["name"]) and 1700 < ((v.get("stats") or {}).get("min") or 0) <= ((v.get("stats") or {}).get("max") or 0) < 2200)]
    df = read(keys)
    foot = {n: said for n, said in found.items() if (is_all := df[n].isin(said)).sum() == 1 and is_all.iloc[-1] and _TOTALS.fullmatch(min(said).strip())
            and any(m["name"] != n and m["name"] in df and df[m["name"]].isna().iloc[-1] and df[m["name"]].notna().mean() > 0.8 for m in words)}
    if foot:                                                            # Grand total under the regions, and no rep beside it: the figures of an older month, or it would have gone when the file was opened
        return foot
    df = df[[k for k in keys if df[k].notna().all() and df[k].nunique() > 1]]
    use: list[str] = [n for n in found if n in df]                      # as many of them as it takes to tell the rows apart
    use = [n for i, n in enumerate(use) if not any((df[n].isin(found[n]) == df[m].isin(found[m])).all() for m in use[:i])]          # a code beside each name
    if not use:
        return {}
    for k in df:
        if k in use or not df.duplicated(use).any():
            continue
        if len(df[[*use, k]].drop_duplicates()) > len(df[use].drop_duplicates()):
            use.append(k)
    if df.duplicated(use).mean() > 0.02:
        return {}
    out = {}
    for n, whole in found.items():
        if n not in use:
            continue
        rest = [k for k in use if k != n and df.groupby(n)[k].nunique().max() > 1]          # an area's code says no more than its name
        if not rest:
            if len(df) <= min(60, df[n].nunique()) or several_countries(whole | set(df[n])):                     # Total is an oil company in a long list of firms
                out[n] = whole
            continue
        where = df[rest].astype(str).agg("\0".join, axis=1)
        own = {a: set(g) for a, g in where.groupby(df[n])}
        all_ = set().union(*(own.get(a, set()) for a in whole))
        parts = [s for a, s in own.items() if a not in whole]
        if all_ and sum(len(s & all_) >= 0.8 * len(s) for s in parts) >= 0.8 * len(parts):
            out[n] = whole
    return out


def only(rows: dict[str, set[str]], kept: bool) -> str:
    """The condition that keeps only those rows, or leaves only them out."""
    one = lambda n, said: f"{n} {'in' if kept else 'not in'} ({', '.join(f'\"{a}\"' for a in sorted(said))})" if len(said) > 3 else f" {'or' if kept else 'and'} ".join(f'{n} {"=" if kept else "<>"} "{a}"' for a in sorted(said))
    return " and ".join(f"({one(n, said)})" if kept and len(said) > 1 else one(n, said) for n, said in rows.items())
