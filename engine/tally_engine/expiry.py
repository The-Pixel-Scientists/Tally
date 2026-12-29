"""What runs out: a first aid certificate, a DBS check, a boiler's service.

A training matrix has a row for each of the staff and a date under each
course, the day it runs out. Nobody wants the average of those dates or how
many fall in each year. The question is who is in date today."""

from __future__ import annotations

import re

RUNS_OUT = re.compile(r"\b(expir(y|es|ed|ation|ing)( (date|on|day))?|valid (to|till|until|thru|through)|good until|renewals?( (date|due|by))?|renew by|use by( date)?|best before( date)?"
                      r"|((next )?(service|inspection|test|retest|review|training|refresher|check|mot|calibration|audit|appraisal|supervision|vaccination|booster|assessment)) (due|expires)( (date|on|by))?)\b", re.I)


def said_of(v: dict) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(v.get("label") or v["name"])).replace("_", " ").strip()


def runs_out(v: dict) -> bool:
    return v["type"] == "date" and bool(RUNS_OUT.search(said_of(v)))


# A contract, a lease or a policy comes to an end, which its heading says no more of than End date
_ENDS = re.compile(r"\b(ends?|ending|finish(es)?|termination|terminates)( (date|on|day))?\s*$", re.I)
_AGREED = re.compile(r"\b(contracts?|leases?|licen[cs]es?|polic(y|ies)|warrant(y|ies)|agreements?|subscriptions?|permits?|insurances?|suppliers?)\b(?! (type|status|hours|basis))", re.I)
_OF_STAFF = re.compile(r"\b(employees?|staff|job title|salary|pay (grade|band)|line manager|fte|hire date)\b", re.I)


def comes_to_an_end(v: dict, among: list[dict]) -> bool:
    """Whether this is the day a contract or the like ends, by the rest of
    what is kept of each. When somebody left a job is another question."""
    if v["type"] != "date" or runs_out(v) or not _ENDS.search(said_of(v)):
        return False
    rest = [said_of(w) for w in among]
    return any(_AGREED.search(x) for x in rest) and not any(_OF_STAFF.search(x) for x in rest)


# The day something was last done, where it is done again every so often: a
# service, a check, a gift. A log with a row for each visit has no Last visit.
_LAST = re.compile(r"\b(last|latest|most recent)( \w+){0,2} (servic(e|ed|ing)|inspect(ion|ed)|test(ed)?|check(ed|up)?|review(ed)?|seen|visit(ed)?|contact(ed)?|train(ing|ed)|refresher|supervis(ion|ed)|apprais(al|ed)|calibrat(ion|ed)|clean(ed)?"
                   r"|maint(enance|ained)|audit(ed)?|updated?|donation|donated|gift|given|gave|order(ed)?|purchased?|log ?(in|on)|logged in|attend(ed|ance)|appointment|back ?up|vaccinat(ion|ed)|booster|mot|changed|used|active)( (date|on|day))?\s*$", re.I)
_COURSE = re.compile(r"\b(dbs|crb|first aid|safeguarding|fire (safety|warden|training)|manual handling|food (hygiene|safety)|infection control|gdpr|data protection|health (and|&) safety|prevent)\b", re.I)
_DONE = re.compile(r"(\b(date|completed|complete|done|passed|trained|training|check(ed)?|certificate|issued)( (date|on))?\s*$|^(date of|completed)\b)", re.I)
_THREE_YEARS = re.compile(r"\b(dbs|crb|first aid|food (hygiene|safety)|manual handling)\b", re.I)


def was_done(v: dict) -> bool:
    if v["type"] != "date" or runs_out(v):
        return False
    said = said_of(v)
    return bool(_LAST.search(said) or (_COURSE.search(said) and _DONE.search(said)))


def good_for(v: dict) -> int:
    """Months until it is wanted again, where people mostly go by a figure."""
    return 36 if _THREE_YEARS.search(said_of(v)) else 12


def lately_named(label: str, span: str, day: str) -> str:
    """DBS date becomes DBS in the 3 years to 29 Dec 2026."""
    left = re.sub(r"\s+(date|day|on)$|^date (of )?", "", label.strip(), flags=re.I).strip(" -:,.") or label
    return f"{left[:1].upper()}{left[1:]} in the {span} to {day}"


def soon_named(label: str, first: str, last: str) -> str:
    """MOT due becomes MOT runs out from 29 Dec 2026 to 29 Mar 2027."""
    if not RUNS_OUT.search(label) and (m := _ENDS.search(label)):
        left = label[:m.start()].strip(" -:,.")
        return f"{left} ends from {first} to {last}" if left else f"Ends from {first} to {last}"
    left = in_date_named(label, "").removesuffix("in date on ").removesuffix("In date on ").strip()
    return f"{left} runs out from {first} to {last}" if left else f"Runs out from {first} to {last}"


def in_date_named(label: str, day: str) -> str:
    """Fire safety expires becomes Fire safety in date on 29 December 2026."""
    if not RUNS_OUT.search(label) and (m := _ENDS.search(label)):
        left = label[:m.start()].strip(" -:,.")
        return f"{left} still running on {day}" if left else f"Still running on {day}"
    left = re.sub(r"\s+", " ", re.sub(r"\(\s*\)", "", RUNS_OUT.sub(" ", label))).strip(" -:,.")
    left = re.sub(r"\s*\b(date|day|on)$|^(date|day)( of)?$", "", left, flags=re.I)
    due = re.search(r"\b((?:next )?(service|inspection|test|retest|review|training|refresher|check|mot|calibration|audit|appraisal|supervision|vaccination|booster|assessment)) due\b", label, re.I)
    if due:
        left = f"{left} {'MOT' if due[2].lower() == 'mot' else due[2] if left else due[2].capitalize()}".strip()
    return f"{left} in date on {day}" if left else f"In date on {day}"
