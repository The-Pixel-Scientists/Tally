# SPDX-License-Identifier: Apache-2.0
"""Changes to a file with a group for nearly every case: the same figures as
each group worked out alone, and in no more time than a person will wait."""

import time

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import survey, transforms

ALONE = {
    "mean": lambda x, w: survey.wmean(x, w),
    "median": lambda x, w: survey.wquantile(x, w, 0.5),
    "sum": lambda x, w: float(np.sum(w * x)),
    "sd": lambda x, w: float(np.sqrt(survey.wvar(x, w))) if len(x) > 1 else np.nan,
    "pct_gt0": lambda x, w: 100 * float(np.sum(w[x > 0]) / np.sum(w)),
    "min": lambda x, w: x.min(),
    "max": lambda x, w: x.max(),
    "n": lambda x, w: float(len(x)),
    "first": lambda x, w: x[0],
    "last": lambda x, w: x[-1],
}


def people(cases: int, groups: int, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    score = np.round(rng.normal(0, 3, cases), 1)
    score[rng.random(cases) < 0.2] = np.nan
    who = rng.integers(0, groups, cases).astype(float)
    who[:3] = np.nan
    return pd.DataFrame({"who": who, "score": score, "wt": rng.choice([0.5, 1.0, 1.7, 2.3], cases), "wave": rng.integers(1, 3, cases)})


@pytest.mark.parametrize("weight", [None, "wt"])
@pytest.mark.parametrize("by", [["who"], ["who", "wave"]])
def test_every_group_is_as_it_is_alone(files, weight, by):
    d = people(900, 200)
    s = Study(files, d, weight=weight)
    made = transforms.apply(files, s.meta["id"], "aggregate", {"by": by, "measures": [{"var": "score", "fn": fn} for fn in ALONE]})
    out = files.read_frame(files.read_meta(made["new_file"]["id"]))
    known = d.dropna(subset=by)
    assert len(out) == known.groupby(by).ngroups
    for row in out.to_dict("records"):
        part = known[np.logical_and.reduce([known[b] == row[b] for b in by])].dropna(subset=["score"])
        x, w = part["score"].to_numpy(), part["wt"].to_numpy() if weight else np.ones(len(part))
        for fn, alone in ALONE.items():
            told = row[f"score_{fn}"]
            if not len(x) and fn != "n":
                assert np.isnan(told), fn
            else:
                assert told == pytest.approx(alone(x, w), rel=1e-12, abs=1e-12, nan_ok=True), (fn, row)


def test_the_first_and_last_words_of_each_group(files):
    d = pd.DataFrame({"who": [1, 1, 1, 2, 2, 3], "said": [None, "b", "a", "c", None, None]})
    s = Study(files, d)
    made = transforms.apply(files, s.meta["id"], "aggregate", {"by": ["who"], "measures": [{"var": "said", "fn": "first"}, {"var": "said", "fn": "last"}, {"var": "said", "fn": "n"}]})
    out = files.read_frame(files.read_meta(made["new_file"]["id"]))
    assert out["said_first"].fillna("").tolist() == ["b", "c", ""]
    assert out["said_last"].fillna("").tolist() == ["a", "c", ""]
    assert out["said_n"].tolist() == [2, 1, 0]


@pytest.mark.parametrize("weight", [None, "wt"])
def test_a_group_for_nearly_every_case_does_not_take_long(files, weight):
    s = Study(files, people(100_000, 80_000), weight=weight)
    began = time.perf_counter()
    transforms.apply(files, s.meta["id"], "aggregate", {"by": ["who"], "measures": [{"var": "score", "fn": fn} for fn in ALONE]})
    # Half a second here; a minute when each group was worked out by itself.
    assert time.perf_counter() - began < 20             # a slow Windows machine has taken 10.4


@pytest.mark.parametrize("ties", ["average", "min", "max", "dense"])
@pytest.mark.parametrize("order", ["asc", "desc"])
@pytest.mark.parametrize("counted", [False, True])
def test_ranks_in_each_group_are_as_they_are_alone(files, ties, order, counted):
    d = people(400, 60).assign(times=np.arange(400) % 3 + 1)
    s = Study(files, d)
    fid = s.meta["id"]
    if counted:
        transforms.apply(files, fid, "weight", {"var": "times", "kind": "frequency"})
    transforms.apply(files, fid, "rank", {"var": "score", "into": "place", "by": ["who"], "order": order, "ties": ties})
    out = files.read_frame(files.read_meta(fid))
    assert out["place"].isna().tolist() == d["score"].isna().tolist()
    for _, part in out.groupby("who", dropna=False):
        part = part.dropna(subset=["score"])
        # A case that counts three times is three cases side by side, and dense ranks take no notice of how many.
        every = part.loc[part.index.repeat(part["times"] if counted else 1)]
        alone = every["score"].rank(method=ties, ascending=order == "asc")
        assert part["place"].tolist() == pytest.approx(alone.groupby(level=0).first().loc[part.index].tolist())


def test_ranks_and_tidied_text_do_not_take_long(files):
    d = people(100_000, 80_000)
    d["said"] = ["  Shop %d" % (i // 2) if i % 2 else "shop %d" % (i // 2) for i in range(len(d))]
    s = Study(files, d)
    fid = s.meta["id"]
    began = time.perf_counter()
    transforms.apply(files, fid, "rank", {"var": "score", "into": "place", "by": ["who"]})
    transforms.apply(files, fid, "tidy_text", {"vars": ["said"]})
    # A second here; half a minute when each group was worked out by itself.
    assert time.perf_counter() - began < 20             # a slow Windows machine has taken 10.4
    out = files.read_frame(files.read_meta(fid))
    assert out["said"].nunique() == 50_000


def test_the_commonest_spelling_wins_and_then_the_alphabet(files):
    s = Study(files, pd.DataFrame({"said": ["leeds", "Leeds", "Leeds ", "YORK", "york", None, " Hull"]}))
    transforms.apply(files, s.meta["id"], "tidy_text", {"vars": ["said"]})
    assert files.read_frame(files.read_meta(s.meta["id"]))["said"].fillna("").tolist() == ["Leeds", "Leeds", "Leeds", "YORK", "YORK", "", "Hull"]
