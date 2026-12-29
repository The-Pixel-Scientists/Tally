"""Typing and pasting into the grid of cases (#401): a value past the last
variable or case makes the ones it needs, and a block copied from a
spreadsheet goes in at a cell. A column that holds nothing yet takes the kind
of what is put in it, read as a file being opened is read."""

from __future__ import annotations

import ast
import csv
import io
import operator
import re

import numpy as np
import pandas as pd

from . import amounts, textfiles
from .datasets import Problem, answers_named, guess_measure, maybe_dates, name_and_label, text_key

MOST_CELLS = 1_000_000              # more than this is a file, and is opened as one
FURTHEST = 10_000                   # how far past the last case or variable a value may be typed
OWN_NAME = re.compile(r"^var\d+$")  # a name the grid gave, which a pasted heading takes the place of
EMPTY = {"number": np.nan, "date": pd.NaT, "text": None}


def blank_file() -> pd.DataFrame:
    """What a file started empty holds: one variable and one case, both to be filled in."""
    return pd.DataFrame({"var1": [np.nan]})


def read_value(var: dict, raw):
    """What was typed, as this variable holds it. A label stands for its code."""
    kind, words = var["type"], "" if raw is None else str(raw).strip()
    if not words:
        return EMPTY[kind]
    if kind == "text":
        return str(raw)
    if kind == "date":
        day = _with_no_year(words, var) or pd.to_datetime(words, errors="coerce", dayfirst=not re.match(r"^\d{4}-", words))
        if pd.isna(day) or day.year < 1000:
            raise Problem(f"“{raw}” is not a date. Write it as 2026-12-08.")
        return day
    try:
        number = float(words)
        if np.isfinite(number):
            return number
    except ValueError:
        pass
    codes = [k for k, label in (var.get("values") or {}).items() if label.strip().casefold() == words.casefold()]
    if len(codes) == 1:
        return float(codes[0])
    number = _as_people_type(words, f"{var['name']}\n{var.get('label') or ''}".replace("_", " "))
    if number is None:
        raise Problem(f"{var['name']} holds numbers; “{raw}” is not one.")
    return number


_PLUS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_SUM_OF_FIGURES = re.compile(r"=[\d\s.+*/()-]{1,100}")
_FIGURE = re.compile(r"([-+]?) ?([£€$]?) ?([-+]?)(\d{1,3}(?:[, ]\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?|\.\d+) ?([£€$]|%|[a-z°µ][a-z°/²³.]*)?", re.I)


def _worked_out(words: str) -> float | None:
    """=12+3, typed as in a spreadsheet. Figures and the four signs alone."""
    def value(part) -> float:
        match part:
            case ast.Constant(value=int() | float()):
                return float(part.value)
            case ast.BinOp() if type(part.op) in _PLUS:
                return _PLUS[type(part.op)](value(part.left), value(part.right))
            case ast.UnaryOp(op=ast.USub()):
                return -value(part.operand)
            case ast.UnaryOp(op=ast.UAdd()):
                return value(part.operand)
        raise ValueError
    try:
        got = value(ast.parse(words[1:].strip(), mode="eval").body)
        return got if np.isfinite(got) else None
    except (SyntaxError, ValueError, ArithmeticError, RecursionError):
        return None


def _as_people_type(words: str, label: str) -> float | None:
    """1,204, £5, 12%, 12,5 and =2*3 as numbers, 5 kg where the heading says
    kg, and n/a as nothing. None for what is no number."""
    from .quality import NO_ANSWER_TEXT, can_be_none

    if words.startswith("="):
        if _SUM_OF_FIGURES.fullmatch(words):
            return _worked_out(words)
        raise Problem("Tally keeps no formulas in its cells. Averages and totals are under Analyse, and Change, Compute a variable works one variable out from others.")
    if (said := text_key(words)) in ("none", "nil"):
        if can_be_none(label):
            return 0.0
        raise Problem(f"Type 0 if “{words}” means nought, or leave the cell empty if there is no answer.")
    if said in NO_ANSWER_TEXT:
        return np.nan
    m = _FIGURE.fullmatch(re.sub(r"[\s\u00a0\u202f]+", " ", amounts.with_signs(words)).replace("\u2212", "-"))
    if not m or m[1] and m[3]:
        return None
    money, unit = m[2] or (m[5] if m[5] in ("£", "€", "$") else ""), m[5] if m[5] not in (None, "%", "£", "€", "$") else ""
    if money and (told := re.search(r"[£€$]", label)) and told[0] != money or unit and not re.search(rf"(?<![a-z]){re.escape(unit)}(?![a-z])", label, re.I):
        return None
    figure = m[4]
    figure = figure.replace(",", ".") if re.fullmatch(r"\d+,(?:\d{1,2}|\d{4,})", figure) else re.sub(r"[, ]", "", figure)
    return -float(figure) if "-" in (m[1], m[3]) else float(figure)


def _with_no_year(words: str, var: dict) -> pd.Timestamp | None:
    """5 May or 5/6 beside dates that have a year: the one that is nearest to the latest of them."""
    read = textfiles.day_of_no_year(words)
    if not read:
        return None
    latest = pd.to_datetime((var.get("stats") or {}).get("max"), errors="coerce")
    latest = pd.Timestamp.now().normalize() if latest is None or pd.isna(latest) else latest
    days = []
    for year in (latest.year - 1, latest.year, latest.year + 1):
        try:
            days.append(pd.Timestamp(year, *read))
        except ValueError:                  # 29 February
            continue
    return min(days, key=lambda d: abs(d - latest), default=None)


def cells_of(text: str) -> list[list[str]]:
    """A block copied from a spreadsheet: a tab between cells, a line to a
    row, quotation marks round a cell with either inside it."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text[:-1] if text.endswith("\n") else text
    return [row or [""] for row in csv.reader(io.StringIO(text, newline=""), delimiter="\t")] if text.strip() else []


def _named(rows: list[list[str]], width: int) -> bool:
    """Whether the first row names the columns: words, no two alike, that
    stand over numbers or dates, or over answers given again and again."""
    heads, below = [c.strip() for c in rows[0]], rows[1:]
    if not below or len(heads) < width or not all(textfiles._is_word(h) for h in heads) or len({h.casefold() for h in heads}) < width:
        return False
    for j, head in enumerate(heads):
        under = [r[j].strip() for r in below if j < len(r) and r[j].strip()]
        if under and not any(textfiles._is_word(c) for c in under):
            return True
        if len(set(under)) < len(under) and head not in under:
            return True
    return False


def _free(var: dict, column: pd.Series) -> bool:
    """A variable that holds nothing and says nothing of what it will hold."""
    return var["type"] == "number" and not any(var.get(k) for k in ("values", "missing", "missing_range")) and bool(column.isna().all())


def _read(values: list[str]) -> tuple[pd.Series, dict]:
    """A column of typed values and what is known of it, as if read from a file."""
    typed = io.StringIO(newline="")
    write = csv.writer(typed, delimiter="\t", lineterminator="\n")
    write.writerow(["case", "value"])
    write.writerows([i, v] for i, v in enumerate(values, 1))
    table = textfiles.look_at_text(typed.getvalue(), laid_out=False)
    got = maybe_dates(table.read())["value"].reset_index(drop=True)
    if pd.api.types.is_bool_dtype(got):         # TRUE and FALSE: as numbers, which can be missing in the other cases
        got = got.astype("float64")
    return got, dict(table.known.get("value") or {})


def _new_names(taken: set[str], how_many: int) -> list[str]:
    """var1, var2 and so on, but for those there are."""
    held, names, n = {t.lower() for t in taken}, [], 0
    while len(names) < how_many:
        n += 1
        if f"var{n}" not in held:
            names.append(f"var{n}")
    return names


def widened(df: pd.DataFrame, width: int) -> pd.DataFrame:
    """The table with empty variables after its own, up to this many."""
    new = _new_names(set(df.columns), width - len(df.columns))
    return pd.concat([df, pd.DataFrame(np.nan, index=df.index, columns=new)], axis=1) if new else df


def put(meta: dict, df: pd.DataFrame, at: dict, rows: list[list[str]], pasted: bool) -> dict:
    """Rows of typed cells, from a case and a variable (both counted from 0)."""
    from .transforms import _plural

    row, first = at.get("row"), at.get("column")
    if not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in (row, first)) or row > len(df) + FURTHEST or first > len(df.columns) + FURTHEST // 10:
        raise Problem("That cell is not in this file.")
    width = max((len(r) for r in rows), default=0)
    if not width or not any(c.strip() for r in rows for c in r):
        raise Problem("There is nothing on the clipboard to paste.")
    if len(rows) * width > MOST_CELLS:
        raise Problem(f"That is {len(rows) * width:,} cells. Save it as a file and open that, or add it with Change, Add another file.")
    info = {v["name"]: v for v in meta["variables"]}
    here = list(df.columns)
    had = len(df)
    free = {n for n in here[first:first + width] if _free(info[n], df[n])}
    heads = None
    if pasted and row == 0 and len(free) == len(here[first:first + width]) and _named(rows, width):
        heads, rows = [h.strip() for h in rows[0]], rows[1:]
    if row + len(rows) > had:
        df = df.reset_index(drop=True).reindex(range(row + len(rows)))
    taken = {n.lower() for i, n in enumerate(here) if not (heads and first <= i < first + width and OWN_NAME.match(n))}
    known, columns = {}, {c: df[c] for c in here}
    for name in _new_names(taken | set(here), first + width - len(here)):       # the new variables, and any passed over to get to them
        columns[name] = pd.Series(np.nan, index=df.index)
    order, renamed = list(columns), {}
    for j, name in enumerate(order[first:first + width]):
        values = [r[j] if j < len(r) else "" for r in rows]
        column = columns[name]
        if name not in info or name in free:
            got, told = _read(values)
            filled = pd.Series(EMPTY["date" if pd.api.types.is_datetime64_any_dtype(got) else "number" if pd.api.types.is_numeric_dtype(got) else "text"], index=df.index, dtype=got.dtype)
            filled.iloc[row:row + len(rows)] = got.to_numpy()
            old = info.get(name) or {}
            known[name] = {**{k: old[k] for k in ("label",) if old.get(k)}, **told}
            if old and old["measure"] != _guess(old, column) and not (old["measure"] == "scale" and not pd.api.types.is_numeric_dtype(got)):
                known[name]["measure"] = old["measure"]         # chosen before anything was typed
            if heads and (name not in info or OWN_NAME.match(name)):
                renamed[name], label = name_and_label(heads[j], taken)
                if label:
                    known[name]["label"] = label
                known[renamed[name]] = known.pop(name)
        else:
            var = info[name]
            seen: dict[str, object] = {}
            for at_, v in enumerate(values):
                if v not in seen:
                    try:
                        seen[v] = read_value(var, v)
                    except Problem as e:
                        raise Problem(f"Case {row + at_ + 1:,}: {e}" if pasted else str(e)) from None
            filled = column.copy() if var["type"] != "text" else column.astype(object)
            filled.iloc[row:row + len(rows)] = [seen[v] for v in values]
            # A variable filled in here a value at a time was first judged on its first answers alone.
            if (meta.get("source") or {}).get("kind") == "blank" and var["measure"] == _guess(var, column):
                known[name] = {k: v for k, v in var.items() if k != "measure"}
        columns[name] = filled
    out = pd.DataFrame(columns, index=df.index).rename(columns=renamed)
    added = [_plural(len(out) - had, "case")] * (len(out) > had) + [_plural(len(order) - len(here), "variable")] * (len(order) > len(here))
    made = f" {' and '.join(added)} added." if added else ""
    if not pasted:
        return {"df": out, "known": known, "say": (made or " 1 value changed.").strip()}
    say = f"Pasted {_plural(len(rows), 'row')} of {_plural(width, 'column')}." + made + (" The first row gave the names." if heads else "")
    return {"df": out, "known": known, "say": say}


def _guess(var: dict, column: pd.Series) -> str:
    return guess_measure(column, var["type"], answers_named(var), said=f"{var['name']}\n{var.get('label') or ''}")
