# SPDX-License-Identifier: Apache-2.0
"""Two answers that mean one thing and are not spelt alike: Tues and
Tuesday, US and USA, Daily and Every day, "1-2 yrs" and "1-2 years", or TRUE
and 1 where two files were put together.

Only what cannot be meant apart is here. England is not the United Kingdom,
a girl among women may be a child, and "£30k+" is not ">£30k". Nothing is
changed where only one of the ways is in the column."""

from __future__ import annotations

import re

MOST = 5_000                    # different answers: past it they are what people wrote, and not a list

# The first of each that a column holds is the one the others are taken for.
_ALIKE = (
    ("united states", "united states of america", "the united states", "usa", "the usa", "us", "the us"), ("united kingdom", "the united kingdom", "uk", "the uk"), ("great britain", "gb"),
    ("united arab emirates", "uae"), ("new zealand", "nz"), ("republic of ireland", "roi"),
    ("daily", "every day", "everyday", "each day", "once a day", "once daily"), ("weekly", "once a week", "every week", "each week", "once weekly"),
    ("fortnightly", "once a fortnight", "every fortnight", "every two weeks", "every 2 weeks"), ("monthly", "once a month", "every month", "each month", "once monthly"),
    ("yearly", "annually", "once a year", "every year", "each year"), ("twice a week", "twice weekly", "2 times a week", "two times a week"), ("twice a day", "twice daily", "2 times a day", "two times a day"),
    ("small", "sml", "sm"), ("medium", "med"), ("large", "lge", "lrg"), ("extra large", "x large", "xl"), ("extra small", "x small", "xs"),
)
_DAYS = {short: day for day, others in {
    "monday": "mon", "tuesday": "tue tues", "wednesday": "wed weds", "thursday": "thu thur thurs", "friday": "fri", "saturday": "sat", "sunday": "sun"}.items() for short in (day, *others.split())}
_MONTHS = {short: month for month, others in {
    "january": "jan", "february": "feb", "march": "mar", "april": "apr", "may": "", "june": "jun", "july": "jul", "august": "aug", "september": "sep sept", "october": "oct", "november": "nov", "december": "dec"}.items()
    for short in (month, *others.split())}
_YES, _NO = {"yes", "true", "1"}, {"no", "false", "0"}
_LETTERS = {"y": "yes", "n": "no", "t": "true", "f": "false"}
_CHILDREN = re.compile(r"\b(boys?|girls?|child(ren)?)\b")

_FROM_TO = re.compile(r"(?<=[\dkm%+])(?:\s*[-\u2010-\u2014]\s*| to )(?=[<>£$€]?\d)")
_NO_GAP = re.compile(r"(?<=\d)\s*(yrs?|years?|hrs?|hours?|mins?|minutes?|mths?|months?|wks?|weeks?|days?)\b")
_WHOLE = {"y": "years", "h": "hours", "mi": "minutes", "mt": "months", "mo": "months", "w": "weeks", "d": "days"}
_BETWEEN = re.compile(r"(?<=[^\W\d_])\s*[:;,/]\s*(?=[^\W\d_])|(?<=[^\W\d_])\s+[-\u2010-\u2014]\s+(?=[^\W\d_])")


def _loose(k: str) -> str:
    """An answer without what is a matter of taste: the gaps round a dash,
    a colon or a comma between words, and yrs for years."""
    if any(c.isdigit() for c in k):
        k = _NO_GAP.sub(lambda m: " " + (_WHOLE.get(m[1][:2]) or _WHOLE[m[1][0]]), _FROM_TO.sub("-", k))
    return k if k.isalnum() else " ".join(_BETWEEN.sub(" ", k).split())


def meant(held: set[str]) -> dict[str, str]:
    """Which of these answers, as text_key has them, stand for another that is there."""
    if not 1 < len(held) <= MOST:
        return {}
    for table in (_DAYS, _MONTHS):
        if held <= table.keys():
            return {k: table[k] for k in held if table[k] != k}
    whole = {_LETTERS.get(k, k) for k in held}
    if whole <= _YES | _NO and whole & _YES and whole & _NO and max(len(whole & _YES), len(whole & _NO)) > 1:
        yes, no = ("yes", "no") if whole & {"yes", "no"} else ("true", "false")
        return {k: said for k in held if (said := yes if _LETTERS.get(k, k) in _YES else no) != k}
    out: dict[str, str] = {}
    for group in _ALIKE:
        there = [k for k in group if k in held]
        out |= {k: there[0] for k in there[1:]}
    if held & {"male", "female"} and held & {"man", "woman"} and not any(map(_CHILDREN.search, held)):
        out |= {k: said for k, said in (("man", "male"), ("woman", "female")) if k in held}
    loose: dict[str, str] = {}
    for k in sorted(held, key=lambda k: (len(k), k)):
        first = loose.setdefault(_loose(k), k)
        if first != k and k not in out:
            out[k] = first
    return out


# ---------------------------------------------------------------- slips of the keyboard

LEAST = 5                       # letters in a word, below which one letter more or less is another word, though Yrok is York
OFTEN = 10                      # cases of the answer that was meant, and how many times as many as of the slip
_A_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?$")


def _one_letter_out(a: str, b: str) -> bool:
    """Whether one letter left out, put in, changed or swapped with the next
    makes one word the other. The first letter has to be right: likely and
    unlikely, or Harry and Barry, are no slip."""
    if a == b or abs(len(a) - len(b)) > 1 or a[:1] != b[:1]:
        return False
    k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if len(a) == len(b):
        return a[k + 1:] == b[k + 1:] or a[k:k + 2] == b[k:k + 2][::-1] and a[k + 2:] == b[k + 2:]
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return long[k + 1:] == short[k:]


def slips(cases: dict[str, int]) -> dict[str, str]:
    """Answers that one or two people gave and that are one letter from an
    answer of many: Leds for Leeds, Stongly agree for Strongly agree.
    cases: how many have each answer, spelt one way (best_spelling). Only
    a person can say that it was a slip, so it is asked and not done."""
    if not 1 < len(cases) <= 500:
        return {}
    said = {a: a.casefold().split() for a in cases if not any(c.isdigit() for c in a)}
    often = [(a, w) for a, w in said.items() if cases[a] >= OFTEN]
    out = {}
    for a, words in said.items():
        n = cases[a]
        meant_by = [b for b, w in often if n <= max(2, cases[b] / 50) and cases[b] >= OFTEN * n and len(w) == len(words) and sum(x != y for x, y in zip(words, w)) == 1
                    and all(x == y or (len(y) >= LEAST or len(y) == LEAST - 1 and sorted(x) == sorted(y)) and _A_WORD.match(x) and _A_WORD.match(y) and _one_letter_out(x, y) for x, y in zip(words, w))]
        if len(meant_by) == 1:
            out[a] = meant_by[0]
    return out
