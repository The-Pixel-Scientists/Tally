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

import numpy as np
import pandas as pd

from .datasets import Files, base_of_file

SAID = 2                # what has changed, said in full; the rest are counted
KEPT = 20_000           # marks held in memory: a few characters each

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


def _kept(key: tuple, tagged, work) -> str:
    if tagged and key in _marks:
        return _marks[key]
    out = work()
    if tagged:                                      # each save of the data has a tag of its own, so what is kept for one never goes out of date
        with _turn:
            if len(_marks) >= KEPT:
                _marks.clear()
            _marks[key] = out
    return out


def marks(files: Files, meta: dict, names: list[str]) -> dict[str, str]:
    """A mark for each variable's values, in whatever order the cases are."""
    where = files.data_key(meta)
    return {n: _kept((where, n), meta.get("tag"), lambda n=n: _sum(_hashes(files.read_frame(meta, [n])[n]))) for n in names}


def cases(files: Files, meta: dict, names: list[str], in_order: bool = False) -> str:
    """A mark for which values go together in a case. in_order: for a
    result that goes by the order of the cases too."""
    def work():
        row = np.zeros(int(meta.get("rows") or 0), dtype="uint64")
        for n in names:
            row = row * np.uint64(1099511628211) + _hashes(files.read_frame(meta, [n])[n])
        return hashlib.sha256(row.tobytes()).hexdigest()[:32] if in_order else _sum(row)
    return _kept((files.data_key(meta), tuple(names), in_order), meta.get("tag"), work)


# Analyses whose figures go by the order of the cases: runs of them, random draws that fall on other cases, or
# cases named by their numbers. For some it is one option's doing (its default beside it).
BY_ORDER = {"runs_test", "mediation", "kmeans", "tree", "discriminant", "multiple_imputation", "propensity", "meta_analysis"}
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
        result["seen"] = {"rows": int(meta.get("rows") or 0), "marks": marks(files, meta, names), "cases": cases(files, meta, names, _by_order(result))}


def _called(meta: dict, name: str) -> str:
    v = next((v for v in meta["variables"] if v["name"] == name), {})
    return f"“{v.get('label') or name}”"


def changed(files: Files, meta: dict, result: dict, weights: str = "survey", splits: bool = True) -> list[str]:
    """What has changed in the file since a result was made, as far as it
    can change that result: each a few words, the widest change first.
    weights, splits: what the analysis makes of the file's weight and split."""
    from .procedures import reading_of

    was = result.get("reading")
    if not isinstance(was, dict) or not isinstance(was.get("variables"), dict):
        return []
    spec = result.get("spec") or {}
    named = {n for box in (spec.get("slots") or {}).values() if isinstance(box, list) for n in box} | {v for v in (spec.get("options") or {}).values() if isinstance(v, str)}
    now = reading_of(meta, set(was["variables"]), named)
    out = []

    if was.get("filter") != now["filter"]:
        out.append(f"the filter is now {now['filter']}" if now["filter"] else "the filter is now off")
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
            every = sorted(seen["marks"])
            if len(every) != len(here) or seen.get("cases") != cases(files, meta, every, _by_order(result)):
                values = marks(files, meta, here)
                other = [n for n in here if seen["marks"].get(n) != values[n]]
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
