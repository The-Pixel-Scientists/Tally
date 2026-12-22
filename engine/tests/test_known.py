"""Margins of error when a weight was matched to population figures that are
known for certain (#296): the residuals about the margins, against R's survey
package (reference/make_known_reference.R)."""

import json
from pathlib import Path

import numpy as np
import pytest

from conftest import data
from test_compare import KNOWN
from test_weighting import CELLS, GENDER, REGION, WORRY

from tally_engine import project, survey
from tally_engine.datasets import clean_matched
from tally_engine.procedures import Ctx, load_all, run
from tally_engine.transforms import apply

R = json.loads((Path(__file__).parent / "reference" / "known_reference.json").read_text())
CROSSED = {"vars": ["gender", "region"], "cells": [{"at": [str(g), str(r)], "share": CELLS[(g - 1) * 4 + r - 1]} for g in (1, 2) for r in (1, 2, 3, 4)]}
HOW = {"even": ([GENDER, REGION], {}, {}), "drawn": ([GENDER, WORRY], {"start": ["wt"]}, {}),
       "clustered": ([GENDER, WORRY], {"start": ["wt"]}, {"strata": "region", "cluster": "clinic"}),
       "cells": ([CROSSED], {"start": ["wt"]}, {})}


def change(s, op, **o):
    apply(s.files, s.meta["id"], op, o)
    return s.files.read_meta(s.meta["id"])


@pytest.fixture()
def weighted(study):
    """The study file, weighted as one of the runs R made."""
    def make(how="even", known=True, **more):
        targets, slots, design = HOW[how]
        s = study(data("study"), known=KNOWN)
        names = [n for t in targets for n in t["vars"]]
        out = s.run_keeping("rake", {"targets": targets, "known": known, "method": "cells" if how == "cells" else "rake", **more}, vars=names, **slots)
        s.meta = s.files.read_meta(s.meta["id"])
        if design:
            s.meta = change(s, "weight", var=out.result["saved"][0], **design)
        return s
    return make


def close(ours, theirs):
    np.testing.assert_allclose(ours, theirs, rtol=1e-6)


@pytest.mark.parametrize("how", list(HOW))
def test_standard_errors_are_rs(weighted, how):
    s, r = weighted(how), R[how]
    ctx = Ctx(s.files, s.meta)
    f = ctx.frame(["score1"])
    m, se = survey.mean_se(f["score1"].to_numpy(), ctx.w(f))
    close([m, se], [*np.ravel(r["score"]["at"]), *np.ravel(r["score"]["se"])])
    # A part of the sample: those outside it count too.
    f = ctx.frame(["score1", "region", "age"])
    f = f[(f["region"] == 2) & (f["age"] > 40)]
    m, se = survey.mean_se(f["score1"].to_numpy(), ctx.w(f))
    close([m, se], [*np.ravel(r["part"]["at"]), *np.ravel(r["part"]["se"])])
    f = ctx.frame(["worry", "region"])
    f = f[f["region"] == 2]
    p, V = survey.proportions_cov(np.stack([(f["worry"] == k).to_numpy(dtype=float) for k in (1, 2, 3)], axis=1), ctx.w(f))
    close(p, r["south"]["at"])
    close(np.sqrt(np.diag(V)), r["south"]["se"])
    # The same without writing the scores out, as large tables have it.
    q, U = survey.cells_cov(f["worry"].to_numpy(dtype="int64") - 1, 3, ctx.w(f))
    np.testing.assert_allclose(U, V, rtol=1e-9, atol=1e-18)


@pytest.mark.parametrize("how", list(HOW))
def test_whole_analyses_follow_it(weighted, how):
    s, r = weighted(how), R[how]
    out = s.run("crosstabs", {}, rows=["worry"], cols=["satisfied"])
    row = next(x for t in out.tables() for x in t["rows"] if any(isinstance(v, float) and v == pytest.approx(r["chi"]["F"], rel=1e-6) for v in x.values()))
    assert any(isinstance(v, float) and v == pytest.approx(r["chi"]["p"], rel=1e-5) for v in row.values())
    out = s.run("regression_linear", dependent=["score1"], covariates=["q1"], factors=["gender"])
    rows = {round(x["b"], 9): x["se"] for t in out.tables() for x in t["rows"] if x.get("b") is not None and x.get("se") is not None}
    for b, se in zip(r["slope"]["at"], r["slope"]["se"]):
        assert any(k == pytest.approx(b, rel=1e-6) and v == pytest.approx(se, rel=1e-6) for k, v in rows.items()), rows
    assert any("Margins of error allow for the population figures being known (Gender" in t for t in notices(out))


def notices(out):
    return [b["text"] for b in out.result["blocks"] if b["type"] == "notice"]


def test_a_figure_the_weight_settles_keeps_its_ordinary_margin(weighted):
    """R gives nought (1.8e-16). A test of it would divide by that."""
    assert max(R["even"]["gender"]["se"]) < 1e-12
    got = {}
    for known in (True, False):
        s = weighted(known=known)
        ctx = Ctx(s.files, s.meta)
        f = ctx.frame(["gender"])
        got[known] = survey.mean_se((f["gender"] == 1).to_numpy(dtype=float), ctx.w(f))
        cells = survey.cells_cov(f["gender"].to_numpy(dtype="int64") - 1, 2, ctx.w(f))[1]
        assert cells[0, 0] == pytest.approx(got[known][1] ** 2)
    assert got[True] == pytest.approx(got[False]) and got[True][1] > 0.01


def test_it_is_a_choice_and_off_to_start_with(weighted):
    s = weighted(known=False)
    assert not any(v.get("matched") for v in s.meta["variables"])
    assert not any("Margins of error" in t for t in notices(s.run("descriptives", vars=["score1"])))


def test_it_stops_when_the_cases_no_longer_match(weighted):
    s = weighted()
    df = s.files.read_frame(s.meta)
    s.files.save(s.meta, df.iloc[:300].reset_index(drop=True), known={v["name"]: v for v in s.meta["variables"]})
    s.meta = s.files.read_meta(s.meta["id"])
    assert Ctx(s.files, s.meta).sample().get("known") is None
    assert any("no longer do" in t for t in notices(s.run("descriptives", vars=["score1"])))


def test_it_survives_a_new_name_and_a_project(weighted, tmp_path):
    s = weighted("drawn")
    for old, new in (("gender", "sex"), ("wt", "drawn_by")):
        s.meta = change(s, "variable", name=old, rename=new)
    assert Ctx(s.files, s.meta).sample().get("known") is not None
    project.save(s.files, s.meta["id"], str(tmp_path / "p.tally"))
    opened = project.open_project(s.files, str(tmp_path / "p.tally"))
    opened = s.files.read_meta(opened["id"])
    assert Ctx(s.files, opened).sample().get("known") is not None


@pytest.mark.parametrize("bad", [None, [], {"margins": []}, {"margins": [{"vars": ["a"], "cells": [{"at": ["1", "2"], "share": 0.5}]}], "start": None},
                                 {"margins": [{"vars": [1], "cells": [{"at": ["1"], "share": 0.5}]}], "start": None},
                                 {"margins": [{"vars": ["a"], "cells": [{"at": ["1"], "share": "x"}]}], "start": None}, {"margins": [{"vars": ["a"], "cells": [{"at": ["1"], "share": 1}]}], "start": 3}])
def test_nonsense_in_a_project_is_dropped(bad):
    assert clean_matched(bad) is None


CASES = [c for c in json.loads((Path(__file__).parents[2] / "app" / "e2e" / "cases.json").read_text()) if c["file"] == "study.csv" and c["known"]]


def test_every_weighted_analysis_takes_it(weighted):
    """Each runs, and none loses the known figures on the way: an estimate
    asked for with plain weights stops it (survey.design_of)."""
    s, procs, seen = weighted(), load_all(), 0
    for c in CASES:
        if procs[c["procedure"]].weights != "survey":
            continue
        out = run(c["procedure"], {"slots": c["slots"], "options": c["options"]}, s.files, s.files.read_meta(s.meta["id"]))
        assert any("Margins of error allow" in b.get("text", "") for b in out["blocks"]), c["procedure"]
        seen += 1
    assert seen > 15
