"""Which of two answers a result is about (happened.py): the one that
happened, was treated or was found, and not whichever comes last in the
alphabet."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser
from tally_engine.datasets import Problem
from tally_engine.happened import answered_of, control_of, happened_of, told_of, treated_of, yes_of


@pytest.mark.parametrize("name,answers,what", [
    ("Outcome", ["Died", "Survived"], "Died"), ("Outcome", ["Alive", "Dead"], "Dead"), ("Status", ["Churned", "Retained"], "Churned"), ("Status", ["Closed", "Open"], "Closed"),
    ("Status", ["Left", "Still here"], "Left"), ("Status", ["Current", "Former"], "Former"), ("Relapse", ["No", "Yes"], "Yes"), ("Survived", ["No", "Yes"], "No"), ("Censored", ["0", "1"], "0"),
    ("cens", ["0", "1"], "1"), ("status", ["Censored", "Event"], "Event"), ("Status", ["Resigned", "Working"], "Resigned"), ("Status", ["Progression", "Progression-free, still followed"], "Progression"),
    ("Status", ["Blue", "Red"], None), ("status", ["1", "2"], None)])
def test_which_answer_says_that_it_happened(name, answers, what):
    for told in (answers, answers[::-1]):
        i = happened_of(name, told)
        assert (None if i is None else told[i]) == what


@pytest.mark.parametrize("which,answers,what", [
    (yes_of, ["Cancer", "No cancer"], "Cancer"), (yes_of, ["Case", "Control"], "Case"), (yes_of, ["Abnormal", "Normal"], "Abnormal"), (yes_of, ["Employed", "Unemployed"], "Employed"), (yes_of, ["Active", "Inactive"], "Active"),
    (yes_of, ["Depressed", "Not depressed"], "Depressed"), (yes_of, ["Man", "Woman"], None),
    (told_of, ["Died", "Survived"], "Died"), (told_of, ["Adopted", "Still waiting"], "Adopted"), (told_of, ["Failed", "Passed"], None), (told_of, ["No", "Yes"], "Yes"), (yes_of, ["Fail", "Pass"], None), (yes_of, ["Income", "Outcome"], None),
    (treated_of, ["Drug", "Placebo"], "Drug"), (treated_of, ["Treated", "Untreated"], "Treated"), (treated_of, ["Course", "Usual care"], "Course"), (treated_of, ["A", "B"], None),
    (answered_of, ["Completed", "Refused"], "Completed"), (answered_of, ["Answered", "Non-response"], "Answered"), (answered_of, ["0", "1"], None)])
def test_which_answer_the_question_is_about(which, answers, what):
    for told in (answers, answers[::-1]):
        i = which(told)
        assert (None if i is None else told[i]) == what


def test_a_survival_curve_is_of_dying_and_a_model_is_of_the_illness(study):
    r = np.random.default_rng(2)
    n = 120
    s = study(pd.DataFrame({"Months": r.integers(1, 60, n).astype(float), "Outcome": r.choice(["Died", "Survived"], n, p=[0.3, 0.7]), "Diagnosis": r.choice(["Cancer", "No cancer"], n), "Age": r.integers(30, 80, n).astype(float)}))
    curve = s.run("kaplan_meier", time=["Months"], event=["Outcome"])
    assert "Outcome is “Died”" in str(curve.result), "and never Survived"
    assert "“Survived”" in str(s.run("kaplan_meier", {"happened": "Survived"}, time=["Months"], event=["Outcome"]).result)
    model = str(s.run("regression_logistic", dependent=["Diagnosis"], covariates=["Age"]).result)
    assert "odds of “Cancer”" in model or "“Cancer” or not" in model


def test_how_long_so_far_is_not_averaged_as_if_it_were_over(study):
    r = np.random.default_rng(3)
    n = 90
    d = pd.DataFrame({"Tenure (months)": r.integers(1, 60, n).astype(float), "Churned": r.choice(["Yes", "No"], n), "Plan": r.choice(["Basic", "Plus"], n), "Spend": r.normal(50, 9, n).round(2)})
    s = study(d)
    time = s.meta["variables"][0]["name"]
    one, = chooser.cautions(s.files, s.meta, "groups", {"outcome": [time], "groups": ["Plan"]})
    assert one["kind"] == "not_all_over" and one["goal"] == "survival" and one["fills"] == {"time": [time], "event": ["Churned"], "by": ["Plan"]}
    assert not chooser.cautions(s.files, s.meta, "survival", one["fills"])
    both, = chooser.cautions(s.files, s.meta, "groups", {"outcome": [time], "groups": ["Churned"]})
    assert both["fills"]["by"] == []
    assert not chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Spend"], "groups": ["Plan"]})
    leave = study(d.rename(columns={"Tenure (months)": "Days", "Churned": "Status"}).assign(Status=np.where(d["Churned"] == "Yes", "Approved", "Rejected")))
    assert not chooser.cautions(leave.files, leave.meta, "groups", {"outcome": ["Days"], "groups": ["Plan"]}), "a leave request approved is not a thing still going on"


@pytest.mark.parametrize("answers,what", [
    (["Drug A", "Drug B", "Placebo"], "Placebo"), (["Current", "Former", "Never"], "Never"), (["Healthy weight", "Obese", "Overweight"], "Healthy weight"), (["Course", "Usual care"], "Usual care"),
    (["Cancer", "No cancer"], "No cancer"), (["No", "Yes"], "No"), (["Better", "No change", "Worse"], "No change"), (["Man", "Non-binary", "Woman"], None), (["Agree", "Disagree", "No opinion"], None),
    (["North", "South"], None), (["None of these", "Bus", "Train"], None), (["None", "Primary", "Secondary"], "None")])
def test_which_group_the_rest_are_measured_against(answers, what):
    i = control_of(answers)
    assert (None if i is None else answers[i]) == what


def test_a_risk_is_of_dying_in_the_drugs_group_against_the_placebo(study):
    """20 of 100 died on the drug and 40 of 100 on the placebo: half the risk, whichever way the table is laid out."""
    s = study(pd.DataFrame({"Arm": ["Drug"] * 100 + ["Placebo"] * 100, "Outcome": ["Died"] * 20 + ["Survived"] * 80 + ["Died"] * 40 + ["Survived"] * 60}))
    for rows, cols, pct in (("Outcome", "Arm", ["col"]), ("Arm", "Outcome", ["row"]), ("Arm", "Outcome", [])):
        rows_ = s.run("crosstabs", {"measures": ["risk"], "percentages": pct}, rows=[rows], cols=[cols]).table("risk estimates")["rows"]
        assert [(r["measure"], round(r["value"], 4)) for r in rows_] == [("Odds ratio of Outcome = Died (Drug / Placebo)", 0.375), ("Relative risk of Outcome = Died (Drug / Placebo)", 0.5),
                                                                         ("Relative risk of Outcome = Survived (Drug / Placebo)", 1.3333)]
    for picked in (["Arm", "Outcome"], ["Outcome", "Arm"]):
        assert chooser.suggest_tried(s.files, s.meta, "relate", {"vars": picked})[0]["slots"] == {"rows": ["Outcome"], "cols": ["Arm"]}


def test_what_became_of_them_is_told_for_each_group(study):
    s = study(pd.DataFrame({"Department": ["HR", "IT", "Ops"] * 20, "Left?": ["Y", "N", "N", "N"] * 15, "Fixed": ["Yes", "No", "Unknown"] * 20, "Home": ["Adopted", "Still waiting"] * 30}))
    first = lambda *vs: chooser.suggest_tried(s.files, s.meta, "relate", {"vars": list(vs)})[0]["slots"]
    left = next(v["name"] for v in s.meta["variables"] if v["name"].startswith("Left"))
    assert first("Department", left) == first(left, "Department") == {"rows": [left], "cols": ["Department"]}
    assert first("Fixed", "Home") == {"rows": ["Home"], "cols": ["Fixed"]}
    assert first("Department", "Fixed") == {"rows": ["Department"], "cols": ["Fixed"]}, "in the order they were picked"


def test_a_time_below_zero_says_how_many_and_why(study):
    r = np.random.default_rng(4)
    time = r.integers(1, 60, 60).astype(float)
    time[[3, 9]] = [-4, -12]
    s = study(pd.DataFrame({"Months": time, "Outcome": r.choice(["Died", "Survived"], 60), "Age": r.integers(30, 80, 60).astype(float)}))
    for run in (lambda: s.run("kaplan_meier", time=["Months"], event=["Outcome"]), lambda: s.run("cox", time=["Months"], event=["Outcome"], covariates=["Age"])):
        with pytest.raises(Problem, match="below zero for 2 cases, down to -12.*before the start.*leave them out"):
            run()


def test_a_yes_or_no_is_drawn_as_the_yes_alone(files):
    """A bar for each group, and not two sets of bars that say the same thing."""
    import pandas as pd

    from tally_engine.procedures import run

    df = pd.DataFrame({"site": ["A", "B", "C"] * 40, "late": (["Y"] * 3 + ["N", "N", "Y"] * 2 + ["N"] * 3) * 10, "by": ["Car", "Van"] * 60})
    meta = files.adopt("t", df.copy(), {}, {"kind": "upload"})

    def chart(proc, row, **options):
        blocks = run(proc, {"slots": {"rows": [row], "cols": ["site"]}, "options": options}, files, meta)["blocks"]
        return next(b["chart"] for b in blocks if b["type"] == "chart")

    of_yes = chart("crosstabs", "late")
    assert [s["name"] for s in of_yes["series"]] == ["Y"] and of_yes["categories"] == ["A", "B", "C"]
    assert of_yes["y_label"] == "% answering “Y”" and "A bar for each of 3 groups" in of_yes["description"]
    assert [s["name"] for s in chart("bayes_crosstab", "late")["series"]] == ["Y"]
    assert len(chart("crosstabs", "by")["series"]) == 3, "neither a car nor a van is the yes"
