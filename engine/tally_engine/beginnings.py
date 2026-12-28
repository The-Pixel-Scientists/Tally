"""What a code says in its first letters: the area of a postcode, who runs an
email address, the site of a web page, the department in HR0123. Every code
is different, so nothing can be compared by it, and its beginning is a group."""

from __future__ import annotations

import re
from collections import Counter

_POSTCODE = re.compile(r"^((?:[A-Z]{1,2})\d[A-Z\d]?)\s*(\d[A-Z]{2})?$", re.I)
_EMAIL = re.compile(r"^[^\s@]+@([^\s@]+\.[a-z]{2,})$", re.I)
_PAGE = re.compile(r"^(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?:[/?#:]\S*)?$", re.I)
_CODE = re.compile(r"^([A-Z]{1,8})[-_/. ]?\d[\dA-Z]*(?:[-_/. ][\dA-Z]+)*$", re.I)
_NUMBERED = re.compile(r"^([a-z][a-z+/ -]*?)(?:[-_. ]no\.? ?|[-_. ]?#?)0{0,2}([1-9]\d?)$", re.I)
NUMBERED = "name without its number"
_A_POSTCODE = re.compile(r"post ?code|postal", re.I)
MOST = 0.95             # of the different answers, how many have to be written that way
LOOK = 300
GROUPS = 40             # more beginnings than this are no groups


def numbered(answers) -> dict[str, str] | None:
    """Ctrl 1 to Ctrl 4 beside Treated 1 to Treated 4, as a laboratory names
    its samples: the name without the number is the group. Each has to count
    from 1, two or more of them, so HR0123 is no such name; nor are the wells
    of a plate, A1 to H12. A blank with no number is a group of its own."""
    typed = {a: " ".join(str(a).split()) for a in answers}
    if not 4 <= len(typed) <= 400:
        return None
    found = {a: m for a, said in typed.items() if (m := _NUMBERED.match(said))}
    held: dict[str, set[int]] = {}
    for m in found.values():
        held.setdefault(m[1].rstrip(" -").casefold(), set()).add(int(m[2]))
    if len(found) < 0.8 * len(typed) or not 2 <= len(held) <= 12 or any(len(n) < 2 or 1 not in n or max(n) > 1.5 * len(n) + 1 for n in held.values()) or len(held) > 2 and all(len(k) == 1 for k in held):
        return None
    first: dict[str, str] = {}
    for m in found.values():
        first.setdefault(m[1].rstrip(" -").casefold(), m[1].rstrip(" -"))
    return {a: first[found[a][1].rstrip(" -").casefold()] if a in found else said for a, said in typed.items()}


def of(answers, label: str = "") -> tuple[str, dict[str, str]] | None:
    """What the beginnings are called, and the beginning of each answer. None
    where the answers have none in common, or all have the same one."""
    if named := numbered(answers):
        return NUMBERED, named
    typed = {a: " ".join(str(a).split()) for a in answers}
    if len(typed) < 5:
        return None
    some = [*typed.values()][:LOOK]

    def by(way, part) -> dict[str, str]:
        if sum(bool(way.match(said)) for said in some) < 0.8 * len(some):              # a long column is known by a few of its answers
            return {}
        found = {a: part(m) for a, said in typed.items() if (m := way.match(said))}
        return found if len(found) >= MOST * len(typed) else {}

    if (whole := by(_POSTCODE, lambda m: m[1].upper())) and (_A_POSTCODE.search(label.replace("_", " ")) or sum(bool(_POSTCODE.match(s)[2]) for a, s in typed.items() if a in whole) >= MOST * len(whole)):
        areas = {a: re.match(r"[A-Z]+", d)[0] for a, d in whole.items()}
        # nearly all of them in Leeds: LS1 and LS2 say more than LS
        ways = [("postcode area", areas), ("postcode district", whole)]
        if max(Counter(areas.values()).values()) > 0.8 * len(areas):
            ways.reverse()
    elif found := by(_EMAIL, lambda m: m[1].lower()):
        ways = [("email provider", found)]
    elif found := by(_PAGE, lambda m: m[1].lower()):
        ways = [("website", found)]
    else:
        ways = [("first letters", by(_CODE, lambda m: m[1].upper()))]
    for what, found in ways:
        if 2 <= len(set(found.values())) <= min(GROUPS, len(typed) / 2):
            return what, found
    return None
