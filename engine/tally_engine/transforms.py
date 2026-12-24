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

import re

import numpy as np
import pandas as pd

from . import duck, opentext, survey, syntax, textfiles, waves
from .datasets import BASES, MEASURES, MOST_MISSING, NAME_RE, Problem, apply_missing, clean_name, code_key, count_answers, missing_mask, plain_letters
from .expressions import FormulaError, evaluate, mask as formula_mask, names_used
from .procedures import MOST_COUNTED, design_of_file
from .quality import empty_cases, text_key, to_numbers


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
        return float(s)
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
    if pd.api.types.is_bool_dtype(value):
        value = value.astype("float64")
    df = df.copy()
    df[target] = value.to_numpy() if hasattr(value, "to_numpy") else value
    known = {}
    if new or o.get("label"):
        known[target] = {"label": clean_name(o.get("label") or "", 400) or (f"{o.get('expr')}"[:200] if new else _vars(meta).get(target, {}).get("label", ""))}
        if not new:
            known[target] = {**_vars(meta)[target], **known[target]}
    return {"df": df, "known": known, "say": f"{target} {'made' if new else 'changed'}."}


def recode(meta, df, o):
    """Old values to new ones, into the same variables or new ones.
    rules: [{"from": value | {"lo":, "hi":} | "missing" | "else", "to": value | "missing" | "copy"}]"""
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
    new_labels = {code_key(_value(k)): clean_name(v, 200) for k, v in (o.get("value_labels") or {}).items() if clean_name(v, 200)}
    for i, n in enumerate(names):
        src = out[n]
        var = info[n]
        user_missing = missing_mask(src, var)
        is_missing = src.isna() | user_missing
        result = pd.Series(np.nan if var["type"] == "number" else None, index=src.index, dtype="float64" if var["type"] == "number" else "object")
        done = pd.Series(False, index=src.index)
        text_out = False
        for r in rules:
            frm, to = r.get("from"), r.get("to")
            if frm == "else":
                hit = ~done
            elif frm == "missing":
                hit = is_missing & ~done
            elif isinstance(frm, dict):
                lo, hi = _value(frm.get("lo")), _value(frm.get("hi"))
                if isinstance(lo, str) or isinstance(hi, str):
                    raise Problem(f"A range runs between two numbers, and “{lo if isinstance(lo, str) else hi}” is not one.")
                lo, hi = -np.inf if lo is None else lo, np.inf if hi is None else hi
                num = pd.to_numeric(src, errors="coerce")
                hit = (num >= lo) & (num <= hi) & ~is_missing & ~done
            else:
                v = _value(frm)
                hit = ((pd.to_numeric(src, errors="coerce") == v) if isinstance(v, float) else (src.astype("object") == v)) & ~done
            if to == "copy":
                new_val = src
            elif to == "missing":
                new_val = np.nan if var["type"] == "number" else None
            else:
                new_val = _value(to)
                if isinstance(new_val, str):
                    text_out = True
            if text_out and result.dtype != "object":
                result = result.astype("object").where(result.notna(), None)
            result = result.where(~hit, new_val) if not isinstance(new_val, pd.Series) else result.where(~hit, new_val)
            done |= hit
        if not into:
            # Into the same variable: values no rule names stay as they are.
            result = result.where(done, src)
            out[n] = result
            keep = dict(info[n])
            if new_labels:
                keep["values"] = new_labels
            known[n] = keep
        else:
            name = _name(into[i], taken)
            taken.add(name)
            out[name] = result
            known[name] = {"label": clean_name(dict(enumerate(o.get("labels") or [])).get(i) or f"{info[n].get('label') or n} (recoded)", 400), "values": new_labels}
    return {"df": out, "known": known, "say": f"{len(names)} variable{'s' if len(names) != 1 else ''} recoded."}


def autorecode(meta, df, o):
    """Text, or numbers with gaps, into the codes 1, 2, 3... with the old
    values as labels."""
    n = _one(meta, o.get("var"))
    name = _name(o.get("into"), set(df.columns))
    src = df[n]
    levels = sorted(pd.unique(src.dropna()), key=lambda v: (str(type(v)), v))
    mapping = {v: float(i + 1) for i, v in enumerate(levels)}
    var = _vars(meta)[n]
    out = df.copy()
    out[name] = src.map(mapping).astype("float64")
    labels = {code_key(c): (var.get("values") or {}).get(code_key(v), code_key(v)) for v, c in mapping.items()}
    return {"df": out, "known": {name: {"label": var.get("label") or n, "values": labels, "measure": "nominal"}}, "say": f"{name} made with {len(levels)} codes."}


def bins(meta, df, o):
    """A scale variable cut into bands (Visual binning)."""
    n = _one(meta, o.get("var"))
    name = _name(o.get("into"), set(df.columns))
    var = _vars(meta)[n]
    if var["type"] != "number":
        raise Problem("Only a number can be cut into bands.")
    x = df[n].mask(missing_mask(df[n], var))
    method = o.get("method") or "quantiles"
    if method == "cutpoints":
        cuts = sorted({_number(c, f"“{c}” is not a number, so it cannot be a cut point.") for c in (o.get("cuts") or []) if str(c).strip() != ""})
        if not cuts:
            raise Problem("Type at least one cut point.")
        edges = [-np.inf] + cuts + [np.inf]
    else:
        k = int(_number(o.get("n") or 4, "Choose between 2 and 20 bands."))
        if not 2 <= k <= 20:
            raise Problem("Choose between 2 and 20 bands.")
        if not x.notna().any():
            raise Problem(f"{n} has no valid values to cut into bands.")
        if method == "equal_width":
            inner = np.unique(np.linspace(x.min(), x.max(), k + 1)[1:-1])        # a variable that never varies has one band
            edges = [-np.inf] + list(inner) + [np.inf]
        else:
            qs = np.unique(np.nanquantile(x.to_numpy(dtype="float64"), np.linspace(0, 1, k + 1)[1:-1]))
            edges = [-np.inf] + list(qs) + [np.inf]
    codes = pd.cut(x, bins=edges, labels=False, right=True, include_lowest=True).astype("float64") + 1
    d = var.get("decimals", 0)
    f = lambda v: f"{v:,.{d}f}"
    labels = {}
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        labels[str(i + 1)] = f"{f(hi)} or less" if np.isinf(lo) else f"More than {f(lo)}" if np.isinf(hi) else f"More than {f(lo)}, up to {f(hi)}"
    out = df.copy()
    out[name] = codes
    return {"df": out, "known": {name: {"label": f"{var.get('label') or n} (banded)", "values": labels, "measure": "ordinal"}}, "say": f"{name} made with {len(edges) - 1} bands."}


def standardise(meta, df, o):
    names = _need(meta, o.get("vars"))
    if not names:
        raise Problem("Choose at least one variable to standardise.")
    out, known, taken = df.copy(), {}, set(df.columns)
    info = _vars(meta)
    for n in names:
        if info[n]["type"] != "number":
            raise Problem(f"{n} is not a number.")
        x = df[n].mask(missing_mask(df[n], info[n]))
        name = _name("Z" + n, None)
        base, k = name, 2
        while name.lower() in {t.lower() for t in taken}:
            name, k = f"{base}_{k}", k + 1
        taken.add(name)
        out[name] = (x - x.mean()) / x.std(ddof=1)
        known[name] = {"label": f"Z score: {info[n].get('label') or n}", "measure": "scale", "decimals": 3}
    return {"df": out, "known": known, "say": f"{len(names)} standardised variable{'s' if len(names) != 1 else ''} made."}


def rank(meta, df, o):
    n = _one(meta, o.get("var"))
    name = _name(o.get("into"), set(df.columns))
    var = _vars(meta)[n]
    x = pd.to_numeric(df[n].mask(missing_mask(df[n], var)), errors="coerce")
    by = _need(meta, o.get("by") or [])
    asc = (o.get("order") or "asc") != "desc"
    ties = o.get("ties") if o.get("ties") in ("average", "min", "max", "dense") else "average"
    r = x.groupby([df[b] for b in by], dropna=False).rank(method=ties, ascending=asc) if by else x.rank(method=ties, ascending=asc)
    out = df.copy()
    out[name] = r
    return {"df": out, "known": {name: {"label": f"Rank of {var.get('label') or n}", "measure": "ordinal"}}, "say": f"{name} made."}


def count_values(meta, df, o):
    """How many of the named variables hold one of the listed values, per case."""
    names = _need(meta, o.get("vars"))
    name = _name(o.get("into"), set(df.columns))
    values = [_value(v) for v in (o.get("values") or []) if str(v).strip() != ""]
    if not names or not values:
        raise Problem("Choose the variables and type the values to count.")
    total = pd.Series(0.0, index=df.index)
    for n in names:
        total += df[n].isin(values).astype("float64")
    out = df.copy()
    out[name] = total
    return {"df": out, "known": {name: {"label": clean_name(o.get("label") or f"Count of {', '.join(code_key(v) for v in values)} across {len(names)} variables", 400), "measure": "scale", "decimals": 0}}, "say": f"{name} made."}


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
    if "label" in o:
        var["label"] = clean_name(o["label"], 400)
    if o.get("measure") in ("nominal", "ordinal", "scale"):
        if o["measure"] == "scale" and var["type"] == "text":
            raise Problem("Text cannot be a scale variable.")
        var["measure"] = o["measure"]
    if "values" in o and isinstance(o["values"], dict):
        var["values"] = {code_key(_value(k)): clean_name(v, 200) for k, v in o["values"].items() if str(k).strip() != "" and clean_name(v, 200)}
    if "missing" in o:
        var["missing"] = [m for m in (_value(x) for x in (o["missing"] or [])) if m is not None][:MOST_MISSING]
    if "missing_range" in o:
        r = o["missing_range"]
        var["missing_range"] = None if not r or (r[0] in (None, "") and r[1] in (None, "")) else [None if r[0] in (None, "") else float(r[0]), None if r[1] in (None, "") else float(r[1])]
    if "missing" in o or "missing_range" in o:
        count_answers(var)
    if "decimals" in o and var["type"] == "number":
        var["decimals"] = max(0, min(10, int(_number(o["decimals"], "Decimals are a whole number from 0 to 10."))))
    new_name = o.get("rename")
    if new_name and new_name != n:
        new_name = _name(new_name, set(df.columns) - {n})
        var["name"] = new_name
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
            meta["filter"]["expr"] = re.sub(rf"\b{re.escape(n)}\b", new_name, meta["filter"]["expr"])
        return {"df": df.rename(columns={n: new_name}), "known": {new_name: var}, "say": f"{n} renamed {new_name}."}
    if "type" in o and o["type"] in ("number", "text") and o["type"] != var["type"]:
        out = df.copy()
        if o["type"] == "number":
            conv = pd.to_numeric(df[n], errors="coerce")
            lost = int((conv.isna() & df[n].notna()).sum())
            out[n] = conv
            var["type"] = "number"
            say = f"{n} is now a number." + (f" {lost:,} values that were not numbers are now missing." if lost else "")
        else:
            out[n] = df[n].map(lambda v: None if v is None or v != v else code_key(v))
            var["type"], var["measure"] = "text", "nominal" if var["measure"] == "scale" else var["measure"]
            say = f"{n} is now text."
        return {"df": out, "known": {n: var}, "say": say}
    return {"say": f"{n} updated."}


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


def set_cells(meta, df, o):
    """Typed corrections: [{"row": 0-based, "var": name, "value": ...}]."""
    edits = o.get("cells") or []
    if not edits or len(edits) > 5000:
        raise Problem("Nothing to change." if not edits else "Too many changes at once.")
    info = _vars(meta)
    out = df.copy()
    for e in edits:
        n, row = e.get("var"), e.get("row")
        if n not in info or not isinstance(row, int) or not 0 <= row < len(out):
            raise Problem("That cell is not in this file.")
        kind = info[n]["type"]
        raw = e.get("value")
        if raw is None or str(raw).strip() == "":
            v = np.nan if kind == "number" else (pd.NaT if kind == "date" else None)
        elif kind == "number":
            try:
                v = float(raw)
            except (TypeError, ValueError):
                raise Problem(f"{n} holds numbers; “{raw}” is not one.")
        elif kind == "date":
            v = pd.to_datetime(str(raw), errors="coerce", dayfirst=not re.match(r"^\d{4}-", str(raw)))
            if pd.isna(v):
                raise Problem(f"“{raw}” is not a date. Write it as 2026-12-08.")
        else:
            v = str(raw)
        out.iloc[row, out.columns.get_loc(n)] = v
    return {"df": out, "say": f"{len(edits)} value{'s' if len(edits) != 1 else ''} changed."}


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
    plan = waves.beside(meta, other_meta, o)
    keys = plan["keys"]
    theirs = other_df[keys + [c.there for c in plan["add"]]].dropna(subset=keys)       # no key matches nothing, not another case with none
    if theirs.duplicated(keys).any() and df.dropna(subset=keys).duplicated(keys).any():
        raise Problem("Both files have more than one case with the same key, so cases cannot be matched one to one or one to many.")
    theirs.columns = keys + [c.name for c in plan["add"]]
    out = df.merge(theirs, on=keys, how="left", sort=False)
    matched = int(df[keys].merge(theirs[keys].drop_duplicates(), on=keys, how="inner").shape[0])
    return {"df": out, "known": plan["known"], "say": waves.beside_said(plan, other_meta["name"], len(df), matched, len(out))}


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


AGG = {
    "mean": ("Mean", lambda s: s.mean()), "median": ("Median", lambda s: s.median()), "sum": ("Sum", lambda s: s.sum(min_count=1)),
    "sd": ("Standard deviation", lambda s: s.std(ddof=1)), "min": ("Minimum", lambda s: s.min()), "max": ("Maximum", lambda s: s.max()),
    "n": ("Number of valid cases", lambda s: float(s.notna().sum())), "first": ("First", lambda s: s.dropna().iloc[0] if s.notna().any() else np.nan),
    "last": ("Last", lambda s: s.dropna().iloc[-1] if s.notna().any() else np.nan),
    "pct_gt0": ("Percentage above zero", lambda s: 100 * float((s.dropna() > 0).mean()) if s.notna().any() else np.nan),
}
# The summaries a survey weight changes, each worked out as the analyses work it out (survey.py),
# so a file made here agrees with Means and Descriptives run on the file it was made from.
AGG_WEIGHTED = {
    "mean": lambda x, w: survey.wmean(x, w),
    "median": lambda x, w: survey.wquantile(x, w, 0.5),
    "sum": lambda x, w: float(np.sum(w * x)),
    "sd": lambda x, w: float(np.sqrt(survey.wvar(x, w))) if len(x) > 1 else np.nan,
    "pct_gt0": lambda x, w: 100 * float(np.sum(w[x > 0]) / np.sum(w)),
}


def count_name(by: list[str]) -> str:
    """What Aggregate calls its count of cases: not the name of a variable
    the cases are grouped by, as when a file it made is aggregated again."""
    return free_name("N_cases", by)


def free_name(name: str, taken) -> str:
    have, free, k = {str(t).lower() for t in taken}, name, 2
    while free.lower() in have:
        free, k = f"{name}_{k}", k + 1
    return free


def aggregate_measure(meta, info, m, taken) -> tuple[str, str, str]:
    """One summary Aggregate is asked for: the variable, the summary and
    the new variable's name, not one of those already taken. Shared by the
    pandas way and the DuckDB add-on (duck.py), so both name and refuse
    things alike."""
    n = _one(meta, m.get("var"), "Choose the variable to summarise.")
    fn = m.get("fn")
    if not isinstance(fn, str) or fn not in AGG:
        raise Problem("Choose a summary: mean, median, sum and so on.")
    if info[n]["type"] != "number" and fn not in ("n", "first", "last"):
        raise Problem(f"{n} is not a number, so it has no {AGG[fn][0].lower()}.")
    return n, fn, free_name(f"{n}_{fn}", taken)


def aggregate(meta, df, o):
    """One row per group, with summaries of other variables: a new file.
    The file is read as an analysis reads it: its marked codes set aside,
    only the cases its filter keeps, and its weight used. With a survey
    weight on, means, medians, sums, standard deviations and percentages
    are weighted (minimum, maximum, first, last and the counts of cases are
    not); with a frequency weight, each case counts that many times."""
    by = _need(meta, o.get("by"))
    if not by:
        raise Problem("Choose at least one variable to group by.")
    measures = o.get("measures") or []
    info = _vars(meta)
    clean = apply_missing(df, meta)
    said = []
    expr = (meta.get("filter") or {}).get("expr")
    if expr:
        try:
            clean = clean[formula_mask(expr, clean)]
        except FormulaError as e:
            raise Problem(f"The filter on this file no longer works ({e}). Change it or turn it off under Data, Select cases.")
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
        n, fn, name = aggregate_measure(meta, info, m, set(out.columns))
        if wcol and fn in AGG_WEIGHTED and n != weight:
            weighted_any = True
            have = clean[list(dict.fromkeys(by + [n, wcol]))].dropna(subset=by + [n])
            wfn = AGG_WEIGHTED[fn]
            col = pd.Series({key: wfn(part[n].to_numpy(dtype="float64"), part[wcol].to_numpy(dtype="float64")) for key, part in have.groupby(by if len(by) > 1 else by[0], sort=True)}, dtype="float64")
            if len(by) > 1 and len(col):
                col.index = pd.MultiIndex.from_tuples(col.index, names=by)
            col = col.reindex(sizes.index)
            known[name] = {"label": f"Weighted {AGG[fn][0].lower()} of {info[n].get('label') or n}", "measure": "scale"}
        else:
            col = grouped[n].agg(AGG[fn][1]).reindex(sizes.index)
            known[name] = {"label": f"{AGG[fn][0]} of {info[n].get('label') or n}", "measure": "scale"}
        out[name] = col.to_numpy()
    if wcol:
        said.append((f"Means, medians, sums, standard deviations and percentages are weighted by {weight}; " if weighted_any else f"The file is weighted by {weight}: {total} is the weighted number of cases; ")
                    + "minimums, maximums and counts of cases are not weighted.")
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (aggregated)"), "df": out, "known": known},
            "say": " ".join([f"A new file with {len(out):,} rows was made."] + said)}


def restructure(meta, df, o):
    """Wide to long (several columns become rows) or long to wide: a new file."""
    info = _vars(meta)
    if (o.get("to") or "long") == "long":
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
        long = df[ids + names].melt(id_vars=ids, value_vars=names, var_name="__which", value_name=value_name)
        long[index_name] = long["__which"].map({n: float(i + 1) for i, n in enumerate(names)})
        long = long[ids + [index_name, value_name]]
        if ids:
            long = long.sort_values(ids + [index_name], kind="mergesort").reset_index(drop=True)
        known = {i: info[i] for i in ids}
        known[index_name] = {"label": "Which measurement", "values": {str(i + 1): (info[n].get("label") or n) for i, n in enumerate(names)}, "measure": "nominal"}
        known[value_name] = {"label": clean_name(o.get("value_label") or "Value", 200), "measure": info[names[0]]["measure"], "values": info[names[0]].get("values") or {}}
        return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (long)"), "df": long, "known": known}, "say": f"A new file with {len(long):,} rows was made."}
    ids = _need(meta, o.get("id"))
    names = _need(meta, o.get("vars"))
    if not ids or not names or not o.get("index"):
        raise Problem("Choose the variable that identifies each case, the one that says which measurement a row is, and the values to spread out.")
    index = _one(meta, o.get("index"))
    _apart([index], ids, "the variable that says which measurement a row is", "one that identifies each case")
    _apart(names, ids, "a value to spread out", "a variable that identifies each case")
    _apart(names, [index], "a value to spread out", "the variable that says which measurement a row is")
    if df.duplicated(ids + [index]).any():
        raise Problem("Some cases have more than one row for the same measurement, so they cannot be spread into columns.")
    levels = sorted(pd.unique(df[index].dropna()), key=lambda v: (str(type(v)), v))
    if len(levels) > 200:
        raise Problem("That would make more than 200 columns per variable.")
    wide = df[ids].drop_duplicates().reset_index(drop=True)
    known = {i: info[i] for i in ids}
    taken = set(ids)
    for n in names:
        for lv in levels:
            raw = re.sub(r"[^A-Za-z0-9_]+", "_", plain_letters(f"{n}_{code_key(lv)}")).strip("_")[:60]
            name, k = raw, 2
            while name.lower() in {t.lower() for t in taken}:
                name, k = f"{raw}_{k}", k + 1
            taken.add(name)
            part = df.loc[df[index] == lv, ids + [n]].rename(columns={n: name})
            wide = wide.merge(part, on=ids, how="left")
            known[name] = {**info[n], "label": f"{info[n].get('label') or n}: {(info[index].get('values') or {}).get(code_key(lv), code_key(lv))}"}
    return {"new_file": {"name": clean_name(o.get("name") or f"{meta['name']} (wide)"), "df": wide, "known": known}, "say": f"A new file with {len(wide):,} rows was made."}


# ---------------------------------------------------------------- the data check's remedies
# One change for each thing the check (quality.py) can put right, across every
# variable it named, so that a remedy is one step to take and one to undo.

def missing_codes(meta, df, o):
    """Mark values as missing in several variables at once. The description
    changes; the data does not."""
    known, done = _vars(meta), 0
    for item in (o.get("items") or [])[:5000]:
        var = known.get(str((item or {}).get("name")))
        if not var:
            continue
        have = list(var.get("missing") or [])
        for raw in (item.get("codes") or [])[:20]:
            code = str(raw) if var["type"] == "text" else _value(raw)
            if code is not None and code != "" and code not in have and not (var["type"] == "number" and not isinstance(code, float)):
                have.append(code)
        if have != list(var.get("missing") or []):
            var["missing"] = have[:MOST_MISSING]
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
    as a person would read them; anything else becomes missing."""
    names = [n for n in _need(meta, o.get("vars")) if _vars(meta)[n]["type"] == "text"]
    if not names:
        raise Problem("Choose the text variables to read as numbers.")
    out, known, lost = df.copy(), {}, 0
    for n in names:
        nums = to_numbers(df[n])
        lost += int((nums.isna() & df[n].notna()).sum())
        out[n] = nums
        var = dict(_vars(meta)[n])
        var.update({"type": "number", "missing": [], "values": {}})
        var.pop("measure", None)
        var.pop("decimals", None)
        known[n] = var
    return {"df": out, "known": known, "say": f"{len(names):,} variable{'s' if len(names) != 1 else ''} now read as numbers." + (f" {lost:,} value{'s' if lost != 1 else ''} that {'was' if lost == 1 else 'were'} not a number {'is' if lost == 1 else 'are'} now missing." if lost else "")}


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


def tidy_text(meta, df, o):
    """Give each answer of a text variable one spelling: the commonest of
    those that differ only in capitals and spaces."""
    names = [n for n in _need(meta, o.get("vars")) if _vars(meta)[n]["type"] == "text"]
    if not names:
        raise Problem("Choose the text variables to tidy.")
    out, changed = df.copy(), 0
    for n in names:
        col = df[n]
        # a value marked as missing is a code, and keeps its spelling
        have = col[~missing_mask(col, _vars(meta)[n])].dropna()
        neat = have.map(lambda v: " ".join(str(v).split()))
        keys = neat.map(text_key)
        # the commonest spelling of each answer; of two as common, the first in the alphabet
        best = neat.groupby(keys).agg(lambda g: g.value_counts().sort_index().idxmax())
        new = col.copy()
        new.loc[have.index] = keys.map(best)
        changed += int((new.loc[have.index] != have).sum())
        out[n] = new
    if not changed:
        raise Problem("There is nothing to tidy.")
    return {"df": out, "say": f"{changed:,} value{'s' if changed != 1 else ''} respelt in {len(names):,} variable{'s' if len(names) != 1 else ''}."}

OPS = {
    "compute": compute, "recode": recode, "autorecode": autorecode, "bins": bins, "standardise": standardise, "rank": rank,
    "count": count_values, "dummies": dummies, "sort": sort_cases, "select": select_cases, "weight": weight_cases, "split": split_file,
    "variable": edit_variable, "delete_variables": delete_variables, "reorder": reorder_variables, "cells": set_cells,
    "delete_cases": delete_cases, "add_case": add_case, "sets": response_sets, "merge": merge, "aggregate": aggregate, "restructure": restructure,
    "missing_codes": missing_codes, "clean_cases": clean_cases, "as_numbers": as_numbers, "tidy_text": tidy_text, "swap_dates": swap_dates,
    "sort_answers": opentext.sort_answers, "base": base_for_percentages, "measures": measures, "syntax": syntax.use,
}
META_ONLY = {"weight", "split", "sets", "missing_codes", "base", "measures"}


COLUMN_OPS = {"compute", "recode", "autorecode", "bins", "standardise", "rank", "count", "dummies", "as_numbers", "tidy_text", "swap_dates"}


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
    else:
        wanted = _named(o.get("vars")) + _named(o.get("var")) + _named(o.get("by")) + _named(o.get("into"))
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
    work = files.save_columns(work, out[changed], known=res.get("known"), step={"op": op, "say": say, "by": by})
    return {"say": say, "meta": work}


def apply(files, file_id: str, op: str, o: dict, by: str | None = None) -> dict:
    """Run one change on a file and save it. Returns {"meta", "say"} and,
    when the change made another file, {"new_file": its summary}.
    by: who asked, when it was not the person ("assistant"), kept on the step."""
    if op not in OPS:
        raise Problem("There is no such change.", 404)
    with files.changing(file_id):       # one change at a time, each on what the last one left
        return _apply(files, file_id, op, o, by)


def _apply(files, file_id: str, op: str, o: dict, by: str | None) -> dict:
    meta = files.read_meta(file_id)
    o = o if isinstance(o, dict) else {}
    if op == "syntax":
        needs_data = syntax.needs_data(syntax.read(o.get("text")))
    else:
        needs_data = op not in META_ONLY and not (op == "variable" and not o.get("rename") and "type" not in o) and not (op == "select" and o.get("mode") == "all")
    if op in COLUMN_OPS:
        narrow = narrow_change(files, meta, op, o, by)
        if narrow is not None:
            return narrow
    other_meta = files.read_meta(str(o.get("other") or "")) if op == "merge" else None
    way = duck.choose(op, meta, o, other_meta)          # a big file may go to the DuckDB add-on (duck.py)
    df = files.read_frame(meta) if needs_data and way != "duckdb" else None
    if way == "duckdb":
        res = duck.merge(files, meta, other_meta, o) if op == "merge" else duck.aggregate(files, meta, o)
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
        made = files.create(nf["name"], nf["df"], nf.get("known"), {"kind": "made", "from": meta["name"]})
        out["new_file"] = {"id": made["id"], "name": made["name"]}
        out["meta"] = meta
        return out
    step = {"op": op, "say": out["say"], "by": by}
    if "pieces" in res:
        try:
            meta = files.save_pieces(meta, *res["pieces"], known=res.get("known"), step=step)
        finally:
            res["cleanup"]()
    elif "df" in res:
        meta = files.save(meta, res["df"], known=res.get("known"), step=step)
    else:
        files.record_step(meta, step)
        files.write_meta(meta)
    out["meta"] = meta
    return out
