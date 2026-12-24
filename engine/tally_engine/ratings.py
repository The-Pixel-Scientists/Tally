# SPDX-License-Identifier: Apache-2.0
"""The order that answers in words run in, lowest first: Strongly disagree
to Strongly agree, Never to Always, Under 18 to 65 or over.

Survey tools often export the words and not the codes, and the alphabet
puts Agree before Disagree. in_order() reads the order from the words
themselves, or gives None: it never guesses. Every answer has to be a step
of one and the same scale, and no two may be the same step.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .datasets import text_key

MOST = 30               # different answers a scale in words may have

# Answers that stand beside a scale and not on it.
NO_ANSWER = re.compile(r"^(i )?(do not|don'?t|dont|didn'?t|did not) (know|remember|recall)|\bdk\b|\brefuse|^(not applicable|not relevant|does not apply|doesn'?t apply|n/?a|n\.a\.)\b|no answer|no response|no opinion|prefer not|rather not|^missing|not stated|not asked|"
                       r"^(i'?m |i am )?(not sure|unsure)|^(can'?t|cannot|could not|couldn'?t) (say|choose|decide|remember)|^(-+|\.+|\?+|null|nan|nil)$")
NEUTRAL = re.compile(r"^(neither|neutral|undecided|mixed|in between|unchanged|(about |much |roughly )?(the )?same|(about |stayed )?(the )?same|no (change|difference)|medium|moderate|average|middling)\b")

# How far along its pole an answer stands. The longer phrases are looked for first.
DEGREES = (
    (-6.0, r"not at all|not in the least|not remotely"),
    (-1.0, r"not very|not too|not particularly|not especially|not so|not really|not that|not much"),
    (-3.0, r"not"),
    (5.0, r"completely|totally|entirely|absolutely|wholly|fully|strongly|extremely|definitely|exceptionally"),
    (4.0, r"very much|very|highly|a great deal|a lot|greatly|much|far"),
    (2.5, r"mostly|generally|largely"),
    (2.0, r"fairly|quite a bit|quite|rather|moderately|reasonably|pretty"),
    (1.5, r"somewhat|partly|partially|to some extent"),
    (1.0, r"slightly|a little bit|a little|a bit|mildly|tend to|a tad"),
)
BARE = 3.0
# Words for the two ends of one thing. Any other word is its own upper end: Very proud, Not very proud.
PAIRS = {low: (high, -1) for low, high in (
    ("disagree", "agree"), ("dissatisfied", "satisfied"), ("unsatisfied", "satisfied"), ("unlikely", "likely"), ("improbable", "probable"), ("unimportant", "important"), ("unhappy", "happy"), ("unsafe", "safe"),
    ("difficult", "easy"), ("hard", "easy"), ("uninterested", "interested"), ("unhelpful", "helpful"), ("uncomfortable", "comfortable"), ("unclear", "clear"), ("unfamiliar", "familiar"), ("unwilling", "willing"),
    ("ineffective", "effective"), ("irrelevant", "relevant"), ("unfavourable", "favourable"), ("unfavorable", "favorable"), ("negative", "positive"), ("oppose", "support"), ("dislike", "like"),
    ("unacceptable", "acceptable"), ("inappropriate", "appropriate"), ("unfair", "fair"), ("unconcerned", "concerned"), ("worse", "better"), ("less", "more"), ("fewer", "more"), ("lower", "higher"), ("low", "high"),
    ("decreased", "increased"), ("decrease", "increase"), ("smaller", "larger"), ("weak", "strong"), ("poor", "good"), ("bad", "good"), ("pessimistic", "optimistic"), ("dissatisfactory", "satisfactory"),
)}
# Scales whose steps are words of their own, lowest first. Words on one line mean the same step.
SCALES = [[[text_key(w) for w in step.split("|")] for step in scale.split(";")] for scale in (
    "never|none of the time|not at all;almost never|hardly ever|very rarely|hardly any of the time;rarely|seldom|a little of the time;occasionally|once in a while|now and then;sometimes|some of the time;about half the time|half the time;"
    "often|frequently|regularly|a good bit of the time;very often|very frequently;usually|most of the time|mostly;almost always|nearly always|almost all of the time;always|all of the time|all the time",
    "never|not at all;less than once a year;yearly|annually|once a year|every year;a few times a year|several times a year;quarterly|every quarter;less than once a month;monthly|once a month|every month;fortnightly|every two weeks|a few times a month|several times a month|two or three times a month;"
    "less than once a week;weekly|once a week|every week;two or three times a week|2-3 times a week|a few times a week|several times a week;most days|almost every day|nearly every day;daily|once a day|every day;several times a day|more than once a day|many times a day",
    "not at all;several days;more than half the days;nearly every day",
    "terrible|awful|dreadful;extremely poor|extremely bad;very poor|very bad;poor|bad;below average;fair|average|ok|okay|acceptable|adequate|satisfactory|so-so|neither good nor bad|neither good nor poor|neutral;above average;good;very good;excellent|outstanding|extremely good|exceptional",
    "not at all|none|nothing|none at all;hardly any|very little|hardly at all;a little|slightly|a small amount|a little bit|not very much|not much|to a small extent;some|somewhat|to some extent;a moderate amount|moderately|to a moderate extent;a fair amount|quite a bit|quite a lot;"
    "a lot|very much|a great deal|a large amount|to a great extent|to a large extent;extremely|completely|to a very great extent|an extreme amount",
    "definitely not|definitely no|definitely would not|definitely will not|definitely won't;probably not|probably no|probably would not|probably will not|probably won't;might or might not|maybe|possibly|perhaps;probably|probably yes|probably would|probably will;definitely|definitely yes|definitely would|definitely will",
    "no;partly|to some extent|somewhat|sometimes|maybe|in part;yes",
    "very low;low;medium|moderate|average;high;very high",
)]

_NUMBERED = re.compile(r"^(\d+)(?:\s*[-–—.:)=]\s*|\s+)(?=[^\W\d])(.+)$")
_AMOUNT = r"[£$€]?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|m|%)?"
_UNIT = r"(?:\s*(?:years?|yrs?|months?|weeks?|days?|hours?|minutes?|mins?|people|employees|staff|times?|miles?|km|old|of age|a (?:year|month|week|day)|per (?:year|month|week|day)))*"
_UNDER = re.compile(rf"^(?:under|less than|fewer than|below|up to|younger than)\s*{_AMOUNT}{_UNIT}$|^{_AMOUNT}{_UNIT}\s*(?:or|and) (?:under|less|fewer|below|younger){_UNIT}$")
_OVER = re.compile(rf"^(?:over|more than|above|older than|at least)\s*{_AMOUNT}{_UNIT}$|^{_AMOUNT}{_UNIT}\s*(?:\+|plus|(?:or|and) (?:over|more|older|above|up)){_UNIT}$")
_BAND = re.compile(rf"^{_AMOUNT}{_UNIT}\s*(?:-|–|—|to)\s*{_AMOUNT}{_UNIT}$")
_POINT = re.compile(rf"^{_AMOUNT}{_UNIT}$")
_NOUGHT = ("none", "never", "nothing")


@dataclass(frozen=True)
class Order:
    """steps: the answers from lowest to highest. beside: those that are no
    answer to the question, such as "Don't know". rating: words that say how
    much, and not bands of a number."""
    steps: tuple[str, ...]
    beside: tuple[str, ...]
    rating: bool = True


def _plain(word: str) -> str:
    return re.sub(r"[.,;:!\"“”()\[\]_/]+", " ", text_key(word).replace("’", "'")).strip()


_TIMES = {"year": 365.25, "yr": 365.25, "month": 365.25 / 12, "week": 7.0, "day": 1.0, "hour": 1 / 24, "min": 1 / 1440}       # in days
_RATE = re.compile(r"\b(?:a|per) (year|month|week|day)\b")
_TIME = re.compile(r"\b(year|yr|month|week|day|hour|min)(?:ute)?s?\b(?! old)")
_KIND = re.compile(r"[£$€]|\bmiles?\b|\bkm\b")


def _said(word: str) -> str:
    """An answer's own words, with the one in "less than a year" as a figure."""
    return re.sub(r"\b(under|less than|over|more than|up to|at least|about) (?:a|an|one)\b(?= (?:year|month|week|day|hour|min))", r"\1 1", text_key(word))


def _size(found: re.Match, at: int) -> float:
    more = {"k": 1e3, "m": 1e6}
    size, by = float(found.group(at).replace(",", "")), found.group(at + 1)
    if by not in more and found.re is _BAND and at == 1 and found.group(4) in more and size < float(found.group(3).replace(",", "")):
        by = found.group(4)                     # "£20-30k" begins at 20k
    return size * more.get(by or "", 1)


def _in_units(words: list[str]) -> dict[str, float] | None:
    """What each band's number is to be taken by, so that "6 to 12 months"
    goes before "1 to 2 years". None where the bands cannot be held against
    each other: miles beside kilometres, times a week beside times a month,
    or a time with no unit beside others in more than one."""
    said = {w: _said(w) for w in words}
    if len({r for s in said.values() for r in _RATE.findall(s)}) > 1 or len({k.rstrip("s") for s in said.values() for k in _KIND.findall(s)}) > 1:
        return None
    first = {w: next(iter(_TIME.findall(_RATE.sub(" ", s))), None) for w, s in said.items()}
    every = {_TIMES[u] for s in said.values() for u in _TIME.findall(_RATE.sub(" ", s))}
    if len(every) <= 1:
        return dict.fromkeys(words, 1.0)
    if any(u is None and said[w] not in _NOUGHT and re.sub(r"\D", "", said[w]).strip("0") for w, u in first.items()):
        return None
    return {w: _TIMES.get(u, 1.0) for w, u in first.items()}


def _bands(words: list[str]) -> dict[str, float] | None:
    """Bands of a number by where they begin: "Under 18" before "18 to 24"."""
    by = _in_units(words)
    if by is None:
        return None
    out, ranges, kinds = {}, False, {}
    for w in words:
        s = _said(w)
        if m := _UNDER.match(s):
            out[w] = _size(m, 1 if m.group(1) else 3) * by[w] - 0.5 * min(by[w], 1)
            kinds[w] = "under"
            ranges = True
        elif m := _OVER.match(s):
            out[w] = _size(m, 1 if m.group(1) else 3) * by[w] + 0.25 * min(by[w], 1)
            kinds[w] = "over"
            ranges = True
        elif m := _BAND.match(s):
            out[w] = _size(m, 1) * by[w]
            kinds[w] = "band"
            ranges = True
        elif m := _POINT.match(s):
            out[w] = _size(m, 1) * by[w]
        elif s in _NOUGHT:
            out[w] = -1.0
        else:
            return None
    # "Under" begins below every band and "over" above them. Where a k left out says otherwise, the words do not say their order.
    at = lambda kind: [out[w] for w, k in kinds.items() if k == kind]
    if at("band") and (max(at("under"), default=-1.0) > min(at("band")) or min(at("over"), default=float("inf")) < max(at("band"))):
        return None
    return out if ranges else None


def _numbered(words: list[str]) -> dict[str, float] | None:
    """"1 - Strongly disagree", 2, 3, 4, "5 - Strongly agree"."""
    found = {w: _NUMBERED.match(text_key(w)) for w in words}
    if not any(found.values()) or not all(m or re.fullmatch(r"\d+", text_key(w)) for w, m in found.items()):
        return None
    if any(re.match(rf"{_UNIT}$", " " + m.group(2)) for m in found.values() if m):       # "2 times" is an amount
        return None
    said = {w: re.sub(r"^\d+", "", text_key(w)) for w in words}
    named = {w: found[w].group(2) for w in words if found[w]}
    if not (len(words) >= 3 and len(set(said.values())) >= 2 and _named([*named.values()]) is not None):
        return None
    return {w: float(found[w].group(1) if found[w] else text_key(w)) for w in words}


def _named(words: list[str]) -> dict[str, float] | None:
    """Answers that each say how much of one thing."""
    plain = {w: _plain(w) for w in words}
    for scale in SCALES:
        at = {step: i for i, steps in enumerate(scale) for step in steps}
        if all(p in at for p in plain.values()):
            return {w: float(at[p]) for w, p in plain.items()}
    out, things, bare = {}, set(), False
    for w, p in plain.items():
        if NEUTRAL.match(p):
            out[w] = 0.0
            continue
        degree = BARE
        for size, words_ in DEGREES:
            if m := re.search(rf"\b(?:{words_})\b", p):
                degree, p = size, " ".join((p[:m.start()] + p[m.end():]).split())
                break
        else:
            bare = True
        thing, pole = "", 1
        rest = p.split()
        for i, part in enumerate(rest):
            if part in PAIRS:
                thing, pole = PAIRS[part]
                rest[i] = thing
                break
        things.add(" ".join(rest))
        out[w] = pole * degree
    known = {high for high, _ in PAIRS.values()}
    if len(things) != 1:
        return None
    # One thing nobody has heard of is a scale only when the words before it say how much, more than once.
    thing = next(iter(things))
    return out if known & set(thing.split()) or len(out) - bare >= 3 else None


@lru_cache(maxsize=512)
def _order(words: tuple[str, ...]) -> Order | None:
    beside = tuple(w for w in words if NO_ANSWER.search(_plain(w)))
    steps = [w for w in words if w not in beside]
    if not 2 <= len(steps) <= MOST:
        return None
    bands = _bands(steps)
    at = bands or _numbered(steps) or _named(steps)
    if at is None or len(set(at.values())) < len(steps) or steps_say_little(steps, bands):
        return None
    return Order(tuple(sorted(steps, key=at.get)), beside, bands is None)


def steps_say_little(steps: list[str], bands) -> bool:
    """Yes and No have no order that anyone needs, and neither do two bands."""
    return bands is None and {text_key(s) for s in steps} <= {"yes", "no"}


def in_order(words) -> Order | None:
    """The answers in the order their own words give, or None where the
    words do not say. Spellings that differ in capitals or spaces are one
    step, and stay together."""
    if len(words) > 4 * MOST or not all(isinstance(w, str) for w in words):
        return None
    groups: dict[str, list[str]] = {}
    for w in sorted(words):
        if w.strip():
            groups.setdefault(text_key(w), []).append(w)
    found = _order(tuple(sorted(g[0] for g in groups.values())))
    if found is None:
        return None
    spread = lambda some: tuple(w for s in some for w in groups[text_key(s)])
    return Order(spread(found.steps), spread(found.beside), found.rating)


def sort_words(words: list) -> list:
    """Answers in the order their words give, with those that are no answer
    last, and in the order of the alphabet where the words do not say."""
    found = in_order(tuple(words))
    return sorted(words) if found is None else [*found.steps, *found.beside, *(w for w in words if not w.strip())]


SCALE_SAID = re.compile(r"[(\[]\s*(\d{1,2})\s*(?:[-\u2013\u2014]|to)\s*(\d{1,2})\s*[)\]]|\b(?:from|scale of)\s+(\d{1,2})\s+to\s+(\d{1,2})\b|\b(\d{1,2})\s*(?:[-\u2013\u2014]|to)\s*(\d{1,2})\s+scale\b", re.IGNORECASE)


def ends_in_words(question: str) -> tuple[float, float] | None:
    """The ends of a scale that a question names itself, such as "How likely
    are you to recommend us? (0-10)" or "on a scale of 1 to 7". Only a range
    in brackets, after "from" or beside "scale" is taken: "Children aged 0
    to 10" is not one."""
    found = SCALE_SAID.search(question or "")
    if not found:
        return None
    low, high = (float(x) for x in found.groups() if x is not None)
    return (low, high) if low in (0, 1) and 2 <= high - low <= 10 else None
