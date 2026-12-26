"""Models of ratios with a predictor in large units: one pound more of
turnover does nothing anybody could see, a million more does."""
import numpy as np
import pandas as pd
import pytest
from conftest import Study

RNG = np.random.default_rng(4)
N = 600
MONEY = np.round(RNG.normal(18e6, 2.6e6, N))
LEAN = (MONEY - 18e6) / 2.6e6
FRAME = pd.DataFrame({
    "money": MONEY, "age": np.round(RNG.normal(45, 15, N)), "rare": (RNG.random(N) < 0.008).astype(float),
    "yes": (LEAN + RNG.logistic(size=N) > 0).astype(float), "visits": RNG.poisson(np.exp(1 + 0.3 * LEAN)).astype(float),
    "often": np.clip(np.round(LEAN + RNG.normal(2, 1, N)), 1, 3), "travel": RNG.integers(1, 4, N).astype(float),
    "weeks": np.round(np.exp(3 - 0.5 * LEAN) * RNG.exponential(1, N) + 0.1, 1), "left": 1.0, "site": np.arange(N) % 30 + 1.0})
MODELS = [("regression_logistic", {"dependent": ["yes"]}, {}), ("glm", {"dependent": ["visits"]}, {"family": "poisson"}), ("regression_ordinal", {"dependent": ["often"]}, {}),
          ("cox", {"time": ["weeks"], "event": ["left"]}, {}), ("regression_multinomial", {"dependent": ["travel"]}, {})]


@pytest.fixture
def study(files):
    return Study(files, FRAME.copy(), yes="nominal", travel="nominal", often="ordinal", left="nominal", site="nominal", money="scale", age="scale", rare="scale", visits="scale", weeks="scale")


def drawn(st):
    return next(c for b in st.result["blocks"] if (c := b.get("chart") or b).get("kind") == "forest")


@pytest.mark.parametrize("model, slots, options", MODELS)
def test_a_ratio_is_told_for_a_step_anybody_could_speak_of(study, model, slots, options):
    said = study.run(model, options, **slots, covariates=["money", "age"])
    rows = {r["label"]: r for r in drawn(said)["rows"]}
    money = [r for name, r in rows.items() if "money, each 1,000,000 more" in name]
    assert money and any(name == "age" or name.startswith("age:") for name in rows)
    if model != "regression_multinomial":
        assert abs(money[0]["est"] - 1) > 0.05
        assert "for each 1,000,000 more, " in " ".join(said.sentences()) or "for each 1,000,000 more, ratio" in " ".join(said.sentences())
        assert any("money, each 1,000,000 more: " in str(b) for b in said.result["blocks"])


def test_the_table_still_has_the_ratio_for_one_more(study):
    said = study.run("regression_logistic", dependent=["yes"], covariates=["money"])
    row = next(r for t in said.tables() if "Coefficients" in t["title"] for r in t["rows"] if r["term"] == "money")
    assert row["exp"] == pytest.approx(np.exp(row["b"])) and abs(row["exp"] - 1) < 1e-5
    assert drawn(said)["rows"][0]["est"] == pytest.approx(np.exp(row["b"] * 1e6), rel=1e-9)


def test_a_rare_yes_or_no_goes_by_one(study):
    said = study.run("regression_logistic", dependent=["yes"], covariates=["rare", "age"])
    assert {r["label"] for r in drawn(said)["rows"]} == {"rare", "age"}
    assert not any("One more unit is very little" in str(b) for b in said.result["blocks"])
