"""Control, Low light and High light, each with its own plants one under the
other: a column for each group, as graphing programs want them, and nothing
that says the plants of one row have anything to do with each other."""
from __future__ import annotations

import re

from .ratings import calendar

MOST_ROWS = 500
MOST_COLUMNS = 12
A_CONTROL = re.compile(r"(?<![a-z])(controls?|ctrl|placebo|vehicle|untreated|sham|mock|wild[ -]?type|(?-i:WT))(?![a-z])", re.I)          # and not Wt, a weight

WHAT_FOR = "If those of one row are not of the same person or thing, this is a column for each group, and Tally compares groups from one column of readings and another that says which group each is in."


def finding(read, rows: int, variables: list[dict]) -> dict | None:
    """{"sizes": how many readings each column has, "called": its heading},
    or None. read: gives the columns of a list of names. Only where there is
    nothing in the file but columns of readings much alike, and they end at
    different places or one of them is a control."""
    called = {v["name"]: str(v.get("label") or v["name"]) for v in variables}
    if not 2 <= len(variables) <= MOST_COLUMNS or not 3 <= rows <= MOST_ROWS or any(v["type"] != "number" or v.get("values") for v in variables):
        return None
    control = any(A_CONTROL.search(s) for s in called.values())
    if calendar(list(called.values())) or not control and any(re.search(r"\d|\([^()]*\)$|_|[a-z][A-Z]", s) for s in called.values()):         # Weight (kg) and time2 are measures
        return None
    stems = [re.sub(r"[ _.-]*\d+$", "", s) for s in called.values()]
    if any(A_CONTROL.search(s) and stems.count(s) > 1 for s in stems):         # WT_1, WT_2: readings taken again, for each row
        return None
    df = read(list(called)).astype("float64")
    sizes = {n: int(df[n].notna().sum()) for n in called}
    if min(sizes.values()) < 3 or any(df[n].iloc[:size].isna().any() for n, size in sizes.items()):              # a gap part of the way down is an answer that is missing
        return None
    if len(set(sizes.values())) == 1 and not control or any(set(df[n].dropna().unique()) <= {0.0, 1.0} for n in called):
        return None
    middles = [float(df[n].median()) for n in called]
    if min(middles) <= 0 < max(middles) or max(map(abs, middles)) > 5 * min(map(abs, middles)):
        return None
    return {"sizes": sizes, "called": called}


def said(found: dict) -> str:
    each = [f"{found['called'][n]} ({size})" for n, size in found["sizes"].items()]
    return f"{', '.join(each[:-1])} and {each[-1]} each hold a list of readings, one under the other."
