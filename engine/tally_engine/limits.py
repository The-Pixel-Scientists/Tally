"""What each has beside what it may have: 12 in stock and a reorder level of
20, a speed and the limit on that road, bookings and the places there are.

The average of the stock less the average of the reorder levels says nothing
that anybody can act on. The question is which are past it, and how many."""

from __future__ import annotations

import re

from .expiry import said_of

# below: the least there should be, and what is at it wants seeing to. above: the most there may be.
_LEAST = re.compile(r"\b((re-?|re )order(ing)? (level|point|quantity|at)|(min|minimum|safety|par) (stock|level|holding|quantity|qty)( level)?|stock (minimum|min)|lower limit|minimum (allowed|required))\b", re.I)
_AT_IT = re.compile(r"\b(re-?|re )order(ing)?\b", re.I)                # goods are ordered on reaching the level, not only once under it
_MOST = re.compile(r"\b((upper |legal |speed |safe |weight |noise |exposure |credit |spending |discharge |consent )?limit|(max|maximum) (stock|holding|allowed|permitted|capacity|occupancy|quantity|qty)( level)?|capacity|places available)\b", re.I)
_LOWER = re.compile(r"\blower limit\b|\b(detection|quantification|reporting|confidence|control|time|age) limit\b|\blimit of (detection|quantification)\b", re.I)
_IN_STOCK = re.compile(r"\b(in stock|on hand|stock( (level|on hand|held|count|quantity|qty))?|(current|actual) (stock|level|holding|quantity|qty)|(quantity|qty)( (in stock|on hand|held))?|balance on hand)\b", re.I)
_HOW_FULL = re.compile(r"\b(booked|bookings|attendance|attendees|occupied|occupancy|enrolled|enrolment|filled|on roll|pupils|patients|residents|sold|visitors|people|guests|delegates)\b", re.I)
_READ = re.compile(r"\b(reading|result|measured|recorded|observed|actual|value|level|balance|owed|used|spent)\b", re.I)
_NO_MATTER = {"the", "of", "a", "an", "in", "on", "at", "max", "maximum", "min", "minimum", "limit", "upper", "lower", "legal", "level", "safe", "number", "no", "total", "actual", "allowed", "permitted", "recorded", "measured"}


def is_a_limit(said: str) -> str:
    """"below" for the least there should be of something, "above" for the most, "" for neither."""
    said = re.sub(r"\([^()]*\)", " ", said)
    return "below" if _LEAST.search(said) else "above" if _MOST.search(said) and not _LOWER.search(said) else ""


def of_this(said: str, limit: str) -> bool:
    """Whether a limit is the limit of this: Reorder level of In stock, Speed limit of Speed, Capacity of Booked."""
    said, limit = (re.sub(r"\([^()]*\)", " ", x) for x in (said, limit))
    if is_a_limit(said):
        return False
    words = lambda x: {w for w in re.findall(r"[a-z0-9]+", x.lower()) if w not in _NO_MATTER}
    if _LEAST.search(limit) and not re.search(r"\blimit|allowed|required\b", limit, re.I) or re.search(r"\bstock|holding\b", limit, re.I):
        return bool(_IN_STOCK.search(said))
    if re.search(r"\b(capacity|occupancy|places available)\b", limit, re.I):
        return bool(_HOW_FULL.search(said))
    named = words(limit)
    return bool(named & words(said)) if named else bool(_READ.search(said))


def limit_of(v: dict, variables: list[dict]) -> tuple[str, str] | None:
    """The one variable that is the limit of this one, and which side of it is past it."""
    if v["type"] != "number" or v.get("values"):
        return None
    found = [(w["name"], side) for w in variables if w["name"] != v["name"] and w["type"] == "number" and not w.get("values") and (side := is_a_limit(said_of(w))) and of_this(said_of(v), said_of(w))]
    return found[0] if len(found) == 1 else None


def past_it(side: str, limit: str) -> tuple[str, str]:
    """The comparison and how it is said: at or below a reorder level, below a minimum, above a limit."""
    if side == "above":
        return ">", "above"
    return ("<=", "at or below") if _AT_IT.search(limit) else ("<", "below")


# ---------------------------------------------------------------- how long a debt has been owed

_OWED = re.compile(r"\b(outstanding|ow(ed|ing)|arrears|debts?|unpaid|overdue (amount|balance)|(amount|balance) (due|overdue)|balance)\b", re.I)
_DAYS_LATE = re.compile(r"\b((days?|no\.? of days) (overdue|late|past due|in arrears|outstanding|owing|unpaid|old)|(age|overdue|arrears|debt age|invoice age) (in |\()?days\)?|overdue by|days since (due|invoice))\b", re.I)
AGES = [0, 30, 60, 90]


def is_owed(said: str) -> bool:
    return bool(_OWED.search(said)) and not _DAYS_LATE.search(said)


def is_days_late(said: str) -> bool:
    return bool(_DAYS_LATE.search(said))
