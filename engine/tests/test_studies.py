"""Studies put together from what each of them reports (studies.py)."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import amounts, chooser, quality, studies, transforms
from tally_engine.datasets import Problem

from conftest import Study

EVENTS = pd.DataFrame({"Trial": ["Alpha", "Beta", "Gamma", "Delta", "Epsilon"], "Deaths (drug)": [12.0, 3, 0, 22, 7], "N (drug)": [120.0, 45, 30, 300, 80], "Deaths (placebo)": [20.0, 9, 2, 35, 9], "N (placebo)": [118.0, 47, 31, 295, 79]})
MEANS = pd.DataFrame({"Author": ["Smith", "Patel", "Nowak"], "n treat": [52.0, 79, 20], "Mean treat": [23.8, 24.2, 24.4], "SD treat": [6.8, 4.2, 6.9], "n control": [87.0, 40, 41], "Mean control": [23.4, 25.5, 28.3], "SD control": [4.1, 4.3, 4.9]})
CORRELATIONS = pd.DataFrame({"Study": ["Smith (2009)", "Patel (2012)", "Okafor (2015)", "Lee (2017)"], "r": [0.32, 0.18, 0.41, 0.05], "n": [84.0, 150, 61, 220]})
# escalc in R's metafor 4: each study's effect and the root of its variance. Gamma has nobody in one cell.
METAFOR = {
"rr": [[-0.52763274,0.3413582],[-1.05512718,0.63320267],[-1.57768921,1.52855878],[-0.48111273,0.25942785],[-0.26389321,0.47834091]],
"or": [[-0.60798937,0.39089215],[-1.19869575,0.70325654],[-1.64277433,1.57056843],[-0.53124509,0.28542819],[-0.29327863,0.53099209]],
"rd": [[-0.06949153,0.04407853],[-0.1248227,0.06838702],[-0.06199597,0.05256017],[-0.04531073,0.02410363],[-0.02642405,0.04770573]],
"smd": [[0.07549472,0.17534402],[-0.30509427,0.19506238],[-0.68480746,0.27970375]],
"md": [[0.4,1.04040817],[-1.3,0.82797412],[-3.9,1.72223975]],
"z": [[0.33164711,0.11111111],[0.18198269,0.08247861],[0.43561122,0.13130643],[0.05004173,0.06788442]],
}


def found(s) -> dict | None:
    return next((f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "studies"), None)


@pytest.mark.parametrize("table,measure", [(EVENTS, "rr"), (EVENTS, "or"), (EVENTS, "rd"), (MEANS, "smd"), (MEANS, "md"), (CORRELATIONS, "z")])
def test_each_studys_effect_is_metafors(files, table, measure):
    s = Study(files, table)
    fix = found(s)["fix"]
    transforms.apply(files, s.meta["id"], fix["op"], {**fix["args"], "measure": measure})
    got = files.read_frame(files.read_meta(s.meta["id"]))
    np.testing.assert_allclose(got[["Effect", "Effect_se"]].to_numpy(), METAFOR[measure], atol=1e-7)


def test_from_a_table_of_trials_to_one_answer(files):
    s = Study(files, EVENTS)
    finding = found(s)
    (caution,) = chooser.cautions(files, s.meta, "plan", {})
    assert caution["fix"] == {"op": "study_effects", **finding["fix"]["args"]}
    assert [v["note"] for v in finding["vars"]] == ["how many it happened to in the first group", "the cases in the first group", "how many it happened to in the second group", "the cases in the second group"]
    said = transforms.apply(files, s.meta["id"], finding["fix"]["op"], finding["fix"]["args"])["say"]
    assert "5 studies" in said and "Deaths (drug) set against Deaths (placebo)" in said
    s.meta = files.read_meta(s.meta["id"])
    assert found(s) is None, "it is done, and not offered again"
    assert chooser.cautions(files, s.meta, "plan", {}) == []
    first = chooser.suggest(s.meta, "plan", {})[0]
    assert (first["procedure"], first["slots"], first["options"]) == ("meta_analysis", {"effect": ["Effect"], "se": ["Effect_se"], "study": ["Trial"]}, {"exp": True})
    out = s.run("meta_analysis", {**first["options"], "model": "dl"}, **first["slots"])
    assert out.plain()[0].startswith("Put together, the 5 studies point to a risk ratio of 0.59")


def test_an_effect_printed_with_its_interval(files):
    printed = ["1.25 (0.88 to 1.81)", "0.84 (0.59, 1.22)", "0.72 [0.50-1.04]", "0.91 (95% CI 0.64\u20131.32)", "1.00 (reference)"]
    assert amounts.with_ends(printed)["0.72 [0.50-1.04]"] == (0.72, 0.5, 1.04) and amounts.with_ends(printed)["0.91 (95% CI 0.64\u20131.32)"] == (0.91, 0.64, 1.32)
    assert amounts.with_ends(["-0.3 (-0.6 to -0.1)", "0.2 (-0.1 to 0.5)", "0.1 (0.0 to 0.3)"])["-0.3 (-0.6 to -0.1)"] == (-0.3, -0.6, -0.1)
    assert amounts.with_ends(["5 (12-15)", "4 (2-7)", "9 (6-14)", "3 (2-4)"]) is None, "5 is not between 12 and 15"
    s = Study(files, pd.DataFrame({"Study": list("ABCDE"), "OR (95% CI)": printed}))
    fix = next(f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "two_readings")["fix"]
    transforms.apply(files, s.meta["id"], fix["op"], fix["args"])
    s.meta = files.read_meta(s.meta["id"])
    assert [v["label"] for v in s.meta["variables"]][2:] == ["OR", "OR, lower end of 95% interval", "OR, upper end of 95% interval"]
    args = found(s)["fix"]["args"]
    assert args["gives"] == "interval" and args["measure"] == "ratio"
    transforms.apply(files, s.meta["id"], "study_effects", args)
    s.meta = files.read_meta(s.meta["id"])
    got = files.read_frame(s.meta)
    assert got["Effect"][0] == pytest.approx(np.log(1.25)) and got["Effect_se"][0] == pytest.approx(np.log(1.81 / 0.88) / (2 * 1.959964), rel=1e-6) and np.isnan(got["Effect"][4])
    assert next(v for v in s.meta["variables"] if v["name"] == "Effect")["label"] == "Log odds ratio"


@pytest.mark.parametrize("headings,gives", [
    (["study", "ai", "n1i", "ci", "n2i"], "events"), (["trial", "tpos", "tneg", "cpos", "cneg"], "events"), (["study", "xt", "nt", "xc", "nc"], "events"),
    (["Study", "No_brain_n", "No_brain_m", "No_brain_s", "Brain_n", "Brain_m", "Brain_s"], "means"), (["study", "n1i", "m1i", "sd1i", "n2i", "m2i", "sd2i"], "means"),
    (["StudyID", "Correlation", "SampleSize"], "correlation"), (["study", "or", "or.lb", "or.ub"], "interval"), (["study", "yi", "vi"], "variance"),
    (["study", "yi", "sei"], None), (["school", "n1", "mean1", "sd1", "n2", "mean2", "sd2"], None), (["study", "nt", "nc", "ep1t", "ep1c"], None), (["Study", "Age", "Score"], None)])
def test_what_the_headings_say_the_studies_give(headings, gives):
    got = studies.columns_of({h: h for h in headings}, headings[1:])
    assert (got and got["gives"]) == gives
    if headings[1] == "No_brain_n":
        assert got["mean1"] == "Brain_m" and got["mean2"] == "No_brain_m", "the group without is the one set against"


def test_a_study_that_says_nothing_is_left_out_and_said_to_be(files):
    s = Study(files, pd.DataFrame({"a": [0.0, 5, 9], "n": [20.0, 40, 30], "c": [0.0, 9, 40], "m": [22.0, 41, 33]}))
    args = {"gives": "events", "measure": "or", "events1": "a", "n1": "n", "events2": "c", "n2": "m"}
    said = transforms.apply(files, s.meta["id"], "study_effects", args)["say"]
    assert "made for 1 study" in said and "1 study with more events than cases is left out" in said and "nobody" in said
    with pytest.raises(Problem, match="risk ratio, log odds ratio or risk difference"):
        transforms.apply(files, s.meta["id"], "study_effects", {**args, "measure": "smd"})
