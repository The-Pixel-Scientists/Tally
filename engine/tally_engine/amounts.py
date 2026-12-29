# SPDX-License-Identifier: Apache-2.0
"""Amounts typed with their units.

A sheet people fill in says how long and how much the way a person would:
1h 20m, 00:12:35, 27 mins, 7/10, £1.2k, 5'11". Held as text they are so many
different answers, with no average and nothing to put in order. Here each is
read as a number of one unit, which is said, and only where nearly all of a
column is written the same way.
"""

from __future__ import annotations

import itertools
import math
import re
import statistics

from .textfiles import SCHOOL_AGE, a_count, currency_said

LOOK = 200              # answers looked at first
FEWEST = 3              # different amounts, below which a column is a few answers that begin with a number
_N = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
_USUAL = {"seconds", "minutes", "hours", "days", "weeks", "months", "years", "kg", "kgs", "g", "mg", "lb", "lbs", "cm", "mm", "m", "km", "miles", "ml", "l", "litres"}
# How a heading or an answer says each unit, for telling whether they agree
_SAID = {unit: re.compile(rf"(?<![a-z])(?:{words})(?![a-z])", re.I) for unit, words in {
    "seconds": "seconds?|secs?", "minutes": "minutes?|mins?", "hours": "hours?|hrs?", "days": "days?", "weeks": "weeks?|wks?", "months": "months?|mths?|mos?",
    "years": "years?|yrs?|ages?|aged|how old", "kg": "kgs?|kilos?|kilogram(?:me)?s?", "g": "g|gram(?:me)?s?", "mg": "mgs?|milligram(?:me)?s?", "lb": "lbs?|pounds?",
    "cm": "cms?|centimet(?:re|er)s?", "mm": "mms?|millimet(?:re|er)s?", "m": "m|met(?:re|er)s?", "km": "kms?|kilomet(?:re|er)s?", "miles": "miles?|mi",
    "ml": "mls?|millilit(?:re|er)s?", "cl": "cls?|centilit(?:re|er)s?", "pints": "pints?|pts?", "l": "l|lit(?:re|er)s?"}.items()}
_BARE = re.compile(rf"^{_N}$")
_PARTS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}
_PART = re.compile(r"(\d*)\s?([½¼¾⅓⅔⅛⅜⅝⅞])")
_CLOCK = re.compile(r"^(\d{1,3}):([0-5]\d):([0-5]\d(?:\.\d+)?)$")
_MINUTES = re.compile(r"^(\d{1,3}):([0-5]\d(?:\.\d+)?)$")
_SPAN = re.compile(_N + r"\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|wks?|w|months?|mths?|mos?|years?|yrs?|y)(?![a-z])\.?(?:\s*(?:,|and|&)?\s*)", re.I)
_OUT_OF = re.compile(rf"^{_N}\s*(?:/|(?:out )?of)\s*{_N}$", re.I)
# "a month" is "1 month" by the time it gets here (times_as_figures)
_EVERY = {"a year": r"p\.?a\.?|per annum|(?:per|a|1|/) ?(?:year|yr)|annually", "a month": r"pcm|p/m|(?:per|a|1|/) ?(?:calendar )?(?:month|mth|mo)", "a week": r"pw|(?:per|a|1|/) ?(?:week|wk)", "an hour": r"p/?h|(?:per|an|1|/) ?(?:hour|hr)",
          "a day": r"p/?d|(?:per|a|1|/) ?day", "a night": r"p/?n|(?:per|a|1|/) ?night", "a person": r"p/?p|(?:per|a|1|/) ?(?:person|head)", "a person a night": r"pppn", "each": r"each|ea\.?"}
_WITH_A_SIGN = {"a day", "a night", "a person", "a person a night", "each"}          # 1,200 pp is a book's pages, and 5 a day is how often
_MONEY = re.compile(rf"^(-?)([£$€]?)\s*{_N}\s*(k|m|mn|b|bn|thousand|million|billion)?(?:\s*({'|'.join(_EVERY.values())}))?$", re.I)
_PRIME = re.compile(r"(\d{1,3})\s?['’′]\s?([0-5]?\d)\s?(?:[\"”″]|''|’’)")
_HANDS = re.compile(r"(\d{1,2})(?:\.([0-3]))? ?(?:hh|hands?(?: high)?)", re.I)          # a horse of 15.2hh is 15 hands and 2 of the 4 inches in the next
_FEET = re.compile(r"^(\d+)\s*(?:'|’|′|ft\.?|feet|foot)(?:,|\s+and\b)?\s*(?:(\d+(?:\.\d+)?)\s*(?:\"|”|″|''|’’|ins?\.?|inch(?:es)?)?)?$", re.I)
_AND_A_PART = re.compile(r"^(?:(\d{1,3})[ -])?(\d{1,2})/(2|3|4|5|6|8|16|32)((?: ?[a-z\"”″].*)?)$", re.I)
_METRES = re.compile(r"^(\d{1,3})\s*m(?:et(?:re|er)s?)?\s*(\d{1,2})\s*(?:c\.?ms?\.?|centimet(?:re|er)s?)?$", re.I)
_STONES = re.compile(r"^(\d+)\s*(?:stones?|st\.?)(?:,|\s+and\b)?\s*(?:(\d+(?:\.\d+)?)\s*(?:lbs?\.?|pounds?)?)?$", re.I)
_POUNDS = re.compile(r"^(?:(\d+)\s*(?:lbs?\.?|pounds?)\s*(?:(?:,|and|&)?\s*(\d{1,2}(?:\.\d+)?)\s*(?:ozs?\.?|ounces?)?)?|(\d+(?:\.\d+)?)\s*(?:ozs?\.?|ounces?))$", re.I)
_UNIT = re.compile(rf"^(-?){_N}\s*([^\W\d_°µ][^\d,;:]{{0,28}}|[°µ][a-z]{{1,2}}|°|[a-z]{{1,4}}[²³])$", re.I)
_NO_UNIT = re.compile(r"^(st|nd|rd|th|am|pm|a|b|c|d|e|x|or|to|and|plus|up|less|more|under|over|below|above|upwards|jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december)\b", re.I)
_STREET = re.compile(r"\s(st|street|rd|road|ave|avenue|lane|ln|close|drive|dr|way|court|ct|place|terrace|gardens|crescent|square|row|hill|park|grove|mews)\.?$", re.I)          # 12 High Street is where, and no amount
_TIMES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}
_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86_400, "week": 604_800}
_LONG = {**{f"{unit}s": n for unit, n in _SECONDS.items()}, "months": 86_400 * 365.25 / 12, "years": 86_400 * 365.25}
_EACH = re.compile(r"\b(?:per|an?|each|every|last|past|next|this|the|one|typical|average|usual|previous|first|\d+)\s+(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b", re.I)          # hours each week are hours


def _number(text: str) -> float:
    return float(text.replace(",", ""))


_A_HALF_OF = re.compile(r"^(?:(\d{1,3}) )?([13])/([248]) ?(?=(?:an? )?(?:hours?|hrs?|h|miles?|pints?|lbs?|pounds?|kg|cups?|tsps?|tbsps?|teaspoons?|tablespoons?|inch(?:es)?|days?|years?|yrs?)$)", re.I)


def parts_as_decimals(text: str) -> str:
    """1½ as 1.5, and 1 1/2 hours as 1.5 hours."""
    if "/" in text:
        text = _A_HALF_OF.sub(lambda m: f"{int(m[1] or 0) + int(m[2]) / int(m[3]):.4g} ", text)
    return text if text.isascii() else _PART.sub(lambda m: f"{int(m[1] or 0) + _PARTS[m[2]]:.4g}", text)


def _part(word: str) -> str:
    word = word.lower()
    if word == "m":
        return "minute"
    return next(full for start, full in (("mo", "month"), ("mt", "month"), ("mi", "minute"), ("s", "second"), ("h", "hour"), ("d", "day"), ("w", "week"), ("y", "year")) if word.startswith(start))


def _best(seconds: dict[str, float]) -> tuple[dict[str, float], str]:
    """Lengths of time in the unit a person would tell them in."""
    middle = statistics.median(seconds.values())
    size, unit = (1, "seconds") if max(seconds.values()) < 120 else (60, "minutes") if middle < 6 * 3600 else (3600, "hours") if middle < 4 * 86_400 else (86_400, "days")
    return {k: v / size for k, v in seconds.items()}, unit


# What stands in place of a time in the results of a race: did not start, did not finish, disqualified, no time, scratched
NO_TIME = {"dns", "dnf", "dnc", "dq", "dsq", "nt", "ns", "scr", "ret"}
# And in place of how long somebody has lived or worked somewhere: as long as they are old, which nobody has asked here
ALL_MY_LIFE = re.compile(r"(all|whole) (of )?my (whole )?life|my (whole|entire) life|always|forever|life|lifetime|life ?long|since (i was )?(birth|born)|born (here|and bred)", re.I)


_NO_PRICE = re.compile(r"p\.?o\.?a|(?:price )?on (?:application|request|enquiry)|auction|by negotiation|offers invited", re.I)


def without_a_time(answers, unit: str) -> set[str]:
    """Those of the answers that say why there is no time, where the rest are times."""
    if unit in ("months", "years"):
        return {a for a in answers if ALL_MY_LIFE.fullmatch(str(a).strip(" .!"))}
    if unit in ("", "£"):
        return {a for a in answers if _NO_PRICE.fullmatch(str(a).strip(" .!"))}
    return {a for a in answers if str(a).strip().casefold() in NO_TIME} if unit in ("seconds", "minutes", "hours") else set()


def _clock(answers: list[str]):
    """00:12:35, and 72:05 where some minutes are past 23. A time of day is
    left as it is: how long after midnight is nobody's question. Of a race,
    59:32 beside 1:04:12 is in minutes, and 56.93 beside 1:04.23 in seconds."""
    three = {a: int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) for a in answers if (m := _CLOCK.match(a))}
    two = {a: int(m[1]) * 60 + float(m[2]) for a in answers if (m := _MINUTES.match(a))}
    if three:
        hours = [v / 3600 for v in three.values()]
        return None if max(hours) <= 24 and (statistics.median(hours) >= 6 or max(hours) >= 12) else _best({**three, **two})
    if any("." in a for a in two):
        return _best({**two, **{a: float(a) for a in answers if re.fullmatch(r"[1-5]?\d\.\d{1,3}|60\.\d\d", a)}})
    return _best(two) if two and max(two.values()) > 24 * 60 else None           # 24:00 is how some loggers write midnight


_OF_DAY = re.compile(r"^(\d{1,2})(?:[:.]([0-5]\d)(?::([0-5]\d))?)?\s*(?:([ap])\.?\s?m\.?)?$", re.I)


_FOUR = re.compile(r"^([01]\d|2[0-3])([0-5]\d)$")


def time_of_day(answer) -> float | None:
    """09:05, 17:45:00, 5.30 pm and noon, in hours after midnight. None for
    anything else: 9 and 9.30 by themselves are as likely amounts."""
    said = " ".join(str(answer).split()).casefold()
    if said.removeprefix("12 ") in ("noon", "midday", "midnight"):
        return 0.0 if said.endswith("midnight") else 12.0
    if m := _FOUR.match(said):                      # 0710
        return int(m[1]) + int(m[2]) / 60
    m = _OF_DAY.match(said)
    if not m or not (m[4] or ":" in said):
        return None
    hour, rest = int(m[1]), int(m[2] or 0) / 60 + int(m[3] or 0) / 3600
    if m[4]:
        return hour % 12 + rest + 12 * (m[4] == "p") if 1 <= hour <= 12 else None
    return hour % 24 + rest if hour < 24 or hour == 24 and not rest else None


def hours_on(answers) -> dict[str, float]:
    """Times of day as hours after midnight, to be averaged. Bedtimes from
    22:30 to 01:05 run on past midnight, to 25.08, or the middle of them would
    be at noon. {} where some answer is no time of day."""
    table = {a: time_of_day(a) for a in answers}
    if len(table) < 2 or any(t is None for t in table.values()):
        return {}
    at = sorted(set(table.values()))
    gap, start = max(((b - a) % 24 or 24, b) for a, b in zip(at, [*at[1:], at[0]]))
    return {a: t + 24 if gap >= 4 and t < start else t for a, t in table.items()}


_SAYS_HALF = re.compile(r"[ap]\.?\s?m\.?$|noon$|midday$|midnight$", re.I)


def hours_between(pairs) -> dict[tuple[str, str], tuple[float, str]]:
    """The hours from the first time of each pair to the second, and why one
    that ends earlier on the clock than it began does: "night" for 22:00 to
    06:00, "half" for 9:00 to 5:30 where nothing says which half of the day
    either is in. A pair with an end that is no time of day is left out."""
    pairs = list(pairs)
    at = {t: time_of_day(t) for t in {t for pair in pairs for t in pair}}
    pairs = [(a, b) for a, b in pairs if at[a] is not None and at[b] is not None]
    says = {t: bool(_SAYS_HALF.search(str(t).strip())) for t, hour in at.items() if hour is not None}
    by_24 = {t: not says[t] and (str(t).strip().startswith("0") or not 1 <= at[t] < 13) for t in says}
    whole = any(by_24.values())                                 # one 17:30 or 09:00 in the column, and all are on the 24-hour clock
    out = {}
    for a, b in pairs:
        gap = (at[b] - at[a]) % 24
        turned = at[b] < at[a]
        if says[a] and says[b] or whole and not says[a] and not says[b] or by_24[a] or by_24[b]:
            out[a, b] = gap, "night" if turned else ""
        elif says[a] or says[b] or turned:                      # 1:00-5:00pm, 9am-5:30 and 9:00-5:30: the shorter way round the clock
            out[a, b] = gap - 12 if gap > 12 else gap, "half" if turned and not says[a] and not says[b] else ""
        else:
            out[a, b] = gap, ""
    return out


_PAIR = re.compile(r"^(\d{2,3}(?:\.\d)?)\s*/\s*(\d{2,3}(?:\.\d)?)(?:\s*mm\s?hg)?$", re.I)
_PRESSURE = re.compile(r"(?<![a-z])(bp|blood pressures?)(?![a-z])", re.I)

_SCORE = re.compile(r"^(\d{1,3})\s*[-\u2013:]\s*(\d{1,3})$")
_SCORED = re.compile(r"(?<![a-z])(scores?|results?|ft|ht|full[ -]?time|half[ -]?time|goals|sets|gf\W*ga|for\W*against)(?![a-z])", re.I)


_BOTH = re.compile(r"(?<![a-z])([a-z]{2,})(?:\s?/\s?|\s[x×*]\s)([a-z]{2,})(?![a-z])|(?<![a-z])([lwhd])\s?[x×*]\s?([lwhd])(?![a-z])", re.I)          # Temp max/min, Size (L x W)
_ON_TWO_SIDES = re.compile(r"(?<![a-z:])([a-z]+):([a-z]+)(?![a-z:])", re.I)            # GF:GA
_OF_A_CLOCK = re.compile(r"(hh?|ss?|mm?|mins?|minutes?|secs?|seconds?|hours?|hrs?)$", re.I)
_BY_LETTER = re.compile(r"(?<![A-Za-z])(?!D\s?/\s?M|M\s?/\s?D|M\s?/\s?Y|H\s?/\s?M|M\s?/\s?S|Y\s?/\s?N|N\s?/\s?A)([A-Z])\s?/\s?(?!\1)([A-Z])(?![A-Za-z])")           # Cards (Y/R), Pupils M/F
_IN_A_DATE = re.compile(r"(days?|months?|years?|dates?|dd|mm|yy(yy)?|and|or|yes|no)$", re.I)
_ANY_TWO = re.compile(r"^(?!0x)(-?\d+(?:\.\d+)?)\s?([/|x×*]|by)\s?(-?\d+(?:\.\d+)?)\s?(?:[a-z°%\"]{1,6})?$", re.I)
_SIDES = {"l": "length", "w": "width", "h": "height", "d": "depth"}


_IN_BRACKETS = re.compile(rf"^(-?(?:0(?=\D)|[1-9]|\.)[\d,.]*)\s?%?\s*\((-?{_N})\s?(%|[a-z]{{2,}}(?: [a-z]+)?)?\)$", re.I)


def _likely(way: re.Pattern, answers) -> bool:
    """Whether a long column is worth going through whole: half of its first few hundred answers have the form."""
    some = [" ".join(str(a).replace("\u2212", "-").split()) for a in itertools.islice(answers, 300)]
    return len(some) < 300 or 2 * sum(bool(way.match(a)) for a in some) >= len(some)


_WITH_A_UNIT = re.compile(rf"^{_N}\s?([a-zµμ]{{1,5}})(\s*\(\s*{_N}\s?%\s*\))$", re.I)


def _beside_brackets(answers) -> tuple[dict[str, tuple[float, float]], str, str] | None:
    """4.5 (120 reviews), 12 (40%) and 5.3 (1.2): both numbers, and what is
    in the brackets. Last, what the first is in where it says so, as in 77g (20%)."""
    if answers and _WITH_A_UNIT.match(str(next(iter(answers))).strip()) and _likely(_WITH_A_UNIT, answers):
        bare = {a: m for a in answers if (m := _WITH_A_UNIT.match(str(a).strip()))}
        if len(units := {m[2] for m in bare.values()}) == 1 and a_unit(next(iter(units))) and len(bare) >= 0.9 * len(answers) and (found := _beside_brackets([f"{m[1]}{m[3]}" for m in bare.values()])):
            return {a: found[0][said] for a, m in bare.items() if (said := f"{m[1]}{m[3]}") in found[0]}, found[1], next(iter(units))
        return None
    if not _likely(_IN_BRACKETS, answers):
        return None
    found = {a: m for a in answers if (m := _IN_BRACKETS.match(str(a).strip())) and re.fullmatch(_N, m[1].lstrip("-"))}
    if len(found) < FEWEST or len(found) < 0.9 * len(answers):
        return None
    words = {re.sub(r"s$", "", (m[4] or "").lower()): m[4] for m in found.values()}
    if len(words) > 1 or any(a_unit(w) for w in words.values() if w and w != "%"):
        return None
    word = max((m[4] or "" for m in found.values()), key=len).lower()
    number = lambda x: (-1 if x.startswith("-") else 1) * _number(x.lstrip("-"))
    return {a: (number(m[1]), number(m[2])) for a, m in found.items()}, "percent" if word == "%" else word or "bracketed", ""


_WITH_ENDS = re.compile(rf"^(-?{_N})\s?%?\s?[*†‡]{{0,3}}\s*[;,]?\s*[(\[{{]\s*(?:(?:\d\d(?:\.\d+)?\s?%\s?)?(?:ci|cri|iqr|range)?[:,;=]?\s*)(-?{_N})\s?%?\s*(?:to|,|;|–|—|-|\.\.+)\s*(-?{_N})\s?%?\s*[)\]}}]\s?[*†‡]{{0,3}}$", re.I)
_REFERENCE = re.compile(rf"^(?:({_N})\s*)?[(\[]?\s*(?:ref|reference|referent)?(?: (?:group|category))?\.?\s*[)\]]?$", re.I)


def with_ends(answers) -> dict[str, tuple[float, float, float]] | None:
    """1.25 (0.98 to 1.60), as a paper prints an effect and its interval, or a
    median and its quartiles: the figure, and the two it lies between. A
    group the others are set against, 1.00 (reference), has no interval."""
    if not _likely(_WITH_ENDS, answers):
        return None
    number = lambda x: (-1 if x.startswith("-") else 1) * _number(x.lstrip("-"))
    found = {a: (number(m[1]), number(m[3]), number(m[5])) for a in answers if (m := _WITH_ENDS.match(" ".join(str(a).replace("\u2212", "-").split())))}
    if len(found) < FEWEST or not all(low <= x <= high for x, low, high in found.values()) or all(low == high for _, low, high in found.values()):
        return None
    alone = {a: (number(m[1]) if m[1] else float("nan"), float("nan"), float("nan")) for a in answers if a not in found and (m := _REFERENCE.match(str(a).strip())) and str(a).strip()}
    return {**found, **alone} if len(found) + len(alone) >= 0.9 * len(answers) and len(alone) <= len(found) else None


_INTERVAL_SAID = re.compile(r"\s*[,;:(\[]*\s*(?:and\s+|with\s+)?(?:\d\d(?:\.\d+)?\s?%\s*)?(?:\b(?:ci|cri|iqr|range|confidence interval|credible interval|interquartile range|quartiles|q1\s?[-,to ]+\s?q3|min\s?[-,to ]+\s?max)\b)\s*[)\]]*\s*$", re.I)


def _headed(label: str) -> re.Match | None:
    """Where a heading names two things with a stroke between them."""
    label = label.replace("_", " ")
    m = _BOTH.search(label) or _BY_LETTER.search(label)
    if m is None and (m := _ON_TWO_SIDES.search(label)) and any(_OF_A_CLOCK.match(w) for w in m.groups()):              # Time (mins:secs)
        return None
    return m if m and not any(w and _IN_A_DATE.match(w) for w in m.groups()) else None


_BY = r"(?:[x×*@]|by)"
_ONE_OF = r"(-?\d+(?:\.\d+)?)\s?((?!x)[a-z°%\"']{1,6})?"
_SIDE = r"(?:[hwdl][:.]?\s?(?=\d))?"                 # H 13 x W 20 cm
_MULTIPLIED = re.compile(rf"^(?!0x){_SIDE}{_ONE_OF}\s?{_BY}\s?{_SIDE}{_ONE_OF}(?:\s?{_BY}\s?{_SIDE}{_ONE_OF})?$", re.I)
_A_LENGTH = re.compile(r"(?:mm|cm|m|km|in|inch|inches|ins|ft|feet|foot|yd|yds|px|[\"'])$", re.I)
_A_LOAD = re.compile(r"(?:kgs?|lbs?|kilos?|pounds?)$", re.I)
_WORD = r"([a-z]{2,}|[lwhd](?![a-z]))"
_THREE_NAMED = re.compile(rf"(?<![a-z]){_WORD}\s?[x×*]\s?{_WORD}\s?[x×*]\s?{_WORD}(?![a-z])", re.I)


_BY_THREE = re.compile(r"(?<![A-Za-z])([A-Z])\s?/\s?([A-Z])\s?/\s?([A-Z])(?![A-Za-z])")               # K/D/A, W/D/L
_THREE = re.compile(r"^(\d{1,4})\s?[/-]\s?(\d{1,4})\s?[/-]\s?(\d{1,4})$")
_COMA = re.compile(r"^(?:(?:gcs)?\s?(\d{1,2})(?:/15)?\s?[(=:,]?\s?)?E\s?([1-4])[\s,]*V\s?([1-5])[\s,]*M\s?([1-6])\s?\)?(?:\s?=\s?(\d{1,2})(?:/15)?)?$", re.I)


def _of_a_kind(answers, label: str) -> tuple[dict[str, tuple[float, ...]], tuple[str, ...]] | None:
    """7/2/11 under K/D/A or 12-4-6 under W/D/L, and E3V4M6 on the Glasgow
    Coma Scale, with what the three add up to first."""
    if (m := _BY_THREE.search(label)) and len(set(names := m.groups())) == 3 and set(names) not in ({"D", "M", "Y"}, {"H", "M", "S"}):
        said = {a: tuple(float(x) for x in got.groups()) for a in answers if (got := _THREE.match(str(a).strip()))}
    elif _likely(_COMA, answers):
        names = ("total", "eyes", "verbal", "motor")
        said = {a: (float(sum(each)), *map(float, each)) for a in answers if (got := _COMA.match(str(a).strip())) for each in [(int(got[2]), int(got[3]), int(got[4]))]}
    else:
        return None
    return (said, names) if len(said) >= FEWEST and len(said) >= 0.9 * len(answers) else None


def multiplied(answers, label: str = "") -> tuple[dict[str, tuple[float, ...]], tuple[str, ...]] | None:
    """60kg x 5 in a training log, 30cm x 40cm and 30 x 40 x 50 of a parcel,
    and 3 x 10 @ 60kg: the numbers in each answer, and what to call them. None
    where two of them are in different units, as 60kg and 130lb are not one
    measure."""
    if lettered := _of_a_kind(answers, label):
        return lettered
    if not _likely(_MULTIPLIED, answers):
        return None
    said = {a: m for a in answers if (m := _MULTIPLIED.match(" ".join(str(a).split())))}
    if len(said) < FEWEST or len(said) < 0.9 * len(answers):
        return None
    many = 3 if 2 * sum(m[5] is not None for m in said.values()) > len(said) else 2
    said = {a: m for a, m in said.items() if (m[5] is not None) == (many == 3)}
    if len(said) < 0.9 * len(answers):
        return None
    if many == 2 and all("@" in a for a in said) and len({m[3] for m in said.values()}) == 1:           # 80 @ 45p, of every journey claimed for
        return None
    units = []
    for i in range(many):
        spelt = {u.lower().rstrip("s"): u for m in said.values() if (u := m[2 * i + 2])}
        if len(spelt) > 1:
            return None
        units.append(next(iter(spelt.values()), ""))
    lengths = {u.lower() for u in units if u and _A_LENGTH.match(u)}
    if len(lengths) > 1:
        return None
    if units[-1] and _A_LENGTH.match(units[-1]) and not any(units[:-1]):          # 20 x 25cm
        units = [units[-1]] * many
    words = _THREE_NAMED.search(label.replace("_", " ")) if many == 3 else _headed(label)
    sides = {tuple(w.lower() for w in re.findall(r"(?:^|[^a-z])([hwdl])[:.]?\s?(?=\d)", a, re.I)) for a in said.values() for a in [a[0]]}
    if len(sides) == 1 and len(set(one := sides.pop())) == many:                      # H 13 x W 20
        names = [{"h": "height", "w": "width", "d": "depth", "l": "length"}[w] for w in one]
    elif words:
        named = [w for w in words.groups() if w]
        names = [_SIDES.get(w.lower(), w if w.isupper() else w.lower()) for w in named]
    elif many == 3 and _A_LOAD.match(units[2]) and not any(units[:2]):
        names = ["sets", "reps", "load"]
    elif many == 2 and _A_LOAD.match(units[0]) and not units[1]:
        names = ["load", "times"]
    else:
        names = [f"{w} number" for w in ("first", "second", "third")[:many]]
    names = [f"{w} in {u}" if u and not re.search(rf"(?<![a-z]){re.escape(u)}(?![a-z])", label, re.I) else w for w, u in zip(names, units)]
    return {a: tuple(float(m[2 * i + 1]) for i in range(many)) for a, m in said.items()}, tuple(names)


_A_UNIT = r"(?:°\s?[a-z]|[a-z]+[23²³]?|\"|')"
_TWICE = re.compile(rf"([£$€]?)\s?(-?\d[\d,]*(?:\.\d+)?)\s?({_A_UNIT}?)\s*[/|(,=]\s*([£$€]?)\s?(-?\d[\d,]*(?:\.\d+)?)\s?({_A_UNIT}?)\s*\)?", re.I)


def in_two_units(answers) -> tuple[dict[str, tuple[float, float]], tuple[str, str]] | None:
    """1484kJ / 413kcal and 10 miles (16 km): one amount told twice, or two
    amounts, each with a unit of its own that is the same all the way down."""
    if not _likely(_TWICE, answers):
        return None
    said = {a: m for a in answers if (m := _TWICE.fullmatch(" ".join(str(a).split())))}
    if len(said) < FEWEST or len(said) < 0.9 * len(answers):
        return None
    plain = lambda u: re.sub(r"(?<=[a-z]{3})s$", "", u.casefold())          # 1 mile and 5 miles
    units = [{plain(m[i] or m[i + 2]): m[i] or m[i + 2] for m in sorted(said.values(), key=lambda m: len(m[0]))} for i in (1, 4)]
    if any(len(u) != 1 or "" in u for u in units) or units[0].keys() == units[1].keys():
        return None
    first, second = (next(iter(u.values())) for u in units)
    if first.casefold() in ("st", "ft", "h", "hr", "hrs", "m", "min", "mins", "lb", "lbs", "'") and second.casefold() in ("lb", "lbs", "in", "ins", "m", "min", "mins", "s", "sec", "secs", "oz", '"'):
        return None                         # 5 ft, 10 in is one height
    return {a: (float(m[2].replace(",", "")), float(m[5].replace(",", ""))) for a, m in said.items()}, (first, second)


_APGAR = re.compile(r"(?<![a-z])apgars?(?![a-z])", re.I)
_G_AND_P = re.compile(r"^G\s?(\d{1,2})[\s,]*P\s?(\d{1,2})(?:\s?\+\s?\d{1,2})?$", re.I)              # G3P1+1: pregnancies, births, and those lost


def _pregnancies(answers) -> dict[str, tuple[float, float]] | None:
    """G2P1, as a maternity ward writes two pregnancies and one birth."""
    two = {a: (float(m[1]), float(m[2])) for a in answers if (m := _G_AND_P.match(str(a).strip()))}
    return two if len(two) >= max(3, 0.9 * len(answers)) else None


_PLUS_MINUS = re.compile(r"^(-?\d+(?:\.\d+)?)\s?(?:±|\+\s?/\s?[-\u2212\u2013])\s?(\d+(?:\.\d+)?)$")
_THE_SPREAD = re.compile(r"(?:±|\+\s?/\s?[-\u2212\u2013]|,|\(|\band\b|&)\s*(s\.?d\.?|s\.?e\.?m?\.?|std\.? ?(?:dev|err)\w*|standard (?:deviation|error))", re.I)


def _plus_minus(answers) -> dict[str, tuple[float, float]] | None:
    """5.48 ± 0.60, an average and its spread, as a paper's tables give them."""
    two = {a: (float(m[1]), float(m[2])) for a in answers if (m := _PLUS_MINUS.match(str(a).strip()))}
    return two if len(two) >= max(3, 0.9 * len(answers)) else None


def _its_spread(label: str) -> str:
    """Which spread it is, where the heading says so: mean ± SD, or mean ± SEM."""
    said = re.sub(r"[^a-z]", "", m[1].lower()) if (m := _THE_SPREAD.search(label)) else ""
    return "SE" if said.startswith(("se", "stderr", "stdandarderr", "standarde")) else "SD" if said else "spread"


def two_readings(answers, label: str = "") -> dict[str, tuple[float, float]] | None:
    """120/80, a blood pressure: two numbers in one answer, the higher first.
    Or 2-1, under a heading that says it is a score.
    None for anything that may be a date (25/12), a fraction (30/50) or a mark
    (45/60, where the second is the same or no less every time)."""
    if times := multiplied(answers, label) or in_two_units(answers):
        return times[0]
    two = {a: (float(m[1]), float(m[3])) for a in answers if (m := _ANY_TWO.match(str(a).strip())) and m[2] in "/|"} if not _PRESSURE.search(label.replace("_", " ")) else {}
    if (both := _headed(label)) and ":" in both[0]:                  # 24:13 under GF:GA, and 12:3 under Win:Loss
        two = {a: (float(m[1]), float(m[2])) for a in answers if (m := _SCORE.match(str(a).strip())) and ":" in str(a)}
    if ends := with_ends(answers) or _from_one_to_another(answers) or _pregnancies(answers) or _plus_minus(answers):
        return ends
    if _APGAR.search(label) and len(two) >= max(FEWEST, 0.9 * len(answers)) and all(max(x) <= 10 for x in two.values()):
        return two                          # 7/9, at one minute and at five
    if not two and (beside := _beside_brackets(answers)):
        return beside[0]
    if len(two) >= FEWEST and len(two) >= 0.9 * len(answers) and (_headed(label) or not any("/" in str(a) or "|" in str(a) for a in two)):
        return two                          # 12/3 under Max/min
    if _SCORED.search(label.replace("_", " ")) and (scored := {a: (float(m[1]), float(m[2])) for a in answers if (m := _SCORE.match(str(a).strip()))}):
        # 2-1: one side's and the other's. A score sheet of times would run past 59 on neither side, and 7:30 is a time.
        clock = all(":" in a and len(_SCORE.match(str(a).strip())[2]) == 2 for a in scored) and max(low for _, low in scored.values()) < 60
        return scored if len(scored) >= FEWEST and len(scored) >= 0.9 * len(answers) and not clock else None
    if 2 * sum(1 for a in answers[:LOOK] if _PAIR.match(str(a).strip())) < len(answers[:LOOK]):
        return None
    found = {a: (float(m[1]), float(m[2])) for a in answers if (m := _PAIR.match(str(a).strip()))}
    if len(found) < FEWEST or len(found) < 0.9 * len(answers) or sum(high > low for high, low in found.values()) < (0.95 if _PRESSURE.search(label.replace("_", " ")) else 1) * len(found):
        return None
    if not _PRESSURE.search(label.replace("_", " ")) and not all(high >= 60 and low >= 30 for high, low in found.values()):
        return None
    return found if len({low for _, low in found.values()}) > 1 else None


_ARROW = re.compile(rf"^(-?{_N})\s?([^\W\d_]{{1,6}}|%|°[CF]?)?\s?(?:→|➔|➜|⇒|[-=]+>)\s?(-?{_N})\s?([^\W\d_]{{1,6}}|%|°[CF]?)?$", re.I)


def _from_one_to_another(answers) -> dict[str, tuple[float, float]] | None:
    """34% → 80%: what it was, and what it became."""
    found = {a: (_number(m[1]), _number(m[4])) for a in answers if (m := _ARROW.match(str(a).strip())) and (m[3] or m[6] or "").lower() == (m[6] or m[3] or "").lower()}
    return found if len(found) >= FEWEST and len(found) >= 0.9 * len(answers) else None


def two_names(label: str, others=(), answers=()) -> tuple[str, str]:
    """What the two halves are. others: the names of the file's variables,
    as a score beside Home and Away is theirs, in that order. answers: as
    they were typed, for what is said of the second."""
    if with_ends(answers):
        return "estimate", "low", "high"
    if times := multiplied(answers, label):
        return times[1]
    if each := in_two_units(answers):
        both = _headed(label)                           # 170cm/72kg under Height/Weight, and 900kJ / 215kcal under Energy kJ/kcal
        if both and both[1] and {both[1].lower(), both[2].lower()} != {u.lower() for u in each[1]}:
            return tuple(f"{w if w.isupper() else w.lower()} in {u}" for w, u in zip(both.groups(), each[1]))
        return each[1]
    if _APGAR.search(label):
        return "1min", "5min"
    if _pregnancies(answers):
        return "pregnancies", "births"
    if _from_one_to_another(answers):
        return "before", "after"
    if _plus_minus(answers):
        return "mean", _its_spread(label)
    if beside := _beside_brackets(answers):
        return beside[2] or ("number" if beside[1] == "percent" else "figure"), beside[1]
    if (both := _headed(label)) and not _PRESSURE.search(label.replace("_", " ")):
        said = lambda w: w if w.isupper() else w.lower()
        return (said(both[1]), said(both[2])) if both[1] else (_SIDES[both[3].lower()], _SIDES[both[4].lower()])
    if _SCORED.search(label.replace("_", " ")) and not _PRESSURE.search(label.replace("_", " ")):
        sides = [str(n).lower().split("_")[0] for n in others if re.match(r"(home|away)(_?(team|side|club))?$", str(n), re.I)]
        return ("home", "away") if sides == ["home", "away"] else ("first", "second")
    return ("systolic", "diastolic") if _PRESSURE.search(label.replace("_", " ")) or _like_pressures(answers) else ("first number", "second number")


def _like_pressures(answers) -> bool:
    """140/90 and 128/76, whatever the heading: a blood pressure before and
    after is headed Before and After."""
    two = [(float(m[1]), float(m[3])) for a in answers if (m := _ANY_TWO.match(str(a).strip())) and m[2] == "/"]
    return len(two) >= FEWEST and len(two) >= 0.9 * len(answers) and all(80 <= a <= 260 and 40 <= b <= 150 and 15 <= a - b <= 130 for a, b in two)


def half_named(name: str, label: str, what: str) -> str:
    """What the variable of one half is called: Score_home for the home half
    of Score, and SBP and Temp_max where the heading, SBP/DBP or Temp
    max/min, names the two itself."""
    what = what.split(" in ")[0]                    # height in cm
    if what in ("mean", "SD", "SE", "spread"):
        return f"{re.sub(r'_(?:mean|average|avg|m)?_*(?:sd|sem?)?_*$', '', name, flags=re.I)[:50] or name[:50]}_{what}"
    alone = re.sub(r"\W+", "_", one_of_the_two(re.sub(r"(?<=\w)\s*\([^()]{1,8}\)\s*$", "", label), what)).strip("_")          # Grip_L for the L of Grip L/R (kg)
    if (three := _BY_THREE.search(label)) and what in three.groups() and re.match(r"[A-Za-z]", alone):
        return alone[:50]
    named = _headed(label) and alone.lower().endswith(what.lower()) and not alone.lower().startswith(re.sub(r"\W+", "_", label.lower()).strip("_"))
    what = {"£": "pounds", "$": "dollars", "€": "euros", "%": "percent"}.get(what, re.sub(r"[^\w\s]", "", what))         # Temp_C and Price_pounds, for °C and £
    return alone if named and re.fullmatch(r"[A-Za-z]\w{1,49}", alone) else f"{name[:50]}_{what.split()[0]}"


_OF_BOTH = re.compile(r"(.*?)((?:n|no|number|count|freq|frequency|mean|median|average|m))[,.]?\s*\((%|sd|se|iqr|percent|range)\)", re.I)


def one_of_the_two(label: str, what: str) -> str:
    """Temp max for the first of Temp max/min, and Drug n and Drug (%) for the two of Drug n (%)."""
    if what in ("low", "high") and re.fullmatch(r"\W*(high\W+low|low\W+high)\W*", label, re.I):
        return what.capitalize()
    if what in ("estimate", "low", "high"):
        said = label.strip()
        bare = _INTERVAL_SAID.sub("", said).strip() or said
        level = re.search(r"\d\d(?:\.\d+)?\s?%", said)
        return bare if what == "estimate" else f"{bare}, {'lower' if what == 'low' else 'upper'} end" + (f" of {level[0]} interval" if level else "")
    if what in ("1min", "5min") and _APGAR.search(label):
        return "Apgar at 1 minute" if what == "1min" else "Apgar at 5 minutes"
    if what in ("pregnancies", "births"):
        return what.capitalize()
    if (m := _BY_THREE.search(label)) and what in m.groups():                 # K of K/D/A
        return " ".join(f"{label[:m.start()]}{what}{label[m.end():]}".split())
    if what in ("mean", "SD", "SE", "spread"):
        return f"{re.sub(r'[(,]?[^(,]*(?:±|[+] ?/ ?[-−–]).*$', '', label).strip() or 'Value'} ({what})"
    if m := _OF_BOTH.fullmatch(label.strip()):
        return f"{m[1]}{m[2]}" if what in ("number", "figure") else f"{m[1]}({m[3]})" if m[3] == "%" else f"{m[1]}{m[3]}"
    both = _THREE_NAMED.search(label) or _BOTH.search(label) or _BY_LETTER.search(label) or _ON_TWO_SIDES.search(label)
    if not both or not (both.re is _THREE_NAMED or _headed(label)):
        return f"{label} ({what})"
    return f"{label[:both.start()]}{what if both.start() else what[:1].upper() + what[1:]}{label[both.end():]}"


_IN_HOURS = re.compile(r"(?<![a-z])(hours?|hrs?|overtime|worked)(?![a-z])", re.I)
_A_MOMENT = re.compile(r"(?<![a-z])(start|started|starts|begin|began|finish|finished|end|ended|open|opens|opened|opening|close|closes|closed|closing|from|until|till|arrived|left|in|out|at)(?![a-z])", re.I)


def _worked(answers: list[str]):
    """1:30 under Overtime or Hours worked, which is an hour and a half and no
    time of day. Under Duration it may be a minute and a half, and is left."""
    found = {a: int(m[1]) + float(m[2]) / 60 + (float(m[3]) / 3600 if m.re is _CLOCK else 0) for a in answers if (m := _CLOCK.match(a) or _MINUTES.match(a))}
    return (found, "hours") if found else None


HOW_LONG_IT_WAS = re.compile(r"(?<![a-z])(duration|length|running time|run ?time|elapsed|took|time taken|(?:track|song|lap|film|call|session) (?:time|length))(?![a-z])", re.I)
_SPENT_ON = re.compile(r"(?<![a-z])(?:block|flight|flying|airborne|journey|travel(?:ling)?|driving|cooking|playing|waiting|wait|queue(?:ing)?) time(?![a-z])", re.I)


def how_long(answers, label: str) -> bool:
    """Whether 0:52 and 1:24 are how long something took, and no time of day:
    the heading says so, or some have 0 for the hour, none is as late as ten
    and none is written 09:05. A flight at 07:15 and 18:40 is when it left."""
    said = [str(a).strip() for a in answers]
    at = [int(m[1]) if (m := _MINUTES.match(a)) else None for a in said]
    if len(at) < FEWEST or None in at or _A_MOMENT.search(label.replace("_", " ")):
        return False
    said_so = label.replace("_", " ")
    return bool(HOW_LONG_IT_WAS.search(said_so)) or max(at) < 10 and (bool(_SPENT_ON.search(said_so)) or 0 in at and not any(re.match(r"0\d:", a) for a in said))


def as_a_length(answers) -> dict[str, float]:
    """3:45 as 3.75, of minutes or of hours. {} where any of them is no such thing."""
    found = {a: int(m[1]) + float(m[2]) / 60 for a in answers if (m := _MINUTES.match(str(a).strip()))}
    return found if len(found) == len(list(answers)) else {}


STARTS, _FINISHES = (re.compile(rf"(?<![a-z])(?:{words})(?![a-z])", re.I) for words in ("start(?:s|ed|ing)?|beg[ai]n|from|arriv(?:es?|ed|al|ing)|received|called|logged|reported|booked in|checked in|triaged|in|on|opens?|opening|bed ?time|(?:went |go )?to (?:bed|sleep)|asleep|lights out", "finish(?:es|ed|ing)?|end(?:s|ed|ing)?|until|till?|to|left|depart(?:s|ed|ure|ing)?|leaves?|out|off|close[sd]?|closing|w[ao]ke(?:n|s)?|(?:got|get) up|wake ?up|awake|seen|discharged|served|answered|treated|resolved|delivered|collected|admitted"))


SETS_OFF = re.compile(r"(?<![a-z])(?:depart(?:s|ed|ure|ing)?|left|leaves?|set off|took off|take[- ]?off)(?![a-z])", re.I)
_GETS_THERE = re.compile(r"(?<![a-z])(?:arriv(?:es?|ed|al|ing)|land(?:s|ed|ing)|got (?:there|in|home))(?![a-z])", re.I)


DUE = re.compile(r"(?<![a-z])(?:sched(?:uled)?|due|timetabled?|planned|expected|target|booked|appointment|appt)(?![a-z])", re.I)
_IN_FACT = re.compile(r"(?<![a-z])(?:actual(?:ly)?|real|observed|recorded)(?![a-z])", re.I)


def start_and_finish(labels: dict[str, str]) -> tuple[str, str] | None:
    """Of the variables that hold times of day, in the order of the file, the
    one that says when something began and the next that says when it ended:
    Arrived and then Left is a stay, and Depart and then Arrive a journey."""
    said = {n: x.replace("_", " ") for n, x in labels.items()}
    due, real = ([n for n, x in said.items() if one.search(x) and not other.search(x)] for one, other in ((DUE, _IN_FACT), (_IN_FACT, DUE)))
    if len(due) == len(real) == 1:                      # the timetable, and when the bus came
        return due[0], real[0]
    began = off = None
    for name, label in labels.items():
        if off and _GETS_THERE.search(label.replace("_", " ")):
            return off, name
        off = name if SETS_OFF.search(label.replace("_", " ")) else off
        starts, ends = bool(STARTS.search(label.replace("_", " "))), bool(_FINISHES.search(re.sub(r"\bto (?=bed|sleep)", " ", label.replace("_", " "), flags=re.I)))
        if starts and not ends:
            began = name
        elif ends and not starts and began:
            return began, name
    return None


A_BREAK = re.compile(r"(?<![a-z])(?:breaks?|lunch|rest|dinner)(?![a-z])", re.I)
_A_DAY = re.compile(r"(?<![a-z])(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?(?![a-z])|\d", re.I)


def each_shift(labels: dict[str, str]) -> list[tuple[str, str, str]]:
    """Mon In and Mon Out, Tue In and Tue Out: where each began and ended, and
    what is said of both, for two or more of them. [] where any has no fellow."""
    held: dict[str, dict[str, str]] = {}
    for name, label in labels.items():
        said = label.replace("_", " ")
        starts, ends = STARTS.search(said), _FINISHES.search(said)
        if bool(starts) == bool(ends):
            return []
        one = starts or ends
        what = " ".join(re.sub(r"[^\w\s]", " ", f"{said[:one.start()]} {said[one.end():]}").split())
        pair = held.setdefault(what.casefold(), {"what": what})
        if (which := "start" if starts else "end") in pair:
            return []
        pair[which] = name
    return [(p["start"], p["end"], p["what"]) for p in held.values()] if len(held) > 1 and all(len(p) == 3 and k for k, p in held.items()) else []


def hours_of(what: str) -> str:
    """What the hours of a shift are called: Mon_hours."""
    stem = re.sub(r"\W+", "_", what).strip("_")[:50]
    return f"{'at_' if stem[:1].isdigit() else ''}{stem}_hours"


def adds_up(whats: list[str]) -> dict[str, int]:
    """What each shift counts for in the hours worked: 1, and -1 for a break.
    {} where they are not to be added, as Planned and Actual are the same day twice."""
    worked = [w for w in whats if not A_BREAK.search(w)]
    return {w: -1 if A_BREAK.search(w) else 1 for w in whats} if worked and (len(worked) == 1 or all(_A_DAY.search(w) for w in worked)) else {}


_FROM_TO = re.compile(r"^(.*\S)\s*(?:-|–|—|\bto\b|\buntil\b|\btill?\b)\s*(\S.*)$", re.I)


def _from_to(answers: list[str]):
    """09:00-17:00 and 10pm to 6am, as the hours between the two."""
    ends = {a: (m[1], m[2]) for a in answers if (m := _FROM_TO.match(a)) and time_of_day(m[1]) != time_of_day(m[2])}
    long = hours_between(ends.values())
    found = {a: long[pair][0] for a, pair in ends.items() if pair in long}
    return (found, "hours") if found else None


_HOW_OLD = re.compile(r"\b(ages?|aged|how old)\b", re.I)


def _spans(answers: list[str], how_old: bool = False):
    """1h 20m, 27 mins, 2 years 3 months. how_old: 10 days among them, as a burial register has it."""
    read: dict[str, list[tuple[float, str]]] = {}
    bare = True
    for a in answers:
        parts, at = [], 0
        while at < len(a) and (m := _SPAN.match(a, at)):
            parts.append((_number(m[1]), _part(m[2])))
            bare &= m[2].lower() == "m"
            at = m.end()
        if parts and at == len(a):
            read[a] = parts
    if not read or bare:                    # 5m by itself may as well be five metres
        return None
    used = {unit for parts in read.values() for _, unit in parts}
    if len(used) == 1:
        return {a: sum(n for n, _ in parts) for a, parts in read.items()}, f"{used.pop()}s"
    if "minute" in used and used & {"year", "week"} and not used & {"hour", "second"} and all(m[2].lower() == "m" for a in read for m in _SPAN.finditer(a) if _part(m[2]) == "minute"):          # 5y 8m; 14 wks, 3m
        read = {a: [(n, "month" if u == "minute" else u) for n, u in parts] for a, parts in read.items()}
        used = used - {"minute"} | {"month"}
    if used <= {"month", "year"}:
        return {a: sum(n * (12 if u == "year" else 1) for n, u in parts) for a, parts in read.items()}, "months"
    if used & {"month", "year"}:
        if not used <= {"week", "month", "year"} | ({"day"} if how_old else set()):            # a month is no fixed number of days: near enough only for how old a kitten is
            return None
        into = "years" if "year" in used else "months"
        days = {"day": 1, "week": 7, "month": 365.25 / 12, "year": 365.25}
        return {a: parts[0][0] if len(parts) == 1 and f"{parts[0][1]}s" == into else round(sum(n * days[u] for n, u in parts) / days[into[:-1]], 3 if "day" in used else 2) for a, parts in read.items()}, into
    return _best({a: sum(n * _SECONDS[u] for n, u in parts) for a, parts in read.items()})


def _out_of(answers: list[str]):
    """7/10 and 7 out of 10, where all are out of the same."""
    found = {a: (_number(m[1]), _number(m[2])) for a in answers if (m := _OUT_OF.match(a))}
    whole = {of for _, of in found.values()}
    if len(whole) != 1 or (of := whole.pop()) < 3 or any(n > of for n, _ in found.values()):
        return None
    bare = {a: _number(a) for a in answers if _BARE.match(a)}
    if len(found) < FEWEST - 1 or 3 * len(found) < len(bare) or max(bare.values(), default=0) > of:
        bare = {}
    return {a: n for a, (n, _) in found.items()} | bare, f"out of {of:g}"             # 7 beside 8/10


_ONE_BY_THE_OTHER = re.compile(r"^(\d{1,3})\s?[x×*]\s?(\d{1,3})\s?=\s?(\d{1,5})$", re.I)


def _one_by_the_other(answers: list[str]):
    """4x5=20, how likely by how bad in a register of risks: 20."""
    found = {a: tuple(map(int, m.groups())) for a in answers if (m := _ONE_BY_THE_OTHER.match(a))}
    return {a: float(c) for a, (x, y, c) in found.items() if x * y == c}, ""


_DONE = re.compile(r"(?<![a-z])(scores?|marks?|attend(?:ed|ance)|present|correct|right|completed?|done|passed|answered|hits?|made|achieved|taken|used)(?![a-z])", re.I)


def _share_of(answers: list[str]):
    """5/7 and 9/12 under Attended: out of different numbers, so as a share."""
    found = {a: (_number(m[1]), _number(m[2])) for a in answers if (m := _OUT_OF.match(a))}
    if len({of for _, of in found.values()}) < 2 or any(n > of or not of for n, of in found.values()):
        return None
    return {a: round(100 * n / of, 2) for a, (n, of) in found.items()}, "%"


_STARS = re.compile(r"^([★⭐🌟]{1,10}|[✓✔]{1,10})(½|1/2|0?\.5)?(☆{0,9})$")


def _stars(answers: list[str]):
    """★★★★, ★★★½ and ★★★☆☆, by how many are filled in, and **** typed for
    the same. Three at most are as likely to say how small a p value is."""
    if all(re.fullmatch(r"\*{1,10}", a.strip()) for a in answers) and len(answers) > 1 and max(len(a.strip()) for a in answers) > 3:
        return {a: float(len(a.strip())) for a in answers}, "stars"
    found = {a: (len(m[1]) + 0.5 * bool(m[2]), len(m[1] + m[3]) + bool(m[2])) for a in answers if (m := _STARS.match(a.replace("\ufe0f", "").replace(" ", "")))}
    ticks = any(a[:1] in "✓✔" for a in found)
    if not found or ticks and max(n for n, _ in found.values()) < 2:              # ✓ alone is yes
        return None
    whole = {of for (_, of), a in zip(found.values(), found) if "☆" in a}
    return {a: float(n) for a, (n, _) in found.items()}, f"out of {whole.pop()}" if len(whole) == 1 else "ticks" if ticks else "stars"


_SIGN = re.compile(r"^[-+\u2212(\s]*([£$€])")


_IN_CODES = re.compile(r"^[-+(]?\s*(?:GBP|EUR|USD|US\$)|(?:GBP|EUR|USD)\)?\s*$")


_QUID = re.compile(rf"^{_N}\s?(quid|euros?|dollars)$", re.I)


def with_signs(text: str) -> str:
    """GBP 18.00 as £18.00, 18.00 EUR and 18 euros as €18.00, and 12 quid as £12."""
    if m := _QUID.match(text.strip()):
        return f"{'£€$'['qed'.index(m[2][0].lower())]}{m[1]}"
    return f"{said[0]}{said[1]}" if _IN_CODES.search(text) and (said := currency_said(text)) else text


def currencies(answers) -> dict[str, str]:
    """The sign on each amount of money, where they are not all in one
    currency; empty where they are, or none has a sign."""
    found = {a: m[1] for a in answers if isinstance(a, str) and (m := _SIGN.match(with_signs(a)))}
    return found if len(set(found.values())) > 1 else {}


_FLAGGED = re.compile(rf"^(-?){_N}\s?\*?\s?\(?(H|L|HH|LL|N)\)?\s?\*?$")


_PAST = re.compile(rf"^([<>])\s?{_N}(?:\s?[HL])?$")


def _flagged(answers: list[str]):
    """5.2 H and 3.1 L beside 4.4, as a laboratory marks what is high or low."""
    bare = [_number(a) for a in answers if _BARE.match(a)]
    marked = {a: (m[3][0], (-1 if m[1] else 1) * _number(m[2])) for a in answers if (m := _FLAGGED.match(a))}
    high, low = ([n for _, (mark, n) in marked.items() if mark == which] for which in "HL")
    if len(bare) < 3 or not high or statistics.median(high) <= statistics.median(bare) or low and statistics.median(low) >= statistics.median(bare):
        return None
    past = {a: _number(m[2]) / (2 if m[1] == "<" else 1) for a in answers if (m := _PAST.match(a))}              # <1 beside 5.3 H is half of it, as laboratories do
    return {a: n for a, (_, n) in marked.items()} | {a: _number(a) for a in answers if _BARE.match(a)} | past, ""


_SIGNIFICANT = re.compile(rf"^(-?){_N}\s?(\*{{1,4}}|[†‡§]{{1,2}})$")


def _with_stars(answers: list[str]):
    """.62** and -.41*, as a paper marks what is significant or has a note
    at its foot; and hotels of 3* and 5*, where every one has its star."""
    marked = {a: m for a in answers if (m := _SIGNIFICANT.match(a))}
    bare = {a: _number(a.lstrip("-")) * (-1 if a.startswith("-") else 1) for a in answers if re.match(r"^-?" + _BARE.pattern[1:], a)}
    if not marked or len(marked) + len(bare) < 2:
        return None
    hotels = not bare and all(m[3] == "*" and m[2] in "1234567" for m in marked.values())
    return {a: (-1 if m[1] else 1) * _number(m[2]) for a, m in marked.items()} | bare, "stars" if hotels else ""


_AFTER_THE_FIRST = re.compile(r"^\+(?:(\d{1,2}):)?([0-5]?\d):([0-5]\d(?:\.\d+)?)$")


_PENCE = re.compile(rf"^(-?){_N}\s?(?:p|pence)$", re.I)


def _in_pence(answers: list[str]) -> bool:
    """149.9p, as a litre of petrol is: no book has nine tenths of a page."""
    return 2 * sum(bool(_PENCE.match(a)) and "." in a for a in answers) > len(answers)


def _pence(answers: list[str]):
    """22p, in pence; and in pounds where others are, as £1.20 is."""
    small = {a: (-1 if m[1] else 1) * _number(m[2]) for a in answers if (m := _PENCE.match(a))}
    pounds = {a: (-1 if m[1] else 1) * _number(m[3]) for a in answers if (m := _MONEY.match(a)) and m[2] == "£" and not m[4] and not m[5]}
    if not small:
        return None
    return ({a: n / 100 for a, n in small.items()} | pounds, "£") if pounds else (small, "pence")


_IN_CREDIT = re.compile(rf"^(-?)\s?([£$€]?)\s?{_N}\s?(CR|DR)$", re.I)


def _in_credit(answers: list[str]):
    """£12.20 CR beside £40.10: what is marked is the other way round from the
    rest. A bill in credit is below nought, and so is a balance marked DR.
    Where both are marked, credit is what there is."""
    marked = {a: m for a in answers if (m := _IN_CREDIT.match(a))}
    if not marked:
        return None
    bare = {a: (-1 if m[1] else 1) * _number(m[3]) for a in answers if (m := _MONEY.match(a)) and not m[4] and not m[5]}
    below = "CR" if {m[4].upper() for m in marked.values()} == {"CR"} and bare else "DR"
    return {a: _number(m[3]) * (-1 if (m[4].upper() == below) != bool(m[1]) else 1) for a, m in marked.items()} | bare, "£" if any(m[2] == "£" for m in marked.values()) else ""


_IN_HALF_YEARS = re.compile(r"\b(recall|review(ed)?|follow(ing)?[- ]?up|f/?up?|next (appointment|visit|seen)|see again|intervals?|duration|course)\b", re.I)
_FRACTION_OF_A_YEAR = re.compile(r"^(\d{1,3})\s?/\s?(12|52|7)$")


def _as_a_doctor_has_it(answers: list[str]):
    """3/12 for three months, 6/52 for six weeks and 4/7 for four days: all in the commonest."""
    held = {a: (int(m[1]), {"12": "months", "52": "weeks", "7": "days"}[m[2]]) for a in answers if (m := _FRACTION_OF_A_YEAR.match(a))}
    if not held:
        return None
    used = [unit for _, unit in held.values()]
    into = max(dict.fromkeys(used), key=used.count)
    return {a: float(n) if unit == into else round(n * _LONG[unit] / _LONG[into], 2) for a, (n, unit) in held.items()}, into


_PLACED = re.compile(r"^(?:=|joint |t-?)?(\d{1,4})(st|nd|rd|th)\s?=?$", re.I)


def _places(answers: list[str]):
    """1st to 30th, with 3rd= for a tie. Up to a dozen are an order of their own words (ratings.in_order)."""
    found = {a: float(m[1]) for a in answers if (m := _PLACED.match(a))}
    return (found, "") if len(found) > 12 else None


_IN_A_YEAR = {"a year": 1, "a month": 12, "a week": 52}


def _money(answers: list[str]):
    """£1.2k and £2.5m, beside £900. Without a currency sign, m is as likely
    metres. £32,000 pa is told by the year, unless others are by the month."""
    found = {a: m for a in answers if (m := _MONEY.match(a))}
    ends = {(m[4] or "").lower() for m in found.values()} - {""}
    every = {next(each for each, said in _EVERY.items() if re.fullmatch(said, m[5], re.I)) for m in found.values() if m[5]}
    if len(every) > 1 and every <= _IN_A_YEAR.keys() and all(m[5] for m in found.values()):         # rent by the week beside rent by the month
        by = [next(each for each in every if re.fullmatch(_EVERY[each], m[5], re.I)) for m in found.values()]
        into = max(sorted(every), key=by.count)
        return {a: round((-1 if m[1] else 1) * _number(m[3]) * _TIMES.get((m[4] or "").lower(), 1) * _IN_A_YEAR[each] / _IN_A_YEAR[into], 2) for (a, m), each in zip(found.items(), by)}, into
    if len(every) > 1 or not ends and not every:
        return None
    if every & _WITH_A_SIGN and not all(m[2] for m in found.values() if m[5]):
        return None
    if not any(m[2] for m in found.values()) and (ends & {"m", "b"} or every and max(_number(m[3]) for m in found.values()) < 1000):          # 3 a week is how often
        return None
    return {a: (-1 if m[1] else 1) * _number(m[3]) * _TIMES.get((m[4] or "").lower(), 1) for a, m in found.items()}, every.pop() if every else ""


# What is told in thousands and millions, and never in metres
_IN_MILLIONS = re.compile(r"\b(views?|likes|followers|following|subscribers|subs|plays|streams|downloads|installs|shares|impressions|reach|clicks|users|members|listeners|viewers|audience|population|inhabitants|people|copies|visits|visitors|hits|retweets|votes)\b", re.I)
_AS_MILLIONS = re.compile(rf"^({_N})\s?([kmb]|mn|bn|thousand|million|billion)?$", re.I)


def _millions(answers: list[str]):
    """3.3K and 1.2M beside 163, of the views a post had."""
    found = {a: _number(m[1]) * _TIMES[(m[3] or "").lower()] if m[3] else _number(m[1]) for a in answers if (m := _AS_MILLIONS.match(a))}
    return (found, "") if any(not a[-1].isdigit() for a in found) else None


_MILEAGE = re.compile(r"\b(mileage|odometer|miles)\b", re.I)
_SO_FAR = re.compile(rf"^{_N}\s?(k)?\s?(miles?|mi)?\.?$", re.I)


def _mileage(answers: list[str]):
    """55k, 12,300 miles and 43210, of cars for sale."""
    found = {a: _number(m[1]) * (1000 if m[2] else 1) for a in answers if (m := _SO_FAR.match(a))}
    return (found, "miles") if any(not a[-1].isdigit() for a in found) else None


_TEN_TO = re.compile(rf"^({_N})\s*[x×*.]?\s*10\s?(?:\^|\*\*?|e)?\s?(1?\d|[¹]?[²³⁶⁹])\s*/\s*(l|litre|u?l|[µμ]l|ml|mm\^?[3³])$", re.I)
_RAISED = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _ten_to(answers: list[str]):
    """14.5 x10^9/L, as a blood count is printed."""
    found = {a: m for a in answers if (m := _TEN_TO.match(a))}
    said = {(m[3].translate(_RAISED), m[4].lower().replace("μ", "µ").replace("litre", "l")) for m in found.values()}
    if len(said) != 1:
        return None
    (power, of), = said
    return {a: _number(m[1]) for a, m in found.items()}, f"×10{power}/{of[:-1]}L" if of.endswith("l") else f"×10{power}/{of}"


_THE_SAME_END = re.compile(rf"^({_N})\s?%\s+([a-z][a-z ]{{1,24}})$", re.I)


def _same_ending(answers: list[str]):
    """99% RA, a patient's oxygen on room air, where every one of them is."""
    found = {a: m for a in answers if (m := _THE_SAME_END.match(a))}
    ends = {m[3].lower(): m[3] for m in found.values()}
    return ({a: _number(m[1]) for a, m in found.items()}, f"% {next(iter(ends.values()))}") if len(ends) == 1 else None


_BOTH_WAYS = re.compile(rf"^(-?){_N}\s?([a-z°][a-z° ]{{0,14}}?)\s*[/|(,;=]\s*(-?){_N}\s?([a-z°][a-z° ]{{0,14}}?)\s*\)?$", re.I)
_RATHER = ("kcal", "kg", "km", "cm", "°c", "ml", "l", "g", "m", "c")


def _both_ways(answers: list[str]):
    """1046kJ / 250kcal and 5 miles (8 km): one amount said in two units, as
    the second goes up in step with the first. In the metric one, or kcal."""
    found = {a: m for a in answers if (m := _BOTH_WAYS.match(a))}
    units = {tuple(re.sub(r"(?<=[a-z]{3})s$", "", m[i].lower().strip()) for i in (3, 6)) for m in found.values()}               # 1 mile and 5 miles
    if len(found) < FEWEST or len(units) != 1 or len({*next(iter(units))}) < 2:
        return None
    first, second = ({a: (-1 if m[at] else 1) * _number(m[at + 1]) for a, m in found.items()} for at in (1, 4))
    one, two = next(iter(units))
    if {one[-1:], two[-1:]} == {"f", "c"}:
        hot, cold = (first, second) if one[-1] == "f" else (second, first)
        in_step = [abs((hot[a] - 32) / 1.8 - cold[a]) <= 0.8 for a in found]
    else:
        times = sorted(second[a] / first[a] for a in found if first[a])
        if not times or 0.99 < times[len(times) // 2] < 1.01:
            return None
        middle = times[len(times) // 2]
        in_step = [abs(second[a] - middle * first[a]) <= max(0.06 * abs(second[a]), 1 if second[a] == int(second[a]) else 0.1) for a in found]
    if sum(in_step) < 0.9 * len(found) or len(set(first.values())) < FEWEST:
        return None
    rather = lambda unit: _RATHER.index(unit) if unit in _RATHER else len(_RATHER)
    a_way, at = (first, 3) if rather(one) < rather(two) else (second, 6)
    said = next(iter(found.values()))[at].strip()
    return a_way, "°C" if said.lower() in ("c", "°c") else said


# How well an eye sees: 6/12 reads at 6 metres what others read at 12, and 20/40 is the same in feet.
_ACUITY = re.compile(r"^(6|20)/(\d{1,3}(?:\.\d)?)\s?(?:([-+])\s?([1-5])?)?$")
_LINES = {6: {3, 4, 4.8, 5, 6, 7.5, 7.6, 9, 9.5, 12, 15, 18, 19, 24, 30, 36, 38, 48, 60, 75, 95, 120}, 20: {10, 12, 12.5, 15, 16, 20, 25, 30, 32, 40, 50, 60, 63, 70, 80, 100, 125, 150, 160, 200, 250, 300, 320, 400}}
_SEEN_NEAR = {"cf": 1.9, "counting fingers": 1.9, "count fingers": 1.9, "hm": 2.3, "hand movements": 2.3, "hand movement": 2.3, "hand motion": 2.3}
_OF_AN_EYE = re.compile(r"\b(va|bcva|ucva|visual acuity|acuity|snellen|vision)\b", re.I)


def _acuity(answers: list[str], label: str):
    """6/6, 6/12 and CF as logMAR, which can be averaged: 0 is 6/6, and more
    is worse. A letter more or fewer (6/9+2) is 0.02."""
    found = {a: m for a in answers if (m := _ACUITY.match(a)) and float(m[2]) in _LINES[int(m[1])]}
    if len({m[1] for m in found.values()}) != 1 or len({m[2] for m in found.values()}) < (2 if _OF_AN_EYE.search(label) else 4) or len(found) < 0.6 * len(answers):
        return None
    letters = lambda m: 0.02 * int(m[4] or 1) * (1 if m[3] == "-" else -1) if m[3] else 0.0
    out = {a: round(math.log10(float(m[2]) / int(m[1])) + letters(m), 2) + 0.0 for a, m in found.items()}
    return out | {a: _SEEN_NEAR[a.lower().rstrip(".")] for a in answers if a.lower().rstrip(".") in _SEEN_NEAR}, "logMAR"


_TWO_GRADES = re.compile(r"^([1-9])\s?-\s?([1-9])$")


def _two_grades(answers: list[str]):
    """7-6 and 5-5, the two grades a GCSE in combined science is given: halfway between them."""
    found = {a: (int(m[1]), int(m[2])) for a in answers if (m := _TWO_GRADES.match(a))}
    if len(found) < 5 or not all(0 <= a - b <= 1 for a, b in found.values()) or not any(a == b for a, b in found.values()):
        return None
    return {a: (x + y) / 2 for a, (x, y) in found.items()} | {a: 0.0 for a in answers if a.upper() in ("U", "U-U", "UU")}, ""


_FAR = re.compile(r"\b(distance|dist|how far|race|run|ran|walked|cycled|ride|swum)\b", re.I)
FOR_MONEY = re.compile(r"\b(cost\w*|price\w*|paid|pay|payment\w*|amounts?|raised|budget\w*|spen[dt]\w*|sales|income|salary|fees?|fund\w*|donat\w*|donor\w*|sponsor\w*|worth|value|profit|turnover|revenue|wages?|prizes?|grants?|expenses?)\b", re.I)
_KILOMETRES = re.compile(r"^(\d+(?:\.\d+)?)\s?k$", re.I)
_PACE = re.compile(r"^(\d{1,2}):([0-5]\d)\s*(?:(?:min(?:ute)?s?)?\s*(?:/|per|a)\s*(km|k|kilometre|mi|mile|100 ?m|500 ?m))?$", re.I)
_PACED = re.compile(r"\b(pace|splits?|laps?)\b", re.I)
_EACH_OF = {"km": "km", "k": "km", "kilometre": "km", "mi": "mile", "mile": "mile"}


def _kilometres(answers: list[str]):
    """10k is ten kilometres under Distance, and not ten thousand."""
    return {a: float(m[1]) for a in answers if (m := _KILOMETRES.match(a))}, "km"


def _pace(answers: list[str]):
    """5:36/km in minutes, and 5:36 by itself under Pace, which is no time of day."""
    found = {a: m for a in answers if (m := _PACE.match(a))}
    each = {_EACH_OF.get(m[3].lower(), m[3].replace(" ", "")) for m in found.values() if m[3]}
    if len(each) > 1:                        # some to the mile and some to the kilometre
        return None
    return {a: int(m[1]) + int(m[2]) / 60 for a, m in found.items()}, f"minutes per {each.pop()}" if each else "minutes"


def _years_months(answers: list[str]):
    """10:11 as schools write a reading age: ten years and eleven months.
    With points, 10.11 is too where there is an 8.10, which no decimal is."""
    if any(re.match(r"^\d{1,2}\.10$", a) for a in answers) and all(re.match(r"^\d{1,2}(\.\d{1,2})?$", a) for a in answers):
        answers = {a: a.replace(".", ":") if "." in a else f"{a}:0" for a in answers}
        months = _years_months(list(answers.values()))
        return months and ({a: months[0][t] for a, t in answers.items() if t in months[0]}, "months")
    found = {a: (int(m[1]), int(m[2])) for a in answers if (m := re.match(r"^(\d{1,2}):(\d{1,2})$", a))}
    return ({a: 12.0 * y + m for a, (y, m) in found.items()}, "months") if found and all(m < 12 and 4 <= y <= 19 for y, m in found.values()) else None


def _two_units(answers: list[str]):
    """5'11" in inches and 11 st 4 lb in pounds."""
    for form, size, unit, sure in ((_FEET, 12, "inches", re.compile(r"\"|”|″|''|ft|feet|in", re.I)), (_STONES, 14, "pounds", re.compile(r"stone|lb|pound", re.I))):
        found = {a: int(m[1]) * size + float(m[2] or 0) for a in answers if (m := form.match(a))}
        if found and (any(sure.search(a) for a in found) or form is _STONES and len(found) > 2 and all(m[2] and float(m[2]) < 14 for a in found if (m := form.match(a)))):          # 11st 4, and no 11 st
            return found, unit
    found = {a: float(m[1] or 0) + float(m[2] or m[3] or 0) / 16 for a in answers if (m := _POUNDS.match(a))}          # 7lb 3oz at birth
    return ({a: round(n, 4) for a, n in found.items()}, "pounds") if any(re.search(r"oz|ounce|\d\s*(lbs?|pounds?)\W*\d", a, re.I) for a in found) else None


# Units of one kind, by the size of each. "m" is kept from km and miles, beside which it may be miles or minutes.
_KINDS = ({"mm": 0.1, "cm": 1.0, "m": 100.0, "inches": 2.54}, {"km": 1.0, "miles": 1.609344}, {"mg": 0.001, "g": 1.0, "kg": 1000.0, "lb": 453.59237, "mcg": 1e-6, "ng": 1e-9, "oz": 28.349523},
          {"ml": 1.0, "cl": 10.0, "l": 1000.0, "pints": 568.26125, "cc": 1.0}, {"m²": 1.0, "ha": 10_000.0, "acres": 4046.8564, "sq ft": 0.09290304, "km²": 1e6},
          {"Kbps": 1.0, "Mbps": 1e3, "Gbps": 1e6}, {"KB": 1.0, "MB": 1e3, "GB": 1e6, "TB": 1e9}, {"W": 1.0, "kW": 1e3, "MW": 1e6, "GW": 1e9}, {"Wh": 1.0, "kWh": 1e3, "MWh": 1e6, "GWh": 1e9}, {"kcal": 4.184, "kJ": 1.0},
          {"bar": 1.0, "mbar": 0.001, "psi": 0.0689476, "kPa": 0.01, "mmHg": 0.00133322}, {"mph": 1.609344, "km/h": 1.0, "knots": 1.852, "m/s": 3.6},
          {"ppm": 1.0, "ppb": 0.001}, {"mg/l": 1.0, "µg/l": 0.001, "g/l": 1000.0, "ng/l": 1e-6}, {"mmol/l": 1.0, "µmol/l": 0.001, "nmol/l": 1e-6})
# And how each of those that no heading is asked about is written
_ALSO_SAID = {unit: re.compile(rf"(?<![a-z])(?:{words})(?![a-z])", re.I) for unit, words in {
    "oz": "ozs?|ounces?", "mcg": "mcgs?|[µμu]g|micrograms?", "ng": "ng|nanograms?", "cc": "cc", "m²": "sq\\.? ?m(?:et(?:re|er)s?)?|m²|square met(?:re|er)s?", "ha": "ha|hectares?", "acres": "acres?",
    "sq ft": "sq\\.? ?(?:ft|feet|foot)|ft²|square (?:feet|foot)", "km²": "sq\\.? ?km|km²|square kilomet(?:re|er)s?", "Kbps": "kbps|kbits?/s(?:ec)?", "Mbps": "mbps|mbits?/s(?:ec)?", "Gbps": "gbps|gbits?/s(?:ec)?", "KB": "kb|kilobytes?", "MB": "mb|megabytes?", "GB": "gb|gigabytes?", "TB": "tb|terabytes?",
    "W": "w|watts?", "kW": "kw|kilowatts?", "MW": "mw|megawatts?", "GW": "gw|gigawatts?", "Wh": "wh", "kWh": "kwh", "MWh": "mwh", "GWh": "gwh", "kcal": "kcals?|calories|cals?", "kJ": "kj|kilojoules?",
    "bar": "bar", "mbar": "mbar|hpa|millibars?", "psi": "psi", "kPa": "kpa", "mmHg": "mm ?hg", "mph": "mph|miles (?:per|an) hour", "km/h": "km/?h|kp?mh|kph", "knots": "knots?|kts?|kn", "m/s": "m/s",
    "ppm": "ppm", "ppb": "ppb", "mg/l": "mg/l|[µμu]g/ml|mg/lit(?:re|er)", "µg/l": "[µμu]g/l|mcg/l|ng/ml", "g/l": "g/l|mg/ml", "ng/l": "ng/l", "mmol/l": "mmols?/l", "µmol/l": "[µμu]mols?/l", "nmol/l": "nmols?/l"}.items()}


def _spelt(unit: str) -> str | None:
    """kg for kgs, kilos and kilograms."""
    if unit in ("mW", "mWh", "Mg"):                 # a thousandth of a watt, and no million of them; a tonne
        return None
    return next((u for u, said in (*_SAID.items(), *_ALSO_SAID.items()) if u not in _LONG and said.fullmatch(unit)), None)


def _to_two_places(x: float) -> float:
    """1.79 for 1.7907, and 0.0003 for 0.000301."""
    return round(x, 2) if abs(x) >= 0.1 or not x else float(f"{x:.3g}")


def a_unit(word: str) -> bool:
    """Whether this is what something is measured in, and no thing to be counted."""
    return any(said.fullmatch(word.strip()) for said in _SAID.values())


def a_kind_of_unit(word: str) -> bool:
    """The same of areas, powers, speeds and the rest that no heading is asked about."""
    return any(said.fullmatch(word.strip()) for said in _ALSO_SAID.values())


def _unlike(answers: list[str]):
    """72 kg beside 11 st 4 lb, or 1.8 m beside 178 cm and 5'11": lengths or
    weights people gave in the units they think in, all in the commonest."""
    held: dict[str, tuple[str, float]] = {}
    for a in answers:
        if (m := _UNIT.match(a)) and (unit := _spelt(" ".join(m[3].split()).rstrip("."))):
            held[a] = (unit, (-1 if m[1] else 1) * _number(m[2]))
        elif m := _FEET.match(a):
            held[a] = ("inches", int(m[1]) * 12 + float(m[2] or 0))
        elif m := _STONES.match(a):
            held[a] = ("lb", int(m[1]) * 14 + float(m[2] or 0))
        elif m := _POUNDS.match(a):
            held[a] = ("lb", float(m[1] or 0) + float(m[2] or m[3] or 0) / 16)
    best = None
    metres = [n for u, n in held.values() if u == "m"]
    long = {"km": 1.0, "miles": 1.609344, **({"m": 0.001} if metres and min(metres) >= 50 else {})}          # swims of 1500m beside runs of 10 km; 26.2m is miles
    for kind in (*(k for k in _KINDS if "km" not in k), long):
        some = {a: x for a, x in held.items() if x[0] in kind}
        used = [u for u, _ in some.values()]
        if len(set(used)) > 1 and (best is None or len(some) > len(best[0])):
            into = max(dict.fromkeys(u for u in used if kind is not long or u != "m"), key=used.count)
            best = {a: n if u == into else _to_two_places(n * kind[u] / kind[into]) for a, (u, n) in some.items()}, into
    return best


_DEGREES = re.compile(rf"^([-+]?{_N})\s?(°|º|deg(?:rees)?\.?)?\s?(c(?:elsius|entigrade)?|f(?:ahrenheit)?)$", re.I)


def _degrees(answers: list[str], label: str):
    """65F beside 18C: all in the scale that more of them are in. 99.1F beside
    36.8 and 37.2 is 37.3, where those have no letter and it falls among them."""
    held = {a: (float(m[1].replace(",", "")), m[4][0].upper()) for a in answers if (m := _DEGREES.match(a)) and (m[3] or re.search(r"(?<![a-z])(temp|temperature|fever|heat)", label, re.I))}
    used = [scale for _, scale in held.values()]
    if len(set(used)) == 1 and (bare := {a: _number(a) for a in answers if _BARE.match(a)}) and len(bare) >= max(FEWEST, 2 * len(held)):
        into, wide = "CF"[used[0] == "C"], max(1.0, max(bare.values()) - min(bare.values()))
        among = lambda x: min(bare.values()) - wide <= x <= max(bare.values()) + wide
        made = {a: round((x - 32) / 1.8 if into == "C" else x * 1.8 + 32, 2) for a, (x, _) in held.items()}
        return (bare | made, f"°{into}") if all(among(made[a]) and not among(x) for a, (x, _) in held.items()) else None
    if len(set(used)) < 2:                 # 64C to 68C under Mash temp
        return ({a: x for a, (x, _) in held.items()}, f"°{used[0]}") if used else None
    into = max("CF", key=used.count)
    return {a: x if scale == into else round((x - 32) / 1.8 if into == "C" else x * 1.8 + 32, 2) for a, (x, scale) in held.items()}, f"°{into}"


def _in_the_headings(answers: list[str], label: str):
    """3.2, 203g and 1.3kg under Yield (kg): all in kilograms, as the heading says."""
    said = [u for u, how in (*_SAID.items(), *_ALSO_SAID.items()) if u not in _LONG and how.search(label)]
    kind = next((k for k in _KINDS if len(said) == 1 and said[0] in k), None)
    if kind is None:
        return None
    out, others = {}, set()
    for a in answers:
        if _BARE.match(a):
            out[a] = _number(a)
        elif (m := _UNIT.match(a)) and (unit := _spelt(" ".join(m[3].split()).rstrip("."))) in kind:
            out[a] = round((-1 if m[1] else 1) * _number(m[2]) * kind[unit] / kind[said[0]], 6)
            others.add(unit)
    return (out, said[0]) if others - {said[0]} and not others & {"lb", "inches", "miles"} else None          # beside 9 lb and 10 lb, 6 may be pounds


def of_things(unit: str) -> bool:
    """Whether a unit is of things there can be none of: bags, tablets and times. Not kg, miles and hours."""
    return unit not in _LONG and re.fullmatch(r"[a-z]{3,}s", unit) is not None and _spelt(unit) is None and unit not in ("degrees", "celsius", "inches", "stones", "stars")


def _known_by(unit: str) -> str:
    """unit a week for units/week, units per week and Units a week; person with it for people with it."""
    unit = re.sub(r"\s*/\s*|\s+(?:per|each|every)\s+", " a ", unit.lower())
    unit = re.sub(r"\bpeople\b", "person", re.sub(r"\bchildren\b", "child", unit))
    first, _, rest = unit.partition(" ")
    return " ".join([re.sub(r"(?<=[a-z]{2})s$", "", first), *rest.split()])


_TENTHS = re.compile(r"-?\d{1,3}\.\d[CF]$")          # 12.7C, and no 5C which is a class


def _one_unit(answers: list[str]):
    """12 kg, 5 stars and 1 star: the commonest unit, and what is written with it."""
    by: dict[str, dict[str, float]] = {}
    warm = sum(bool(_TENTHS.match(a)) for a in answers) >= max(3, len(answers) / 2)
    said: dict[str, str] = {}
    more: dict[str, bool] = {}
    litres = sum(a.endswith("L") and a[-2:-1] in "0123456789 " for a in answers) >= 0.9 * len(answers) and any("." in a for a in answers)          # 1.6L of an engine, and not 5.2 L, a low result among others
    for a in answers:
        m = _UNIT.match(a)
        if m and (m[3] == "°" or warm and _TENTHS.match(a)):
            word = "degrees" if m[3] == "°" else f"°{m[3]}"
            by.setdefault(word, {})[a] = (-1 if m[1] else 1) * _number(m[2])
            said[word] = word
            continue
        if not m or _NO_UNIT.match(m[3]) or _STREET.search(m[3]) or len(m[3].strip()) == 1 and m[3].strip() not in ("gmlL" if litres else "gml"):
            continue
        unit = " ".join(m[3].split()).rstrip(".")
        key = _spelt(unit) or _known_by(unit)
        by.setdefault(key, {})[a] = (-1 if m[1] else 1) * _number(m[2])
        if key in _SAID and said.get(key, unit).lower() != unit.lower():
            said[key] = key                 # 5 mi, 3 miles
        elif (_number(m[2]) != 1, len(unit)) > (more.get(key, False), len(said.get(key, ""))):           # people, though 1 person is there too
            said[key], more[key] = unit, _number(m[2]) != 1
    if not by:
        return None
    key = max(by, key=lambda k: len(by[k]))
    short = next((k for k in by if key.startswith(f"{k} a ")), None)              # 14 units beside 10 units a week
    return {**by[key], **by.get(short, {})}, said[key]


_TIME_IN_EACH = re.compile(r"\b(hours?|hrs?|mins?|minutes?|days?)\s?/\s?(?:days?|wks?|weeks?|mths?|months?|yrs?|years?)\b|(?<=\bhours) (?:wk|week)\b", re.I)          # Hours/wk, and not Age/years


def _asked_in(label: str) -> str | None:
    """The unit of time a heading asks for: Years at this address, Hours
    worked each week, Age. None where it names none, or two."""
    label = re.sub(r"\bsecond\b", " ", _EACH.sub(" ", _TIME_IN_EACH.sub(r"\1", label)), flags=re.I)            # the second child
    named = [u for u in _LONG if _SAID[u].search(label)]
    if len(named) == 2 and "years" in named and not re.search(r"(?<![a-z])(?:years?|yrs?)(?![a-z])", label, re.I):          # Age in months
        named.remove("years")
    return named[0] if len(named) == 1 else None


def in_units_of_time(label: str) -> bool:
    """Whether a heading asks for a length of time: Sickness (days)."""
    return _asked_in(label.replace("_", " ")) in ("minutes", "hours", "days", "weeks", "months")


_TIME_OFF = re.compile(r"(?<![a-z])(?:leave|holidays?|vacation|absen(?:t|ce)|sick(?:ness)?|time off|pto|toil)(?![a-z])", re.I)            # 26 days of it are not to be set beside 20:53 worked


def in_one_unit(found: dict[str, tuple[str, float]], labels: dict[str, str]) -> dict[str, tuple[str, float]]:
    """Several variables of a file that hold lengths of time, all in the
    longest of their units, so that Estimate and Spent can be set side by
    side. One that would then be next to nothing keeps its own, as does one
    whose heading names a unit. found: by variable, the unit read gives and
    the middle one of its lengths. Returns the units, and what to multiply by."""
    size = {f"{unit}s": n for unit, n in _SECONDS.items() if unit != "week"}
    times = {n for n, (unit, _) in found.items() if unit in size and not _TIME_OFF.search(labels.get(n, "").replace("_", " ")) and not _asked_in(labels.get(n, "").replace("_", " "))}
    into = max((found[n][0] for n in times), key=size.get, default="")
    if into in ("minutes", "seconds") and any(unit == "working hours" for unit, _ in found.values()):          # beside an estimate that has days of eight of them
        into = "hours"
    by = {n: size[found[n][0]] / size[into] for n in times}
    return {n: (into, by[n]) if n in times and abs(middle) * by[n] >= 0.1 else (unit, 1.0) for n, (unit, middle) in found.items()}


def _agrees(unit: str, label: str, with_it: int, without: int) -> bool:
    """Whether numbers with no unit may be taken to be in the one others are
    typed with. A heading that names units settles it: "6 months" beside 1, 2
    and 5 under Years at this address makes no month of those. Under one that
    names none, or this one among other lengths of time, most answers have to
    be typed with it."""
    ways = _SAID if unit.lower() in _USUAL else {**_SAID, **_ALSO_SAID}
    named = {u for u, said in ways.items() if said.search(label)}
    ours = {u for u in named if ways[u].fullmatch(unit)}
    if ours and ours <= _LONG.keys():
        named &= _LONG.keys()
    return with_it >= max(3, without) if not named or ours and len(named) > 1 and ours <= _LONG.keys() else bool(ours)


_WORDS = {w: float(i) for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)} | {"a couple": 2.0, "couple": 2.0, "a dozen": 12.0, "a few": 3.0}
_TIMES_OVER = {"once": 1.0, "twice": 2.0, "three times": 3.0, "thrice": 3.0}
_HOW_OFTEN = re.compile(r"\b(?:times|how often|visits|frequency)\b", re.I)
_OF_TIME = r"(?:second|sec|minute|min|hour|hr|day|week|wk|month|year|yr|mile)s?"
_IN_WORDS = re.compile(rf"\b(?:half|quarters?|couple|an?|{'|'.join(list(_WORDS)[:12])})\b.*\b{_OF_TIME}\b|\bhour and a|\d\s?h(?:ou)?rs?\.?\s?\d\d?$|\d\s?h\s?\d\d$|\d and a half", re.I)
_AS_FIGURES = tuple((re.compile(rf"\b(?:{said})\b", re.I), now) for said, now in (
    (r"three[- ]quarters of an hour", "45 minutes"), (r"(?:a )?quarter of an hour", "15 minutes"), (r"(?:a )?half (?:an |a )?hour", "30 minutes"),
    (rf"(?:an? |one )?({_OF_TIME}) and a half", r"1.5 \1"), (rf"(\d+|{'|'.join(list(_WORDS)[:12])}) and a half ({_OF_TIME})", r"\1½ \2"), (rf"half a ({_OF_TIME})", r"0.5 \1"),
    (rf"(?:a )?couple (?:of )?({_OF_TIME})", r"2 \1"), (rf"an? ({_OF_TIME})", r"1 \1")))


_ISO_TIME = re.compile(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$")


def _iso_time(text: str) -> str:
    """PT34M56S, as a computer writes a length of time, as 34 minutes 56 seconds."""
    m = _ISO_TIME.match(text) if text[:1] == "P" else None
    return " ".join(f"{n} {unit}" for n, unit in zip(m.groups(), ("days", "hours", "minutes", "seconds")) if n) or text if m else text


def times_as_figures(text: str) -> str:
    """Half an hour, an hour and a half and two hours as 30 minutes, 1.5
    hours and 2 hours; 1hr 15 as 1hr 15 minutes."""
    if not _IN_WORDS.search(text):
        return text
    for how, now in _AS_FIGURES:
        text = how.sub(now, text)
    text = re.sub(rf"\b({'|'.join(list(_WORDS)[:12])})(?=½?\s{_OF_TIME}\b)", lambda m: f"{_WORDS[m[1].lower()]:g}", text, flags=re.I)
    return parts_as_decimals(re.sub(r"(\d\s?h(?:(?:ou)?rs?)?\.?)\s?(\d\d?)$", r"\1 \2 minutes", text, flags=re.I))


def _bare_times(table: dict[str, float], unit: str, plain: list[str]) -> dict[str, float]:
    """20 beside 45 mins, 30 mins and 1 hour: minutes too, as it would be out
    of all proportion as hours."""
    bare = {a: _number(a) for a in plain if a not in table and _BARE.match(a)}
    if not bare or unit not in ("seconds", "minutes", "hours", "days") or len(bare) > len(table):
        return {}
    typed = [_part(m[2]) for a in table if (m := _SPAN.search(a))]
    low, high = min(table.values()) / 2, 2 * max(table.values())
    fits = [by for u in dict.fromkeys(typed) if u in _SECONDS and all(low <= n * (by := _SECONDS[u] / _SECONDS[unit[:-1]]) <= high for n in bare.values())]
    return {a: round(n * fits[0], 4) for a, n in bare.items()} if len(fits) == 1 and len(typed) > 2 else {}


def _with_bare(table: dict[str, float], unit: str, plain: list[str], label: str) -> tuple[dict[str, float], str]:
    """16 hrs beside 20, 37.5 and 40: the numbers with no unit are hours too
    where the ones with it are of their size. Beside 30 and 45, 1 hour says
    that those are minutes, and nothing is made of them. Where the
    heading asks for a unit of time the numbers are in that, and the rest are
    turned into it: 6 months beside 1, 2 and 5 years is half a year."""
    if not unit or unit.startswith("out of") or unit.lower() not in _USUAL and _spelt(unit) not in _ALSO_SAID:        # “1068 again” is a slip, and no unit
        return table, unit
    bare = {a: _number(a) for a in plain if a not in table and _BARE.match(a)}
    if len(bare) > 1 and unit in _LONG and (asked := _asked_in(label)):
        return {**{a: n if unit == asked else n * _LONG[unit] / _LONG[asked] for a, n in table.items()}, **bare}, asked
    # One alone, among many miles, is miles as long as it is of their size.
    if len(bare) == 1 and unit not in _LONG and len(table) >= 5 and min(table.values()) <= (alone := next(iter(bare.values()))) <= max(table.values()):
        return {**table, next(iter(bare)): alone}, unit
    if len(bare) < 2 or not table or not _agrees(unit, label, len(table), len(bare)) or not all(min(bare.values()) / 2 <= v <= 2 * max(bare.values()) for v in table.values()):
        return table, unit
    as_typed = lambda a: (m := re.search(_N, a)) is not None and _number(m[0]) == abs(table[a])
    return {**table, **bare} if all(as_typed(a) for a in table) else table, unit          # 1h 20m is 80 minutes, and no guide to a bare 40


_WET = re.compile(r"(?<![a-z])(?:rain(?:fall)?|snow(?:fall)?|precip\w*)(?![a-z])", re.I)
_A_LITTLE_OF = {"g", "mg", "kg", "µg", "μg", "ug", "ml", "l", "%", "mg/l", "µg/l", "mg/ml", "g/l", "ppm", "ppb"}
_NO_RAIN = {"nil", "none", "dry", "no rain"}
_CENTILE = re.compile(r"(?:per)?centiles?(?![a-z])|(?<![a-z])%iles?(?![a-z])", re.I)
_NTH = re.compile(r"^([<>]?)\s?(\d{1,2}(?:\.\d+)?|100)\s?(?:st|nd|rd|th)?(?: (?:per)?centile)?$", re.I)


def _centiles(answers: list[str]):
    """0.4th, 2nd, 25th and 99.6th on a growth chart, and <1st, which is
    somewhere in the first of them. As words, 2nd comes after 16th."""
    found = {a: m for a in answers if (m := _NTH.match(a))}
    return ({a: float(m[2]) / 2 if m[1] == "<" else float(m[2]) for a, m in found.items()}, "") if any(a[-1:].isalpha() for a in found) else None


TOLD_IN_YEARS = re.compile(r"\d{1,2};\s?(?:0?\d|1[01])(?:\.\d{1,2})?")


def _years_and_after(answers: list[str]):
    """5;09 as those who study how children talk write an age: five years and nine months."""
    found = {a: a.split(";") for a in answers if TOLD_IN_YEARS.fullmatch(a)}
    return ({a: 12.0 * int(y) + int(float(m)) for a, (y, m) in found.items()}, "months") if found else None


_MANY_TIMES = re.compile(r"^(\d+(?:\.\d+)?)\s?[x×]$", re.I)


def _so_many_times(answers: list[str]):
    """3.4x, what came back for each pound spent, or a lens of 10x."""
    found = {a: float(m[1]) for a in answers if (m := _MANY_TIMES.match(a))}
    return (found, "times") if found else None


def a_guess(said: str, label: str = "") -> bool:
    """Whether what near made of it is as near as can be: 10-15 units, 20+ hours, about 6 miles.
    Not 9:00-17:30, and not 7-15 under Weight (lb oz)."""
    if re.fullmatch(r"\d{1,3}\s?[-/\u2013]\s?\d{1,2}", said.strip()) and any(heading.search(label) for heading, *_ in _TWO_IN_THE_HEADING):
        return False
    if (m := _TWO_GRADES.match(said)) and m[1] >= m[2]:                     # 7-6, two grades
        return False
    if said.strip().lower() == "trace" or _WET.search(label) and said.strip().lower() == "tr" or (_CENTILE.search(label) or _PAST.match(said.strip())) and said.strip()[:1] in "<>":
        return True
    if _CENTURY.match(said) or re.match(r"^(?:c|ca|circa)\.?\s?\d{4}|^\d{3}0s$", said, re.I):
        return True
    return bool(re.search(r"\d\s?k?\s?(?:[-\u2013\u2014]|to|or|and)\s?[£$€]?\d|\d\s?\+(?!\s?\d)|\d.* (?:or|and) (?:more|over)$|^<|^(?:under|less than|below)\b|^\W*(?:about|abt|approx|around|roughly|over|more than|at least|nearly|almost)\b", said, re.I)) and not re.search(r":\d|\d\s?[ap]\.?m", said, re.I)


def near(table: dict[str, float], plain: list[str], unit: str) -> dict[str, float]:
    """10-15 units and 20+ units a week, beside many that are plain: as near as can be (roughly)."""
    if not unit or unit in ("£", "$", "€") or unit.startswith("out of"):
        return {}
    one = _known_by(unit).split(" a ")[0]
    ours = lambda said: (_spelt(said) or _known_by(said).split(" a ")[0]) == one or _spelt(unit) == _spelt(said) is not None or unit in _LONG and (_SAID[unit].fullmatch(said) or said == unit[0])
    held = {f"{n:g}": ("", 1.0) for n in table.values()}
    for a in plain:
        if a not in table and (m := re.match(r"^(.*?\d\s?\+?)\s*([^\W\d][^\d]*?)(\s(?:or|and) (?:more|over))?$", a)):
            said = m[2].strip()
            if ours(said):
                held[f"{m[1].strip()}{m[3] or ''}"] = (a, 1.0)
            elif unit in _LONG and unit not in ("months", "years") and (other := next((u for u in ("seconds", "minutes", "hours", "days", "weeks") if _SAID[u].fullmatch(said)), None)):          # 1-2 hours beside 45 mins
                held[f"{m[1].strip()}{m[3] or ''}"] = (a, _LONG[other] / _LONG[unit])
    if sum(1 for a in table if _BARE.match(a)) >= 5:             # 45-60 beside 20, 35 and 1hr 15
        held |= {a: (a, 1.0) for a in plain if a not in table and _BETWEEN.match(a)}
    return {held[said][0]: n * held[said][1] for said, n in roughly(held, "").items() if held[said][0]}


_BELOW = re.compile(rf"^(?:<|under|less than|below)\s?{_N}\s?([^\W\d_][^\d]*)?$", re.I)


def below(table: dict[str, float], plain: list[str], unit: str, label: str) -> dict[str, float]:
    """<1 yr beside 12 yrs is half a year, as a laboratory reads what is too little to measure; not
    where there are few others, as under 5 beside 5 to 10 is a band."""
    if len(set(table.values())) < 8 or unit in ("", "£", "$", "€") or unit.startswith("out of"):
        return {}
    found = {a: m for a in plain if a not in table and (m := _BELOW.match(a))}
    ours = lambda said: not said or _spelt(said.strip()) == _spelt(unit) is not None or unit in _LONG and _SAID[unit].fullmatch(said.strip())
    part = 1 if re.search(r"\b(ages?|aged|old)\b", label, re.I) else 2              # nobody's guess of an age under 18 is nine
    return {a: _number(m[1]) / part for a, m in found.items() if ours(m[2])}


_LED_BY = re.compile(r"^([^\W\d_]{2,12})[ :.]+(?=\d)")


def _without_the_heading(held: dict, label: str) -> dict:
    """EBL 450 beside 300ml under Blood loss, and Age 45 under Age: the heading said again in front of the number."""
    if not (led := {a: m[1].lower() for a, t in held.items() if (m := _LED_BY.match(t))}) or len(led) > 0.8 * len(held):
        return held
    words = re.findall(r"[^\W\d_]+", label.lower())
    initials = {"".join(w[0] for w in words[i:j]) for i in range(len(words)) for j in range(i + 2, len(words) + 1)}
    again = {a for a, w in led.items() if w in words or w in initials or w[0] == "e" and w[1:] in initials}               # E for estimated
    return {a: _LED_BY.sub("", t) if a in again else t for a, t in held.items()}


def _read_by(ways, plain: list[str], label: str):
    """The way that reads most of them, with what it makes of them, or None."""
    found = [(way, *_with_bare(*f, plain, label)) for way in ways if (f := way(plain))]
    found = [f for f in found if len(set(f[1].values())) >= FEWEST]
    return max(found, key=lambda f: len(f[1])) if found else None


_ON_EARTH = re.compile(r"^(\d{1,3}(?:\.\d+)?)\s*(°|deg(?:rees)?)?\s*([NSEW])$")
_IN_PARTS = re.compile(r"^(\d{1,3})\s*°\s*(\d{1,2}(?:\.\d+)?)\s*['\u2019\u2032]\s*(?:(\d{1,2}(?:\.\d+)?)\s*(?:[\"\u201d\u2033]|''|\u2032\u2032)\s*)?([NSEW])$")


def _on_earth(answers: list[str]):
    """53.5299° N and 1.1437° W, or 51°30'26"N: degrees, below nought to the south and the west."""
    out, ways = {}, set()
    for a in answers:
        if m := _IN_PARTS.match(a):
            n, way = int(m[1]) + _number(m[2]) / 60 + (_number(m[3]) / 3600 if m[3] else 0), m[4]
        elif (m := _ON_EARTH.match(a)) and (m[2] or "." in m[1]):
            n, way = _number(m[1]), m[3]
        else:
            continue
        if n > (90 if way in "NS" else 180):
            return None
        ways.add(way)
        out[a] = round(-n if way in "SW" else n, 6)
    return (out, "degrees") if out and (ways <= {"N", "S"} or ways <= {"E", "W"}) else None


_LATE = re.compile(r"\b(delays?|late|lateness|punctual\w*|minutes? late|mins? late|behind|variance|on ?time)\b", re.I)
_SO_LATE = re.compile(r"^([+-]?)\s?(\d{1,3}(?:\.\d+)?)\s?(?:m|mins?|minutes?)?\s?(late|early|behind|ahead|delay(?:ed)?)?$", re.I)
_ON_TIME = re.compile(r"(right |bang )?on ?time|no delay|rt|punctual", re.I)


def _told_as_late(answers: list[str]) -> bool:
    """On time and 5 min late under Arrived, or any other heading."""
    return any(_ON_TIME.fullmatch(a) for a in answers) and any((m := _SO_LATE.match(a)) and m[3] for a in answers)


def _so_late(answers: list[str], label: str):
    """On time, 12 late, +5 and 3 early, of a train: minutes, below 0 for early.
    Under Days late, days."""
    found = {a: (-1 if m[1] == "-" or (m[3] or "").lower() in ("early", "ahead") else 1) * float(m[2]) for a in answers if (m := _SO_LATE.match(a))}
    at_nought = [a for a in answers if _ON_TIME.fullmatch(a)]
    if len(found) < FEWEST or not (at_nought or any(a[-1] in "yYeEdD" for a in found)):
        return None
    return found | dict.fromkeys(at_nought, 0.0), _asked_in(label) or ("minutes" if _LATE.search(label) else "minutes late")


# How an estate agent or an auctioneer has it: OIEO £250,000, Guide price £180,000
_ASKED = re.compile(r"^(?:o\.?i\.?[er]\.?o\.?|offers?(?: (?:in|over|around|above|from))?(?: (?:the )?(?:excess|region))?(?: of)?|in (?:the )?(?:excess|region) of|guide(?: price)?|fixed(?: price)?|asking(?: price)?|start(?:ing)? (?:price|bid)|starting (?:at|from)|reduced to|now|from)\s*:?\s*(?=[£$€]\s?\d)", re.I)


def _asking(answers: list[str]):
    """£250,000, once OIEO is off the front of it."""
    found = {a: m for a in answers if (m := _MONEY.match(a)) and m[2]}
    return ({a: _number(m[3]) * _TIMES.get((m[4] or "").lower(), 1) for a, m in found.items()}, "") if found and len({m[2] for m in found.values()}) == 1 and not any(m[1] or m[5] for m in found.values()) else None


_ON_THE_PHONE = re.compile(r"\b(aht|asa|acw|(handl(e|ing)|talk|hold|wrap|wrap[- ]?up|queue|answer(ing)?|response) times?|call (length|duration)s?|time (on hold|to answer|in queue)|speed (of|to) answer)\b|^\W*response\W*$", re.I)


def _on_the_phone(answers: list[str]):
    """05:32 under AHT, a call centre's average handling time: minutes and
    seconds, and no time of day."""
    found = {a: int(m[1]) + int(m[2]) / 60 for a in answers if (m := _MINUTES.match(a))}
    return (found, "minutes") if found and max(found.values()) <= 60 else None

_TO_BE_WORKED = re.compile(r"\b(estimates?|estimated|effort|logged|spent|work ?log)\b", re.I)


def _days_of_work(answers: list[str]):
    """2d 4h and 1w as a list of tasks has them: a day is eight hours of
    work and a week five days. None where 1d 14h or 20h says that it is not."""
    held = {}
    for a in answers:
        parts = [(_number(m[1]), _part(m[2])) for m in _SPAN.finditer(a)]
        if parts and "".join(m[0] for m in _SPAN.finditer(a)) == a and {u for _, u in parts} <= {"minute", "hour", "day", "week"}:
            held[a] = dict((u, n) for n, u in parts)
    used = {u for x in held.values() for u in x}
    if not used & {"day", "week"} or not used & {"minute", "hour"} or any(x.get("hour", 0) >= 8 or x.get("day", 0) >= 5 and "week" in x for x in held.values()):
        return None
    return {a: round(sum(n * {"minute": 1 / 60, "hour": 1, "day": 8, "week": 40}[u] for u, n in x.items()), 4) for a, x in held.items()}, "working hours"


_ODDS = re.compile(r"(?<![a-z])(odds|sp|starting price)(?![a-z])(?!\W*ratio)", re.I)
_FRACTION_ODDS = re.compile(r"^(\d{1,4})\s?[/-]\s?(\d{1,3})\s?(?:[cj]?f(?:av)?)?$", re.I)
_EVENS = re.compile(r"(?:evens?|evs|1/1)\s?(?:[cj]?f(?:av)?)?", re.I)


def _odds(answers: list[str]):
    """5/2 and Evens, as a bookmaker has them: what is won for every 1 staked."""
    found = {a: int(m[1]) / int(m[2]) for a in answers if (m := _FRACTION_ODDS.match(a)) and int(m[2])}
    return (found | {a: 1.0 for a in answers if _EVENS.fullmatch(a)}, "to 1") if len(found) >= 2 else None


_HELD_IN_LITRES = re.compile(r"(?<![a-z])(volumes?|vol|capacity|fuel|petrol|diesel|milk|water|tank|batch size|litres?)(?![a-z])", re.I)
_RACED = re.compile(r"^(?:(\d)\s?m(?:iles?)?)?\s*(?:(\d{1,2}(?:\.\d+)?)\s?f(?:ur(?:longs?)?)?)?\s*(?:(\d{1,3})\s?y(?:ds?|ards?)?)?$", re.I)
_MARGIN = re.compile(r"(?<![a-z])(btn|beaten|won by|winning (?:margin|distance)|margin|lengths?)(?![a-z])", re.I)
_SHORT_OF_ONE = {"nse": 0.05, "nose": 0.05, "shd": 0.1, "sh hd": 0.1, "short head": 0.1, "hd": 0.2, "head": 0.2, "snk": 0.25, "short neck": 0.25, "nk": 0.3, "neck": 0.3, "dht": 0.0, "dead heat": 0.0}


def _furlongs(answers: list[str]):
    """2m 3½f, 1m7f and 6f are how far a horse race is, and 3m beside them is three miles."""
    found = {a: 8 * float(m[1] or 0) + float(m[2] or 0) + float(m[3] or 0) / 220 for a in answers if a and (m := _RACED.match(a))}
    return ({a: round(n, 2) for a, n in found.items()}, "furlongs") if sum("f" in a.lower() for a in found) >= 2 else None


def _lengths(answers: list[str]):
    """A neck, a short head and 3½: how far one horse was behind another."""
    said = {a: _SHORT_OF_ONE[a.lower()] for a in answers if a.lower() in _SHORT_OF_ONE}
    rest = {a: float(m[1]) for a in answers if (m := re.match(r"^(\d{1,3}(?:\.\d+)?)\s?(?:l|lengths?)?$", a, re.I))}
    return (said | rest, "lengths") if len(said) >= 2 and rest else None


_A_SIZE = re.compile(r"(?<![a-z])sizes?(?![a-z])", re.I)
_SIZED = re.compile(r"^(?:(uk|us|eu|eur|euro|aus?)\.?\s?)?(\d{1,2}(?:\.5)?)(½?)$", re.I)


def _in_sizes(answers: list[str]):
    """UK 7 and UK 6.5, and 9 beside them, of a shoe or a dress. None where
    some are in the sizes of another country, as an EU 42 is a UK 8."""
    found = {a: m for a in answers if (m := _SIZED.match(a))}
    said = {m[1].lower()[:2] for m in found.values() if m[1]}
    return ({a: float(m[2]) + 0.5 * bool(m[3]) for a, m in found.items()}, f"{said.pop().upper()} size") if len(said) == 1 and all(_SIZED.match(a) for a in answers if any(c.isdigit() for c in a)) else None


_SO_MUCH_FOR = re.compile(rf"^([£$€])\s?{_N}\s+([^\d£$€]{{2,24}})$")


def _money_for(answers: list[str]):
    """£75 B&B, where every one of them is."""
    found = {a: m for a in answers if (m := _SO_MUCH_FOR.match(a))}
    return ({a: _number(m[2]) for a, m in found.items()}, "") if len(found) == len(answers) and len({m[3].lower() for m in found.values()}) == 1 else None


_PAID = re.compile(r"(?<![a-z])(?:salar(?:y|ies)|pay|paid|wages?|remuneration|earnings|compensation|package)(?![a-z])", re.I)
_PAY = re.compile(rf"^(?:(up to|from|circa|c\.?|around|about|starting (?:at|from))\s?)?[£$€]\s?{_N}\s?(k)?(?:\s?(?:-|\u2013|\u2014|to)\s?[£$€]?\s?{_N}\s?(k)?)?\s?(\+)?\s*(?:,|-)?\s*((?:1 )?\D*)$", re.I)
HOURS_IN_A_YEAR = 1950            # of a full-time week of 37.5 hours, which is what an advert means by its yearly pay
BY_THE_HOUR = re.compile(r"\b(hour|hr|ph)(ly)?\b", re.I)
_WORKED = {"a year": 1, "a month": 12, "a week": 52, "a day": 260, "an hour": HOURS_IN_A_YEAR}


def _pay(answers: list[str]):
    """£30,000 - £35,000 a year, £45k and £13.50 an hour, as job adverts have
    it: the middle of each, by the year. Bands that people chose from never
    run into one another, and are left as the groups they are."""
    found, ranges, hourly = {}, [], 0
    for a in answers:
        if not (m := _PAY.match(a)):
            continue
        rest = _OF_PAY.sub("", re.sub(r"^\((.*)\)$", r"\1", m[7].strip())).strip(" .,")
        every = next((each for each, said in _EVERY.items() if each in _WORKED and rest and re.fullmatch(rf"(?:{said})|{each.split()[1]}ly", rest, re.I)), None)
        if rest and not every:
            continue
        thousands = lambda x, k: x * (1000 if k or m[5] and x < 1000 else 1)
        low = thousands(_number(m[2]), m[3])
        high = thousands(_number(m[4]), m[5]) if m[4] else low
        every = every or ("an hour" if high < 100 else "a year" if low >= 5000 else None)
        if not every or high < low:
            return None
        hourly += every == "an hour"
        found[a] = round((low + high) / 2 * _WORKED[every], 2)
        if high > low:
            ranges.append((low * _WORKED[every], high * _WORKED[every]))
    into = sum(b[0] < c[1] and c[0] < b[1] for b, c in zip(sorted(set(ranges)), sorted(set(ranges))[1:]))
    if len(ranges) < FEWEST or into < 2:
        return None
    if hourly > len(found) / 2:                              # and by the hour, where most of them are
        return {a: round(x / HOURS_IN_A_YEAR, 2) for a, x in found.items()}, "an hour"
    return found, "a year"


def _past_the_hour(answers: list[str], label: str):
    """1hr 15 beside 20, 45 and 50: an hour and more is told so, and the rest
    are minutes."""
    bare = {a: _number(a) for a in answers if _BARE.match(a)}
    if len(bare) < 5 or _asked_in(label) or (spans := _spans([a for a in answers if a not in bare])) is None or spans[1] not in ("hours", "minutes"):
        return None
    over = {a: n * (60 if spans[1] == "hours" else 1) for a, n in spans[0].items()}
    if min(over.values()) < 60 or max(over.values()) > 600 or max(bare.values()) < 20 or max(bare.values()) > 2 * min(over.values()) or not all(n.is_integer() for n in bare.values()):
        return None
    return over | bare, "minutes"


_MADE = re.compile(r"\b(made|built|dates?|dated|period|year|century|constructed|construction|creation|created|era|age|when)\b", re.I)
_CENTURY = re.compile(r"^(?:(early|mid|late|1st half|first half|2nd half|second half)[ -]?(?:of )?(?:the )?)?(\d{1,2})(?:st|nd|rd|th)[ -]?(?:c\.?|cent\.?|century)(?: ?(?:ad|ce))?$", re.I)
_PART_OF_IT = {"early": 15, "1st half": 25, "first half": 25, "mid": 50, "late": 85, "2nd half": 75, "second half": 75}
_ABOUT_THEN = re.compile(r"^(?:c|ca|circa|about|abt|approx)?\.?\s?(1\d{3}|20\d\d)(?:\s?[-\u2013/]\s?(\d{2}|\d{4})|(s))?\s?\??$", re.I)


_AN_ERA = r"(?:b\.?c\.?(?:e\.?)?|a\.?d\.?|c\.?e\.?)"
_IN_AN_ERA = re.compile(rf"^(?:c|ca|circa|about|abt|approx)?\.?\s?({_AN_ERA})?\s?(\d{{1,4}})\s?({_AN_ERA})?(?:\s?(?:[-\u2013]|to)\s?({_AN_ERA})?\s?(\d{{1,4}})\s?({_AN_ERA})?)?\s?\??$", re.I)
_CENTURY_BC = re.compile(rf"^(early|mid|late)?[ -]?(?:the )?(\d{{1,2}})(?:st|nd|rd|th)[ -]?(?:c\.?|cent\.?|century) ?({_AN_ERA})$", re.I)

_C_AND_WHICH = re.compile(r"^(early|mid|late)?[ -]?C(\d{1,2})(?: ?AD)?$", re.I)              # Late C3


def _in_an_era(answers: list[str]):
    """c. 200 BC, AD 43-410 and 50 BC-AD 50, as a dig has them: the year, or
    the middle of the years, with those before the first counted below nought."""
    def year(n: str, era: str | None) -> float:
        return -float(n) if (era or "").lower().startswith("b") else float(n)
    found = {}
    for a in answers:
        if (m := _IN_AN_ERA.match(a)) and (len(m[2]) > 2 or any(m[i] for i in (1, 3, 4, 6))):
            ends = m[4] or m[6]
            first = year(m[2], m[1] or m[3] or ((m[6] or "") if (m[6] or "").lower().startswith("b") else None))
            last = year(m[5], ends or m[1] or m[3]) if m[5] else first
            if last < first:
                return None
            found[a] = (first + last) / 2
        elif m := _CENTURY_BC.match(a):
            middle = 100.0 * (int(m[2]) - 1) + _PART_OF_IT.get((m[1] or "").lower(), 50)
            found[a] = middle if m[3][0].lower() in "ac" else -(100.0 * int(m[2]) - _PART_OF_IT.get((m[1] or "").lower(), 50))
        elif m := _CENTURY.match(a) or _C_AND_WHICH.match(a):
            found[a] = 100.0 * (int(m[2]) - 1) + _PART_OF_IT.get((m[1] or "").lower(), 50)
    return found, "AD, with BC below 0" if any(x < 0 for x in found.values()) else "AD"


def _when_it_was_made(answers: list[str]):
    """19th C, c.1850, 1780-1800 and 1860s, as a museum or a listed building
    has it: the year, or the middle of the years it may have been."""
    found = {}
    for a in answers:
        if m := _CENTURY.match(a):
            found[a] = 100.0 * (int(m[2]) - 1) + _PART_OF_IT.get((m[1] or "").lower(), 50)
        elif m := _ABOUT_THEN.match(a):
            last = int(m[1]) + 10 if m[3] else int(m[2] if len(m[2]) == 4 else m[1][:2] + m[2]) if m[2] else int(m[1])
            if last < int(m[1]):
                return None
            found[a] = float((int(m[1]) + last) // 2)
    return (found, "") if any(_CENTURY.match(a) or re.match(r"^c", a, re.I) or a.endswith("s") for a in found) else None


_AGO = re.compile(rf"^(?:about |over |nearly )?(\d+(?:\.\d+)?|an?|{'|'.join(list(_WORDS)[:12])})\s?({_OF_TIME})\s+ago$", re.I)
_JUST_NOW = {"today": 0.0, "just now": 0.0, "this morning": 0.0, "yesterday": 1.0, "last week": 7.0, "last month": 30.44, "last year": 365.25}


def _so_long_ago(answers: list[str]):
    """Today, yesterday, 3 days ago and 2 weeks ago, as a web page tells when something was: days since."""
    found = {a: (_WORDS.get(m[1].lower()) or 1.0 if m[1][0].isalpha() else float(m[1])) * _LONG[f"{_part(m[2])}s"] / _LONG["days"] for a in answers if (m := _AGO.match(a))}
    return (found | {a: _JUST_NOW[a.lower()] for a in answers if a.lower() in _JUST_NOW}, "days ago") if found else None


_CARRIED = re.compile(r"\b(gestations?|gestational|GA|EGA|POG|weeks pregnant)\b", re.I)
_WEEKS_AND_DAYS = re.compile(r"^(\d{1,2})\s?(?:w(?:ee)?ks?|w)?(?:\s?\+?\s?([0-6])\s?(?:/7|d(?:ays?)?)?)?(?:\s?/\s?40)?$", re.I)
_BOTH_WRITTEN = re.compile(r"\+|/40|\dw|\d w", re.I)


def _weeks_carried(answers: list[str]):
    """37+6 as midwives write it, 38+2/40 and 40w1d: weeks, with the days as a part of one."""
    found = {a: int(m[1]) + int(m[2] or 0) / 7 for a in answers if (m := _WEEKS_AND_DAYS.match(a)) and (_BOTH_WRITTEN.search(a) or a.isdigit() and len(a) < 3)}
    return (found, "weeks") if any(_BOTH_WRITTEN.search(a) for a in found) and all(3 <= n <= 45 for n in found.values()) else None


_A_MINUTE = re.compile(r"\b(min(ute)?s?|goal time|time of goal|scored)\b", re.I)
_ADDED_ON = re.compile(r"^(45|90|105|120)\s?\+\s?(\d{1,2})\s?(?:['\u2019\u2032]|mins?)?$")


def _time_added(answers: list[str]):
    """90+3, of a match: three minutes into the time added on."""
    found = {a: float(m[1]) + float(m[2]) for a in answers if (m := _ADDED_ON.match(a))}
    return (found | {a: float(m[1]) for a in answers if (m := re.match(r"^(\d{1,3})\s?(?:['\u2019\u2032]|mins?)?$", a))}, "minutes") if found else None


_FULL_TIME = re.compile(r"\b(f\.?t\.?e|w\.?t\.?e|(full|whole)[- ]?time equivalents?)\b", re.I)
_ALL_OF_ONE = re.compile(r"f\.?/?t\.?|(full|whole)[- ]?time", re.I)


def _full_time(answers: list[str]):
    """FT beside 0.6, under FTE: the whole of one."""
    whole = [a for a in answers if _ALL_OF_ONE.fullmatch(a)]
    parts = {a: float(a) for a in answers if re.match(r"^[01]?(?:\.\d+)?$", a) and a}
    return (parts | dict.fromkeys(whole, 1.0), "") if whole and parts else None


_A_SHARE = re.compile(r"^(\d[\d,]*)\s*(?:/|of|out of)\s*(\d[\d,]*)\s*(?:\(|=|:|-)?\s*(\d+(?:\.\d+)?)\s?%\)?$", re.I)


def _with_its_share(plain: list[str]) -> dict[str, float] | None:
    """42/69 (61%): a percentage, with what it is of. The two numbers have to
    make it, and it is worked out from them, as the one typed was rounded."""
    if not plain or not any("%" in a for a in plain[:LOOK]):
        return None
    found = {}
    for a in plain:
        if m := _A_SHARE.match(a):
            part, whole = (float(m[i].replace(",", "")) for i in (1, 2))
            if not whole or abs(100 * part / whole - float(m[3])) > 1.01:
                return None
            found[a] = 100 * part / whole
    return found if len(found) >= FEWEST and len(found) >= 0.8 * len(plain) else None


_SQUARED = re.compile(r"^(-?[\d.,]+\s?(?:[a-z]{1,3}/)?(?:[kcm]?m|ft|in))\^?([23])$", re.I)


_AT_A_RATE = re.compile(r"^([\d,.]+(?:\s?[a-z]+)?)\s?@\s?(£?\d+(?:\.\d+)?p?(?:\s?(?:/|per|a)\s?[a-z]+)?)$", re.I)


_WEIGHED = re.compile(r"\b(weigh\w*|target|goal)\b", re.I)
_TWO_IN_THE_HEADING = tuple((re.compile(rf"(?<![a-z])({big})\W{{0,3}}(and )?({small})(?![a-z])", re.I), *said) for big, small, said in (
    ("lbs?|pounds?", "ozs?|ounces?", ("lb", "oz", 16)), ("st|stones?", "lbs?|pounds?", ("st", "lb", 14)), ("ft|feet|foot", "ins?|inch(?:es)?", ("ft", "in", 12))))


_REMARK = re.compile(r"^(.*\d.*?)\s*(?:\(([^()\d]{2,40})\)|(?<=[\d\w])\s?-?(?:approx(?:imately)?|est(?:imated?)?|or so|ish|each way|one way)\.?)$", re.I)
_AND_ON_TOP = re.compile(r"^([£$€]\s?\d[\d,.]*k?)\s?\+\s?[a-z][a-z &]+$", re.I)          # £50 + rider
_NO_REMARK = re.compile(r"\b(hundred|thousand|million|billion|dozen|each|per|of|k|bn|mn?)\b|%", re.I)            # 5 (million) is another number


_PLAIN = re.compile(rf"^([£$€]?)\s?{_N}$")


def less_the_remark(said: str) -> str:
    """252 (sold out) as 252, 45 mins each way as 45 mins, and £50 + rider as
    £50. What has no remark, or one that says how much it is, comes back as it was."""
    if m := _AND_ON_TOP.match(said):
        return m[1]
    if (m := _REMARK.match(said)) and not (m[2] and (_NO_REMARK.search(m[2]) or a_unit(m[2]) or _spelt(m[2].strip()))):
        return m[1]
    return said


def read(answers, label: str = "") -> tuple[dict[str, float], str] | None:
    """The number each answer stands for, as as_written has it, and those
    with a remark after them, where most have none."""
    answers = list(answers)
    first = as_written(answers, label)
    if len(answers) > 20 * LOOK and first is None and read(answers[:: len(answers) // (2 * LOOK)], label) is None:
        return None
    table = first[0] if first else {}
    short = {a: less for a in answers if a not in table and (less := less_the_remark(text := " ".join(str(a).split()))) != text}
    if not short or len(short) > len(answers) / 2:
        return first
    as_said = {a: short.get(a, a) for a in answers}
    again = as_written(list(dict.fromkeys(as_said.values())), label)
    if again is None and first is None:                     # 252 (sold out) beside 247 and 152
        plain = {t: m for t in as_said.values() if (m := _PLAIN.match(str(t)))}
        whole = sum(1 for a in answers if a in plain and a not in short)
        again = ({t: _number(m[2]) for t, m in plain.items()}, "") if len({m[2] for m in plain.values()}) >= FEWEST and len({m[1] for m in plain.values()}) == 1 and whole > len(short) else None
    if again is None or len(more := {a: again[0][t] for a, t in as_said.items() if t in again[0]}) <= len(table):
        return first
    return more, again[1]


_PLACE = re.compile(r"^(=|t(?=\d)|joint\s|jt\.?\s|j(?=\d))?\s?(\d{1,4})(st|nd|rd|th)?\s?(=|\(?joint\)?|\(?tied\)?)?$", re.I)


def places(answers) -> dict[str, float]:
    """1st, =2nd, 2=, T2 and 10th: where each came. Fewer than eight with
    none of them shared are left as words in order, 1st to 4th choice."""
    said = {a: m for a in answers if (m := _PLACE.match(" ".join(str(a).split())))}
    marked = [m for m in said.values() if m[3] or m[1] or m[4]]
    shared = any(m[1] or m[4] for m in said.values())
    if all((m[1] or "").lower() in ("t", "j") for m in said.values()):          # T1 to T4 are treatments, and T2 beside 1 and 4 is a tie
        return {}
    if len(said) < max(FEWEST, 0.9 * len(answers)) or not marked or not shared and (len(marked) < len(said) or len({int(m[2]) for m in marked}) < 8):
        return {}
    return {a: float(m[2]) for a, m in said.items()}


_WITH_A_COMMA = re.compile(r"([-+]?(?:\d{1,3}(?:[.\s'\u2019]\d{3})+|\d+))(?:,(\d+))?(\s?(?:[^\W\d]|[%°/€$£])[^,;]{0,12})")


def _with_points(answers: list) -> dict[str, str]:
    """170,6 kg as 170.6 kg, for each answer of a column where the comma can
    only be a decimal one: some have one or two figures after it, all of them
    a unit, and none a point that is no thousand. {} for any other."""
    if not any("," in str(a) for a in answers[:50]):
        return {}
    held = {a: m for a in answers if (m := _WITH_A_COMMA.fullmatch(" ".join(str(a).split())))}
    if len(held) < max(FEWEST, 0.9 * len(answers)) or sum(len(m[2] or "") in (1, 2) for m in held.values()) < 3:
        return {}
    return {a: re.sub(r"[.\s'\u2019]", "", m[1]) + (f".{m[2]}" if m[2] else "") + m[3] for a, m in held.items()}


# How far a race is that goes by its name.
_RACES = dict.fromkeys(("half", "half marathon", "half-marathon", "hm"), "21.1") | dict.fromkeys(("marathon", "full", "full marathon", "fm"), "42.2")
_K = re.compile(r"^\d+(?:\.\d+)?\s?(?:k|km|kms)$", re.I)


def as_written(answers, label: str = "") -> tuple[dict[str, float], str] | None:
    """The number each answer stands for, and the unit they are all in, or
    None. An answer that is not written as the rest are is left out. label:
    the variable's name and label, which may say what a bare number is in."""
    label = label.replace("_", " ")
    answers = list(answers)
    if pointed := _with_points(answers):
        got = as_written(list(dict.fromkeys(pointed.values())), label)
        return got and ({a: got[0][t] for a, t in pointed.items() if t in got[0]}, got[1])
    if len(answers) > 20 * LOOK and as_written(answers[:: len(answers) // (2 * LOOK)], label) is None:           # names and references, by the hundred thousand
        return None
    if at := places(answers):
        return at, ""
    held = {a: parts_as_decimals(" ".join(times_as_figures(_iso_time(with_signs(str(a)))).replace("\u2212", "-").split())) for a in answers}
    if any(t.startswith("+") for t in held.values()) and not re.search(r"\b(utc|gmt|(time ?)?zone|offset)\b", label, re.I):                 # +0:37 behind the winner is minutes and seconds
        held = {a: f"{int(m[1] or 0)}:{int(m[2]):02}:{m[3]}" if (m := _AFTER_THE_FIRST.match(t)) else t for a, t in held.items()}
    if any(t[-1:] in "23" for t in held.values()):                     # 1200 m2 and 27.3 kg/m2, and 40 m^3
        held = {a: _SQUARED.sub(lambda m: m[1] + "²³"[m[2] == "3"], t) for a, t in held.items()}
    hands = {a: float(m[1]) + int(m[2] or 0) / 4 for a, t in held.items() if (m := _HANDS.fullmatch(t))}
    if len(hands) >= FEWEST and len(hands) >= 0.9 * len(held):
        return hands, "hands"
    if re.search(r"\b(min(ute)?s?|(dive|bottom|run|playing|cooking)[ -]?time|duration)\b", label, re.I):                    # 88' under Mins, as a match report has it
        held = {a: re.sub(r"(?<=\d)['’′]$", " min", t) for a, t in held.items()}
    ticks = {a: m for a, t in held.items() if (m := _PRIME.fullmatch(t))}
    if ticks and (any(int(m[2]) >= 12 for m in ticks.values()) or re.search(r"\b(time|mins?|minutes?|duration|pace|splits?)\b", label, re.I) and not re.search(r"\b(height|tall|length|size|jump|distance)\b", label, re.I)):          # 20'31" is no height
        held = {a: f"{m[1]} min {int(m[2])} sec" if (m := ticks.get(a)) else t for a, t in held.items()}
    if any((m := _AND_A_PART.match(t)) and m[1] and int(m[2]) < int(m[3]) for t in held.values()) or any(p in str(a) for a in answers for p in _PARTS):          # 1 1/2 says that 3/4 is no date and no mark
        held = {a: f"{int(m[1] or 0) + int(m[2]) / int(m[3]):.4g}{m[4]}" if (m := _AND_A_PART.match(t)) and int(m[2]) < int(m[3]) else t for a, t in held.items()}
        plain = {a: float(t) for a, t in held.items() if re.fullmatch(r"\d+(?:\.\d+)?", t)}
        if len(plain) >= FEWEST and len(plain) >= 0.9 * len(held):
            return plain, ""
    held = _without_the_heading(held, label)
    if _FAR.search(label) and any(t.lower() in _RACES for t in held.values()) and sum(bool(_K.match(t)) for t in held.values()) >= 2:           # 5k, 10k and Half
        unit = next(t.lstrip("0123456789. ") for t in held.values() if _K.match(t))
        held = {a: _RACES[t.lower()] + unit if t.lower() in _RACES else t for a, t in held.items()}
    if any(_METRES.match(t) and "c" in t.lower() for t in held.values()):              # a jump of 3m 29cm
        held = {a: f"{100 * int(m[1]) + int(m[2])} cm" if (m := _METRES.match(t)) else t for a, t in held.items()}
    if _WEIGHED.search(label):                                          # a target of 13st
        held = {a: f"{t} 0 lb" if re.fullmatch(r"\d{1,2}\s?(?:st|stones?)", t, re.I) else t for a, t in held.items()}
    for heading, big, small, most in _TWO_IN_THE_HEADING:              # 9-4 under Weight (lb oz) is 9 lb 4 oz
        if heading.search(label):
            held = {a: f"{m[1]} {big} {m[2]} {small}" if (m := re.match(r"^(\d{1,3})\s?[-/\u2013]\s?(\d{1,2})$", t)) and int(m[2]) < most else t for a, t in held.items()}
    dashed = [(int(m[1]), int(m[2])) for t in held.values() if (m := re.match(r"^(\d{1,2})-(\d{1,2})$", t))]
    if _WEIGHED.search(label) and len(set(dashed)) >= 10 and len(dashed) >= 0.9 * len(held) and all(8 <= st <= 25 and lb < 14 for st, lb in dashed):          # 11-4 on a jockey. A baby may be 7-4, in pounds and ounces
        held = {a: re.sub(r"^(\d{1,2})-(\d{1,2})$", r"\1 st \2 lb", t) for a, t in held.items()}
    if _HELD_IN_LITRES.search(label):                                  # 23 L
        held = {a: re.sub(r"(?<=\d)\s?L$", " litres", t) for a, t in held.items()}
    inches = [t for t in held.values() if t[-1:] in ('"', "\u201d", "\u2033")]
    if len(inches) > len(held) / 2 and not any("'" in t or "\u2019" in t or "\u2032" in t for t in held.values()):               # a 34" waist
        held = {a: re.sub(r"(?<=\d)\s?[\"\u201d\u2033]$", " inches", t) for a, t in held.items()}
    asked = {a: _ASKED.sub("", t) for a, t in held.items()} if any(c in t for t in held.values() for c in "£$€") else held
    offers, held = asked != held, asked
    if len(rates := {m[2] for t in held.values() if (m := _AT_A_RATE.match(t))}) == 1:             # 80 @ 45p, the same for each
        held = {a: m[1] if (m := _AT_A_RATE.match(t)) else t for a, t in held.items()}
        if all(_BARE.match(t) for t in held.values()):
            return {a: _number(t) for a, t in held.items()}, ""
    plain = list(dict.fromkeys(held.values()))
    if not any(c.isdigit() or c in "★⭐🌟✓✔" for a in plain[:50] for c in a) and not all(set(a) == {"*"} for a in plain[:50]):
        return None
    if (shares := _with_its_share(plain)):              # 42/69 (68%)
        return {a: shares[t] for a, t in held.items() if t in shares}, "%"
    ways = (_worked if _IN_HOURS.search(label) and not _A_MOMENT.search(label) else _clock, _on_earth, _from_to, _spans, _out_of, _stars, _money, _two_units, _one_unit, _unlike, _places, _ten_to, _same_ending, _both_ways, _two_grades, _one_by_the_other, lambda some: _degrees(some, label), lambda some: _acuity(some, label), _with_stars)
    # What it cost to run a thing, and what a run raised, are in money: 10k is ten thousand there.
    if _FAR.search(label) and not FOR_MONEY.search(label) and not any(c in a for a in plain for c in "£$€"):
        ways = (_kilometres, *(w for w in ways if w is not _money))
    if any("£" in a for a in plain) or FOR_MONEY.search(label) or re.search(r"\b(charges?|tariffs?|bills?)\b", label, re.I) or _in_pence(plain):         # 120p may be a book's pages
        ways = (_pence, *ways)
    if any(a[-2:].upper() in ("CR", "DR") for a in plain):
        ways = (_in_credit, *ways)
    if _IN_HALF_YEARS.search(label):
        ways = (_as_a_doctor_has_it, *ways)
    if any("£" in a or "$" in a or "€" in a for a in plain):
        ways = (*ways, _money_for)
    if _PAID.search(label):
        ways = (*ways, _pay)
    if any(re.search(r"\dh", a.replace(" ", ""), re.I) for a in plain):
        ways = (*ways, lambda some: _past_the_hour(some, label))
    if _ON_THE_PHONE.search(label):
        ways = (_on_the_phone, *ways)
    if _TO_BE_WORKED.search(label):
        ways = (_days_of_work, *ways)
    if _ODDS.search(label):
        ways = (_odds, *ways)
    if _FAR.search(label):
        ways = (_furlongs, *ways)
    if _MARGIN.search(label):
        ways = (_lengths, *ways)
    if _A_SIZE.search(label):
        ways = (_in_sizes, *ways)
    if offers:
        ways = (_asking, *ways)
    if _MADE.search(label):
        ways = (_when_it_was_made, *ways)
        if sum(bool(re.search(rf"\b{_AN_ERA}(?![a-z])|\d{_AN_ERA}\b", a, re.I)) for a in plain if a[-1:] and any(c.isdigit() for c in a)) >= max(2, len(plain) / 4):
            ways = (_in_an_era, *ways)
    if any(a.endswith(" ago") for a in plain):
        ways = (_so_long_ago, *ways)
    if any(_BARE.match(a) for a in plain):
        ways = (*ways, lambda some: _in_the_headings(some, label), _flagged)
    for heading, way in ((_LATE, _so_late), (_CARRIED, _weeks_carried), (_A_MINUTE, _time_added), (_FULL_TIME, _full_time)):
        if heading.search(label) or way is _so_late and _told_as_late(plain):
            ways = ((lambda some: _so_late(some, label)) if way is _so_late else way, *ways)
    if _MILEAGE.search(label):
        ways = (lambda some: (far := _mileage(some)) and (far[0], "km") if re.search(r"\b(km|kms|kilomet\w+)\b", label, re.I) else _mileage(some), *ways)
    if _IN_MILLIONS.search(label):
        ways = (_millions, *(w for w in ways if w is not _money))
    if _DONE.search(label):
        ways = (*ways, _share_of)
    if any(a[-1:] in "xX×" for a in plain[:20]):
        ways = (*ways, _so_many_times)
    if _CENTILE.search(label):
        ways = (_centiles, *ways)
    if any(";" in a for a in plain[:20]) and all(TOLD_IN_YEARS.fullmatch(a) for a in plain if ";" in a):
        ways = (_years_and_after, *ways)
    if _HOW_OLD.search(label):
        ways = (lambda some: _spans(some, how_old=True), *ways)
    if SCHOOL_AGE.search(label):
        ways = (_years_months, *(w for w in ways if w is not _clock))
    if _PACED.search(label) or any(re.search(r":\d\d\s*(min\w*)?\s*(/|per)", a) for a in plain[:20]):
        ways = (_pace, *(w for w in ways if w is not _clock))
    if len(plain) > 2 * LOOK:               # a long column is known by a few of its answers
        some = plain[:: len(plain) // LOOK]
        if (first := _read_by(ways, some, label)) is None or len(first[1]) < len(some) / 2:
            return None
        ways = (first[0],)
    if (best := _read_by(ways, plain, label)) is None:
        return None
    _, table, unit = best
    if "0" in plain and unit and not unit.startswith("out of"):
        table = {**table, "0": 0.0}
    table = {**near(table, plain, unit), **below(table, plain, unit, label), **table}
    table = {**_bare_times(table, unit, plain), **table}
    if unit in _A_LITTLE_OF and "trace" in {t.lower() for t in plain} and (some := [x for a, x in table.items() if x > 0 and a[:1] != "<"]):          # sugars of 6.2g, <0.5g and a trace
        some += [_number(m[1]) for a in plain if (m := re.match(rf"^<\s?{_N}", a))]
        table |= {t: min(some) / 2 for t in plain if t.lower() == "trace"}
    if unit == "days":
        table |= {t: 0.0 for t in plain if t.lower() in _THAT_DAY} | {t: 1.0 for t in plain if t.lower() in ("next day", "next-day", "the next day")}
    if _WET.search(label) and (some := [x for x in table.values() if x > 0]):                  # nil is no rain, and a trace is less than the least there was
        table |= {t: 0.0 if t.lower() in _NO_RAIN else min(some) / 2 for t in plain if t.lower() in _NO_RAIN | {"trace", "tr"}}
    return {a: table[t] for a, t in held.items() if t in table}, unit


_THAT_DAY = {"same day", "same-day", "the same day", "on the day", "on the same day"}
_ABOUT = re.compile(r"^(?:about|abt\.?|approx(?:imately|\.)?|around|roughly|circa|ca\.|c(?:\.| )\s?(?=\d)|~|almost|nearly|just (?:over|under)|maybe|probably|perhaps|at least|up to|say)\s*(?=\S)", re.I)
_OR_SO = re.compile(r"\s*-?(?:ish|or so|approx(?:imately|\.)?|roughly|ca\.?|max|\?)$", re.I)
_BETWEEN = re.compile(rf"^(?:between )?{_N}\s?(?:-|\u2013|\u2014|to|or|and)\s?{_N}$", re.I)
_OR_MORE = re.compile(rf"^(?:over|more than|>=?|≥)\s?{_N}$|^{_N}\s?(?:\+|(?:or|and) (?:more|over|above|older))$", re.I)
_DECADE = re.compile(r"^(?:(early|mid|late)[- ]?)?([1-9]0)'?s$", re.I)


_AND_MORE = re.compile(r"^(\d{1,2}) ?(?:adults?)?(?: ?(?:\+|&|,|and) ?| )(\d{1,2}) ?(?:child(?:ren)?|kids?|infants?|bab(?:y|ies))?$")           # a party of 2+1, or 2 adults 1 child


# How far one is in front of the next: a poll, a race, an election
_AHEAD = re.compile(r"\b(?:lead|margin|majority|gap|ahead)$|^(?:lead|margin|majority|gap)\b", re.I)
_NOBODY_AHEAD = {"tie", "tied", "level", "even", "draw", "dead heat", "neck and neck"}
_THOUSANDS = re.compile(r"(\d+(?:\.\d+)?)(?:(\s?(?:-|\u2013|\u2014|to)\s?[£$€]?)(\d+(?:\.\d+)?))?\s?k\b", re.I)
_OF_PAY = re.compile(r"[\s,]+(?:pro[- ]?rata|per annum|p\.?a\.?|(?:a|per) year|/\s?(?:year|yr)|gross|doe|ote|negotiable|neg\.?|(?:\+|plus|and) (?:bonus|benefits|commission|tips|ote))\s*$", re.I)


def _in_full(t: str) -> str:
    """£28-32k as £28000-32000, and without what else a job advert says."""
    t = _OF_PAY.sub("", t)
    return _THOUSANDS.sub(lambda m: f"{float(m[1]) * (1 if m[3] and float(m[1]) >= float(m[3]) else 1000):.0f}" + (f"{m[2]}{float(m[3]) * 1000:.0f}" if m[3] else ""), t) if re.search(r"\dk\b", t.replace(" ", ""), re.I) else t


def roughly(answers, label: str) -> dict[str, float]:
    """What people typed in a box that asks for a number: "about 6", "10-15"
    (the middle), "2 or 3", "ten", "45 years", and "mid 30s" of an age, beside plain
    numbers. {} unless most are plain, as 10-15 beside 16-20 is a set of
    bands. 20+ among them is 20. A plain number is not in what is returned."""
    label = " ".join(label.replace("_", " ").lower().split())
    if re.search(r"\b(issues?|volumes?|vol|pages?|chapters?)$|^(weeks?|room|route|bus)( no| number)?$", label):          # issue 3-4 of a journal is one issue
        return {}
    counted = a_count(label) or a_count(label[: len(label) // 2].strip())            # the heading may be said twice, as label and name
    plain, out, ranges, over = set(), {}, set(), {}
    typed = {a: with_signs(str(a)) for a in answers}
    if any(_SIGN.match(t) for t in typed.values()):
        typed = {a: _in_full(t) for a, t in typed.items()}
    signs = {m[1] for t in typed.values() if (m := _SIGN.match(_ABOUT.sub("", t)))}
    often = _HOW_OFTEN.search(label) or any(t.strip().lower() in _TIMES_OVER for t in typed.values())
    signed = signs.pop() if len(signs) == 1 and all(_SIGN.match(_ABOUT.sub("", t)) for t in typed.values() if any(c.isdigit() for c in t)) else ""          # £25-30 beside £12, and about £15
    for a, t in typed.items():
        said = parts_as_decimals(" ".join((t.replace(signed, "") if signed else t).lower().replace("\u2212", "-").split())).rstrip(".!")
        if _BARE.match(said):
            plain.add(_number(said))
            if t != str(a):                                 # 12 quid
                out[a] = _number(said)
            continue
        if m := _OR_MORE.match(said):
            over[a] = _number(m[1] or m[2])
            continue
        said = _OR_SO.sub("", _ABOUT.sub("", re.sub(r"^c(?=\d)", "", said) if counted else said))          # c20 birds, but c168 is the name of a station
        if m := re.match(r"^(.*?\S)\s?([a-z]{3,})(?: old)?$", said):                    # units under How many units?
            if re.search(rf"\b{re.escape(m[2].rstrip('s'))}", label) or re.match(r"(years?|yrs?)$", m[2]) and _SAID["years"].search(label):
                said = m[1]
        if _BARE.match(said):
            out[a] = _number(said)
        elif said in _WORDS:
            out[a] = _WORDS[said]
        elif said in _TIMES_OVER or often and said in ("never", "not at all"):
            out[a] = _TIMES_OVER.get(said, 0.0)
        elif said in _NOBODY_AHEAD and _AHEAD.search(label):
            out[a] = 0.0
        elif counted and (m := _AND_MORE.match(said)):
            out[a] = float(int(m[1]) + int(m[2]))
        elif counted and (m := re.match(r"^(\d{1,4}) ?(?:pairs?|prs?)$", said)):              # of birds
            out[a] = 2.0 * int(m[1])
        elif m := _BETWEEN.match(said):
            low, high = _number(m[1]), _number(m[2])
            if low < high:
                out[a] = (low + high) / 2
                ranges.add(said)
        elif (m := _DECADE.match(said)) and re.search(r"\b(age[ds]?|old)\b", label):
            out[a] = float(m[2]) + {"early": 2, "late": 8}.get(m[1], 5)
    among = ranges and len(ranges) <= len(plain) / 2 and all({_number(x) for x in _BETWEEN.match(r).groups()} <= plain for r in ranges)          # 7-8 beside 7, 8 and 9
    enough = 3 if signed or among or out and not over and all(_ABOUT.match(str(a).strip().lower()) for a in out) or re.search(r"\bhow (many|much|long|often|far|old)\b|\bnumber of\b", label) or counted or often else 5
    return out | over if out and len(plain) >= enough and len(ranges) <= len(plain) / 2 else {}


_AS_A_CLOCK = re.compile(r"\s*[(\[]\s*(?:h{1,2}:)?m{1,2}(?::s{1,2})?(?:\.\w+)?\s*[)\]]", re.I)


def named(label: str, unit: str, answers=()) -> str:
    """The label with the unit it is in now, where it does not say so already.
    answers: as they were typed, for the £ that all of them that have a sign have."""
    if unit in ("minutes", "hours", "seconds"):             # Response (mm:ss) is in minutes now
        label = _AS_A_CLOCK.sub("", label).strip() or label
    signs = {m[1] for a in answers if isinstance(a, str) and (m := _SIGN.match(with_signs(a)))}
    if len(signs) == 1 and unit in ("", "£", *_EVERY) and not re.search(r"[£$€]", label):
        sign = signs.pop()
        return f"{label} ({sign}{f' {unit}' if unit in _EVERY else ''})"
    if unit in ("pounds", "inches") and (both := next((m for heading, *_ in _TWO_IN_THE_HEADING if (m := heading.search(label))), None)):          # Weight (lb oz) is in pounds now
        return f"{label[:both.start()].rstrip(' (,-')} ({unit}){label[both.end():].lstrip(')')}".strip()
    if unit.startswith("out of") and re.search(rf"(/|out of)\s*{unit.split()[-1]}\b", label, re.I):
        return label
    if unit == "pts" and re.search(r"\bpoints?\b", label, re.I):
        return label
    stem = re.sub(r"s$", "", unit.lower())
    ends = r"(?:$|[^a-z]|s\b)" if len(stem) <= 3 else ""                 # "Max depth" has an m to begin with, and does not say metres
    return label if not unit or stem and re.search(rf"(^|[^a-z]){re.escape(stem[:3] if stem in ('minute', 'second') else stem)}{ends}", label.lower()) else f"{label} ({unit})"
