"""The DuckDB add-on (issue #137): every step it takes over gives what
pandas gives, figure for figure, and a big file without the add-on is
still done in pandas, with an offer of the add-on."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import same_figures

from tally_engine import duck, transforms
from tally_engine.datasets import Files
from tally_engine.storage import LocalStore

SUMMARIES = list(transforms.AGG)


@pytest.fixture()
def files(tmp_path):
    return Files(LocalStore(tmp_path))


def survey(files, n=5000):
    """Groups of every size (one of a single case, one whose measure is all
    missing), missing values, a text grouping, text to take first and last
    of, and marked missing codes, a range among them."""
    rng = np.random.default_rng(7)
    region = rng.integers(1, 6, n).astype(float)
    region[rng.choice(n, 40, replace=False)] = np.nan
    region[0] = 9.0                                     # a code marked missing
    place = rng.choice(["North", "South", "East", "West", "Élan"], n).astype(object)
    place[rng.choice(n, 25, replace=False)] = None
    place[1] = "Only one"
    score = rng.normal(50, 12, n)
    score[rng.choice(n, 300, replace=False)] = np.nan
    score[rng.choice(n, 20, replace=False)] = -99.0       # marked missing
    score[rng.choice(n, 20, replace=False)] = 999.5        # in the missing range
    score[place == "Only one"] = 41.25
    change = rng.normal(0, 3, n).round(2)
    empty = np.full(n, np.nan)
    empty[region != 2] = rng.normal(size=int((region != 2).sum()))   # all missing in group 2
    word = rng.choice(["yes", "no", "maybe"], n).astype(object)
    word[rng.choice(n, 400, replace=False)] = None
    df = pd.DataFrame({"region": region, "place": place, "score": score, "change": change, "empty": empty, "word": word})
    meta = files.create("Survey", df, None, {"kind": "made"})
    for v in meta["variables"]:
        if v["name"] == "region":
            v["missing"] = [9]
        if v["name"] == "score":
            v["missing"], v["missing_range"] = [-99], [900, None]
    files.write_meta(meta)
    return meta


def made(files, meta, how, o, monkeypatch):
    monkeypatch.setenv("TALLY_DUCKDB", how)
    done = transforms.apply(files, meta["id"], "aggregate", o)
    new = files.read_meta(done["new_file"]["id"])
    return done, new, files.read_frame(new)


def as_rows(df):
    return [[None if (isinstance(v, float) and np.isnan(v)) else v for v in row] for row in df.itertuples(index=False, name=None)]


@pytest.mark.parametrize("by", [["region"], ["place"], ["region", "place"], ["place", "region", "place"]])
def test_aggregate_in_duckdb_gives_the_figures_pandas_gives(files, monkeypatch, by):
    pytest.importorskip("duckdb")
    meta = survey(files)
    measures = [{"var": v, "fn": fn} for v in ("score", "change", "empty") for fn in SUMMARIES] + [
        {"var": "word", "fn": "first"}, {"var": "word", "fn": "last"}, {"var": "word", "fn": "n"}, {"var": "score", "fn": "mean"}]
    o = {"by": by, "measures": measures}
    calls = []
    real = Files.read_frame
    monkeypatch.setattr(Files, "read_frame", lambda self, m, columns=None: (calls.append(m["id"]), real(self, m, columns))[1])
    p_done, p_meta, p_df = made(files, meta, "never", o, monkeypatch)
    assert meta["id"] in calls, "pandas reads the file"
    calls.clear()
    d_done, d_meta, d_df = made(files, meta, "always", o, monkeypatch)
    assert meta["id"] not in calls, "DuckDB reads the file itself, a column at a time"
    assert "suggest" not in d_done and "suggest" not in p_done
    assert list(d_df.columns) == list(p_df.columns) and list(d_df.columns)[-1] == "score_mean_2"
    assert d_done["say"] == p_done["say"]
    assert [(v["name"], v["type"], v.get("label")) for v in d_meta["variables"]] == [(v["name"], v["type"], v.get("label")) for v in p_meta["variables"]]
    assert same_figures(as_rows(d_df), as_rows(p_df)) is None, same_figures(as_rows(d_df), as_rows(p_df))
    assert len(p_df) >= 5


def test_aggregate_by_a_count_it_made_itself_is_the_same_both_ways(files, monkeypatch):
    pytest.importorskip("duckdb")
    once = made(files, survey(files), "never", {"by": ["region", "place"], "measures": []}, monkeypatch)[1]
    o = {"by": ["N_cases"], "measures": [{"var": "N_cases", "fn": "mean"}, {"var": "region", "fn": "n"}]}
    _, p_meta, p_df = made(files, once, "never", o, monkeypatch)
    _, d_meta, d_df = made(files, once, "always", o, monkeypatch)
    assert list(d_df.columns) == list(p_df.columns) == ["N_cases", "N_cases_2", "N_cases_mean", "region_n"]
    assert same_figures(as_rows(d_df), as_rows(p_df)) is None


def test_steps_duckdb_cannot_match_stay_in_pandas(files, monkeypatch):
    meta = survey(files)
    monkeypatch.setenv("TALLY_DUCKDB", "always")
    plain = {"by": ["region"], "measures": [{"var": "score", "fn": "mean"}]}
    assert duck.choose("aggregate", meta, plain) in ("duckdb", "suggest")
    assert duck.choose("restructure", meta, plain) == "pandas"
    assert duck.choose("aggregate", {**meta, "filter": {"expr": "score > 1"}}, plain) == "pandas"
    assert duck.choose("aggregate", {**meta, "weight": "change"}, plain) == "pandas"
    assert duck.choose("aggregate", meta, {"by": ["region"], "measures": [{"var": "score", "fn": "mode"}]}) == "pandas"
    monkeypatch.setenv("TALLY_DUCKDB", "never")
    assert duck.choose("aggregate", meta, plain) == "pandas"


def test_a_big_file_without_the_add_on_is_done_in_pandas_and_offers_it(files, monkeypatch):
    meta = survey(files, n=1000)
    monkeypatch.setattr(duck, "installed", lambda: False)
    monkeypatch.setattr(duck.memory, "whole_cells", lambda free=None: 100)
    monkeypatch.delenv("TALLY_DUCKDB", raising=False)
    done = transforms.apply(files, meta["id"], "aggregate", {"by": ["region"], "measures": [{"var": "score", "fn": "mean"}]})
    assert done["suggest"] == "duckdb" and done["new_file"]["id"]
    monkeypatch.setattr(duck.memory, "whole_cells", lambda free=None: 10**9)
    small = transforms.apply(files, meta["id"], "aggregate", {"by": ["region"], "measures": [{"var": "score", "fn": "mean"}]})
    assert "suggest" not in small


def two_files(files):
    """A file of people and a file of their visits: keys that repeat in the
    visits only (one to many), keys that are missing in both, keys that
    match nothing, and text and numbers among the variables added."""
    rng = np.random.default_rng(11)
    n = 900
    person = np.arange(n, dtype=float)
    person[5] = np.nan                  # one case with no key: it matches nothing, not the visits with none
    area = rng.choice(["A", "B", "C"], n).astype(object)
    area[[3, 9]] = None
    people = pd.DataFrame({"person": person, "area": area, "age": rng.integers(18, 90, n).astype(float)})
    m = 1500
    vperson = rng.integers(-20, n + 50, m).astype(float)
    vperson[[0, 1]] = np.nan
    varea = rng.choice(["A", "B", "C", "D"], m).astype(object)
    varea[[2]] = None
    visits = pd.DataFrame({"person": vperson, "area": varea, "cost": rng.normal(80, 20, m).round(2), "ward": rng.choice(["East", "West", ""], m)})
    return files.create("People", people, None, {"kind": "made"}), files.create("Visits", visits, None, {"kind": "made"})


def merged(files, meta, other, how, o, monkeypatch):
    monkeypatch.setenv("TALLY_DUCKDB", how)
    copy = files.duplicate(meta["id"])
    done = transforms.apply(files, copy["id"], "merge", {"other": other["id"], **o})
    after = files.read_meta(copy["id"])
    return done, after, files.read_frame(after)


@pytest.mark.parametrize("o", [
    {"how": "add_variables", "keys": ["person"]},
    {"how": "add_variables", "keys": ["person", "area"]},
    {"how": "add_variables", "keys": ["area"], "swap": True},
    {"how": "add_cases"},
])
def test_merge_in_duckdb_gives_the_file_pandas_gives(files, monkeypatch, o):
    pytest.importorskip("duckdb")
    people, visits = two_files(files)
    if o.pop("swap", False):          # many visits each matched to one area's people: both repeat, so refused
        with pytest.raises(transforms.Problem, match="Both files have more than one case"):
            merged(files, visits, people, "always", o, monkeypatch)
        with pytest.raises(transforms.Problem, match="Both files have more than one case"):
            merged(files, visits, people, "never", o, monkeypatch)
        return
    calls = []
    real = Files.read_frame
    monkeypatch.setattr(Files, "read_frame", lambda self, m, columns=None: (calls.append((m["id"], columns)), real(self, m, columns))[1])
    p_done, p_meta, p_df = merged(files, people, visits, "never", o, monkeypatch)
    assert visits["id"] in [i for i, _ in calls]
    calls.clear()
    d_done, d_meta, d_df = merged(files, people, visits, "always", o, monkeypatch)
    words = {v["name"] for v in people["variables"] if v["type"] == "text"}
    assert all(columns and set(columns) <= words for i, columns in calls if i in (people["id"], visits["id"])), "DuckDB reads both files itself: only a column of words is looked at first, for its spellings (#386)"
    assert d_done["say"] == p_done["say"]
    assert d_meta["variables"] == p_meta["variables"] and d_meta["rows"] == p_meta["rows"] == len(p_df)
    assert [s["say"] for s in d_meta["steps"]] == [s["say"] for s in p_meta["steps"]] and len(d_meta["steps"]) == 1
    pd.testing.assert_frame_equal(d_df, p_df)
    assert len(p_df) > 900


def test_merge_refuses_alike_in_both_ways(files, monkeypatch):
    pytest.importorskip("duckdb")
    people, _ = two_files(files)
    texts = files.create("Codes", pd.DataFrame({"person": ["a", "b"], "extra": [1.0, 2.0]}), None, {"kind": "made"})
    same = files.create("Same", pd.DataFrame({"person": [1.0, 2.0]}), None, {"kind": "made"})
    for how in ("never", "always"):
        with pytest.raises(transforms.Problem, match="person is number in one file and text in the other"):
            merged(files, people, texts, how, {"how": "add_variables", "keys": ["person"]}, monkeypatch)
        with pytest.raises(transforms.Problem, match="no variables this one lacks"):
            merged(files, people, same, how, {"how": "add_variables", "keys": ["person"]}, monkeypatch)
