# SPDX-License-Identifier: Apache-2.0
"""A register: a row for each person, a column for each day or session, and a
mark in each cell for whether they were there. As it stands no analysis can
use it, as the marks are as many variables as there were days. What it is
kept for is how often each person came, and that is a number for each of
them, to be compared between classes or set beside a mark.

The marks are P and A, a tick and a cross, 1 and 0, or the codes of a school
in England (/ and \\ for a morning and an afternoon, then a letter for why
somebody was not there). A register is told by its headings, by whose rows
they are and by its marks, all three, as birds are present and absent too.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .datasets import Problem, clean_name, missing_mask
from .published import days, said

FEWEST = 4                      # days, before a file is a register
MOST_MARKS = 16                 # different marks in one

_TICKS = {"✓", "✔", "✅", "☑", "√"}
THERE = {"p", "present", "attended", "here", "in", "came", "attending", "yes", "y", "1", "true", *_TICKS}
LATE = {"l", "late", "lt"}
NOT_THERE = {"a", "absent", "did not attend", "dna", "not present", "missed", "no show", "out", "no", "n", "0", "false", "✗", "✘", "❌", "☒", "x", "×", "s", "sick", "ill", "i", "illness", "h", "hol", "holiday",
             "on holiday", "leave", "on leave", "al", "annual leave", "m", "medical", "e", "excused", "apologies", "apols", "u", "ua", "unauthorised", "o", "other", "aa", "authorised", "excluded", "t"}
# No day that somebody could have come on, so it counts for them and against them in nothing.
NEITHER = {"-", "–", "—", "#", "n/a", "na", "closed", "cancelled", "canceled", "bank holiday", "half term", "inset", "not enrolled", "not started", "left", "not required", "nr", "z"}
# The attendance codes of schools in England, which are told by the strokes and mean what they mean only beside them.
_SCHOOL_THERE, _SCHOOL_LATE = {"/", "\\", "b", "k", "p", "v", "w", "j", "present"}, {"l", "late"}
_SCHOOL_NOT = {"c", "c1", "c2", "e", "g", "h", "i", "j1", "m", "n", "o", "r", "s", "t", "u"}
_SCHOOL_NEITHER = {"d", "q", "x", "y", "z", "#", "-", *(f"y{i}" for i in range(1, 8))}
# Marks that say who was there wherever they are found. Yes and 1 under a day could be anything a diary asks.
_TELLING = {"p", "present", "/", "\\", "attended", "here", "absent", "late", "did not attend", "dna"}

_WHOSE = r"(pupil|student|learner|member|player|child|volunteer|attendee|delegate|trainee|apprentice|staff|employee|singer|swimmer|dancer|cadet|scout|runner|councillor|trustee|governor|director)"
_NAMES = re.compile(rf"(^|[^a-z])(full |first |last |fore|sur)?names?([^a-z]|$)|(^|[^a-z]){_WHOSE}s?( ?(id|no|num|number|code|ref|name))?([^a-z]|$)", re.I)
_CARED_FOR = re.compile(r"(^|[^a-z])(participant|patient|client|subject|person)s?( ?(id|no|num|number|code|ref|name))?([^a-z]|$)", re.I)
_AT_WORK = re.compile(r"(^|[^a-z])(staff|employee)", re.I)
_SESSION = re.compile(r"(session|lesson|class|meeting|practice|training|rehearsal|workshop|seminar|lecture|tutorial|club)\s*\d{1,3}", re.I)
_A_DAY = re.compile(r"((mon|tue|wed|thu|fri|sat|sun)[a-z]*,? )?\d{1,2}((st|nd|rd|th)?[-/. ](jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|/\d{1,2})", re.I)      # 2 Sep and 02/09, with no year
_HALF = re.compile(r"(.{2,24}?)[ ,(/-]{1,3}(am|pm|a\.m\.?|p\.m\.?|morning|afternoon)\)?", re.I)
_WEEK = re.compile(r"(week|wk|day|w|d)\s*\d{1,3}", re.I)


RATE = "Attendance (%)"


def heads(variables: list[dict]) -> list[str]:
    """The columns headed with a day or a session, whatever is in them."""
    return _heads(variables)[0]


def halves(variables: list[dict]) -> dict[str, tuple]:
    """The day and the half of it, AM or PM, of each column headed with both,
    as a school marks them: 05/01/2026 AM, or Mon PM."""
    told = {v["name"]: m for v in variables if (m := _HALF.fullmatch(said(v).replace("_", " ").strip()))}
    each = list(dict.fromkeys(m[1].strip() for m in told.values()))
    at = days([{"name": d, "label": d} for d in each])
    if len(at) < len(each):
        from .ratings import DAYS
        at = {d: i for d in each if (i := next((i for i, day in enumerate(DAYS) if re.fullmatch(day, d.lower().rstrip("."))), None)) is not None}
    if len(told) < FEWEST or len(at) < len(each):
        return {}
    both = {n: (m[1].strip(), "PM" if m[2].lower().startswith(("p", "after")) else "AM") for n, m in told.items()}
    ordered = sorted(both, key=lambda n: (at[both[n][0]], both[n][1]))
    return {n: (at[both[n][0]] if isinstance(at[both[n][0]], pd.Timestamp) else both[n][0], both[n][1]) for n in ordered}


def _heads(variables: list[dict]) -> tuple[list[str], str]:
    """The columns that are a day or a session each, and what to call one."""
    if parts := halves(variables):
        return list(parts), "session"
    at = days(variables)
    if len(at) >= FEWEST:
        return sorted(at, key=at.get), "day"
    for shape, word in ((_A_DAY, "day"), (_SESSION, "session"), (_WEEK, "week")):
        names = [v["name"] for v in variables if shape.fullmatch(said(v).replace("_", " ").strip())]
        if len(names) >= FEWEST:
            return names, "day" if re.match(r"d", said(next(v for v in variables if v["name"] == names[0])), re.I) else word
    return [], ""


def _mark(x) -> str:
    if isinstance(x, (float, np.floating, int, np.integer)) and not isinstance(x, bool):
        return f"{x:g}"
    return " ".join(str(x).split()).lower().rstrip(".")


def what_marks_say(marks: set[str], at_work: bool = False, blanks: bool = False) -> dict[str, str] | None:
    """there, late, not or neither for each mark, or None where one of them
    is not a mark of a register, or they do not tell the two apart."""
    if marks & {"/", "\\"}:
        kinds = (("there", _SCHOOL_THERE), ("late", _SCHOOL_LATE), ("not", _SCHOOL_NOT | (NOT_THERE - {"x", "y"})), ("neither", _SCHOOL_NEITHER | NEITHER))
    else:
        kinds = (("there", THERE), ("late", set() if at_work else LATE), ("not", NOT_THERE | ({"l"} if at_work else set())), ("neither", NEITHER))
    out = {m: next((kind for kind, held in kinds if m in held), None) for m in marks}
    if marks == {"x"} or marks == {"×"}:            # an x and nothing else is a tick
        out = dict.fromkeys(marks, "there")
    elif marks & {"x", "×"} and not marks & (_TICKS | {"/", "\\"}):
        return None                                 # beside a P, an x is anybody's guess
    if None in out.values() or "there" not in out.values() or not blanks and "not" not in out.values():
        return None
    return out


def finding(read, rows: int, variables: list[dict]) -> dict | None:
    """The days of a register and what its marks say; None where the file is
    none. done: how often each came is in it already."""
    if not 5 <= rows <= 20_000 or len(variables) < FEWEST + 1:
        return None
    names, word = _heads(variables)
    if not names or len(names) > 400:
        return None
    of = {v["name"]: v for v in variables}
    whose = [v for v in variables if v["name"] not in names and (_NAMES.search(told := said(v).replace("_", " ")) or _CARED_FOR.search(told))]
    if not whose:
        return None
    held = {n: read(n).mask(missing_mask(read(n), of[n])) for n in names}
    held = {n: s for n, s in held.items() if s.notna().any()}
    if len(held) < FEWEST or any(s.nunique() > MOST_MARKS for s in held.values()):
        return None
    marks = {_mark(x) for s in held.values() for x in s.unique() if x == x and x is not None}
    if len(marks) > MOST_MARKS or not marks:
        return None
    if len(pd.DataFrame({v["name"]: read(v["name"]) for v in whose[:4]}).drop_duplicates()) < 0.9 * rows:       # first names and surnames, which are one person's together
        return None
    bare = not marks & _TELLING                     # 1 and 0, Yes and No, or ticks
    if bare and (word == "week" or word == "day" and not any(_NAMES.search(said(v).replace("_", " ")) for v in whose)):
        return None
    says = what_marks_say(marks, any(_AT_WORK.search(said(v)) for v in whose), any(s.isna().any() for s in held.values()))
    if says is None:
        return None
    blank_is_not = "not" not in says.values()       # nothing but ticks: an empty cell is somebody who was not there
    came, marked, late = count(held, says, blank_is_not)
    if marked.sum() == 0 or came.sum() == marked.sum():
        return None
    rate = 100 * came / marked.where(marked > 0)
    said_so = lambda x: np.allclose(x, came, equal_nan=True) or np.allclose(x, rate, atol=0.51, equal_nan=True) or np.allclose(x, rate / 100, atol=0.0051, equal_nan=True)
    done = any(said_so(read(v["name"])) for v in variables if v["name"] not in names and v["type"] == "number")
    return {"done": done, "names": list(held), "word": word, "says": says, "blank_is_not": blank_is_not, "came": int(came.sum()), "marked": int(marked.sum()), "late": bool(late.sum())}


def count(held: dict[str, pd.Series], says: dict[str, str], blank_is_not: bool) -> tuple[pd.Series, pd.Series, pd.Series]:
    """For each row: how often there, late included, out of how many, and how
    often late."""
    kind = pd.DataFrame({n: s.astype(object).map(lambda x: says.get(_mark(x), "") if x == x and x is not None else "not" if blank_is_not else "") for n, s in held.items()})
    late = (kind == "late").sum(axis=1)
    came = (kind == "there").sum(axis=1) + late
    return came, came + (kind == "not").sum(axis=1), late


def told(found: dict, as_typed: dict[str, str] | None = None) -> str:
    """Which marks count as there and which do not, in a sentence or two."""
    shown = as_typed or {}
    by = {k: [shown.get(m, m) for m in sorted(found["says"]) if found["says"][m] == k] for k in ("there", "late", "not", "neither")}
    both = lambda some: some[0] if len(some) == 1 else ", ".join(some[:-1]) + f" and {some[-1]}"
    there, late, no, neither = (by[k] for k in ("there", "late", "not", "neither"))
    out = f"{both(there + late)} {'counts' if len(there + late) == 1 else 'count'} as there{f' ({both(late)} as late)' if late else ''}"
    out += f", and {both(no)} as not." if no else ", and an empty cell as not."
    if neither:
        out += f" {both(neither)} {'counts' if len(neither) == 1 else 'count'} as neither."
    return out


def typed(read, found: dict) -> dict[str, str]:
    """Each mark as it stands in the file, P and not p."""
    out: dict[str, str] = {}
    for n in found["names"]:
        for x in read(n).dropna().unique():
            out.setdefault(_mark(x), " ".join(str(x).split()) if isinstance(x, str) else _mark(x))
    return out


def each_day(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """The register added up the other way, in a new file: a row for each
    day or session, with how many were there and out of how many."""
    from .datasets import adopt_frame

    variables = [v for v in meta["variables"] if v["name"] in df.columns]
    found = finding(lambda n: df[n], len(df), variables)
    if not found:
        raise Problem(NONE)
    of = {v["name"]: v for v in variables}
    names, word = found["names"], found["word"].capitalize()
    held = {n: df[n].mask(missing_mask(df[n], of[n])) for n in names}
    each = {n: [int(x.sum()) for x in count({n: held[n]}, found["says"], found["blank_is_not"])] for n in names}
    came, marked, late = (np.array([each[n][k] for n in names], dtype="float64") for k in range(3))
    marked[marked == 0] = np.nan                    # a day when it was closed
    at, headed = days(variables), [said(of[n]) for n in names]
    figures = [re.search(r"(\d+)\D*$", h) for h in headed]
    if all(n in at for n in names):
        when = pd.Series([at[n] for n in names])
    elif all(re.fullmatch(r"\D*\d+", h) for h in headed) and len({f[1] for f in figures}) == len(names):       # Week 9 comes before Week 10
        when = pd.Series([float(f[1]) for f in figures])
    else:
        when = pd.Series(headed, dtype=object)
    out = pd.DataFrame({word: when, "Number_there": np.where(np.isnan(marked), np.nan, came), "Out_of": marked, "Attendance": 100 * came / marked})
    known = {word: {"label": word}, "Number_there": {"label": "Number there", "measure": "scale", "decimals": 0}, "Out_of": {"label": "Out of how many", "measure": "scale", "decimals": 0},
             "Attendance": {"label": RATE, "measure": "scale", "decimals": 1}}
    if found["late"]:
        out["Number_late"] = np.where(np.isnan(marked), np.nan, late)
        known["Number_late"] = {"label": "Number late", "measure": "scale", "decimals": 0}
    if (parts := halves(variables)) and all(n in parts for n in names):
        out = out.drop(columns=word)
        out.insert(0, "Day", pd.Series([parts[n][0] for n in names]))
        out.insert(1, "Half", pd.Series([parts[n][1] for n in names], dtype=object))
        known = {"Day": {"label": "Day"}, "Half": {"label": "Morning or afternoon", "measure": "nominal"}, **{n: k for n, k in known.items() if n != word}}
    made, info = adopt_frame(out, known)
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (each {found['word']})"), "df": made, "known": {v["name"]: v for v in info}},
            "say": f"Made a file of {len(made):,} rows, one for each {found['word']}. {told(found, typed(lambda n: held[n], found))}"}


NONE = "This is not a register that Tally can read. It takes a row for each person, and a column headed with a day or a session for each time, holding marks such as P and A."


def attendance(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """How often each person was there, as a number and as a percentage, from
    the marks of a register. It works the register out again itself, so a
    later term's has its own days."""
    from .transforms import free_name

    variables = [v for v in meta["variables"] if v["name"] in df.columns]
    found = finding(lambda n: df[n], len(df), variables)
    if not found or found["done"]:
        raise Problem("How often each person was there is in this file already." if found else NONE)
    of = {v["name"]: v for v in variables}
    held = {n: df[n].mask(missing_mask(df[n], of[n])) for n in found["names"]}
    came, marked, late = count(held, found["says"], found["blank_is_not"])
    out, known, taken = df.copy(), {}, list(df.columns)
    many = len(found["names"])

    def add(name: str, label: str, values, decimals: int) -> str:
        made = free_name(name, taken)
        taken.append(made)
        out[made] = values.astype("float64")
        known[made] = {"label": clean_name(label, 200), "measure": "scale", "decimals": decimals}
        return made
    some = marked > 0
    a = add("Times_there", f"Times there, of {many} {found['word']}s", came.where(some), 0)
    b = add("Attendance", RATE, 100 * came / marked.where(some), 1)
    c = add("Times_late", "Times late", late.where(some), 0) if found["late"] else None
    names = f"{a}, {b} and {c}" if c else f"{a} and {b}"
    return {"df": out, "known": known, "say": f"{names} made. Over everybody, {100 * found['came'] / found['marked']:.0f}% were there. {told(found, typed(lambda n: held[n], found))}"
            + (" A cell with nothing in it was left out." if not found["blank_is_not"] and any(s.isna().any() for s in held.values()) else "")}
