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
    ("telephone", "phone", "tel"), ("telephone call", "phone call"), ("northern ireland", "n ireland", "ni"), ("not sure", "unsure"),
    ("double", "dbl", "dble"), ("single", "sgl", "sngl"), ("manager", "mgr", "mngr"), ("assistant", "asst"), ("standard", "std"), ("executive", "exec"),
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

# What is numbered, and how it is written short: Year 7, Yr 7, Y7 and, beside those, 7.
_NUMBERED = {short: kind for kind, others in {
    "year": "yr y", "week": "wk w", "day": "d", "grade": "gr g", "level": "lvl lev l", "stage": "stg s", "phase": "ph p", "group": "grp gp g", "class": "cl c", "band": "b", "type": "t", "room": "rm r", "set": "s",
    "quarter": "qtr q", "session": "sess s", "block": "blk b", "zone": "z", "tier": "t", "key stage": "ks", "category": "cat c", "wave": "w", "round": "rd r", "ward": "", "unit": "u", "form": "f", "visit": "v",
    "cohort": "", "site": "", "team": "", "floor": "", "batch": ""}.items() for short in (kind, *(f"{kind}/{s}" for s in others.split()))}
_KINDS: dict[str, set[str]] = {}
for _short, _kind in _NUMBERED.items():
    _KINDS.setdefault(_short.rsplit("/", 1)[-1], set()).add(_kind)
_ONE_OF_THEM = re.compile(r"((?![ivx]+$)[a-z]+(?: stage)?)?[ .]*(?:no[ .]*)?(\d{1,3}|i{1,3}|iv|vi{0,3}|ix|x)([a-z]?)")
_LETTERED = re.compile(r"(?:([a-z]{2,})[ .]+)?([a-z])")                                      # Class A and A
_ROMAN = {r: str(i + 1) for i, r in enumerate("i ii iii iv v vi vii viii ix x".split())}
_ORDINALS = {w: d for w, d in zip("first second third fourth fifth sixth seventh eighth ninth tenth".split(), "1st 2nd 3rd 4th 5th 6th 7th 8th 9th 10th".split())}
_DIGITS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
IN_WORDS = {*_ORDINALS, *_DIGITS}
_HALVES = {"am": "morning", "pm": "afternoon"}
# What adds nothing to the name before it, where the name is there by itself: Castle and Castle ward.
FEW_KINDS = 30                  # crops, or answers to a question; in a longer list King and Kings are two counties
MOST_KINDS = 60                 # wards or teams in a list; among more, Night and Night Branch are two paintings
_ITS_KIND = re.compile(r"(.*[^\W\d_]{2}) (ward|team|department|dept|branch|division)")

_FROM_TO = re.compile(r"(?<=[\dkm%+])(?:\s*[-\u2010-\u2014]\s*| to )(?=[<>£$€]?\d)")
_NO_GAP = re.compile(r"(?<=\d)\s*(yrs?|years?|hrs?|hours?|mins?|minutes?|mths?|months?|wks?|weeks?|days?)\b")
_WHOLE = {"y": "years", "h": "hours", "mi": "minutes", "mt": "months", "mo": "months", "w": "weeks", "d": "days"}
_BETWEEN = re.compile(r"(?<=[^\W\d_])\s*[:;,/]\s*(?=[^\W\d_])|(?<=[^\W\d_])\s+[-\u2010-\u2014]\s+(?=[^\W\d_])")


def _loose(k: str) -> str:
    """An answer without what is a matter of taste: the gaps round a dash,
    a colon or a comma between words, yrs for years, and whether well being
    is one word."""
    if all(w in _DAYS or w == "to" for w in k.split()):               # Mon-Fri and Monday-Friday
        return " ".join(_DAYS.get(w, w) for w in k.split())
    if any(c.isdigit() for c in k):
        k = _NO_GAP.sub(lambda m: " " + (_WHOLE.get(m[1][:2]) or _WHOLE[m[1][0]]), _FROM_TO.sub("-", k))
    k = k if k.isalnum() else " ".join(_BETWEEN.sub(" ", k).split())
    return k.replace(" ", "") if len(k) >= 5 and k.count(" ") <= 1 and k.replace(" ", "").isalpha() else k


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
    if held <= {*_HALVES, *_HALVES.values()}:
        return {k: _HALVES[k] for k in held if _HALVES.get(k) in held}
    if numbered := _numbered(held):
        return numbered
    out: dict[str, str] = {}
    for words in (_ORDINALS, _DIGITS):
        out |= {k: words[k] for k in held if words.get(k) in held}
    kinds: dict[str, set[str]] = {}
    for k in held:
        if m := _ITS_KIND.fullmatch(k):
            kinds.setdefault(m[1], set()).add(k)
    out |= {next(iter(ks)): name for name, ks in kinds.items() if len(ks) == 1 and name in held and len(held) <= MOST_KINDS}
    for group in _ALIKE:
        there = [k for k in group if k in held]
        out |= {k: there[0] for k in there[1:]}
    if held & {"male", "female"} and held & {"man", "woman"} and not any(map(_CHILDREN.search, held)):
        out |= {k: said for k, said in (("man", "male"), ("woman", "female")) if k in held}
    one = {many: k for k in held for many in _plurals(k) if many in held} if len(held) <= FEW_KINDS else {}
    out |= {many: k for many, k in one.items() if many not in out}
    loose: dict[str, str] = {}
    for k in sorted(held, key=lambda k: (len(k), k)):
        first = loose.setdefault(_loose(k), k)
        if first != k and k not in out:
            out[k] = first
    return out


def _plurals(k: str) -> list[str]:
    """tomatoes for tomato, and runner beans for runner bean."""
    if len(k) < 4 or not k.replace(" ", "").isalpha() or k.endswith("s"):
        return []
    return [k + "s", k + "es", *([k[:-1] + "ies"] if re.search(r"[^aeiou]y$", k) else [])]


def _numbered(held: set[str]) -> dict[str, str]:
    """Year 7, Yr 7, Y7 and 7, Stage 2 and Stage II, or Class A and A, where
    every answer is one of a single numbered or lettered kind. The words are
    kept, as in Year 7."""
    if all(ms := [_LETTERED.fullmatch(k) for k in held]):
        named = {m[1] for m in ms if m[1]}
        kind = next(iter(named), "")
        return {m[2]: f"{kind} {m[2]}" for m in ms if not m[1]} if len(named) == 1 and kind in _NUMBERED and {m[2] for m in ms if m[1]} & {m[2] for m in ms if not m[1]} else {}
    read = {k: m for k in held if (m := _ONE_OF_THEM.fullmatch(k))}
    if len(read) < len(held):
        return {}
    named = {m[1] for m in read.values() if m[1]}
    of = set.intersection(*(_KINDS.get(n, set()) for n in named)) if named else set()
    said = named & of                   # the kind has to be there in full once: Y7 and W7 alone may be anything
    if len(said) != 1:
        return {}
    kind, out = next(iter(said)), {}
    if any(not m[1] and m[2] in _ROMAN and len(m[2]) == 1 for m in read.values()):       # a letter by itself, beside Class A
        return {}
    for k, m in read.items():
        whole = f"{kind} {_ROMAN.get(m[2], m[2].lstrip('0') or '0')}{m[3]}"
        if whole != k:
            out[k] = whole
    return out if len({out.get(k, k) for k in held}) < len(held) else {}


def all_in_full(best: dict[str, str], cases) -> dict[str, str]:
    """Year 7 and Year 8 for all of them, and not Yr 7 beside Year 8, where
    the answers are one numbered kind written several ways. best: the
    spelling chosen for each, by its key."""
    kinds = {k.rsplit(" ", 1)[0] for k in best}
    kind = next(iter(kinds), "")
    if len(kinds) != 1 or kind not in _NUMBERED or all(x.lower() == k for k, x in best.items()):
        return best
    words: dict[str, int] = {}
    for a, n in cases.items():
        if (said := " ".join(str(a).split())).lower().startswith(f"{kind} "):
            words[said[:len(kind)]] = words.get(said[:len(kind)], 0) + int(n)
    if not words:
        return best
    word = max(words, key=lambda w: (words[w], w))
    return {k: x if x.lower() == k and x.startswith(word) else f"{word} {k[len(kind) + 1:].upper()}" for k, x in best.items()}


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
