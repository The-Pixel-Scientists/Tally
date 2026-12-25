"""Files with nothing in them for an analysis to use: it says so in words,
and never stops with an error of its own (found by giving every analysis
random slots of an awkward file)."""

import io

import numpy as np
import pandas as pd
import pytest

from conftest import Study

from tally_engine import fresh
from tally_engine.datasets import Problem, export_frame
from tally_engine import factors, pathways
from tally_engine.procedures import confirm
from tally_engine.transforms import apply

NOBODY = "No case has a value for all of these"


@pytest.mark.parametrize("analysis, slots", [
    ("agreement", {"raters": ["a", "b", "c"]}),
    ("cochran_q", {"measures": ["a", "b", "c"]}),
    ("mcnemar", {"first": ["a"], "second": ["c"]}),
    ("kaplan_meier", {"time": ["x"], "event": ["a"], "by": ["c"]}),
    ("cox", {"time": ["x"], "event": ["a"], "factors": ["c"]}),
    ("moderation", {"x": ["x"], "w": ["a"], "y": ["c"]}),
    ("gee", {"dependent": ["c"], "covariates": ["x"], "cluster": ["b"]}),
    ("glm", {"dependent": ["c"], "covariates": ["x"]}),
])
def test_nobody_has_an_answer_to_them_all(files, analysis, slots):
    d = pd.DataFrame({"a": [0, 1] * 10, "b": [1, 1, 0, 0] * 5, "c": np.nan, "x": np.arange(20) + 1.0})
    with pytest.raises(Problem, match=NOBODY):
        Study(files, d).run(analysis, **slots)


def test_a_tree_of_categories_with_few_cases_each(files):
    x = np.arange(24.0)
    with pytest.raises(Problem, match="a y of its own"):
        Study(files, pd.DataFrame({"x": x[:12], "y": x[:12]})).run("tree", {"kind": "class"}, dependent=["y"], covariates=["x"])
    out = Study(files, pd.DataFrame({"x": x, "y": x // 3})).run("tree", {"kind": "class", "leaf": 1}, dependent=["y"], covariates=["x"])
    assert "3-fold" in out.table("Accuracy")["rows"][1]["what"]


@pytest.mark.parametrize("variance", [0.5, 0.0, -0.1])
def test_something_that_varies_by_less_than_nothing_has_no_standardised_value(variance):
    L, P, E = np.array([[1.0, 0], [0.8, 0], [1.1, 0], [0, 1]]), np.diag([variance, 1.0]), np.diag([1.0, 1, 1, 0])
    of_factors = factors.Model(factors.Shape(4, [[0, 1, 2], [3]]), L, P, E + np.diag([0, 0, 0, 1.0]), "first")
    of_paths = pathways.Flow(pathways.Web(4, [[0, 1, 2], [3]], real=1, paths=[(1, 0)]), L, P, E, np.array([[0, 0], [0.3, 0]]))
    assert np.diag(of_factors.S).min() > 0 and np.diag(of_paths.S).min() > 0, "only the factor is at fault"
    for work, model in ((factors.standardised, of_factors), (pathways.standardised, of_paths)):
        if variance > 0:
            assert work(model)[("load", 1, 0)][0] == pytest.approx(0.8 * (variance / model.S[1, 1]) ** 0.5)
        else:
            with pytest.raises(Problem, match="a variance below nought, which cannot be"):
                work(model)


def test_one_group_with_no_possible_answer_leaves_the_model_for_everyone(files, monkeypatch):
    rng = np.random.default_rng(1)
    d = pd.DataFrame({f"q{i}": rng.normal(size=300) for i in range(3)}).add(rng.normal(size=300), axis=0).assign(g=np.arange(300) % 2)
    slots = {"items": ["q0", "q1", "q2"], "group": ["g"]}
    whole, seen = confirm.standardised, []

    def but_not_the_second_group(f):
        seen.append(f)
        if len(seen) % 3 == 0:                  # everyone, then each of the two groups
            raise Problem("below nought")
        return whole(f)

    monkeypatch.setattr(confirm, "standardised", but_not_the_second_group)
    out = Study(files, d).run("cfa", **slots)
    assert out.table("Loadings")["rows"] and "did not settle on a possible answer in every one of them" in " ".join(out.notices())


def test_what_needs_no_file_says_nothing_of_the_one_that_is_open(files):
    """A sample size is worked out from what was typed: the open file is not its source, and a filter does not date it."""
    s = Study(files, pd.DataFrame({"x": [1.0, 2, 3]}), filter={"expr": "x > 1"}, split=["x"])
    out = s.run("power")
    assert out.charts() and all("source" not in (c.get("footer") or {}) and "subtitle" not in c for c in out.charts())
    result = {**out.result, "id": "r1"}
    files.write_meta({**files.read_meta(s.meta["id"]), "filter": None})
    assert fresh.out_of_date(files, files.read_meta(s.meta["id"]), [result]) == {}


@pytest.mark.parametrize("ends", [[99], ["from", 99], [1, 2, 3], "99", [float("nan"), 1]])
@pytest.mark.parametrize("op, which", [("variable", {"name": "x"}), ("variables", {"vars": ["x"]})])
def test_a_range_of_missing_codes_has_two_ends(files, ends, op, which):
    s = Study(files, pd.DataFrame({"x": [1.0, 2, 99]}))
    with pytest.raises(Problem, match="runs from one number to another"):
        apply(files, s.meta["id"], op, {**which, "missing_range": ends})
    apply(files, s.meta["id"], op, {**which, "missing_range": ["", 0]})
    assert files.read_meta(s.meta["id"])["variables"][0]["missing_range"] == [None, 0]


def test_a_labelled_answer_with_a_character_excel_cannot_hold(files):
    d = pd.DataFrame({"x": ["one\x0bline", "two"]})
    meta = Study(files, d, known={"x": {"values": {"one\x0bline": "One"}, "missing": ["one\x0bline"]}}).meta
    for labels, says in ((True, ["One", "two"]), (False, ["one line", "two"])):
        data = export_frame(files.read_frame(meta), meta, "xlsx", labels)[0]
        assert pd.read_excel(io.BytesIO(data), sheet_name="Data")["x"].tolist() == says
    about = pd.read_excel(io.BytesIO(data), sheet_name="Variables")
    assert "one line = One" in about.iloc[0].tolist()


def test_labels_and_codes_a_variable_cannot_hold_are_not_taken_and_then_lost(files):
    s = Study(files, pd.DataFrame({"day": pd.to_datetime(["2026-01-01", "2026-01-02"]), "said": ["a", "refused"], "x": [1.0, 99]}), known={"x": {"missing": ["old"]}})
    fid = s.meta["id"]
    for o, why in [({"name": "day", "values": {"1": "One"}}, "holds dates"), ({"name": "day", "missing": ["2026-01-01"]}, "holds dates"), ({"name": "day", "missing_range": [1, None]}, "holds dates"),
                   ({"name": "said", "missing_range": [1, 2]}, "one by one"), ({"name": "x", "missing": ["refused"]}, "cannot be one of its missing codes")]:
        with pytest.raises(Problem, match=why):
            apply(files, fid, "variable", o)
    with pytest.raises(Problem, match="nothing to mark"):
        apply(files, fid, "missing_codes", {"items": [{"name": "day", "codes": ["2026-01-01"]}]})
    apply(files, fid, "variable", {"name": "day", "label": "Day of the visit", "values": {}, "missing": [], "missing_range": [None, None]})
    apply(files, fid, "variable", {"name": "x", "missing": ["old", 99]})        # what came with the file can stay
    apply(files, fid, "variable", {"name": "said", "type": "number", "missing_range": [90, None]})     # a number from now on


def test_more_codes_marked_as_missing_are_counted_afresh(files):
    """A variable with a code already set as missing had its counts kept from before the next one."""
    s = Study(files, pd.DataFrame({"x": [1.0, 2, 3, 98, 99]}), known={"x": {"missing": [99]}})
    apply(files, s.meta["id"], "missing_codes", {"items": [{"name": "x", "codes": [98]}]})
    stats = files.read_meta(s.meta["id"])["variables"][0]["stats"]
    assert stats["said"] == {"valid": 3, "distinct": 3, "min": 1.0, "max": 3.0} and stats["answers"] == 3


def test_a_name_that_ends_in_an_underscore_is_kept(files):
    meta = Study(files, pd.DataFrame({"q1_": [1.0], "q1": [2.0], "sample_": [1.0], "__": [1.0], "Why?": [1.0], "if_": [1.0]})).meta
    assert [v["name"] for v in meta["variables"]] == ["q1_", "q1", "sample_", "var", "Why", "if_"]


@pytest.mark.parametrize("old_first", [True, False])
def test_a_file_opened_when_such_names_were_trimmed_still_lines_up(files, old_first):
    old = Study(files, pd.DataFrame({"weight": [1.0, 2], "q": [1.0, 2]}), known={"weight": {"label": "weight_"}}).meta
    new = Study(files, pd.DataFrame({"weight_": [3.0, 4], "q": [2.0, 1]})).meta
    first, second = (old, new) if old_first else (new, old)
    apply(files, first["id"], "merge", {"how": "add_cases", "other": second["id"]})
    df = files.read_frame(files.read_meta(first["id"]))
    assert df.columns.tolist()[:2] == [first["variables"][0]["name"], "q"] and sorted(df.iloc[:, 0]) == [1, 2, 3, 4]


def test_a_name_is_not_taken_for_a_trimmed_one_when_a_file_has_both(files):
    old = Study(files, pd.DataFrame({"weight": [1.0, 2]}), known={"weight": {"label": "weight_"}}).meta
    both = Study(files, pd.DataFrame({"weight": [3.0], "weight_": [4.0]})).meta
    apply(files, old["id"], "merge", {"how": "add_cases", "other": both["id"]})
    df = files.read_frame(files.read_meta(old["id"]))
    assert df["weight"].tolist() == [1, 2, 3] and df["weight_"].dropna().tolist() == [4]


def test_syntax_finds_a_name_that_was_trimmed():
    from tally_engine import syntax
    from tally_engine.datasets import build_variables

    df = pd.DataFrame({"q1": [1.0, 2]})
    for label, found in (("q1_", "q1"), ("Something else", None)):
        assert syntax.Work({"variables": build_variables(df, {"q1": {"label": label}}), "weight": None, "filter": None, "split": [], "sets": []}, df).find("q1_") == found


def test_a_new_file_says_what_was_left_out_of_it(files):
    s = Study(files, pd.DataFrame({"region": [1.0, 1, None, 9, 2], "when": [1.0, 2, 1, None, 1], "x": [1.0, 2, 3, 4, 5], "id": [1.0, 1, 2, 3, 4], "n": [1.0, 1, 3, 1, 1]}), known={"region": {"missing": [9]}})
    fid = s.meta["id"]
    grouped = {"by": ["region"], "measures": [{"var": "x", "fn": "mean"}]}
    assert apply(files, fid, "aggregate", grouped)["say"] == "A new file with 2 rows was made. 2 cases with no value for region were left out."
    assert apply(files, fid, "restructure", {"to": "wide", "id": ["id"], "index": "when", "vars": ["x"]})["say"] == "A new file with 4 rows was made. 1 row with no value for when was left out."
    apply(files, fid, "weight", {"var": "n", "kind": "frequency"})
    assert "2 cases with no value for region were left out." in apply(files, fid, "aggregate", grouped)["say"], "each once, whatever its weight"
    apply(files, fid, "select", {"expr": "region = 2"})
    assert apply(files, fid, "aggregate", grouped)["say"].startswith("A new file with 1 row was made. Only")
