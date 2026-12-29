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


def in_date_named(label: str, day: str) -> str:
    """Fire safety expires becomes Fire safety in date on 29 December 2026."""
    left = re.sub(r"\s+", " ", re.sub(r"\(\s*\)", "", RUNS_OUT.sub(" ", label))).strip(" -:,.")
    left = re.sub(r"\s*\b(date|day|on)$|^(date|day)( of)?$", "", left, flags=re.I)
    due = re.search(r"\b((?:next )?(service|inspection|test|retest|review|training|refresher|check|mot|calibration|audit|appraisal|supervision|vaccination|booster|assessment)) due\b", label, re.I)
    if due:
        left = f"{left} {'MOT' if due[2].lower() == 'mot' else due[2] if left else due[2].capitalize()}".strip()
    return f"{left} in date on {day}" if left else f"In date on {day}"
