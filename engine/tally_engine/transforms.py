"""Changes to a file: Compute, Recode, Select cases, Weight, Split, Sort and
the rest of the Data and Transform menus.

Each is a function taking the file's description (meta), its data (a
DataFrame, or None for the ones that only change the description) and the
person's choices, and returning what to save. apply() is the one way in: it
reads the file, runs the change, saves it (keeping the state before for
"Undo") and returns the new description. A few make a new file instead
(aggregate, restructure) and say so by returning {"new_file": ...}.
"""

from __future__ import annotations

import collections
import copy
import re
import secrets

import numpy as np
import pandas as pd

from . import amounts, beginnings, cells, chosen, counted, dated, duck, expiry, first_row, later, meters, once_each, one_choice, opentext, personal, published, register, repeats, same_words, studies, survey, syntax, textfiles, ticks, waves, worked_out
from .datasets import BASES, MEASURES, MOST_MISSING, NAME_RE, Problem, apply_missing, best_spelling, clean_folder, clean_name, code_key, count_answers, json_value, missing_codes as missing_codes_of, missing_mask, name_and_label, safe_var_name, plain_letters
from .expressions import FormulaError, evaluate, functions_used, mask as formula_mask, names_used, renamed
from .procedures import MOST_COUNTED, design_of_file
from .quality import NO_ANSWER_TEXT, OF_AGE, as_amounts, empty_cases, nil_is_nought, none_is_nought, or_more, past_limits, text_key, to_numbers, words_for_nought, words_that_tell
from .ratings import as_asked, grades, in_order, months
from .worded import names_for, number_and_word


def _name(raw, taken: set[str] | None = None, what: str = "name") -> str:
    name = str(raw or "").strip()
    if not NAME_RE.match(name):
        raise Problem(f"A variable {what} starts with a letter and holds only letters, numbers and underscores (up to 64 characters).")
    if name.lower() in ("and", "or", "not", "if", "in", "true", "false", "missing"):
        raise Problem(f"{name} is a word formulas use, so a variable cannot be called that.")
    if taken is not None and name.lower() in {t.lower() for t in taken}:
        raise Problem(f"There is already a variable called {name}.")
    return name


def _vars(meta) -> dict:
    return {v["name"]: v for v in meta["variables"]}


def _need(meta, names) -> list[str]:
    """The variables chosen, each once, all of them in this file."""
    known = _vars(meta)
    names = [names] if isinstance(names, str) else list(names or [])
    for n in names:
        if not isinstance(n, str) or n not in known:
            raise Problem(f"There is no variable called {n} in this file.")
    return list(dict.fromkeys(names))


def _one(meta, name, ask: str = "Choose a variable.") -> str:
    """The one variable a change is about."""
    names = _need(meta, name)
    if len(names) != 1:
        raise Problem(ask)
    return names[0]


def _apart(first: list[str], second: list[str], one: str, other: str) -> None:
    """No variable in two boxes that cannot share one."""
    for n in first:
        if n in second:
            raise Problem(f"{n} is chosen both as {one} and as {other}. Take it out of one of them.")


def _value(raw):
    """A value typed into a dialog: a number if it reads as one."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    if s == "":
        return None
    try:
        return float(s) if np.isfinite(float(s)) else s          # "nan" and "inf" are words here
    except ValueError:
        return s


def _number(raw, ask: str) -> float:
    """A number the change needs, or `ask` in words."""
    v = _value(raw)
    if not isinstance(v, float) or not np.isfinite(v):
        raise Problem(ask)
    return v


# ---------------------------------------------------------------- changes that keep the same file

def compute(meta, df, o):
    """target = formula, optionally only where a condition holds."""
    names = set(df.columns)
    target = str(o.get("target") or "").strip()
    new = target not in names
    target = _name(target, None)
    try:
        value = evaluate(o.get("expr"), apply_missing(df, meta))
        if o.get("if"):
            cond = formula_mask(o["if"], apply_missing(df, meta))
            old = df[target] if not new else pd.Series(np.nan, index=df.index)
            if pd.api.types.is_bool_dtype(value):
                value = value.astype("float64")
            value = value.where(cond, old)
    except FormulaError as e:
        raise Problem(str(e))
    yes_no = pd.api.types.is_bool_dtype(value) or chosen.is_condition(o.get("expr"))
    if pd.api.types.is_bool_dtype(value):
        value = value.astype("float64")
    df = df.copy()
    df[target] = value.to_numpy() if hasattr(value, "to_numpy") else value
    known = {}
    if new or o.get("label"):
        known[target] = {"label": clean_name(o.get("label") or "", 400) or (((yes_no and chosen.in_words(o.get("expr"), meta["variables"])) or f"{o.get('expr')}")[:200] if new else _vars(meta).get(target, {}).get("label", ""))}
        if new and yes_no and not o.get("if"):               # "Aged 50 or more is Yes", and not is 1
            known[target] |= {"values": {"1": "Yes", "0": "No"}, "measure": "nominal"}
        if not new:
            known[target] = {**_vars(meta)[target], **known[target]}
    return {"df": df, "known": known, "say": f"{target} {'made' if new else 'changed'}." + _compute_said(meta, o, target, value, None if new or not o.get("if") else cond)}


# Functions that compare a case with all the others, and the change that does the same for the cases in use
PASSING = "tally_moving_"         # names that variables pass through as they change places (syntax.rename)
WHOLE_FILE = {"zscore": "Standardise", "rank": "Rank cases", "ntile": "Cut into bands"}


def _compute_said(meta: dict, o: dict, target: str, value, cond) -> str:
    """What the person may not expect of a computed variable: labels that
    said what the old values meant, new values that land on a missing code,
    and functions that look at every case whatever the filter says."""
    said = ""
    var = _vars(meta).get(target)
    if var and var["type"] == "number" and (var.get("values") or var.get("missing") or var.get("missing_range")):
        if isinstance(value, pd.Series) and pd.api.types.is_numeric_dtype(value):
            lands = missing_mask(value, var)
            lands = int((lands & cond if cond is not None else lands).sum())
            if lands:
                said += f" {_cases(lands)} now {'has' if lands == 1 else 'have'} a value that is marked as missing in {target}."
        if var.get("values"):
            said += f" It still has the value labels it had, so check they fit the new values."
    called = functions_used(str(o.get("expr"))) | (functions_used(str(o["if"])) if o.get("if") else set())
    used = [f for f in WHOLE_FILE if f in called]
    left = " and ".join((["the filter"] if (meta.get("filter") or {}).get("expr") else []) + (["the weight"] if meta.get("weight") else []))
    if used and left:
        said += f" {used[0]}() looks at every case and leaves {left} aside; {WHOLE_FILE[used[0]]} goes by {'them' if ' and ' in left else 'it'}."
    return said


class Rule:
    """One recode rule, read once and checked against a variable's kind.
    An exact old value of a text variable is the text as typed ("01" is not
    "1"), unless no case has that text and it reads as a number."""

    def __init__(self, raw: dict, n: str, kind: str):
        frm, self.to = raw.get("from"), raw.get("to")
        self.kind, self.lo, self.hi, self.typed = frm if frm in ("else", "missing") else "value", None, None, frm
        if isinstance(frm, dict):
            self.kind = "range"
            lo, hi = _value(frm.get("lo")), _value(frm.get("hi"))
            if isinstance(lo, str) or isinstance(hi, str):
                raise Problem(f"A range runs between two numbers, and “{lo if isinstance(lo, str) else hi}” is not one.")
            self.lo, self.hi = -np.inf if lo is None else lo, np.inf if hi is None else hi
            if self.lo > self.hi:
                raise Problem(f"A range runs from the lower number to the higher, and {code_key(lo)} is higher than {code_key(hi)}.")
        if self.kind in ("value", "range") and kind == "date":
            raise Problem(f"{n} holds dates, and a recode changes numbers or text. Make a number from it first with Compute, such as year({n}).")
        if self.kind == "value" and kind == "number" and not isinstance(_value(frm), float):
            raise Problem(f"{n} holds numbers, and “{frm}” is not one. Give each old value a rule of its own, or a range such as 18-24.")

    @property
    def new(self) -> bool:
        """Whether the rule gives a value of its own, not a blank or the old one."""
        return self.to not in ("copy", "missing")

    def hits(self, values: pd.Series, gone: pd.Series) -> pd.Series:
        if self.kind == "else":
            return pd.Series(True, index=values.index)
        if self.kind == "missing":
            return gone
        if self.kind == "range":
            num = pd.to_numeric(values, errors="coerce")
            return (num >= self.lo) & (num <= self.hi) & ~gone
        return _holds(values, self.typed)

    def said(self) -> str:
        """The rule's old value in words, for a rule that met no case."""
        if self.kind == "range":
            return f"{code_key(self.lo)} or more" if np.isinf(self.hi) else f"{code_key(self.hi)} or less" if np.isinf(self.lo) else f"a value from {code_key(self.lo)} to {code_key(self.hi)}"
        return _typed(self.typed)


def _typed(raw) -> str:
    """A value as the person typed it."""
    return code_key(raw) if isinstance(raw, (int, float)) else str(raw).strip()


def _holds(values: pd.Series, raw) -> pd.Series:
    """Where a column holds a value typed into a dialog."""
    v = _value(raw)
    if pd.api.types.is_numeric_dtype(values):
        return values == v if isinstance(v, float) else pd.Series(False, index=values.index)
    same = values.eq(_typed(raw)).fillna(False).astype(bool)
    if not same.any() and isinstance(v, float):
        same = pd.to_numeric(values, errors="coerce") == v
    return same


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def _cases(n: int) -> str:
    return _plural(n, "case")


def _recoded(n: str, src: pd.Series, var: dict, raw: list, same: bool) -> dict:
    """One variable recoded. The rules are worked out on its different
    values and labelled codes, not case by case: that also tells which old
    codes each new one holds, so labels and missing marks go with them."""
    rules = [Rule(r, n, var["type"]) for r in raw]
    text = var["type"] == "text" and (same or any(r.to == "copy" for r in rules)) or any(r.new and not isinstance(_value(r.to), float) for r in rules)
    if var["type"] == "date" and any(r.new for r in rules) and (same or any(r.to == "copy" for r in rules)):
        raise Problem(f"{n} holds dates, so its new values cannot be dates in some cases and something else in others.")
    at, seen = pd.factorize(src)
    labels = {k: v for k, v in (var.get("values") or {}).items() if v}
    have = {code_key(v) for v in seen}
    spare = [k for k in labels if k not in have]                     # labelled codes no case has
    if var["type"] == "number":
        spare = [v for v in (_value(k) for k in spare) if isinstance(v, float)]
    old = pd.Series(list(seen) + (spare if var["type"] != "date" else []) + [None], dtype=src.dtype if var["type"] != "text" else "object")
    found = np.where(at < 0, len(old) - 1, at)
    cases = np.bincount(found, minlength=len(old))
    marked = missing_mask(old, var)
    gone = marked | old.isna()
    which = pd.Series(-1, index=old.index)
    for i, r in enumerate(rules):
        which = which.where(~(r.hits(old, gone) & (which < 0)), i)

    # the new values, one rule at a time
    kept = old.map(lambda v: None if pd.isna(v) else code_key(v)).astype("object") if text and var["type"] == "number" else old
    blank = pd.Series([None] * len(old), dtype="object" if text else old.dtype if var["type"] == "date" and not any(r.new for r in rules) else "float64")
    new = kept.copy() if same else blank
    for i, r in enumerate(rules):
        new = new.where(which != i, blank if r.to == "missing" else kept if r.to == "copy" else _typed(r.to) if text else _value(r.to))
    out = new.take(found).set_axis(src.index)

    # what each new value holds that had a label or was marked as missing: the labels, and the marks of those copied
    of_old = old.map(lambda v: "" if pd.isna(v) else code_key(v)) if labels or marked.any() else pd.Series("", index=old.index)
    telling = (of_old.isin(list(labels)) | marked) & new.notna()
    values, wider, missing = {}, [], []
    held = new[new.isin(list(new[telling].unique())) & (old.notna() | (cases > 0))]
    copied = pd.Series([r < 0 or rules[r].to == "copy" for r in which], index=which.index) & marked if telling.any() else marked
    for value, group in held.groupby(held, sort=False):
        key, codes = code_key(value), of_old[group.index]
        named = list(dict.fromkeys(labels[c] for c in codes if c in labels))
        if named and len(named) <= 3 and codes.isin(list(labels)).all():
            values[key] = clean_name(" or ".join(named), 200)
        elif same and key in labels and (codes == key).any():
            values[key] = labels[key]
            wider.append(key)
        if copied[group.index].any():
            missing.append(value)
    count = lambda where: int(cases[np.asarray(where, dtype=bool)].sum())
    given = which.isin([i for i, r in enumerate(rules) if r.new])
    alone = which.isin([i for i, r in enumerate(rules) if r.new and r.kind == "else"]) & gone
    onto = given & ~gone & missing_mask(new, {**var, "type": "text" if text else "number"}) if same and var["type"] != "date" else gone & False
    # marked codes given a value that is not marked: a rule for "missing" asks for that, one for 99 may not
    loose = given & marked & which.isin([i for i, r in enumerate(rules) if r.kind == "value"]) & ~new.isin(missing)
    if same and var["type"] != "date":
        loose &= ~missing_mask(new, {**var, "type": "text" if text else "number"})
    return {
        "values": out, "labels": values, "missing": missing, "wider": wider, "was": labels, "loose": count(loose),
        "unmet": [r.said() for i, r in enumerate(rules) if r.kind in ("value", "range") and not count(which == i)],
        "unruled": 0 if same else count((which < 0) & ~gone),
        "else": (count(alone), _typed(rules[int(which[alone].iloc[0])].to) if alone.any() else ""),
        "onto": count(onto),
    }


def recode(meta, df, o):
    """Old values to new ones, into the same variables or new ones.
    rules: [{"from": value | {"lo":, "hi":} | "missing" | "else", "to": value | "missing" | "copy"}]

    A code's label goes where the code goes, and a marked code that is
    copied stays marked. What a rule took in that the person may not have
    meant, or did not take in at all, is said."""
    names = _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose at least one variable to recode.")
    rules = o.get("rules") or []
    if not rules:
        raise Problem("Add at least one rule: an old value and its new value.")
    into = o.get("into") or []
    if into and len(into) != len(names):
        raise Problem("Give a new name for each variable.")
    taken = set(df.columns)
    known, out = {}, df.copy()
    info = _vars(meta)
    new_labels = {_typed(k): clean_name(v, 200) for k, v in (o.get("value_labels") or {}).items() if clean_name(v, 200)}
    done = {}
    for i, n in enumerate(names):
        got = _recoded(n, df[n], info[n], rules, not into)
        labels = {**got["labels"], **new_labels}
        if not into:
            out[n], done[n] = got["values"], got
            known[n] = {**info[n], "values": _in_order(labels)}
            if info[n]["type"] == "number" and out[n].dtype == "object":        # now text, which has no range of missing numbers
                known[n]["missing"] = _marked_codes(df[n], info[n])
        else:
            name = _name(into[i], taken)
            taken.add(name)
            out[name], done[name] = got["values"], got
            known[name] = {"label": clean_name(dict(enumerate(o.get("labels") or [])).get(i) or f"{info[n].get('label') or n} (recoded)", 400), "values": _in_order(labels), "missing": got["missing"][:MOST_MISSING]}
            if info[n].get("measure") == "nominal" and any(r.get("to") == "copy" for r in rules if isinstance(r, dict)):         # some groups put together are groups still
                known[name]["measure"] = "nominal"
    return {"df": out, "known": known, "say": " ".join([f"{_plural(len(names), 'variable')} recoded."] + _recode_said(done, new_labels, not into))}


def _marked_codes(s: pd.Series, var: dict) -> list:
    """A variable's missing codes one by one, those its range covers too."""
    inside = pd.unique(s[missing_mask(s, var)]) if var.get("missing_range") else []
    return list(dict.fromkeys(list(var.get("missing") or []) + [code_key(v) for v in inside]))[:MOST_MISSING]


def _in_order(labels: dict) -> dict:
    return dict(sorted(labels.items(), key=lambda kv: (isinstance(_value(kv[0]), str), _value(kv[0]))))


def _recode_said(done: dict, given: dict, same: bool) -> list[str]:
    """What a recode did that the person may not expect."""
    said = []
    unmet = [w for w in dict.fromkeys(next(iter(done.values()))["unmet"]) if all(w in d["unmet"] for d in done.values())]
    if unmet:
        said.append(f"No case has {_listed(unmet, 'or')}, so {'that rule' if len(unmet) == 1 else 'those rules'} changed nothing.")
    for n, d in done.items():
        if d["unruled"]:
            said.append(f"{_plural(d['unruled'], 'answer')} in {n} {'fits' if d['unruled'] == 1 else 'fit'} no rule and {'is' if d['unruled'] == 1 else 'are'} now blank.")
        blanks, to = d["else"]
        if blanks:
            said.append(f"“else” took in the {_cases(blanks)} with no answer too, now {to} in {n}. To keep them out, put a rule from missing to missing above it.")
        if d["loose"]:
            one = d["loose"] == 1
            said.append(f"{_cases(d['loose'])} marked as missing before now {'counts as an answer' if one else 'count as answers'} in {n}. If {'it' if one else 'they'} should not, mark the new value as missing too.")
        if d["onto"]:
            said.append(f"{_cases(d['onto'])} in {n} now {'has' if d['onto'] == 1 else 'have'} a value that is marked as missing.")
        moved = [k for k, v in d["labels"].items() if same and k not in given and d["was"].get(k) != v]
        if moved:
            said.append(f"The labels of {n} went with their codes: " + ", ".join(f"{k} is now “{d['labels'][k]}”" for k in moved[:3]) + (f" and {len(moved) - 3} more" if len(moved) > 3 else "") + ".")
        wider = [k for k in d["wider"] if k not in given]
        if wider:
            said.append(f"{_listed([f'{k} (“{d['labels'][k]}”)' for k in wider], 'and')} in {n} now {'holds' if len(wider) == 1 else 'hold'} other values too, so check {'its label' if len(wider) == 1 else 'their labels'}.")
    if len(said) > 6:                       # many variables at once: the rest is seen in each one's frequencies
        said = said[:6] + ["Check the others with Frequencies."]
    return said


def _listed(items: list[str], word: str) -> str:
    items = items[:5] + [f"{len(items) - 5} more"] if len(items) > 6 else items
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}"


_ITS_NUMBER = re.compile(r"(\d{1,3})(?:\s*[-\u2013\u2014.:)=(\[]\s*(?=[^\W\d]).*)?")


def _own_numbers(steps: list[str]) -> list[float] | None:
    """0, 5, 7 and 10 of 0 - Not at all likely, 5, 7 and 10 - Extremely
    likely, which are the scores people gave: nobody's 5 is to become a 2 as
    no one chose 1 to 4. None where the numbers do not run up with the answers."""
    found = [_ITS_NUMBER.fullmatch(s) for s in steps]
    if len(steps) < 2 or not all(found):
        return None
    own = [float(m[1]) for m in found]
    return own if all(a < b for a, b in zip(own, own[1:])) else None


def autorecode(meta, df, o):
    """Text, or numbers with gaps, into the codes 1, 2, 3... with the old
    values as labels: in new variables, or (replace) in place of the words.
    Answers in words are numbered in the order they run in where the words
    say it (ratings.py), and questions with the same answers get the same
    codes, whichever of them each happens to hold. Values marked as missing
    come last and stay marked, as in SPSS, and so do answers that are no
    answer to a rating, such as "Don't know"."""
    names = _need(meta, o.get("vars") or o.get("var") or [])
    if not names:
        raise Problem("Choose a variable.")
    info, taken = _vars(meta), {c.lower() for c in df.columns}
    replace = bool(o.get("replace"))
    if replace:
        _free_to_replace(meta, names)
        into = {n: n for n in names}
    elif len(names) == 1 and str(o.get("into") or "").strip():
        into = {names[0]: _name(o.get("into"), set(df.columns))}
    else:
        ending = str(o.get("ending") or "_n").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{1,20}", ending):
            raise Problem("The ending holds only letters, numbers and underscores, such as _n.")
        into = {n: safe_var_name(f"{n}{ending}", taken) for n in names}

    held, marked, scales = {}, {}, []
    for n in names:
        held[n] = pd.unique(df[n].dropna()).tolist()
        marked[n] = set(pd.unique(df[n][missing_mask(df[n], info[n])]))

    def words(n):                           # what each value says: its label, or itself
        labels = info[n].get("values") or {}
        return {v: str(labels.get(code_key(v)) or code_key(v)) for v in held[n] if v not in marked[n]}

    asked = lambda n: f"{info[n].get('label') or ''} {n}"
    said_order = lambda said, asked: in_order(tuple(said)) or grades(tuple(said), asked) if len(said) else None
    alone = []
    for n in names:                         # those whose own answers say the order go first, and the others join them where they can
        if info[n]["type"] != "text":
            continue
        said = set(words(n).values())
        (scales.append({"vars": [n], "words": said}) if said_order(said, asked(n)) else alone.append(n))
    together = []
    for g in scales:
        for t in together:
            if (both := said_order(t["words"] | g["words"], asked(g["vars"][0]))) and len({as_asked(both, asked(x["vars"][0])).steps for x in (t, g)}) == 1:           # Difficulty and Ease are numbered from different ends
                t["vars"], t["words"] = t["vars"] + g["vars"], t["words"] | g["words"]
                break
        else:
            together.append(g)
    for n in alone:
        said = set(words(n).values())
        for t in together:
            if said and (both := said_order(t["words"] | said, asked(n))) and as_asked(both, asked(n)).steps == as_asked(both, asked(t["vars"][0])).steps:
                t["vars"], t["words"] = t["vars"] + [n], t["words"] | said
                break

    out, known, say, unsaid, beside, listed = df.copy(), {}, [], [], [], []
    ordered = {n: t for t in together for n in t["vars"]}
    for t in together:
        order = as_asked(said_order(t["words"], asked(t["vars"][0])), asked(t["vars"][0]))
        steps = list(dict.fromkeys(text_key(w) for w in order.steps))
        t["codes"] = {k: float(i + 1) for i, k in enumerate(steps + [k for k in dict.fromkeys(text_key(w) for w in order.beside) if k not in steps])}
        t["steps"], t["listed"], t["scored"] = len(steps), order.listed, False
        if own := _own_numbers(steps):
            t["codes"] = dict(zip(steps, own)) | {k: own[-1] + i + 1 for i, k in enumerate(k for k in t["codes"] if k not in steps)}
            t["steps"], t["scored"] = own[-1], own[-1] >= 7 and sum(s.isdigit() for s in steps) >= len(steps) / 2
        spelt = pd.concat([df[n].map(words(n)) for n in t["vars"]]).dropna().value_counts()
        t["label"] = {}
        for w in sorted(spelt.index, key=lambda w: (-spelt[w], w)):
            t["label"].setdefault(text_key(w), " ".join(w.split()))
        ends = [(int(t["codes"][k]), t["label"][k]) for k in (steps[0], steps[-1])]
        made = [into[n] for n in t["vars"]]
        listed += made if order.listed else []
        say.append(f"{_listed(made, 'and') if len(made) < 4 and sum(map(len, made)) <= 60 else f'{len(made)} variables'} {'is' if len(made) == 1 else 'are'} numbered from {ends[0][0]} ({ends[0][1]}) to {ends[1][0]} ({ends[1][1]}).")
        beside += [t["label"][text_key(w)] for w in order.beside]
    for n in names:
        var, t = info[n], ordered.get(n)
        if t:
            said = words(n)
            mapping = {v: t["codes"][text_key(w)] for v, w in said.items()}
            gone = [c for c in t["codes"].values() if c > t["steps"] and c in mapping.values()]
            labels = {code_key(c): t["label"][k] for k, c in t["codes"].items() if (c <= t["steps"] or c in gone) and not (t["scored"] and k.isdigit())}
            more = int(max(t["codes"].values()))
        else:
            said = sorted((v for v in held[n] if v not in marked[n]), key=lambda v: (str(type(v)), v))
            mapping = {v: float(i + 1) for i, v in enumerate(said)}
            old = var.get("values") or {}
            labels, gone, more = {code_key(c): old.get(code_key(v), code_key(v)) for v, c in mapping.items()}, [], len(mapping)
            if var["type"] == "text" and len(said) > 1:
                unsaid.append(into[n])
        for i, v in enumerate(sorted(marked[n], key=lambda v: (str(type(v)), v))):
            mapping[v] = float(more + i + 1)
            labels[code_key(mapping[v])] = (var.get("values") or {}).get(code_key(v), code_key(v))
            gone.append(mapping[v])
        out[into[n]] = df[n].map(mapping).astype("float64")
        fresh = {"values": labels, "numbered": {code_key(c): t["label"][k] for k, c in t["codes"].items() if c <= t["steps"]} | labels if t else dict(labels), "measure": "scale" if t and t["scored"] else "ordinal" if t and not t["listed"] else "nominal", "missing": gone[:MOST_MISSING]}
        if replace:
            known[n] = {**{k: v for k, v in var.items() if k not in ("missing_range", "decimals")}, "type": "number", **fresh}
        else:
            known[into[n]] = {"label": var.get("label") or n, **fresh}
        if not t:
            say.append(f"{into[n]} {'has' if replace else 'made with'} {len(mapping)} code{'' if len(mapping) == 1 else 's'}.")
    if listed:
        say.append(f"The numbers in front of the answers in {_listed(listed, 'and')} may only number a list, so an average of the codes means nothing. If they do run from low to high, set the measurement level to say so.")
    if unsaid:
        say.append(f"The words in {_listed(unsaid, 'and')} do not say which is lowest, so they are numbered as in the alphabet, and an average of the codes means nothing.")
    if beside:
        beside = list(dict.fromkeys(beside))
        say.append(f"{_listed([f'“{w}”' for w in beside], 'and')} {'comes' if len(beside) == 1 else 'come'} last and {'counts' if len(beside) == 1 else 'count'} as no answer.")
    return {"df": out, "known": known, "say": " ".join(say)}


def _free_to_replace(meta, names: list[str]) -> None:
    """Refuses words that something else in the file goes by."""
    try:
        by = names_used((meta.get("filter") or {}).get("expr") or "")
    except FormulaError:
        by = []
    for n in names:
        if n in by:
            raise Problem(f"The filter goes by the words in {n}. Turn it off first, or make a new variable.")
        inside = next((s["name"] for s in meta.get("sets") or [] if n in s["vars"]), None)
        if inside:
            raise Problem(f"{n} is part of the multiple response set {inside}. Make a new variable, or take it out of the set first.")
        if _vars(meta)[n]["type"] != "text":
            raise Problem(f"{n} holds {'dates' if _vars(meta)[n]['type'] == 'date' else 'numbers'} already. Only words are numbered in place.")


def bins(meta, df, o):
    """A scale variable cut into bands (Visual binning)."""
    n = _one(meta, o.get("var"))
    name = _name(o.get("into"), set(df.columns))
    var = _vars(meta)[n]
    if var["type"] != "number":
        raise Problem("Only a number can be cut into bands.")
    x = df[n].mask(missing_mask(df[n], var))
    method = o.get("method") or ("cutpoints" if o.get("cuts") else "quantiles")
    if method not in ("cutpoints", "equal_width", "quantiles"):
        raise Problem("Bands are of equal size, of equal width, or cut where you say.")
    said = ""
    if method == "cutpoints":
        cuts = sorted({_number(c, f"“{c}” is not a number, so it cannot be a cut point.") for c in (o.get("cuts") or []) if str(c).strip() != ""})
        if not cuts:
            raise Problem("Type at least one cut point.")
        edges = [-np.inf] + cuts + [np.inf]
    else:
        k = int(_number(o.get("n") or 4, "Choose between 2 and 20 bands."))
        if not 2 <= k <= 20:
            raise Problem("Choose between 2 and 20 bands.")
        use = _in_use(meta, df)
        have = use.keep & x.notna()
        if not have.any():
            raise Problem(f"{n} has no valid values to cut into bands.")
        seen = x[have].to_numpy(dtype="float64")
        at = np.linspace(0, 1, k + 1)[1:-1]
        if method == "equal_width":
            inner = seen.min() + at * (seen.max() - seen.min())
        else:
            inner = np.array([_quantile(seen, use, have, q) for q in at])
        for d in range(4):                                  # values with no more than d decimals have their cut points there too: 3 or less, not 3.5 or less
            if np.array_equal(np.round(seen, d), seen):
                inner = np.round(np.floor(np.round(inner * 10 ** d, 6)) / 10 ** d, d)
                break
        inner = np.unique(inner[inner < seen.max()])        # a cut at the top would leave a band with no one in it
        if method == "quantiles":                           # and so would two cuts with no case between them
            inner = inner[np.unique(np.searchsorted(np.sort(seen), inner, "right"), return_index=True)[1]]
        edges = [-np.inf] + list(inner) + [np.inf]
        if len(edges) - 1 < k:
            said = f" That is fewer than {k}, because too many cases share a value to be cut any finer."
        said += use.said("The cut points are worked out from", weighted=method == "quantiles")
    codes = pd.cut(x, bins=edges, labels=False, right=True, include_lowest=True).astype("float64") + 1
    d = _decimals(edges[1:-1], x, var.get("decimals", 0))
    f = lambda v: f"{v:,.{d}f}"
    whole = d == 0 and all(float(c).is_integer() for c in edges[1:-1]) and bool((x.dropna() % 1 == 0).all())
    labels = {}
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        if whole and not np.isinf(lo):              # nobody is 24 and a half here, so more than 24, up to 34 is 25 to 34
            labels[str(i + 1)] = f"{f(lo + 1)} or more" if np.isinf(hi) else f(hi) if hi == lo + 1 else f"{f(lo + 1)} to {f(hi)}"
            continue
        labels[str(i + 1)] = (f(hi) if whole and hi == x.min() else f"{f(hi)} or less") if np.isinf(lo) else f"More than {f(lo)}" if np.isinf(hi) else f"More than {f(lo)}, up to {f(hi)}"
    out = df.copy()
    out[name] = codes
    return {"df": out, "known": {name: {"label": clean_name(o.get("label"), 400) or f"{var.get('label') or n} (banded)", "values": labels, "measure": "ordinal", "cuts": [float(c) for c in edges[1:-1]]}}, "say": f"{name} made with {_plural(len(edges) - 1, 'band')}.{said}"}


def _decimals(cuts: list[float], x: pd.Series, least: int) -> int:
    """How many decimals the labels of bands need to be true: enough that a
    cut point as written parts the values as the cut point itself does. A
    band that ends at 2.5 is not "3 or less"."""
    values = np.unique(x.dropna().to_numpy(dtype="float64"))
    for d in range(least, 10):
        shown = [round(float(c), d) for c in cuts]
        if len(set(shown)) == len(cuts) and all(np.searchsorted(values, c, "right") == np.searchsorted(values, s, "right") and (s == c or len(f"{c:.10f}".rstrip("0").split(".")[1]) > 6) for c, s in zip(cuts, shown)):
            return d
    return 10


class _in_use:
    """The cases an analysis of this file would use (those its filter keeps,
    with a weight above nought) and their weights, for the changes that
    compare a case with the others: bands, standard scores and ranks."""

    def __init__(self, meta: dict, df: pd.DataFrame):
        design, self.weight, self.w = design_of_file(meta), None, None
        self.keep = pd.Series(True, index=df.index)
        self.expr = (meta.get("filter") or {}).get("expr")
        if self.expr:
            try:
                self.keep &= formula_mask(self.expr, apply_missing(df, meta))
            except FormulaError as e:
                raise Problem(f"The filter on this file no longer works ({e}). Change it or turn it off under Data, Select cases.")
        self.counted = design["kind"] == "frequency"
        if design["weight"] in df.columns:
            self.weight = design["weight"]
            w = pd.to_numeric(df[self.weight], errors="coerce").mask(missing_mask(df[self.weight], _vars(meta)[self.weight]))
            self.w = w
            self.keep &= w > 0
            used = w[self.keep]
            if self.counted and ((used - used.round()).abs() > 1e-9).any():
                raise Problem(f"{self.weight} is set as a frequency weight, where 3 means three identical cases, but it holds fractions. Choose “Survey weight” under Data, Weight cases, or round it first.")

    def said(self, what: str, weighted: bool = True, blank: bool = False) -> str:
        """A sentence on which cases were used, when it was not all alike,
        and that the others have no value (blank)."""
        weighted = weighted and self.weight is not None
        if self.keep.all() and not weighted:
            return ""
        out = f" {what} {_all_or(self.keep)}{f', weighted by {self.weight}' if weighted else ''}."
        left = int((~self.keep).sum())
        return out + ("" if not blank or not left else " The other case is blank." if left == 1 else f" The other {_cases(left)} are blank.")


def _all_or(keep: pd.Series) -> str:
    return "all the cases" if keep.all() else f"the {_cases(int(keep.sum()))} in use"


def _quantile(seen: np.ndarray, use: _in_use, have: pd.Series, q: float) -> float:
    """A quantile of the cases in use, by the definition Descriptives uses
    for its quartiles (SPSS's: R's type 6), so quarters cut here end where
    it says they do."""
    if use.w is None:
        return float(np.quantile(seen, q, method="weibull"))
    w = use.w[have].to_numpy(dtype="float64")
    if not use.counted:
        return survey.wquantile(seen, w, q)
    order = np.argsort(seen, kind="mergesort")
    upto = np.cumsum(np.round(w[order]))                    # each case as many times as its weight says, without writing them out
    at = min(max(q * (upto[-1] + 1) - 1, 0), upto[-1] - 1)
    lo, hi = (seen[order][np.searchsorted(upto, place, "right")] for place in (np.floor(at), np.ceil(at)))
    return float(lo + (hi - lo) * (at - np.floor(at)))


def standardise(meta, df, o):
    """Z scores, from the mean and standard deviation Descriptives gives:
    of the cases in use, weighted when the file is. A case that is not in
    use has none, as in SPSS."""
    names = _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose at least one variable to standardise.")
    out, known, taken = df.copy(), {}, set(df.columns)
    info = _vars(meta)
    use = _in_use(meta, df)
    for n in names:
        if info[n]["type"] != "number":
            raise Problem(f"{n} is not a number.")
        x = df[n].mask(missing_mask(df[n], info[n])).where(use.keep)
        have = x.dropna().to_numpy(dtype="float64")
        if len(np.unique(have)) < 2:
            raise Problem(f"{n} needs at least two different values among the cases in use to be standardised.")
        if use.w is None:
            mean, sd = have.mean(), have.std(ddof=1)
        else:
            w = use.w[x.notna()].to_numpy(dtype="float64")
            mean = survey.wmean(have, w)
            sd = np.sqrt(np.sum(w * (have - mean) ** 2) / (w.sum() - 1) if use.counted else survey.wvar(have, w))
        name = _name("Z" + n, None)
        base, k = name, 2
        while name.lower() in {t.lower() for t in taken}:
            name, k = f"{base}_{k}", k + 1
        taken.add(name)
        out[name] = (x - mean) / sd
        known[name] = {"label": f"Z score: {info[n].get('label') or n}", "measure": "scale", "decimals": 3}
    return {"df": out, "known": known, "say": f"{len(names)} standardised variable{'s' if len(names) != 1 else ''} made." + use.said("The mean and standard deviation are those of", blank=True)}


def rank(meta, df, o):
    """Each case's place among the cases in use. A frequency weight counts
    a case as many times as it says, as in SPSS; a survey weight does not
    change who comes before whom, so cases are ranked one by one."""
    n = _one(meta, o.get("var"))
    name = _name(o.get("into"), set(df.columns))
    var = _vars(meta)[n]
    if var["type"] == "text":
        raise Problem(f"{n} is text, which has no order to rank. Recode it into numbers first.")
    use = _in_use(meta, df)
    x = df[n].mask(missing_mask(df[n], var)).where(use.keep)
    by = _need(meta, o.get("by") or [])
    asc = (o.get("order") or "asc") != "desc"
    ties = o.get("ties") if o.get("ties") in ("average", "min", "max", "dense") else "average"
    counted = use.counted and ties != "dense"
    # Every group in one go: a file can have a group for each person.
    group = df.groupby(by, dropna=False, sort=False).ngroup() if by else pd.Series(0, index=df.index)
    r = (_counted_rank(x, use.w, group, ties, asc) if counted else x.groupby(group).rank(method=ties, ascending=asc)).astype("float64")
    out = df.copy()
    out[name] = r
    return {"df": out, "known": {name: {"label": clean_name(o.get("label"), 400) or f"Rank of {var.get('label') or n}", "measure": "ordinal"}}, "say": f"{name} made." + use.said("Ranks are among", weighted=counted, blank=True) + ("" if use.weight is None or use.counted else f" They count cases, not the weight {use.weight}.")}


def _counted_rank(x: pd.Series, w: pd.Series, group: pd.Series, ties: str, asc: bool) -> pd.Series:
    """Ranks within each group when each case stands for w identical ones."""
    each = pd.DataFrame({"group": group, "x": x, "w": w.round()})[x.notna()].sort_values(["group", "x"], ascending=[True, asc], kind="stable")
    alike = each.groupby(["group", "x"], sort=False)["w"].transform("sum")
    # How many come before a case: all of its group so far, up to the first of those tied with it.
    so_far = each.groupby("group", sort=False)["w"].cumsum() - each["w"]
    before = so_far.groupby([each["group"], each["x"]], sort=False).transform("first")
    place = before + (1 if ties == "min" else alike if ties == "max" else (alike + 1) / 2)
    return place.reindex(x.index)


def count_values(meta, df, o):
    """How many of the named variables hold one of the listed values, per case."""
    names = _need(meta, o.get("vars"))
    name = _name(o.get("into"), set(df.columns))
    values = [v for v in (o.get("values") or []) if v is not None and str(v).strip() != ""]
    if not names or not values:
        raise Problem("Choose the variables and type the values to count.")
    total, met = pd.Series(0.0, index=df.index), set()
    for n in names:
        hit = pd.Series(False, index=df.index)
        for i, v in enumerate(values):
            here = _holds(df[n], v)
            hit |= here
            if here.any():
                met.add(i)
        total += hit.astype("float64")
    unmet = [_typed(v) for i, v in enumerate(values) if i not in met]
    out = df.copy()
    out[name] = total
    return {"df": out, "known": {name: {"label": clean_name(o.get("label") or f"Count of {', '.join(_typed(v) for v in values)} across {len(names)} variables", 400), "measure": "scale", "decimals": 0}}, "say": f"{name} made." + (f" No case has {_listed(unmet, 'or')} in {'any of them' if len(names) > 1 else names[0]}." if unmet else "")}


def _span(n: str, x: pd.Series, var: dict) -> tuple[float, float] | None:
    """The lowest and highest answer a question can take: by its value
    labels when it has more than one, missing codes left out, and by the
    answers themselves where they go further. None without labels: its
    answers alone may not reach the ends of the scale."""
    codes = pd.Series([float(k) for k, label in (var.get("values") or {}).items() if label and re.fullmatch(r"-?\d+(\.\d+)?", str(k))], dtype="float64")
    named = set(codes[~missing_mask(codes, var)])
    return (min(min(named), float(x.min())), max(max(named), float(x.max()))) if len(named) > 1 else None


def scale(meta, df, o):
    """One score for each case from several questions on the same theme.
    Those worded the other way round are turned round for the score, not in
    the file. A case with some of them unanswered is scored by the ones it
    has when there are enough: a total is then its mean answer times the
    number of questions (R: psych::scoreItems without imputing).
    each: several scales at once, each {"vars", "into", "label", "reverse"},
    such as one for before and one for after."""
    if several := o.get("each"):
        made, say = {}, []
        for one in several if isinstance(several, list) else []:
            if not isinstance(one, dict):
                raise Problem("Say which questions go into each score.")
            step = scale(meta, df, {**{k: v for k, v in o.items() if k not in ("each", "vars", "into", "label", "reverse")}, **one, "each": None})
            df, made = step["df"], made | step["known"]
            say.append(step["say"])
        return {"df": df, "known": made, "say": " ".join(say)}
    names = _need(meta, o.get("vars"))
    if len(names) < 2:
        raise Problem("Choose at least two questions to make a scale of.")
    info = _vars(meta)
    for n in names:
        if info[n]["type"] != "number":
            raise Problem(f"{n} is not a number. Recode its answers into numbers first.")
    turned = _need(meta, o.get("reverse") or [])
    for n in turned:
        if n not in names:
            raise Problem(f"{n} is not one of the questions in the scale, so it cannot be turned round.")
    name = _name(o.get("into"), set(df.columns))
    how = o.get("score") or "mean"
    if how not in ("mean", "sum", "percent"):
        raise Problem("The score is the mean, the total or 0 to 100.")
    k = len(names)
    try:
        need = (k + 1) // 2 if o.get("least") in (None, "") else int(o["least"])
    except (TypeError, ValueError):
        raise Problem("Type how many questions a case must have answered as a whole number.")
    if not 1 <= need <= k:
        raise Problem(f"A case can have answered from 1 to {k} of these questions, so ask for a number between those.")

    X = pd.DataFrame({n: df[n].mask(missing_mask(df[n], info[n])).astype("float64") for n in names})
    for n in names:
        if not X[n].notna().any():
            raise Problem(f"No case has an answer to {n}. Take it out of the scale.")
    typed = all(o.get(e) not in (None, "") for e in ("lo", "hi"))
    spans = _spans(o, X, info, names if how == "percent" else turned) if turned or how == "percent" else {}
    for n in turned:
        lo, hi = spans[n]
        X[n] = lo + hi - X[n]
    against = _against(X)
    if how == "percent":
        for n in names:
            lo, hi = spans[n]
            X[n] = 100 * (X[n] - lo) / (hi - lo)

    answered = X.notna().sum(axis=1)
    score = X.mean(axis=1).where(answered >= need)
    if how == "sum":
        score = score * k
    if not score.notna().any():
        raise Problem(f"No case has answered {need} of these questions, so nobody would have a score. Ask for fewer.")
    out = df.copy()
    out[name] = score

    say = [f"{name} made from {k} questions for {_cases(int(score.notna().sum()))}."]
    if turned:
        ways = {}
        for n in turned:
            ways.setdefault(spans[n], []).append(n)
        say.append(" ".join(f"{_listed(v, 'and')} {'was' if len(v) == 1 else 'were'} turned round, on answers from {_typed(lo)} to {_typed(hi)}." for (lo, hi), v in ways.items()))
        if not typed and not any(_span(n, df[n], info[n]) for n in names):
            say.append("No labels say how far the answers go, so those are the lowest and highest given. Type the ends if a question allowed more.")
    elif how == "percent":
        ends = sorted(set(spans.values()))
        if len(ends) == 1:
            say.append(f"0 is an answer of {_typed(ends[0][0])} throughout, and 100 an answer of {_typed(ends[0][1])}.")
    part = int((score.notna() & (answered < k)).sum())
    if part:
        say.append(f"{_cases(part)} left some of them unanswered and {'is' if part == 1 else 'are'} scored on the rest.")
    short = int((answered < need).sum())
    if short:
        say.append(f"{_cases(short)} answered fewer than {need} and {'has' if short == 1 else 'have'} no score.")
    seen = {(float(X[n].min()), float(X[n].max())) for n in names}
    if how != "percent" and _differ(seen) and not o.get("as_given"):          # the marks of several judges are each out of the same
        say.append("The questions do not all have the same range of answers, so those with the most count for more. A score from 0 to 100 gives each the same say.")
    if against:
        say.append(f"{_listed(against, 'and')} {'runs' if len(against) == 1 else 'run'} against the rest. {'Is it' if len(against) == 1 else 'Are they'} worded the other way round" + (", or turned round by mistake?" if set(against) & set(turned) else "?"))
    # Its own name comes first: a table or a chart shows the label, and often only the start of it.
    made = {"mean": f"mean of {k} questions", "sum": f"total of {k} questions", "percent": f"0 to 100, from {k} questions"}[how]
    label = clean_name(o.get("label") or f"{' '.join(str(o.get('into') or name).split())} ({made})", 400)
    return {"df": out, "known": {name: {"label": label, "measure": "scale", "decimals": 0 if how == "sum" and not part and not np.any(score.dropna() % 1) else 2}}, "say": " ".join(say)}


def _spans(o: dict, X: pd.DataFrame, info: dict, using: list) -> dict:
    """Each question's lowest and highest answer: as typed, or from its
    labels, or, for a question without any, those of all the questions, which
    is no guide where its answers plainly have a range of their own. using:
    the questions whose ends the score goes by."""
    ends = []
    for key in ("lo", "hi"):
        raw = o.get(key)
        if raw in (None, ""):
            ends.append(None)
            continue
        try:
            ends.append(float(raw))
        except (TypeError, ValueError):
            raise Problem("Type the lowest and highest answer as numbers.")
    lo, hi = ends
    if lo is not None and hi is not None and lo >= hi:
        raise Problem("The lowest answer has to be below the highest.")
    own = {n: _span(n, X[n], info[n]) for n in X}
    known = [s for s in own.values() if s] + [(float(X[n].min()), float(X[n].max())) for n in X]
    shared = min(s[0] for s in known), max(s[1] for s in known)
    spans = {}
    for n in X:
        seen = float(X[n].min()), float(X[n].max())
        if n in using and not own[n] and None in (lo, hi) and seen[0] < seen[1] and _differ({seen, shared}):
            raise Problem(f"{n} has answers from {_typed(seen[0])} to {_typed(seen[1])} and no labels to say how far they could go, while the questions together go from {_typed(shared[0])} to {_typed(shared[1])}. "
                          "Type the lowest and highest answer if every question has the same ones. If not, give this one value labels for its ends first (Data, Variables).")
        a, b = own[n] or shared
        a, b = a if lo is None else lo, b if hi is None else hi
        if X[n].min() < a or X[n].max() > b:
            raise Problem(f"{n} has answers from {_typed(float(X[n].min()))} to {_typed(float(X[n].max()))}, outside {_typed(a)} to {_typed(b)}. Type the lowest and highest answer it can have, or mark the odd ones as missing first.")
        if a >= b:
            raise Problem(f"{n} has the same answer for every case. Type the lowest and highest answer it can have.")
        spans[n] = (a, b)
    return spans


def _differ(seen: set) -> bool:
    """Whether the questions' ranges of answers are plainly not the same:
    one at least half as wide again as another."""
    wide = [hi - lo for lo, hi in seen]
    return min(wide) > 0 and max(wide) >= 1.5 * min(wide)


def _against(X: pd.DataFrame) -> list[str]:
    """Questions that go down as the others go up, as Reliability analysis
    finds them (scale.against)."""
    from .procedures.scale import against

    whole = X.dropna()
    return [X.columns[j] for j in against(whole.cov().to_numpy(), len(whole))]


def dummies(meta, df, o):
    """One 0/1 variable per category of a variable."""
    n = _one(meta, o.get("var"))
    var = _vars(meta)[n]
    x = df[n].mask(missing_mask(df[n], var))
    levels = sorted(pd.unique(x.dropna()), key=lambda v: (str(type(v)), v))
    if len(levels) > 30:
        raise Problem(f"{n} has {len(levels)} categories; indicator variables are made for up to 30.")
    out, known, taken = df.copy(), {}, set(df.columns)
    for v in levels:
        raw = re.sub(r"[^A-Za-z0-9_]+", "_", plain_letters(f"{n}_{code_key(v)}")).strip("_")[:60]
        name, k = raw, 2
        while name.lower() in {t.lower() for t in taken}:
            name, k = f"{raw}_{k}", k + 1
        taken.add(name)
        out[name] = (x == v).astype("float64").where(x.notna())
        known[name] = {"label": f"{var.get('label') or n}: {(var.get('values') or {}).get(code_key(v), code_key(v))}", "values": {"0": "No", "1": "Yes"}, "measure": "nominal"}
    return {"df": out, "known": known, "say": f"{len(levels)} indicator variables made."}


def sort_cases(meta, df, o):
    up: dict[str, bool] = {}
    for b in o.get("by") or []:         # a variable given twice sorts by its first place
        up.setdefault(_one(meta, b.get("var"), "Choose a variable to sort by."), (b.get("dir") or "asc") != "desc")
    if not up:
        raise Problem("Choose a variable to sort by.")
    return {"df": df.sort_values(list(up), ascending=list(up.values()), kind="mergesort", na_position="last").reset_index(drop=True), "say": "Cases sorted."}


def select_cases(meta, df, o):
    """A filter (cases set aside, kept in the file) or a delete."""
    mode = o.get("mode") or "filter"
    if mode == "all":
        meta["filter"] = None
        return {"say": "All cases are in use."}
    if mode == "sample":
        n, ask = len(df), "Choose a sample size between 1 and the number of cases."
        k = int(round(n * _number(o["percent"], ask) / 100)) if o.get("percent") else int(_number(o.get("n") or 0, ask))
        if not 1 <= k <= n:
            raise Problem(ask)
        raw = o.get("seed") or 0
        try:                            # as a whole number from the start: a float would round a long seed to another one
            seed = int(raw if isinstance(raw, int) else str(raw).strip().removesuffix(".0"))
        except ValueError:
            seed = -1
        if seed < 0:
            raise Problem("The seed is a whole number, nought or above.")
        pick = np.zeros(n)
        pick[np.random.default_rng(seed or None).choice(n, size=k, replace=False)] = 1.0
        out = df.copy()
        name = "sample_"
        while name in out.columns:
            name += "_"
        out[name] = pick
        meta["filter"] = {"expr": f"{name} = 1"}
        return {"df": out, "known": {name: {"label": f"Random sample of {k:,} cases", "values": {"0": "Not selected", "1": "Selected"}, "measure": "nominal"}}, "say": f"A random {k:,} of {n:,} cases are in use."}
    expr = str(o.get("expr") or "").strip()
    try:
        keep = formula_mask(expr, apply_missing(df, meta))
    except FormulaError as e:
        raise Problem(str(e))
    if not keep.any():
        raise Problem("No case meets that condition.")
    if mode == "delete":
        meta["filter"] = None
        return {"df": df[keep].reset_index(drop=True), "say": f"{int((~keep).sum()):,} cases deleted; {int(keep.sum()):,} left."}
    meta["filter"] = {"expr": expr}
    return {"say": f"{int(keep.sum()):,} of {len(df):,} cases are in use."}


def weight_cases(meta, df, o):
    """Weight cases, and say what kind of weight it is and how the sample
    was drawn. {"var"} alone is a survey weight on independently sampled
    cases. {"kind": "frequency"} counts each case that many times.
    {"strata", "cluster"} name the sampling design of a survey weight
    (engine/survey.py). No "var": the weight and the design are off."""
    name = o.get("var") or None
    if not name:
        meta["weight"], meta["design"] = None, None
        return {"say": "Weighting is off."}
    name = _one(meta, name)
    info = _vars(meta)
    if info[name]["type"] != "number":
        raise Problem("A weight must be a number.")
    kind = o.get("kind") or "survey"
    if kind not in ("survey", "frequency"):
        raise Problem("A weight is a survey weight or a frequency weight.")
    strata, cluster = o.get("strata") or None, o.get("cluster") or None
    if kind == "frequency" and (strata or cluster):
        raise Problem("Strata and clusters describe how a survey was sampled, so they go with a survey weight, not a frequency weight.")
    for what, v in (("strata", strata), ("clusters", cluster)):
        if v:
            _need(meta, v)
            if v == name:
                raise Problem(f"The weight cannot also be the {what}.")
            if info[v]["type"] == "date":
                raise Problem(f"The {what} must be a number or text, not a date.")
    if strata and strata == cluster:
        raise Problem("The strata and the clusters must be two different variables.")
    meta["weight"] = name
    meta["design"] = {"kind": kind, "strata": strata, "cluster": cluster} if (kind != "survey" or strata or cluster) else None
    if kind == "frequency":
        return {"say": f"Each case is counted {name} times (a frequency weight)."}
    parts = ([f"strata {strata}"] if strata else []) + ([f"clusters {cluster}"] if cluster else [])
    return {"say": f"Cases are weighted by {name}" + (", with " + " and ".join(parts) if parts else "") + "."}


def averages(meta, df, o):
    """The same readings taken more than once, put together as their average:
    {"sets": {"WT": ["WT_1", "WT_2", "WT_3"], "KO": [...]}}. A case with some
    of them has the average of those."""
    asked = o.get("sets") if isinstance(o.get("sets"), dict) else {}
    if not asked:
        raise Problem("Choose at least two variables to average.")
    info, out, known, say = _vars(meta), df.copy(), {}, []
    for into, vars_ in asked.items():
        names = _need(meta, vars_)
        if len(names) < 2:
            raise Problem("Choose at least two variables to average.")
        for n in names:
            if info[n]["type"] != "number":
                raise Problem(f"{n} is not a number, so it has no average.")
        name = _name(into, {*out.columns, *info})
        X = pd.DataFrame({n: df[n].mask(missing_mask(df[n], info[n])).astype("float64") for n in names})
        out[name] = X.mean(axis=1)
        known[name] = {"label": f"{name.replace('_', ' ')} (average)", "measure": "scale", "decimals": 2}
        some = int((X.notna().any(axis=1) & X.isna().any(axis=1)).sum())
        say.append(f"{name} is the average of {_listed(names, 'and')}" + (f", or of those there are, for {_cases(some)}." if some else "."))
    return {"df": out, "known": known, "say": " ".join(say)}


def measures(meta, df, o):
    """Say of several variables at once what they are: {"measures": {name:
    nominal, ordinal or scale}}."""
    asked = o.get("measures") if isinstance(o.get("measures"), dict) else {}
    names = _need(meta, list(asked))
    if not names:
        raise Problem("Choose at least one variable.")
    info = _vars(meta)
    for n in names:
        if asked[n] not in MEASURES or (asked[n] == "scale" and info[n]["type"] == "text"):
            raise Problem(f"{n} cannot be made that kind of variable.")
        info[n]["measure"] = asked[n]
    groups = all(asked[n] != "scale" for n in names)
    return {"say": f"{', '.join(names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''} {'is' if len(names) == 1 else 'are'} now {'groups of answers' if groups else 'numbers' if all(asked[n] == 'scale' for n in names) else 'marked as you asked'}."}


def base_for_percentages(meta, df, o):
    """What percentages are out of (datasets.base_of_file): the cases with
    an answer, or everyone asked, with the values marked as missing counted
    as answers."""
    base = o.get("base")
    if base not in BASES:
        raise Problem("Percentages are of the cases with an answer, or of everyone asked.")
    meta["base"] = base
    if base == "asked":
        return {"say": "Percentages are now of everyone asked: values marked as missing count as answers in Frequencies, Crosstabs and Tables."}
    return {"say": "Percentages are now of the cases with an answer: values marked as missing are left out."}


def split_file(meta, df, o):
    names = _need(meta, o.get("vars") or [])
    if len(names) > 3:
        raise Problem("Split by up to three variables.")
    info = _vars(meta)
    for n in names:
        if info[n]["stats"]["distinct"] > 50:
            raise Problem(f"{n} has {info[n]['stats']['distinct']} different values; a split variable can have up to 50.")
    meta["split"] = names
    return {"say": f"Output is split by {', '.join(names)}." if names else "The split is off."}


def edit_variable(meta, df, o):
    """One variable's description: label, measure, value labels, missing
    codes, decimals; and its name."""
    n = _one(meta, o.get("name"))
    var = _vars(meta)[n]
    _can_hold(var, o)
    if "label" in o:
        var["label"] = clean_name(o["label"], 400)
    if o.get("measure") in ("nominal", "ordinal", "scale"):
        if o["measure"] == "scale" and var["type"] == "text":
            raise Problem("Text cannot be a scale variable.")
        var["measure"] = o["measure"]
    if "values" in o and isinstance(o["values"], dict):
        var["values"] = {_typed(k) if var["type"] == "text" else code_key(_value(k)): clean_name(v, 200) for k, v in o["values"].items() if str(k).strip() != "" and clean_name(v, 200)}
    if "missing" in o:
        var["missing"] = [m for m in (_value(x) for x in (o["missing"] or [])) if m is not None][:MOST_MISSING]
    if "missing_range" in o:
        r, ask = o["missing_range"] or [None, None], "A range of missing codes runs from one number to another, and either may be left empty."
        if not isinstance(r, (list, tuple)) or len(r) != 2:
            raise Problem(ask)
        ends = [None if x in (None, "") else _number(x, ask) for x in r]
        var["missing_range"] = None if ends == [None, None] else ends
    if "missing" in o or "missing_range" in o:
        count_answers(var)
    if "decimals" in o and var["type"] == "number":
        var["decimals"] = max(0, min(10, int(_number(o["decimals"], "Decimals are a whole number from 0 to 10."))))
    if "folder" in o:
        folder = clean_folder(o["folder"])
        var.pop("folder", None)
        if folder:
            var["folder"] = folder
    new_name = o.get("rename")
    if new_name and new_name != n:
        new_name = _name(new_name, set(df.columns) - {n})
        var["name"] = new_name
        if not n.startswith(PASSING):
            var["called"] = [n, *(c for c in var.get("called") or [] if c not in (n, new_name))]
        if meta.get("weight") == n:
            meta["weight"] = new_name
        if meta.get("design"):
            meta["design"] = {k: (new_name if v == n and k in ("strata", "cluster") else v) for k, v in meta["design"].items()}
        meta["split"] = [new_name if s == n else s for s in meta.get("split") or []]
        for s in meta.get("sets") or []:
            s["vars"] = [new_name if v == n else v for v in s["vars"]]
        for matched in [v["matched"] for v in meta["variables"] if v.get("matched")]:       # what a weight was matched to (#296)
            matched["start"] = new_name if matched["start"] == n else matched["start"]
            for m in matched["margins"]:
                m["vars"] = [new_name if v == n else v for v in m["vars"]]
        for made in [v["sorted_from"] for v in meta["variables"] if v.get("sorted_from")]:         # answers sorted by hand (opentext.py)
            made["var"] = new_name if made["var"] == n else made["var"]
            made["into"] = new_name if made["into"] == n and not made["many"] else made["into"]
        if meta.get("filter") and n in _safe_names(meta["filter"]["expr"]):
            meta["filter"]["expr"] = renamed(meta["filter"]["expr"], n, new_name)
        return {"df": df.rename(columns={n: new_name}), "known": {new_name: var}, "say": f"{n} renamed {new_name}."}
    if "type" in o and o["type"] in ("number", "text") and o["type"] != var["type"]:
        out = df.copy()
        if o["type"] == "number":
            conv = pd.to_numeric(df[n], errors="coerce")
            lost = int((conv.isna() & df[n].notna()).sum())
            out[n] = conv
            var["type"] = "number"
            var["values"] = {code_key(_value(k)): v for k, v in (var.get("values") or {}).items()}
            say = f"{n} is now a number." + (f" {_plural(lost, 'value')} that {'was not a number is' if lost == 1 else 'were not numbers are'} now missing." if lost else "")
        else:
            var["missing"] = _marked_codes(df[n], var)
            out[n] = df[n].map(lambda v: None if v is None or v != v else code_key(v))
            var["type"], var["measure"] = "text", "nominal" if var["measure"] == "scale" else var["measure"]
            say = f"{n} is now text."
        return {"df": out, "known": {n: var}, "say": say}
    return {"say": f"{n} updated."}


def _letters(text: str) -> str:
    return "".join(c for c in plain_letters(text).lower() if c.isalnum())


def _can_hold(var, o) -> None:
    """Stops at labels or codes that this variable could never use, so that
    they are not taken and then lost at the next change. What it has already
    can stay."""
    n, kind = var["name"], o["type"] if o.get("type") in ("number", "text") else var["type"]
    labels = o["values"] if isinstance(o.get("values"), dict) else {}
    codes, between = o.get("missing") or [], o.get("missing_range")
    ends = any(x not in (None, "") for x in between) if isinstance(between, (list, tuple)) else bool(between)
    if kind == "date" and (any(str(k).strip() and clean_name(v, 200) for k, v in labels.items()) or codes or ends):
        raise Problem(f"{n} holds dates, which take no value labels or missing codes.")
    if kind == "text" and ends:
        raise Problem(f"{n} holds text, and a range of missing codes is for numbers. Give its missing codes one by one.")
    if kind == var["type"] == "number":
        for m in map(_value, codes):
            if isinstance(m, str) and m not in var["missing"]:
                raise Problem(f"{n} holds numbers, so \u201c{clean_name(m, 60)}\u201d cannot be one of its missing codes.")


def _unfit(var, o, like) -> str | None:
    """Why what is asked for several variables cannot be said of this one."""
    if o.get("measure") == "scale" and var["type"] == "text":
        return "text cannot be a number"
    labels, codes = like is not None or "values" in o, "missing" in o or "missing_range" in o
    if var["type"] == "date" and (labels or codes):
        return "a date has no codes"
    if like is not None and like["type"] != var["type"]:
        return f"only a variable of {'text' if like['type'] == 'text' else 'numbers'} can take what {like['name']} has"
    if var["type"] == "text":
        return "a range is for numbers" if o.get("missing_range") else None
    if any(isinstance(_value(k), str) for k in (o.get("values") or {})):
        return "a label's value is not a number"
    if any(isinstance(_value(m), str) for m in o.get("missing") or []):
        return "a missing code is not a number"
    return None


def edit_variables(meta, df, o):
    """The same measure, value labels, missing codes or folder for several
    variables in one step (#402). Only what is given is written. like: another
    variable, whose value labels and missing codes are copied. A variable that cannot
    take all of it is left as it was, and named."""
    info = _vars(meta)
    like = info[_one(meta, o["like"])] if o.get("like") else None
    names = [n for n in _need(meta, o.get("vars")) if like is None or n != like["name"]]
    if not names:
        raise Problem("Choose the variables to change." if like is None else f"Choose variables other than {like['name']}.")
    if o.get("measure") is not None and o["measure"] not in MEASURES:
        raise Problem("A variable's measure is nominal, ordinal or scale.")
    if "values" in o and not isinstance(o["values"], dict):
        raise Problem("Value labels are a word or two for each value.")
    asked = {k: o[k] for k in ("measure", "values", "missing", "missing_range", "folder") if k in o and not (k == "measure" and o[k] is None)}
    if like is not None:
        asked.setdefault("values", like["values"])
        if "missing" not in asked and "missing_range" not in asked:
            asked |= {"missing": list(like.get("missing") or []), "missing_range": like.get("missing_range")}
    elif "missing" in asked:
        asked.setdefault("missing_range", None)         # the codes given are all of them
    if not asked:
        raise Problem("Choose what to change.")
    left: dict[str, list[str]] = {}
    done, changed = 0, 0
    for n in names:
        why = _unfit(info[n], asked, like)
        if why:
            left.setdefault(why, []).append(n)
            continue
        before = {k: copy.deepcopy(info[n].get(k)) for k in asked}
        edit_variable(meta, df, {**asked, "name": n})
        done += 1
        changed += before != {k: info[n].get(k) for k in asked}
    reasons = " ".join(f"{_listed(of, 'and')} {'was' if len(of) == 1 else 'were'} left as {'it was' if len(of) == 1 else 'they were'}: {why}." for why, of in left.items())
    if not done:
        raise Problem(reasons)
    what = [w for k, w in (("measure", "measure"), ("values", "value labels"), ("missing", "missing codes")) if k in asked]
    if "missing_range" in asked and "missing" not in asked:
        what.append("missing codes")
    if "folder" in asked:
        folder = clean_folder(asked["folder"])
        if not what:
            where = f"in the folder {folder}" if folder else "in no folder"
            return {"say": f"{_plural(done, 'variable')} {'is' if done == 1 else 'are'} now {where}."}
        what.append("folder")
    say = f"The {_listed(what, 'and')} of {_plural(done, 'variable')} {'is' if len(what) == 1 and what[0] in ('measure', 'folder') else 'are'} now set{f", with {like['name']}'s labels" if like is not None else ''}."
    if changed < done:
        say += f" {_plural(done - changed, 'variable')} had {'it' if what == ['measure'] else 'them'} already."
    return {"say": f"{say} {reasons}".strip()}


def _safe_names(expr):
    try:
        return names_used(expr)
    except FormulaError:
        return []


def delete_variables(meta, df, o):
    names = _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose the variables to delete.")
    if len(names) >= len(df.columns):
        raise Problem("A file must keep at least one variable.")
    return {"df": df.drop(columns=names), "say": f"{len(names)} variable{'s' if len(names) != 1 else ''} deleted."}


def reorder_variables(meta, df, o):
    order = list(dict.fromkeys(n for n in (o.get("order") or []) if n in df.columns))
    order += [c for c in df.columns if c not in order]
    return {"df": df[order], "say": "Variables reordered."}


def _head(meta, df, o):
    """Names the variable in a column, making it when there is none there
    yet. Words that are no name make one, and are kept as the label, as the
    first row of a file is read."""
    at, words = o.get("column"), clean_name(o.get("name"), 400)
    here = list(df.columns)
    if not isinstance(at, int) or isinstance(at, bool) or not 0 <= at <= len(here) + cells.FURTHEST // 10:
        raise Problem("That column is not in this file.")
    if not words:
        raise Problem("Type a name for the variable.")
    old = here[at] if at < len(here) else None
    taken = set(here) - {old}
    fits = NAME_RE.match(words) and safe_var_name(words, set()) == words
    name, label = (_name(words, taken), "") if fits else name_and_label(words, {n.lower() for n in taken})
    if old is not None:
        kept = _vars(meta)[old].get("label")
        if kept and _letters(kept) == _letters(old):            # Sign-ups, of Sign_ups, is the heading it had, and goes with it
            unit = m[1] if (m := re.search(r"\(([£$€%]|°[CF]|[kmc]?m|k?g|m?l|hours|hrs|minutes|mins|days)\)\s*$", kept)) else ""
            label = label or (words if unit else "")
            if unit and not re.search(r"\([^()]*\)\s*$", label):
                label = f"{label} ({unit})"                      # what it is in is still so, and results are said in it
        elif kept:
            label = kept
        settled = {"labels": {name: label}}
        out = edit_variable(meta, df, {"name": old, "rename": name, "label": label})
        return {**out, "settled": settled} if name != old else {"say": f"{old} keeps its name." if label == (kept or "") else f"{old} is now called {label}.", "settled": settled}
    out = cells.widened(df, at + 1)
    made = out.columns[at]
    more = " Your words are its label." if label else ""
    return {"df": out.rename(columns={made: name}), "known": {name: {"label": label}} if label else {}, "say": f"{name} added.{more}"}


def set_cells(meta, df, o):
    """Typed corrections: [{"row": 0-based, "var": name, "value": ...}]. Or
    at: {"row", "column"}, both 0-based, with a value to type there or text,
    a block copied from a spreadsheet: what is past the last case or
    variable is added (cells.py). Or heading: {"column", "name"}, a name
    typed over a column, which may be one still to be made. words: the
    variables typed into hold words from now on, their numbers with them."""
    if isinstance(o.get("heading"), dict):
        return _head(meta, df, o["heading"])
    if o.get("words"):
        return _in_words(meta, df, o)
    if isinstance(o.get("at"), dict):
        pasted = isinstance(o.get("text"), str)
        return cells.put(meta, df, o["at"], cells.cells_of(o["text"]) if pasted else [[str(o.get("value") or "")]], pasted)
    edits = o.get("cells") or []
    if not edits or len(edits) > 5000:
        raise Problem("Nothing to change." if not edits else "Too many changes at once.")
    info = _vars(meta)
    out = df.copy()
    for e in edits:
        n, row = e.get("var"), e.get("row")
        if n not in info or not isinstance(row, int) or not 0 <= row < len(out):
            raise Problem("That cell is not in this file.")
        out.iloc[row, out.columns.get_loc(n)] = cells.read_value(info[n], e.get("value"))
    return {"df": out, "say": f"{len(edits)} value{'s' if len(edits) != 1 else ''} changed."}


def _in_words(meta, df, o):
    """A word typed where there were numbers, once the person has said that it belongs there."""
    at, here = o.get("at"), list(df.columns)
    typed = [here[at["column"]]] if isinstance(at, dict) and isinstance(at.get("column"), int) and 0 <= at["column"] < len(here) else [e.get("var") for e in o.get("cells") or [] if isinstance(e, dict)]
    info, known = _vars(meta), {}
    for n in dict.fromkeys(typed):
        if n in info and info[n]["type"] == "number":
            res = edit_variable(meta, df, {"name": n, "type": "text"})
            df, known = res["df"], known | res["known"]
    res = set_cells(meta, df, {k: v for k, v in o.items() if k != "words"})
    return {**res, "known": known | (res.get("known") or {}), "say": f"{res['say']} {_listed(list(known), 'and')} now {'holds' if len(known) == 1 else 'hold'} words." if known else res["say"]}


def delete_cases(meta, df, o):
    rows = sorted({int(r) for r in (o.get("rows") or []) if isinstance(r, int) and 0 <= r < len(df)})
    if not rows:
        raise Problem("Choose the cases to delete.")
    if len(rows) >= len(df):
        raise Problem("A file must keep at least one case.")
    return {"df": df.drop(index=df.index[rows]).reset_index(drop=True), "say": f"{len(rows):,} case{'s' if len(rows) != 1 else ''} deleted."}


def add_case(meta, df, o):
    blank = {c: (np.nan if pd.api.types.is_numeric_dtype(df[c]) else pd.NaT if pd.api.types.is_datetime64_any_dtype(df[c]) else None) for c in df.columns}
    return {"df": pd.concat([df, pd.DataFrame([blank]).astype(df.dtypes.to_dict(), errors="ignore")], ignore_index=True), "say": "An empty case was added at the end."}


def response_sets(meta, df, o):
    """Define the file's multiple response sets (questions answered by
    ticking several boxes, or by several "first, second, third" variables)."""
    out = []
    seen = set()
    for s in o.get("sets") or []:
        name = _name(s.get("name"), None, "set name")
        if name.lower() in seen:
            raise Problem(f"Two sets are called {name}.")
        seen.add(name.lower())
        names = _need(meta, s.get("vars"))
        if len(names) < 2:
            raise Problem("A multiple response set needs at least two variables.")
        kind = s.get("kind") if s.get("kind") in ("dichotomy", "category") else "dichotomy"
        out.append({"name": name, "label": clean_name(s.get("label") or name, 200), "kind": kind, "vars": names, "counted": _value(s.get("counted")) if kind == "dichotomy" else None})
    meta["sets"] = out
    return {"say": f"{len(out)} multiple response set{'s' if len(out) != 1 else ''} saved."}


# ---------------------------------------------------------------- changes that bring in or make another file

def merge(meta, df, o, other_meta=None, other_df=None, read=None):
    """Add another file's cases (rows) or variables (columns, matched on
    keys). What goes where is worked out in waves.py, as it is for the
    DuckDB add-on (duck.py)."""
    if other_df is None:
        raise Problem("Choose the file to add.")
    if (o.get("how") or "add_cases") == "add_cases":
        plan = cases_plan(meta, other_meta, o, read or (lambda m, names: (other_df if m is other_meta else df)[names]))
        mine = df.assign(**{plan.mark["name"]: plan.mark["here"]}) if plan.mark and plan.mark["here"] is not None else df
        out = pd.concat([mine, waves.shaped(other_df, plan)], ignore_index=True, sort=False)
        return {"df": out[merged_columns(meta, plan)], "known": plan.known, "say": cases_said(meta, other_meta, len(other_df), plan)}
    plan = waves.beside(meta, other_meta, o, read or (lambda m, names: (other_df if m is other_meta else df)[names]))
    loose, same = [k in plan["loose"] for k in plan["keys"]], waves.said_the_same(o)
    mine, theirs = waves.keyed(df, plan["keys"], loose), waves.keyed(other_df, plan["there"], loose, same)
    on = list(mine)
    added = other_df[[c.there for c in plan["add"]]].set_axis([c.name for c in plan["add"]], axis=1)
    theirs = theirs.join(added).dropna(subset=on)       # no key matches nothing, not another case with none
    if theirs.duplicated(on).any() and mine.dropna().duplicated().any():
        raise Problem("Both files have more than one case with the same key, so cases cannot be matched one to one or one to many.")
    out = df.join(mine).merge(theirs, on=on, how="left", sort=False).drop(columns=on)
    matched = int(mine.merge(theirs[on].drop_duplicates(), on=on, how="inner").shape[0])
    return {"df": out, "known": plan["known"], "say": waves.beside_said(plan, other_meta["name"], len(df), matched, len(out)) + (f" Taken as the same: {waves.in_a_line([f'“{a}” as “{b}”' for a, b in same.items()])}." if same else "")}


def cases_plan(meta, other_meta, o, read) -> waves.Plan:
    """How the other file's cases line up with these, with nothing left to ask."""
    plan = waves.line_up(meta, other_meta, o, read)
    open_ = waves.unsettled(plan, o.get("answers"))
    if open_:
        raise Problem(f"The same code has another label in the two files: {waves.named(open_)}. Say for each whether the answers are the same.")
    return plan


def merged_columns(meta, plan: waves.Plan) -> list[str]:
    names = [v["name"] for v in meta["variables"]] + [c.name for c in plan.new]
    return names + ([plan.mark["name"]] if plan.mark and plan.mark["name"] not in names else [])


def cases_said(meta, other_meta, added: int, plan: waves.Plan) -> str:
    say = f"{added:,} cases added from {other_meta['name']}; the file now has {int(meta.get('rows') or 0) + added:,}."
    if plan.mark:
        said = " and ".join(f"“{x}”" for x in plan.mark["said"])
        say += f" {plan.mark['name']} tells {said} apart." if len(plan.mark["said"]) == 2 else f" They are {said} in {plan.mark['name']}."
    return say


# Each summary with the way pandas works it out for every group in one go: a file can have a group for each person.
AGG = {
    "mean": ("Mean", lambda g: g.mean()), "median": ("Median", lambda g: g.median()), "sum": ("Sum", lambda g: g.sum(min_count=1)),
    "sd": ("Standard deviation", lambda g: g.std(ddof=1)), "min": ("Minimum", lambda g: g.min()), "max": ("Maximum", lambda g: g.max()),
    "n": ("Number of valid cases", lambda g: g.count().astype("float64")), "first": ("First", lambda g: g.first()), "last": ("Last", lambda g: g.last()),
    "pct_gt0": ("Percentage above zero", None),             # of a variable already turned into 100 and 0, in aggregate()
}
# The summaries a survey weight changes.
AGG_WEIGHTED = ("mean", "median", "sum", "sd", "pct_gt0")


def weighted_by_group(fn: str, group: np.ndarray, groups: int, x: np.ndarray, w: np.ndarray) -> np.ndarray:
    """A weighted summary for each group, all in one go. Each is what the
    analyses work out for that group alone (survey.wmean, wquantile, wvar),
    so a file made here agrees with Means and Descriptives run on the file it
    was made from. Missing for a group with no case.

    group: each case's group, 0 to groups - 1; every x is known and every w above nought."""
    def add(v):
        return np.bincount(group, weights=v, minlength=groups)

    n = np.bincount(group, minlength=groups)
    with np.errstate(divide="ignore", invalid="ignore"):
        total = np.where(n > 0, add(w), np.nan)
        if fn == "sum":
            return np.where(n > 0, add(w * x), np.nan)
        if fn == "pct_gt0":
            return 100 * add(w * (x > 0)) / total
        if fn in ("mean", "sd"):
            mean = add(w * x) / total
            if fn == "mean":
                return mean
            return np.where(n > 1, np.sqrt(add(w * (x - mean[group]) ** 2) / total * n / (n - 1)), np.nan)
    # The median: where half of the group's weight is reached, on a straight line between the cases either side.
    order = np.lexsort((x, group))
    x, w, group = x[order], w[order], group[order]
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    at = (pd.Series(w).groupby(group).cumsum().to_numpy() - 0.5 * w) / total[group]
    first = start + np.bincount(group, weights=at < 0.5, minlength=groups).astype("int64")      # the first case at or past half
    out = np.full(groups, np.nan)
    some = n > 0
    hi = np.minimum(first[some], (start + n - 1)[some])
    lo = np.maximum(hi - 1, start[some])
    wide = at[hi] - at[lo]
    share = np.where(wide > 0, (0.5 - at[lo]) / np.where(wide > 0, wide, 1), 1.0)
    out[some] = x[lo] + np.clip(share, 0, 1) * (x[hi] - x[lo])
    return out


def count_name(by: list[str]) -> str:
    """What Aggregate calls its count of cases: not the name of a variable
    the cases are grouped by, as when a file it made is aggregated again."""
    return free_name("N_cases", by)


def free_name(name: str, taken) -> str:
    have, free, k = {str(t).lower() for t in taken}, name, 2
    while free.lower() in have:
        free, k = f"{name}_{k}", k + 1
    return free


def made_with(rows: int, left: int, names: list[str], what: str = "case") -> str:
    """What to say of a new file, and of what is not in it."""
    said = f"A new file with {_plural(rows, 'row')} was made."
    if left:
        said += f" {_plural(left, what)} with no value for {_listed(names, 'or')} {'was' if left == 1 else 'were'} left out."
    return said


_NEEDS_NO_QUESTION = re.compile(r"(in)?correct|pass(ed)?|fail(ed)?|successful|unsuccessful", re.I)


def answer_named(var: dict, answer) -> str:
    """An answer as people see it: its label, or itself."""
    return str((var.get("values") or {}).get(code_key(answer)) or code_key(answer))


def answer_meant(var: dict, column: pd.Series, said):
    """The value in the file that somebody means by "yes" or "2": the answer
    itself, or its label, whatever the capitals. An answer with a label that
    no case gave is one all the same, with a share of nought."""
    if not isinstance(said, str):
        return said
    there = column.dropna().unique().tolist()
    if said in there:
        return said
    wanted, labels = said.strip().casefold(), var.get("values") or {}
    for called in (code_key, lambda a: labels.get(code_key(a), "")):
        for a in there:
            if wanted and called(a).strip().casefold() == wanted:
                return a
    for code, label in labels.items():
        if wanted in (label.strip().casefold(), code.strip().casefold()) and wanted:
            return float(code) if var["type"] == "number" else code
    n = var["name"]
    if not wanted:
        raise Problem(f"Say which answer to {n} to give the percentage of.")
    given = [answer_named(var, a) for a in column.dropna().value_counts().index[:6]]
    raise Problem(f"No case has the answer “{said.strip()}” to {n}." + (f" {'Its answers are' if len(there) <= 6 else 'The answers given most are'} {_listed(given, 'and')}." if given else ""))


def aggregate_measure(meta, info, m, taken) -> tuple[str, str, str]:
    """One summary Aggregate is asked for: the variable, the summary and
    the new variable's name, not one of those already taken. Shared by the
    pandas way and the DuckDB add-on (duck.py), so both name and refuse
    things alike."""
    n = _one(meta, m.get("var"), "Choose the variable to summarise.")
    fn = m.get("fn")
    if fn == "share":
        if not isinstance(m.get("is"), (str, int, float)):
            raise Problem(f"Say which answer to {n} to give the percentage of.")
        return n, fn, safe_var_name(f"{n}_{answer_named(info[n], m['is'])}_pct", {t.lower() for t in taken})
    if not isinstance(fn, str) or fn not in AGG:
        raise Problem("Choose a summary: mean, median, sum and so on.")
    if info[n]["type"] != "number" and fn not in ("n", "first", "last"):
        raise Problem(f"{n} is not a number, so it has no {AGG[fn][0].lower()}.")
    return n, fn, free_name(f"{n}_{fn}", taken)


def _as_read(meta, df) -> pd.DataFrame:
    """The cases as an analysis reads them: codes for no answer set aside, and only what the filter keeps."""
    clean, expr = apply_missing(df, meta), (meta.get("filter") or {}).get("expr")
    if expr:
        try:
            clean = clean[formula_mask(expr, clean)]
        except FormulaError as e:
            raise Problem(f"The filter on this file no longer works ({e}). Change it or turn it off under Data, Select cases.")
    return clean


EVERY = {"hour": "h", "day": "D", "week": "W-SUN", "month": "M", "quarter": "Q", "year": "Y"}


def aggregate(meta, df, o):
    """One row per group, with summaries of other variables: a new file.
    The file is read as an analysis reads it: its marked codes set aside,
    only the cases its filter keeps, and its weight used. With a survey
    weight on, means, medians, sums, standard deviations and percentages
    are weighted (minimum, maximum, first, last and the counts of cases are
    not); with a frequency weight, each case counts that many times.

    every: "hour", "day", "week", "month", "quarter" or "year" puts the dates grouped by in
    that long a period, known by its first day. Grouped by one date alone,
    a period with no case has a row too, with a sum of nought, so that a
    series made this way skips no month. A day of the week that never has a
    case, such as a shop's Sundays, is one it is closed, and has none."""
    by = _need(meta, o.get("by"))
    if not by:
        raise Problem("Choose at least one variable to group by.")
    measures = o.get("measures") or []
    info = _vars(meta)
    clean = _as_read(meta, df)
    said = []
    every = o.get("every") or None
    if every and every not in EVERY:
        raise Problem("Dates go by hour, day, week, month, quarter or year.")
    dated = [n for n in by if info[n]["type"] == "date"] if every else []
    if every and not dated:
        raise Problem("Choose a date to group by.")
    if expr := (meta.get("filter") or {}).get("expr"):
        said.append(f"Only the cases where {expr} were used.")
    design = design_of_file(meta)
    weight = design["weight"] if design["weight"] in clean.columns else None
    wcol = None
    if weight:
        w = pd.to_numeric(clean[weight], errors="coerce")
        clean = clean[w.notna() & (w > 0)]          # a case with no usable weight is out, as in every weighted analysis
        w = w.loc[clean.index]
        if design["kind"] == "frequency":
            if np.any(np.abs(w - np.round(w)) > 1e-9):
                raise Problem(f"{weight} is set as a frequency weight, where 3 means three identical cases, but it holds fractions. Choose “Survey weight” under Data, Weight cases, or round it first.")
            counts = np.round(w).astype("int64")
            if counts.sum() > MOST_COUNTED:
                raise Problem(f"The frequency weight stands for {int(counts.sum()):,} cases, which is more than can be aggregated here ({MOST_COUNTED:,}).")
            clean = clean.loc[clean.index.repeat(counts)]
            said.append(f"Each case was counted {weight} times.")
        else:
            wcol = "__w__"
            clean = clean.assign(**{wcol: w.astype("float64")})
    if not len(clean):
        raise Problem("No cases are left to aggregate.")
    for n in dated:                 # after the filter, which goes by the days themselves
        clean = clean.assign(**{n: pd.to_datetime(clean[n], errors="coerce").dt.to_period(EVERY[every]).dt.start_time})
    left = int(clean.index[clean[by].isna().any(axis=1)].nunique())         # a frequency weight repeats a case
    grouped = clean.groupby(by, sort=True, dropna=True)
    sizes = grouped.size()
    if not len(sizes):
        raise Problem("No case has a value for the grouping variables.")
    count = count_name(by)
    out = sizes.rename(count).astype("float64").reset_index()
    known = {b: info[b] for b in by}
    known[count] = {"label": "Number of cases", "measure": "scale", "decimals": 0}
    if wcol:
        total = free_name("N_weighted", out.columns)
        out[total] = grouped[wcol].sum().reindex(sizes.index).to_numpy()
        known[total] = {"label": f"Weighted number of cases (sum of {weight})", "measure": "scale"}
    weighted_any = False
    for m in measures:
        if m.get("fn") == "share" and isinstance(m.get("is"), str) and isinstance(m.get("var"), str) and m["var"] in info:
            m = {**m, "is": answer_meant(info[m["var"]], clean[m["var"]], m["is"])}
        n, fn, name = aggregate_measure(meta, info, m, set(out.columns))
        read = clean[n].eq(m["is"]).astype("float64").mul(100).where(clean[n].notna()) if fn == "share" else clean[n]
        if wcol and (fn in AGG_WEIGHTED or fn == "share") and n != weight:
            weighted_any = True
            group, x = grouped.ngroup().to_numpy(), read.to_numpy(dtype="float64", na_value=np.nan)
            have = (group >= 0) & ~np.isnan(x)          # in no group: a case with no value to group by
            col = weighted_by_group("mean" if fn == "share" else fn, group[have].astype("int64"), len(sizes), x[have], clean[wcol].to_numpy()[have])
            known[name] = {"label": "" if fn == "share" else f"Weighted {AGG[fn][0].lower()} of {info[n].get('label') or n}", "measure": "scale"}
        else:
            if fn == "share":
                col = read.groupby([clean[b] for b in by], sort=True, dropna=True).mean()
            elif fn == "pct_gt0":
                col = clean[n].gt(0).astype("float64").mul(100).where(clean[n].notna()).groupby([clean[b] for b in by], sort=True, dropna=True).mean()
            else:
                col = AGG[fn][1](grouped[n])
            col = col.reindex(sizes.index).to_numpy()
            known[name] = {"label": "" if fn == "share" else f"{AGG[fn][0]} of {info[n].get('label') or n}", "measure": "scale"}
        if fn == "share":
            called = answer_named(info[n], m["is"])
            alone = sum(other.get("fn") == "share" for other in measures) == 1 and _NEEDS_NO_QUESTION.fullmatch(called.strip())          # % correct, and not "accuracy: % correct"
            known[name]["label"] = f"% {called}" if alone else f"{info[n].get('label') or n}: % {called}"
        out[name] = col
    if dated and len(by) == 1:
        whole = pd.period_range(out[by[0]].min(), out[by[0]].max(), freq=EVERY[every])
        if every == "day" and len(whole) >= 14:
            whole = whole[whole.dayofweek.isin(out[by[0]].dt.dayofweek.unique())]
        if len(out) < len(whole) <= MOST_PERIODS:
            said.append(f"{len(whole) - len(out):,} {every}{'s' if len(whole) - len(out) != 1 else ''} had no case, and {'have rows' if len(whole) - len(out) != 1 else 'has a row'} of {'their' if len(whole) - len(out) != 1 else 'its'} own.")
            out = out.set_index(by[0]).reindex(whole.start_time).rename_axis(by[0]).reset_index()
            nought = [c for c in out.columns if c == count or wcol and c == total] + [aggregate_measure(meta, info, m, set())[2] for m in measures if m.get("fn") in ("sum", "n")]
            out[nought] = out[nought].fillna(0.0)
    if wcol:
        said.append((f"Means, medians, sums, standard deviations and percentages are weighted by {weight}; " if weighted_any else f"The file is weighted by {weight}: {total} is the weighted number of cases; ")
                    + "minimums, maximums and counts of cases are not weighted.")
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (aggregated)"), "df": out, "known": known},
            "say": " ".join([made_with(len(out), left, by)] + said)}


def fill_periods(meta, df, o):
    """A row for each day, month or hour a series leaves out: a new file, with
    the series filled in there, and a variable that says which rows were.
    how: "between" puts each on a straight line from the figure before to
    the one after, "nought" makes them 0. The other variables are left empty
    there. A blank in the series between two figures is filled as well."""
    from .procedures.series import absent, written

    info = _vars(meta)
    time, names = _one(meta, o.get("time"), "Choose the date."), _need(meta, o.get("vars"))
    words = info[time]["type"] == "text"
    if info[time]["type"] == "number":
        raise Problem(f"{time} is not a date, so there is no telling which are left out.")
    if not names or any(info[n]["type"] != "number" for n in names):
        raise Problem("Choose the numbers to fill in.")
    how = o.get("how") or "between"
    if how not in ("between", "nought"):
        raise Problem("Fill them in from either side, or with 0.")
    clean = _as_read(meta, df)
    kept, clean = len(clean), clean[clean[time].notna()]
    left = [f"{_cases(n)} {why}" for n, why in ((kept - len(clean), f"with nothing in {time}"), (len(df) - kept, "that the filter sets aside")) if n]
    if clean[time].duplicated().any():
        raise Problem(f"{time} has the same value for more than one case, and a series has one case for each period. Summarise the file by {time} first.")
    read = written(clean[time]) if words else (pd.to_datetime(clean[time]).reset_index(drop=True), None)
    found = read and absent(read[0])
    if not found:
        raise Problem(f"The dates in {time} keep no even step, such as a day, a week or an hour, so there is no telling which are left out.")
    (dates, write), (unit, gone) = read, found
    if len(gone) > max(MOST_PERIODS, len(clean)):
        raise Problem(f"{len(gone):,} are left out and the file has {len(clean):,}, so most of the series would be made up.")
    down = bool(dates.is_monotonic_decreasing)                 # the latest first, as a bank has it
    out = pd.concat([clean, pd.DataFrame({time: pd.Series([write(d) for d in gone] if words else gone, dtype=clean[time].dtype)})], ignore_index=True)
    dates = pd.concat([dates, pd.Series(gone, dtype=dates.dtype)], ignore_index=True)
    turn = dates.argsort(kind="stable")
    out = out.iloc[turn].reset_index(drop=True)
    made, at = pd.Series(False, index=out.index), (dates.iloc[turn] - dates.min()).dt.total_seconds().to_numpy()
    for n in names:
        y = out[n].to_numpy(dtype="float64", na_value=np.nan).copy()
        have = np.flatnonzero(~np.isnan(y))
        if not len(have):
            raise Problem(f"{n} has no value to go by.")
        gap = np.isnan(y) & (np.arange(len(y)) > have[0]) & (np.arange(len(y)) < have[-1])
        y[gap] = 0.0 if how == "nought" else np.interp(at[gap], at[have], y[have])
        out[n], made = y, made | gap
    if not made.any():
        raise Problem(f"There is nothing to fill in: every {unit} from the first to the last has a figure.")
    flag = free_name("Filled_in", out.columns)
    out[flag] = made.astype("float64")
    if down:
        out = out[::-1].reset_index(drop=True)
    known = {**{c: info[c] for c in out.columns if c in info}, flag: {"label": "Was this figure filled in?", "measure": "nominal", "values": {"0": "No, it was in the file", "1": "Yes"}}}
    many = int(made.sum())
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (gaps filled)"), "df": out, "known": known},
            "say": f"{_plural(many, 'figure')} filled in, {'as 0' if how == 'nought' else 'on a line from the figure before to the one after'}. {flag} says which. This is a new file, and the first is as it was."
                   + (f" It is without {' and '.join(left)}." if left else "")}


def times_in_order(values: pd.Series, var: dict) -> list:
    """The measurements a variable tells apart, in the order they come: Before
    and then After, and not the alphabet's."""
    levels = sorted(pd.unique(values.dropna()), key=lambda v: (str(type(v)), v))
    turn = in_order(levels) if var["type"] == "text" else None
    if turn is None:
        return levels
    place = {w: i for i, w in enumerate([*turn.steps, *turn.beside])}
    return sorted(levels, key=lambda v: place.get(v, len(place)))


def spread_names(ids: list[str], names: list[str], levels: list) -> dict[tuple, str]:
    """What each variable is called at each measurement, when rows become columns."""
    taken, called = {i.lower() for i in ids}, {}
    for n in names:
        for lv in levels:
            raw = re.sub(r"[^A-Za-z0-9_]+", "_", plain_letters(f"{n}_{code_key(lv)}")).strip("_")[:60]
            name, k = raw, 2
            while name.lower() in taken:
                name, k = f"{raw}_{k}", k + 1
            taken.add(name.lower())
            called[n, lv] = name
    return called


def _a_column_each(long: pd.DataFrame, known: dict, ids: list[str], which: str, turn: list, when: str, value: str) -> tuple[pd.DataFrame, dict]:
    """Rows that are of several measures, Population and GDP under Indicator,
    with each measure in a column of its own."""
    if which not in ids:
        raise Problem(f"{which} has to be kept on every row to say which measure each is of.")
    if long[which].isna().any():
        raise Problem(f"Some rows do not say which measure they are of under {which}.")
    one_to_one = [n for n in ids if n != which and long[n].nunique(dropna=False) > 1 and not (long.groupby(which)[n].nunique(dropna=False) > 1).any()]          # the measure's code or unit, which goes with its name
    rest = [n for n in ids if n != which and n not in one_to_one]
    if long.duplicated([*rest, when, which]).any():
        raise Problem("Some cases have more than one row for the same measure, so they cannot be spread into columns.")
    at = long[[*rest, when]].drop_duplicates().reset_index(drop=True)
    kept = {n: known[n] for n in [*rest, when]}
    for m in turn:
        said = clean_name(code_key(m), 200)
        name = safe_var_name(said, {c.lower() for c in at.columns})
        at = at.merge(long.loc[long[which] == m, [*rest, when, value]].rename(columns={value: name}), on=[*rest, when], how="left")
        kept[name] = {**known[value], "label": said}
    return at, kept


def restructure(meta, df, o):
    """Wide to long (several columns become rows), long to wide, or the whole table turned round: a new file."""
    info = _vars(meta)
    if o.get("to") == "flip":
        from .sideways import flip
        return flip(meta, df, o)
    if o.get("to") == "wells":
        from .plates import laid_out
        return laid_out(meta, df, o)
    if o.get("to") == "pairs":
        from .pairs import laid_out
        return laid_out(meta, df, o)
    if o.get("to") == "things":
        from .facts import laid_out
        return laid_out(meta, df, o)
    if o.get("to") == "times":
        from .spans import laid_out
        return laid_out(meta, df, o)
    if o.get("to") == "days":
        return register.each_day(meta, df, o)
    if groups := o.get("to") == "groups":             # a column for each group: nobody is in two of them
        o = {"index_name": "Group", "value_name": "Reading", "value_label": "Reading", "name": f"{meta['name']} (by group)", **o, "id": []}
    if groups or (o.get("to") or "long") == "long":
        ids = _need(meta, o.get("id") or [])
        names = _need(meta, o.get("vars"))
        if len(names) < 2:
            raise Problem("Choose at least two variables to stack.")
        _apart(names, ids, "a variable to stack", "one to keep on every row")
        kinds = {info[n]["type"] for n in names}
        if len(kinds) > 1:
            raise Problem("The variables to stack must all be numbers or all be text.")
        index_name = _name(o.get("index_name") or "index", set(ids))
        value_name = _name(o.get("value_name") or "value", set(ids) | {index_name})
        labels, marks, said = _stacked(df, info, names)
        long = df[ids].join(df[names] if marks is not None else apply_missing(df[names], meta)).melt(id_vars=ids, value_vars=names, var_name="__which", value_name=value_name)
        years = {n: published.said(info[n]) for n in names} if o.get("periods") else {}
        in_years = bool(years) and all(re.fullmatch(r"(19|20)\d\d", y) for y in years.values())
        if years:                                   # a year still to come has a column and no figures
            long = long[~long["__which"].isin([n for n in names if long.loc[long["__which"] == n, value_name].isna().all()])]
        long[index_name] = long["__which"].map({n: float(years[n]) if in_years else float(i + 1) for i, n in enumerate(names)})
        whens = {}
        if years and (at := published.days([info[n] for n in names])).keys() == set(names):
            long[index_name], whens = long["__which"].map(at), {index_name: index_name}
        elif years and (at := published.clocks([info[n] for n in names])).keys() == set(names) and len(by := [n for n in ids if info[n]["type"] == "date"]) == 1:
            when = free_name("When", [*ids, index_name, value_name])          # the day and the time together, for a series
            long[when], whens = pd.to_datetime(long[by[0]]).dt.normalize() + pd.to_timedelta(long["__which"].map(at), unit="min"), {when: "When"}
        elif years and len(by := [n for n in ids if info[n]["type"] == "date"]) == 1 and (at := published.in_its_week(meta["variables"], names, df[by[0]], published.said(info[by[0]]))):
            when = free_name("Date", [*ids, index_name, value_name])          # Tuesday of the week commencing 6 January is the 7th
            long[when], whens = pd.to_datetime(long[by[0]]).dt.normalize() + pd.to_timedelta(long["__which"].map(at), unit="D"), {when: "Date"}
        long = long[ids + [index_name, *(n for n in whens if n != index_name), value_name]]
        if groups:
            long = long[long[value_name].notna()].reset_index(drop=True)
        if ids:
            long = long.sort_values(ids + [index_name], kind="mergesort").reset_index(drop=True)
        known = {i: info[i] for i in ids}
        known[index_name] = {"label": "Group" if groups else "Which measurement", "values": {str(i + 1): (info[n].get("label") or n) for i, n in enumerate(names)}, "measure": "nominal"}
        if years:
            known[index_name] = {"label": index_name, "measure": "scale"} if in_years else {**known[index_name], "label": index_name, "measure": "ordinal"}
        known |= {n: {"label": label, "measure": "scale"} for n, label in whens.items()}
        known[value_name] = {"label": clean_name(o.get("value_label") or "Value", 200), "measure": "scale" if not labels and any(info[n]["measure"] == "scale" for n in names) else info[names[0]]["measure"], "values": labels, **(marks or {})}
        if o.get("measures_in"):
            long, known = _a_column_each(long, known, ids, _one(meta, o["measures_in"]), list(df[o["measures_in"]].dropna().unique()), index_name, value_name)
        return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (long)"), "df": long, "known": known, "each": repeats.each_row_was(df, ids)}, "say": made_with(len(long), 0, []) + said}
    ids = _need(meta, o.get("id"))
    names = _need(meta, o.get("vars"))
    if not ids or not names or not o.get("index"):
        raise Problem("Choose the variable that identifies each case, the one that says which measurement a row is, and the values to spread out.")
    use = _in_use(meta, df)
    kept, df = f" Only {_all_or(use.keep)} went into it." if not use.keep.all() else "", df[use.keep]
    index = _one(meta, o.get("index"))
    _apart([index], ids, "the variable that says which measurement a row is", "one that identifies each case")
    _apart(names, ids, "a value to spread out", "a variable that identifies each case")
    _apart(names, [index], "a value to spread out", "the variable that says which measurement a row is")
    nameless = apply_missing(df[ids[:1]], meta)[ids[0]].isna()                 # nobody in particular, so no two of them are one person
    unnamed, df = f" {_plural(int(nameless.sum()), 'row')} with no value for {ids[0]} {'was' if nameless.sum() == 1 else 'were'} left out." if nameless.any() else "", df[~nameless]
    if df.duplicated(ids + [index]).any():
        raise Problem("Some cases have more than one row for the same measurement, so they cannot be spread into columns.")
    levels = times_in_order(df[index], info[index])
    if len(levels) > 200:
        raise Problem("That would make more than 200 columns per variable.")
    wide = df[ids].drop_duplicates().reset_index(drop=True)
    known = {i: info[i] for i in ids}
    called = spread_names(ids, names, levels)
    for n in names:
        for lv in levels:
            name = called[n, lv]
            part = df.loc[df[index] == lv, ids + [n]].rename(columns={n: name})
            wide = wide.merge(part, on=ids, how="left")
            known[name] = {**info[n], "label": f"{info[n].get('label') or n}: {(info[index].get('values') or {}).get(code_key(lv), code_key(lv))}"}
    # The weight goes with the people when it is theirs, and not when they have another at each time.
    design = design_of_file(meta)
    needs = [design[k] for k in ("weight", "strata", "cluster") if design.get(k)]
    weighing, weighed = {}, ""
    if use.weight and set(needs) <= set(wide.columns):
        weighing = {"weight": {"var": use.weight, **{k: design.get(k) for k in ("kind", "strata", "cluster")}}}
    elif use.weight:
        weighed = f" {use.weight} is not on in the new file, because it is not one of the variables that identify a case."
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (wide)"), "df": wide, "known": known, **weighing}, "say": made_with(len(wide), int(df[index].isna().sum()), [index], "row") + unnamed + kept + weighed}


def _stacked(df: pd.DataFrame, info: dict, names: list[str]) -> tuple[dict, dict | None, str]:
    """What the one variable made of several is described as: its value
    labels, its missing codes, and what to say. Codes that are marked in
    one variable and are answers in another cannot be marked in the stack,
    so (None) the marked values are left blank in it instead."""
    labels, said = {}, ""
    for n in names:
        for code, label in (info[n].get("values") or {}).items():
            if labels.setdefault(code, label) != label and not said:
                first = next(m for m in names if (info[m].get("values") or {}).get(code) == labels[code])
                said = f" The answers are not labelled alike: {code} is “{labels[code]}” in {first} and “{label}” in {n}. The new file goes by the first, so check it before you use it."
    marks = [{"missing": info[n].get("missing") or [], "missing_range": info[n].get("missing_range")} for n in names]
    alike = all(set(missing_codes_of(info[n])) == set(missing_codes_of(info[names[0]])) and m["missing_range"] == marks[0]["missing_range"] for n, m in zip(names, marks))
    if alike:
        return labels, marks[0], said
    if any(missing_mask(df[n], info[n]).any() for n in names):
        said = " Values marked as missing are blank in it, because the variables do not all mark the same codes." + said
    return labels, None, said


# ---------------------------------------------------------------- the data check's remedies
# One change for each thing the check (quality.py) can put right, across every
# variable it named, so that a remedy is one step to take and one to undo.

def missing_codes(meta, df, o):
    """Mark values as missing in several variables at once. The description
    changes; the data does not."""
    known, done = _vars(meta), 0
    for item in (o.get("items") or [])[:5000]:
        var = known.get(str((item or {}).get("name")))
        if not var or var["type"] == "date":
            continue
        have = list(var.get("missing") or [])
        for raw in (item.get("codes") or [])[:20]:
            code = str(raw) if var["type"] == "text" else _value(raw)
            if code is not None and code != "" and code not in have and not (var["type"] == "number" and not isinstance(code, float)):
                have.append(code)
        if have != list(var.get("missing") or []):
            var["missing"] = have[:MOST_MISSING]
            count_answers(var)
            done += 1
    if not done:
        raise Problem("There is nothing to mark as missing.")
    return {"say": f"Missing values marked in {done:,} variable{'s' if done != 1 else ''}."}


def clean_cases(meta, df, o):
    """Take out cases that are exact copies of an earlier one, or that hold
    nothing at all."""
    what = o.get("what")
    if what == "duplicates":
        keep = ~df.duplicated(keep="first")
        word = "copy" if int((~keep).sum()) == 1 else "copies"
    elif what == "empty":
        keep = ~empty_cases(df, meta["variables"])
        word = "empty case" if int((~keep).sum()) == 1 else "empty cases"
    else:
        raise Problem("There is no such change.", 404)
    gone = int((~keep).sum())
    if not gone:
        raise Problem("There is nothing to delete.")
    if gone >= len(df):
        raise Problem("A file must keep at least one case.")
    return {"df": df[keep].reset_index(drop=True), "say": f"{gone:,} {word} deleted."}


def as_numbers(meta, df, o):
    """Read text variables as numbers. "1,250", "12,5", "£40" and "35%" read
    as a person would read them, and so do "1h 20m" and "7/10", in the one
    unit the label then gives; anything else becomes missing."""
    asked = _need(meta, o.get("vars"))
    names = [n for n in asked if _vars(meta)[n]["type"] == "text"]
    if not names and not (asked and all(_vars(meta)[n]["type"] == "number" for n in asked)):          # numbers already, as the file opens now, are left so
        raise Problem("Choose the text variables to read as numbers.")
    out, known, lost, past, abroad, by_hand = df.copy(), {}, 0, collections.Counter(), "", collections.Counter()
    empty: list[str] = []
    kept: list[str] = []
    about = {n: f"{_vars(meta)[n].get('label') or ''} {n}" for n in names}
    plain = {n: to_numbers(df[n]) for n in names}
    amount = {n: got for n in names if plain[n].notna().sum() < df[n].notna().sum() and (got := as_amounts(df[n], about[n])) is not None and got[0].notna().sum() > plain[n].notna().sum()}
    alike = amounts.in_one_unit({n: (unit, float(got.drop_duplicates().median())) for n, (got, unit) in amount.items()}, about)
    for n in names:
        nums = plain[n]
        var = dict(_vars(meta)[n])
        if signs := amounts.currencies(df[n].dropna().unique()):            # €20 and £20 would both be 20, so which is which is kept
            beside = free_name(f"{n[:55]}_currency", list(out.columns))
            out[beside] = df[n].map(signs).astype(object)
            known[beside] = {"label": clean_name(f"Currency of {var.get('label') or n}", 400), "measure": "nominal"}
            abroad += f" {var.get('label') or n} is in {' and '.join(sorted(set(signs.values())))}, and {beside} says which each one is. Nothing was exchanged, so add up or average one currency at a time."
        if n in amount:
            by_hand.update(df[n][nums.isna() & amount[n][0].notna()].loc[lambda s: s.map(lambda a: amounts.a_guess(a, about[n].replace("_", " ")))].tolist())
            nums = (amount[n][0] * alike[n][1]).round(4) if alike[n][1] != 1 else amount[n][0]
        if (label := amounts.named(var.get("label") or n, alike[n][0] if n in amount else "", df[n].dropna().unique())) != (var.get("label") or n):
            var["label"] = label
        said = f"{var.get('label') or ''} {n}".replace("_", " ")
        answers = [a for a in df[n].dropna().unique() if isinstance(a, str)]
        steps = or_more(answers) if nums.isna().sum() > df[n].isna().sum() else None
        if steps:
            nums = nums.where(nums.notna(), df[n].map(steps[0])).astype("float64")
        elif (limit := past_limits(answers, said)) and nums.isna().sum() > df[n].isna().sum():
            nums = nums.where(nums.notna(), df[n].map({a: at for a, (at, _) in limit.items()}))
            for low, what in ((True, "below a limit now half of it" if not OF_AGE.search(said) else "below a limit now the limit"), (False, "above a limit now the limit")):
                if count := int(df[n].isin([a for a, (_, below) in limit.items() if below is low]).sum()):
                    past[what] += count
        if nums.isna().sum() > df[n].isna().sum() and (near := amounts.roughly(answers, said)):
            by_hand.update(df[n][nums.isna() & df[n].isin(list(near))].tolist())
            nums = nums.where(nums.notna(), df[n].map(near))
        if free := words_for_nought(answers, said):
            nums = nums.where(nums.notna(), df[n].map(lambda a: 0.0 if a in free else np.nan))
        if none_is_nought(answers, said):
            nums = nums.where(nums.notna(), df[n].map(lambda a: 0.0 if isinstance(a, str) and text_key(a) == "none" else np.nan))
        marked = {text_key(str(m)) for m in missing_codes_of(var)}
        if "nil" not in marked and nil_is_nought([a for a in answers if text_key(a) not in marked], said):
            nums = nums.where(nums.notna(), df[n].map(lambda a: 0.0 if isinstance(a, str) and text_key(a) == "nil" else np.nan))
        # its codes and labels, read the way its answers are, so “99” marked as missing is not 99 of something
        codes = {t: v for t, v in zip(df[n], nums) if isinstance(t, str) and v == v}
        read = lambda t: codes.get(t, _value(t))
        marked = [v for v in (read(t) for t in missing_codes_of(var)) if isinstance(v, float)]
        labels = {code_key(v): label for v, label in ((read(k), label) for k, label in (var.get("values") or {}).items()) if isinstance(v, float)}
        if nums.isna().all() and (df[n].notna() & ~missing_mask(df[n], _vars(meta)[n])).any():
            empty.append(var.get("label") or n)             # words, every one: a column of gaps would be all that is left of it
            continue
        lost += int((nums.isna() & df[n].notna()).sum())
        out[n] = nums
        left = df[n][nums.isna() & df[n].notna() & ~missing_mask(df[n], _vars(meta)[n])]
        if told := words_that_tell(left.value_counts().to_dict(), len(left) + int(nums.notna().sum())):
            beside = free_name(f"{n[:55]}_or_not", list(out.columns))
            out[beside] = left.map(lambda a: " ".join(a.split()) if text_key(a) not in NO_ANSWER_TEXT else None).reindex(df.index).astype(object).where(nums.isna(), _COUNTED)
            known[beside] = {"label": clean_name(f"{_vars(meta)[n].get('label') or n}: a figure, or what was written", 400), "measure": "nominal"}
            kept.append(f" {beside} says which cases have a figure and which have {_listed([f'“{w}”' for w in told], 'or')}.")
        if steps:
            labels.setdefault(code_key(max(steps[0].values())), steps[1])
        var.update({"type": "number", "missing": list(dict.fromkeys(marked)), "values": labels})
        var.pop("measure", None)
        if steps:
            var["measure"] = "ordinal"
        if n in amount and alike[n][0] and not labels and nums.nunique() > 2:        # 45m and 2h are amounts, however few there are
            var["measure"] = "scale"
        var.pop("decimals", None)
        known[n] = var
    if empty and len(empty) == len(names):
        raise Problem(f"None of the answers to {empty[0]} is a number, so it is left as it is." if len(empty) == 1 else "None of the answers to these is a number, so they are left as they are.")
    now = len(names) - len(empty)
    return {"df": out, "known": known, "say": f"{now:,} variable{'s' if now != 1 else ''} now read as numbers.{abroad}" + (f" {' and '.join(empty[:3])}{f' and {len(empty) - 3} more' if len(empty) > 3 else ''} {'has' if len(empty) == 1 else 'have'} no numbers in {'it' if len(empty) == 1 else 'them'}, and {'is' if len(empty) == 1 else 'are'} left as {'it was' if len(empty) == 1 else 'they were'}." if empty else "") + (f" {sum(by_hand.values()):,} answer{'s' if sum(by_hand.values()) != 1 else ''} typed as people say them, such as “{by_hand.most_common(1)[0][0]}”, {'are' if sum(by_hand.values()) != 1 else 'is'} read as near as can be." if by_hand else "") + (f" Of the readings past a limit, {' and '.join(f'{count:,} {what}' for what, count in past.items())}." if past else "") + (f" {lost:,} value{'s' if lost != 1 else ''} that {'was' if lost == 1 else 'were'} not a number {'is' if lost == 1 else 'are'} now missing." if lost else "") + "".join(kept)}


def as_dates(meta, df, o):
    """Read text that is dates but for a word or two (On loan, Ongoing) as
    dates. The words say something too, so a variable at the end keeps them.
    first: which part comes first, for 25/12/19 and the like."""
    asked = _need(meta, o.get("vars"))
    info = _vars(meta)
    if first := o.get("first"):
        return _dates_from(meta, df, asked, str(first))
    names = [n for n in asked if info[n]["type"] == "text"]
    if not names and not (asked and all(info[n]["type"] == "date" for n in asked)):         # dates already, as a later download opens, are left so
        raise Problem("Choose the text variables to read as dates.")
    out, known, said = df.copy(), {}, []
    for n in names:
        if by_month := months(df[n].mask(missing_mask(df[n], info[n])).dropna().unique()):
            out[n] = pd.to_datetime(df[n].map(by_month))
            known[n] = {"label": info[n].get("label") or "", "measure": "scale"}
            said.append(f"{info[n].get('label') or n} says only the month, so each is its first day")
            continue
        if read := textfiles.days_of_no_year(df[n].mask(missing_mask(df[n], info[n])), int(o["year"]) if str(o.get("year") or "").isdigit() else None):
            out[n], year = read
            known[n] = {"label": info[n].get("label") or "", "measure": "scale"}
            said.append(f"{info[n].get('label') or n} says no year, so it was read as {textfiles.span_of(read[0])}")
            continue
        read = textfiles.dates_beside_words(df[n].mask(missing_mask(df[n], info[n])))
        if read is None:
            raise Problem(f"{n} does not hold dates with a few words among them, so it is left as it is.")
        label, (when, way, words) = info[n].get("label") or n, read
        out[n] = when
        known[n] = {"label": info[n].get("label") or "", "measure": "scale", **({"either_way": True} if way == "either" and textfiles.could_be_swapped(when) else {})}
        if all(text_key(w) in NO_ANSWER_TEXT - {"none", "nil"} for w in words):           # N/A says no more than a gap does, and None may mean never
            continue
        beside = free_name(f"{n[:55]}_or_not", list(out.columns))
        out[beside] = pd.Series([_DATED if pd.notna(d) else " ".join(x.split()) if isinstance(x, str) and x.strip() else None for d, x in zip(when, df[n])], index=df.index, dtype=object)
        known[beside] = {"label": clean_name(f"{label}: a date, or what was written", 400), "measure": "nominal"}
        said.append(f"{beside} says which cases have a date and which have {_listed([f'“{w}”' for w in words[:3]], 'or') if len(words) <= 3 else 'a word'}")
    return {"df": out, "known": known, "say": f"{_plural(len(names), 'variable')} now read as dates." + "".join(f" {x}." for x in said)}


def _dates_from(meta, df, names: list[str], first: str) -> dict:
    """25/12/19 and 251219 as dates, with the day, the month or the year first, as the person says."""
    if first not in ("day", "month", "year"):
        raise Problem("Choose whether the day, the month or the year comes first.")
    info, out, known, lost = _vars(meta), df.copy(), {}, 0
    names = [n for n in names if info[n]["type"] != "date"]
    for n in names:
        was = df[n].mask(missing_mask(df[n], info[n]))
        out[n] = textfiles.dates_in_order(was, first, f"{info[n].get('label') or ''} {n}")
        had, got = int(was.notna().sum()), int(out[n].notna().sum())
        if got <= had / 2:
            raise Problem(f"{info[n].get('label') or n} does not hold dates with the {first} first, so it is left as it is.")
        lost += had - got
        known[n] = {"label": info[n].get("label") or "", "measure": "scale"}
    return {"df": out, "known": known, "say": f"{_plural(len(names), 'variable')} now read as dates, with the {first} first." + (f" {_plural(lost, 'answer')} could not be read that way, and now {'counts' if lost == 1 else 'count'} as missing." if lost else "")}


_DATED, _COUNTED = "Has a date", "Has a figure"


def split_pair(meta, df, o):
    """120/80 as two numbers, and 1 Jan 2024 to 31 Jan 2024 as two dates, each
    in a variable of its own beside the one they came from."""
    names, info = _need(meta, o.get("vars")), _vars(meta)
    if not names or any(info[n]["type"] != "text" for n in names):
        raise Problem("Choose the text variables that hold two numbers or two dates in each answer, such as 120/80 or Jan 24 - Feb 24.")
    out, known, made, lost = df.copy(), {}, [], 0
    for n in names:
        label = info[n].get("label") or n
        typed = df[n].dropna().unique().tolist()
        dated = textfiles.two_dates(typed)
        halves = dated or amounts.two_readings(typed, f"{label} {n}")
        if halves is None and (worded := number_and_word(typed, f"{label} {n}")):
            said, names_of, word_first = worded
            held = names_for(n, label, names_of)
            for i, (which, (stem, what)) in enumerate(sorted(enumerate(held), reverse=word_first)):
                new = free_name(stem, list(out.columns))
                out.insert(list(out.columns).index(n) + 1 + i, new, df[n].map({a: pair[which] for a, pair in said.items()}).astype("str" if which else "float64"))
                known[new] = {"label": what, "measure": "nominal" if which else "scale"}
                made.append(new)
            lost += int((~df[n].isin(list(said)) & df[n].notna()).sum())
            continue
        if halves is None:
            raise Problem(f"The answers to {n} are not all two numbers with a stroke or a dash between them, or the second in brackets, such as 120/80, 2-1 or 4.5 (120).")
        taken = {c.lower() for c in out.columns}
        for i, what in enumerate(("from", "to") if dated else amounts.two_names(f"{label} {n}", info, typed)):
            stem = f"{n[:50]}_{what}" if dated else amounts.half_named(n, label, what)
            new = next(x for x in (stem, *(f"{stem}{k}" for k in range(2, 10_000))) if x.lower() not in taken)
            out.insert(list(out.columns).index(n) + 1 + i, new, df[n].map({a: pair[i] for a, pair in halves.items()}).astype("datetime64[ns]" if dated else "float64"))
            known[new] = {"label": clean_name(amounts.one_of_the_two(label, what), 400), "measure": "scale"}
            made.append(new)
            lost += int((out[new].isna() & df[n].notna()).sum()) if i == 0 else 0
    return {"df": out, "known": known, "say": f"{_listed(made, 'and') if len(made) == 3 else ' and '.join(made[:2])}{f' and {len(made) - 2} more' if len(made) > 3 else ''} made." + (f" {_plural(lost, 'answer')} without both {'is' if lost == 1 else 'are'} missing in both." if lost else "")}


def one_date(meta, df, o):
    """The year in one column and the month in another, with the day if there
    is one, as a single date: {"year", "month", "day": variables}, or the
    year and the quarter as 2025 Q1: {"year", "quarter"}. Or a date
    and the time of day beside it, as one moment: {"date", "time"}."""
    info = _vars(meta)
    if o.get("date") or o.get("time"):
        day, time = _one(meta, o.get("date")), _one(meta, o.get("time"))
        if info[day]["type"] != "date":
            raise Problem(f"{day} does not hold dates. Choose the date, and the time of day beside it.")
        made = dated.with_time(df[day], df[time], f"{info[time].get('label') or time} hour" if info[time]["type"] == "number" else time)
        if not made.notna().any():
            raise Problem(f"{time} does not hold times of day such as 09:30, or hours from 0 to 24.")
        name = _name(o["into"], {*df.columns, *info}) if o.get("into") else free_name("When", [*df.columns, *info])
        out = df.copy()
        out.insert(max(list(out.columns).index(n) for n in (day, time)) + 1, name, made)
        return {"df": out, "known": {name: {"label": name.replace("_", " "), "measure": "scale"}}, "say": f"{name} made from {day} and {time}."}
    if o.get("year") and o.get("quarter"):
        year, quarter = _one(meta, o["year"]), _one(meta, o["quarter"])
        made = dated.in_quarters(df[year], df[quarter])
        if not made.notna().any():
            raise Problem("Those do not make a quarter in any case. The year needs four figures, such as 2025 or 2025/26, and the quarter a number from 1 to 4.")
        name = _name(o["into"], {*df.columns, *info}) if o.get("into") else free_name(dated.label({"year": year, "quarter": quarter}), [*df.columns, *info])
        out = df.copy()
        out.insert(max(list(out.columns).index(n) for n in (year, quarter)) + 1, name, made)
        return {"df": out, "known": {name: {"label": name.replace("_", " "), "measure": "ordinal"}}, "say": f"{name} made from {year} and {quarter}, such as {made.dropna().iloc[0]}."}
    held = {k: _one(meta, o[k]) for k in ("year", "month", "day") if o.get(k)}
    if "year" not in held or "month" not in held:
        raise Problem("Choose the variable that holds the year, and the one that holds the month.")
    if len(set(held.values())) < len(held):
        raise Problem("The same variable is in two places. The year, the month and the day are in one each.")
    made = dated.joined({k: df[n] for k, n in held.items()})
    if not made.notna().any():
        raise Problem("Those do not make a date in any case. The year needs four figures, such as 2025, and the month a number from 1 to 12 or a name.")
    name = _name(o["into"], {*df.columns, *info}) if o.get("into") else free_name(dated.label(held), [*df.columns, *info])
    out = df.copy()
    out.insert(max(list(out.columns).index(n) for n in held.values()) + 1, name, made)
    lost = int((made.isna() & df[list(held.values())].notna().all(axis=1)).sum())
    return {"df": out, "known": {name: {"label": name.replace("_", " "), "measure": "scale"}},
            "say": f"{name} made from {_listed(list(held.values()), 'and')}{'' if 'day' in held else ', as the first of each month'}." + (f" {_plural(lost, 'case')} had no such day in the calendar, and {'has' if lost == 1 else 'have'} no date." if lost else "")}


def study_effects(meta, df, o):
    """Each study's effect and standard error, for Meta-analysis, from what
    the studies report: {"gives", "measure", and the variable for each part
    (studies.SHAPES), "confidence" of the intervals, "into"}."""
    info = _vars(meta)
    gives = o.get("gives")
    if gives not in studies.SHAPES:
        raise Problem("Say what the studies give: means, events, correlation, interval or variance.")
    parts = studies.SHAPES[gives]
    if gives == "events" and not (o.get("n1") and o.get("n2")) and o.get("without1") and o.get("without2"):
        parts = ("events1", "without1", "events2", "without2")
    held = {k: _one(meta, o.get(k), f"Choose the variable for {studies.PARTS[k]}.") for k in parts}
    for k, n in held.items():
        if info[n]["type"] != "number":
            raise Problem(f"{n} does not hold numbers, and {studies.PARTS[k]} has to be one.")
    if len(set(held.values())) < len(held):
        raise Problem("The same variable is in two places. Each figure is in one of its own.")
    measure = o.get("measure") or studies.usual(gives, info[held["estimate"]].get("label") or held["estimate"] if "estimate" in held else "")
    if measure not in studies.TAKES[gives]:
        raise Problem(f"From {studies.GIVEN[gives]}, the effect can be {_listed([studies.mid(studies.MEASURES[m]) for m in studies.TAKES[gives]], 'or')}.")
    heading = (info[held["estimate"]].get("label") or held["estimate"]).replace("_", " ") if "estimate" in held else ""
    level = float(o.get("confidence") or 100 * studies.confidence(" ".join([heading, *((info[held[k]].get("label") or "") for k in ("low", "high") if k in held)]))) / 100
    if not 0.5 <= level < 1:
        raise Problem("The confidence of the intervals is a percentage from 50 to 99.9, such as 95.")
    seen = apply_missing(df[list(held.values())], meta)
    effect, se, left = studies.effects(gives, measure, {k: seen[n] for k, n in held.items()}, level)
    done = int(effect.notna().sum())
    if not done:
        raise Problem("Those give no study an effect" + (f": {_listed([f'{n} {why}' for why, n in left.items()], 'and')}" if left else ". Check that each figure is in its place") + ".")
    taken = [*df.columns, *info]
    name = _name(o["into"], {*df.columns, *info}) if o.get("into") else free_name("Effect", taken)
    error = free_name(f"{name[:58]}_se", [*taken, name])
    label = heading or "Effect" if measure == "same" else studies.called(measure, heading)
    out = df.copy()
    out[name], out[error] = effect, se
    known = {name: {"label": label, "measure": "scale"}, error: {"label": f"Standard error of the {studies.mid(label)}", "measure": "scale"}}
    gone = int(seen.isna().any(axis=1).sum())
    say = f"{name} and {error} made for {_plural(done, 'study', 'studies')}, for Meta-analysis under Plan or combine studies."
    first = next((held[k] for k in ("mean1", "events1") if k in held), None)
    if first:
        say += f" It is {info[first].get('label') or first} set against {info[held[('mean2' if gives == 'means' else 'events2')]].get('label') or held['mean2' if gives == 'means' else 'events2']}."
    say += "".join(f" {_plural(n, 'study', 'studies')} {why} {'is' if n == 1 else 'are'} left out." for why, n in left.items()) + (f" {_plural(gone, 'study', 'studies')} without all the figures {'has' if gone == 1 else 'have'} none." if gone else "")
    return {"df": out, "known": known, "say": say}


def clock_hours(meta, df, o):
    """Times of day as hours after midnight, in a variable beside each: 23:30
    is 23.5, and 00:30 is 24.5 where the times run on through the night.
    unit: "minutes" or "hours" where they are no times of day but how long
    something was, so that 3:45 is 3.75 of them."""
    out, known, said = df.copy(), {}, []
    unit = o.get("unit")
    if unit not in (None, "minutes", "hours"):
        raise Problem("How long something was can be in minutes or in hours.")
    for n in _need(meta, o.get("vars")):
        v = _vars(meta)[n]
        table = {} if v["type"] != "text" else amounts.as_a_length(df[n].dropna().unique()) if unit else amounts.hours_on(df[n].dropna().unique())
        if not table:
            raise Problem(f"{n} does not hold times of day such as 09:30 or 5.30 pm.")
        name = free_name(f"{n[:52]}_{unit or 'hours'}", list(out.columns))
        late = max(table.values()) >= 24
        out.insert(list(out.columns).index(n) + 1, name, df[n].map(table).astype("float64").round(4))
        known[name] = {"label": clean_name(f"{v.get('label') or n} ({unit or 'hours after midnight'})", 400), "measure": "scale", "decimals": 2}
        if unit:
            said.append(f"{name} made from {n}, in {unit}: 3:45 is 3.75.")
            continue
        said.append(f"{name} made from {n}, in hours after midnight: 9.5 is 09:30" + (", and as these run through the night, 24.5 is 00:30." if late else "."))
    return {"df": out, "known": known, "say": " ".join(said)}


def first_part(meta, df, o):
    """Groups from how each code begins: the area of a postcode, the provider
    of an email address, or HR in HR0123, in a variable beside each."""
    out, known, said = df.copy(), {}, []
    for n in _need(meta, o.get("vars")):
        v = _vars(meta)[n]
        label = v.get("label") or n
        found = beginnings.of(df[n].dropna().unique(), f"{label} {n}") if v["type"] == "text" else None
        if not found:
            raise Problem(f"The answers to {n} do not begin in a way that puts them into groups, as postcodes, email addresses or codes such as HR0123 do.")
        what, table = found
        name = free_name(f"{n[:50]}_{'domain' if what == 'email provider' else 'group' if what == beginnings.NUMBERED else what.split()[-1]}", list(out.columns))
        out.insert(list(out.columns).index(n) + 1, name, df[n].map(table).astype(object))
        known[name] = {"label": clean_name(f"{label} ({what})", 400), "measure": "nominal"}
        many = out[name].value_counts()
        said.append(f"{name} made, with {len(many)} groups: {_listed([f'{k} ({c:,})' for k, c in many.head(3).items()], 'and') if len(many) <= 3 else ', '.join(f'{k} ({c:,})' for k, c in many.head(3).items()) + ' and more'}." + (f" {_plural(lost, 'answer')} could not be placed." if (lost := int((out[name].isna() & df[n].notna()).sum())) else ""))
    return {"df": out, "known": known, "say": " ".join(said)}


def codes_for_people(meta, df, o):
    """A code in place of each name, email address or phone number: the same
    one for the same answer in a variable, and nothing in it of whose it is
    (personal.codes)."""
    names, info = _need(meta, o.get("vars")), _vars(meta)
    if not names or any(info[n]["type"] == "date" for n in names):
        raise Problem("Choose the variables that say who people are, such as a name or an email address. A date cannot take a code.")
    key = str(o.get("key") or secrets.token_hex(16))
    out, known, given = df.copy(), {}, 0
    for n in names:
        have = df[n][~missing_mask(df[n], info[n])].dropna()
        have = have[have.astype(str).str.strip().ne("")]
        told = {a: f"{a:.0f}" if isinstance(a, (int, float)) and float(a).is_integer() else str(a) for a in have.unique()}
        made = personal.codes(told.values(), f"{key} {n}")
        out[n] = have.map(lambda a: made[told[a]]).reindex(df.index).astype(object)  # noqa: B023 (used in this turn only)
        known[n] = {"values": {}, "missing": [], "measure": "nominal"}
        given += len(set(made.values()))
    if not given:
        raise Problem("There is nothing in those variables to put a code in place of.")
    return {"df": out, "known": known, "settled": {"key": key},
            "say": f"{given:,} code{'s' if given != 1 else ''} put in place of what {_listed(names, 'and')} held. The same answer has the same code, and results already in the Report keep what they show."}


def swap_dates(meta, df, o):
    """Give each date its day for its month and its month for its day: for
    dates typed one way round and read the other."""
    names = _need(meta, o.get("vars"))
    if not names or any(_vars(meta)[n]["type"] != "date" for n in names):
        raise Problem("Choose the dates whose day and month are the wrong way round.")
    out, known = df.copy(), {}
    for n in names:
        if (pd.to_datetime(df[n]).dropna().dt.day > 12).any():
            raise Problem(f"{n} has days after the 12th, which cannot be months, so its days and months are already the right way round.")
        out[n] = textfiles.swap_day_and_month(df[n])
        known[n] = {k: v for k, v in _vars(meta)[n].items() if k != "either_way"}
    return {"df": out, "known": known, "say": f"Day and month swapped in {', '.join(names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''}."}


DATE_GROUPS = {"year": "year", "quarter": "quarter", "month": "month", "week": "week", "month_of_year": "month of the year", "weekday": "day of the week", "hour": "hour of the day"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MOST_PERIODS = 400              # labels for weeks and months with nobody in them, up to this many


def date_groups(meta, df, o):
    """The year, month, week and so on that each date falls in, as groups in
    their order. The codes say the period themselves (202503, 20250303), so
    they mean the same in every file, and a later download's too."""
    if several := o.get("vars"):                    # each of them the same way, as the data check asks
        made = []
        for n in several:
            step = date_groups({**meta, "variables": [*meta["variables"], *({"name": x, "type": "number"} for m in made for x in m["known"])]}, df, {"var": n, "by": o.get("by")})
            df = step["df"]
            made.append(step)
        return {"df": df, "known": {k: v for m in made for k, v in m["known"].items()}, "say": " ".join(m["say"] for m in made)}
    if o.get("year_into"):                          # this year beside last: the month, and the year beside it
        month = date_groups(meta, df, {k: v for k, v in o.items() if k != "year_into"})
        year = date_groups({**meta, "variables": [*meta["variables"], *({"name": x, "type": "number"} for x in month["known"])]}, month["df"], {"var": o.get("var"), "by": "year", "into": o["year_into"]})
        return {"df": year["df"], "known": {**month["known"], **year["known"]}, "say": f"{month['say']} {year['say']}"}
    n, by = _one(meta, o.get("var")), str(o.get("by") or "month")
    var = _vars(meta)[n]
    if var["type"] == "text" and by == "year" and (years := textfiles.years_typed(df[n].dropna().unique())):
        name = free_name(f"{n[:50]}_year", list(df.columns))
        out = df.copy()
        out.insert(list(df.columns).index(n) + 1, name, df[n].map(years).astype("float64"))
        none = int(df[n].notna().sum() - out[name].notna().sum())
        return {"df": out, "known": {name: {"label": f"{var.get('label') or n} (year)", "measure": "scale"}},
                "say": f"{name} made: the year in each answer of {var.get('label') or n}, from {out[name].min():.0f} to {out[name].max():.0f}." + (f" {_plural(none, 'answer')} with no year in {'it is' if none == 1 else 'them are'} missing there." if none else "")}
    if var["type"] == "text" and by == "hour" and (table := {a: amounts.time_of_day(a) for a in df[n].dropna().unique()}) and any(t is not None for t in table.values()):
        name = _name(o["into"], set(df.columns) | set(_vars(meta))) if o.get("into") else free_name(f"{n[:50]}_hour", list(df.columns))
        out = df.copy()
        out[name] = df[n].map({a: float(int(t) % 24) for a, t in table.items() if t is not None}).astype("float64")
        none = int(df[n].notna().sum() - out[name].notna().sum())
        return {"df": out, "known": {name: {"label": f"{var.get('label') or n} (hour of the day)", "values": {str(h): f"{h:02d}:00 to {h:02d}:59" for h in range(24)}, "measure": "nominal"}},
                "say": f"{name} made: {n} by hour of the day, in {_plural(int(out[name].nunique()), 'group')}." + (f" {_plural(none, 'answer')} with no time in {'it' if none == 1 else 'them'} {'is' if none == 1 else 'are'} missing." if none else "")}
    if var["type"] != "date":
        raise Problem("Choose a date, such as the day someone answered.")
    if by not in DATE_GROUPS:
        raise Problem("Dates go by year, quarter, month, week, month of the year, day of the week or hour of the day.")
    taken = set(df.columns) | set(_vars(meta))
    if o.get("into"):
        name = _name(o["into"], taken)
    else:
        stem, lower = f"{n[:50]}_{by}", {t.lower() for t in taken}
        name = next(x for x in (stem, *(f"{stem}{i}" for i in range(2, 10_000))) if x.lower() not in lower)
    when = pd.to_datetime(df[n], errors="coerce")
    have = when.dropna()
    if have.empty:
        raise Problem(f"{n} has no dates in it.")
    if by == "hour" and (have == have.dt.normalize()).all():
        raise Problem(f"{n} holds days with no time of day, so there are no hours to group by.")
    first, last = have.min(), have.max()

    def periods(freq):
        """Every period from the first date to the last, or only those with a date in them when there would be too many."""
        have_in = have.dt.to_period(freq)
        whole = (last.to_period(freq) - first.to_period(freq)).n + 1
        return pd.period_range(first, last, freq=freq) if whole <= MOST_PERIODS else pd.PeriodIndex(sorted(have_in.unique()), freq=freq)

    if by == "year":
        codes, labels = when.dt.year, {}
    elif by == "quarter":
        codes = when.dt.year * 10 + when.dt.quarter
        labels = {p.year * 10 + p.quarter: f"{MONTHS[3 * p.quarter - 3][:3]} to {MONTHS[3 * p.quarter - 1][:3]} {p.year}" for p in periods("Q")}
    elif by == "month":
        codes = when.dt.year * 100 + when.dt.month
        labels = {p.year * 100 + p.month: f"{MONTHS[p.month - 1][:3]} {p.year}" for p in periods("M")}
    elif by == "week":
        start = when.dt.normalize() - pd.to_timedelta(when.dt.day_of_week, unit="D")
        codes = start.dt.year * 10_000 + start.dt.month * 100 + start.dt.day
        labels = {d.year * 10_000 + d.month * 100 + d.day: f"Week of {d.day} {MONTHS[d.month - 1][:3]} {d.year}" for d in (p.start_time for p in periods("W-SUN"))}
    elif by == "month_of_year":
        codes, labels = when.dt.month, dict(enumerate(MONTHS, 1))
    elif by == "weekday":
        codes, labels = when.dt.day_of_week + 1, dict(enumerate(DAYS, 1))
    else:
        codes, labels = when.dt.hour, {h: f"{h:02d}:00 to {h:02d}:59" for h in range(24)}
    out = df.copy()
    out[name] = codes.astype("float64")
    made = int(out[name].nunique())
    word = DATE_GROUPS[by]
    # Only years are as far apart as their codes: a model would take December 2024 (202412) and January 2025 (202501) for 89 apart.
    measure = "ordinal" if by == "year" else "nominal"
    return {"df": out, "known": {name: {"label": f"{var.get('label') or n} ({word})", "values": {str(k): v for k, v in labels.items()}, "measure": measure}},
            "say": f"{name} made: {n} by {word}, in {_plural(made, 'group')}."}


SPANS = {"minutes": 1 / 1440, "hours": 1 / 24, "days": 1.0, "weeks": 7.0, "months": 365.25 / 12, "years": 365.25}


def _day(d: pd.Timestamp) -> str:
    return f"{d.day} {MONTHS[d.month - 1][:3]} {d.year}"


def _how_long_ago(meta, df, o):
    """Length of service from the day each person started, up to one day for everybody."""
    info, start = _vars(meta), _one(meta, o.get("start"))
    unit = str(o.get("unit") or "days")
    if info[start]["type"] != "date":
        raise Problem("Choose a date to count from, such as the day each person started.")
    if unit not in SPANS or unit in ("minutes", "hours"):
        raise Problem("How long ago a day was can be in days, weeks, months or years.")
    upto = pd.to_datetime(str(o["until"]), errors="coerce", format="ISO8601") if o.get("until") else pd.Timestamp.now()
    if pd.isna(upto):
        raise Problem("Give the date to count to as a day, such as 2025-06-30, or leave it empty.")
    upto = upto.tz_localize(None).normalize()
    spent = (upto - pd.to_datetime(df[start], errors="coerce").dt.normalize()).dt.total_seconds() / 86400 / SPANS[unit]
    later = spent < 0
    spent = spent.mask(later).round(2 if unit != "days" else 0)
    if not spent.notna().any():
        raise Problem(f"None of the dates in {start} is before {_day(upto)}.")
    taken = {t.lower() for t in [*df.columns, *info]}
    name = _name(o["into"], set(df.columns) | set(info)) if o.get("into") else next(x for x in (f"{unit}_since_{start}"[:60], *(f"{unit}_since_{start}"[:55] + str(i) for i in range(2, 10_000))) if x.lower() not in taken)
    out = df.copy()
    out[name] = spent.astype("float64")
    say = f"{name} made: the {unit} from {start} to {_day(upto)}, {_figure(spent.min())} to {_figure(spent.max())}."
    if n := int(later.sum()):
        say += f" {_cases(n)} {'has' if n == 1 else 'have'} a later date than that, and no figure here."
    label = clean_name(f"{unit.capitalize()} from {info[start].get('label') or start} to {_day(upto)}", 400)
    return {"df": out, "known": {name: {"label": label, "measure": "scale", "decimals": 0 if unit == "days" else 2}}, "say": say, "settled": {"until": upto.date().isoformat()}}


def in_date(meta, df, o):
    """Whether each thing that runs out was still in date on a day, given or
    today: yes on the day it runs out and before. lasts: the dates are when
    each was last done, and it is good for so many months. blank: what no
    date at all is taken for, left out or a no."""
    info, names = _vars(meta), _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose the dates things run out on.")
    into = [into] if isinstance(into := o.get("into") or [], str) else into
    if into and len(into) != len(names):
        raise Problem("Give one new name for each date.")
    for n in names:
        if info[n]["type"] != "date":
            raise Problem(f"{n} is not a date. Choose the date something runs out on.")
    on = pd.to_datetime(str(o["on"]), errors="coerce", format="ISO8601") if o.get("on") else pd.Timestamp.now()
    if pd.isna(on):
        raise Problem("Give the day to look at as a date, such as 2025-06-30, or leave it empty for today.")
    on = on.tz_localize(None).normalize()
    none = str(o.get("blank") or "leave")
    if none not in ("leave", "no"):
        raise Problem("A case with no date can be left out, or counted as not in date.")
    try:
        lasts = int(o.get("lasts") or 0)
    except (TypeError, ValueError):
        lasts = -1
    if not 0 <= lasts <= MOST_MONTHS:
        raise Problem(f"Say how long it lasts as 1 to {MOST_MONTHS} months.")
    span = f"{lasts // 12} years" if lasts > 12 and lasts % 12 == 0 else _plural(lasts, "month")
    out, known, made, told = df.copy(), {}, [], []
    for i, n in enumerate(names):
        day = pd.to_datetime(df[n], errors="coerce").dt.normalize()
        name = _name(into[i], set(out.columns) | set(info)) if into else free_name(f"{n[:50]}_{'lately' if lasts else 'in_date'}", [*out.columns, *info])
        gone, to_come = day.isna(), (day > on) & bool(lasts)              # booked, so not done yet: there may have been one before
        good = day >= (on - pd.DateOffset(months=lasts) if lasts else on)
        out[name] = good.astype("float64").where(~gone, 0.0 if none == "no" else np.nan).mask(to_come)
        named = expiry.lately_named(expiry.said_of(info[n]), span, _day(on)) if lasts else expiry.in_date_named(expiry.said_of(info[n]), _day(on))
        known[name] = {"label": clean_name(named, 400), "values": {"1": "Yes", "0": "No"}, "measure": "nominal"}
        made.append(name)
        told.append((int((good & ~to_come).sum()), int((~gone & ~to_come).sum()), int(gone.sum()), int(to_come.sum())))
    say = f"{_listed(made, "and")} made: whether each was " + (f"done in the {span} to {_day(on)}." if lasts else f"still in date on {_day(on)}, the last day included.")
    if len(names) == 1:
        say += f" {told[0][0]:,} of {_plural(told[0][1], 'case')} with a date {('was' if told[0][0] == 1 else 'were') if lasts else 'is' if told[0][0] == 1 else 'are'}."
    if blank := sum(t[2] for t in told):
        say += f" {_plural(blank, 'case' if len(names) == 1 else 'place')} with no date {'is' if blank == 1 else 'are'} {('counted as not done' if lasts else 'counted as not in date') if none == 'no' else 'left out'}."
    if ahead := sum(t[3] for t in told):
        say += f" {_plural(ahead, 'date')} after that day {'is' if ahead == 1 else 'are'} left out."
    return {"df": out, "known": known, "say": say, "settled": {"on": on.date().isoformat()}}


def group_answers(meta, df, o):
    """Answers put together under one name: Strongly agree and Agree as
    Agree, eleven small towns as Elsewhere. to: [{"from": [answers], "name"}],
    where no name leaves them out. An answer that nobody spoke of stays as it
    is, so that next month's new town is not lost. Several questions with the
    same answers are done alike."""
    info, names = _vars(meta), _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose the variable whose answers you want to put together.")
    if dates := [n for n in names if info[n]["type"] == "date"]:
        raise Problem(f"{dates[0]} holds dates. Group dates puts them together by the month, the quarter or the year.")
    asked = [(list(g["from"]), clean_name(g.get("name"), 200)) for g in o.get("to") or [] if isinstance(g, dict) and isinstance(g.get("from"), list) and g["from"]]
    if not asked:
        raise Problem("Tick the answers to put together, and say what to call them.")
    goes = {}
    for answers, name in asked:
        for a in answers:
            if goes.setdefault(code_key(a), name) != name:
                raise Problem(f"{code_key(a)} is to go in two places. Take it out of one of them.")
    there, out, known, made, said = apply_missing(df, meta), df.copy(), {}, [], []
    codes: dict[str, int] = {}                          # the same across all of them, so that one question can be set beside another
    held = {n: [json_value(v) for v in sorted(there[n].dropna().unique(), key=lambda v: str(v).casefold() if isinstance(v, str) else v)] for n in names}
    called = lambda n, a: (info[n].get("values") or {}).get(code_key(a)) or code_key(a)
    if not any(code_key(a) in goes for n in names for a in held[n]):
        raise Problem("No case has any of those answers.")
    listed = {n: list(dict.fromkeys([*(k for k in (info[n].get("values") or {}) if k in {code_key(a) for a in held[n]}), *(code_key(a) for a in held[n])])) for n in names}
    for n in names:
        for k in listed[n]:
            to = goes.get(k, called(n, k))
            if to and to not in codes:
                codes[to] = len(codes) + 1
    if len(codes) > 200:
        raise Problem(f"That leaves {len(codes):,} answers. Put more of them together.")
    for i, n in enumerate(names):
        into = o.get("into") if len(names) == 1 else None
        name = _name(into, set(out.columns) | set(info)) if into else free_name(f"{n[:50]}_grouped", [*out.columns, *info])
        new = {k: codes.get(goes.get(k, called(n, k))) for k in listed[n]}
        out[name] = there[n].map({v: new.get(code_key(v)) for v in there[n].dropna().unique()}).astype("float64")
        way = [c for k in listed[n] if (c := new[k])]
        still = info[n].get("measure") == "ordinal" and way == sorted(way)              # Never and Always put together is no longer an order
        label = clean_name(o.get("label") if len(names) == 1 else "", 400) or clean_name(f"{info[n].get('label') or n} (grouped)", 400)
        values = {str(c): t for t, c in codes.items() if c in way or len(names) > 1}
        known[name] = {"label": label, "values": values, "numbered": dict(values), "measure": "ordinal" if still else "nominal"}          # numbered: for the same change made on next month's file (later.py)
        made.append(name)
        away = int(there[n].isin([v for v in there[n].dropna().unique() if goes.get(code_key(v)) == ""]).sum())
        if away:
            said.append(f"{_plural(away, 'case')} {'is' if away == 1 else 'are'} left out of {name}.")
    together = [(t, sum(1 for k in {k for n in names for k in listed[n]} if goes.get(k) == t)) for t in dict.fromkeys(goes.values()) if t]
    say = f"{_listed(made, 'and')} made" + (": " + ", ".join(f"“{t}” is {_plural(k, 'answer')} together" for t, k in together if k > 1)[:300] if any(k > 1 for _, k in together) else "") + "."
    return {"df": out, "known": known, "say": " ".join([say, *said[:3]])}


MOST_GROUPS = 20


def make_groups(meta, df, o):
    """Groups of a person's own, each with the condition that puts a case in
    it: under 25 and in the North, a long contract that is dear. The first
    that fits is the one. rest: what everybody else is called, or nothing for
    leaving them out. A case that would be in a group or out of it by an
    answer it does not have is in none, and not with everybody else."""
    info, asked = _vars(meta), [g for g in o.get("groups") or [] if isinstance(g, dict) and str(g.get("expr") or "").strip()]
    if not asked:
        raise Problem("Say which cases go in the first group.")
    if len(asked) > MOST_GROUPS:
        raise Problem(f"Make up to {MOST_GROUPS} groups at once.")
    names = [clean_name(g.get("name"), 200) or (chosen.in_words(g["expr"], meta["variables"]) or "").replace("“", "").replace("”", "") or clean_name(g["expr"], 200) for g in asked]
    rest = clean_name(o.get("rest"), 200)
    if twice := next((n for i, n in enumerate([*names, rest]) if n and n.casefold() in {x.casefold() for x in names[:i]}), None):
        raise Problem(f"Two groups are called “{twice}”. Give each a name of its own.")
    there, code = apply_missing(df, meta), pd.Series(np.nan, index=df.index, dtype="float64")
    unsure, both = pd.Series(False, index=df.index), 0
    for i, (g, name) in enumerate(zip(asked, names), 1):
        try:
            fits = pd.to_numeric(pd.Series(evaluate(g["expr"], there), index=df.index), errors="coerce")
        except FormulaError as e:
            raise Problem(f"{name}: {e}") from None
        yes = fits.notna() & (fits != 0)
        both += int((yes & code.notna()).sum())
        unsure |= fits.isna() & code.isna()              # not known of this group, so not known to be in a later one either
        code = code.mask(yes & code.isna() & ~unsure, float(i))
        if not yes.any():
            raise Problem(f"No case is in “{name}”.")
    left = code.isna()
    if rest:
        code = code.mask(left & ~unsure, float(len(names) + 1))
    label = clean_name(o.get("label"), 400) or ("Groups made of " + _listed([info[n].get("label") or n for n in dict.fromkeys(n for g in asked for n in names_used(g["expr"])) if n in info], "and"))[:400]
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name(_as_a_name(label), [*df.columns, *info])
    out[into] = code
    called = [*names, *([rest] if rest and (code == len(names) + 1).any() else [])]
    say = f"{into} made: " + ", ".join(f"{int((code == i).sum()):,} in “{n}”" for i, n in enumerate(called, 1)) + "."
    if none := int(code.isna().sum()):
        say += f" {_plural(none, 'case')} {'is' if none == 1 else 'are'} in no group" + (", for want of an answer." if int((left & unsure).sum()) == none else ".")
    if both:
        say += f" {_plural(both, 'case')} {'fits' if both == 1 else 'fit'} more than one, and {'is' if both == 1 else 'are'} in the first."
    return {"df": out, "known": {into: {"label": label, "values": {str(i): n for i, n in enumerate(called, 1)}, "measure": "nominal"}}, "say": say}


def _as_a_name(words: str) -> str:
    """A name a formula can use, from words of any kind: Young in the North is young_in_the_north."""
    bare = re.sub(r"\W+", "_", plain_letters(words).lower(), flags=re.A).strip("_")[:40].strip("_")
    return bare if bare[:1].isalpha() and NAME_RE.match(bare) else f"group_{bare}".strip("_")


MOST_MONTHS = 120


def ends_within(meta, df, o):
    """Whether each runs out in the months from a day, given or today: the
    contracts to renew by the spring, and the MOTs to book. What ran out
    before that day is a no, as in_date says more of it."""
    info = _vars(meta)
    n = _one(meta, o.get("var"), "Choose the date something runs out on.")
    if info[n]["type"] != "date":
        raise Problem(f"{n} is not a date. Choose the date something runs out on.")
    try:
        months = int(o.get("months") or 3)
    except (TypeError, ValueError):
        months = 0
    if not 1 <= months <= MOST_MONTHS:
        raise Problem(f"Look between 1 and {MOST_MONTHS} months ahead.")
    on = pd.to_datetime(str(o["on"]), errors="coerce", format="ISO8601") if o.get("on") else pd.Timestamp.now()
    if pd.isna(on):
        raise Problem("Give the day to look from as a date, such as 2025-06-30, or leave it empty for today.")
    on = on.tz_localize(None).normalize()
    last = on + pd.DateOffset(months=months)
    day = pd.to_datetime(df[n], errors="coerce").dt.normalize()
    if not day.notna().any():
        raise Problem(f"No case has a date in {n}.")
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name(f"{n[:50]}_soon", [*df.columns, *info])
    out[into] = ((day >= on) & (day <= last)).astype("float64").where(day.notna())
    k, left = int((out[into] == 1).sum()), int(day.isna().sum())
    say = f"{into} made: {k:,} of {_plural(int(day.notna().sum()), 'case')} with a date {'runs' if k == 1 else 'run'} out from {_day(on)} to {_day(last)}." + (f" {_plural(left, 'case')} with no date {'is' if left == 1 else 'are'} left out." if left else "")
    return {"df": out, "known": {into: {"label": clean_name(expiry.soon_named(expiry.said_of(info[n]), _day(on), _day(last)), 400), "values": {"1": "Yes", "0": "No"}, "measure": "nominal"}},
            "say": say, "settled": {"on": on.date().isoformat()}}


_LONG = {"minutes": 60, "hours": 3_600, "days": 86_400, "weeks": 604_800}


def on_time(meta, df, o):
    """Whether each came by the day it was due: a yes on that day and before.
    What has not come yet is late once the day has gone by, on the day given
    or today, and nothing can be said of it until then. within: a number that
    says how long each had, in unit, from the date in due: 8 hours from when
    a ticket was opened."""
    info = _vars(meta)
    due, came = _one(meta, o.get("due"), "Choose the date each was due."), _one(meta, o.get("came"), "Choose the date each came.")
    if any(info[n]["type"] != "date" for n in (due, came)):
        raise Problem("Choose two dates: the day each was due and the day it came.")
    if due == came:
        raise Problem("Choose two different dates.")
    on = pd.to_datetime(str(o["on"]), errors="coerce", format="ISO8601") if o.get("on") else pd.Timestamp.now()
    if pd.isna(on):
        raise Problem("Give the day to look at as a date, such as 2025-06-30, or leave it empty for today.")
    on = on.tz_localize(None)
    a, b = (pd.to_datetime(df[n], errors="coerce") for n in (due, came))
    allowed = _one(meta, o["within"]) if o.get("within") else None
    if allowed:
        if info[allowed]["type"] != "number" or o.get("unit") not in _LONG:
            raise Problem("Choose the number that says how long each had, and whether it is in minutes, hours, days or weeks.")
        had = pd.to_numeric(df[allowed].mask(missing_mask(df[allowed], info[allowed])), errors="coerce").astype("float64")
        a = a + pd.to_timedelta(had * _LONG[o["unit"]], unit="s").astype("timedelta64[ns]")
    to_the_minute = bool(allowed and o["unit"] in ("minutes", "hours"))
    if not to_the_minute:
        on = on.normalize()
    if not to_the_minute and (a.dropna() == a.dropna().dt.normalize()).all():             # due on a day, whatever the time
        b = b.dt.normalize()
    if not (a.notna() & b.notna()).any():
        raise Problem(f"No case has both {due} and {came}.")
    overdue = a.notna() & b.isna() & ((a if to_the_minute else a.dt.normalize()) < on)
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name(f"{came[:50]}_on_time", [*df.columns, *info])
    out[into] = (b <= a).astype("float64").where(a.notna() & (b.notna() | overdue))
    label = lambda n: info[n].get("label") or n
    past = re.sub(r" \([^()]{1,12}\)$", "", label(allowed)) if allowed else label(due)          # within SLA, whose label has the hours in brackets
    by = f"{'within' if allowed else 'by'} {past}"
    n, yes, to_come = int(out[into].notna().sum()), int((out[into] == 1).sum()), int((a.notna() & b.isna() & ~overdue).sum())
    say = f"{into} made: {yes:,} of {_plural(n, 'case')} came {by}{'' if to_the_minute else ', the day itself included'}."
    if k := int(overdue.sum()):
        say += f" {_plural(k, 'case')} with no {label(came)} {'was' if k == 1 else 'were'} already past {past} on {_day(on)}, and {'counts' if k == 1 else 'count'} as late."
    if to_come:
        say += f" {_plural(to_come, 'case')} still to come {'is' if to_come == 1 else 'are'} left out."
    known = {into: {"label": clean_name(f"{label(came)} {by}", 400), "values": {"1": "Yes", "0": "No"}, "measure": "nominal"}}
    return {"df": out, "known": known, "say": say, "settled": {"on": on.isoformat(timespec="minutes") if to_the_minute else on.date().isoformat()}}


def overdue(meta, df, o):
    """What was due before the day given, or today, and is not done: a yes or
    a no. finished: the answers of the status that mean it is."""
    info = _vars(meta)
    due, state = _one(meta, o.get("due"), "Choose the date each is due."), _one(meta, o.get("status"), "Choose what says whether each is done.")
    if info[due]["type"] != "date":
        raise Problem(f"{due} is not a date. Choose the date each is due.")
    if info[state]["type"] == "date":
        raise Problem(f"{state} is a date. To see which came by the day they were due, ask whether each was on time.")
    over = o.get("finished")
    if not isinstance(over, list) or not over:
        raise Problem(f"Say which answers of {state} mean that a case is done.")
    on = pd.to_datetime(str(o["on"]), errors="coerce", format="ISO8601") if o.get("on") else pd.Timestamp.now()
    if pd.isna(on):
        raise Problem("Give the day to look at as a date, such as 2025-06-30, or leave it empty for today.")
    on = on.tz_localize(None).normalize()
    when = pd.to_datetime(df[due], errors="coerce")
    if not when.notna().any():
        raise Problem(f"No case has a date in {due}.")
    if info[state]["type"] == "number":
        done = df[state].isin([_number(x, f"“{x}” is not a number, and {state} is one.") for x in over])
    else:
        done = df[state].map(text_key).isin({text_key(x) for x in over})
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name("overdue", [*df.columns, *info])
    out[into] = ((when.dt.normalize() < on) & ~done.fillna(False).astype(bool)).astype("float64").where(when.notna())
    k, n, left = int((out[into] == 1).sum()), int(when.notna().sum()), int(when.isna().sum())
    say = f"{into} made: {k:,} of {_plural(n, 'case')} {'was' if k == 1 else 'were'} due before {_day(on)} and {'is' if k == 1 else 'are'} not done."
    if left:
        say += f" {_plural(left, 'case')} with no {info[due].get('label') or due} {'is' if left == 1 else 'are'} left out."
    return {"df": out, "known": {into: {"label": f"Overdue on {_day(on)}", "values": {"1": "Yes", "0": "No"}, "measure": "nominal"}}, "say": say, "settled": {"on": on.date().isoformat()}}


def past_limit(meta, df, o):
    """Whether each is past the limit beside it, a yes or a no: stock at or
    below its reorder level, a speed above the limit on that road."""
    info = _vars(meta)
    n, limit = _one(meta, o.get("var"), "Choose what was counted or measured."), _one(meta, o.get("limit"), "Choose the limit for each.")
    if any(info[x]["type"] != "number" for x in (n, limit)):
        raise Problem("Choose two numbers: what each has and the limit for it.")
    if n == limit:
        raise Problem("Choose two different numbers.")
    how = o.get("how") or "above"
    ways = {"above": lambda a, b: a > b, "at_or_above": lambda a, b: a >= b, "below": lambda a, b: a < b, "at_or_below": lambda a, b: a <= b}
    if how not in ways:
        raise Problem("Past a limit is above, at_or_above, below or at_or_below it.")
    a, b = (df[x].mask(missing_mask(df[x], info[x])).astype("float64") for x in (n, limit))
    both = a.notna() & b.notna()
    if not both.any():
        raise Problem(f"No case has both {n} and {limit}.")
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name(f"{n[:40]}_{how}_limit", [*df.columns, *info])
    out[into] = ways[how](a, b).astype("float64").where(both)
    bare = lambda x: re.sub(r" \([^()]{1,12}\)$", "", info[x].get("label") or x)
    k, left = int((out[into] == 1).sum()), int((~both).sum())
    said = f"{bare(n)} {how.replace('_', ' ')} {bare(limit)}"
    say = f"{into} made: {k:,} of {_plural(int(both.sum()), 'case')} {'has' if k == 1 else 'have'} {said}." + (f" {_plural(left, 'case')} without both {'is' if left == 1 else 'are'} left out." if left else "")
    return {"df": out, "known": {into: {"label": clean_name(said, 400), "values": {"1": "Yes", "0": "No"}, "measure": "nominal"}}, "say": say}


def since_last(meta, df, o):
    """What was used between one reading of a meter and the next: how far
    each is above the one before it in time, of the same meter."""
    info = _vars(meta)
    n, at = _one(meta, o.get("var"), "Choose the reading."), _one(meta, o.get("time"), "Choose the date each was read on.")
    of = _one(meta, o["by"]) if o.get("by") else None
    if info[n]["type"] != "number":
        raise Problem(f"{n} is {'text' if info[n]['type'] == 'text' else 'a date'}, and a reading is a number.")
    if info[at]["type"] not in ("date", "number"):
        raise Problem(f"{at} is text, so it cannot say which reading came first. Choose a date.")
    if len({n, at, of}) < 3:
        raise Problem("Choose a different variable for each.")
    went, back = meters.since_last(df[n], df[at], df[of] if of else None)
    if not went.notna().any():
        raise Problem(f"No reading of {n} has one before it" + (f" of the same {of}." if of else "."))
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name(f"{n[:50]}_since_last", [*df.columns, *info])
    out[into] = went
    label = info[n].get("label") or n
    known = {into: {"label": clean_name(meters.named_since(label), 400), "measure": "scale", **({"decimals": info[n]["decimals"]} if info[n].get("decimals") is not None else {})}}
    without = int((df[n].notna() & went.isna()).sum()) - back
    say = f"{into} made: how far each {label} is above the one before" + (f" for the same {info[of].get('label') or of}." if of else ".") + f" {_plural(without, 'reading')} with none before {'has' if without == 1 else 'have'} no figure."
    if back:
        say += f" {_plural(back, 'reading')} {'is' if back == 1 else 'are'} lower than the one before, as when a meter is changed, and {'has' if back == 1 else 'have'} none either."
    return {"df": out, "known": known, "say": say}


def once_for_each(meta, df, o):
    """An order's total, on the first row of each order and no other, so that
    it is counted once however many rows the order has."""
    info = _vars(meta)
    n, of = _one(meta, o.get("var"), "Choose the amount."), _one(meta, o.get("by"), "Choose what it is counted once for.")
    if info[n]["type"] != "number":
        raise Problem(f"{n} is {'text' if info[n]['type'] == 'text' else 'a date'}, and only a number can be added up.")
    if n == of:
        raise Problem("Choose a different variable for each.")
    label, whose = info[n].get("label") or n, info[of].get("label") or of
    if n_ := int((df[df[n].notna()].groupby(of, observed=True)[n].nunique() > 1).sum()):
        raise Problem(f"{label} is not the same on every row of {_plural(n_, whose)}, so there is no one figure for each.")
    once = once_each.once_each(df[n], df[of])
    out, into = df.copy(), _name(o["into"], set(df.columns) | set(info)) if o.get("into") else free_name(f"{n[:50]}_once", [*df.columns, *info])
    out[into] = once
    named, unit = re.fullmatch(r"(.*?)( \([^()]{1,12}\))?", label, re.S).groups()
    known = {into: {"label": clean_name(f"{named}, once for each {whose}{unit or ''}", 400), "measure": "scale", **({"decimals": info[n]["decimals"]} if info[n].get("decimals") is not None else {})}}
    empty = int((df[n].notna() & once.isna()).sum())
    return {"df": out, "known": known, "say": f"{into} made: {label} on the first row of each {whose}, and empty on the {_plural(empty, 'other row')}."}


def time_between(meta, df, o):
    """How long from one date to another for each case, and whether the
    second has come at all: what a question such as "how long until a case
    is closed" is answered from. A case still open is counted as far as the
    last date there is (or the date given), and a second variable says that
    it is not over yet, so that an analysis of times can allow for it. With
    no second date it is how long ago each was, on the day given or today."""
    info = _vars(meta)
    if o.get("shifts"):
        return _each_shift(meta, df, o)
    if not o.get("end"):
        return _how_long_ago(meta, df, o)
    start, end = _one(meta, o.get("start")), _one(meta, o.get("end"))
    if start != end and all(info[n]["type"] == "text" for n in (start, end)):
        return _between_times(meta, df, o, start, end)
    if any(info[n]["type"] != "date" for n in (start, end)):
        raise Problem("Choose two dates, such as the day a case was opened and the day it was closed.")
    if start == end:
        raise Problem("Choose two different dates.")
    unit, so_far = str(o.get("unit") or "days"), str(o.get("open") or "so_far") != "leave"
    if unit not in SPANS:
        raise Problem("The time can be in minutes, hours, days, weeks, months or years.")
    whole = str(o.get("days") or "between") if unit == "days" else "between"
    if whole not in ("between", "all", "weekdays"):
        raise Problem("Days can be counted between the two dates, with both of them, or as weekdays only.")
    a, b = (pd.to_datetime(df[n], errors="coerce") for n in (start, end))
    timed = any((x.dropna() != x.dropna().dt.normalize()).any() for x in (a, b))
    by_clock = unit in ("minutes", "hours")
    if by_clock and not timed:
        raise Problem(f"{start} and {end} hold days with no time of day, so count in days or longer.")
    if not by_clock:                        # days as a calendar counts them: Monday evening to Tuesday morning is one
        a, b = a.dt.normalize(), b.dt.normalize()
    if not (a.notna() & b.notna()).any():
        raise Problem(f"No case has both {start} and {end}.")
    now, dates = pd.Timestamp.now(), pd.concat([a, b]).dropna()
    last = dates[dates <= now].max() if (dates <= now).any() else dates.max()          # a year typed as 2205 is not when the file was made
    if o.get("until"):
        given = pd.to_datetime(str(o["until"]), errors="coerce", format="ISO8601")
        if pd.isna(given):
            raise Problem("Give the date to count to as a day, such as 2025-06-30, or leave it empty.")
        last = given + pd.Timedelta(hours=24, seconds=-1) if by_clock and given == given.normalize() and ":" not in str(o["until"]) else given        # to the end of the day named
    taken = {t.lower() for t in [*df.columns, *info]}

    def named(asked, stem):
        if asked:
            return _name(asked, set(df.columns) | set(info))
        return next(x for x in (stem, *(f"{stem}{i}" for i in range(2, 10_000))) if x.lower() not in taken)

    off = whole != "between" and dated.time_off(*(info[n].get("label") or n for n in (start, end)))
    long, over = named(o.get("into"), "days_off" if off else f"{unit}_to_{end}"[:60]), named(o.get("into_event"), f"{end[:50]}_yet") if so_far else None
    if long == over:
        raise Problem("Give the two new variables different names.")
    came = b.notna() & ~(b > last) if o.get("until") and so_far else b.notna()
    counted_to = b.where(came, last) if so_far else b
    spent = (counted_to - a).dt.total_seconds() / 86400 / SPANS[unit]
    label = lambda n: info[n].get("label") or n
    late = dated.against_a_target(label(start), label(end))         # early is below 0, and no slip in the dates
    back = spent < 0 if not late else pd.Series(False, index=spent.index)
    spent = spent.mask(back)
    if whole == "all":
        spent = spent + 1
    elif whole == "weekdays":
        known_ = spent.notna()
        spent[known_] = np.busday_count(a[known_].to_numpy().astype("datetime64[D]"), counted_to[known_].to_numpy().astype("datetime64[D]") + np.timedelta64(1, "D")).astype("float64")
    if unit != "days":
        spent = spent.round(2)
    out, known = df.copy(), {}
    out[long] = spent.astype("float64")
    said = ("Weekdays" if whole == "weekdays" else "Every day") + f" from {label(start)} to {label(end)}, both counted"
    known[long] = {"label": clean_name(f"Days off ({'weekdays' if whole == 'weekdays' else 'every day'})" if off else said if whole != "between" else f"{unit.capitalize()} after {label(start)}" if late else f"Time from {label(start)} to {label(end)} ({unit})", 400), "measure": "scale", "decimals": 0 if unit == "days" else 2}
    if over:
        out[over] = came.astype("float64").where(a.notna() | b.notna())
        known[over] = {"label": clean_name(f"{label(end)}: has it come?", 400), "values": {"1": "Yes", "0": "Not yet"}, "measure": "nominal"}
    if not spent.notna().any():
        raise Problem(f"{end} is before {start} for every case. Swap the two dates round.")
    waiting = int((~came & a.notna() & ~back).sum())
    say = [f"{long} made: the {'weekdays' if whole == 'weekdays' else unit} from {start} to {end}{', both counted' if whole != 'between' else ''}, {_figure(spent.min())} to {_figure(spent.max())}."]
    if whole == "weekdays":
        say.append("Public holidays that fall on a weekday are counted too, as Tally does not know which they are where you are.")
    elif whole == "between" and unit == "days" and dated.time_off(label(start), label(end)) and (none := int((spent == 0).sum())):
        say.append(f"{_cases(none)} {'has' if none == 1 else 'have'} the same day for both, and so 0 days. To count that as a day off, undo this and choose to count the first day and the last.")
    if late:
        say.append(f"{_cases(int((spent > 0).sum()))} came after it, and {int((spent < 0).sum()):,} before it, as numbers below 0.")
    if waiting and over:
        say.append(f"{_cases(waiting)} {'has' if waiting == 1 else 'have'} no {end}{f' by {_day(last)}' if o.get('until') else ''}, so {'it is' if waiting == 1 else 'they are'} counted as far as {_day(last)}{'' if o.get('until') else ', the last date there is'}, and {over} says that {'it is' if waiting == 1 else 'they are'} not over yet.")
    elif waiting:
        say.append(f"{_cases(waiting)} {'has' if waiting == 1 else 'have'} no {end}, and so no time.")
    if wrong := int((back & came).sum()):
        say.append(f"{_cases(wrong)} {'has' if wrong == 1 else 'have'} no time, because {end} comes before {start}: check those dates.")
    if ahead := int((back & ~came).sum()):
        say.append(f"{_cases(ahead)} {'has' if ahead == 1 else 'have'} no time, because {start} comes after {_day(last)}.")
    return {"df": out, "known": known, "say": " ".join(say)}


OLDEST = 120


def age(meta, df, o):
    """How old each person was, in whole years, as people say their age: on
    the day in another variable, such as the day they answered, or on one day
    for everybody. Left empty, that is today, which is kept with the change so
    that it comes to the same if it is made again."""
    info, born = _vars(meta), _one(meta, o.get("start"))
    if info[born]["type"] != "date":
        raise Problem("Choose the variable that holds dates of birth.")
    at = _one(meta, o["end"]) if o.get("end") else None
    if at == born:
        raise Problem("Choose two different dates.")
    if at and info[at]["type"] != "date":
        raise Problem("Choose a date for the day to give ages on, such as the day of the visit.")
    birth, settled = pd.to_datetime(df[born], errors="coerce"), {}
    if at:
        when = pd.to_datetime(df[at], errors="coerce")
    else:
        day = pd.to_datetime(str(o["on"]), errors="coerce", format="ISO8601") if o.get("on") else pd.Timestamp.now().normalize()
        if pd.isna(day):
            raise Problem("Give the day as a date, such as 2025-06-30, or leave it empty for today.")
        day, settled = day.tz_localize(None).normalize(), {"on": day.date().isoformat()}
        when = pd.Series(day, index=df.index)
    if not (birth.notna() & when.notna()).any():
        raise Problem(f"No case has both {born} and {at}." if at else f"{born} has no dates in it.")
    before = when.dt.month * 100 + when.dt.day < birth.dt.month * 100 + birth.dt.day          # the birthday is still to come that year
    years = (when.dt.year - birth.dt.year - before.astype(int)).astype("float64").where(birth.notna() & when.notna())
    unborn, old = years < 0, years > OLDEST
    years = years.mask(unborn | old)
    if not years.notna().any():
        raise Problem(f"None of the dates in {born} gives an age from 0 to {OLDEST}. Check that they are dates of birth.")
    taken = {t.lower() for t in [*df.columns, *info]}
    name = _name(o["into"], set(df.columns) | set(info)) if o.get("into") else next(x for x in ("Age", f"{born[:50]}_age", *(f"{born[:50]}_age{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    out = df.copy()
    out[name] = years
    on = f"at {info[at].get('label') or at}" if at else f"on {_day(day)}"
    say = [f"{name} made: ages {on}, {_figure(years.min())} to {_figure(years.max())}."]
    for wrong, why in ((unborn, f"{born} is after {at or _day(day)}"), (old, f"it would be over {OLDEST}")):
        if n := int(wrong.sum()):
            say.append(f"{_cases(n)} {'has' if n == 1 else 'have'} no age, because {why}: check {'that date' if n == 1 else 'those dates'}.")
    return {"df": out, "known": {name: {"label": clean_name(f"Age {on}", 400), "measure": "scale", "decimals": 0}}, "say": " ".join(say), "settled": settled}


SHORT = 3               # hours: where most are shorter than this, one that seems to end the next day may only be early


def _each_shift(meta, df, o):
    """The hours of each day of a time sheet, and of the week. {"shifts": [[start, end], ...]}"""
    info = _vars(meta)
    given = o["shifts"] if isinstance(o["shifts"], list) else []
    if not given or not all(isinstance(p, list) and len(p) == 2 for p in given):
        raise Problem("Give each start with its finish.")
    pairs = [(_one(meta, a), _one(meta, b)) for a, b in given]
    label = lambda n: info[n].get("label") or n
    whats = {(a, b): what for a, b, what in amounts.each_shift({n: label(n) for p in pairs for n in p})}
    out, known, more, made = df, {}, [], {}
    for start, end in pairs:
        what = whats.get((start, end)) or start
        got = _between_times(meta, out, {"unit": "hours", "into": (new := free_name(amounts.hours_of(what), [*out.columns, *info]))}, start, end)
        out, known, made = got["df"], {**known, **got["known"]}, {**made, what: new}
        if rest := got["say"].partition(". ")[2]:
            more.append(f"{what}: {rest}")
    all_made = list(made.values())
    say = [f"{', '.join(all_made[:-1])}{' and ' if len(all_made) > 1 else ''}{all_made[-1]} made, each the hours from a start to its finish."]
    if len(made) == len(pairs) and (by := amounts.adds_up(list(made))):
        total = free_name("Hours_worked", [*out.columns, *info])
        on = [n for w, n in made.items() if by[w] > 0]
        off = [n for w, n in made.items() if by[w] < 0]
        out = out.assign(**{total: (out[on].sum(axis=1, min_count=1) - out[off].sum(axis=1)).round(2)})
        known[total] = {"label": f"Hours worked{', less breaks' if off else ''}", "measure": "scale", "decimals": 2}
        say.append(f"{total} adds them up{', less ' + ' and '.join(off) if off else ''}. One with no times adds nothing to it.")
    return {"df": out, "known": known, "say": " ".join([*say, *more])}


def _between_times(meta, df, o, start: str, end: str):
    """From one time of day to another, in hours: 09:05 to 5.30 pm is a
    shift, and 22:30 to 07:15 a night. One that ends earlier on the clock
    than it began ends the next day. Waits, most of them under an hour, are
    in minutes, and someone seen five minutes before they were due waited
    minus five, not most of a day."""
    info = _vars(meta)
    read = {}
    for n in (start, end):
        hours = {a: amounts.time_of_day(a) for a in df[n].dropna().unique()}
        read[n] = df[n].map(hours).astype("float64")
        if read[n].notna().sum() < 0.8 * df[n].notna().sum() or not read[n].notna().any():
            other = next((a for a, at in hours.items() if at is None), "")
            raise Problem(f"Choose two dates, or two times of day such as 09:05 and 5:30 pm. {n} holds answers such as “{str(other)[:40]}”.")
    # Each different pair is worked out once, however many cases have it.
    (at_a, firsts), (at_b, seconds) = (pd.factorize(df[n]) for n in (start, end))
    both = np.where((at_a >= 0) & (at_b >= 0), at_a.astype("int64") * max(1, len(seconds)) + at_b, -1)
    each, which = np.unique(both, return_inverse=True)
    firsts, seconds = list(firsts), list(seconds)
    pairs = [(firsts[c // len(seconds)], seconds[c % len(seconds)]) if c >= 0 else None for c in each.tolist()]
    long_ = amounts.hours_between([p for p in pairs if p])
    spent = pd.Series(np.array([long_[p][0] if p in long_ else np.nan for p in pairs], dtype="float64")[which], index=df.index)
    if not spent.notna().any():
        raise Problem(f"No case has both {start} and {end}.")
    turned = np.array([long_[p][1] if p in long_ else "" for p in pairs], dtype=object)[which]
    early = 0
    night = pd.Series(turned == "night", index=df.index)
    if (usual := spent.where(~night, np.minimum(spent, 24 - spent)).median()) < SHORT:
        soon = night & (24 - spent <= SHORT)
        spent, early = spent.where(~soon, spent - 24), int(soon.sum())
    unit = o.get("unit") if o.get("unit") in ("minutes", "hours") else "minutes" if usual < 1 else "hours"
    if unit == "minutes":
        spent = spent * 60
    spent = spent.round(2)
    out = df.copy()
    taken = {t.lower() for t in [*df.columns, *info]}
    label = lambda n: info[n].get("label") or n
    worked = dated.who_worked([label(n) for n in info]) if dated.a_shift(label(start), label(end)) else ""          # hours to be added up, for each of them
    stem = f"{unit}_{worked}" if worked else f"{unit}_to_{end}"[:60]
    long = _name(o["into"], set(df.columns) | set(info)) if o.get("into") else next(x for x in (stem, *(f"{stem}{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    out[long] = spent
    say = [f"{long} made: the {unit} from {start} to {end}, {_figure(spent.min())} to {_figure(spent.max())}."]
    if halves := int((turned == "half").sum()):
        say.append(f"{_cases(halves)} {'has' if halves == 1 else 'have'} no am or pm and {'ends' if halves == 1 else 'end'} earlier on the clock than {'it starts' if halves == 1 else 'they start'}, as 9:00 to 5:30 does, so the shorter time between the two was taken.")
    if early:
        say.append(f"{_cases(early)} {'has' if early == 1 else 'have'} {label(end)} a little before {label(start)}, so {'that is' if early == 1 else 'those are'} below 0.")
    if nights := int(night.sum()) - early:
        say.append(f"{_cases(nights)} {'ends' if nights == 1 else 'end'} earlier on the clock than {'it starts' if nights == 1 else 'they start'}, so {'it is' if nights == 1 else 'they are'} taken to end the next day.")
    if lost := sum(int((read[n].isna() & df[n].notna()).sum()) for n in (start, end)):
        say.append(f"{_plural(lost, 'answer')} could not be read as a time of day.")
    return {"df": out, "known": {long: {"label": clean_name(f"{unit.capitalize()} {worked} ({label(start)} to {label(end)})" if worked else f"Time from {label(start)} to {label(end)} ({unit})", 400), "measure": "scale", "decimals": 0 if unit == "minutes" and (spent.dropna() % 1 == 0).all() else 2}}, "say": " ".join(say)}


def _figure(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def tidy_text(meta, df, o):
    """Give each answer of a text variable one spelling: the commonest of
    those that differ only in how they are typed (datasets.one_answer). With
    slips, an answer or two that are one letter from a common one become it
    too (same_words.slips)."""
    names = [n for n in _need(meta, o.get("vars")) if _vars(meta)[n]["type"] == "text"]
    if not names:
        raise Problem("Choose the text variables to tidy.")
    out, changed, corrected = df.copy(), 0, {}
    for n in names:
        col = df[n]
        # a value marked as missing is a code, and keeps its spelling
        have = col[~missing_mask(col, _vars(meta)[n])].dropna()
        new = col.copy()
        new.loc[have.index] = have.map(best_spelling(have.value_counts(sort=False).to_dict()))
        if o.get("slips") and (slipped := same_words.slips(new.loc[have.index].value_counts(sort=False).to_dict())):
            new.loc[have.index] = new.loc[have.index].replace(slipped)
            corrected |= slipped
        changed += int((new.loc[have.index] != have).sum())
        out[n] = new
    if not changed:
        raise Problem("There is nothing to tidy.")
    return {"df": out, "say": f"{changed:,} value{'s' if changed != 1 else ''} respelt in {len(names):,} variable{'s' if len(names) != 1 else ''}."
            + (f" {_listed([f'“{a}” is now “{b}”' for a, b in list(corrected.items())[:3]], 'and')}{f', and {len(corrected) - 3} more were corrected' if len(corrected) > 3 else ''}." if corrected else "")}


def fill_down(meta, df, o):
    """Each blank takes the last value above it, where a group is named on its first row only."""
    names = _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose the variables to fill down.")
    by = _one(meta, o["by"]) if o.get("by") else None                 # an order's own first row, and not the one before it
    out, filled = df.copy(), 0
    for n in names:
        col = df[n].mask(df[n].astype(str).str.strip().eq("")) if _vars(meta)[n]["type"] == "text" else df[n]
        new = col.fillna(col.groupby(df[by]).ffill()) if by else col.ffill()
        filled += int((col.isna() & new.notna()).sum())
        out[n] = new
    if not filled:
        raise Problem("There is no blank with a value above it to take.")
    return {"df": out, "say": f"{filled:,} blank{'s' if filled != 1 else ''} filled with the value above, in {len(names):,} variable{'s' if len(names) != 1 else ''}."}


def section_names(meta, df, o):
    """Rows that only name the part of the table under them, or name it and
    hold its totals, become a variable, Section, in front: each row below has
    its own, and the rows of names go."""
    from .later import ROW
    from .layout import parts_above, section_rows

    var, info = _one(meta, o.get("var")), _vars(meta)
    names = [var, *(n for n in info if n not in (var, ROW))]            # the count of rows that a later download is given is no answer beside a heading
    read = lambda n: df[n].mask(missing_mask(df[n], info[n]))
    at = section_rows(read, names, len(df))
    totals = [] if at else parts_above(read, names, len(df))
    at = at or totals
    if not at:
        raise Problem(f"No row of {var} is a heading with nothing beside it and rows of its own below.")
    made = free_name("Section", list(df.columns))
    heads = pd.Series(np.nan, index=df.index, dtype=object)
    heads.iloc[at] = df[var].iloc[at].astype(str).str.strip().to_numpy()
    out = df.copy()
    out.insert(0, made, heads.ffill())
    out = out.drop(df.index[at]).reset_index(drop=True)
    return {"df": out, "known": {made: {"measure": "nominal"}}, "say": f"{_plural(len(at), 'group total' if totals else 'heading')} taken out of the cases and put in {made}, a new variable."}


def mark_answers(meta, df, o):
    """Mark a quiz by the key in one of its rows: 1 or 0 for each question,
    and how many were right. The key is no case, so it goes."""
    from . import quiz

    info = _vars(meta)
    read = lambda n: df[n].mask(missing_mask(df[n], info[n]))
    found = quiz.key_row(read, list(info.values()), len(df))
    asked = quiz.questions(read, list(info.values()), *found) if found else []
    if not asked:
        raise Problem("No row holds the right answers. Give the key a row of its own at the top, with KEY where a name would be.")
    out, known, taken = df.copy(), {}, list(df.columns)
    marks = {}
    for n in asked:
        made = free_name(f"{n[:55]}_right", taken)
        taken.append(made)
        marks[made] = quiz.mark(read(n), found[0])
        known[made] = {"label": clean_name(f"{info[n].get('label') or n} right", 400), "measure": "nominal", "values": {"0": "Wrong", "1": "Right"}}
    total = free_name("Number_right", taken)
    marks[total] = sum(marks.values())
    known[total] = {"label": "Number right", "measure": "scale", "decimals": 0}
    sets = [dict(s) for s in meta.get("sets") or []]
    meta["sets"] = [*sets, {"name": free_name("Answered_right", [*taken, *(s["name"] for s in sets)]), "label": "Questions answered right", "kind": "dichotomy", "vars": list(marks)[:-1], "counted": 1}]
    blank = sum(int(read(n).isna().sum()) for n in asked)
    out = pd.concat([out, pd.DataFrame(marks, index=df.index)], axis=1).drop(df.index[found[0]]).reset_index(drop=True)
    say = f"{_plural(len(asked), 'question')} marked by the key, and {total} made: how many each case got right, out of {len(asked):,}. The key was taken out of the cases."
    if blank:
        say += f" {_plural(blank, 'answer')} left blank {'is' if blank == 1 else 'are'} marked wrong."
    return {"df": out, "known": known, "say": say}


OPS = {
    "compute": compute, "recode": recode, "autorecode": autorecode, "bins": bins, "standardise": standardise, "rank": rank,
    "count": count_values, "scale": scale, "dummies": dummies, "sort": sort_cases, "select": select_cases, "weight": weight_cases, "split": split_file,
    "variable": edit_variable, "variables": edit_variables, "delete_variables": delete_variables, "reorder": reorder_variables, "cells": set_cells,
    "delete_cases": delete_cases, "add_case": add_case, "sets": response_sets, "merge": merge, "aggregate": aggregate, "restructure": restructure, "fill_periods": fill_periods,
    "missing_codes": missing_codes, "clean_cases": clean_cases, "as_numbers": as_numbers, "as_dates": as_dates, "tidy_text": tidy_text, "fill_down": fill_down, "section_names": section_names, "first_row_names": first_row.first_row_names, "mark_answers": mark_answers, "swap_dates": swap_dates, "split_pair": split_pair, "one_date": one_date, "clock_hours": clock_hours, "first_part": first_part, "codes_for_people": codes_for_people, "study_effects": study_effects, "date_groups": date_groups, "time_between": time_between, "since_last": since_last, "age": age,
    "count_table": counted.count_table,
    "split_answers": ticks.split_answers,
    "one_choice": one_choice.one_choice,
    "undilute": worked_out.undilute,
    "attendance": register.attendance,
    "sort_answers": opentext.sort_answers, "once_for_each": once_for_each, "in_date": in_date, "ends_within": ends_within, "make_groups": make_groups, "group_answers": group_answers, "on_time": on_time, "past_limit": past_limit, "overdue": overdue, "base": base_for_percentages, "measures": measures, "averages": averages, "syntax": syntax.use,
}
META_ONLY = {"weight", "split", "sets", "missing_codes", "base", "measures", "variables"}


COLUMN_OPS = {"compute", "recode", "autorecode", "bins", "standardise", "rank", "count", "scale", "dummies", "as_numbers", "as_dates", "tidy_text", "fill_down", "swap_dates", "date_groups", "time_between", "age", "first_part", "codes_for_people", "undilute",
              "make_groups", "group_answers", "on_time", "past_limit", "in_date", "ends_within", "overdue"}


def _named(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [v for v in value if isinstance(v, str)]
    return []


def narrow_change(files, meta: dict, op: str, o: dict, by: str | None = None) -> dict | None:
    """A change that reads some variables and writes some (Compute, Recode,
    Bins and the like) done on those columns alone, not the whole file:
    read them, run the change exactly as on the whole file, and write just
    the columns it gives back (Files.save_columns). The rest of the file
    never passes through memory as a data frame.

    None, and the whole-file way runs instead (with its own messages), when
    the change's variables cannot be told in advance, or when what came
    back is not those columns plus new ones: a new name that is already a
    variable the narrow read left out, say."""
    import copy

    from .expressions import FormulaError, names_used

    have = _vars(meta)
    if op == "compute":
        try:
            wanted = names_used(str(o.get("expr") or "")) + (names_used(str(o["if"])) if o.get("if") else [])
        except FormulaError:
            return None
        wanted.append(str(o.get("target") or "").strip())
    elif op == "make_groups":
        try:
            wanted = [n for g in o.get("groups") or [] if isinstance(g, dict) and g.get("expr") for n in names_used(str(g["expr"]))]
        except FormulaError:
            return None
    else:
        wanted = _named(o.get("vars")) + _named(o.get("var")) + _named(o.get("by")) + _named(o.get("into")) + _named(o.get("start")) + _named(o.get("end")) + [n for pair in (o["shifts"] if isinstance(o.get("shifts"), list) else []) for n in _named(pair)] + _named(o.get("into_event"))
        if op in ("bins", "standardise", "rank"):               # these go by the filter and the weight (_in_use)
            wanted += _safe_names((meta.get("filter") or {}).get("expr") or "") + _named(meta.get("weight"))
        wanted += [n for k in ("due", "came", "within", "status", "limit") for n in _named(o.get(k))]
        if op == "undilute":
            wanted += [n for k in ("count", "dilution", "volume") for n in _named(o.get(k))]
    cols = [n for n in dict.fromkeys(wanted) if n in have] or [meta["variables"][0]["name"]]
    df = files.read_frame(meta, cols)
    work = copy.deepcopy(meta)
    res = OPS[op](work, df, o)
    out = res.get("df")
    if "new_file" in res or out is None or len(out) != len(df) or not out.index.equals(df.index):
        return None
    added = [c for c in out.columns if c not in cols]
    lowered = {n.lower() for n in have}
    if [c for c in out.columns if c in cols] != cols or any(c.lower() in lowered for c in added):
        return None
    told = set(res.get("known") or {})
    changed = [c for c in cols if c in told or not out[c].equals(df[c])] + added
    if not changed:
        return None
    say = res.get("say", "Done.")
    work = files.save_columns(work, out[changed], known=res.get("known"), step={"op": op, "say": say, "by": by, "o": later.told(op, o, df, res)})
    return {"say": say, "meta": work}


def apply(files, file_id: str, op: str, o: dict, by: str | None = None) -> dict:
    """Run one change on a file and save it. Returns {"meta", "say"} and,
    when the change made another file, {"new_file": its summary}.
    by: who asked, when it was not the person ("assistant"), kept on the step."""
    if op not in OPS and op not in ("later", "same_work"):
        raise Problem("There is no such change.", 404)
    with files.changing(file_id):       # one change at a time, each on what the last one left
        meta = files.read_meta(file_id)
        chosen, was = _chosen_by(meta)
        out = _apply(files, meta, op, o if isinstance(o, dict) else {}, by)
        if was and _chosen_by(out["meta"])[0] == chosen and (moved := _other_answers(was, out["meta"])):
            out["say"] += f" The filter is still {chosen}, and {moved}, so check that it keeps the cases you want."
        return out


def _chosen_by(meta: dict) -> tuple[str, dict[str, dict]]:
    """The filter, and what the numbers mean in each variable it goes by."""
    expr = (meta.get("filter") or {}).get("expr") or ""
    names = _safe_names(expr) if expr else ()
    return expr, {v["name"]: dict(v["values"]) for v in meta["variables"] if v["name"] in names and v.get("values")}


def _other_answers(was: dict[str, dict], meta: dict) -> str:
    """The first number that stands for another of the same answers than it did."""
    for v in meta["variables"]:
        old, now = was.get(v["name"]) or {}, v.get("values") or {}
        for code, word in old.items():
            if code in now and now[code] != word and word in now.values() and now[code] in old.values():
                return f"{code} in {v['name']} is now “{now[code]}” and was “{word}”"
    return ""


def _apply(files, meta: dict, op: str, o: dict, by: str | None) -> dict:
    if op == "syntax":
        needs_data = syntax.needs_data(syntax.read(o.get("text")))
    else:
        needs_data = op not in META_ONLY and not (op == "variable" and not o.get("rename") and "type" not in o) and not (op == "select" and o.get("mode") == "all")
    if op in COLUMN_OPS:
        narrow = narrow_change(files, meta, op, o, by)
        if narrow is not None:
            return narrow
    if op == "later":
        res = later.bring(files, meta, files.read_meta(str(o.get("other") or "")))
        return {"say": res["say"], "meta": files.save(meta, res["df"], known=res["known"], step={"op": op, "say": res["say"], "by": by})}
    if op == "same_work":
        source = files.read_meta(str(o.get("other") or ""))
        res = later.same_work(files, meta, source)
        meta["sets"] = res["sets"]
        return {"say": res["say"], "meta": files.save(meta, res["df"], known=res["known"], step={"op": op, "say": f"The changes made to {source['name']} made here too.", "by": by, "o": res["o"]})}
    other_meta = files.read_meta(str(o.get("other") or "")) if op == "merge" else None
    both = later.with_this_work(files, meta, other_meta) if op == "merge" and ((o.get("how") or "add_cases") == "add_cases" or isinstance(o.get("called"), dict)) else None
    way = "pandas" if both else duck.choose(op, meta, o, other_meta)          # a big file may go to the DuckDB add-on (duck.py)
    df = files.read_frame(meta) if needs_data and way != "duckdb" else None
    if way == "duckdb":
        res = duck.merge(files, meta, other_meta, o) if op == "merge" else duck.aggregate(files, meta, o)
    elif both:
        res = merge(both.meta, both.df, o, both.other, both.other_df)
        res["known"] = {**both.known, **res["known"]}
        res["say"] += f" {both.note if (o.get('how') or 'add_cases') == 'add_cases' else both.beside_note}"
    elif op == "merge":
        res = merge(meta, df, o, other_meta, files.read_frame(other_meta), files.read_frame)
    elif df is None and op in ("variable",):
        res = edit_variable(meta, pd.DataFrame(columns=[v["name"] for v in meta["variables"]]), o)
    else:
        res = OPS[op](meta, df, o)
    out = {"say": res.get("say", "Done.")}
    if way == "suggest":
        out["suggest"] = "duckdb"       # done in pandas; the add-on would take less memory and time
    if "new_file" in res:
        nf = res["new_file"]
        made = files.create(nf["name"], nf["df"], nf.get("known"), {"kind": "made", "from": meta["name"], **({"each": nf["each"]} if nf.get("each") in nf["df"] else {})})
        if nf.get("weight"):            # by its name alone: each row stands for as many cases as this says
            weight_cases(made, nf["df"], nf["weight"] if isinstance(nf["weight"], dict) else {"var": nf["weight"], "kind": "frequency"})
            files.write_meta(made)
        out["new_file"] = {"id": made["id"], "name": made["name"]}
        out["meta"] = meta
        return out
    step = {"op": op, "say": out["say"], "by": by, "o": later.told(op, o, df, res)}
    if "pieces" in res:
        try:
            meta = files.save_pieces(meta, *res["pieces"], known=res.get("known"), step=step)
        finally:
            res["cleanup"]()
    elif "df" in res:
        meta = files.save(meta, res["df"], known=res.get("known"), step=step)
    else:
        files.count_said(meta)
        files.record_step(meta, step)
        files.write_meta(meta)
    out["meta"] = meta
    return out
