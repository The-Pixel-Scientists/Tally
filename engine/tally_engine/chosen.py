# SPDX-License-Identifier: Apache-2.0
"""Which cases are in use, in words. A filter is kept as the formula it was
made with, and a report is read by people who never saw the formula: End date
is 29 Dec 2026 or later, or missing, and not days_between("2026-12-29",
End_date) >= 0 or missing(End_date). One that does not come to plain words is
left as it is, as a condition half told is worse than one hard to read."""

from __future__ import annotations

import ast
import datetime as dt

from .expressions import FormulaError, parse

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

    def value(self, name: str, value) -> tuple[str, bool]:
        """A value as the file calls it, and whether it is a day."""
        v = self.vars[name]
        if v.get("type") == "date":
            if (day := self.day(value)) is None:
                raise _NoWords
            return self.said_day(day), True
        key = value if isinstance(value, str) else f"{value:.15g}"
        if called := (v.get("values") or {}).get(key):
            return f"“{called}”", False
        if isinstance(value, str):
            return f"“{value}”", False
        return f"{value:,}" if isinstance(value, int) and abs(value) >= 10000 else key, False

    # ------------------------------------------------ one test of one variable
    def one(self, name: str, op: type, value) -> tuple:
        """(variable, kind, words): kind is "is", "not", "from", "to" or "other",
        so that two of a kind can be said in one breath. "with" and "without"
        are of letters in a text."""
        said, day = self.value(name, value)
        if op in (ast.Eq, ast.NotEq):
            return name, "is" if op is ast.Eq else "not", said
        if isinstance(value, str) and not day:
            raise _NoWords                              # letters before other letters
        if (self.vars[name].get("values") or {}) and said.startswith("“"):
            said = f"{said} ({value:g})"                # “Agree” or more: which way round the codes run is not said by the word
        if op is ast.GtE:
            return name, "from", said, f"{said} or {'later' if day else 'more'}"
        if op is ast.LtE:
            return name, "to", said, f"{said} or {'earlier' if day else 'less'}"
        return name, "other", f"{('after' if day else 'over') if op is ast.Gt else ('before' if day else 'under')} {said}"

    def compared(self, left, op: type, right) -> tuple:
        if isinstance(left, ast.Constant) or isinstance(left, ast.UnaryOp):
            left, op, right = right, _TURNED.get(op), left
        value = self.constant(right)
        if op not in _AGAINST:
            raise _NoWords
        if isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and not left.keywords:
            called = left.func.id.lower()
            if called == "days_between" and len(left.args) == 2 and isinstance(value, int):
                a, b = left.args
                if isinstance(a, ast.Constant) and (day := self.day(a.value)):
                    return self.one(self.var(b), op, (day + dt.timedelta(value)).isoformat())
                if isinstance(b, ast.Constant) and (day := self.day(b.value)):
                    return self.one(self.var(a), _TURNED[op], (day - dt.timedelta(value)).isoformat())
            if called in ("year", "month") and len(left.args) == 1 and op in (ast.Eq, ast.NotEq) and isinstance(value, int):
                if called == "month" and not 1 <= value <= 12:
                    raise _NoWords
                return self.var(left.args[0]), "other", f"{'not ' if op is ast.NotEq else ''}in {value if called == 'year' else _MONTHS[value - 1]}"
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
            called, name, rest = node.func.id.lower(), self.var(node.args[0]), node.args[1:]
            if called == "missing" and not rest:
                return [(name, "other", "not missing" if against else "missing")]
            if called == "any" and rest:
                return [(name, "not" if against else "is", *[self.value(name, self.constant(a))[0] for a in rest])]
            if called == "contains" and len(rest) == 1 and isinstance(part := self.constant(rest[0]), str):
                return [(name, "without" if against else "with", f"“{part}”")]
            if called == "range" and len(rest) == 2 and not against:
                return [self.one(name, ast.GtE, self.constant(rest[0])), self.one(name, ast.LtE, self.constant(rest[1]))]
        raise _NoWords

    # ------------------------------------------------ tests together
    def of_one(self, name: str, tests: list[tuple], either: bool) -> str:
        """Every test of one variable, as one sentence about it."""
        if any(t[1] in ("with", "without") for t in tests):
            if len({t[1] for t in tests}) > 1 or len(tests) > 1 and either != (tests[0][1] == "with"):
                raise _NoWords
            return f"{self.label(name)} {'contains' if tests[0][1] == 'with' else 'does not contain'} {_or([t[2] for t in tests])}"
        together = "is" if either else "not"            # A or B; not A and not B
        alike = [w for t in tests if t[1] == together for w in t[2:]]
        rest = [t for t in tests if t[1] != together]
        said = []
        if alike:
            said.append(("not " if together == "not" else "") + _or(list(dict.fromkeys(alike))))
        kinds = [t[1] for t in rest]
        if not either and sorted(kinds) == ["from", "to"]:
            low, high = (next(t[2] for t in rest if t[1] == k) for k in ("from", "to"))
            said.append(low if low == high else f"from {low} to {high}")
            rest = []
        said += [t[3] if t[1] in ("from", "to") else ("not " if t[1] == "not" else "") + _or(list(t[2:])) for t in rest]
        if len(said) > 1 and not either and any(" or " in s for s in said):
            raise _NoWords
        return f"{self.label(name)} is {(', or ' if either else ' and ').join(said)}"

    def by_variable(self, tests: list[tuple], either: bool) -> list[str]:
        names = list(dict.fromkeys(t[0] for t in tests))
        return [self.of_one(n, [t for t in tests if t[0] == n], either) for n in names]

    def either(self, node) -> list[str]:
        parts = [self.atom(p) for p in _flat(node, ast.Or)]
        if any(len(p) > 1 for p in parts):
            raise _NoWords
        return self.by_variable([p[0] for p in parts], True)

    def tell(self, node) -> str:
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            said = self.either(node)
            return (", or " if any(" or " in s for s in said) else " or ").join(said)
        plain, said = [], []
        for part in _flat(node, ast.And):
            if isinstance(part, ast.BoolOp):
                one = self.either(part)
                if len(one) > 1:
                    raise _NoWords                      # (A or B) and C, where nobody could tell which goes with which
                said += one
            else:
                plain += self.atom(part)
        said = self.by_variable(plain, False) + said
        if len(said) > 2:
            between = "; " if any("," in s for s in said) else ", "
            return f"{between.join(said[:-1])}{between}and {said[-1]}"
        return (", and " if any(" or " in s or "," in s for s in said) else " and ").join(said)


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
            if teller.value(v["name"], teller.constant(body.comparators[0]))[0] == "“Selected”" and v.get("label"):
                return " ".join(str(v["label"]).replace("(FILTER)", "").split()) or None
        said = teller.tell(body)
    except (_NoWords, FormulaError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return None
    return said if len(said) <= MOST else None


def as_said(filtered: dict | None, variables: list[dict]) -> dict | None:
    """A file's filter with its words beside it, for a page to show."""
    words = in_words((filtered or {}).get("expr"), variables)
    return {**filtered, "words": words} if filtered and words else filtered
