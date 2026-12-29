"""Agreement between raters (tally_engine/procedures/agree.py). The kappas
and intraclass correlations are held to R in test_rsketch.py; Krippendorff's
alpha and Fleiss' kappa to the examples their own papers and textbooks use."""

import numpy as np
import pandas as pd
import pytest

from conftest import data
from test_compare import KNOWN
from tally_engine import chooser
from tally_engine.datasets import Problem, guess_measure
from tally_engine.procedures import agree
from tally_engine.transforms import apply

NONE = np.nan
# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability": four observers, twelve units, some not judged by all
OBSERVERS = np.array([[1, 2, 3, 3, 2, 1, 4, 1, 2, NONE, NONE, NONE], [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, NONE, 3],
                      [NONE, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, NONE], [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, NONE]]).T
# Shrout and Fleiss (1979), table 2: six targets, four judges
JUDGES = np.array([[9, 2, 5, 8], [6, 1, 3, 2], [8, 4, 6, 8], [7, 1, 2, 6], [10, 5, 6, 9], [6, 2, 4, 7]], dtype="float64")
BIOPSIES = pd.DataFrame({"Rater 1": ["Benign"] * 6 + ["Malignant"] * 6 + ["Unsure"] * 3, "Rater 2": ["Benign"] * 5 + ["Unsure"] + ["Malignant"] * 5 + ["Benign"] + ["Unsure"] * 2 + ["Benign"],
                         "Rater 3": ["benign"] * 6 + ["malignant"] * 5 + ["unsure"] * 4})


def rows(out, title):
    return out.table(title)["rows"]


def test_alpha_is_krippendorffs_own():
    counts = np.stack([(OBSERVERS == j).sum(axis=1) for j in range(1, 6)], axis=1)
    assert agree.krippendorff(counts, False)["value"] == pytest.approx(0.743, abs=5e-4)
    assert agree.krippendorff(counts, True)["value"] == pytest.approx(0.815, abs=5e-4)


def test_fleiss_kappa_is_the_textbooks():
    counts = np.array([[0, 0, 0, 0, 14], [0, 2, 6, 4, 2], [0, 0, 3, 5, 6], [0, 3, 9, 2, 0], [2, 2, 8, 1, 1], [7, 7, 0, 0, 0], [3, 2, 6, 3, 0], [2, 5, 3, 2, 2], [6, 5, 2, 1, 0], [0, 2, 2, 3, 7]])
    assert agree.fleiss(counts)["value"] == pytest.approx(0.210, abs=5e-4)


def test_leaving_each_out_in_turn_is_what_it_says():
    counts = np.random.default_rng(3).multinomial(4, [0.5, 0.3, 0.2], size=30)
    whole, each = agree.fleiss(counts), [agree.fleiss(np.delete(counts, i, axis=0))["value"] for i in range(30)]
    se = np.sqrt(29 / 30 * ((np.array(each) - np.mean(each)) ** 2).sum())
    assert (whole["hi"] - whole["value"]) / se == pytest.approx(2.04523, abs=1e-5)


def test_intraclass_correlations_are_shrout_and_fleisss():
    got = agree.icc(JUDGES)
    assert [round(got[k][0], 2) for k in ("a1", "ak", "c1", "ck")] == [0.29, 0.62, 0.71, 0.91]
    assert got["a1"][1:] == pytest.approx((0.018787, 0.761084), abs=1e-6) and got["c1"][1:] == pytest.approx((0.342465, 0.945858), abs=1e-6)       # psych::ICC


def test_two_raters_of_the_same_things(study):
    out = study(BIOPSIES).run("agreement", raters=["Rater_1", "Rater_2"])
    assert "gave the same answer for 12 of the 15 cases (80%)" in ' '.join(out.plain()) and "good agreement" in ' '.join(out.plain())
    assert [r["r0"] for r in rows(out, "Each answer")] == [6, 6, 3]
    grid = out.charts()[0]
    assert grid["values"] == [[5, 0, 1], [1, 5, 0], [1, 0, 2]] and grid["rows"] == ["Benign", "Malignant", "Unsure"]


def test_an_answer_written_two_ways_is_one_answer(study):
    out = study(BIOPSIES).run("agreement", raters=["Rater_1", "Rater_2", "Rater_3"])
    assert [r["answer"] for r in rows(out, "Each answer")] == ["Benign", "Malignant", "Unsure"]
    assert len(rows(out, "Each two of them")) == 3 and "Rater 1 and Rater 3 agreed most often (93%)" in ' '.join(out.plain())


def test_two_who_gave_one_answer_have_no_kappa(study):
    out = study(pd.DataFrame({"A": ["No"] * 9, "B": ["No"] * 9})).run("agreement", raters=["A", "B"])
    assert "one answer and no other" in ' '.join(out.plain()) and all(r["value"] in ("100.0%", "not available") for r in rows(out, "Agreement"))


def test_a_low_kappa_beside_high_agreement_is_explained(study):
    a = ["No"] * 90 + ["Yes"] * 5 + ["No"] * 5
    out = study(pd.DataFrame({"A": a, "B": ["No"] * 90 + ["No"] * 4 + ["Yes"] + ["Yes"] * 5})).run("agreement", raters=["A", "B"])
    assert any("Kappa is low although" in n for n in out.notices())


def test_answers_in_order_have_a_weighted_kappa(study):
    out = study(data("study"), known=KNOWN).run("agreement", raters=["q1", "q2"])
    assert {"Cohen's kappa", "Weighted kappa (linear)", "Weighted kappa (quadratic)", "Krippendorff's alpha (answers in order)"} < {r["measure"] for r in rows(out, "Agreement")}
    words = study(pd.DataFrame({"First reader": ["Mild", "Severe", "Moderate", "Mild"] * 5, "Second reader": ["Mild", "Severe", "Mild", "Moderate"] * 5})).run("agreement", raters=["First_reader", "Second_reader"])
    assert [r["answer"] for r in rows(words, "Each answer")] == ["Mild", "Moderate", "Severe"] and len(rows(words, "Agreement")) == 5


def test_two_ways_of_measuring(study):
    rng = np.random.default_rng(1)
    true = rng.normal(120, 15, 80)
    cuff, arm = true + rng.normal(0, 3, 80), true + 5 + rng.normal(0, 4, 80)
    out = study(pd.DataFrame({"Wrist": cuff, "Arm": arm})).run("agreement", raters=["Wrist", "Arm"])
    gap = cuff - arm
    got = {r["what"]: r["value"] for r in rows(out, "The gap: Wrist less Arm")}
    assert got["Average gap (bias)"] == pytest.approx(gap.mean()) and got["Upper limit of agreement"] == pytest.approx(gap.mean() + 1.959964 * gap.std(ddof=1))
    assert ' '.join(out.plain()).startswith("Wrist read ") and "lower than Arm on average" in ' '.join(out.plain())
    assert [x["name"] for x in out.charts()[0]["lines"]] == ["Average gap", "Upper limit of agreement", "Lower limit of agreement"]


def test_the_same_readings_and_ones_always_two_apart(study):
    x = [3.5, 8.25, 1.0, 9.75, 4.5]
    assert "are the same for all 5 cases" in study(pd.DataFrame({"A": x, "B": x})).run("agreement", raters=["A", "B"]).plain()[0]
    assert "A is 2 lower than B for every one of the 5 cases" in study(pd.DataFrame({"A": x, "B": [v + 2 for v in x]})).run("agreement", raters=["A", "B"]).plain()[0].replace("2.00", "2")


@pytest.mark.parametrize("frame, says", [
    ({"A": ["x", "y"] * 5, "B": ["p", "q"] * 5}, "No answer is used by more than one"),
    ({"A": ["x", "y"] * 5, "B": [1, 2] * 5}, "Some of these are text and some are numbers"),
    ({"A": ["x"] * 5 + [None] * 5, "B": [None] * 5 + ["x"] * 5}, "No case has a value for all"),
])
def test_what_cannot_be_compared_is_refused(study, frame, says):
    with pytest.raises(Problem, match=says):
        study(pd.DataFrame(frame)).run("agreement", raters=["A", "B"])


def offered(study, frame, goal, role):
    s = study(pd.DataFrame(frame))
    names = [v["name"] for v in s.meta["variables"]]
    return [x["procedure"] for x in chooser.suggest_tried(s.files, s.meta, goal, {role: names})]


def test_raters_are_asked_first_whether_they_agree(study):
    assert offered(study, BIOPSIES, "repeated", "measures")[0] == "agreement"
    assert offered(study, BIOPSIES.iloc[:, :2], "relate", "vars")[0] == "agreement"
    readings = {"Reading 1": [3.5, 8.25, 1.0, 9.75, 4.5], "Reading 2": [3.0, 8.5, 1.25, 9.0, 4.75]}
    assert offered(study, readings, "repeated", "measures")[0] == "agreement"


def test_others_are_not(study):
    scores = {"Pre-test /20": [8, 14, 10, 5, 12, 9], "Post-test /20": [11, 14, 18, 8, 15, 10]}
    assert "agreement" not in offered(study, scores, "repeated", "measures")
    smoking = {"Smokes": ["Yes", "No", "No", "Yes"] * 5, "Has asthma": ["No", "No", "Yes", "Yes"] * 5}
    assert "agreement" not in offered(study, smoking, "relate", "vars")
    about = [{"name": n, "label": None} for n in ("Rater age", "Rater sex")]
    assert not chooser.judged_the_same(about)


def test_marks_and_years_lived_are_numbers():
    few = pd.Series([8.0, 14, 10, 5, 12, 9, 8, 10, 12, 14])
    assert guess_measure(few, "number", 0, said="Pre-test /20") == "scale" and guess_measure(few, "number", 0, said="Score (out of 100)") == "scale"
    assert guess_measure(pd.Series([1.0, 2, 3, 4, 5] * 4), "number", 0, said="League 2023/24") == "ordinal"
    assert guess_measure(pd.Series([98200.0, 54310, 41870]), "number", 0, said="Person-years") == "scale"


def test_the_question_can_be_asked_outright(study):
    s = study(BIOPSIES)
    assert chooser.suggest(s.meta, "agree", {"raters": ["Rater_1", "Rater_2"]})[0]["slots"] == {"raters": ["Rater_1", "Rater_2"]}
    t = study(pd.DataFrame({"Wrist": [3.5, 8.25, 1.0, 9.75, 4.5], "Arm": [3.0, 8.5, 1.25, 9.0, 4.75]}))
    assert [x["procedure"] for x in chooser.suggest(t.meta, "agree", {"raters": ["Wrist", "Arm"]})] == ["agreement", "equivalence_paired"]


def test_a_row_for_each_rating_is_laid_out_with_a_column_for_each_rater(study):
    rng = np.random.default_rng(2)
    s = study(pd.DataFrame([{"Essay": e, "Marker": m, "Mark": float(8 + e % 7 + rng.integers(0, 3))} for e in range(1, 21) for m in ("Ann", "Bea", "Col")]))
    (one,) = chooser.cautions(s.files, s.meta, "agree", {"raters": ["Marker", "Mark"]})
    assert one["kind"] == "rows_for_raters" and one["fills"] == {"raters": ["Mark_Ann", "Mark_Bea", "Mark_Col"]}
    made = apply(s.files, s.meta["id"], "restructure", {k: v for k, v in one["fix"].items() if k != "op"})["new_file"]["id"]
    assert set(one["fills"]["raters"]) <= {v["name"] for v in s.files.read_meta(made)["variables"]}
    apart = study(BIOPSIES)
    assert not [c for c in chooser.cautions(apart.files, apart.meta, "agree", {"raters": ["Rater_1", "Rater_2"]}) if c["kind"] == "rows_for_raters"]


def test_two_instruments_are_asked_whether_they_agree(study):
    """That an ear and an oral thermometer go together does not say that the one can stand in for the other."""
    r = np.random.default_rng(3)
    t = r.normal(37.3, 0.8, 50)
    s = study(pd.DataFrame({"ear": (t + r.normal(0.2, 0.2, 50)).round(1), "oral": (t + r.normal(0, 0.1, 50)).round(1), "room": r.normal(20, 1, 50).round(1)}),
              known={"ear": {"label": "Ear thermometer (°C)"}, "oral": {"label": "Oral thermometer (°C)"}, "room": {"label": "Room (°C)"}})
    first = lambda goal, **slots: chooser.suggest_tried(s.files, s.meta, goal, slots)[0]
    assert first("relate", vars=["ear", "oral"])["procedure"] == "agreement" and first("repeated", measures=["ear", "oral"])["procedure"] == "agreement"
    assert first("relate", vars=["ear", "room"])["procedure"] == "correlations"
