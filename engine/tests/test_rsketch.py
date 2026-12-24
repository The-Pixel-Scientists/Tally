"""The R shown under a result. Each case here was run in R itself
(reference/make_r_sketches.py), and what it printed is kept with the figures
of Tally's that were in it. So a change to the lines, or to a figure, shows
up here without R: run that script again when the lines were meant to change."""

import json

import pytest
import rsketch_cases as cases
from conftest import Study, data

from tally_engine.procedures import REGISTRY, rsketch

KEPT = json.loads((cases.HERE / "r_sketches.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", KEPT)
def test_r_gives_tallys_figures(case):
    out = cases.result(case)
    assert out["r"] == KEPT[case]["r"]
    # A search stops a little sooner or later on another computer, so what held where R was run is given more room here.
    there, _ = cases.held(out, KEPT[case]["said"], near=2e-4)
    assert set(KEPT[case]["held"]) <= {f.rsplit("=", 1)[0] for f in there}


def test_every_analysis_with_r_has_been_run_in_it():
    assert set(rsketch.MAKERS) <= set(REGISTRY)
    assert set(rsketch.MAKERS) == {cases.CASES[k][0] for k, kept in KEPT.items() if kept["held"]}


def test_an_analysis_without_r_yet_says_nothing_of_it():
    assert "r" not in cases.result("tree")


def test_writing_the_r_leaves_the_result_as_it_was(files, monkeypatch):
    """A predictor few were asked, under a very uneven weight: the warning is about them, whatever the R was written from."""
    df = data("study").iloc[:400].reset_index(drop=True)
    df["asked"] = df["age"].where(df.index < 60)
    df["heavy"] = 1.0
    df.loc[0, "heavy"] = 5000.0
    s = Study(files, df, weight="heavy")
    chosen = {"dependent": ["satisfied"], "covariates": ["asked"], "factors": []}
    out = s.run("regression_logistic", **chosen).result
    warning = next(b["text"] for b in out["blocks"] if b["type"] == "notice")
    assert warning.startswith("Do not rely on this result.") and "59 cases" in warning
    monkeypatch.setattr(rsketch, "MAKERS", {})
    plain = s.run("regression_logistic", **chosen).result
    assert "r" not in plain and plain["blocks"] == out["blocks"]
