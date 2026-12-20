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


@pytest.mark.parametrize("by", [["region"], ["place"], ["region", "place"]])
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
