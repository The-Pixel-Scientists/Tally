"""Marks from several judges: which entry did best, and not how each judge marked."""

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms


def bakes(n=24):
    rng = np.random.default_rng(5)
    good = rng.normal(7, 1.2, n)
    return pd.DataFrame({"Entry": [f"Bake {i + 1}" for i in range(n)], "Class": ["Cake", "Bread"] * (n // 2)} | {f"Judge_{j}": np.clip(np.round(good + rng.normal(0, 0.8, n)), 1, 10) for j in (1, 2, 3)})


JUDGES = ["Judge_1", "Judge_2", "Judge_3"]
NAMED = {j: {"label": j.replace("_", " ")} for j in JUDGES}


def told(s, goal="describe", vars=JUDGES, **more):
    return next((c for c in chooser.cautions(s.files, s.meta, goal, {"vars": vars, **more}) if c["kind"] == "who_came_top"), None)


def test_the_average_for_each_entry_highest_first(study):
    from tally_engine.procedures import run

    s = study(bakes(), known=NAMED)
    c = told(s)
    assert c["text"].startswith("Judge 1, Judge 2 and Judge 3 are marks for the same things") and c["fix_label"] == "Work out the average for each entry"
    assert told(s, "relate")["goal"] == "describe"
    meta = transforms.apply(s.files, s.meta["id"], c["fix"]["op"], {k: v for k, v in c["fix"].items() if k != "op"})["meta"]
    assert chooser.cautions(s.files, meta, "describe", c["fills"]) == [], "each entry by itself is what was asked for"
    first = chooser.suggest_tried(s.files, meta, "describe", c["fills"])[0]
    assert first["procedure"] == "means" and first["options"]["order"] == "mean"
    table = next(b for b in run("means", {"slots": first["slots"], "options": first["options"]}, s.files, meta)["blocks"] if b["type"] == "table")
    marks = bakes()[JUDGES].mean(axis=1)
    got = [r["mean"] for r in table["rows"] if r["n"] == 1]
    assert got == sorted(got, reverse=True) and abs(got[0] - marks.max()) < 1e-9


def test_where_nobody_asks_who_came_top(study):
    d = bakes()
    assert not told(study(d.assign(Total=d[JUDGES].sum(axis=1)), known=NAMED)), "there is a total already"
    assert not told(study(d.drop(columns="Entry"), known=NAMED)), "nothing says which entry is which"
    assert not told(study(d.rename(columns={j: j.replace("Judge", "Rep") for j in JUDGES})), vars=[j.replace("Judge", "Rep") for j in JUDGES]), "readings, and no competition"
    assert not told(study(d, known=NAMED), vars=JUDGES[:1])


def test_weeks_stay_in_their_order(study):
    s = study(pd.DataFrame({"Week": [f"Week {i + 1}" for i in range(12)], "Temperature": np.arange(12) % 5 * 10.0 + 100}))
    assert next(x for x in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Temperature"], "by": ["Week"]}) if x["procedure"] == "means")["options"]["order"] == "coded"


def test_fines_add_up(study):
    s = study(pd.DataFrame({"Fine": [0.0, 1.5, 0.45, 3.0] * 6, "Fine_rate": [0.1, 0.2, 0.3, 0.4] * 6}), known={"Fine": {"label": "Fine (£)"}})
    assert chooser.all_that_add_up({v["name"]: v for v in s.meta["variables"]}, ["Fine", "Fine_rate"]) == ["Fine"]


def test_a_league_table_in_words():
    from tally_engine.procedures.compare import _who_led

    say = lambda r: f"{r['mean']:.1f}"  # noqa: E731
    rows = lambda *means: [{"g0": x, "n": 1, "mean": m} for x, m in zip("ABCDEFGH", means)]  # noqa: E731
    assert _who_led(rows(7, 9, 8, 8, 5, 6), "Mark", say) == "Mark is highest for “B” (9.0), then “C” and “D” (8.0), then “A” (7.0), and lowest for “E” (5.0)."
    assert _who_led(rows(9, 8, 8, 8, 8, 7, 6, 5), "Mark", say) == "Mark is highest for “A” (9.0), and lowest for “H” (5.0)."
    assert _who_led(rows(9, 9, 9, 9, 8, 7, 6), "Mark", say) == "" == _who_led(rows(3, 2, 1), "Mark", say)


@pytest.mark.parametrize("goals, says", [
    ([12, 12, 5, 4, 0, 0, 0, 0], "The most is from “A” and “B” (12 each), and 4 are level on the least, 0 each."),
    ([12, 7, 5, 4, 2, 0, 0, 0], "The most is from “A” (12, 40%) and the least from “F”, “G” and “H” (0 each)."),
    ([9, 9, 9, 9, 5, 4, 3, 1], "4 are level on the most, 9 each, and the least is from “H” (1, 2%)."),
    ([3, 3, 3, 3, 3, 3, 3, 3], ""),
])
def test_everybody_level_on_the_most_goals_is_named(files, goals, says):
    s = Study(files, pd.DataFrame({"Player": list("ABCDEFGH"), "Goals": goals}))
    told = next(b["text"] for b in s.run("means", {"total": True, "order": "total"}, vars=["Goals"], by=["Player"]).result["blocks"] if b.get("plain"))
    assert told == f"Added together, Goals comes to {sum(goals)} over 8 cases.{' ' + says if says else ''}"
