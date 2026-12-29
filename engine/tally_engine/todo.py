# SPDX-License-Identifier: Apache-2.0
"""What was due by a day and is not done: tasks at 50%, bills not paid, books
not back. A list of that kind has a due date and a status, and seldom says
which are overdue, as that changes every day."""

from __future__ import annotations

import re

from .datasets import code_key
from .expiry import said_of

DUE = re.compile(r"\b(due( (date|by|back|on|in))?|deadline|target( (date|completion))?|(complete|finish|return|pay|reply|respond|submit) by|(expected|planned|scheduled|estimated) (close|closing|completion|end|finish|return|delivery)( date)?)\b", re.I)
_STATE = re.compile(r"\b(status|state|progress|stage|done|complete[d]?|completion|paid|payment|returned|submitted|closed|resolved|finished|outcome|action taken)\b", re.I)
_SO_FAR = re.compile(r"\b(complete[d]?|completion|progress|done|finished)\b", re.I)
# In whole, as "Partly paid" and "Not started" are not finished
_FINISHED = re.compile(r"\W*(fully |all )?(complet(ed?|ion)|done|closed|finished|resolved|paid( in full)?|returned|delivered|received|cancell?ed|withdrawn|submitted|settled|achieved|implemented|written off|credited|void|won|lost|n/?a)\W*", re.I)
_A_YES = re.compile(r"\W*(y|yes|true|✓|✔|x)\W*", re.I)
_IS_DONE = re.compile(r"\W*(is )?(it )?(done|completed?|paid|returned|submitted|closed|resolved|finished)\W*", re.I)


def finished(v: dict, answers: list) -> list:
    """Which of the answers of a status mean that nothing is left to do, or []
    where the variable does not say: 100 of % complete, Paid, Closed."""
    said = said_of(v)
    if v["type"] == "number":
        labels = v.get("values") or {}
        if labels:
            over = [a for a in answers if _FINISHED.fullmatch(str(labels.get(code_key(a), "")))] if _STATE.search(said) else []
            return over if len(over) < len(answers) else []
        top = max((float(a) for a in answers), default=0)
        if not _SO_FAR.search(said) or not ("%" in said or re.search(r"\bper ?cent", said, re.I)) or min((float(a) for a in answers), default=-1) < 0:
            return []
        return [100.0] if 1 < top <= 100 else [1.0] if top == 1 and any(0 < float(a) < 1 for a in answers) else []
    if v["type"] != "text" or not _STATE.search(said) or not 2 <= len(answers) <= 15:
        return []
    over = [a for a in answers if _FINISHED.fullmatch(str(a))]
    if not over and _IS_DONE.fullmatch(said):
        over = [a for a in answers if _A_YES.fullmatch(str(a))]
    return over if len(over) < len(answers) else []
