# SPDX-License-Identifier: Apache-2.0
"""Which cases are in use, in words. A filter is kept as the formula it was
made with, and a report is read by people who never saw the formula: End date
is 29 Dec 2026 or later, or missing, and not days_between("2026-12-29",
End_date) >= 0 or missing(End_date). One that does not come to plain words is
left as it is, as a condition half told is worse than one hard to read."""

from __future__ import annotations

import ast
import datetime as dt
import json
import threading

import numpy as np
import pandas as pd

from .datasets import Problem, apply_missing, code_key, json_value, missing_mask
from .expressions import FormulaError, evaluate, mask, names_used, parse

MOST = 240                      # letters: past this the words are no easier than the formula
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
_TURNED = {ast.Lt: ast.Gt, ast.LtE: ast.GtE, ast.Gt: ast.Lt, ast.GtE: ast.LtE, ast.Eq: ast.Eq, ast.NotEq: ast.NotEq}
_AGAINST = {ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}


class _NoWords(Exception):
    """This part of a formula has none that are plain."""


def _or(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} or {words[-1]}"


class _Teller:
    def __init__(self, variables: list[dict]):
        self.vars = {v["name"]: v for v in variables}

    # ------------------------------------------------ names and values
    def var(self, node) -> str:
        if not isinstance(node, ast.Name) or node.id not in self.vars:
            raise _NoWords
        return node.id

    def label(self, name: str) -> str:
        said = " ".join(str(self.vars[name].get("label") or name).split())
        if len(said) > 70:
            said = said[:70].rsplit(" ", 1)[0].rstrip(",;:") + "…"
        return f"“{said}”" if said.endswith(("?", "…", ".")) else said

    @staticmethod
    def constant(node):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            held = _Teller.constant(node.operand)
            if isinstance(held, (int, float)):
                return -held
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)) and not isinstance(node.value, bool):
            return node.value
        raise _NoWords

    @staticmethod
    def day(value) -> dt.date | None:
        try:
            return dt.date.fromisoformat(value) if isinstance(value, str) and len(value) == 10 else None
        except ValueError:
            return None

    @staticmethod
    def said_day(day: dt.date) -> str:
        return f"{day.day} {_MONTHS[day.month - 1][:3]} {day.year}"

    def value(self, name: str, value) -> str:
        """A value as the file calls it."""
        v = self.vars[name]
        if v.get("type") == "date":
            return self.said_day(self.day(value))
        key = value if isinstance(value, str) else f"{value:.15g}"
        if called := (v.get("values") or {}).get(key):
            return f"“{called}”"
        if isinstance(value, str):
            return f"“{value}”" if value else "blank"
        return f"{value:,}" if isinstance(value, int) and abs(value) >= 3000 else key

    def beyond(self, name: str, value) -> str:
        """One end of a range. “Agree” or more: which way round the codes run is not said by the word, so the code is there too."""
        said = self.value(name, value)
        return f"{said} ({value:g})" if said.startswith("“") else said

    # ------------------------------------------------ one test of one variable: (variable, kind, values)
    def one(self, name: str, op: type, value) -> tuple:
        if self.vars[name].get("type") == "date":
            if self.day(value) is None:
                raise _NoWords
        elif isinstance(value, str) and op not in (ast.Eq, ast.NotEq):
            raise _NoWords                              # letters before other letters
        return name, {ast.Eq: "is", ast.NotEq: "not", ast.GtE: "from", ast.LtE: "to", ast.Gt: "over", ast.Lt: "under"}[op], (value,)

    def compared(self, left, op: type, right) -> tuple:
        if isinstance(left, (ast.Constant, ast.UnaryOp)):
            left, op, right = right, _TURNED.get(op), left
        value = self.constant(right)
        if op not in _AGAINST:
            raise _NoWords
        if isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and not left.keywords:
            called = left.func.id.lower()
            if called == "days_between" and len(left.args) == 2 and isinstance(value, int):
                a, b = left.args
                if isinstance(a, ast.Constant) and (day := self.day(a.value)):
                    if op is ast.Lt:                    # under a day after the 5th is any time on the 5th
                        op, value = ast.LtE, value - 1
                    return self.one(self.var(b), op, (day + dt.timedelta(value)).isoformat())
                if isinstance(b, ast.Constant) and (day := self.day(b.value)):
                    return self.one(self.var(a), _TURNED[op], (day - dt.timedelta(value)).isoformat())
            if called in ("year", "month") and len(left.args) == 1 and op in (ast.Eq, ast.NotEq) and isinstance(value, int):
                if called == "month" and not 1 <= value <= 12:
                    raise _NoWords
                return self.var(left.args[0]), "during" if op is ast.Eq else "not during", (value if called == "year" else _MONTHS[value - 1],)
            raise _NoWords
        return self.one(self.var(left), op, value)

    def atom(self, node, against: bool = False) -> list[tuple]:
        """One test, as tests that must all hold."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self.atom(node.operand, not against)
        if isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            if against and len(node.ops) > 1:
                raise _NoWords
            return [self.compared(a, _AGAINST.get(type(op)) if against else type(op), b) for a, op, b in zip(sides, node.ops, sides[1:])]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords and node.args:
            called, name, rest = node.func.id.lower(), self.var(node.args[0]), [self.constant(a) for a in node.args[1:]]
            if called == "missing" and not rest:
                return [(name, "known" if against else "missing", ())]
            if called == "any" and rest:
                return [(name, "not" if against else "is", tuple(self.one(name, ast.Eq, v)[2][0] for v in rest))]
            if called == "contains" and len(rest) == 1 and isinstance(rest[0], str):
                return [(name, "without" if against else "with", (rest[0],))]
            if called == "range" and len(rest) == 2 and not against:
                return [self.one(name, ast.GtE, rest[0]), self.one(name, ast.LtE, rest[1])]
        raise _NoWords

    def together(self, tests: list[tuple]) -> list[tuple]:
        """Tests that must all hold, with a from and a to of one variable made one."""
        out = []
        for name in dict.fromkeys(t[0] for t in tests):
            own = [t for t in tests if t[0] == name]
            if sorted(t[1] for t in own if t[1] in ("from", "to")) == ["from", "to"]:
                low, high = (next(t[2][0] for t in own if t[1] == k) for k in ("from", "to"))
                own = [(name, "between", (low, high)), *(t for t in own if t[1] not in ("from", "to"))]
            out += own
        return out

    def any_of(self, node) -> list[tuple]:
        """The tests of which one is enough."""
        out = []
        for part in _flat(node, ast.Or):
            tests = self.together([t for p in _flat(part, ast.And) for t in self.atom(p)])
            if len(tests) != 1:
                raise _NoWords
            out += tests
        return out

    # ------------------------------------------------ in words
    def phrase(self, test: tuple) -> str:
        name, kind, held = test
        day = self.vars[name].get("type") == "date"
        if kind in ("is", "not"):
            return ("not " if kind == "not" else "") + _or([self.value(name, v) for v in held])
        if kind == "between":
            low, high = held
            return self.value(name, low) if low == high else f"from {self.beyond(name, low)} to {self.beyond(name, high)}"
        if kind in ("missing", "known"):
            return "missing" if kind == "missing" else "not missing"
        if kind in ("during", "not during"):
            return f"{'not ' if kind != 'during' else ''}in {held[0]}"
        end = self.beyond(name, held[0])
        return {"from": f"{end} or {'later' if day else 'more'}", "to": f"{end} or {'earlier' if day else 'less'}", "over": f"{'after' if day else 'over'} {end}", "under": f"{'before' if day else 'under'} {end}"}[kind]

    def of_one(self, name: str, tests: list[tuple], either: bool) -> str:
        """Every test of one variable, as one sentence about it."""
        kinds = {t[1] for t in tests}
        if kinds & {"with", "without"}:
            if len(kinds) > 1 or len(tests) > 1 and either != (tests[0][1] == "with"):
                raise _NoWords
            return f"{self.label(name)} {'contains' if tests[0][1] == 'with' else 'does not contain'} {_or([f'“{t[2][0]}”' for t in tests])}"
        alike = "is" if either else "not"               # A or B; not A and not B
        of_a_kind = tuple(dict.fromkeys(v for t in tests if t[1] == alike for v in t[2]))
        said = [self.phrase(t) for t in ([(name, alike, of_a_kind)] if of_a_kind else []) + [t for t in tests if t[1] != alike]]
        if len(said) > 1 and not either and any(" or " in s for s in said):
            raise _NoWords
        return f"{self.label(name)} is {(', or ' if either else ' and ').join(said)}"

    def by_variable(self, tests: list[tuple], either: bool) -> list[str]:
        return [self.of_one(n, [t for t in tests if t[0] == n], either) for n in dict.fromkeys(t[0] for t in tests)]

    def tell(self, node) -> str:
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            said = self.by_variable(self.any_of(node), True)
            return (", or " if any(" or " in s for s in said) else " or ").join(said)
        plain, said = [], []
        for part in _flat(node, ast.And):
            if isinstance(part, ast.BoolOp):
                one = self.by_variable(self.any_of(part), True)
                if len(one) > 1:
                    raise _NoWords                      # (A or B) and C, where nobody could tell which goes with which
                said += one
            else:
                plain += self.atom(part)
        said = self.by_variable(self.together(plain), False) + said
        if len(said) > 2:
            between = "; " if any("," in s for s in said) else ", "
            return f"{between.join(said[:-1])}{between}and {said[-1]}"
        return (", and " if any(" or " in s or "," in s for s in said) else " and ").join(said)

    # ------------------------------------------------ as boxes ticked
    def pick(self, node) -> list[dict]:
        """The same condition as Select cases is filled in, one for each variable: the answers ticked or left, or from
        and to, or letters in a text, and whether the cases with nothing there are in too."""
        plain, out = [], []
        for part in _flat(node, ast.And):
            if isinstance(part, ast.BoolOp):
                out.append(self.any_of(part))
            else:
                plain += self.atom(part)
        out = [[t] for t in self.together(plain)] + out
        made = [self.filled(tests) for tests in out]
        if len({m["var"] for m in made}) < len(made):
            raise _NoWords
        return made

    def filled(self, tests: list[tuple]) -> dict:
        if len({t[0] for t in tests}) > 1:
            raise _NoWords
        rest = [t for t in tests if t[1] != "missing"]
        kinds, values = {t[1] for t in rest}, [v for t in rest for v in t[2]]
        out = {"var": tests[0][0], **({"missing": True} if len(rest) < len(tests) else {})}
        if kinds <= {"is"}:
            return out | {"answers": list(dict.fromkeys(values))}
        if len(rest) > 1 or kinds & {"over", "under", "during", "not during", "without"}:
            raise _NoWords
        (kind,) = kinds
        if kind in ("not", "known"):
            return out | {"leave": values}
        if kind == "with":
            return out | {"contains": values[0]}
        return out | ({"from": values[0], "to": values[1]} if kind == "between" else {kind: values[0]})


def _flat(node, of: type) -> list:
    if isinstance(node, ast.BoolOp) and isinstance(node.op, of):
        return [p for v in node.values for p in _flat(v, of)]
    return [node]


def in_words(expr: str | None, variables: list[dict]) -> str | None:
    """The condition as a sentence with no verb of its own, or None where the
    formula itself is the clearest there is."""
    if not expr:
        return None
    try:
        teller = _Teller(variables)
        body = parse(expr).body
        # A filter another program made, or a random sample: a variable that says Selected, whose label says of what
        if isinstance(body, ast.Compare) and len(body.ops) == 1 and isinstance(body.ops[0], ast.Eq) and isinstance(body.left, ast.Name) and (v := teller.vars.get(body.left.id)):
            if v.get("type") != "date" and teller.value(v["name"], teller.constant(body.comparators[0])) == "“Selected”" and v.get("label"):
                return " ".join(str(v["label"]).replace("(FILTER)", "").split()) or None
        said = teller.tell(body)
    except (_NoWords, FormulaError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return None
    return said if len(said) <= MOST else None


def is_condition(expr: str | None) -> bool:
    """Whether a formula can only be true or not: age >= 65, and
    if(age >= 65, 1, 0), but not age - 65."""
    try:
        body = parse(str(expr or "")).body
    except (FormulaError, ValueError, RecursionError):
        return False
    if isinstance(body, ast.Call) and isinstance(body.func, ast.Name) and body.func.id == "ifelse" and len(body.args) == 3:
        return [getattr(a, "value", None) for a in body.args[1:]] == [1, 0]
    return isinstance(body, (ast.Compare, ast.BoolOp)) or (isinstance(body, ast.UnaryOp) and isinstance(body.op, ast.Not))


def picked(expr: str | None, variables: list[dict]) -> list[dict] | None:
    """The condition as Select cases is filled in, or None for one that is more than its boxes can hold."""
    if not expr:
        return None
    try:
        return _Teller(variables).pick(parse(expr).body)
    except (_NoWords, FormulaError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return None


def as_said(filtered: dict | None, variables: list[dict]) -> dict | None:
    """A file's filter with its words beside it, and what Select cases is filled in with, for a page to show."""
    if not filtered or not filtered.get("expr"):
        return filtered
    words, boxes = in_words(filtered["expr"], variables), picked(filtered["expr"], variables)
    if gone := [n for n in _names(filtered["expr"]) if n not in {v["name"] for v in variables}]:
        words, boxes = f"{words or filtered['expr']} (this no longer works, as there is no variable called {gone[0]})", None
    return {**filtered, **({"words": words} if words else {}), **({"picked": boxes} if boxes else {})}


def _names(expr: str) -> list[str]:
    try:
        return names_used(expr)
    except FormulaError:
        return []


# ---------------------------------------------------------------- which cases those are

_KEPT: dict[tuple, np.ndarray] = {}                     # the last few, as a page asks for them with every window of the data
_ONE = threading.Lock()


def in_use(files, meta: dict, expr: str | None = None) -> np.ndarray:
    """A yes or no for every case of the file: whether the condition holds.
    With none given, the file's own filter."""
    expr = expr or (meta.get("filter") or {}).get("expr")
    if not expr:
        return np.ones(int(meta.get("rows") or 0), dtype=bool)
    known = {v["name"]: v for v in meta["variables"]}
    named = [n for n in names_used(expr) if n in known]
    key = (meta["id"], meta.get("tag"), int(meta.get("rows") or 0), expr, json.dumps([[n, known[n]["type"], known[n].get("missing"), known[n].get("missing_range")] for n in named], default=str))
    with _ONE:
        if (kept := _KEPT.get(key)) is not None:
            return kept
    df = files.read_frame(meta, named or [v["name"] for v in meta["variables"]][:1])
    found = mask(expr, apply_missing(df, meta)).to_numpy(dtype=bool)
    with _ONE:
        while len(_KEPT) >= 6:
            _KEPT.pop(next(iter(_KEPT)))
        _KEPT[key] = found
    return found


def order(files, meta: dict, sort: int, desc: bool = False) -> np.ndarray:
    """The positions of the cases as the Data view has them in order: of the
    variable at that place, or one past the last, those in use before those
    the filter sets aside."""
    if sort < len(meta["variables"]):
        return files.case_order(meta, meta["variables"][sort]["name"], desc)
    try:
        used = in_use(files, meta)
    except (FormulaError, KeyError):            # one that no longer works sets nobody aside, and Data says so beside it (as_said)
        return np.arange(int(meta.get("rows") or 0), dtype=np.int64)
    return np.argsort(~used, kind="stable").astype(np.int64)


LISTED = 200                    # answers: past this nobody ticks their way down a list


def look(files, meta: dict, o: dict) -> dict:
    """What Select cases shows as it is filled in. {"expr"}: how many cases
    the condition leaves, and it in words. {"var"}: the answers a variable
    holds, with how many gave each, and the least and the most. {"value"}:
    from what to what a formula comes, for one variable worked out of others."""
    if isinstance(o.get("expr"), str):
        try:
            n = int(in_use(files, meta, o["expr"]).sum())
        except FormulaError as e:
            raise Problem(str(e)) from None
        return {"n": n, "of": int(meta.get("rows") or 0), "words": in_words(o["expr"], meta["variables"])}
    if isinstance(o.get("value"), str):
        try:
            named = [v["name"] for v in meta["variables"] if v["name"] in names_used(o["value"])]
            df = files.read_frame(meta, named or [meta["variables"][0]["name"]])
            comes = pd.Series(evaluate(o["value"], apply_missing(df, meta)), index=df.index)
        except FormulaError as e:
            raise Problem(str(e)) from None
        if not pd.api.types.is_numeric_dtype(comes) and not pd.api.types.is_bool_dtype(comes):
            return {"missing": int(comes.isna().sum()), "by": "contains"}               # words, or days
        comes = pd.to_numeric(comes, errors="coerce").astype("float64").replace([np.inf, -np.inf], np.nan)
        there = comes.dropna()
        return {"missing": int(comes.isna().sum()), **({"least": json_value(there.min()), "most": json_value(there.max()), "average": json_value(there.mean())} if len(there) else {})}
    if isinstance(o.get("bands"), dict):
        return _bands(files, meta, o["bands"])
    known = {v["name"]: v for v in meta["variables"]}
    named = [o.get("var"), *(n for n in o.get("also") or [] if n != o.get("var"))]
    if any(not isinstance(n, str) or n not in known for n in named):
        raise Problem("There is no variable of that name in this file.", 404)
    v = known[named[0]]
    if v["type"] == "date":
        there = files.read_frame(meta, named[:1])[named[0]]
        out = {"missing": int(there.isna().sum()), "by": "range"}
        return out | ({"least": json_value(there.min().normalize()), "most": json_value(there.max().normalize())} if there.notna().any() else {})
    labels, counts, missing, still = {}, {}, 0, set()
    for n in (n for n in named if known[n]["type"] == v["type"]):
        held = files.read_frame(meta, [n])
        held = (held if o.get("marked") else apply_missing(held, meta))[n]          # with the codes that are marked as missing, for who marks them
        missing += int(held.isna().sum())
        labels = {**(known[n].get("values") or {}), **labels}
        each = held.value_counts(sort=False)
        if o.get("marked"):
            still |= {a for a, no in zip(each.index, missing_mask(pd.Series(each.index), known[n])) if not no}
        for a, k in each.items():
            counts[a] = counts.get(a, 0) + int(k)
    out = {"missing": missing}
    if v["type"] == "number":
        if counts:
            out |= {"least": json_value(min(counts)), "most": json_value(max(counts))}
        out["by"] = "range" if v.get("measure") == "scale" and not labels else "answers"
    else:
        out["by"] = "answers"
    if len(counts) > LISTED:
        return out | {"by": "contains" if v["type"] == "text" else "range"}
    order = sorted(counts, key=(lambda a: str(a).casefold()) if v["type"] == "text" else None)
    return out | {"answers": [{"value": json_value(a), "label": labels.get(code_key(a)), "n": counts[a], **({"already": True} if o.get("marked") and a not in still else {})} for a in order]}


def _bands(files, meta: dict, o: dict) -> dict:
    """The bands a number would be cut into, with how many cases each has."""
    import copy

    from .transforms import bins

    names = [n for n in dict.fromkeys([o.get("var"), *names_used((meta.get("filter") or {}).get("expr") or "0"), meta.get("weight")]) if any(v["name"] == n for v in meta["variables"])]
    made = bins(copy.deepcopy(meta), files.read_frame(meta, names or None), {**o, "into": "_the_bands"})
    n = made["df"]["_the_bands"].value_counts()
    return {"missing": int(made["df"]["_the_bands"].isna().sum()), "answers": [{"value": int(k), "label": label, "n": int(n.get(float(k), 0))} for k, label in made["known"]["_the_bands"]["values"].items()]}
