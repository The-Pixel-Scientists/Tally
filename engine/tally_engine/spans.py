"""Headings that say what was measured and when: Reading 1 Jan, Reading 1 Apr,
or Q1: Gas, Q1: Electricity, Q2: Gas. held() takes them apart, finding() says
that a file has a row for each case and a column for each time, and laid_out()
gives each time a row of its own, with a column for each measure."""
from __future__ import annotations

import re

import pandas as pd

from .datasets import Problem, clean_name, safe_var_name
from .ratings import MONTHS, calendar

LEAST = 3                       # two are a before and an after, which are compared and not drawn as a line
_MONTH = rf"(?:{'|'.join(MONTHS)})\.?"
_YEAR = r"(?:19|20)\d\d"
_COUNTED = {"Minute": "min(?:ute)?s?", "Hour": "h(?:ou)?rs?", "Day": "days?", "Week": "w(?:ee)?ks?", "Month": "mon?ths?|mths?", "Year": "y(?:ea)?rs?"}
# What the times are, and how one is written. The first that fits every heading is what they are.
_KINDS = [("year", rf"{_YEAR}(?:[/-]\d\d)?"), ("quarter", rf"(?:q|quarter )[1-4](?:[ -]?{_YEAR})?|{_YEAR}[ -]?q[1-4]"),
          ("date", rf"\d{{1,2}}(?:st|nd|rd|th)?[ -]{_MONTH}(?:[ -]{_YEAR})?|\d{{4}}-\d\d-\d\d|\d\d?/\d\d?/\d{{4}}"),
          ("month", rf"{_MONTH}(?:[ '-]{{1,2}}(?:{_YEAR}|\d\d))?|{_YEAR}-(?:0[1-9]|1[0-2])"),
          ("season", r"spring|summer|autumn|fall|winter"), ("term", r"(?:autumn|aut|fall|spring|spr|summer|sum)\.?(?: term)?(?: ?[12])?"),
          *((kind, rf"(?:{word})[ .]?\d{{1,3}}|\d{{1,3}} ?(?:{word})") for kind, word in _COUNTED.items())]              # Year in 2024 is not Year 3, so those that are counted have a capital
_SHAPES = {kind: [re.compile(x, re.I) for x in (
    rf"(?P<of>.*?[^\W\d])[\s.:,;-]*\((?P<at>{at})\)(?P<unit>)",                                              # Sales (2023)
    rf"(?P<of>.*?[^\W\d_)\]%])[\s.:,;-]*[\s.:,;-](?P<at>{at})(?P<unit>\s*[(\[][^()\[\]]*[)\]])?",             # Height wk 4 (cm)
    rf"(?P<of>.*?[)\]%])[\s.:,;-]*(?P<at>{at})(?P<unit>)",                                                   # Gas (kWh) Q1
    rf"(?P<at>{at})(?:\s*[.:,;-]\s*|\s+)(?P<of>[^\W\d].*)(?P<unit>)")]                                       # Q1: Gas (kWh)
    + ([re.compile(rf"(?P<of>.*?[^\W\d_])(?P<at>{_YEAR})(?P<unit>)", re.I)] if kind == "year" else [])      # sales2023
    for kind, at in _KINDS}


def _said(v: dict) -> str:
    from .published import said

    text = said(v)
    return " ".join(text.replace("_", " ").split()) if text == v["name"] or " " not in text else text


def _in_turn(kind: str, times: list[str]) -> dict[str, float] | None:
    """The times by when they come, or None where that cannot be told."""
    if kind in _COUNTED:
        turn = {t: float(re.search(r"\d+", t)[0]) for t in times}
    elif kind == "date" and all(re.search(r"\d{4}", t) for t in times):
        from .textfiles import dates

        read = dates(pd.Series(times, dtype=object))
        if not read or read[0].isna().any():
            return None
        turn = {t: float(d.toordinal()) for t, d in zip(times, read[0])}
    elif kind == "quarter" and not any(re.search(r"\d{4}", t) for t in times):
        turn = {t: float(t[-1]) for t in times}
    elif kind == "year" and all(len(t) == 4 for t in times):
        turn = {t: float(t) for t in times}
    elif kind == "season":                       # with no winter they are the terms of a school
        turn = {t: float(("spring", "summer", "autumn", "winter").index(t.lower().replace("fall", "autumn"))) for t in times} if len(times) == 4 else None
    else:
        turn = calendar(times)
    return turn if turn and len(set(turn.values())) == len(times) and not any(x != x for x in turn.values()) else None


def held(variables: list[dict]) -> dict | None:
    """{"kind": quarter, "times": [Q1, Q2...] in turn, "of": {Gas: {Q1: name...}}},
    where most of the numbers of a file are the same measures at each of
    several times."""
    number = [v for v in variables if v["type"] == "number"]
    if len(number) < LEAST:
        return None
    heads = {v["name"]: _said(v) for v in number}
    a_quiz = any(v["type"] == "text" and re.fullmatch(r"Q\d", _said(v).strip(), re.I) for v in variables)              # Q1, right or wrong, beside Time Q1
    for kind, shapes in _SHAPES.items():
        if kind == "quarter" and a_quiz:
            continue
        found: dict[str, dict[str, str]] = {}
        called: dict[str, str] = {}
        for v in number:
            m = next((m for x in shapes if (m := x.fullmatch(heads[v["name"]]))), None) if len(heads[v["name"]]) <= 120 else None
            if not m or kind == "quarter" and (v.get("measure") != "scale" or v.get("values")):          # Q1 to Q4 are questions as often as quarters
                continue
            of = " ".join((m["of"].strip(" .:,;-") + (m["unit"] or "")).split())
            if not m.start("at") and of[:2].islower():              # Jan-25 fuel: a heading of its own begins with a capital
                of = of[:1].upper() + of[1:]
            at = " ".join(m["at"].split())
            at = at.upper() if kind == "quarter" else at
            key = called.setdefault(of.casefold(), of)
            if kind == "quarter" and len(re.sub(r"[\W\d]", "", of)) < 3 or at in found.setdefault(key, {}):
                return None
            found[key][at] = v["name"]
        found = {of: at for of, at in found.items() if len(at) >= LEAST}
        if not found:
            continue
        if kind == "year" and any(x.fullmatch(h) for of in found for x in [re.compile(rf"{re.escape(of)}[\W_]*(?!{_YEAR}$)\d+", re.I)] for h in heads.values()):
            return None                             # q_1904 among q_90 and q_2745 is the number of a question
        times = next(iter(found.values()))
        if kind == "season" and not any(t.lower() == "winter" for t in times):
            continue
        if any(set(at) != set(times) for at in found.values()) or not (turn := _in_turn(kind, list(times))):
            return None
        if 2 * len(found) * len(times) <= len([v for v in number if v.get("measure") == "scale" or v["name"] in {n for at in found.values() for n in at.values()}]):
            return None
        inside = sorted(times, key=turn.get)
        return {"kind": kind, "times": inside, "at": turn, "of": {of: {t: at[t] for t in inside} for of, at in found.items()}}
    return None


def added_up(read, variables: list[dict], groups: list[list[str]]) -> list[str]:
    """The variables that are one of those groups added up, as Total beside
    January to December is. On a row for each month it would be the year's
    total twelve times over. read(name) gives a variable."""
    held = {n for g in groups for n in g}
    sums = [sum(read(n).fillna(0) for n in g) for g in groups]
    return [v["name"] for v in variables if v["type"] == "number" and v["name"] not in held and (x := read(v["name"])).notna().all() and len(x) > 1 and x.nunique() > 1
            and any((x - s).abs().le(0.006 * len(held) + 1e-9 * s.abs()).all() for s in sums)]


def finding(df, variables: list[dict]) -> dict | None:
    """What the data check says, as published.finding does of columns that are headed by the time alone."""
    found = held(variables)
    if not found:
        return None
    by = {v["name"]: v for v in variables}
    names = [n for at in found["of"].values() for n in at.values()]
    if len(df) > 5 and all(df.one(n).nunique() < 3 for n in names) or len({tuple(sorted((by[n].get("values") or {}).items())) for n in names}) > len(found["of"]):
        return None
    word, times, of = found["kind"].lower(), found["times"], list(found["of"])
    each = f"{of[0]} is" if len(of) == 1 else f"{', '.join(of[:-1])} and {of[-1]} are each" if len(of) <= 4 else f"{of[0]}, {of[1]} and {len(of) - 2} more are each"
    return {"title": f"A column for each {word}", "names": names, "each": {n: _said(by[n]) for n in names},
            "detail": f"{each} in {len(times)} columns, from {times[0]} to {times[-1]}. That is right for comparing one {word} with another. "
                      f"To draw {'it' if len(of) == 1 else 'them'} over time it takes a row for each {word}{'' if len(of) == 1 else ', with a column for each measure'}. This file stays as it is, and the new one opens beside it.{left_out(added_up(df.one, variables, [list(at.values()) for at in found['of'].values()]))}",
            "fix": {"label": f"Make a row for each {word}", "op": "restructure", "args": {"to": "times"}}}


def left_out(whole: list[str]) -> str:
    return f" {' and '.join(whole)} {'is' if len(whole) == 1 else 'are'} not in it, as {'it is' if len(whole) == 1 else 'they are'} those added up." if whole else ""


def laid_out(meta, df, o):
    """A new file with a row for each case at each time: everything else the file has, when it was, and each measure."""
    from .repeats import each_row_was
    from .transforms import _stacked, apply_missing, free_name, made_with

    variables = meta["variables"]
    found = held(variables)
    if not found:
        raise Problem("This file has no measures with a column for each of three times or more, such as Sales 2022, Sales 2023 and Sales 2024.")
    info = {v["name"]: v for v in variables}
    names = {n for at in found["of"].values() for n in at.values()}
    whole = added_up(lambda n: df[n], variables, [list(at.values()) for at in found["of"].values()])
    ids = [v["name"] for v in variables if v["name"] not in names and v["name"] not in whole]
    kind, times, turn = found["kind"], found["times"], found["at"]
    when = free_name(kind.capitalize(), ids)
    as_number = kind in _COUNTED or kind == "year" and all(len(t) == 4 for t in times)
    dated = kind == "date" and all(re.search(r"\d{4}", t) for t in times)
    known = {i: info[i] for i in ids}
    known[when] = ({"label": kind.capitalize(), "measure": "scale"} if as_number or dated else
                   {"label": kind.capitalize(), "measure": "ordinal", "values": {str(i + 1): t for i, t in enumerate(times)}})
    taken = {n.lower() for n in [*ids, when]}
    cols, told = {}, ""
    for of, at in found["of"].items():
        labels, marks, said = _stacked(df, info, list(at.values()))
        into = safe_var_name(of if len(re.sub(r"\W", "", of)) > 1 else "Value", taken)
        taken.add(into.lower())
        cols[into] = at, df if marks is not None else apply_missing(df, meta)
        first = info[at[times[0]]]
        known[into] = {"label": clean_name(of, 200), "measure": "scale" if not labels and any(info[n]["measure"] == "scale" for n in at.values()) else first["measure"], **({"values": labels} if labels else {}), **(marks or {})}
        told = told or said
    parts = []
    for i, t in enumerate(times):
        part = df[ids].copy()
        part[when] = pd.Timestamp.fromordinal(int(turn[t])) if dated else turn[t] if as_number else float(i + 1)
        for into, (at, source) in cols.items():
            part[into] = source[at[t]]
        if not part[list(cols)].isna().all(axis=None):                       # a time still to come has columns and no figures
            parts.append(part)
    if not parts:
        raise Problem("There is nothing in any of those columns yet.")
    long = pd.concat(parts).sort_index(kind="mergesort").reset_index(drop=True)
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (long)"), "df": long, "known": known, "each": each_row_was(df, ids)}, "say": made_with(len(long), 0, []) + told + left_out(whole)}
