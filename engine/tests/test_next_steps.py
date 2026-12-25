"""What an answer calls for next, offered as a button under it (Result.then)."""

import numpy as np
import pandas as pd
import pytest
from test_bygroup import ran
from test_engine import client  # noqa: F401  (a fixture)

from tally_engine import transforms
from tally_engine.procedures import run


def scale_of(seed: int = 3, turned: bool = False, weak: bool = False) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    base = r.normal(size=300)
    d = pd.DataFrame({f"q{i}": np.clip(np.round(3 + base + r.normal(size=300) * 0.8), 1, 5) for i in range(1, 6)})
    if turned:
        d["q2"] = 6 - d["q2"]
    if weak:
        d["q5"] = r.integers(1, 6, 300).astype(float)
    return d


def offered(out) -> dict[str, dict]:
    return {s["label"]: {k: v for k, v in s.items() if k != "label"} for s in out.result.get("next") or []}


ITEMS = [f"q{i}" for i in range(1, 6)]


def test_a_scale_that_holds_together_offers_the_score(study):
    assert offered(study(scale_of()).run("reliability", items=ITEMS)) == {"Make the score": {"change": "scale", "values": {"vars": ITEMS, "reverse": []}}}


def test_a_question_the_other_way_round_is_reversed_and_looked_at_again(study):
    s = study(scale_of(turned=True))
    out = s.run("reliability", items=ITEMS)
    assert offered(out) == {"Reverse it and look again": {"options": {"reverse": "q2"}}}
    again = s.run("reliability", {"reverse": "q2"}, items=ITEMS)
    assert offered(again)["Make the score"]["values"] == {"vars": ITEMS, "reverse": ["q2"]}
    # reversed by mistake: the same button takes it back
    wrong = study(scale_of()).run("reliability", {"reverse": "q3"}, items=ITEMS)
    assert offered(wrong) == {"Reverse it and look again": {"options": {"reverse": ""}}}


def test_a_question_that_does_not_belong_can_be_left_out(study):
    got = offered(study(scale_of(weak=True)).run("reliability", items=ITEMS))
    assert got["Leave out q5 and look again"] == {"slots": {"items": ITEMS[:4]}, "options": {"reverse": ""}}


@pytest.mark.parametrize("proc, slot", [("kmeans", "vars"), ("hierarchical", "vars"), ("factor", "vars")])
def test_what_an_analysis_can_save_is_offered_once(study, proc, slot):
    s = study(scale_of())
    (step,) = s.run(proc, **{slot: ITEMS}).result["next"]
    assert step["options"] == {"save": True} and step["label"].startswith("Save ")
    assert "next" not in s.run(proc, {"save": True}, **{slot: ITEMS}).result


def test_careless_answers_are_saved_and_then_left_out(study):
    d = scale_of()
    d.loc[:9] = 5.0
    s = study(d)
    assert offered(s.run("careless", vars=ITEMS)) == {"Save the signs, to leave these people out": {"options": {"save": True}}}
    saving = lambda: run("careless", {"slots": {"vars": ITEMS}, "options": {"save": True}}, s.files, s.files.read_meta(s.meta["id"]), keep=True)
    saving()
    again = saving()                    # its variable has a name of its own the second time
    name = again["saved"][0]
    assert name != "Careless"
    assert again["next"] == [{"label": "Leave out everyone who showed a sign", "apply": {"op": "select", "mode": "filter", "expr": f"{name} = 0"}}]
    change = again["next"][0]["apply"]
    transforms.apply(s.files, s.meta["id"], change["op"], change)
    assert s.files.read_meta(s.meta["id"])["filter"] == {"expr": f"{name} = 0"}


@pytest.fixture
def url(client):
    made = client.post("/files/paste", json={"text": scale_of(turned=True).to_csv(index=False, sep="\t")})
    assert made.status_code == 200, made.text
    return f"/files/{made.json()['file']['id']}"


def test_a_step_is_taken_in_the_result_s_place_and_can_be_undone(client, url):
    first = ran(client, url, "reliability", items=ITEMS)
    got = client.post(f"{url}/output/again", json={"ids": [first["id"]], "step": 0}).json()
    (now,) = got["results"]
    assert (now["id"], now["spec"]["options"]["reverse"], got["ran"]) == (first["id"], "q2", 1) and "file" not in got
    assert [s["label"] for s in now["next"]] == ["Make the score"]
    for step in (0, 5):                 # a change to the data is no run, and there is no sixth
        got = client.post(f"{url}/output/again", json={"ids": [first["id"]], "step": step}).json()
        assert got["ran"] == 0 and got["skipped"][0]["reason"] == "That is no longer offered under this result."
    (back,) = client.post(f"{url}/output/again", json={"undo": True}).json()["results"]
    assert back["spec"]["options"]["reverse"] == ""


def test_a_step_that_saves_gives_the_page_the_file_with_the_new_variable(client, url):
    first = ran(client, url, "kmeans", vars=ITEMS)
    got = client.post(f"{url}/output/again", json={"ids": [first["id"]], "step": 0}).json()
    assert got["file"]["variables"][-1]["name"] == "Cluster"
    assert "next" not in got["results"][0]
    assert client.get(f"{url}/output/changed").json()["changed"] == {}
    client.post(f"{url}/output/again", json={"ids": [first["id"]]})            # run again as it is: nothing more is saved
    assert [v["name"] for v in client.get(url).json()["file"]["variables"]].count("Cluster") == 1
