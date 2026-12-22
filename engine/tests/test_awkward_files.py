"""Every analysis on awkward files: very few cases, a variable that never
varies, one that is all missing, a grouping with one group left, and most
values missing. Each either runs or says in words what is wrong (a
Problem); none fails with an error a person cannot read."""

from __future__ import annotations

import json
import re

import numpy as np
import pytest
from conftest import Study, data
from test_compare import KNOWN

from tally_engine.datasets import Problem
from tally_engine.procedures import load_all, run


def awkward():
    base = data("study")
    return {
        "six cases": base.head(6),
        "never varies": base.assign(score1=50.0, region=1),
        "all missing": base.assign(score1=np.nan),
        "one group left": base[base.region == 1],
        "mostly missing": base.mask(np.random.default_rng(0).random(base.shape) < 0.6).assign(id=base.id),
    }


def slots_for(meta, proc):
    """The first variables that suit each slot, one apiece (three where a
    slot takes a list of measures or items), none used twice."""
    used, slots = {"id"}, {}
    for s in proc.slots:
        fits = [v["name"] for v in meta["variables"] if v["name"] not in used
                and (not s.measures or v.get("measure") in s.measures) and (not s.types or v["type"] in s.types)]
        want = max(s.min, 3 if s.id in ("measures", "vars", "items") and s.max is None else 1)
        slots[s.id] = fits[:want]
        used |= set(slots[s.id])
    return slots


def words(x):
    """Every sentence, title and chart's words in a result."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ("text", "headline", "description", "subtitle", "title", "label") and isinstance(v, str):
                yield v
            else:
                yield from words(v)
    elif isinstance(x, list):
        for v in x:
            yield from words(v)


HOW = {
    "plain": {},
    "weighted": {"weight": "wt"},
    "survey design": {"weight": "wt", "design": {"kind": "survey", "strata": "region", "cluster": "clinic"}},
    "split": {"split": ["gender"]},
    "filtered": {"filter": {"expr": "age >= 30"}},
}


@pytest.mark.parametrize("how", list(HOW))
@pytest.mark.parametrize("name", list(awkward()))
def test_every_analysis_runs_or_says_what_is_wrong_on_an_awkward_file(files, name, how):
    st = Study(files, awkward()[name].reset_index(drop=True), known={**KNOWN, "worry": {"measure": "ordinal"}}, **HOW[how])
    ran = 0
    for pid, proc in load_all().items():
        if not proc.needs_file:
            continue
        try:
            out = run(pid, {"slots": slots_for(st.meta, proc), "options": {"samples": 200, "m": 2}}, files, st.meta)
            json.dumps(out)
            said = [t for t in words(out["blocks"]) if re.search(r"\bnan\b|\binf\b|NaN|None", t)]
            assert not said, f"{pid}: {said[:2]}"
            ran += 1
        except Problem as e:
            assert str(e).strip(), pid
    assert ran >= 25


MORE_CHANGES = [
    ("select", {"mode": "filter", "expr": "gender = 1"}), ("select", {"mode": "sample", "percent": 10}),
    ("aggregate", {"by": ["region"], "measures": [{"var": "score1", "fn": f} for f in ("mean", "median", "sum", "sd", "min", "max", "n", "first", "last")]}),
    ("sort", {"by": [{"var": "score1", "desc": True}]}), ("weight", {"var": "wt"}), ("split", {"vars": ["region"]}),
    ("bins", {"var": "score1", "into": "even", "method": "equal_width", "n": 5}), ("bins", {"var": "score1", "into": "tenths", "method": "quantiles", "n": 10}),
    ("rank", {"var": "score1", "into": "r1"}), ("clean_cases", {}), ("delete_cases", {"rows": [0]}),
    ("restructure", {"to": "long", "vars": ["score1", "score2", "score3"], "into": "score", "index": "time"}),
    ("missing_codes", {"vars": ["age"], "codes": [99]}), ("autorecode", {"var": "region", "into": "rc"}), ("standardise", {"vars": ["income"]}),
]


@pytest.mark.parametrize("name", list(awkward()))
def test_every_change_to_the_data_works_or_says_what_is_wrong_on_an_awkward_file(store, name):
    """The changes of the Data menu, each on a fresh copy of an awkward
    file: done, or refused in words."""
    from test_local import CHANGES

    from tally_engine import datasets, transforms

    for op, o in CHANGES + MORE_CHANGES:
        files = datasets.Files(store)
        df, variables = datasets.adopt_frame(awkward()[name].reset_index(drop=True), {})
        meta = files.create("study", df, {v["name"]: v for v in variables})
        try:
            transforms.apply(files, meta["id"], op, json.loads(json.dumps(o)))
        except Problem as e:
            assert str(e).strip(), op


@pytest.mark.parametrize("how", ["plain", "weighted"])
def test_every_analysis_downloads_in_every_format(files, how):
    """Every analysis's result goes into Word, Excel, slides, a web page and
    the PDF's blocks, alone and all together, and each file opens again."""
    import io
    import zipfile

    from tally_engine import export

    st = Study(files, data("study"), known={**KNOWN, "worry": {"measure": "ordinal"}}, **HOW[how])
    items = []
    for pid, proc in load_all().items():
        if not proc.needs_file:
            continue
        try:
            out = run(pid, {"slots": slots_for(st.meta, proc), "options": {"samples": 200, "m": 2}}, files, st.meta)
        except Problem:
            continue
        items.append({**out, "id": pid, "title": pid})
    assert len(items) >= 30
    for group in [[i] for i in items] + [items]:
        for fmt in ("docx", "xlsx", "pptx", "tex"):
            made, _, ext = export.export(group, st.meta, fmt)
            assert zipfile.ZipFile(io.BytesIO(made)).testzip() is None and ext == {"tex": "zip"}.get(fmt, fmt), (group[0]["id"], fmt)
        assert export.export(group, st.meta, "html")[0].lower().startswith(b"<!doctype html>")
        json.dumps(export.to_blocks(export.edited(group), st.meta, {}))
