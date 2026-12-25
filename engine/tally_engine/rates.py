# SPDX-License-Identifier: Apache-2.0
"""How often, and how long ago, in the words of a questionnaire: "A few times
a week" is more often than "Once or twice a month", and "Within the last
week" more lately than "1 to 3 years ago". There is no end of ways to put it,
so each answer is worked out from its own words and not looked up on a list."""

from __future__ import annotations

import math
import re

DAYS = {"day": 1.0, "week": 7.0, "fortnight": 14.0, "month": 365.25 / 12, "quarter": 365.25 / 4, "term": 365.25 / 3, "year": 365.25}
_ADVERBS = {"daily": "day", "weekly": "week", "fortnightly": "fortnight", "monthly": "month", "quarterly": "quarter", "termly": "term", "yearly": "year", "annually": "year"}
_COUNTS = {w: float(i) for i, w in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"))} | {"once": 1.0, "twice": 2.0, "thrice": 3.0}
_FEW = {"a few": 2.7, "a couple of": 2.0, "a couple": 2.0, "couple of": 2.0, "few": 2.7, "several": 3.5, "multiple": 3.6, "many": 6.0}

_UNIT = r"(day|week|fortnight|month|quarter|term|year)"
_ABOUT = re.compile(r"\b(?:about|around|approximately|approx|roughly|on average|only|just|usually|typically|generally|i do it|or so)\b")
_PER = re.compile(rf"^(.*?) ?(?:times? )?(?:a|an|per|each|every|in a|/) ?{_UNIT}$")
_EVERY = re.compile(rf"^(?:once )?(?:every|each) (?:(other|second|few|couple of|\d+(?: ?(?:-|to|or) ?\d+)?) )?{_UNIT}s?$")
_RANGE = re.compile(r"^(\d+(?:\.\d+)?) ?(?:-|to|or) ?(\d+(?:\.\d+)?)$")
_MOST_DAYS = re.compile(r"^(?:most days|(?:almost|nearly) (?:every day|daily)|(?:every|most) (?:weekday|week day|working day)s?|weekdays)$")
_NEVER = re.compile(r"^(?:never|not at all|none|(?:i|we) (?:do not|don't)\b.*|(?:i |we )?(?:have |'ve )?never (?!mind).*|(?:never|not) (?:in|within|during) the (?:last|past) .*)$")
_LESS = re.compile(r"^(?:less often|less frequently|less often than (?:that|this)|less than that|less|(?:very |only )?(?:rarely|seldom|occasionally|infrequently)|hardly ever|almost never|once in a while|now and then|rarely or never|hardly ever or never|less often or never|less)$")
_OPEN = re.compile(r"^(?:more than|over) (\d+)|^(\d+)(?=\+| (?:times )?or more)")
_PER_WHAT = re.compile(_UNIT)
_MORE = re.compile(r"^(?:more often|more frequently|more often than (?:that|this)|constantly|all the time)$")


def _plain(word: str) -> str:
    said = word.casefold().replace("\u2019", "'").replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    said = re.sub(r"\([^()]*\)|[.,;:!\"\u201c\u201d]+", " ", said)
    said = _ABOUT.sub(" ", said)
    return " ".join(re.sub(rf"\b({'|'.join(k for k in _COUNTS if k not in ('once', 'twice', 'thrice'))})\b", lambda m: f"{_COUNTS[m[0]]:g}", said).split())


def _count(said: str) -> float | None:
    """How many times: once, 2 to 3, a few, once or twice."""
    said = said.strip()
    if not said:
        return 1.0
    if said in _FEW or said in _COUNTS:
        return _FEW.get(said) or _COUNTS[said]
    if said == "once or twice":
        return 1.5
    if m := _RANGE.match(said):
        return (float(m[1]) + float(m[2])) / 2
    return float(said) if re.fullmatch(r"\d+(?:\.\d+)?", said) else None


def _rate(said: str) -> float | None:
    """Times a year, of one way to put it."""
    by = 1.0
    if m := re.match(r"^(at least|more than|over|less than|under|fewer than|up to|no more than|at most) (.+)$", said):
        by, said = {"at least": 1.05, "more than": 1.4, "over": 1.4, "up to": 0.95, "no more than": 0.95, "at most": 0.95}.get(m[1], 0.9), m[2]
    elif m := re.match(r"^(.+?) (?:or|and) (more|less|over|fewer)( .*)?$", said):          # once a week or more, 5 or more times a week
        by, said = 1.05 if m[2] in ("more", "over") else 0.9, m[1] + (m[3] or "")
    elif m := re.match(r"^(.+?)\+( .*)$", said):
        by, said = 1.05, m[1] + m[2]
    if _MOST_DAYS.match(said):
        return 5 * 365.25 / 7 * by
    if said in _ADVERBS:
        return 365.25 / DAYS[_ADVERBS[said]] * by
    if (m := re.match(rf"^(.+?)(?: times)? ({'|'.join(_ADVERBS)})$", said)) and (n := _count(m[1])):
        return n * 365.25 / DAYS[_ADVERBS[m[2]]] * by
    if m := _EVERY.match(said):
        n = {"other": 2.0, "second": 2.0, "few": 2.7, "couple of": 2.0, None: 1.0}.get(m[1]) or _count(m[1])
        return n and 365.25 / DAYS[m[2]] / n * by
    if (m := _PER.match(said)) and (n := _count(re.sub(r" ?times?$", "", m[1]))):
        return n * 365.25 / DAYS[m[2]] * by
    return None


def _either(said: str) -> float | None:
    """The same where two ways are given for one answer: every day or almost every day."""
    if (whole := _rate(said)) is not None:
        return whole
    parts = re.split(r" or |/| - ", said)
    rates = [_rate(p.strip()) for p in parts]
    return sum(rates) / len(rates) if len(parts) == 2 and None not in rates else None


def how_often(words: list[str]) -> dict[str, float] | None:
    """Times a year for each answer. "Less often" is below the least often of
    the others, and "Never" is nought. None unless two or more say a rate and
    every other is one of those."""
    plain = {w: _plain(w) for w in words}
    rates = {w: r for w, p in plain.items() if (r := _either(p))}
    if len(rates) < 2 or len(words) < 3:
        return None
    # Over 3 times a month may be more or less than 1 to 2 times a week.
    if any((m := _OPEN.search(plain[w])) and float(m[1] or m[2]) > 1 and any(x > r and _PER_WHAT.findall(plain[o]) != _PER_WHAT.findall(plain[w]) for o, x in rates.items()) for w, r in rates.items()):
        return None
    out = dict(rates)
    for w, p in plain.items():
        if w in rates:
            continue
        if _NEVER.match(p):
            out[w] = 0.0
        elif _LESS.match(p):
            out[w] = min(rates.values()) / 2
        elif _MORE.match(p):
            out[w] = max(rates.values()) * 2
        else:
            return None
    return out


_AGO = rf"(\d+(?:\.\d+)?|a|an|few|a few|several)? ?(hour|{_UNIT[1:-1]})s?"
_IN_LAST = re.compile(rf"^(?:with)?in (?:the )?(?:last|past|previous) {_AGO}$|^(?:less than|under|up to) {_AGO}(?: ago)?$|^(?:the )?(?:last|past) {_AGO}$")
_LONGER = re.compile(rf"^(?:more than|over|longer than|at least) {_AGO}(?: ago)?$|^{_AGO} (?:or more|or longer|or more ago|or longer ago|ago or more|ago or longer)$")
_SPAN = re.compile(rf"^(?:between )?(\d+(?:\.\d+)?|a) ?(hour|{_UNIT[1:-1]})?s? ?(?:-|to|and|but less than|but within the last|or) ?(\d+(?:\.\d+)?|a) (hour|{_UNIT[1:-1]})s?(?: ago)?$")
_POINT = re.compile(rf"^{_AGO} ago$")
_NAMED = {"today": 0.4, "yesterday": 1.2, "this week": 5.0, "last week": 8.0, "this month": 25.0, "last month": 40.0, "this year": 300.0, "last year": 500.0}
_LONG_AGO = re.compile(r"^(?:longer|longer ago|longer than that|longer ago than (?:that|this)|before that|before then|earlier|a long time ago)$")


def _span(n: str | None, unit: str) -> float:
    many = {"few": 2.7, "a few": 2.7, "several": 3.5, "a": 1.0, "an": 1.0, None: 1.0}.get(n)
    return (many if many is not None else float(n)) * (DAYS[unit] if unit in DAYS else 1 / 24)


def how_long_ago(words: list[str]) -> dict[str, float] | None:
    """Days since, for each answer to "When did you last ...?". Never comes
    last, as longer ago than any. None unless one of them at least says "ago"
    or "in the last", as 1 to 3 years may as well be how long something took."""
    plain = {w: re.sub(r"\b1 (?=(?:hour|day|week|month|quarter|year)\b)", "a ", _plain(w)) for w in words}
    out, late = {}, []
    for w, p in plain.items():
        if p in _NAMED:
            out[w] = _NAMED[p]
        elif m := _IN_LAST.match(p):
            n, unit = next((m[i], m[i + 1]) for i in (1, 3, 5) if m[i + 1])
            out[w] = 0.95 * _span(n, unit)
        elif m := _LONGER.match(p):
            n, unit = (m[1], m[2]) if m[2] else (m[3], m[4])
            out[w] = 1.5 * _span(n, unit)
        elif m := _SPAN.match(p):
            low = _span(m[1], m[2] or m[4])
            out[w] = low + 0.4 * max(0.0, _span(m[3], m[4]) - low)
        elif m := _POINT.match(p):
            out[w] = _span(m[1], m[2])
        elif _NEVER.match(p):
            out[w] = math.inf
        elif _LONG_AGO.match(p):
            late.append(w)
        else:
            return None
    dated = [v for v in out.values() if v < math.inf]
    if len(words) < 3 or len(dated) < 2 or not any(re.search(r"\bago\b|\b(?:last|past|previous)\b", p) for p in plain.values()):
        return None
    return out | dict.fromkeys(late, 2 * max(dated))
