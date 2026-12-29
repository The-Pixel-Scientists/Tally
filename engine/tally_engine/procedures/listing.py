# SPDX-License-Identifier: Apache-2.0
"""A list of cases: which tasks are overdue and which stock is due for
reordering, a line for each. Counts say how many; a list says which ones.

The first column has the key "case", so that a connected assistant is not
given the table (assistant.summary_of), and nothing said about it repeats
what any one case holds."""
from __future__ import annotations

import re

import pandas as pd

from .. import personal
from ..datasets import Problem, json_value, text_key
from ..results import Result, col, fmt_num, in_a_line
from . import Opt, Slot, procedure
from .compare import _decimals
from .standard import answers_and_none, the_yes_of
from .stock import day

MOST_SHOWN = 12                 # columns: more than these and a page has no room for them
FEW_ANSWERS = 12                # words that may have an order of their own; more are names, and the lines of Python never list those
MOST_CASES = 500                # lines in one list
_A_NUMBER_GIVEN = re.compile(r"\b(id|ref|reference|no\.?|number|code)$|\b(phone|telephone|mobile)\b", re.I)          # an order number, and not the number of orders


def the_yeses(ctx, name: str, values: pd.Series) -> tuple[set, str]:
    """The values that are a yes, and how the yes is written."""
    word = {x: ctx.vlabel(name, x) for x in values.dropna().unique()}
    given = answers_and_none({text_key(w) for w in word.values()})[0]
    yes = the_yes_of(given)
    if not yes and len(given) == 1 and given <= {"no", "0", "false"}:
        return set(), "Yes"
    if not yes:
        raise Problem(f"{ctx.short(name)} is not a yes or no, so it does not say which cases to list. Choose one that is, or set a filter for the file and leave this empty.")
    return {x for x, w in word.items() if text_key(w) in yes}, next(w for w in word.values() if text_key(w) in yes)


def written(ctx, name: str, values: pd.Series) -> tuple[list, str]:
    """What each case has under a variable as a reader would write it, and the column's format."""
    v = ctx.var(name)
    if v["type"] == "date":
        clock = (values.dropna() != values.dropna().dt.normalize()).any()
        return [None if pd.isna(x) else day(x) + (f"{x: %H:%M}" if clock else "") for x in values], "text"
    if v["type"] == "text" or v.get("values"):
        return [None if pd.isna(x) else str(ctx.vlabel(name, x)) for x in values], "text"
    some = [float(x) for x in values.dropna()]
    places = _decimals(some, ctx.label(name)) if some else 0
    if not places and (v.get("measure") == "nominal" or _A_NUMBER_GIVEN.search(ctx.label(name).replace("_", " ")) or all(1900 <= x <= 2100 for x in some)):
        return [None if pd.isna(x) else float(x) for x in values], "year"            # order 10482, and not 10,482
    return [None if pd.isna(x) else float(x) for x in values], f"num{places}" if places else "int"


MADE_BY = {"overdue": ("due", "status"), "past_limit": ("var", "limit")}         # the steps that say which are to be chased or ordered, and what each goes by


def how_to_list(files, meta: dict, name: str, by: list[str]) -> dict | None:
    """The list to follow a count with: what each is called, its group and
    what it was judged by, for the ones that one of these steps made a yes."""
    variables = {v["name"]: v for v in meta.get("variables", [])}
    step = next((s for s in reversed([*(meta.get("earlier") or []), *(meta.get("steps") or [])]) if s.get("op") in MADE_BY and (s.get("o") or {}).get("into") == name), None)
    of = [n for k in MADE_BY[step["op"]] if (n := step["o"].get(k)) in variables] if step and name in variables else []
    if not of or not (k := int((files.read_frame(meta, [name])[name] == 1).sum())):
        return None
    able = [v["name"] for v in variables.values() if v["type"] != "date" and not v.get("values") and v["name"] not in of and (v["type"] == "text" or v.get("measure") == "nominal")
            and (v.get("stats") or {}).get("distinct", 0) >= 0.9 * int(meta.get("rows") or 0)][:4]
    called = next((n for n in able if files.read_frame(meta, [n])[n].dropna().astype(str).str.len().median() <= 60), None)          # and no comment
    late = step["op"] == "overdue"
    return {"procedure": "case_list", "many": k, "options": {"most": min(MOST_CASES, max(50, k))},
            "slots": {"vars": list(dict.fromkeys([*([called] if called else []), *by, *of])), "only": [name], "sort": of[:1] if late else by[:1]}}


def offer(ctx, res: Result, name: str, by: list[str]) -> None:
    """A button under the count, for the list. Not where the file is split, as a list for each of its groups would follow one press."""
    if not ctx.group and (how := how_to_list(ctx.files, ctx.meta, name, by)):
        how.pop("many")
        res.then("List which ones they are", run=how)


def who_they_are(ctx, df: pd.DataFrame, names: list[str]) -> list[str]:
    """Those of the columns that say who somebody is."""
    found = []
    for n in names:
        v = ctx.var(n)
        if v["type"] == "date":
            if personal.born(personal.said(v)):
                found.append(n)
            continue
        have = df[n].dropna()
        some = [str(x) if v["type"] == "text" else f"{float(x):.0f}" for x in have.unique()[:2000]]
        if not v.get("values") and personal.kind(personal.said(v), some, len(have)):
            found.append(n)
    return found


def in_turn(ctx, name: str, values: pd.Series) -> pd.Series:
    """What to sort the cases by. A few answers in words go in the order they
    run in, High after Medium, and names by the alphabet, Room 2 before Room 10."""
    if ctx.var(name)["type"] != "text":
        return values
    if values.nunique() <= FEW_ANSWERS:
        place = {x: i for i, x in enumerate(ctx.levels(name, values))}
        if name in ctx.worded:
            return values.map(place).astype("float64")
    return values.str.lower().str.replace(r"\d+", lambda m: m[0].zfill(12), regex=True)


@procedure(
    "case_list", "describe", "List of cases", "Which ones are they?",
    slots=[Slot("vars", "What to show of each", types=("number", "text", "date"), max=MOST_SHOWN, hint="Such as a name or a reference, and the figures or dates that matter"),
           Slot("only", "Only those that say yes to", types=("number", "text"), min=0, max=1, hint="Such as Overdue, or Due for reordering. Empty for every case"),
           Slot("sort", "In the order of", types=("number", "text", "date"), min=0, max=1, hint="Empty for the order they have in the file")],
    options=[
        Opt("order", "Which comes first", "select", "up", (("up", "The lowest, the earliest, or A"), ("down", "The highest, the latest, or Z"))),
        Opt("most", "List at most", "number", 50, min=1, max=MOST_CASES, hint=f"Up to {MOST_CASES}"),
    ],
    weights="ignored",
    about="Lists the cases themselves, a line for each: which tasks are overdue, which stock is due for reordering, which bills are owed the most. Name a yes or no variable to list only the ones that say yes, or set a filter for the file. Case is the row in the file, so any of them can be found again in Data. A connected assistant is never given this list.",
)
def case_list(ctx, slots, o):
    names, only, sort = list(dict.fromkeys(slots["vars"])), (slots["only"] or [None])[0], (slots["sort"] or [None])[0]
    res = Result("List of cases")
    df = ctx.frame(list(dict.fromkeys([*names, *(n for n in (only, sort) if n)])), drop=False)
    whole, said = len(df), ""
    if only:
        yes, word = the_yeses(ctx, only, df[only])
        df, said = df[df[only].isin(yes)], f" say “{word}” to {ctx.short(only)}"
        if not len(df):
            res.sentence(f"None of the {whole:,} cases say “{word}” to {ctx.short(only)}, so there is nothing to list.")
            return res
    if sort:
        df = df.loc[in_turn(ctx, sort, df[sort]).sort_values(ascending=o["order"] == "up", kind="stable", na_position="last").index]
    n, shown = len(df), df.iloc[: int(o["most"])]
    order = f", in the order of {ctx.short(sort)}" if sort else ""
    if only:
        res.sentence(f"{n:,} of the {whole:,} cases ({fmt_num(100 * n / whole, 0)}%){said if n != 1 else said.replace(' say ', ' says ', 1)}.")
    if len(shown) < n:
        res.notice(f"The first {len(shown):,} of {n:,} are listed{order}. List at most can be set as high as {MOST_CASES}." if n > len(shown) and len(shown) < MOST_CASES
                   else f"The first {len(shown):,} of {n:,} are listed{order}, which is as many as one list holds.")
    if who := who_they_are(ctx, df, names):
        res.notice(f"This lists people one by one, with {in_a_line([ctx.short(x) for x in who])}. Before you share the Report, check that everybody who reads it may know that.", "warn")
    first = ""
    if sort and not ctx.var(sort).get("values"):
        first = {"number": (", the lowest first", ", the highest first"), "date": (", the earliest first", ", the latest first")}.get(ctx.var(sort)["type"], ("", ", from Z to A"))[o["order"] != "up"]
    cells = {f"v{i}": written(ctx, x, shown[x]) for i, x in enumerate(names)}
    empty = [ctx.short(x) for x in names if shown[x].isna().all()]
    res.table("Which ones they are" if only else "The cases",
              [col("case", "Case", "year"), *(col(f"v{i}", ctx.label(x), cells[f"v{i}"][1]) for i, x in enumerate(names))],
              [{"case": int(at) + 1, **{k: v[0][j] for k, v in cells.items()}} for j, at in enumerate(shown.index)],
              ["Case is the row in the file.", f"In the order of {ctx.label(sort)}{first}." if sort else "",
               f"No case here has anything under {in_a_line(empty)}." if empty else ""])
    res.code = script(ctx, names, only, yes if only else set(), sort, o)
    return res


def script(ctx, names: list[str], only: str | None, yes: set, sort: str | None, o: dict) -> str:
    """The same list in pandas."""
    out, up = [], "" if o["order"] == "up" else ", ascending=False"
    if only:
        out.append(f"df = df[df[{only!r}].isin({sorted((json_value(x) for x in yes), key=str)!r})]")
    if sort and ctx.var(sort)["type"] == "text" and sort not in ctx.worded:
        out.append(f"key = df[{sort!r}].str.lower().str.replace(r'\\d+', lambda m: m[0].zfill(12), regex=True)  # Room 2 before Room 10")
        out.append(f"df = df.loc[key.sort_values(kind='stable'{up}).index]")
    elif sort:
        out.append(f"df = df.sort_values({sort!r}, kind='stable'{up})")
    out.append(f"print(df[{names!r}].head({int(o['most'])}).to_string())")
    return ctx.code_intro(list(dict.fromkeys([*names, *(n for n in (only, sort) if n)]))) + "\n".join(out) + "\n"
