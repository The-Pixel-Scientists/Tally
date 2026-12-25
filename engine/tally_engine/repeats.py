"""Files with a row for each time instead of a column for each.

A before-and-after question can be laid out two ways. The tests for the same
people at different times want one row for each person, with a column for each
time. Many files come with a row for each person at each time, and a column
that says which time it was. Picked for such a test they fit nothing, and
picked as groups they pass for different people, which they are not. The
guide says which it is (chooser.cautions) and offers the way on: laid out
again when something in the file says who is who, and compared as groups when
nothing does."""

from __future__ import annotations

import re

from . import ratings
from .quality import ID_NAME

MOST_TIMES = 12
MOST_ROWS = 2_000_000
ENOUGH = 5              # people, before the same ones coming back is more than chance
A_TIME = re.compile(r"(^|[^a-z])(year|quarter|month|week|day|date|season|age)([^a-z]|$)", re.I)          # a year with four quarters is nobody who comes back
WHO = re.compile(r"(^|[^a-z])(participant|person|patient|pupil|student|member|subject|customer|employee|respondent|case|e-?mail|email address)([^a-z]|$)", re.I)


def tells_when(files, meta: dict, v: dict) -> bool:
    """Whether a variable says which time a row is from: by its name (Wave),
    or by its answers (Before and After, January and February, Wave 1)."""
    from .chooser import groups_in, waves

    if waves(v):
        return True
    if v["type"] == "date" or not 2 <= groups_in(v) <= MOST_TIMES:
        return False
    if v["type"] == "text":
        words = [str(w) for w in files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique()]
    else:
        words = [str(w) for w in (v.get("values") or {}).values()]
    order = ratings.in_order(words) if len(words) > 1 else None
    return order is not None and not order.rating and not order.ranked


def in_use(files, meta: dict, names: list[str] | None = None):
    """The rows an analysis would use, as the change lays them out (transforms.restructure)."""
    from .expressions import names_used
    from .transforms import _in_use

    expr = (meta.get("filter") or {}).get("expr")
    also = [n for n in (*(names_used(expr) if expr else []), meta.get("weight")) if n]
    frame = files.read_frame(meta, None if names is None else list(dict.fromkeys([*names, *also])))
    return frame[_in_use(meta, frame).keep]


def who_comes_back(files, meta: dict, variables: dict[str, dict], when: str, others: list[str], named: bool) -> str | None:
    """The variable that says who each row is about, where most of them have
    a row for more than one time and none has two for the same. named: only one
    whose name says so will do; otherwise one that fits will."""
    from .chooser import groups_in

    rows, times = int(meta.get("rows") or 0), groups_in(variables[when])
    if not ENOUGH < rows <= MOST_ROWS or times < 2:
        return None

    def could(v: dict) -> bool:
        distinct = (v.get("stats") or {}).get("distinct", 0)
        return v["name"] not in (when, *others) and v["type"] != "date" and distinct >= ENOUGH and rows / times * 0.8 <= distinct <= rows / 1.5

    says_who = lambda v: bool(ID_NAME.search(v["name"]) or WHO.search(f"{v['name'].replace('_', ' ')} {v.get('label') or ''}"))
    found = [v["name"] for v in variables.values() if could(v)]
    found = [n for n in found if says_who(variables[n])] + ([] if named else [n for n in found if not says_who(variables[n]) and not A_TIME.search(n.replace("_", " "))])
    if not found:
        return None
    frame = in_use(files, meta, [when, *found[:30]])
    rows = len(frame)
    for name in found[:30]:
        pair = frame[[name, when]].dropna()
        if len(pair) >= 0.8 * rows and not pair.duplicated().any() and (pair.groupby(name, observed=True).size() > 1).mean() >= 0.5:
            return name
    return None


def laid_out(files, meta: dict, variables: dict[str, dict], who: str, when: str, others: list[str]) -> tuple[dict, dict[str, list[str]]]:
    """The change that gives each person one row with a column for each time,
    and the columns it makes of each variable. What never changes for a person,
    such as their gender, stays beside them."""
    from .transforms import spread_names, times_in_order

    frame = in_use(files, meta)
    frame = frame[frame[who].notna()]
    groups = frame.groupby(who, observed=True)
    steady = [n for n in variables if n not in (who, when, *others) and int(groups[n].nunique(dropna=False).max()) == 1]
    ids = [who, *steady]
    names = spread_names(ids, others, times_in_order(frame[when], variables[when]))
    return {"op": "restructure", "to": "wide", "id": ids, "index": when, "vars": others}, {n: [names[k] for k in names if k[0] == n] for n in others}


def caution(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict[str, list[str]]) -> dict | None:
    """What to say, for a goal of the guide, of variables picked from a file
    with a row for each time."""
    from .chooser import groups_in

    said = lambda n: variables[n].get("label") or n
    if goal == "repeated":
        measures = slots.get("measures") or []
        when = next((n for n in measures if tells_when(files, meta, variables[n])), None)
        sure = when is not None
        if not sure:            # groups and an amount: two times would both be amounts
            amounts = [n for n in measures if variables[n]["type"] == "number" and variables[n].get("measure") == "scale"]
            when = next((n for n in measures if amounts and n not in amounts and variables[n]["type"] != "date" and 2 <= groups_in(variables[n]) <= MOST_TIMES), None)
        others = [n for n in measures if n != when]
        if when is None or not others:
            return None
        who = who_comes_back(files, meta, variables, when, others, named=not sure)
        if who is None:
            return {"kind": "rows_for_times", "variable": when, "goal": "groups", "fills": {"outcome": others, "groups": [when]},
                    "text": (f"{said(when)} says which time each row is from, and nothing in this file says that the same people come back. So compare the times as groups of different people. "
                             "To follow the same people, the file needs a column that says who each row is about.") if sure else
                            f"{said(when)} is a set of groups and {said(others[0])} is a number, so they are not one thing measured twice. The groups can be compared on the number instead.",
                    "fix_label": f"Compare the groups of {said(when)}"}
        fix, made = laid_out(files, meta, variables, who, when, others)
        between = [n for n in slots.get("groups") or [] if n in fix["id"]]
        return {"kind": "rows_for_times", "variable": when, "fills": {"measures": made[others[0]], "groups": between}, "fix": fix,
                "text": f"This file has a row for each time: {said(who)} says who, and {said(when)} says when. This question needs one row for each, with a column for every time. Tally can lay it out so in a new file, and leave this one as it is.",
                "fix_label": "Make a column for each time"}
    if goal == "groups" and len(slots.get("groups") or []) == 1 and slots.get("outcome"):
        when, others = slots["groups"][0], [n for n in slots["outcome"] if n != slots["groups"][0]]
        if not others or variables[when]["type"] == "date" or not 2 <= groups_in(variables[when]) <= MOST_TIMES:
            return None
        who = who_comes_back(files, meta, variables, when, [*others, *(slots.get("allow") or [])], named=True)
        if who is None:
            return None
        fix, made = laid_out(files, meta, variables, who, when, others)
        return {"kind": "same_people", "variable": when, "goal": "repeated", "fills": {"measures": made[others[0]]}, "fix": fix,
                "text": f"By {said(who)}, the same people are in more than one group of {said(when)}. The tests here take the groups for different people, and can miss a change that comparing each with themselves would find.",
                "fix_label": "Compare each with themselves"}
    return None
