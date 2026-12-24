"""The market research plugin (examples/plugins/market-research), installed
and run as a person would, with a plain Python in place of the sealed room.

The choice models are held to clogit in R's survival package
(reference/make_market_reference.R), and TURF to going through every
combination one by one."""

import io
import json
import zipfile
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_engine import client, upload  # noqa: F401  (client is a fixture)
from test_plugins import in_the_room, install, the_room  # noqa: F401  (the_room is a fixture)

HERE = Path(__file__).resolve().parent
FOLDER = HERE.parents[1] / "examples" / "plugins" / "market-research"
REFERENCE = json.loads((HERE / "reference" / "market_reference.json").read_text())
MAXDIFF = {"shown": [f"q{q}_{i}" for q in range(1, 9) for i in range(1, 5)], "best": [f"q{q}_best" for q in range(1, 9)], "worst": [f"q{q}_worst" for q in range(1, 9)]}
CONJOINT = {"person": ["id"], "question": ["question"], "chosen": ["chosen"], "features": ["brand", "size"], "price": ["price"]}


def given(name: str) -> pd.DataFrame:
    return pd.read_csv(HERE / "data" / f"{name}.csv")


@pytest.fixture
def ask(client, tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(FOLDER.iterdir()):
            if f.is_file():
                z.write(f, f.name)
    install(client, buf.getvalue())

    def run(df, analysis, slots, options=None, changes=()):
        url = f"/files/{upload(client, df)['id']}"
        for change in changes:
            r = client.post(f"{url}/transform", json=change)
            assert r.status_code == 200, r.text
        ready = client.post(f"{url}/plugin/prepare", json={"procedure": f"plugin:market-research/{analysis}", "spec": {"slots": slots, "options": options or {}}})
        assert ready.status_code == 200, ready.text
        ready = ready.json()
        done = client.post(f"{url}/plugin/finish", json={"run": ready["run"], "answer": in_the_room(ready["room"], tmp_path)})
        return done.json()["result"] if done.status_code == 200 else done.json()["error"]

    return run


def tables(result) -> dict:
    return {b["title"]: b["rows"] for b in result["blocks"] if b["type"] == "table"}


def words(result) -> str:
    return " ".join(b["text"] for b in result["blocks"] if "text" in b)


# ---------------------------------------------------------------- TURF

def test_turf_finds_what_going_through_every_combination_finds(ask):
    rng = np.random.default_rng(3)
    pull = rng.normal(size=(150, 1))
    wants = rng.normal(size=(150, 8)) + pull * rng.normal(size=8) > rng.uniform(0, 1.6, 8)
    weight = rng.uniform(0.3, 2, 150).round(2)
    names = [f"flavour{i}" for i in range(8)]
    df = pd.DataFrame(wants.astype(int), columns=names).assign(w=weight)
    result = ask(df, "turf", {"items": names}, {"size": 4}, [{"op": "weight", "var": "w"}])
    told = tables(result)
    share = weight / weight.sum()
    for row in told["The best range of each size"]:
        every = [share[wants[:, c].any(axis=1)].sum() for c in map(list, combinations(range(8), row["n"]))]
        assert row["reach"] == pytest.approx(100 * max(every), abs=1e-9)
    every.sort(reverse=True)
    assert [r["reach"] for r in told["The best ranges of 4"]] == pytest.approx([100 * v for v in every[:10]], abs=1e-9)
    alone = {r["items"]: r["reach"] for r in told["Each item on its own"]}
    assert alone["flavour3"] == pytest.approx(100 * share[wants[:, 3]].sum(), abs=1e-9)


def test_turf_with_some_of_the_range_settled_and_answers_left_empty(ask):
    df = pd.DataFrame({"Vanilla": ["Yes", "Yes", "Yes", "No", "No", "Yes"], "Mint": ["Yes", "Yes", "No", "No", "Yes", None], "Lemon": ["No", "No", "No", "Yes", "No", "No"], "Cone": ["No"] * 5 + ["Yes"]})
    result = ask(df, "turf", {"items": ["Vanilla", "Mint", "Lemon"], "always": ["Cone"]}, {"size": 2})
    rows = tables(result)["The best range of each size"]
    assert [r["reach"] for r in rows] == pytest.approx([100 / 6, 400 / 6, 500 / 6])
    assert rows[2]["items"] == "Vanilla and Mint" and rows[2]["often"] == pytest.approx(8 / 6)
    assert "1 person has no answer for some of the items" in words(result)


def test_turf_reads_ticks_and_ratings_and_says_when_it_cannot(ask):
    df = pd.DataFrame({"tick": [1, None, 1, None, None], "rated": [5, 4, 2, 1, 3], "other": [2, 5, 3, 1, 1]})
    said = ask(df, "turf", {"items": ["rated", "other"]}, {"size": 1})
    assert "rated has answers other than yes and no" in said
    result = ask(df, "turf", {"items": ["rated", "other"]}, {"size": 1, "counts": "4, 5"})
    assert tables(result)["Each item on its own"][0] == {"items": "rated", "reach": pytest.approx(40)}
    result = ask(df, "turf", {"items": ["tick", "rated"]}, {"size": 1, "counts": "1"})
    assert tables(result)["Each item on its own"][0] == {"items": "tick", "reach": pytest.approx(40)}
    assert "so 3 cannot be chosen" in ask(df, "turf", {"items": ["rated", "other"]}, {"size": 3, "counts": "5"})


@pytest.mark.parametrize("new, said", [(50, "A and B, reach 90%, because more of the same people want them."), (2, "A and B, reach very nearly as many.")])
def test_turf_says_why_the_most_popular_are_not_the_best_range(ask, new, said):
    at = np.arange(1000)
    df = pd.DataFrame({"A": at < 900, "B": at < 100, "C": (at >= 900) & (at < 900 + new)}).astype(int)
    result = ask(df, "turf", {"items": ["A", "B", "C"]}, {"size": 2})
    assert "A and C reach" in words(result) and f"The 2 most popular on their own, {said}" in words(result)


def test_turf_says_when_it_did_not_go_through_them_all(ask):
    rng = np.random.default_rng(5)
    names = [f"i{j}" for j in range(50)]
    df = pd.DataFrame((rng.random((400, 50)) < 0.06).astype(int), columns=names)
    result = ask(df, "turf", {"items": names}, {"size": 10})
    assert "too many combinations to go through them all" in words(result)
    reach = [r["reach"] for r in tables(result)["The best range of each size"]]
    assert reach == sorted(reach) and reach[-1] > 45


# ---------------------------------------------------------------- MaxDiff

@pytest.mark.parametrize("weighted", [False, True])
def test_maxdiff_agrees_with_r(ask, weighted):
    result = ask(given("maxdiff"), "maxdiff", MAXDIFF, changes=[{"op": "weight", "var": "wt"}] if weighted else [])
    r = REFERENCE["maxdiff"]["weighted" if weighted else "plain"]
    rows = {row["item"]: row for row in tables(result)["What people prefer"]}
    utility = {row["item"]: row for row in tables(result)["The model’s utilities"]}
    for i in range(9):
        for key in ("share", "low", "high"):
            assert rows[str(i + 1)][key] == pytest.approx(r[key][i], abs=1e-6), (i, key)
        for key in ("u", "se"):
            assert utility[str(i + 1)][key] == pytest.approx(r[key][i], abs=1e-8), (i, key)
    assert sum(row["share"] for row in rows.values()) == pytest.approx(100)
    assert "1 question left out" in words(result)


def test_maxdiff_is_the_same_with_a_row_for_each_question_and_picks_as_places(ask):
    wide = given("maxdiff")
    rows = []
    for _, p in wide.iterrows():
        for q in range(1, 9):
            shown = [p[f"q{q}_{i}"] for i in range(1, 5)]
            place = lambda v: shown.index(v) + 1 if v == v else None  # noqa: E731
            rows.append([p["id"], *shown, place(p[f"q{q}_best"]), place(p[f"q{q}_worst"])])
    tall = pd.DataFrame(rows, columns=["id", "a", "b", "c", "d", "best", "worst"])
    slots = {"shown": ["a", "b", "c", "d"], "best": ["best"], "worst": ["worst"], "person": ["id"]}
    result = ask(tall, "maxdiff", slots, {"picks": "place"})
    share = {r["item"]: r for r in tables(result)["What people prefer"]}
    assert [share[str(i + 1)]["high"] for i in range(9)] == pytest.approx(REFERENCE["maxdiff"]["plain"]["high"], abs=1e-6)
    # Read the wrong way round, it says so and does not guess.
    assert "Check that the items shown are in the order of the questions" in ask(tall, "maxdiff", slots, {"picks": "item"})


def test_maxdiff_keeps_to_counts_when_an_item_always_wins(ask):
    df = pd.DataFrame({"a": ["Tea"] * 6, "b": ["Milk", "Water"] * 3, "c": ["Juice"] * 6, "best": ["Tea"] * 6, "worst": ["Milk", "Juice", "Juice", "Water", "Milk", "Juice"]})
    result = ask(df, "maxdiff", {"shown": ["a", "b", "c"], "best": ["best"], "worst": ["worst"]})
    assert "Shares of preference cannot be worked out" in words(result)
    assert tables(result)["How often each was picked"][0] == {"item": "Tea", "times": 6, "best": 100, "worst": 0, "score": 100}


# ---------------------------------------------------------------- conjoint

@pytest.mark.parametrize("weighted", [False, True])
def test_conjoint_agrees_with_r(ask, weighted):
    result = ask(given("conjoint").sample(frac=1, random_state=1), "conjoint", CONJOINT, changes=[{"op": "weight", "var": "wt"}] if weighted else [])
    r, told = REFERENCE["conjoint"]["weighted" if weighted else "plain"], tables(result)
    levels = told["What each level is worth"]
    assert [x["worth"] for x in levels] == pytest.approx(r["worth"], abs=1e-9)
    assert [(x["high"] - x["worth"]) / 1.959963984540054 for x in levels] == pytest.approx(r["se"], abs=1e-9)
    money = told["What each level is worth in price"]
    assert [x["money"] for x in money] == pytest.approx(r["money"], abs=1e-9)
    assert [(x["money_high"] - x["money"]) / 1.959963984540054 for x in money] == pytest.approx(r["money_se"], abs=1e-9)
    counts = {x["feature"]: x["share"] for x in told["How much each feature counts"]}
    assert [counts[k] for k in ("brand", "size", "price")] == pytest.approx(r["importance"], abs=1e-8)
    model = told["The model"][0]
    assert (model["slope"], model["slope_se"]) == pytest.approx((r["slope"], r["slope_se"]), abs=1e-9)
    if not weighted:                              # with weights, survival adds a constant to both
        assert model["loglik"] == pytest.approx(r["loglik"], abs=1e-7)
        assert model["r2"] == pytest.approx(1 - r["loglik"] / r["chance"], abs=1e-9)


def test_conjoint_says_what_is_wrong_with_a_file(ask):
    df = given("conjoint")
    assert "exactly one chosen" in ask(df, "conjoint", {**CONJOINT, "person": ["question"], "question": ["option"]})
    twice = df["chosen"].where((df["question"] > 3) | (df["option"] > 2), 1)
    assert "together they should name one question put to one person" in ask(df.assign(chosen=twice), "conjoint", CONJOINT)
    assert "Nobody chose an option with 2 as its size" in ask(df.assign(chosen=np.where(df["size"] == 2, 0, df["chosen"])), "conjoint", CONJOINT)
    assert "do not settle what each feature is worth" in ask(df.assign(twin=df["brand"] + 10), "conjoint", {**CONJOINT, "features": ["brand", "twin"]})
    assert "the same level in every option" in ask(df.assign(brand=df["brand"].where(df["brand"].isna(), 1)), "conjoint", CONJOINT)
    fewer = df[~df["brand"].isna()]
    result = ask(fewer, "conjoint", CONJOINT)
    assert "left out because nothing was chosen" in words(result) and all(x["feature"] != "None of these" for x in tables(result)["What each level is worth"])
