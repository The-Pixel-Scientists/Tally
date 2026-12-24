"""The small formula language of Compute and Select cases.

    Age >= 18 and Gender = 2
    mean(Q1, Q2, Q3)
    if(Income > 3, 1, 0)

A formula is parsed with Python's own parser and then walked node by node:
only arithmetic, comparisons, and / or / not, the functions listed in
FUNCTIONS, variable names, numbers and quoted text are accepted. Nothing is
ever handed to eval(), so a formula cannot reach anything but the data.

SPSS habits are understood: a single = for "equals", <> and ~= for "not
equal", AND, OR and NOT in capitals, & and |.

MISSING VALUES. A test on a missing value is neither true nor false: it is
missing, as in SPSS. So "Income > 3" is missing for a case with no income,
and if(Income > 3, 1, 0) is missing for that case too, not 0: a question a
person was never asked must not turn into an answer of "no". Inside a
formula a test is therefore a number that is 1 (true), 0 (false) or missing,
and "and", "or" and "not" follow the usual three-valued rules (false and
anything is false; true or anything is true). Only where a yes or no is
needed for every case (Select cases, Compute's "only for the cases where")
does missing count as no: mask().
"""

from __future__ import annotations

import ast
import io
import re
import tokenize

import numpy as np
import pandas as pd


class FormulaError(Exception):
    pass


def normalise(text: str) -> str:
    """SPSS spellings into the parser's: = to ==, <> to !=, AND to and."""
    text = str(text or "").strip()
    if not text:
        raise FormulaError("Type a formula.")
    if len(text) > 2000:
        raise FormulaError("That formula is too long.")
    text = text.replace("~=", "!=").replace("<>", "!=")
    out = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        raise FormulaError("That formula could not be read. Check its brackets and quotes.")
    tokens = [t for t in tokens if t.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT)]
    for n, tok in enumerate(tokens):
        kind, s = tok.type, tok.string
        following = tokens[n + 1].string if n + 1 < len(tokens) else ""
        if kind == tokenize.NAME and s.lower() == "if" and following == "(":
            s = "ifelse"  # "if" alone is a word of the parser's own
        elif kind == tokenize.NAME and s.lower() in ("and", "or", "not", "in") and s != s.lower():
            s = s.lower()
        elif kind == tokenize.OP and s == "=":
            s = "=="
        elif kind == tokenize.OP and s == "&":
            s = "and"
        elif kind == tokenize.OP and s == "|":
            s = "or"
        out.append(s)
    return " ".join(out)


def _is_date(x) -> bool:
    return isinstance(x, pd.Series) and pd.api.types.is_datetime64_any_dtype(x)


def _num(x):
    """As a number. pandas would give a date as how many microseconds it is
    from 1970, and a missing one as a number like any other."""
    if _is_date(x):
        raise FormulaError("There is a date where a number is needed. Use days_between(a, b) for the days from one date to another, or year(), month() or day().")
    return pd.to_numeric(x, errors="coerce") if isinstance(x, pd.Series) else x


def _column(x) -> pd.Series:
    if not isinstance(x, pd.Series):
        raise FormulaError("That function goes over all the cases of a variable, so give it one.")
    return x


def _rowwise(args, fn, index):
    if not args:
        raise TypeError("no values")
    return fn(pd.concat([_num(a if isinstance(a, pd.Series) else pd.Series(a, index=index)) for a in args], axis=1))


def _answers(args, index):
    """How many of the values each case has, whatever kind they are."""
    if not args:
        raise TypeError("no values")
    return pd.concat([(a if isinstance(a, pd.Series) else pd.Series(a, index=index)).notna() for a in args], axis=1).sum(axis=1).astype("float64")


def _one_text(v):
    if v is None or (isinstance(v, float) and v != v):
        return None
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    return str(v)


def _text(x):
    return x.astype("object").where(x.notna(), None).map(_one_text) if isinstance(x, pd.Series) else _one_text(x)


def _gone(v) -> bool:
    return v is None or (isinstance(v, float) and v != v)


def _tri(v, index) -> pd.Series:
    """A value as a test: 1.0 true, 0.0 false, NaN where it cannot be said."""
    if isinstance(v, pd.Series):
        if pd.api.types.is_bool_dtype(v):
            return v.astype("float64")
        num = _num(v)
        return (num != 0).astype("float64").where(num.notna())
    return pd.Series(np.nan if _gone(v) else float(bool(v)), index=index, dtype="float64")


def _known(out, *sides) -> pd.Series:
    """A yes or no worked out for every case, made missing wherever one of
    the values it was worked out from is missing."""
    out = out.astype("float64")
    for side in sides:
        if isinstance(side, pd.Series):
            out = out.where(side.notna())
        elif _gone(side):
            out[:] = np.nan
    return out


def _and(a: pd.Series, b: pd.Series) -> pd.Series:
    return pd.Series(np.where((a == 0) | (b == 0), 0.0, np.where(a.isna() | b.isna(), np.nan, 1.0)), index=a.index)


def _or(a: pd.Series, b: pd.Series) -> pd.Series:
    return pd.Series(np.where((a == 1) | (b == 1), 1.0, np.where(a.isna() | b.isna(), np.nan, 0.0)), index=a.index)


def _each_text(x, fn, empty=None):
    """Apply fn to each text value. pandas keeps a gap in a text column as NaN,
    not None, so a gap is tested for both."""
    t = _text(x)
    if not isinstance(t, pd.Series):
        return empty if _gone(t) else fn(t)
    return t.map(lambda v: empty if _gone(v) else fn(v))


def _to_whole(x, halves):
    """To a whole number, towards nought, or to the nearest with halves going
    away from nought, as SPSS and Excel do. 0.58 * 100 is held as 57.99999999999999,
    and a person means 58: so, as in SPSS, a number short of the next by its
    last few bits is taken to have reached it."""
    n = _num(x)
    size = np.abs(n)
    size = size + np.fmin(np.spacing(size) * 64, 1e-6)   # SPSS's six bits, and never enough to move a long whole number, such as an ID
    whole = np.floor(size)
    return np.sign(n) * (whole + (size - whole >= 0.5) if halves else whole) + 0.0   # and no minus nought


def _f_round(index, x, d=0):
    d = int(d)
    return _to_whole(_num(x) * 10**d, True) / 10**d


def _f_if(index, cond, a, b=np.nan):
    """a where the test is true, b where it is false, and missing where the
    test is missing."""
    cond = _tri(cond, index)
    a_s = a if isinstance(a, pd.Series) else pd.Series(a, index=index)
    b_s = b if isinstance(b, pd.Series) else pd.Series(b, index=index)
    return a_s.where(cond == 1, b_s).where(cond.notna())


def _f_any(index, x, *values):
    """Whether x is one of the values written out. Values that are variables
    themselves are compared case by case, in evaluate()."""
    if isinstance(x, pd.Series):
        return _known(x.isin(list(values)), x)
    return pd.Series(np.nan if _gone(x) else float(x in values), index=index, dtype="float64")


def _f_range(index, x, lo, hi):
    n = _num(x)
    if not isinstance(n, pd.Series):
        n = pd.Series(n, index=index, dtype="float64")
    lo, hi = _num(lo), _num(hi)
    return _known((n >= lo) & (n <= hi), n, lo, hi)


def _f_ntile(index, x, k):
    if int(k) < 1:
        raise FormulaError("ntile() makes at least one group.")
    r = _num(_column(x)).rank(method="average")            # cases with the same value are never parted, as in SPSS
    return np.floor(r * int(k) / (r.notna().sum() + 1)) + 1


def _f_substr(index, x, start, length=None):
    start = int(start) - 1
    if start < 0:
        raise FormulaError("substr() counts letters from 1.")
    end = None if length is None else start + int(length)
    return _each_text(x, lambda v: v[start:end])


def _f_concat(index, *parts):
    out = pd.Series("", index=index, dtype="object")
    for p in parts:
        p = _text(p) if isinstance(p, pd.Series) else pd.Series("" if p is None else str(p), index=index)
        out = out + p.fillna("")
    return out


def _f_contains(index, x, part):
    if not isinstance(part, pd.Series):
        return pd.to_numeric(_each_text(x, lambda v: float(str(part).lower() in v.lower()), np.nan), errors="coerce")
    x, part = (_text(v if isinstance(v, pd.Series) else pd.Series(v, index=index, dtype="object")) for v in (x, part))
    return pd.Series([np.nan if _gone(a) or _gone(b) else float(b.lower() in a.lower()) for a, b in zip(x, part)], index=index, dtype="float64")


def _dates(index, x) -> pd.Series:
    """As dates. A number is not one: pandas would take it as so long after 1970."""
    x = x if isinstance(x, pd.Series) else pd.Series(x, index=index)
    if pd.api.types.is_numeric_dtype(x) and x.notna().any():
        raise FormulaError("There is a number where a date is needed. A variable must be read as dates first.")
    return pd.to_datetime(x, errors="coerce")


def _date_part(part):
    return lambda index, x: getattr(_dates(index, x).dt, part).astype("float64")


def _f_days_between(index, a, b):
    return (_dates(index, b) - _dates(index, a)).dt.total_seconds() / 86400


FUNCTIONS = {
    "abs": lambda i, x: np.abs(_num(x)),
    "sqrt": lambda i, x: np.sqrt(_num(x).where(_num(x) >= 0) if isinstance(x, pd.Series) else x),
    "exp": lambda i, x: np.exp(_num(x)),
    "ln": lambda i, x: np.log(_num(x).where(_num(x) > 0) if isinstance(x, pd.Series) else x),
    "log": lambda i, x: np.log(_num(x).where(_num(x) > 0) if isinstance(x, pd.Series) else x),
    "log10": lambda i, x: np.log10(_num(x).where(_num(x) > 0) if isinstance(x, pd.Series) else x),
    "round": _f_round,
    "trunc": lambda i, x: _to_whole(x, False),
    "floor": lambda i, x: np.floor(_num(x)),
    "ceil": lambda i, x: np.ceil(_num(x)),
    "mod": lambda i, x, y: np.mod(_num(x), _num(y)),
    "min": lambda i, *a: _rowwise(a, lambda f: f.min(axis=1), i),
    "max": lambda i, *a: _rowwise(a, lambda f: f.max(axis=1), i),
    "mean": lambda i, *a: _rowwise(a, lambda f: f.mean(axis=1), i),
    "sum": lambda i, *a: _rowwise(a, lambda f: f.sum(axis=1, min_count=1), i),
    "sd": lambda i, *a: _rowwise(a, lambda f: f.std(axis=1, ddof=1), i),
    "median": lambda i, *a: _rowwise(a, lambda f: f.median(axis=1), i),
    "nvalid": lambda i, *a: _answers(a, i),
    "nmiss": lambda i, *a: len(a) - _answers(a, i),
    "missing": lambda i, x: (x.isna() if isinstance(x, pd.Series) else pd.Series(_gone(x), index=i)).astype("float64"),
    "if": _f_if,
    "ifelse": _f_if,
    "any": _f_any,
    "range": _f_range,
    "zscore": lambda i, x: (_num(_column(x)) - _num(x).mean()) / _num(x).std(ddof=1),
    "rank": lambda i, x: _num(_column(x)).rank(method="average"),
    "ntile": _f_ntile,
    "lag": lambda i, x, n=1: _column(x).shift(int(n)),
    "rownum": lambda i: pd.Series(np.arange(1, len(i) + 1, dtype="float64"), index=i),
    "number": lambda i, x: _num(x) if isinstance(x, pd.Series) else pd.to_numeric(x, errors="coerce"),
    "text": lambda i, x: _text(x),
    "length": lambda i, x: _each_text(x, lambda v: float(len(v)), np.nan),
    "lower": lambda i, x: _each_text(x, str.lower),
    "upper": lambda i, x: _each_text(x, str.upper),
    "trim": lambda i, x: _each_text(x, str.strip),
    "substr": _f_substr,
    "concat": _f_concat,
    "contains": _f_contains,
    "year": _date_part("year"),
    "month": _date_part("month"),
    "day": _date_part("day"),
    "weekday": lambda i, x: _dates(i, x).dt.dayofweek.astype("float64") + 1,
    "days_between": _f_days_between,
    "uniform": lambda i, lo=0, hi=1: pd.Series(np.random.default_rng().uniform(lo, hi, len(i)), index=i),
    "normal": lambda i, mean=0, sd=1: pd.Series(np.random.default_rng().normal(mean, sd, len(i)), index=i),
}

# What the page lists under "Functions" (name, how to write it, what it does).
FUNCTION_HELP = [
    ("mean", "mean(a, b, c)", "The mean of several variables for each case, leaving out any that are missing"),
    ("sum", "sum(a, b, c)", "Their sum for each case, leaving out any that are missing"),
    ("min", "min(a, b)", "The smallest of them for each case"),
    ("max", "max(a, b)", "The largest of them for each case"),
    ("sd", "sd(a, b, c)", "Their standard deviation for each case"),
    ("nvalid", "nvalid(a, b, c)", "How many of them have an answer"),
    ("nmiss", "nmiss(a, b, c)", "How many of them are missing"),
    ("if", "if(Age >= 65, 1, 0)", "One value where the test is true, another where it is false. Missing where the test cannot be made because a value in it is missing"),
    ("any", "any(Region, 1, 3, 5)", "True where the variable is one of the values listed"),
    ("range", "range(Age, 18, 24)", "True where the variable is between the two values, ends included"),
    ("missing", "missing(Income)", "True where the variable is missing. Use it to give such cases a value: if(missing(Income), 0, Income)"),
    ("round", "round(x, 1)", "Rounded to that many decimal places"),
    ("abs", "abs(x)", "Without its sign"),
    ("sqrt", "sqrt(x)", "Square root"),
    ("ln", "ln(x)", "Natural logarithm"),
    ("log10", "log10(x)", "Logarithm to base 10"),
    ("exp", "exp(x)", "e to the power of x"),
    ("zscore", "zscore(x)", "Standardised: mean 0, standard deviation 1"),
    ("rank", "rank(x)", "Rank from smallest to largest, ties sharing the mean rank"),
    ("ntile", "ntile(x, 4)", "Which quarter (or fifth, tenth...) each case falls in; cases with the same value stay together"),
    ("lag", "lag(x)", "The value of the case before"),
    ("rownum", "rownum()", "The case's row number"),
    ("number", "number(x)", "Text turned into a number"),
    ("text", "text(x)", "A number turned into text"),
    ("concat", "concat(a, \" \", b)", "Text joined together"),
    ("substr", "substr(x, 1, 3)", "Part of a text: from a position, for a number of characters"),
    ("lower", "lower(x)", "In lower case"),
    ("upper", "upper(x)", "In capitals"),
    ("contains", "contains(x, \"risk\")", "True where the text holds those letters"),
    ("year", "year(d)", "The year of a date"),
    ("month", "month(d)", "The month of a date, 1 to 12"),
    ("days_between", "days_between(a, b)", "Days from one date to another"),
]

_BIN = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a ** b, ast.Mod: lambda a, b: a % b,
}
_CMP = {
    ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b,
}
_CONSTANTS = {"true": True, "false": False, "True": True, "False": False, "pi": np.pi}


def parse(text: str) -> ast.Expression:
    try:
        return ast.parse(normalise(text), mode="eval")
    except SyntaxError:
        raise FormulaError("That formula could not be read. Check its brackets, quotes and operators.")


def names_used(text: str) -> list[str]:
    """The variable names a formula mentions, in the order they appear."""
    tree = parse(text)
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and id(n) not in called and n.id not in _CONSTANTS and n.id not in out:
            out.append(n.id)
    return out


def functions_used(text: str) -> set[str]:
    """The functions a formula calls, in small letters however they are typed."""
    return {n.func.id.lower() for n in ast.walk(parse(text)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


def renamed(text: str, old: str, new: str) -> str:
    """The formula with one variable called something else. Text in quotes
    and a function of the same name are not that variable, so it goes by the
    words of the formula and not by its letters."""
    tokens = [t for t in tokenize.generate_tokens(io.StringIO(text).readline)]
    lines = text.splitlines(keepends=True)
    for t, after in reversed(list(zip(tokens, tokens[1:]))):
        if t.type == tokenize.NAME and t.string == old and after.string != "(":
            row, at = t.start
            lines[row - 1] = lines[row - 1][:at] + new + lines[row - 1][t.end[1]:]
    return "".join(lines)


def evaluate(text: str, df: pd.DataFrame):
    """The formula's value for every row of df: a Series."""
    tree = parse(text)
    index = df.index

    def val(node):
        if isinstance(node, ast.Expression):
            return val(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float, str, bool)) or node.value is None:
                return node.value
            raise FormulaError("Only numbers and quoted text can be written in a formula.")
        if isinstance(node, ast.Name):
            if node.id in df.columns:
                return df[node.id]
            if node.id in _CONSTANTS:
                return _CONSTANTS[node.id]
            raise FormulaError(f"There is no variable called {node.id}.")
        if isinstance(node, ast.UnaryOp):
            v = val(node.operand)
            if isinstance(node.op, ast.USub):
                return -_num(v)
            if isinstance(node.op, ast.UAdd):
                return _num(v)
            if isinstance(node.op, ast.Not):
                return 1.0 - truth(v)
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            a, b = val(node.left), val(node.right)
            if isinstance(node.op, ast.Add) and (_is_text(a) or _is_text(b)):
                return _f_concat(index, a, b)
            if isinstance(node.op, ast.Sub) and _is_date(a) and _is_date(b):
                return _f_days_between(index, b, a)
            a, b = _num(a), _num(b)
            with np.errstate(divide="ignore", invalid="ignore"):
                out = _BIN[type(node.op)](a, b)
            if isinstance(out, pd.Series):
                return out.replace([np.inf, -np.inf], np.nan)
            return np.nan if isinstance(out, complex) else out      # an even root of a number below nought
        if isinstance(node, ast.BoolOp):
            parts = [truth(val(v)) for v in node.values]
            out = parts[0]
            for p in parts[1:]:
                out = _and(out, p) if isinstance(node.op, ast.And) else _or(out, p)
            return out
        if isinstance(node, ast.Compare):
            left = val(node.left)
            out = None
            for op, right_node in zip(node.ops, node.comparators):
                if isinstance(op, (ast.In, ast.NotIn)):
                    items = [val(e) for e in (right_node.elts if isinstance(right_node, (ast.Tuple, ast.List)) else [right_node])]
                    piece = among(left, items)
                    if isinstance(op, ast.NotIn):
                        piece = 1.0 - piece
                    right = None
                else:
                    if type(op) not in _CMP:
                        raise FormulaError("That comparison is not one a formula can use.")
                    right = val(right_node)
                    piece = compare(left, right, _CMP[type(op)])
                out = piece if out is None else _and(out, piece)
                left = right
            return out
        if isinstance(node, ast.IfExp):
            return _f_if(index, truth(val(node.test)), val(node.body), val(node.orelse))
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id.lower() not in FUNCTIONS or node.keywords:
                name = node.func.id if isinstance(node.func, ast.Name) else "that"
                raise FormulaError(f"There is no function called {name}.")
            args = [val(a) for a in node.args]
            if node.func.id.lower() == "any" and len(args) > 1:
                return among(args[0], args[1:])
            if node.func.id.lower() == "range" and len(args) == 3 and _is_date(args[0]):
                return _and(compare(args[0], args[1], _CMP[ast.GtE]), compare(args[0], args[2], _CMP[ast.LtE]))
            try:
                return FUNCTIONS[node.func.id.lower()](index, *args)
            except TypeError:
                raise FormulaError(f"{node.func.id}() was given the wrong number of values.")
        raise FormulaError("A formula can hold arithmetic, comparisons, and / or / not, functions, numbers and quoted text.")

    def _is_text(v):
        return isinstance(v, str) or (isinstance(v, pd.Series) and not pd.api.types.is_numeric_dtype(v) and not pd.api.types.is_bool_dtype(v) and not pd.api.types.is_datetime64_any_dtype(v))

    def truth(v):
        return _tri(v, index)

    def among(x, values):
        """x against each value, some of which may be variables: true where
        one is the same, and missing where x is or where all of them are."""
        if not _is_date(x) and not any(isinstance(v, pd.Series) for v in values):
            return _f_any(index, x, *values)
        return pd.concat([compare(x, v, _CMP[ast.Eq]) for v in values], axis=1).max(axis=1)

    def compare(a, b, op):
        a_s = isinstance(a, pd.Series)
        b_s = isinstance(b, pd.Series)
        for when, other in ((a, b), (b, a)):
            if _is_date(when) and not _is_date(other) and (isinstance(other, (int, float)) and not _gone(other) or isinstance(other, pd.Series) and pd.api.types.is_numeric_dtype(other)):
                raise FormulaError("A date cannot be compared with a number. Write the other date in quotes, as '2024-01-31'.")
        if a_s and pd.api.types.is_datetime64_any_dtype(a) and isinstance(b, str):
            b = pd.Timestamp(b)
        if b_s and pd.api.types.is_datetime64_any_dtype(b) and isinstance(a, str):
            a = pd.Timestamp(a)
        if (a_s and _is_text(a)) or (b_s and _is_text(b)) or isinstance(a, str) or isinstance(b, str):
            a2 = _text(a) if a_s else (None if a is None else str(a))
            b2 = _text(b) if b_s else (None if b is None else str(b))
            if not a_s and not b_s:
                return pd.Series(np.nan if a2 is None or b2 is None else float(bool(op(a2, b2))), index=index, dtype="float64")
            left = a2 if a_s else pd.Series(a2, index=index, dtype="object")
            right = b2 if b_s else pd.Series(b2, index=index, dtype="object")
            ok = left.notna() & right.notna()
            out = pd.Series(np.nan, index=index, dtype="float64")
            if ok.any():
                out[ok] = [float(bool(op(x, y))) for x, y in zip(left[ok], right[ok])]
            return out
        with np.errstate(invalid="ignore"):
            out = op(a, b)
        if isinstance(out, pd.Series):
            # A comparison with a missing value is missing: neither true (so "x <> 3" does not pick up
            # the cases with no answer) nor false (so if(x = 3, 1, 0) does not call them 0).
            return _known(out.fillna(False).astype(bool), a, b)
        return pd.Series(np.nan if _gone(a) or _gone(b) else float(bool(out)), index=index, dtype="float64")

    try:
        out = val(tree)
    except FormulaError:
        raise
    except Exception as e:  # a type the operation cannot take, and the like
        raise FormulaError(f"That formula could not be worked out: {str(e)[:160]}")
    if not isinstance(out, pd.Series):
        out = pd.Series(out, index=index)
    if pd.api.types.is_float_dtype(out):    # nothing divided by nought, and no logarithm of it
        out = out.replace([np.inf, -np.inf], np.nan)
    return out


def mask(text: str, df: pd.DataFrame) -> pd.Series:
    """A formula as a yes or no for every row (Select cases). A case the
    test cannot be made for (a value in it is missing) is a no."""
    out = evaluate(text, df)
    if pd.api.types.is_bool_dtype(out):
        return out.fillna(False).astype(bool)
    return pd.to_numeric(out, errors="coerce").fillna(0) != 0
