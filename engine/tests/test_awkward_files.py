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


@pytest.mark.parametrize("weight", [None, "wt"], ids=["unweighted", "weighted"])
@pytest.mark.parametrize("name", list(awkward()))
def test_every_analysis_runs_or_says_what_is_wrong_on_an_awkward_file(files, name, weight):
    st = Study(files, awkward()[name].reset_index(drop=True), known={**KNOWN, "worry": {"measure": "ordinal"}}, weight=weight)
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
