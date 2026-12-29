# SPDX-License-Identifier: Apache-2.0
"""The same file downloaded again, later, with more people in it.

A form stays open, so its answers are downloaded more than once. By the
second time the first download has been put right: ticks made, answers
sorted, codes marked, a scale made. Starting again on the new file loses all
of that, and adding its cases to the first gives everybody twice.

So the changes made to this file are made again to the later download
(again(), from the settings each step keeps: told()), the cases both have are
found (pairs()), and what is new goes under what is here (plan()). A case
both have takes what the later download says, since people can go back to
their answers, unless it was changed here by hand. Nothing here is lost: a
case or a variable the download does not have stays as it is.
"""

from __future__ import annotations

import copy
import datetime as dt
import difflib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import opentext, textfiles
from .datasets import Problem, best_spelling, build_variables, code_key, numbers_for, text_key, tidy_frame, var_type
from .expressions import FormulaError

KEPT = 64_000               # characters of a step's settings that are kept with it
LOOKED = 400_000            # cases past which a file is not looked at for this unasked
# Changes that are not made again: they say nothing of what a case holds, or belong to cases the download does not have.
SET_ASIDE = {"sort", "same_work", "sets", "base", "split", "add_case", "delete_cases", "merge", "later", "save_from_analysis", "aggregate", "restructure", "fill_periods", "count_table"}
WHOLE = {"standardise", "rank", "since_last", "once_for_each", "split_answers"}        # what these make for one case depends on all the others
MAY_FAIL = {"tidy_text", "fill_down", "section_names", "first_row_names", "missing_codes", "clean_cases"}   # refused when there is nothing left to put right, which is no loss
AS_IT_STANDS = {"in_date", "ends_within", "on_time", "overdue"}           # these go by a day, mostly today
ROW = "row__in__the__download"
ENOUGH = 0.8                # of the cases here that a later download holds too


def told(op: str, o: dict, df: pd.DataFrame | None, res: dict) -> dict | None:
    """The settings of a change, to be kept with its step: enough to make it
    again on a later download, and none of what people answered: not what was
    typed into a cell, how each answer was sorted, or the words that were
    numbered. None when they cannot be kept, or need not be."""
    if op in SET_ASIDE:
        return None
    o = {k: v for k, v in o.items() if k != "op"} | res.get("settled", {})
    if op in AS_IT_STANDS and str(o.get("on") or "")[:10] == dt.date.today().isoformat():
        o["today"] = True               # and next month's list goes by its own day (same_work)
    if op == "cells":                   # the variables typed into, and in how many cases, or the name typed over a heading
        out, labels = res.get("df"), res.get("settled", {}).get("labels")
        if out is None and labels:
            return {"vars": {}, "renamed": {}, "labels": labels}
        if df is None or out is None:
            return None
        before, after = list(df.columns), list(out.columns)
        renamed = {a: b for a, b in zip(before, after) if a != b and b not in before} if len(before) == len(after) else {}
        typed = {c: len(df) if len(out) < len(df) else int((~_alike(out[c].iloc[:len(df)], df[c])).sum()) for c in before if c in out.columns}
        return {"vars": {c: n for c, n in typed.items() if n}, "renamed": renamed, **({"labels": labels} if labels else {})}
    if op == "sort_answers":
        return {"var": o.get("var"), "into": o.get("into")}
    try:
        return o if len(json.dumps(o)) <= KEPT else None
    except (TypeError, ValueError):
        return None


@dataclass
class Again:
    """The later download with this file's changes made to it."""
    df: pd.DataFrame
    meta: dict
    raw: set = field(default_factory=set)           # its variables that are as they were downloaded
    typed: dict = field(default_factory=dict)       # those with values typed over here, and in how many cases at most
    own: set = field(default_factory=set)           # those the cases here keep: typed into, drawn at random, counted in the order of the cases, or made from one that was
    sure: bool = True                               # every change here that touched the data was made again
    deleted: bool = False                           # cases were deleted here in a way that is not done again
    unsaid: bool = False                            # something was numbered, cut into bands or put into one spelling, and nothing here says how
    rows: np.ndarray | None = None                  # each case's place in the download
    moved: dict = field(default_factory=dict)       # variables numbered again in order, as an answer nobody had given belongs among the rest: the new number for each old one
    astray: set = field(default_factory=set)        # those that could not be, as later changes go by the numbers
    left: list = field(default_factory=list)        # what was not done again, in the words of its step

    def rename(self, names: dict[str, str]) -> None:
        for a, b in names.items():
            if a in self.moved:
                self.moved[b] = self.moved.pop(a)
            for held in (self.raw, self.own, self.astray):
                if a in held:
                    held.discard(a)
                    held.add(b)
            if a in self.typed:
                self.typed[b] = self.typed.pop(a)


BY_NUMBER = {"recode", "compute", "select", "bins", "count", "dummies", "syntax", "cells", "variable", "variables", "missing_codes"}          # changes that may name a number of the variable's


def _in_their_place(now: dict, was: dict) -> dict[float, float] | None:
    """Ratings numbered from the lowest up, with an answer nobody had given
    before: the number each has now that all are in order, for the one it
    had. 6 for the top answer of five would put every average out. None
    where they are in no order, or somebody has worded them since."""
    numbered, labels = was.get("numbered") or {}, was.get("values") or {}
    if now.get("measure") != "ordinal" or was.get("measure") != "ordinal" or not set(labels) <= set(numbered) or any(numbered[c] != label for c, label in labels.items()):
        return None
    place = {text_key(w): float(c) for c, w in {**(now.get("numbered") or {}), **(now.get("values") or {})}.items()}
    return {float(c): place[text_key(w)] for c, w in numbered.items()} if all(text_key(w) in place for w in numbered.values()) else None


def _as_first(op: str, work: dict, df: pd.DataFrame, o: dict, first: Callable, old: set | None, out: Again, by_number: Callable) -> tuple[dict, bool]:
    """autorecode, group_answers and bins, which go by all the answers there are, made as
    they were the first time: the same numbers for the same words, and the
    same bands. A word not seen then takes the next number. The variable
    says what they were (first); where it has been deleted since, they are
    worked out from the cases that were here already (old). With the
    change, whether the variable did say."""
    from .transforms import OPS

    said: dict = {}
    if op == "bins":
        cuts = said_cuts = first(str(o.get("into") or ""), "cuts")
        if not cuts and old is not None:
            cuts = OPS[op](copy.deepcopy(work), df[df[ROW].isin(old)].reset_index(drop=True), o)["known"][o["into"]]["cuts"]
        return OPS[op](work, df, {"var": o.get("var"), "into": o.get("into"), "method": "cutpoints", "cuts": cuts, "label": o.get("label")} if cuts else o), bool(said_cuts)
    res = OPS[op](work, df, o)
    codes = {n: first(n, "numbered") for n in res["known"]}
    in_order = set()
    for n, now in res["known"].items():
        if codes[n] and (change := _in_their_place(now, {k: first(n, k) for k in ("numbered", "values", "measure")})) is not None and any(a != b for a, b in change.items()):
            if by_number(n):
                out.astray.add(n)
            else:
                out.moved[n] = change
                in_order.add(n)
    if old is not None and not all(codes.values()):
        said = OPS[op](copy.deepcopy(work), df[df[ROW].isin(old)].reset_index(drop=True), o)["known"]
    _same_codes(res["df"], res["known"], {n: c or (said.get(n) or {}).get("numbered") or {} for n, c in codes.items() if n not in in_order})
    return res, all(codes.values())


def _same_codes(df: pd.DataFrame, known: dict, codes: dict) -> None:
    """Numbered words given the numbers they were given first (codes: for each variable, a number and its word)."""
    for name, was in codes.items():
        now = (known.get(name) or {}).get("values")
        if not now or name not in df.columns:
            continue
        change = numbers_for({**(known[name].get("numbered") or {}), **now}, was)          # a 5 between 0 - Not at all likely and 10 has no label of its own
        df[name] = df[name].map(change)
        missing = [int(change.get(float(m), m)) for m in known[name].get("missing") or [] if isinstance(m, (int, float))]
        values = {code_key(change[float(c)]): label for c, label in now.items()}
        known[name] = {**known[name], "values": values, "missing": missing, "numbered": {**was, **values}}


def _same_spelling(df: pd.DataFrame, work: dict, untidy: pd.DataFrame, o: dict, old: set) -> None:
    """Answers put into one spelling keep the one they were put into first.
    "The speakers" may be the commoner now, and nobody who said "The speaker"
    has said anything else since."""
    from .transforms import OPS

    here = untidy[ROW].isin(old).to_numpy()
    was = untidy[here].reset_index(drop=True)
    try:
        then = OPS["tidy_text"](copy.deepcopy(work), was, o)["df"]
    except Problem:                         # there was nothing to tidy, so each was as it is
        then = was
    for n in {v["name"] for v in work["variables"] if v["type"] == "text"} & set(df.columns) & set(then.columns):
        if n not in (o.get("vars") or []):
            continue
        pairs_of = pd.DataFrame({"now": df[n][here].to_numpy(dtype=object), "then": then[n].to_numpy(dtype=object)}).dropna().value_counts(sort=True)
        first: dict[str, str] = {}
        for now, before in pairs_of.index:
            first.setdefault(now, before)
        if any(a != b for a, b in first.items()):
            df[n] = df[n].map({a: first.get(a, a) for a in df[n].dropna().unique()}).astype(df[n].dtype)


def _spelt_as_here(df: pd.DataFrame, untidy: pd.DataFrame, mine: pd.DataFrame, o: dict, now_called) -> None:
    """Other people's answers put into the spelling chosen here, where "The
    speakers" is the commoner there and "The speaker" was here."""
    from . import same_words

    for n in o.get("vars") or []:
        name = now_called(n)
        if n not in df.columns or name not in mine.columns or var_type(df[n]) != "text" or var_type(mine[name]) != "text":
            continue
        here, there = mine[name].value_counts(sort=False).to_dict(), untidy[n].value_counts(sort=False).to_dict()
        both = {a: here.get(a, 0) + there.get(a, 0) for a in [*here, *there]}
        become = best_spelling(both)
        if o.get("slips"):
            left: dict[str, int] = {}
            for a, k in both.items():
                left[become.get(a, a)] = left.get(become.get(a, a), 0) + k
            slipped = same_words.slips(left)
            become = {a: slipped.get(b := become.get(a, a), b) for a in both}
        chosen: dict[str, str] = {}
        for a in sorted(here, key=here.get, reverse=True):
            chosen.setdefault(become.get(a, a), a)
        df[n] = untidy[n].map({a: chosen.get(b := become.get(a, a), b) for a in there}).astype(df[n].dtype)


CHANCE = re.compile(r"(?<![\w.])(uniform|normal|random|rownum|lag|rv\.\w+)\s*\(|\$casenum", re.I)      # what a case gets from chance, or from its place in the file


def _said(o) -> list[str]:
    """Every word and formula in the settings of a change."""
    if isinstance(o, str):
        return [o]
    return [s for x in ([*o, *o.values()] if isinstance(o, dict) else o if isinstance(o, (list, tuple)) else []) for s in _said(x)]


def _mentions(said: list[str], name: str) -> bool:
    return any(s == name or name.lower() in s.lower() and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", s, re.I) for s in said)


def _name_now(steps: list[dict], name: str) -> str:
    """What a variable is called after these changes."""
    for s in steps:
        o = s.get("o") or {}
        if s.get("op") == "variable" and o.get("name") == name and o.get("rename"):
            name = str(o["rename"])
        elif s.get("op") == "cells":
            name = (o.get("renamed") or {}).get(name, name)
    return name


def _sorting(files, meta: dict, o: dict) -> dict | None:
    """The answers to a question as they are sorted here now, to sort the download's by."""
    made = next((v["sorted_from"] for v in meta["variables"] if (v.get("sorted_from") or {}).get("into") == o.get("into")), None)
    if made is None:
        return None
    look = opentext.look(files, meta, {"var": made["var"], "into": made["into"]})
    return {"var": o["var"], "into": made["into"], "many": look["many"], "categories": look["categories"], "answers": {a["key"]: a["codes"] for a in look["answers"] if a["codes"]}}


LOOKED_AT = 2_000             # cases gone by to see whether two questions are one
ONE_BY_ONE = {"autorecode", "as_numbers", "as_dates", "tidy_text", "recode", "missing_codes", "codes_for_people", "split_answers", "in_date", "variables", "delete_variables"}         # changes to several variables, each by itself


def _of_those_there(o: dict, there: pd.Index) -> dict:
    """A change to several variables, for those the later download has: a
    question taken out of the form does not stop the rest from being read."""
    names = o.get("vars")
    if not isinstance(names, list) or not (left := [i for i, n in enumerate(names) if n in there]) or len(left) == len(names):
        return o
    return {k: [x[i] for i in left] if k in ("vars", "into", "labels") and isinstance(x, list) and len(x) == len(names) else x for k, x in o.items()}


HERE_ALONE = {"add_case", "delete_cases", "merge", "save_from_analysis", "restructure", "fill_periods"}          # of those set aside, what leaves the file with other cases or variables


def steps_of(meta: dict) -> list[dict]:
    """The changes made to a file, with those done as they were on another
    file one by one (same_work)."""
    return [s for step in [*(meta.get("earlier") or []), *(meta.get("steps") or [])]
            for s in ((step.get("o") or {}).get("steps") or [step] if step.get("op") == "same_work" else [step])]


def no_work(step: dict) -> bool:
    """Whether a step changed none of the variables: other cases put below,
    or the cases put in another order."""
    return step.get("op") in {"later", "sort"} or step.get("op") == "merge" and ((step.get("o") or {}).get("how") or "add_cases") == "add_cases"


def again(files, meta: dict, other: dict, old: set | None = None, look: bool = False, called: dict | None = None, skip: frozenset = frozenset(), mine: pd.DataFrame | None = None, today: bool = False) -> Again:
    """This file's changes, made one after another to the other. old: the
    places in the download of the cases that were here at first, once known.
    look: only to find those, so no case is taken out. called: what a
    question that is worded anew in the download is called here. skip: kinds
    of change to leave out, as those that could not be made are. mine: this
    file's cases, where the other's are other people: a spelling chosen here
    is the one to go by there. today: what was overdue on the day it was
    asked here is what is overdue now in the other, a list of its own."""
    from .transforms import OPS, edit_variable

    work = copy.deepcopy(other)
    df = files.read_frame(other).reset_index(drop=True)
    if called:
        labels = {v["name"]: v.get("label") or "" for v in meta["variables"]}
        df = df.rename(columns=called)
        work["variables"] = [{**v, "name": called[v["name"]], "label": labels[called[v["name"]]]} if v["name"] in called else v for v in work["variables"]]
    out = Again(df.assign(**{ROW: np.arange(len(df), dtype="float64")}), work, raw={v["name"] for v in work["variables"]})
    here = {v["name"]: v for v in meta["variables"]}
    steps = steps_of(meta)
    in_use = True                   # the filter and the weight are as they were here, for changes that go by them
    for at, step in enumerate(steps):
        op, o = step.get("op"), step.get("o")
        out.deleted = out.deleted or op == "delete_cases"
        leave = lambda: out.left.append(str(step.get("say") or op))  # noqa: B023, E731
        if op in SET_ASIDE:
            if op in HERE_ALONE and not no_work(step):
                leave()
            continue
        if op in skip:
            leave()
            continue
        if not isinstance(o, dict) or op not in OPS and op != "cells":
            out.sure = False        # made before Tally kept a step's settings
            leave()
            continue
        if op == "cells":
            names = {a: b for a, b in (o.get("renamed") or {}).items() if a in out.df.columns}
            labels = {n: x for n, x in (o.get("labels") or {}).items() if n in names.values() or n in out.df.columns}
            try:                        # as a name given in the Variables view is, with the filter, the weight, the split and the sets that go by it (#521)
                for a, b in names.items():
                    out.df = edit_variable(work, out.df, {"name": a, "rename": b})["df"]
                    out.rename({a: b})
                for n, x in labels.items():
                    edit_variable(work, out.df, {"name": n, "label": x})
            except Problem:             # there is one of that name here already
                out.sure = False
                leave()
                continue
            if typed := {names.get(n, n): k for n, k in (o.get("vars") or {}).items()}:
                k = sum(typed.values())
                out.left.append(f"{k:,} {'value' if k == 1 else 'values'} typed into {_names(list(typed))}")
            for n, cases in (o.get("vars") or {}).items():
                out.typed[names.get(n, n)] = out.typed.get(names.get(n, n), 0) + cases
                out.own.add(names.get(n, n))
            continue
        if op == "codes_for_people" and not o.get("key"):       # a project does not hold what the codes were made with, so nobody can be told by them
            out.sure = False
            leave()
            continue
        after = steps[at + 1:]
        if today and op in AS_IT_STANDS and o.get("today"):
            o = {k: v for k, v in o.items() if k != "on"}
        if op in ONE_BY_ONE:
            o = _of_those_there(o, out.df.columns)
        first = lambda name, what: (here.get(_name_now(after, name)) or {}).get(what)  # noqa: B023 (used in this turn only)
        said = _said(o)
        by_own = any(CHANCE.search(s) for s in said) or any(_mentions(said, n) for n in out.own) or op in WHOLE and any(_mentions([str(work.get("weight")), (work.get("filter") or {}).get("expr") or ""], n) for n in out.own)
        deletes = op == "select" and o.get("mode") == "delete"
        if op in WHOLE and op != "split_answers" and not in_use:
            leave()
            continue
        if deletes and by_own:          # the same cases would not go again
            out.deleted = True
            leave()
            continue
        if look and (op == "clean_cases" or deletes):
            continue
        if op == "select" and o.get("mode") == "sample":        # a sample drawn once is not drawn again
            in_use = False
            leave()
            continue
        said_how = True
        try:
            if op == "sort_answers" and (o := _sorting(files, meta, o)) is None:
                leave()
                continue
            if op == "clean_cases":         # which compares whole cases
                res = OPS[op](work, plain := out.df.drop(columns=ROW), o)
                if "df" in res:
                    kept, was = _pair(pd.Series(_marks(res["df"].reset_index(drop=True), list(plain))), pd.Series(_marks(plain, list(plain))))
                    res["df"] = res["df"].reset_index(drop=True).assign(**{ROW: pd.Series(out.df[ROW].to_numpy()[was], index=kept)})
            elif op in ("autorecode", "bins", "group_answers"):
                goes_by = lambda n: any(s.get("op") in BY_NUMBER and (_mentions(_said(s.get("o")), n) or _mentions(_said(s.get("o")), _name_now(after, n))) and not (s.get("op") == "variable" and set(s.get("o") or {}) <= {"name", "rename", "label", "folder"}) and not (s.get("op") == "cells" and not (s.get("o") or {}).get("vars")) for s in after)  # noqa: B023
                res, said_how = _as_first(op, work, out.df, o, first, old, out, goes_by)
            else:
                asked: list = []                    # what AUTORECODE in syntax wants to know, and nothing here says
                guess = OPS[op](copy.deepcopy(work), out.df[out.df[ROW].isin(old)].reset_index(drop=True), o)["known"] if op == "syntax" and old is not None else {}
                work["as_first"] = lambda name: first(name, "numbered") or asked.append(name) or (guess.get(name) or {}).get("numbered")  # noqa: B023
                try:
                    res = OPS[op](work, out.df, o)
                finally:
                    work.pop("as_first", None)
                said_how = not asked
            if not said_how:
                out.unsaid = True
                if any(s.get("op") == "later" for s in after):      # nor do the cases here say, having come at different times
                    out.sure = False
        except (Problem, FormulaError, KeyError, ValueError, TypeError):
            if op in ("weight", "select"):
                in_use = False
                out.deleted = out.deleted or deletes
            elif op not in MAY_FAIL:
                out.sure = False
            if op not in MAY_FAIL:
                leave()
            continue
        if "df" not in res:
            continue
        if op == "tidy_text":
            out.unsaid = True                   # which spelling was the commoner, only the cases that were here can say
            if old is not None:
                _same_spelling(res["df"], work, out.df, o, old)
            elif mine is not None:
                _spelt_as_here(res["df"], out.df, mine, o, lambda n: _name_now(after, n))  # noqa: B023
        df, known = res["df"].reset_index(drop=True), dict(res.get("known") or {})
        df = tidy_frame(df)
        if ROW not in df.columns:
            out.sure = False
            continue
        if op == "variable" and o.get("rename"):
            out.rename({o.get("name"): o["rename"]})
        fresh = set(df.columns) - set(out.df.columns)
        if by_own:
            out.own |= fresh | {n for n in df.columns if n in out.df.columns and (n in known or _mentions(said, n)) and (len(df) != len(out.df) or not _alike(df[n], out.df[n]).all())}
        # Most columns are as they were, and need no counting again.
        had = {v["name"]: v for v in work["variables"]}
        same = {n for n in df.columns if n in had and n not in known and len(df) == len(out.df) and df[n].equals(out.df[n])}
        made = {v["name"]: v for v in build_variables(df[[n for n in df.columns if n not in same]], {**had, **known})}
        work["variables"] = [made.get(n) or had[n] for n in df.columns]
        out.df = df
    out.raw &= set(out.df.columns)
    out.rows = out.df.pop(ROW).to_numpy(dtype="int64")
    work["variables"] = [v for v in work["variables"] if v["name"] != ROW]
    return out


def _marks(df: pd.DataFrame, names: list[str]) -> np.ndarray:
    """A number for each case that two cases share only when they hold the same."""
    plain = {n: df[n].map(lambda x: str(x), na_action="ignore").astype(object).where(df[n].notna(), None) if var_type(df[n]) == "text" else df[n] for n in names}
    return pd.util.hash_pandas_object(pd.DataFrame(plain, index=df.index), index=False).to_numpy()


def _pair(a: pd.Series, b: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Where a value of a is in b, the first with the first, the second with the second."""
    left = pd.DataFrame({"k": a, "n": a.groupby(a).cumcount(), "a": a.index}).dropna(subset="k")
    right = pd.DataFrame({"k": b, "n": b.groupby(b).cumcount(), "b": b.index}).dropna(subset="k")
    both = left.merge(right, on=["k", "n"])
    return both["a"].to_numpy(dtype="int64"), both["b"].to_numpy(dtype="int64")


def _alike(a: pd.Series, b: pd.Series) -> np.ndarray:
    """Where two columns of cases put beside each other hold the same, or both nothing."""
    a, b = a.reset_index(drop=True), b.reset_index(drop=True)
    if a.dtype != b.dtype:
        a, b = a.astype(object), b.astype(object)
    return ((a == b).fillna(False) | (a.isna() & b.isna())).to_numpy(dtype=bool)


def pairs(mine: pd.DataFrame, theirs: pd.DataFrame, names: list[str]) -> tuple[np.ndarray, np.ndarray] | None:
    """The cases both files have, as their places in each; None when this is
    not the same file with more in it. names: the variables to go by, which
    nobody changed by hand. The same people asked again are not the same
    cases: their answers differ."""
    n = len(mine)
    if n < 5 or not names or len(theirs) < ENOUGH * n:
        return None
    a, b = _marks(mine, names), _marks(theirs, names)
    whole = _pair(pd.Series(a), pd.Series(b))
    telling = len(np.unique(a)) >= 0.9 * n                  # hardly any two people gave the same answers throughout
    k = min(n, len(b))
    in_turn = n >= 10 and max(np.mean(a[:k] == b[:k]), np.mean(a[-k:] == b[-k:])) >= 0.98
    one = None                                              # a time, a number or an address that is one to a case
    for name in names:
        s = mine[name]
        if s.notna().mean() >= 0.98 and s.nunique() >= 0.98 * n and (share := s.isin(theirs[name].dropna()).mean()) >= ENOUGH and (one is None or share > one[0]):
            one = (share, name)
    if one:
        left_a, left_b = np.setdiff1d(np.arange(n), whole[0]), np.setdiff1d(np.arange(len(b)), whole[1])
        rest = _pair(mine[one[1]].iloc[left_a], theirs[one[1]].iloc[left_b]) if len(left_a) else (left_a, left_a)
        found = np.concatenate([whole[0], rest[0]]), np.concatenate([whole[1], rest[1]])
        others = [m for m in names if m != one[1]]
        if len(found[0]) >= ENOUGH * n and (not others or np.median([_alike(mine[m].iloc[found[0]], theirs[m].iloc[found[1]]).mean() for m in others]) >= 0.9):
            return found
    return whole if len(whole[0]) >= ENOUGH * n and (telling or in_turn) else None


@dataclass
class Later:
    df: pd.DataFrame
    known: dict
    sets: list
    here: int               # the cases both have
    new: int
    changed: int            # the cases both have with another answer in the later download
    notes: list[str]


def _names(names: list[str]) -> str:
    some = names[:4]
    return ", ".join(some) + f" and {len(names) - 4} more" if len(names) > 4 else " and ".join([", ".join(some[:-1]), some[-1]]) if len(some) > 1 else some[0]


def _as_here(s: pd.Series, kind: str) -> pd.Series:
    """The download's column as the kind of variable it is here."""
    there = var_type(s)
    if kind == there or not s.notna().any():
        return s
    if kind == "text":
        return s.map(lambda x: code_key(x) if there == "number" else str(x)[:10], na_action="ignore")
    if kind == "number" and there == "text":
        return pd.to_numeric(s, errors="coerce")
    if kind == "date" and there == "text" and (read := textfiles.dates(s)[0]) is not None:
        return read
    return pd.Series(pd.NaT if kind == "date" else np.nan, index=s.index)


def _found(meta: dict, mine: pd.DataFrame, now: Again) -> tuple[np.ndarray, np.ndarray] | None:
    kinds, there = ({v["name"]: v["type"] for v in m["variables"]} for m in (meta, now.meta))
    names = [n for n in mine.columns if n in now.raw and n not in now.own and n not in now.moved and kinds[n] == there.get(n)]
    return pairs(mine, now.df, names) if len(names) >= len(kinds.keys() & now.raw) / 2 else None


def _worded_anew(meta: dict, mine: pd.DataFrame, now: Again, at: np.ndarray, src: np.ndarray) -> dict[str, str]:
    """The questions whose wording was changed between the two downloads:
    {what it is called there: what it is called here}. The people both have
    gave the same answers to both, or the answers here were made from those."""
    here = [n for n in mine.columns if n not in now.df.columns]
    there = [n for n in now.df.columns if n in now.raw and n not in mine.columns]
    if not here or not there or len(at) < 10:
        return {}
    label = {**{v["name"]: v.get("label") or v["name"] for v in meta["variables"]}, **{v["name"]: v.get("label") or v["name"] for v in now.meta["variables"] if v["name"] in there}}
    at, src = at[:LOOKED_AT], src[:LOOKED_AT]
    met: dict = {}

    def held(s: pd.Series) -> tuple[np.ndarray, np.ndarray, int]:
        """Each answer as a number that is the same in every column, and as one of this column's own; -1 where there is none."""
        own, kinds = pd.factorize(s.astype(object))
        return np.array([met.setdefault(k, len(met)) for k in kinds] + [-1])[own], own, len(kinds)

    theirs = [(b, *held(now.df[b].iloc[src])) for b in there]
    every = np.stack([t[1] for t in theirs], axis=1)
    told = []
    for a in here:
        x, p, kinds = held(mine[a].iloc[at])
        if kinds < 2:
            continue
        both = (x >= 0)[:, None] & (every >= 0)
        shared, equal = both.sum(axis=0), ((every == x[:, None]) & both).sum(axis=0)
        gaps = ((x >= 0)[:, None] == (every >= 0)).mean(axis=0)
        for i, (b, _, q, others) in enumerate(theirs):
            n = int(shared[i])
            if n < 10 or gaps[i] < 0.9:
                continue
            same = equal[i] >= 0.98 * n
            if not same:                    # each answer there always stands beside one here, as words do beside the numbers made from them
                if others > n / 2:
                    continue
                beside = np.bincount(q[both[:, i]] * kinds + p[both[:, i]], minlength=others * kinds).reshape(others, kinds)
                if beside.max(axis=1).sum() < 0.98 * n or beside.sum(axis=0).max() >= 0.98 * n:
                    continue
            alike = difflib.SequenceMatcher(None, text_key(label[a]), text_key(label[b])).ratio()
            if alike >= 0.5 or same and n >= 20 and np.bincount(p[both[:, i]]).max() <= 0.9 * n:       # Region, and later Which region are you in?
                told.append((same, alike, a, b))
    out: dict[str, str] = {}
    for _, _, a, b in sorted(told, reverse=True):
        if b not in out and a not in out.values():
            out[b] = a
    return out


def _numbered_again(mine: pd.DataFrame, here: dict[str, dict], now: Again) -> dict[str, dict]:
    """The variables here that are numbered again, in order, as the other
    file has an answer nobody had given: their columns are changed, and what
    is known of them is given."""
    there = {v["name"]: v for v in now.meta["variables"]}
    known = {}
    for n, change in now.moved.items():
        if n not in mine.columns or n not in there:
            continue
        mine[n] = mine[n].map(lambda x: change.get(x, x), na_action="ignore")  # noqa: B023
        at_now = lambda c: change.get(float(c), float(c))  # noqa: B023
        v = here[n]
        known[n] = {**v, "values": {code_key(at_now(c)): label for c, label in v["values"].items()}, "missing": [int(at_now(m)) for m in v["missing"]], "numbered": there[n]["numbered"]}
    return known


def plan(files, meta: dict, other: dict, called: dict | None = None) -> Later | None:
    """What the later download gives this file, or None when it is not one."""
    if other["id"] == meta["id"] or other.get("steps") or other.get("earlier") or not {v["name"] for v in other["variables"]}:
        return None
    mine = files.read_frame(meta).reset_index(drop=True)
    now = again(files, meta, other, called=called)
    if now.unsaid:                  # the cases here already have to be found, to go by them
        steps = steps_of(meta)
        found = _found(meta, mine, now := again(files, meta, other, look=True, called=called))
        if found is None:
            return None
        old = now.rows[found[1]]
        if any(s.get("op") in ("clean_cases", "delete_cases", "select") for s in steps):     # with those deleted since from among them
            old = np.arange(old.min(), old.max() + 1)
        now = again(files, meta, other, old=set(old.tolist()), called=called)
    theirs = now.df
    kinds = {v["name"]: v["type"] for v in meta["variables"]}
    there = {v["name"]: v for v in now.meta["variables"]}
    found = _found(meta, mine, now)
    if found is None:
        return None
    at, src = found
    if called is None and (called := _worded_anew(meta, mine, now, at, src)):
        # Taken as the same only where the changes made here then give what is here.
        whole = again(files, meta, other, old=set(now.rows[src].tolist()), called=called).df
        kept = {b: a for b, a in called.items() if a in whole.columns and (np.isin(_marks(mine, [a]), _marks(whole, [a])).mean() >= 0.9 or a in mine.columns and mine[a].dropna().isin(whole[a]).mean() >= 0.9)}
        if kept:
            return plan(files, meta, other, called=kept)
    fresh = np.setdiff1d(np.arange(len(theirs)), src)
    columns, known, notes, lost, typed, own = {}, {}, [], [], [], []
    mine_now = {v["name"]: v for v in meta["variables"]}
    known |= _numbered_again(mine, mine_now, now)
    mine_now |= known
    for n in mine.columns:          # words whose numbers could not be found again: the words themselves say which is which
        v, w = mine_now[n], there.get(n)
        if w and w.get("numbered") and any(v["values"].get(c, label) != label for c, label in w["values"].items()):
            again_as = {n: dict(w)}
            _same_codes(theirs, again_as, {n: v["values"]})
            there[n], now.sure = {**w, **again_as[n]}, False
    other_answer = np.zeros(len(mine), dtype=bool)
    for n in mine.columns:
        v, s = mine_now[n], mine[n]
        if n not in theirs.columns:
            columns[n] = pd.concat([s, pd.Series([None] * len(fresh), dtype=object).astype(s.dtype, errors="ignore")], ignore_index=True)
            continue
        t = _as_here(theirs[n], kinds[n])
        if (gone := int((theirs[n].iloc[fresh].notna() & t.iloc[fresh].isna()).sum())):
            lost.append((n, gone))
        if now.sure and kinds[n] == there[n]["type"]:
            differs = ~_alike(s.iloc[at], t.iloc[src])
            if n in now.own:
                if (k := int(differs.sum())) > now.typed.get(n, 0):
                    typed.append((n, k)) if n in now.typed and n in now.raw else own.append(n)
            elif differs.any():
                if n in now.raw:
                    other_answer[at[differs]] = True
                s = s.astype(object)
                s.iloc[at[differs]] = t.iloc[src[differs]].astype(object).to_numpy()
                s = s.astype(mine[n].dtype, errors="ignore")
        columns[n] = pd.concat([s, t.iloc[fresh]], ignore_index=True)
        more = {c: label for c, label in there[n].get("values", {}).items() if c not in v["values"]} if n not in now.raw or kinds[n] == "number" else {}
        if n not in now.raw and there[n].get("numbered") and v.get("numbered"):
            known[n] = {**v, "numbered": {**there[n]["numbered"], **v["numbered"]}}
            more |= {c: word for c, word in there[n]["numbered"].items() if c not in v["numbered"] and c not in v["values"] and c not in more}      # its labels were typed over here
        if more:
            known[n] = {**known.get(n, v), "values": {**v["values"], **more}, "missing": [*v["missing"], *(m for m in there[n]["missing"] if code_key(m) in more and m not in v["missing"])]}
    order = list(mine.columns)
    if now.sure:                    # a question put in since, or an answer nobody had given before
        for i, n in enumerate(theirs.columns):
            if n in columns:
                continue
            old = pd.Series([None] * len(mine), dtype=object)
            old.iloc[at] = theirs[n].iloc[src].astype(object).to_numpy()
            columns[n] = pd.concat([old, theirs[n].iloc[fresh].astype(object)], ignore_index=True).astype(theirs[n].dtype, errors="ignore")
            before = next((m for m in reversed(list(theirs.columns[:i])) if m in order), None)
            order.insert(order.index(before) + 1 if before else len(order), n)
            known[n] = there[n]
    sets = []
    their_sets = {s["name"]: s for s in now.meta.get("sets") or []}
    for s in meta.get("sets") or []:
        more = [n for n in (their_sets.get(s["name"]) or {}).get("vars", []) if n not in s["vars"] and n in columns and n not in mine.columns]
        sets.append({**s, "vars": [*s["vars"], *more]})
    answers = [known[n].get("label") or n for s in sets for n in s["vars"] if n not in mine.columns]
    if answers:
        notes.append(f"Nobody here had given {'this answer' if len(answers) == 1 else 'these answers'} before: {_names([f'“{a}”' for a in answers])}.")
    questions = [n for n in order if n not in mine.columns and not any(n in s["vars"] for s in sets)]
    if questions:
        notes.append(f"{_names(questions)} {'was' if len(questions) == 1 else 'were'} not here before.")
    for which, then in ((now.moved, "the answers there are numbered again, in order"), (now.astray, "it has the next number there and not its place in the order, because later changes go by the numbers")):
        among = [n for n in mine.columns if n in which and n in there]
        said = {text_key(w) for n in among for w in (next(v for v in meta["variables"] if v["name"] == n).get("numbered") or {}).values()}
        new = list(dict.fromkeys(w for n in among for w in there[n]["values"].values() if text_key(w) not in said))
        if new:
            notes.append(f"Nobody had said {_names([f'“{w}”' for w in new])} in {_names(among)} before, so {then if len(new) == 1 or which is now.moved else then.replace('it has', 'they have').replace('its place', 'their places')}.")
    heads = {v["name"]: v.get("label") or v["name"] for v in other["variables"]}
    for b, a in (called or {}).items():
        notes.append(f"“{heads[b]}” has the answers of {a} from the people who were here, so it is taken as that question in other words.")
    here = len(at)
    if other_answer.any():
        k = int(other_answer.sum())
        notes.append(f"{k:,} case{' that was here already has' if k == 1 else 's that were here already have'} another answer in {other['name']}, and take{'s' if k == 1 else ''} the later one.")
    for n, k in typed:
        notes.append(f"Values were typed into {n} here, so it stays as it is for the cases already here: {k:,} of them have another in {other['name']}.")
    if own:
        notes.append(f"{_names(own)} {'stays as it was' if len(own) == 1 else 'stay as they were'} for the cases already here, because {'it goes' if len(own) == 1 else 'they go'} by typed values, by chance or by the order of the cases.")
    if here < len(mine):
        k = len(mine) - here
        notes.append(f"{k:,} case{' here is' if k == 1 else 's here are'} not in {other['name']}, and stay{'s' if k == 1 else ''} as {'it is' if k == 1 else 'they are'}.")
    if len(fresh):
        if now.deleted:
            notes.append("Cases were deleted from this file in a way Tally cannot do again. If the later download still has them, they are among the new ones.")
        blank = [n for n in mine.columns if n not in theirs.columns and mine[n].notna().any()]
        if blank:
            notes.append(f"{_names(blank)} {'has' if len(blank) == 1 else 'have'} nothing for the new cases: {'it was' if len(blank) == 1 else 'they were'} not made by a change Tally can make again.")
        if meta.get("weight") in blank:
            notes.append(f"The file is weighted by {meta['weight']}, so the new cases are left out of results until it is worked out again.")
        for n, k in lost:
            notes.append(f"{n} is not the same kind of answer in {other['name']}, so {k:,} of the new cases {'has' if k == 1 else 'have'} nothing in it.")
    if not now.sure:
        notes.append("Some changes to this file could not be made again. Its own cases are as they were; look over the new ones before you use them.")
    return Later(pd.DataFrame({n: columns[n] for n in order}), known, sets, here, len(fresh), int(other_answer.sum()), notes)


def look(files, meta: dict, other: dict) -> dict | None:
    """What bringing in the later download would do, for the dialog; None when it is not one."""
    if max(int(meta.get("rows") or 0), int(other.get("rows") or 0)) > LOOKED:
        return None
    found = plan(files, meta, other)
    return {"here": found.here, "new": found.new, "changed": found.changed, "notes": found.notes, "rows": len(found.df)} if found else None


def bring(files, meta: dict, other: dict) -> dict:
    """The change itself ("later" in transforms.py)."""
    if other.get("steps") or other.get("earlier"):
        raise Problem(f"{other['name']} has been changed since it was opened. Open the download again, and bring that in as it is.")
    found = plan(files, meta, other)
    if found is None:
        raise Problem(f"{other['name']} does not look like a later download of this file: too few of the cases here are in it. To add other people's answers, choose “Its cases, below these”.")
    if not found.new and not found.changed:
        raise Problem(" ".join([f"There is nothing new in {other['name']}.", *found.notes]))
    meta["sets"] = found.sets
    say = f"{found.new:,} new case{'' if found.new == 1 else 's'} brought in from {other['name']}; the file now has {len(found.df):,}." if found.new else f"No new cases in {other['name']}."
    return {"df": found.df, "known": found.known, "say": " ".join([say, *found.notes])}


def _renumbered(reading: dict | None, meta: dict) -> Callable[[str, object], object]:
    """The code an answer has now, for the one it had when a result was made.
    Any other code than those that moved, and every word, is as it was."""
    now = {v["name"]: v.get("values") or {} for v in meta["variables"]}
    moved: dict[str, dict[str, str]] = {}
    for name, was in ((reading or {}).get("variables") or {}).items():
        labels, here = was.get("values") or {}, now.get(name) or {}
        same = {str(c): text_key(w) for c, w in here.items()}
        if any(same.get(str(c)) != text_key(w) for c, w in labels.items()):
            place: dict[str, str] = {}
            for c, w in here.items():
                place.setdefault(text_key(w), str(c))
            moved[name] = {code_key(c): place[text_key(w)] for c, w in labels.items() if text_key(w) in place and same.get(str(c)) != text_key(w)}

    def code(name: str, said):
        mine = moved.get(name)
        if not mine or not isinstance(said, str | int | float) or isinstance(said, bool):
            return said
        try:
            key = code_key(float(said))
        except (ValueError, OverflowError):
            return said
        return mine.get(key, said)
    return code


def _by_new_numbers(proc: str, spec: dict, reading: dict | None, meta: dict) -> dict:
    """A result's options that name an answer by its number: which two groups
    to compare, or the population's share of each age group. They go by the
    words, so they stay with the answer when the answers are numbered again."""
    from .procedures import load_all

    options, slots = dict(spec.get("options") or {}), spec.get("slots") or {}
    made = load_all().get(proc)
    if not options or not made:
        return spec
    code = _renumbered(reading, meta)
    for o in made.options:
        given = options.get(o.id)
        if o.levels_of and given not in (None, "") and (of := slots.get(o.levels_of)):
            options[o.id] = code(of[0] if isinstance(of, list) else of, given)
        elif o.type == "targets" and isinstance(given, list):
            options[o.id] = [{**t, "cells": [{**c, "at": [code(n, x) for n, x in zip(t.get("vars") or [], c.get("at") or [])]} for c in t.get("cells") or []]} for t in given]
    return {**spec, "options": options} if options != spec["options"] else spec


def with_new_answers(spec: dict, reading: dict | None, meta: dict, proc: str = "") -> dict:
    """A result's choices, to run it again: where a whole question was chosen
    and has had answers added to it since, the question is still whole, and
    an answer is the one it was whatever number it has now."""
    spec = _by_new_numbers(proc, spec, reading, meta)
    grown = [(set(was["vars"]), s["vars"]) for was in (reading or {}).get("sets") or [] for s in meta.get("sets") or [] if set(was["vars"]) < set(s["vars"])]
    slots = dict(spec.get("slots") or {})
    for old, now in grown:
        for slot, names in slots.items():
            if old <= set(names):
                last = max(i for i, n in enumerate(names) if n in old) + 1
                slots[slot] = [*names[:last], *(n for n in now if n not in names), *names[last:]]
    return {**spec, "slots": slots} if grown else spec


TRIED = 3                   # files compared with a new one, unasked


def of(files, other: dict) -> dict | None:
    """The open file this one is a later download of, and how many cases are
    new, when somebody has put work into that file and there are any."""
    if other.get("steps") or other.get("earlier") or (other.get("source") or {}).get("kind") in ("blank", "made"):
        return None
    asked = {v["name"].lower() for v in other["variables"]}
    tried = 0
    for one in files.list():
        if one["id"] == other["id"] or tried == TRIED or not 5 <= int(one["rows"]) <= int(other.get("rows") or 0):
            continue
        meta = files.read_meta(one["id"])
        if not (meta.get("steps") or files.read_output(one["id"])) or len(asked & {v["name"].lower() for v in meta["variables"]}) < len(asked) / 2:
            continue
        tried += 1
        found = look(files, meta, other)
        if found and found["new"]:
            return {"id": meta["id"], "name": meta["name"], "here": found["here"], "new": found["new"]}
    return None


# ---------------------------------------------------------------- the same work on another file


ALIKE = 0.8                 # of the variables a file was opened with that the other has too


def _opened_with(meta: dict) -> set[str]:
    """What a file's variables are called, and were."""
    return {n.lower() for v in meta["variables"] for n in (v["name"], *(v.get("called") or []))}


def _same_codes_in_both(meta: dict, other: dict) -> bool:
    """Whether a number means the same in both files, as far as they say. A
    change that goes by numbers means something else where 1 is Very good in
    one and Very bad in the other."""
    here = {n.lower(): v.get("values") or {} for v in meta["variables"] for n in (v["name"], *(v.get("called") or []))}
    return all(text_key(here.get(v["name"].lower(), {}).get(c, w)) == text_key(w) for v in other["variables"] for c, w in (v.get("values") or {}).items())


def _untouched(other: dict) -> bool:
    """Whether a file is as it was opened."""
    return not (other.get("steps") or other.get("earlier") or (other.get("source") or {}).get("kind") in ("blank", "made"))


def _done_already(files, meta: dict, other: dict) -> bool:
    """Whether the other file is this one over again: the same cases, or one
    that was saved from Tally with what was made here in it."""
    asked = {v["name"].lower() for v in other["variables"]}
    made = {n.lower() for s in steps_of(meta) for key in ("into", "target") for x in [(s.get("o") or {}).get(key)] for n in (x if isinstance(x, list) else [x]) if isinstance(n, str) and n}
    if made and made <= asked:
        return True
    found = look(files, meta, other)
    return bool(found) and not found["new"]


def worked_on(files, other: dict) -> dict | None:
    """The open file with the same questions as this one that somebody has
    worked on, as last month's when this month's is opened: its name, how
    many changes were made to it and how many results its Report has."""
    if not _untouched(other):
        return None
    asked = {v["name"].lower() for v in other["variables"]}
    best = None
    for one in files.list():
        if one["id"] == other["id"]:
            continue
        meta = files.read_meta(one["id"])
        shared = len(asked & _opened_with(meta))
        if shared < max(2, ALIKE * len(asked)) or best and shared <= best[0]:
            continue
        changes = sum(1 for s in steps_of(meta) if not no_work(s))
        results = sum(1 for r in files.read_output(one["id"]) if r.get("procedure"))
        if (changes or results) and _same_codes_in_both(meta, other):
            best = shared, meta, {"id": meta["id"], "name": meta["name"], "changes": changes, "results": results}
    return best[2] if best and not _done_already(files, best[1], other) else None


def same_work(files, meta: dict, source: dict) -> dict:
    """The changes made to one file made to this one too ("same_work" in
    transforms.py): scores, codes, ticks, bands, labels, the filter and the
    weight. Each goes as it went there, so 4 is the same answer in both."""
    steps = [s for s in steps_of(source) if not no_work(s)]
    if source["id"] == meta["id"] or not steps:
        raise Problem(f"Nothing has been changed in {source['name']}, so there is nothing to do again here.")
    if meta.get("steps") or meta.get("earlier"):
        raise Problem("This file has changes of its own. Open the file afresh, or undo them, and then make the changes of the other one.")
    now = again(files, source, meta, mine=files.read_frame(source), today=True)
    there = {v["name"]: v for v in now.meta["variables"]}
    for key in ("weight", "filter", "design"):
        meta[key] = now.meta.get(key)
    if meta.get("weight") not in there:
        meta["weight"] = None               # and it is said below
    meta["split"] = [n for n in source.get("split") or [] if n in there]
    if source.get("base"):
        meta["base"] = source["base"]
    sets = {s["name"]: s for s in now.meta.get("sets") or []}
    for s in source.get("sets") or []:
        if s["name"] not in sets and all(n in there for n in s["vars"]):
            sets[s["name"]] = copy.deepcopy(s)
    if len(now.left) == len(steps):
        raise Problem(f"None of the changes made to {source['name']} can be made here. The first was: {now.left[0]}")
    done = len(steps) - len(now.left)
    notes = [f"{'The change' if done == 1 else f'{done:,} changes'} made to {source['name']} {'is' if done == 1 else 'are'} made here too."]
    if now.left:
        one = len(now.left) == 1
        notes.append(f"{'One could' if one else f'{len(now.left):,} could'} not be: {_names([f'“{s.rstrip('.')}”' for s in now.left])}. Do {'it' if one else 'them'} by hand if you need {'it' if one else 'them'}.")
    if source.get("weight") and not meta.get("weight"):
        notes.append(f"{source['name']} is weighted by {source['weight']}, and this file is not weighted.")
    new = [(w, n) for n in now.moved for c, w in there[n]["values"].items() if text_key(w) not in {text_key(x) for x in ((next((v for v in source["variables"] if v["name"] == n), {}).get("numbered")) or {}).values()}]
    if new:
        notes.append(f"Nobody had said {_names(list(dict.fromkeys(f'“{w}”' for w, _ in new)))} in {source['name']}, so the numbers of {_names(list(dict.fromkeys(n for _, n in new)))} are others here, in order.")
    return {"df": now.df, "known": there, "sets": list(sets.values()), "say": " ".join(notes),
            "o": {"steps": [{k: s[k] for k in ("op", "say", "o") if k in s} for s in steps]}}


@dataclass
class Together:
    """Two files with the same questions, the work done on the one done to the other as well, to be put together."""
    meta: dict
    df: pd.DataFrame
    known: dict             # the variables here that are numbered again
    other: dict
    other_df: pd.DataFrame
    note: str

    @property
    def beside_note(self) -> str:
        """The same, where the other's answers go beside these and not below."""
        return self.note.replace("made to the added cases too", "made to the added answers too")

    def read(self, meta: dict, names: list[str]) -> pd.DataFrame:
        return (self.other_df if meta is self.other else self.df)[names]


def with_this_work(files, meta: dict, other: dict) -> Together | None:
    """This file and another whose cases go below these, with what was done
    here done to those first, so that a tick or a score made here is not
    blank for every case of the next wave. None where there is nothing to do,
    or no telling that it would mean the same there."""
    steps = [s for s in steps_of(meta) if not no_work(s)]
    asked = {v["name"].lower() for v in other["variables"]}
    if not steps or not _untouched(other) or max(int(meta.get("rows") or 0), int(other.get("rows") or 0)) > LOOKED \
            or len(asked & _opened_with(meta)) < max(2, ALIKE * len(asked)) or not _same_codes_in_both(meta, other) or _done_already(files, meta, other):
        return None
    # What is worked out from all the cases of a file, such as a z score, would be of that file alone.
    df = files.read_frame(meta).reset_index(drop=True)
    now = again(files, meta, other, skip=frozenset(WHOLE - {"split_answers"}), mine=df)
    done = len(steps) - len(now.left)
    if done < 1:
        return None
    known = _numbered_again(df, {v["name"]: v for v in meta["variables"]}, now)
    note = f"{'The change' if done == 1 else f'The {done:,} changes'} you made here {'is' if done == 1 else 'are'} made to the added cases too."
    if now.left:
        note += f" {'One' if len(now.left) == 1 else f'{len(now.left):,}'} could not be: {_names([f'“{s.rstrip('.')}”' for s in now.left])}."
    if known:
        note += f" An answer that nobody here had given belongs among the rest in {_names(list(known))}, so the numbers there are given again, in order."
    return Together({**meta, "variables": [known.get(v["name"], v) for v in meta["variables"]]}, df, known,
                    {**other, "variables": now.meta["variables"], "sets": now.meta.get("sets") or [], "rows": len(now.df)}, now.df, note)
