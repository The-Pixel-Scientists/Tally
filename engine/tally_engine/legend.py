# SPDX-License-Identifier: Apache-2.0
"""What the numbers of a column stand for, where its heading says so itself:
Satisfaction (1 = Very poor, 5 = Very good), Sex [1: Male, 2: Female]."""

from __future__ import annotations

import re

import pandas as pd

ENOUGH = 0.9            # of the answers that must be ones the heading speaks of
_BRACKETS = re.compile(r"[(\[{]([^()\[\]{}]{5,300})[)\]}]")
_RANGE = re.compile(r"^(?:on )?(?:an? )?(?:scale )?(?:of |from )?(-?\d{1,3})\s*(?:-|\u2013|\u2014|to|\.\.)\s*(\d{1,3})(?: scale)?\s*(?:$|[,;:.]\s*|\s(?=where|with|\d))(?:where |with )?", re.I)
_LETTERS = r"[^\W\d_]"
_BETWEEN = r"\s*(?:[,;/|.&]\s*(?:(?:and|to)\s+)?|\s(?:and|to|[-\u2013\u2014])\s+|\s)\s*"
_NUMBER = r"-?\d{1,3}"


def _pairs(text: str, code: str, sep: str) -> dict[str, str] | None:
    """The codes and words of a legend that is all of one form: 1 = No, 2 = Yes."""
    item = rf"(?<![\w-])({code})\s*{sep}\s*({_LETTERS}.*?)(?=\s*[.;,]?\s*$|{_BETWEEN}{code}\s*{sep}\s*{_LETTERS})"
    found, at = {}, 0
    for m in re.finditer(item, text):
        if not re.fullmatch(_BETWEEN if at else r"\s*", text[at:m.start()]) or m[1] in found:
            return None
        found[m[1]] = m[2].strip(" ,;")
        at = m.end()
    return found if found and not text[at:].strip(" .;,") and all(len(w) <= 60 for w in found.values()) else None


def _reversed(text: str) -> dict[str, str] | None:
    """Very poor = 1, Very good = 5."""
    parts = [re.fullmatch(rf"({_LETTERS}[^=]*?)\s*[=:]\s*({_NUMBER})", p.strip()) for p in re.split(r"[,;/|]", text) if p.strip()]
    found = {m[2]: m[1] for m in parts if m}
    return found if found and len(found) == len(parts) else None


def said_in(text: str, bracketed: bool) -> tuple[dict[str, str], tuple[int, int] | None] | None:
    """The labels that a piece of a heading gives, and the ends of the scale
    where it names them: 1-5, 5 = best."""
    text = " ".join(text.split())
    ends = None
    if m := _RANGE.match(text):
        ends, text = (int(m[1]), int(m[2])), text[m.end():]
        if not ends[0] < ends[1]:
            return None
    found = _pairs(text, _NUMBER, "=") or _reversed(text) or _pairs(text, _NUMBER, ":")
    if not found and bracketed:
        found = _pairs(text, _NUMBER, r"\s[-\u2013\u2014]\s") or _pairs(text, _NUMBER, r"(?:\s(?:is|being|means)\s|\)|\s)") or _pairs(text, "[A-Z]{1,3}", "[=:]")
    if not found and not bracketed:
        found = _pairs(text, _NUMBER, r"\.\s")
        if found and [*found] != [str(int(next(iter(found))) + i) for i in range(len(found))]:
            found = None
    if not found or len(found) < (1 if ends else 2):
        return None
    return found, ends


def of_heading(heading: str) -> tuple[str, dict[str, str], tuple[int, int] | None] | None:
    """What a heading asks, without the legend in it, and what the legend says."""
    if not any(c.isdigit() or c in "=:" for c in heading):
        return None
    for m in _BRACKETS.finditer(heading):
        if got := said_in(m[1], True):
            asked = f"{heading[:m.start()].rstrip()} {heading[m.end():].lstrip()}"
            break
    else:                                       # Smoker 0=No 1=Yes, and Smoker: 0=No, 1=Yes
        m = re.search(rf"(?<=[\s:;,.?-])(?:{_NUMBER}\s*=|[01]\.\s+{_LETTERS}|{_LETTERS}[^=:;,.?]*=\s*\d)", heading)
        if not m or (got := said_in(heading[m.start():], False)) is None:
            return None
        asked = heading[:m.start()]
    asked = re.sub(r"\s+", " ", asked).strip(" :;,-\u2013\u2014|/")
    if got[1] or len(got[0]) == 2:
        asked = re.sub(r"[\s,]*\b\d{1,2}\s?[-\u2013]\s?\d{1,2}$", "", asked) or asked           # Rating 1-5 (1 = awful, 5 = great)
    return (asked, *got) if asked else None


def _fits(s: pd.Series, codes: dict[str, str], ends: tuple[int, int] | None) -> tuple[bool, tuple[int, int] | None]:
    """Whether the answers are those the legend speaks of, and the ends of
    the scale where it names only some of them."""
    said = s.dropna()
    if not len(said):
        return False, None
    if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return not any(c.lstrip("-").isdigit() for c in codes) and said.astype(str).str.strip().isin(list(codes)).mean() >= ENOUGH, None
    if not all(c.lstrip("-").isdigit() for c in codes):
        return False, None
    from .ratings import NO_ANSWER

    apart = {int(c) for c, w in codes.items() if NO_ANSWER.search(w)}
    named = sorted(int(c) for c in codes if int(c) not in apart)
    if not named:
        return False, None
    low, high = ends or (named[0], named[-1])
    if said.isin([*named, *apart]).mean() >= ENOUGH and not ends:
        return True, (low, high) if len(named) == 2 and high - low > 1 else None
    return bool(0 < high - low <= 100 and all(low <= n <= high for n in named) and (said.between(low, high) | said.isin(list(apart))).mean() >= ENOUGH), (low, high)


def read(df: pd.DataFrame, known: dict[str, dict]) -> tuple[pd.DataFrame, list[str]]:
    """The file with such headings cut to what they ask, their legends kept
    as labels of the answers. What to tell the person."""
    from .ratings import NO_ANSWER, in_order

    names, told = {}, []
    held = {str(c).strip().lower() for c in df.columns}
    for i, col in enumerate(df.columns):
        about = known.get(col) or {}
        heading = str(about.get("label") or col)
        if about.get("values") or (found := of_heading(heading)) is None:
            continue
        asked, codes, ends = found
        fits, scale = _fits(df.iloc[:, i], codes, ends)
        if not fits:
            continue
        label = f"{asked} ({scale[0]} to {scale[1]})" if scale else asked
        about = known.setdefault(col, {}) | {"label": label, "values": codes}
        if scale and scale[1] - scale[0] >= 10:             # as a column of 0 to 10 with no words is taken
            about.setdefault("measure", "scale")
        elif not scale and len(codes) > 2 and in_order(tuple(w for w in codes.values() if not NO_ANSWER.search(w))) is None:
            about.setdefault("measure", "nominal")          # North, South and East
        known[col] = about
        if str(col) == heading and asked.lower() not in held:
            held.add(asked.lower())
            names[col] = asked
        told.append((asked, codes))
    if not told:
        return df, []
    for was, now in names.items():
        known[now] = known.pop(was)
    asked, codes = told[0]
    some = ", ".join(f"{c} is “{w}”" for c, w in list(codes.items())[:3])
    many = f"The headings of {len(told):,} columns say" if len(told) > 1 else f"The heading of “{asked}” says"
    return df.rename(columns=names), [f"{many} what the answers stand for, so these are kept as their labels{f', such as in “{asked}”, where' if len(told) > 1 else ':'} {some}{' and so on' if len(codes) > 3 else ''}."]
