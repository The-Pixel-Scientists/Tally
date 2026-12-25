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
_A_POSTCODE = re.compile(r"post ?code|postal", re.I)
MOST = 0.95             # of the different answers, how many have to be written that way
LOOK = 300
GROUPS = 40             # more beginnings than this are no groups


def of(answers, label: str = "") -> tuple[str, dict[str, str]] | None:
    """What the beginnings are called, and the beginning of each answer. None
    where the answers have none in common, or all have the same one."""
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
