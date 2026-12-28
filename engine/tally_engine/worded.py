"""A number and a word in one answer: 41F under Age/Sex, and SW 4 of the
wind. Each is given a variable of its own, the number to be averaged and the
word to compare groups by."""
from __future__ import annotations

import re

from .amounts import FEWEST

_AGE_AND_SEX = re.compile(r"(?<![a-z])(?:age|sex|gender|patients?|pts?|cases?|demographics?|participants?|subjects?|who)(?![a-z])", re.I)
_SEX = r"(?P<word>males?|females?|man|woman|boy|girl|men|women|[mfx])"
_YEARS = r"(?P<number>\d{1,3})(?:\s?-?(?:years?|yrs?|y/?o|y)(?:[\s-]?olds?)?\.?)?"
_APART = r"[\s,/|;:()-]*"
_AGED = re.compile(rf"^(?:{_YEARS}{_APART}{_SEX}|{_SEX.replace('word', 'first')}{_APART}(?:aged?\s)?{_YEARS.replace('number', 'last')})\)?$", re.I)
_WHICH = {**dict.fromkeys(("m", "male", "males", "man", "men", "boy"), "M"), **dict.fromkeys(("f", "female", "females", "woman", "women", "girl"), "F"), "x": "X"}
OLDEST = 115

_WIND = re.compile(r"(?<![a-z])(?:winds?|gusts?|breeze)(?![a-z])", re.I)
_POINTS = {"north": "N", "south": "S", "east": "E", "west": "W"}
_POINT = r"(?P<word>[nsew]|[ns][ew]|[ns]{2}[ew]|[ew][ns][ew]|(?:north|south|east|west)(?:[ -]?(?:north|south|east|west)){0,2}|var(?:iable)?|vrb)"
_SPEED = r"(?P<number>\d{1,3}(?:\.\d+)?)(?:\s?(?P<unit>mph|kts?|knots?|km/?h|kph|m/s|bft|beaufort))?"
_BLOWN = re.compile(rf"^(?:{_POINT}[\s,/@-]*(?:force\s?|f)?{_SPEED}|{_SPEED.replace('number', 'last').replace('unit', 'in')}[\s,/@-]*{_POINT.replace('word', 'first')})$", re.I)
_WEATHER = re.compile(r"(?<![a-z])(?:weather|conditions?|forecast)(?![a-z])", re.I)
_A_DEGREE = r"-?\d{1,2}(?:\.\d+)?)\s?(?P<unit>(?:°|º|deg(?:rees)?)\s?[cf]?|[cf](?![a-z]))"
_SKY = r"[a-z][a-z /&-]{1,30}?"
_OUTSIDE = re.compile(rf"^(?:(?P<word>{_SKY})[\s,;/@(-]+(?P<number>{_A_DEGREE}\)?|(?P<last>{_A_DEGREE.replace('unit', 'in')}[\s,;/(-]+(?P<first>{_SKY})\)?)$", re.I)          # Dry 12°C; 8C, light rain
_CALM = re.compile(r"^(?:calm|still|none|no wind|0)$", re.I)

_YES = r"yes|y|ex|former(?:ly)?|previous(?:ly)?|past|current(?:ly)?|stopped|quit|gave up|sometimes|occasional(?:ly)?|social(?:ly)?|daily|weekly|monthly|often|rarely|regular(?:ly)?"
_AND_SO_MANY = re.compile(rf"^(?P<word>(?:{_YES})(?:[ -](?:smoker|drinker|user|vaper))?)(?P<apart>[\s,;:(/=–—-]*)(?P<number>\d+(?:\.\d+)?)\s?(?P<unit>[a-z/][a-z/ ]{{0,24}})?\)?$", re.I)
_BY_ITSELF = re.compile(rf"^(?:{_YES}|no|n|non|none|never|not (?:now|any ?more|currently))(?:[ -]?(?:smoker|smoked|drinker|user|vaper))?$", re.I)
_IN_FULL = {"y": "Yes", "n": "No"}


def yes_and_how_many(answers) -> tuple[dict[str, tuple[float | None, str]], str] | None:
    """Yes (20), Ex (5) and No: what was said, and the amount beside it.
    Yes (1) and No (2) are the codes of the answers, and No 1 is a number."""
    said = {a: " ".join(str(a).split()) for a in answers}
    many = {a: m for a, x in said.items() if (m := _AND_SO_MANY.match(x)) and (m["apart"] or len(m["word"]) > 1)}
    bare = [a for a, x in said.items() if a not in many and _BY_ITSELF.match(x)]
    word = lambda x: _IN_FULL.get(x.lower(), x[0].upper() + x[1:].lower())
    out = {a: (float(m["number"]), word(m["word"])) for a, m in many.items()}
    unsaid = sum(a not in many and a not in bare and not any(c.isdigit() for c in x) for a, x in said.items())       # Not known
    units = {re.sub(r"^(?:/|per |an? )\s*", "a ", (m["unit"] or "").strip().lower()) for m in many.values()} - {""}
    if not bare or len(out) < FEWEST or len(out) + len(bare) < 0.9 * (len(said) - (unsaid if unsaid <= 2 else 0)) or len(units) > 1 or not any(len({n for n, w in out.values() if w == at}) > 1 for _, at in out.values()):
        return None
    years = all(1900 <= n <= 2100 for n, _ in out.values())
    return out | {a: (None, word(said[a])) for a in bare}, "year" if years else f"amount ({units.pop()})" if units else "amount"


def _point(said: str) -> str:
    said = said.lower()
    return "Variable" if said.startswith(("var", "vrb")) else "".join(_POINTS.get(p, p.upper()) for p in re.findall("north|south|east|west", said)) or said.upper()


def names_for(name: str, label: str, names: tuple[str, str]) -> list[tuple[str, str]]:
    """The name and the label of each of the two: Age and Sex by themselves, and Wind_speed after the wind."""
    return [("Age", "Age"), ("Sex", "Sex")] if names == ("Age", "Sex") else [(f"{name[:50]}_{what.split()[0]}", f"{label} {what}") for what in names]


def number_and_word(answers, label: str) -> tuple[dict[str, tuple[float | None, str | None]], tuple[str, str], bool] | None:
    """{answer: (the number, the word)}, what to call the two, and whether the
    word comes first. None unless the heading says what they are, as N1 is also
    a part of London and 12M a size, or the words do, as in Yes (20) and No,
    and nearly every answer is one of them."""
    label = label.replace("_", " ")
    if _AGE_AND_SEX.search(label):
        way, names = _AGED, ("Age", "Sex")
    elif _WIND.search(label):
        way, names = _BLOWN, ("speed", "direction")
    elif _WEATHER.search(label) and any(_OUTSIDE.match(" ".join(str(a).split())) for a in list(answers)[:20]):
        way, names = _OUTSIDE, ("temperature", "conditions")
    elif held := yes_and_how_many(answers):
        return held[0], (held[1], "answer"), True
    else:
        return None
    found = {a: m for a in answers if (m := way.match(" ".join(str(a).split())))}
    still = {a for a in answers if way is _BLOWN and _CALM.match(str(a).strip())}
    unsaid = {a for a in answers if a not in still and not any(c.isdigit() for c in str(a))}                    # Refused
    apart = len(unsaid) if len(unsaid) <= 2 and len(found) > FEWEST else 0
    if len(found) < FEWEST or len(found) + len(still) < 0.9 * (len(answers) - apart):
        return None
    out = {a: (float(m["number"] or m["last"]), (m["word"] or m["first"])) for a, m in found.items()}
    if way is _AGED:
        out = {a: (n, _WHICH[w.lower()]) for a, (n, w) in out.items()}
        if any(n > OLDEST for n, _ in out.values()) or not {"M", "F"} <= {w for _, w in out.values()}:              # 12M alone may be 12 months
            return None
        if 2 * sum(m["first"] is not None for m in found.values()) >= len(found) and not re.search(r"(?<![a-z])aged?(?![a-z])", label, re.I):              # M01 is the first of the boys
            return None
    elif way is _OUTSIDE:
        units = {u[-1:].upper() for m in found.values() if (u := m["unit"] or m["in"])} & {"C", "F"}
        if len(units) > 1:
            return None
        out = {a: (n, w[0].upper() + w[1:].lower()) for a, (n, w) in out.items()}
        if units:
            names = (f"temperature (°{units.pop()})", "conditions")
    else:
        units = {re.sub(r"s$", "", u.lower()) for m in found.values() if (u := m["unit"] or m["in"])}
        if len(units) > 1:                          # 12 mph and 12 knots are two speeds
            return None
        out = {a: (n, _point(w)) for a, (n, w) in out.items()} | dict.fromkeys(still, (0.0, None))
        if units:
            names = (f"speed ({units.pop()})", "direction")
    return out, names, sum(m["first"] is None for m in found.values()) * 2 < len(found) if way is _AGED else sum(m["word"] is not None for m in found.values()) * 2 >= len(found)
