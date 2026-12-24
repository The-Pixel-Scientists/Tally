"""Weights for people who did not answer (procedures/replies.py). The figures
are held to R in test_rsketch.py; these are the parts R does not say."""

import numpy as np
import pandas as pd
import pytest

from conftest import data
from test_compare import KNOWN

from tally_engine.datasets import Problem
from tally_engine.procedures.replies import grouped


@pytest.fixture()
def sample():
    """2,000 people asked, of whom the young and the north answer less."""
    rng = np.random.default_rng(12)
    n = 2000
    d = pd.DataFrame({"region": rng.integers(1, 5, n), "age": rng.integers(18, 90, n), "base": rng.uniform(0.5, 2, n).round(3)})
    chance = 1 / (1 + np.exp(-(-1.4 + 0.03 * (d["age"] - 50) + np.array([-0.8, 0, 0.3, 0.5])[d["region"] - 1])))
    d["came"] = (rng.random(n) < chance).astype(int)
    d["trust"] = np.where(d["came"] == 1, (d["age"] / 10 + rng.normal(0, 1, n)).round(2), np.nan)
    return d


def test_those_who_answered_come_to_look_like_everybody(study, sample):
    s = study(sample)
    out = s.run("nonresponse", {}, answered=["came"], factors=["region"], covariates=["age"])
    rows = out.table("Who answered")["rows"]
    here = sample["region"] == 1
    assert rows[0]["n"] == here.sum() and rows[0]["rate"] == pytest.approx(100 * sample.loc[here, "came"].mean())
    assert abs(rows[0]["some"] - rows[0]["all"]) > 5 and all(abs(r["after"] - r["all"]) < 2.5 for r in rows)
    age = out.table("Averages")["rows"][0]
    assert abs(age["some"] - age["all"]) > 3 and abs(age["after"] - age["all"]) < 1
    groups = out.table("The groups")["rows"]
    assert [g["group"] for g in groups] == ["Lowest", "2", "3", "4", "Highest"] and sum(g["n"] for g in groups) == 2000
    assert all(g["up"] == pytest.approx(g["n"] / g["r"]) for g in groups) and groups[0]["up"] > groups[-1]["up"]
    assert "The average of age was furthest off" in out.sentences()[0] and "no weight can show it" in " ".join(out.notices())
    said = next(x for x in out.table("The weights")["footnotes"] if x.startswith("R-indicator"))
    assert 0.4 < float(said.split()[1].rstrip(".")) < 0.9


def test_an_average_can_be_what_was_furthest_off(study, sample):
    noise = np.random.default_rng(3).integers(1, 4, 2000)
    s = study(sample.assign(noise=noise, dull=np.random.default_rng(4).normal(size=2000)))
    both = s.run("nonresponse", {}, answered=["came"], factors=["noise"], covariates=["age", "dull"])
    age = next(r for r in both.table("Averages")["rows"] if r["variable"] == "age")
    assert set(age) == {"variable", "all", "some", "after"}
    assert f"The average of age was furthest off: {age['all']:.2f} for everybody but {age['some']:.2f} for those who answered. Weighted, it is {age['after']:.2f}, and every category is within" in both.sentences()[0]
    x = np.linspace(-3, 3, 2000)
    steep = pd.DataFrame({"came": (np.random.default_rng(5).random(2000) < 1 / (1 + np.exp(-1.5 * x))).astype(int), "age": x})
    alone = study(steep).run("nonresponse", {"groups": 2}, answered=["came"], covariates=["age"])
    assert "The average of age was furthest off" in alone.sentences()[0] and "every category" not in alone.sentences()[0]
    assert "the average of age more than a tenth of a standard deviation off" in " ".join(alone.notices())
    even = pd.DataFrame({"came": [0, 1] * 500, "x": np.repeat(np.arange(500), 2)})
    assert "already very like everybody" in study(even).run("nonresponse", {}, answered=["came"], covariates=["x"]).sentences()[0]


def test_one_thing_known_is_matched_exactly(study, sample):
    """With one set of groups, each person's own chance is their group's rate."""
    out = study(sample).run("nonresponse", {"method": "each"}, answered=["came"], factors=["region"], start=["base"])
    for r in out.table("Who answered")["rows"]:
        assert r["after"] == pytest.approx(r["all"], abs=1e-6)
    assert "“1” (region) was furthest off" in out.sentences()[0]
    assert "Weighted, they match everybody on region." in out.sentences()[0]
    assert "weighted)" in out.sentences()[0]


def test_the_weight_is_kept_for_those_who_answered_and_used(study, sample):
    s = study(sample)
    s.run_keeping("nonresponse", {"name": "for_silence"}, answered=["came"], factors=["region"], covariates=["age"])
    meta = s.files.read_meta(s.meta["id"])
    got = s.files.read_frame(meta)["for_silence"]
    assert got.notna().equals(sample["came"] == 1) and got.mean() == pytest.approx(1)
    assert meta["weight"] == "for_silence"
    true = (sample["age"] / 10).mean()
    plain, weighted = sample["trust"].mean(), s.run("descriptives", vars=["trust"]).table("")["rows"][0]["mean"]
    assert abs(weighted - true) < 0.35 * abs(plain - true), "nearer to what everybody would have said"


def test_groups_are_of_one_size_and_small_ones_are_joined():
    p = np.linspace(0.1, 0.9, 100)
    yes = np.zeros(100, dtype=bool)
    yes[::3] = True
    of, joined = grouped(p, yes, np.ones(100), 5)
    assert np.bincount(of).tolist() == [20] * 5 and not joined
    yes[:20] = False                                            # nobody in the lowest group answered
    of, joined = grouped(p, yes, np.ones(100), 5)
    assert np.bincount(of).tolist() == [40, 20, 20, 20] and joined
    of, joined = grouped(np.repeat([0.2, 0.6], 50), yes, np.ones(100), 5)
    assert np.bincount(of).tolist() == [50, 50] and not joined, "equal chances stay together"


def test_what_it_says_when_it_cannot(study, sample):
    s = study(sample)
    run = lambda options=None, **slots: s.run("nonresponse", options or {}, **{"answered": ["came"], "factors": ["region"], **slots})  # noqa: E731
    with pytest.raises(Problem, match="at least one thing known"):
        run(factors=[])
    with pytest.raises(Problem, match="must be different"):
        run(factors=["came"])
    with pytest.raises(Problem, match="exactly two"):
        run(answered=["region"], factors=[], covariates=["age"])
    with pytest.raises(Problem, match="Only 3 people answered"):
        study(sample.assign(came=(np.arange(2000) < 3).astype(int))).run("nonresponse", answered=["came"], factors=["region"])
    d = sample.assign(region=sample["region"].where(sample.index > 9))
    said = " ".join(study(d).run("nonresponse", answered=["came"], factors=["region"]).notices())
    assert "10 people were left out (10 with nothing in one of these variables)" in said
    other = study(data("study"), known=KNOWN, weight="wt").run("nonresponse", {"event": "0"}, answered=["satisfied"], factors=["gender"])
    assert "played no part here" in " ".join(other.notices())
