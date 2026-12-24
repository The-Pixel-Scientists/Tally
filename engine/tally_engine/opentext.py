# SPDX-License-Identifier: Apache-2.0
"""Sorting open-text answers into categories by hand (coding them, as survey
researchers say): "Why did you not come back?" becomes "Cost", "Distance"
and "Staff", which can be counted, compared and weighted like any question.

Answers that differ only in capitals or spaces are one answer, sorted once
for every case that gave it. The result is one variable with a code for each
category or, where an answer may go in several, one yes or no variable for
each and a multiple response set of them.

What was sorted is not kept anywhere else: it is read back from the data. So
the work can be taken up again later, and when a new wave brings new answers
the old ones are sorted already. An answer nobody has sorted yet is not left
out quietly: it has a code of its own, marked as missing, and the change
says how many cases are still waiting.
"""

from __future__ import annotations

import pandas as pd

from .datasets import NAME_RE, Problem, clean_name, code_key
from .quality import text_key

MOST_ANSWERS = 20_000           # different answers sent to be sorted
MOST_CATEGORIES = 90
WAITING = "Not sorted yet"


def made_from(meta: dict, var: str) -> dict[str, dict]:
    """The sortings of this variable the file holds, by name: whether an
    answer may be in several categories, and the variables of each."""
    out: dict[str, dict] = {}
    for v in meta["variables"]:
        made = v.get("sorted_from")
        if made and made["var"] == var:
            one = out.setdefault(made["into"], {"many": bool(made.get("many")), "vars": []})
            one["vars"].append(v)
    return out


def came_with(var: dict, names: dict[str, str], meta: dict) -> dict:
    """A variable another file brings, as it is described here. It is still
    the sorting of a question only when that question came with it, under the
    same names, and joins no other sorting of this file's. Otherwise it is a
    variable like any other: nobody sorted these answers into it."""
    made = var.get("sorted_from")
    if not made:
        return var
    mine = made_from(meta, made["var"]).get(made["into"])
    if names.get(made["var"]) == made["var"] and names.get(var["name"]) == var["name"] and (mine is None or (mine["many"] and made.get("many"))):
        return var
    return {k: x for k, x in var.items() if k != "sorted_from"}


def _source(meta: dict, name) -> dict:
    var = next((v for v in meta["variables"] if v["name"] == name), None)
    if var is None:
        raise Problem("Choose the answers to sort.")
    if var["type"] != "text":
        raise Problem(f"{var['name']} does not hold text. A question answered with numbers is recoded instead (Data, Change, Recode values).")
    return var


def answers_of(s: pd.Series, var: dict) -> pd.Series:
    """Each case's answer as it is matched, or missing for none."""
    keys = s.map(text_key, na_action="ignore").astype("object")
    gone = {text_key(c) for c in var.get("missing") or []}
    return keys.where(keys.notna() & (keys != "") & ~keys.isin(gone), None)


def _waiting(v: dict) -> list[float]:
    """The code of a sorted variable that says "Not sorted yet"."""
    return [float(c) for c, label in (v.get("values") or {}).items() if label == WAITING]


def _codes(made: dict) -> list[tuple[int, dict]]:
    """The categories of a sorting as (code, variable), for many."""
    return [(int(v["sorted_from"]["code"]), v) for v in made["vars"]]


def _sorted_already(df: pd.DataFrame, keys: pd.Series, made: dict) -> dict[str, list[int]]:
    """The categories each answer is in, from the cases that gave it. Where
    cases with one answer differ, someone changed them by hand, and the most
    common stands."""
    if made["many"]:
        codes = _codes(made)
        rows = pd.DataFrame({c: df[v["name"]] for c, v in codes})
        known = rows.isin([0, 1]).all(axis=1) & keys.notna()
        share = rows[known].groupby(keys[known]).mean()
        found = {k: [int(c) for c, x in row.items() if x > 0.5] for k, row in share.to_dict("index").items()}
        return {k: v for k, v in found.items() if v}
    v = made["vars"][0]
    real = {int(float(c)) for c in v["values"]} - {int(m) for m in v.get("missing") or [] if v["values"].get(code_key(m)) == WAITING}
    s = df[v["name"]]
    ok = keys.notna() & s.isin(real)
    if not ok.any():
        return {}
    counts = pd.DataFrame({"k": keys[ok], "c": s[ok]}).value_counts().reset_index()         # commonest first
    return {k: [int(c)] for k, c in counts.drop_duplicates("k")[["k", "c"]].itertuples(index=False)}


def look(files, meta: dict, o: dict) -> dict:
    """The different answers to a text question, most given first, with the
    categories each is in: those of the sorting named by into, or none."""
    var = _source(meta, o.get("var"))
    all_made = made_from(meta, var["name"])
    into = o.get("into") if o.get("into") in all_made else None
    made = all_made.get(into) if into else None
    df = files.read_frame(meta, [var["name"], *(v["name"] for v in (made["vars"] if made else []))])
    keys = answers_of(df[var["name"]], var)
    counts = keys.value_counts()
    if len(counts) > MOST_ANSWERS:
        raise Problem(f"{var['name']} has {len(counts):,} different answers, and up to {MOST_ANSWERS:,} can be sorted here. Select fewer cases first (Data, Change, Select cases), deleting the rest in a copy of the file.")
    spelled = pd.DataFrame({"k": keys, "t": df[var["name"]].map(lambda t: " ".join(str(t).split()), na_action="ignore")}).dropna().value_counts(sort=True).reset_index().drop_duplicates("k").set_index("k")["t"]
    into_codes = _sorted_already(df, keys, made) if made else {}
    # Cases that came after it was saved, as with a new wave, have an answer and nothing in the sorting.
    # Or they came from a file where their answer was waiting, though it is sorted here.
    behind = 0
    if made:
        held = df[[v["name"] for v in made["vars"]]]
        left = pd.DataFrame({v["name"]: held[v["name"]].isin(_waiting(v)) for v in made["vars"]}).any(axis=1)
        behind = int((keys.notna() & (held.isna().any(axis=1) | (left & keys.isin(list(into_codes))))).sum())
    if made and made["many"]:
        categories = [{"code": c, "label": v.get("label") or v["name"]} for c, v in _codes(made)]
    elif made:
        v = made["vars"][0]
        categories = [{"code": int(float(c)), "label": x} for c, x in v["values"].items() if x != WAITING]
    else:
        categories = []
    order = sorted(counts.index, key=lambda k: (-int(counts[k]), k))
    return {"var": var["name"], "into": into, "many": bool(made and made["many"]), "sortings": [{"into": n, "many": m["many"]} for n, m in all_made.items()],
            "categories": categories, "cases": int(keys.notna().sum()), "blank": int(keys.isna().sum()), "behind": behind,
            "answers": [{"key": k, "text": str(spelled[k]), "cases": int(counts[k]), "codes": into_codes.get(k, [])} for k in order]}


def _categories(raw) -> list[dict]:
    """The categories as given, each with a label of its own and a code."""
    out, labels, used = [], set(), set()
    for c in raw if isinstance(raw, list) else []:
        label = clean_name(c.get("label") if isinstance(c, dict) else "", 200)
        if not label:
            raise Problem("Give every category a name.")
        if label.casefold() in labels or label == WAITING:
            raise Problem(f"There are two categories called “{label}”. Give one another name." if label != WAITING else f"“{WAITING}” is what Tally calls the answers still to be sorted. Give the category another name.")
        labels.add(label.casefold())
        code = c.get("code")
        if isinstance(code, bool) or not isinstance(code, int) or not 1 <= code <= 9998 or code in used:
            raise Problem("Each category needs a code of its own, a whole number from 1.")
        used.add(code)
        out.append({"code": code, "label": label})
    if not out:
        raise Problem("Make at least one category.")
    if len(out) > MOST_CATEGORIES:
        raise Problem(f"That is {len(out)} categories, and there can be up to {MOST_CATEGORIES}.")
    return out


def sort_answers(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """Make the variable, or the variables, the sorted answers give; or make
    them again, when this sorting was saved before."""
    var = _source(meta, o.get("var"))
    into, many = str(o.get("into") or "").strip(), o.get("many") is True
    categories = _categories(o.get("categories"))
    given = o.get("answers") if isinstance(o.get("answers"), dict) else {}
    codes = [c["code"] for c in categories]
    put = {}
    for k, some in given.items():
        some = [c for c in dict.fromkeys(some if isinstance(some, list) else []) if c in codes]
        if some:
            if len(some) > 1 and not many:
                raise Problem("An answer is in more than one category. Choose “As many as fit”, or take it out of all but one.")
            put[str(k)] = some
    made = made_from(meta, var["name"]).get(into)
    if made and o.get("new") is True:
        raise Problem(f"These answers already have a sorting called {into}. Choose it under Sorting to go on with it, or give this one another name.")
    old = {v["name"]: v for v in made["vars"]} if made else {}
    others = {n.lower() for n in df.columns if n not in old} | {s["name"].lower() for s in meta.get("sets") or [] if s["name"] != into or not made}
    names = {c["code"]: f"{into}_{c['code']}" for c in categories} if many else {None: into}
    if not all(NAME_RE.match(n) for n in names.values()) or not NAME_RE.match(into):
        raise Problem("The name for the sorted answers starts with a letter and holds only letters, numbers and underscores.")
    if made and many and made["many"]:                              # a variable renamed since keeps the name it was given
        names.update({c: v["name"] for c, v in _codes(made) if c in names})
    taken = next((n for n in [into, *names.values()] if n.lower() in others), None)
    if taken:
        raise Problem(f"There is already a variable called {taken}. Give the sorted answers another name.")

    keys = answers_of(df[var["name"]], var)
    waiting = float(99 if max(codes) < 99 else 999 if max(codes) < 999 else 9999)
    asked = keys.notna()
    is_sorted = keys.isin(list(put))
    # What someone has since called the result, or said about its measure, stands.
    before = next((s for s in meta.get("sets") or [] if s["name"] == into), {}) if many else old.get(into) or {}
    label = clean_name(o.get("label") or before.get("label") or var.get("label") or var["name"], 200)

    def measure(name: str) -> str:
        return (old.get(name) or {}).get("measure") or "nominal"
    columns, known = {}, {}

    def kept(name: str, real: set) -> list:
        """The missing codes a person marked themselves, for categories still there."""
        return [m for m in (old.get(name) or {}).get("missing") or [] if m in real]
    # A case can hold a sorting and no answer here: its answer came with another file, under another name.
    no_text = df[var["name"]].map(text_key, na_action="ignore").fillna("") == ""

    def with_theirs(values: pd.Series, name: str, real: list) -> pd.Series:
        if name not in old:
            return values
        return values.where(~(no_text & df[name].isin(real)), df[name])
    if many:
        for c in categories:
            name, inside = names[c["code"]], {k for k, some in put.items() if c["code"] in some}
            columns[name] = keys.isin(list(inside)).astype("float64").where(is_sorted, waiting).where(asked)
            columns[name] = with_theirs(columns[name], name, [0, 1])
            known[name] = {"label": c["label"], "values": {"0": "Not mentioned", "1": "Mentioned", code_key(waiting): WAITING}, "measure": measure(name), "missing": [int(waiting)],
                           "sorted_from": {"var": var["name"], "into": into, "many": True, "code": c["code"]}}
    else:
        columns[into] = keys.map({k: float(some[0]) for k, some in put.items()}).astype("float64").where(is_sorted, waiting).where(asked)
        columns[into] = with_theirs(columns[into], into, codes)
        known[into] = {"label": label, "values": {**{str(c["code"]): c["label"] for c in categories}, code_key(waiting): WAITING}, "measure": measure(into),
                       "missing": [*kept(into, set(codes)), int(waiting)], "sorted_from": {"var": var["name"], "into": into, "many": False}}
    left = [n for n in df.columns if n not in old or n in columns]
    out = df[left].copy()
    after = left.index(var["name"]) + 1                             # beside the answers they came from
    for name, values in columns.items():
        if name in out.columns:
            out[name] = values
        else:
            out.insert(after, name, values)
            after += 1
    sets = [s for s in meta.get("sets") or [] if s["name"] != into or not made]
    if many and len(columns) > 1:
        sets.append({"name": into, "label": label, "kind": "dichotomy", "vars": list(columns), "counted": 1})
    meta["sets"] = sets
    done, total = int(is_sorted.sum()), int(asked.sum())
    say = f"{var['name']} sorted into {len(categories)} categor{'y' if len(categories) == 1 else 'ies'}, in {into}{'_1 and so on' if many else ''}. "
    say += "Every answer is sorted." if done == total else f"{total - done:,} of {total:,} cases with an answer are not sorted yet and count as missing."
    return {"df": out, "known": known, "say": say}
