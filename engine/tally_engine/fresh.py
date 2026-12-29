"""Whether a result still says what its file says (issue #399).

A result is kept as it was when it ran, and the file goes on changing: a
filter, a weight, a value put right. Each result therefore carries a note of
what it saw: how the file was read (its reading, procedures/__init__.py) and
a mark for the values of each variable it used. Held against the file as it
stands, that says what has changed, and nothing else does: a new variable, or
the cases put in another order, leaves a result as good as it was.

Nothing here runs an analysis. The person decides whether to run one again.
"""

from __future__ import annotations

import hashlib
import threading
import tokenize
from collections.abc import Iterator

import numpy as np
import pandas as pd

from . import expressions
from .chosen import in_words
from .datasets import Files, base_of_file

SAID = 2                # what has changed, said in full; the rest are counted
CELLS = 5_000_000       # values read at a time
KEPT = 20_000           # marks held in memory: a few characters each

OF_NAMES = {"reverse", "errors"}        # options typed as text that name variables

_marks: dict[tuple, str] = {}
_turn = threading.Lock()


def _hashes(series: pd.Series) -> np.ndarray:
    if series.dtype.kind in "biuf":                 # 1 and 1.0 are the same answer, however the column is stored
        series = series.astype("float64")
    return pd.util.hash_pandas_object(series, index=False).to_numpy(dtype="uint64")


def _sum(hashes: np.ndarray) -> str:
    """One mark for a column of hashes that does not go by their order."""
    mixed = (hashes ^ (hashes >> np.uint64(29))) * np.uint64(0xBF58476D1CE4E5B9)
    return f"{int(hashes.sum(dtype='uint64')):016x}{int(mixed.sum(dtype='uint64')):016x}"


def _keep(meta: dict, new: dict[tuple, str]) -> None:
    if meta.get("tag"):                             # each save of the data has a tag of its own, so what is kept for one never goes out of date
        with _turn:
            if len(_marks) + len(new) > KEPT:
                _marks.clear()
            _marks.update(new)


def _each(files: Files, meta: dict, names: list[str]) -> Iterator[tuple[str, np.ndarray]]:
    """Each variable's hashes, read some at a time: one by one, the file is opened for each."""
    some = max(1, min(50, CELLS // max(1, int(meta.get("rows") or 0))))
    for i in range(0, len(names), some):
        for n, series in files.read_frame(meta, names[i:i + some]).items():
            yield n, _hashes(series)


def marks(files: Files, meta: dict, names: list[str]) -> dict[str, str]:
    """A mark for each variable's values, in whatever order the cases are."""
    where = files.data_key(meta)
    held = {n: _marks.get((where, n)) if meta.get("tag") else None for n in names}
    held |= {n: _sum(h) for n, h in _each(files, meta, [n for n in names if held[n] is None])}
    _keep(meta, {(where, n): mark for n, mark in held.items()})
    return held


def cases(files: Files, meta: dict, names: list[str], in_order: bool = False) -> str:
    """A mark for which values go together in a case. in_order: for a
    result that goes by the order of the cases too. The mark of each
    variable is made from the same reading (marks)."""
    where = files.data_key(meta)
    key = (where, tuple(names), in_order)
    if meta.get("tag") and key in _marks:
        return _marks[key]
    row, each = np.zeros(int(meta.get("rows") or 0), dtype="uint64"), {}
    for n, hashes in _each(files, meta, names):
        row = row * np.uint64(1099511628211) + hashes
        each[where, n] = _sum(hashes)
    out = hashlib.sha256(row.tobytes()).hexdigest()[:32] if in_order else _sum(row)
    _keep(meta, {**each, key: out})
    return out


# Analyses whose figures go by the order of the cases: runs of them, random draws that fall on other cases, or
# cases named by their numbers. For some it is one option's doing (its default beside it).
BY_ORDER = {"runs_test", "mediation", "kmeans", "tree", "discriminant", "multiple_imputation", "propensity", "meta_analysis", "case_list"}
BY_ORDER_WITH = {"regression_linear": ("diagnostics", True), "explore": ("extremes", False)}


def _by_order(result: dict) -> bool:
    """Whether sorting the file changes the result. A series with no
    variable for its time goes by the order of the cases too."""
    spec, proc = result.get("spec") or {}, result.get("procedure")
    if proc in BY_ORDER:
        return True
    if proc in BY_ORDER_WITH:
        option, usual = BY_ORDER_WITH[proc]
        return bool((spec.get("options") or {}).get(option, usual))
    slots = spec.get("slots") or {}
    return "series" in slots and not slots.get("time")


def note(files: Files, meta: dict, result: dict) -> None:
    """Put in a result what it saw of the file's values."""
    names = sorted(((result.get("reading") or {}).get("variables") or {}))
    here = {v["name"] for v in meta["variables"]}
    if names and here.issuperset(names):
        together = cases(files, meta, names, _by_order(result))         # first, as it makes the marks too
        result["seen"] = {"rows": int(meta.get("rows") or 0), "marks": marks(files, meta, names), "cases": together}


def names_now(meta: dict, names: set[str]) -> dict[str, str]:
    """What the variables that a result was made with are called now, for
    those that have another name. One that could be either of two is left."""
    here = {v["name"] for v in meta["variables"]}
    out = {}
    for n in sorted(names - here):
        whose = [v["name"] for v in meta["variables"] if n in (v.get("called") or [])]
        if len(whose) == 1 and whose[0] not in names:
            out[n] = whose[0]
    return out


def by_its_names_now(result: dict, meta: dict) -> dict:
    """A result with its choices, and how it read the file, by the names that
    its variables have now."""
    reading, spec = result.get("reading"), result.get("spec")
    if not isinstance(reading, dict) or not isinstance(spec, dict) or not isinstance(reading.get("variables"), dict):
        return result
    now = names_now(meta, set(reading["variables"]))
    if not now:
        return result

    def moved(x):
        if isinstance(x, str):
            return now.get(x, x)
        return [moved(y) for y in x] if isinstance(x, list) else {k: moved(y) for k, y in x.items()} if isinstance(x, dict) else x

    def in_text(text: str) -> str:
        for old, new in now.items():
            try:
                text = expressions.renamed(text, old, new)
            except (SyntaxError, tokenize.TokenError):              # words that are no formula, such as Don't know
                return text
        return text

    read = {**reading, "variables": {now.get(n, n): v for n, v in reading["variables"].items()}, "filter": in_text(reading["filter"]) if reading.get("filter") else None,
            **{k: moved(reading[k]) for k in ("weight", "split", "design") if k in reading},
            **({"sets": [{**s, "vars": moved(s["vars"])} for s in reading["sets"]]} if reading.get("sets") else {})}
    # Of the options, those made of variables' names: which item is of which factor, the items to turn round. A label somebody typed stays.
    options = {k: moved(v) if isinstance(v, list | dict) else in_text(v) if k in OF_NAMES and isinstance(v, str) else v for k, v in (spec.get("options") or {}).items()}
    return {**result, "reading": read, "spec": {**spec, "slots": moved(spec.get("slots") or {}), "options": options}}


def _called(meta: dict, name: str) -> str:
    v = next((v for v in meta["variables"] if v["name"] == name), {})
    return f"“{v.get('label') or name}”"


def changed(files: Files, meta: dict, result: dict, weights: str = "survey", splits: bool = True) -> list[str]:
    """What has changed in the file since a result was made, as far as it
    can change that result: each a few words, the widest change first.
    weights, splits: what the analysis makes of the file's weight and split."""
    from .procedures import reading_of

    named_then = result
    result = by_its_names_now(result, meta)
    was = result.get("reading")
    if not isinstance(was, dict) or not isinstance(was.get("variables"), dict):
        return []
    spec = result.get("spec") or {}
    named = {n for box in (spec.get("slots") or {}).values() if isinstance(box, list) for n in box} | {v for v in (spec.get("options") or {}).values() if isinstance(v, str)}
    now = reading_of(meta, set(was["variables"]), named)
    out = []

    if was.get("filter") != now["filter"]:
        words = in_words(now["filter"], meta["variables"])
        out.append(f"the filter is now: {words}" if words else f"the filter is now {now['filter'] or 'off'}")
    design, today = was.get("design") or {}, now.get("design") or {}
    counted = "frequency" in (design.get("kind"), today.get("kind"))
    by_weight = weights == "survey" or (weights == "ignored" and counted)
    if by_weight and was.get("weight") != now["weight"]:
        out.append(f"the weight is now {now['weight']}" if now["weight"] else "the weight is now off")
    elif by_weight and design != today:
        out.append("the sample design has changed")
    if splits and (was.get("split") or []) != now["split"]:
        out.append("the file is now split by " + ", ".join(now["split"]) if now["split"] else "the file is no longer split")
    if result.get("percentages") and (was.get("base") or "valid") != base_of_file(meta) and any(v.get("missing") or v.get("missing_range") for v in now["variables"].values()):
        out.append("percentages are now of everyone asked" if base_of_file(meta) == "asked" else "percentages are now of the cases with an answer")

    # A variable read only for a part of the file that is told above, or that this analysis leaves aside, is not told again.
    of_design = {was.get("weight"), design.get("strata"), design.get("cluster")} - {None}
    of_split = set(was.get("split") or [])
    told = (of_design if not by_weight or was.get("weight") != now["weight"] or design != today else set()) | (of_split if not splits or of_split != set(now["split"]) else set())
    names = [n for n in was["variables"] if n in named or n not in told]
    gone = [n for n in names if n not in now["variables"]]
    out += [f"“{n}” is no longer in the file" for n in gone]

    seen = result.get("seen")
    here = [n for n in names if n in now["variables"]]
    if isinstance(seen, dict) and isinstance(seen.get("marks"), dict) and not gone:
        rows = int(meta.get("rows") or 0)
        if seen.get("rows") != rows:
            out.append(f"the file has {rows:,} case{'s' if rows != 1 else ''}, and had {seen.get('rows') or 0:,}")
        else:
            now_called = names_now(meta, set(named_then["reading"]["variables"]))
            held = {now_called.get(n, n): seen["marks"][n] for n in sorted(seen["marks"])}            # in the order they were marked in
            every = list(held)
            if len(every) != len(here) or seen.get("cases") != cases(files, meta, every, _by_order(result)):
                values = marks(files, meta, here)
                other = [n for n in here if held.get(n) != values[n]]
                out += [f"{_called(meta, n)} has other values" for n in other]
                if not other and len(every) == len(here):
                    out.append("the cases are in another order" if _by_order(result) else "the values are with other cases")

    for n in here:
        old, new = was["variables"][n], now["variables"][n]
        if any((old.get(k) or None) != (new.get(k) or None) for k in ("missing", "missing_range")):
            out.append(f"{_called(meta, n)} has other missing codes")
        elif any((old.get(k) or None) != (new.get(k) or None) for k in ("label", "values")):
            out.append(f"{_called(meta, n)} has other labels")
        elif old.get("type") != new["type"] or old.get("measure") != new["measure"]:
            out.append(f"{_called(meta, n)} is read as another kind of variable")
    if result is not named_then:            # where a result names a variable by its label, it says what it did
        out += [f"{old} is now called {new}" for old, new in names_now(meta, set(named_then["reading"]["variables"])).items() if not was["variables"][new].get("label")]
    return out


def out_of_date(files: Files, meta: dict, items: list[dict]) -> dict[str, str]:
    """The results the file has moved on from, by id, each with what has
    changed since."""
    from .procedures import load_all

    procs = load_all()
    out = {}
    for item in items:
        if not item.get("procedure"):               # a heading or a note
            continue
        proc = procs.get(item["procedure"])
        changes = changed(files, meta, item, proc.weights if proc else "survey", proc.split if proc else True)
        if changes:
            out[item["id"]] = sentence(changes)
    return out


def sentence(changes: list[str]) -> str:
    """What has changed, in one line."""
    said, more = changes[:SAID], len(changes) - SAID
    if more > 0:
        said.append(f"{more} more thing{'s have' if more != 1 else ' has'} changed")
    words = said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]
    return f"The file has changed since this was run: {words}."
