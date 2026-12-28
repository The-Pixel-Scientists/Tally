"""The marks of three judges are measured, and an average that a few high
values pull up has the middle one said beside it."""
import numpy as np
import pandas as pd

from tally_engine import amounts, chooser, datasets, quality, transforms
from tally_engine.procedures import run

RNG = np.random.default_rng(80)


def said(out):
    return " ".join(str(b.get("text")) for b in out["blocks"] if b["type"] == "sentence")


def judged(judges, top=10):
    good = RNG.normal(0.6 * top, 0.15 * top, 60)
    return pd.DataFrame({f"Judge_{c}": np.clip(np.round(good + RNG.normal(0, 0.1 * top, 60)), 0, top) for c in "ABC"[:judges]})


def test_marks_out_of_ten_are_measured(files):
    d = judged(3)
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    assert "how far apart" in str(chooser.suggest_tried(files, meta, "agree", {"raters": list(d.columns)})[0])
    ask = lambda **o: said(run("agreement", {"slots": {"raters": list(d.columns)}, "options": o}, files, meta))
    assert "intraclass correlation" in ask() and "Fleiss' kappa" in ask(kind="categories")


def test_a_few_answers_and_two_judges_are_still_told_by_how_often_they_agree(files):
    for d in (judged(3, top=4), judged(2)):
        meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
        assert "kappa" in said(run("agreement", {"slots": {"raters": list(d.columns)}, "options": {}}, files, meta))


def test_the_middle_one_is_said_where_the_average_is_nobodys(files):
    d = pd.DataFrame({"Income": np.round(np.exp(RNG.normal(3, 1.1, 300)), 2), "Height": RNG.normal(170, 9, 300).round(1), "Left": np.round(100 - np.exp(RNG.normal(1, 1, 300)), 2)})
    meta = files.adopt("f", d.copy(), {}, {"kind": "upload"}, dates=True)
    plain = {n: said(run("descriptives", {"slots": {"vars": [n]}, "options": {}}, files, meta)) for n in d}
    assert "or less, as a few high values pull the average up" in plain["Income"] and "or more, as a few low values pull the average down" in plain["Left"]
    assert "pull the average" not in plain["Height"]
    middle = float(plain["Income"].split("Half the cases were ")[1].split(" ")[0])
    assert abs((d["Income"] <= middle).mean() - 0.5) < 0.01


def opened(files, tmp_path, text):
    path = tmp_path / "f.csv"
    path.write_text(text)
    df, known, more = datasets.read_upload(str(path), "f.csv")
    return files.adopt("f", df, known, {"kind": "upload", **more}, dates=True)


def test_an_average_and_its_spread_are_two_variables(files, tmp_path):
    rows = "\n".join(f"S{i},{m:.2f} ± {s:.2f}" for i, (m, s) in enumerate(zip(RNG.uniform(1, 9, 30), RNG.uniform(0.1, 0.9, 30))))
    for heading, second in (("Rate (mean ± SD)", "SD"), ("Rate (mean ± SEM)", "SE"), ("Rate", "spread")):
        meta = opened(files, tmp_path, f"Sample,{heading}\n{rows}\n")
        one = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "two_readings")
        transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])
        made = files.read_meta(meta["id"])["variables"][-2:]
        assert [v["name"] for v in made] == ["Rate_mean", f"Rate_{second}"] and [v["label"] for v in made] == ["Rate (mean)", f"Rate ({second})"]


def test_one_side_and_the_other_with_the_unit_after():
    assert amounts.half_named("Grip_L_R_kg", "Grip L/R (kg)", "L") == "Grip_L" and amounts.one_of_the_two("Grip L/R (kg)", "R") == "Grip R (kg)"


def test_commas_in_the_few_votes_over_a_thousand(files, tmp_path):
    votes = [477, 866, 244, 1041, 2083, 346, 731, 580, 1109, 902]
    meta = opened(files, tmp_path, "Ward,Con\n" + "\n".join(f'W{i},"{v:,}"' for i, v in enumerate(votes)) + "\n")
    assert files.read_frame(meta)["Con"].tolist() == votes


def test_two_prices_are_money_and_not_two_groups(files):
    d = pd.DataFrame({"Charge": RNG.choice([27.5, 55.0], 60), "Dose": RNG.choice([2.5, 5.0], 60)})
    meta = files.adopt("f", d, {}, {"kind": "upload"}, dates=True)
    assert {v["name"]: v["measure"] for v in meta["variables"]} == {"Charge": "scale", "Dose": "nominal"}
