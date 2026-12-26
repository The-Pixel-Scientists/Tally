# SPDX-License-Identifier: Apache-2.0
"""A row for each thing measured: Patient, Test and Result, with Height,
Weight and Smoker one under another. Databases, laboratories and some survey
tools send their answers this way. Every column of such a file mixes one
thing with another, so nothing in it can be averaged or compared until each
thing has a column of its own.

It is told by its headings, which have to say that one column names things
and another holds what was found, and by nobody having the same thing twice.
A file with a row for each time (Wave, Week) is another matter (repeats.py)."""

from __future__ import annotations

import re

import pandas as pd

from .datasets import Problem, adopt_frame, apply_missing, clean_name, code_key, safe_var_name

MOST_COLUMNS = 7
MOST_THINGS = 200
LEAST_CASES = 3
_END = r"( ?(name|code|label|type|text|id))?\W*$"
_THING = re.compile(rf"^\W*(test|item|question|variable|measure|measurement|parameter|attribute|field|indicator|metric|analyte|property|characteristic|observation|component|assay|marker|biomarker|trait|statistic|key){_END}", re.I)
_FOUND = re.compile(r"^\W*((test|item|question|variable|measured?|parameter|attribute|field|indicator|metric|numeric|observed) )?(value|result|answer|response|reading|finding|measurement|score|concentration|level|amount|data)s?\W*$", re.I)
_UNIT = re.compile(r"^\W*((result|value|test|measurement) )?(unit|uom)s?( of measure(ment)?)?\W*$", re.I)
_ALSO = re.compile(r"^\W*(row number|(row|line|record|answer|result) ?(id|no|number)|notes?|comments?|remarks?)\W*$", re.I)


def _heading(v: dict) -> str:
    return str(v.get("label") or v["name"]).replace("_", " ").strip()


def _parts(variables: list[dict]) -> dict | None:
    """Which variable names the thing, which holds what was found, which its
    unit, and which say who it is about."""
    if not 3 <= len(variables) <= MOST_COLUMNS:
        return None
    out: dict = {"who": [], "left": []}
    for v in variables:
        said = _heading(v)
        role = "of" if _THING.match(said) and v["type"] == "text" else "found" if _FOUND.match(said) else "unit" if _UNIT.match(said) else "left" if _ALSO.match(said) else "who"
        if role in ("who", "left"):
            out[role].append(v["name"])
        elif role in out:
            return None                         # two of them, and nothing says which
        else:
            out[role] = v["name"]
    return out if "of" in out and "found" in out and out["who"] else None


def look(read, rows: int, variables: list[dict]) -> dict | None:
    """What makes a file one of these, or None. read: gives the named
    variables' values with what is missing left out."""
    parts = _parts(variables)
    if not parts or rows < 2 * LEAST_CASES:
        return None
    d = read([*parts["who"], parts["of"]]).dropna(subset=parts["of"])
    things = d[parts["of"]].nunique()
    cases = len(d[parts["who"]].drop_duplicates())
    if not 2 <= things <= MOST_THINGS or cases < LEAST_CASES or len(d) < 1.5 * cases or d.duplicated().any():
        return None
    return {**parts, "such": [str(x) for x in d[parts["of"]].unique()[:3]], "things": things, "cases": cases}


def finding(read, rows: int, variables: list[dict]) -> dict | None:
    info = {v["name"]: v for v in variables}
    return look(lambda names: apply_missing(read(names), {"variables": [info[n] for n in names]}), rows, variables)


def said(found: dict, label: dict[str, str]) -> str:
    """What the file is, in a sentence or two."""
    who = " and ".join(label[n] for n in found["who"])
    such = ", ".join(found["such"][:-1]) + (" and " if found["things"] == len(found["such"]) else ", ") + found["such"][-1] + ("" if found["things"] == len(found["such"]) else " and so on")
    return (f"{label[found['of']]} says what each row is about ({such}), and {label[found['found']]} holds all of them one under another, so an average of it is of nothing in particular. "
            f"With a variable for each, there are {found['cases']:,} cases, one for each {who}.")


def names_for(who: list[str], things: list) -> dict:
    """What the variable of each thing is called."""
    taken = {n.lower() for n in who}
    return {thing: safe_var_name(str(code_key(thing)), taken) for thing in things}


def laid_out(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """A case in each row and a variable for each thing, in a new file."""
    from .quality import to_numbers
    from .transforms import made_with, times_in_order

    info = {v["name"]: v for v in meta["variables"]}
    clean = apply_missing(df, meta)
    found = look(lambda names: clean[names], len(df), meta["variables"])
    if not found:
        raise Problem("This file does not have a row for each thing measured, with one variable that names it and one that holds what was found.")
    who, of, value, unit = found["who"], found["of"], found["found"], found.get("unit")
    held = clean.dropna(subset=[of])
    things = list(held[of].unique())
    if info[of].get("measure") == "ordinal":
        things = times_in_order(held[of], info[of])
    called = names_for(who, things)
    wide = held[who].drop_duplicates().reset_index(drop=True)
    known, mixed = {n: info[n] for n in who}, []
    for thing in things:
        rows = held[held[of] == thing]
        name = called[thing]
        column = rows[[*who, value]].rename(columns={value: name})
        if info[value]["type"] == "text":
            numbers = to_numbers(column[name])
            if numbers.notna().sum() == column[name].notna().sum():
                column[name] = numbers
        wide = wide.merge(column, on=who, how="left")
        said_in = [str(u) for u in rows[unit].dropna().unique()] if unit else []
        if len(said_in) > 1:
            mixed.append(str(code_key(thing)))
        known[name] = {"label": clean_name(f"{code_key(thing)}{f' ({said_in[0]})' if len(said_in) == 1 else ''}", 400)}
    made, told = adopt_frame(wide, known)
    say = made_with(len(made), int(clean[of].isna().sum()), [of], "row") + f" {len(things):,} variables were made from {value}."
    if mixed:
        say += f" {', '.join(mixed[:3])}{' and more' if len(mixed) > 3 else ''} {'has' if len(mixed) == 1 else 'have'} more than one unit in {unit}, so look at {'it' if len(mixed) == 1 else 'them'} before you compare."
    if found["left"]:
        say += f" {', '.join(found['left'])} {'was' if len(found['left']) == 1 else 'were'} left out."
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (a row each)"), "df": made, "known": {v["name"]: v for v in told}}, "say": say}
