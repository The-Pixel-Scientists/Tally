"""Tables that are already counted up: each row stands for many people.

A results page says "Version A, 1,000 visitors, 120 buyers", and a report
prints a table of answers by region. Read a row at a time, such a table is a
handful of cases, and nothing worth having comes of testing them. Three
layouts are told apart:

- one count for each row ("A, Yes, 120"): the count is a weight, 120 of the
  same case;
- counts side by side ("North 34, South 45"): the columns are the answers to
  a question of their own;
- some out of so many ("1,000 visitors, 120 buyers"): the rest did not.

The last two are laid out afresh as the first, in a new file."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .datasets import Problem, clean_name
from .ratings import calendar, in_order

MOST_ROWS = 400             # a table somebody has counted up is short
MOST_IN_NOTE = 40           # and shorter still where its column headings do not say that they count
MOST_COLUMNS = 40
COUNT_WORDS = r"counts?|n|freq|frequency|frequencies|tally|people|persons|respondents|responses|participants|patients|customers|clients|users|voters|votes|students|pupils|employees|staff|members|households"
IS_COUNT = re.compile(rf"^\s*(?:(?:number|no\.?|num|nr|total|count)[ _]?(?:of)?[ _]?)?(?:{COUNT_WORDS})\s*(?:\(n\))?\s*$|^n[ _](?:{COUNT_WORDS}|cases)$|^(?:number|count)[ _]of[ _]\w+$", re.I)
OUT_OF = re.compile(r"^\s*(?:(?:number|no\.?|total|count)[ _]?(?:of)?[ _]?)?(?:totals?|all|n|base|visitors|visits|sessions|sent|delivered|invited|asked|sample(?:[ _]size)?|trials|tested|screened|enrolled|randomi[sz]ed|exposed|impressions|shown|views|opens|mailed|contacted|approached|eligible|(?:emails|letters|leaflets|texts)(?: (?:sent|delivered))?|(?:surveys|forms|questionnaires|invitations|invites) (?:sent|issued|sent out|given out|handed out)|"
                    r"people|persons|respondents|participants|patients|customers|users|students|pupils|households|size)\s*$", re.I)
NOT_COUNTS = re.compile(r"%|percent|per[ _]?cent|\bpct\b|average|\bmean\b|median|\bsd\b|rate|ratio|score|index|price|cost|revenue|income|salary|£|\$|€|\bage\b|year|height|weight|\bkg\b|\bcm\b|minutes|hours|days|rank|\bid\b|code|population", re.I)

_HOW_OFTEN = re.compile(r"^\s*(?:f|(?i:freq\.?|frequency|frequencies|counts?|tally|how often))\s*(?:\(f\))?\s*$")             # F is fluorine, or iron and more
_IN_TIME = re.compile(r"(^|[^a-z])(years?|dates?|months?|weeks?|days?|hours?|minutes?|time|quarters?|periods?|waves?|rounds?)([^a-z]|$)", re.I)
_SHARE = re.compile(r"%|per ?cent|\bpct\b|\bmean\b|average|\bsd\b|\bse\b|cumulative|\bprop", re.I)

A_STUDY = re.compile(r"^\s*(study|studies|trial|authors?|paper|publication)\b", re.I)        # one row for each study is what a meta-analysis takes as it is


# A row for each of these is a person, and a class's marks for each question add up to a total without being counts
_A_PERSON = re.compile(r"(^|[^a-z])(pupils?|students?|learners?|candidates?|participants?|patients?|employees?|players?|respondents?|members?|staff|surname|forename|first ?name|last ?name|full ?name)([^a-z]|$)", re.I)
_A_QUESTION = re.compile(r"^\s*(q|qu|question|part|section|paper|test|task|item|criterion|week|homework|hw)\.?\s*\d+[a-z]?\b|(/|out of)\s*\d+\s*\)?\s*$|\bmarks?\b", re.I)


_A_STEP = re.compile(r"(^|[^a-z])(steps?|funnel)([^a-z]|$)", re.I)
_A_STAGE = re.compile(r"(^|[^a-z])(stages?|phases?)([^a-z]|$)", re.I)          # of a sale, and also of a cancer, where nobody goes from the first to the last
_GOING_ON = re.compile(r"visit|view|sign|regist|lead|appl(y|i)|enquir|inquir|invit|screen|enrol|consent|random|eligib|paid|pay|purchas|order|won|hired?|offer|interview|check ?out|basket|cart|download|install|click|open|complet|submit|deliver|trial|qualif|propos", re.I)


def got_through(label: str, steps, n) -> bool:
    """Whether these are how many got to each step of something, such as
    signing up: in the file's order, no step has more than the one before."""
    n, steps, label = [float(x) for x in n], [str(x) for x in steps], label.replace("_", " ")
    named = _A_STEP.search(label) or _A_STAGE.search(label) and sum(bool(_GOING_ON.search(x)) for x in steps) >= len(steps) / 2
    return bool(named) and len(n) > 2 and all(x.is_integer() for x in n) and n[-1] >= 0 and n[0] > n[-1] and all(b <= a for a, b in zip(n, n[1:]))


def said_as(var: dict) -> str:
    return str(var.get("label") or var["name"]).strip()


def whole(s: pd.Series) -> bool:
    """Numbers that could be counts: whole, none below nought, and none missing."""
    x = pd.to_numeric(s, errors="coerce").to_numpy(dtype="float64")
    return len(x) > 0 and bool(np.isfinite(x).all() and (x >= 0).all() and (x == np.round(x)).all() and x.max() > 1)


def look(df, variables: list[dict], meta: dict) -> dict | None:
    """How a file is counted up, or None: {"kind": "rows", "side" or
    "out_of", "counts": names, "of": name or None}."""
    variables = [v for v in variables if v.get("label") != "Row number"]             # R writes one in front of any table
    if meta.get("weight") or not 2 <= len(df) <= MOST_ROWS or not 2 <= len(variables) <= MOST_COLUMNS:
        return None
    number = [v for v in variables if v["type"] == "number" and not v.get("values")]
    if often := _how_often(df, variables, number):
        return {"kind": "rows", "counts": [often], "of": None}
    beside = [v for v in variables if v not in number]
    if not number or not beside or any(v["type"] == "date" for v in beside):
        return None
    if len(number) > 1:
        counts = [v["name"] for v in number if IS_COUNT.search(said_as(v))]
        again = _shares({v["name"]: df.one(v["name"]) for v in number}, counts, [v["name"] for v in number if NOT_COUNTS.search(said_as(v)) and v["name"] not in counts])
        number = [v for v in number if v["name"] not in again]
    keys = pd.DataFrame({v["name"]: df.one(v["name"]) for v in beside})
    if keys.isna().any().any() or keys.duplicated().any():
        return None                     # two rows for the same people are cases, and so is a row with no name to it
    if len(df) <= MOST_ROWS and len(beside) <= 3 and (banded := _in_bands(number, {v["name"]: df.one(v["name"]) for v in number})):
        return banded
    if any(NOT_COUNTS.search(said_as(v)) for v in number) or any(A_STUDY.search(said_as(v)) for v in beside):
        return None
    columns = {v["name"]: df.one(v["name"]) for v in number}
    if not all(whole(s) for s in columns.values()):
        return None
    names = [v["name"] for v in number]
    if len(beside) == 1 and any(got_through(said_as(beside[0]), keys.iloc[:, 0], s) for s in columns.values()):
        return None                     # the same people are at one step after another, so its rows are not to be added up
    if len(number) == 1:
        # every row a name of its own, and long: more likely a list of places than a count of answers
        return {"kind": "rows", "counts": names, "of": None} if IS_COUNT.search(said_as(number[0])) and (len(beside) > 1 or len(df) <= MOST_IN_NOTE) else None
    if any(v["type"] == "number" and len(beside) > 1 for v in beside) and len(df) > MOST_IN_NOTE:
        return None
    if any(calendar([str(x) for x in keys[k].unique()]) for k in keys if keys[k].nunique() > 1):
        return None                     # a figure for each month or year is a series
    # Marks for each question, or for each pupil, are measured, whatever they come to.
    measured = bool(sum(bool(_A_QUESTION.search(said_as(v))) for v in number) >= len(number) / 2 or len(beside) == 1 and _A_PERSON.search(said_as(beside[0])) and len(df) > 5)
    for v in number:
        rest = [n for n in names if n != v["name"]]
        total, parts = columns[v["name"]].to_numpy(dtype="float64"), sum(columns[n].to_numpy(dtype="float64") for n in rest)
        if len(rest) > 1 and not measured and (parts == total).all():
            return {"kind": "side", "counts": rest, "of": None, "total": v["name"]}            # a column of totals: it says that the others are counts
        if not measured and OUT_OF.search(said_as(v)) and all((columns[n].to_numpy(dtype="float64") <= total).all() for n in rest):
            return {"kind": "out_of", "counts": rest, "of": v["name"]}
    if len(df) > MOST_IN_NOTE or measured or calendar([said_as(v) for v in number]) or any(re.fullmatch(r"\D{0,2}(19|20)\d\d\D{0,2}", said_as(v)) for v in number):
        return None                     # a figure for each month or year is a series
    words = [said_as(v) for v in number]
    answers = [str(x) for x in keys.iloc[:, 0]] if len(beside) == 1 else []
    if of_each_sex(words, list(columns.values())) or rated(words) or rated(answers) or yes_and_no(words) or yes_and_no(answers):
        return {"kind": "side", "counts": names, "of": None}
    return None


_AN_END = r"[£$€]?\s?\d[\d,.]*\s?k?"
_BAND = re.compile(rf"^(?:age[ds]?|ages? group)?\s*(?:(?:[<>≤≥]=?|under|over|up to|less than|more than|below|above)\s?({_AN_END})|({_AN_END})\s?(?:-|\u2013|to)\s?({_AN_END})|({_AN_END})\s?(?:\+|(?:and|or|&) (?:over|more|above|under|less|older|younger|up)))\s?(?:yrs?|years?(?: olds?)?|cm|mm|kg|people|employees|bed(?:room)?s?)?$", re.I)
_NOT_SAID = re.compile(r"^\s*(don'?t know|not (known|stated|said|given|answered)|unknown|missing|refused|prefer not to say|no answer|other)\b|^\s*(all|total|totals|all ages|everyone)\s*$", re.I)


def _in_bands(number: list[dict], columns: dict[str, pd.Series]) -> dict | None:
    """Wards down the side and 0-15, 16-24 and 25-44 along the top: how many
    of each age, in each. None where they are shares, or years such as 2019-20."""
    headed = {v["name"]: said_as(v).replace("_", " ") for v in number}
    bands = [n for n, said in headed.items() if _BAND.match(said) and not re.match(r"\D{0,2}(19|20)\d\d\b", said)]
    if len(bands) < 3 or not all(n in bands or _NOT_SAID.search(said) for n, said in headed.items()) or not all(whole(s) for s in columns.values()):
        return None
    x = {n: s.to_numpy(dtype="float64") for n, s in columns.items()}
    total = next((n for n in headed if n not in bands and (x[n] == sum(x[m] for m in headed if m != n)).all()), None)
    counts = [n for n in headed if n != total]
    if total is None and any(re.match(r"\s*(all|total|everyone)", headed[n], re.I) for n in counts) or np.abs(sum(x[n] for n in counts) - 100).max() <= 2:
        return None
    return {"kind": "side", "counts": counts, "of": None, **({"total": total} if total else {})}


def _how_often(df, variables: list[dict], number: list[dict]) -> str | None:
    """The variable that says how often each came up, where what came up is a
    number: Children 0, 1 and 2 beside Frequency 12, 30 and 25, and a code
    for each place somebody came from and went to."""
    times = [v for v in number if _HOW_OFTEN.search(said_as(v))]
    others = [v for v in variables if v not in times]
    if len(times) != 1 or not 1 <= len(others) <= 5 or len(df) < 3 or any(v["type"] == "date" or IS_COUNT.search(said_as(v)) or _IN_TIME.search(said_as(v).replace("_", " ")) or _SHARE.search(said_as(v)) for v in others):
        return None
    if len(others) > 1 and re.match(r"\s*count", said_as(times[0]), re.I):           # so many beetles at each row and column of a field
        return None
    n, keys = df.one(times[0]["name"]), pd.DataFrame({v["name"]: df.one(v["name"]) for v in others})
    if not whole(n) or keys.isna().any().any() or keys.duplicated().any():
        return None
    along = lambda x: len(x) > 2 and pd.api.types.is_numeric_dtype(x) and bool((x.diff().iloc[1:] > 0).all() or (x.diff().iloc[1:] < 0).all())
    if len(others) == 1 and along(n) and not along(keys.iloc[:, 0]):
        return None                     # 250, 500 and 1000 hertz, and what was heard at each
    return times[0]["name"]


def rated(words: list[str]) -> bool:
    found = in_order(words) if len(words) > 1 else None
    return bool(found and found.rating)


def yes_and_no(words: list[str]) -> bool:
    """Yes and No, or a thing and its opposite: Infected and Not infected."""
    said = [w.strip().lower() for w in words]
    if len(said) != 2:
        return False
    a, b = sorted(said, key=len)
    return {a, b} == {"yes", "no"} or bool(re.fullmatch(rf"(?:not|no|non|never|did ?n[o']t|did not|un|without)[ -]?{re.escape(a)}", b))


_THE_SEXES = ({"male", "female"}, {"men", "women"}, {"boys", "girls"}, {"m", "f"})


def the_sexes(words: list[str]) -> bool:
    return len(words) == 2 and {re.sub(r"^((?:fe)?male)s$", r"\1", w.strip().lower()) for w in words} in _THE_SEXES


def of_each_sex(words: list[str], columns: list[pd.Series]) -> bool:
    """Males and Females down a list of ages or places: how many of each. Not
    how long they live or how tall they are, which hardly differ from one row
    to the next."""
    every = pd.concat(columns)
    return the_sexes(words) and every.max() > 120 and every.max() > 3 * every.min()


def _shares(columns: dict[str, pd.Series], counts: list[str], others: list[str]) -> set[str]:
    """Which of the others only say a count again, as a share of its total:
    Percent beside Count, and Cumulative percent beside that."""
    out = set()
    for m in counts:
        of = pd.to_numeric(columns[m], errors="coerce").to_numpy(dtype="float64")
        if not np.isfinite(of).all() or of.sum() <= 0:
            continue
        share = of / of.sum()
        for n in others:
            x = pd.to_numeric(columns[n], errors="coerce").to_numpy(dtype="float64")
            if np.isfinite(x).all() and any(np.abs(x - said * out_of).max() <= 0.0051 * out_of for out_of in (100, 1) for said in (share, share.cumsum())):
                out.add(n)
    return out


def finding(df, variables: list[dict], meta: dict) -> dict | None:
    """What the data check says of a table that is counted up, with the
    change that puts it right."""
    found = look(df, variables, meta)
    if not found:
        return None
    by = {v["name"]: said_as(v) for v in variables}
    counts, of = found["counts"], found["of"]
    first = next(v["name"] for v in variables if v["name"] not in (*counts, of, found.get("total")))
    row = str(df.one(first).iloc[0])
    x = lambda n: f"{int(df.one(n).iloc[0]):,}"
    note = "a count of people or things, not a measure of one"
    if found["kind"] == "rows":
        n = counts[0]
        return {"title": "A table that is already counted up", "names": counts, "note": note,
                "detail": f"Each row looks like many cases and not one: the first stands for {x(n)}. As it is, Tally sees {len(df):,} cases. Count each row as many times as {by[n]} says, and it can be tabled and tested like the answers it came from.",
                "fix": {"label": f"Count each row {by[n]} times", "op": "weight", "args": {"var": n, "kind": "frequency"}}}
    if of and len(counts) > 1:
        return {"title": "A table that is already counted up", "names": [of, *counts], "note": note,
                "detail": f"Each row looks like many cases and not one: “{row}” stands for {x(of)} by {by[of]}. To test one of the others out of those, choose Change, Lay out a table of counts.", "fix": None}
    if of:
        n = counts[0]
        return {"title": "A table that is already counted up", "names": [of, n], "note": note,
                "detail": f"Each row looks like many cases and not one: “{row}” has {x(n)} of {by[n]} out of {x(of)}. Laid out as those who did and those who did not, the rows can be compared and tested.",
                "fix": {"label": f"Lay it out as {by[n]}, yes or no", "op": "count_table", "args": {"counts": counts, "of": of}}}
    return {"title": "A table that is already counted up", "names": counts, "note": note,
            "detail": f"Each number looks like a count, such as {x(counts[0])} for “{row}” under “{by[counts[0]]}”. Laid out with a row for each count, it can be tabled and tested like the answers it came from.",
            "fix": {"label": "Lay out the table of counts", "op": "count_table", "args": {"counts": counts}}}


def count_table(meta, df, o):
    """Lay a table of counts out as cases can be: a new file with a row for
    each count, weighted by it. {"counts": the variables that hold them, "of":
    the variable with how many there were in all, "what": a name for what the
    headings say}. One count and no "of" is a weight, and is set as one."""
    from .transforms import _apart, _name, _need, _one, _vars, free_name, weight_cases

    info = _vars(meta)
    names = _need(meta, o.get("counts"))
    of = _one(meta, o["of"]) if o.get("of") else None
    if not names:
        raise Problem("Choose the variables that hold the counts.")
    if of:
        _apart([of], names, "the variable with how many there were in all", "one that holds a count of some of them")
    for n in [*names, *([of] if of else [])]:
        x = df[n].dropna() if info[n]["type"] == "number" else None
        if x is None or not len(x):
            raise Problem(f"{said_as(info[n])} holds no numbers, so it cannot be a count.")
        if (x < 0).any() or (x != np.round(x)).any():
            raise Problem(f"{said_as(info[n])} has values that are not whole numbers from 0 up, so it cannot be a count.")
    if len(names) == 1 and not of:
        return weight_cases(meta, df, {"var": names[0], "kind": "frequency"})
    counts = df[names].astype("float64").fillna(0)
    ids = [v["name"] for v in meta["variables"] if v["name"] not in names and v["name"] != of]
    if not of and len(names) > 1:          # a column that adds the others up says nothing that they do not
        ids = [n for n in ids if info[n]["type"] != "number" or not (df[n].astype("float64") == counts.sum(axis=1)).all()]
    if of:
        rest = df[of].astype("float64") - counts.sum(axis=1)
        if (rest < 0).any() or rest.isna().any():
            row = int(np.flatnonzero((rest < 0) | rest.isna())[0]) + 1
            raise Problem(f"In row {row}, {said_as(info[of])} is less than {'the count beside it' if len(names) == 1 else 'the counts beside it come to'}. It has to be how many there were in all.")
        counts["__rest__"] = rest
    if of and len(names) == 1:
        heading, labels, codes = said_as(info[names[0]]), {"1": "Yes", "0": "No"}, [1.0, 0.0]
        what = _name(o.get("what") or names[0], set(ids))
    else:
        heading, labels = "Answer", {str(i + 1): said_as(info[n]) for i, n in enumerate(names)}
        codes = [float(i + 1) for i in range(len(names))]
        if of:
            labels[str(len(names) + 1)] = "None of these"
            codes.append(float(len(names) + 1))
        kind = "Sex" if len(names) == 2 and not of and the_sexes(list(labels.values())) else "Answer"
        what = _name(o.get("what") or free_name(kind.lower(), ids), set(ids))
        heading = clean_name(o.get("what") or kind, 200)
    count = free_name("count", [*ids, what])
    keep = [df[ids].assign(**{what: code, count: counts[c].to_numpy()}) for code, c in zip(codes, counts.columns)]
    long = pd.concat(keep).sort_index(kind="mergesort")
    long = long[long[count] > 0].reset_index(drop=True)
    if not len(long):
        raise Problem("Every count is 0, so there is nothing to lay out.")
    known = {i: info[i] for i in ids}
    known[what] = {"label": heading, "values": labels, "measure": "ordinal" if len(names) > 1 and rated([said_as(info[n]) for n in names]) else "nominal"}
    known[count] = {"label": "How many", "measure": "scale", "decimals": 0}
    total = int(long[count].sum())
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (counts)"), "df": long, "known": known, "weight": count},
            "say": f"A new file with a row for each count was made. Each row stands for as many cases as its {count}, {total:,} in all."}
