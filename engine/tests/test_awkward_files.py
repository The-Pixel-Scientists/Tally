"""Every analysis on awkward files: very few cases, a variable that never
varies, one that is all missing, a grouping with one group left, and most
values missing. Each either runs or says in words what is wrong (a
Problem); none fails with an error a person cannot read."""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import pytest
from conftest import Study, data
from test_compare import KNOWN

from tally_engine import datasets, quality, transforms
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


def test_codes_with_noughts_in_front_keep_them():
    from tally_engine.textfiles import look_at_text

    table = look_at_text("id,postcode,age,amount,year\n001234,02139,07,0450.50,2024\n000077,10001,12,12.5,2025\n004321,NA,08,3,2024\n")
    got = table.read()
    assert got["id"].tolist() == ["001234", "000077", "004321"] and got["postcode"].tolist()[:2] == ["02139", "10001"]
    assert [got[c].tolist() for c in ("age", "amount", "year")] == [[7, 12, 8], [450.5, 12.5, 3], [2024, 2025, 2024]]
    assert table.notes == ["“id” and “postcode” hold codes that start with 0, such as 001234, so they were kept as text and no 0 was lost."]
    assert table.read(["id"])["id"].tolist() == got["id"].tolist()
    # of different lengths, or with a word among them further down, they are read as they were
    assert look_at_text("id,x\n0012,1\n134,2\n").read()["id"].tolist() == [12, 134]
    assert look_at_text("id\n" + "\n".join(f"{i:05d}" for i in range(1, 2500)) + "\n123456\n").read()["id"].tolist()[-1] == 123456


def test_a_code_whose_first_nought_comes_late_keeps_it():
    from tally_engine.textfiles import look_at_text

    late = look_at_text("zip,year,pay\n" + "\n".join(f"{z:05d},{2000 + z % 20},{z}" for z in range(99_999, 1_000, -30)) + "\n")
    got = late.read()
    assert got["zip"].iloc[-1] == "01029" and got["zip"].iloc[0] == "99999" and "codes that start with 0" in late.notes[0]
    assert got["year"].iloc[0] == 2019 and got["pay"].iloc[-1] == 1029, "a number whose length changes is a number"
    # a space after each comma, and a cell of nothing but a space
    spaced = look_at_text("n, id\n1, 001234\n2, \n3, 000077\n")
    assert spaced.read().iloc[:, 1].tolist()[::2] == ["001234", "000077"] and spaced.notes


def test_a_number_that_names_a_school_is_no_amount():
    measure = lambda said, answers: datasets.guess_measure(pd.Series(answers, dtype="float64"), "number", 0, said=said)
    each = lambda n, times, start=1: [i for i in range(start, start + n) for _ in range(times)]
    assert measure("school", each(65, 10)) == measure("Hospital no", each(22, 2)) == measure("district", each(6, 4)) == "nominal"
    assert measure("Cost Center", [4100, 4200, 4300] * 20) == measure("GL account", [610000, 620100, 630500] * 20) == measure("Account code", [610000, 620100, 630500] * 20) == "nominal"
    assert measure("school", each(17, 40, 3)) == "scale"                # years at school
    assert measure("family", each(13, 40)) == "scale"                   # how many are in it
    assert measure("hospital", each(12, 40, 0)) == "scale"              # stays in one, and most had none
    assert measure("Trials", each(14, 20)) == "scale" and measure("Shop", [1250, 980, 1410, 1105, 2210, 1870]) == "scale"


def test_cases_a_quarter_are_numbers_however_few_quarters_there_are():
    few = pd.Series([13, 12, 5, 8, 4, 12, 9, 5, 13, 7, 6, 11, 5, 12, 13, 4, 8, 9.0])
    assert datasets.guess_measure(few, "number", 0, said="C_diff_cases") == "scale"
    assert datasets.guess_measure(few.clip(1, 7), "number", 0, said="Worry about falls") == "ordinal"


@pytest.mark.parametrize("marks", [["c", "x", "z"], ["[c]", "[low]", "[x]"], [":", "~", "*"], ["SUPP", "S", "k"]])
def test_the_marks_of_official_statistics_are_no_figure(files, marks):
    df = pd.DataFrame({"Area": [f"Area {i}" for i in range(30)], "Pct": [f"{3 + 1.7 * i:.1f}" for i in range(20)] + [marks[0]] * 5 + [marks[1]] * 4 + [marks[2]]})
    meta = Study(files, df).meta
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if any(v["name"] == "Pct" for v in f["vars"]))
    assert found["id"] == "numbers_as_text"
    meta = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["meta"]
    assert files.read_frame(meta)["Pct"].notna().sum() == 20


@pytest.mark.parametrize("answers, measure", [
    ([21, 24, 24, 25, 26, 29, 29, 32, 32, 32, 34, 38], "scale"),            # cars in each of twelve hours
    ([10, 20, 30, 40, 50] * 2, "ordinal"), ([1, 2, 4, 8, 16, 32] * 2, "ordinal"),      # tens, and doses that double
    ([1991, 1992, 1995, 1998, 2001, 2002] * 2, "ordinal"), ([11, 12, 13, 21, 22, 23] * 5, "ordinal"),        # years, and codes with many cases each
])
def test_few_numbers_that_differ_are_amounts_and_not_codes(answers, measure):
    assert datasets.guess_measure(pd.Series(answers, dtype="float64"), "number", 0, said="Mon") == measure


def test_money_beside_a_word_is_money(files):
    from conftest import Study
    from tally_engine import quality

    of = lambda answers: (quality.numbers_as_text((s := Study(files, pd.DataFrame({"Jan": answers}))).meta, s.meta["variables"][0], s.files.read_frame(s.meta)["Jan"]) or {}).get("id")
    assert of(["£10"] * 12 + ["£5"] * 6 + ["owed"] * 5) == "numbers_as_text"
    assert of(["10"] * 12 + ["5"] * 6 + ["owed"] * 5) is None                # 5 and 10 may be codes
