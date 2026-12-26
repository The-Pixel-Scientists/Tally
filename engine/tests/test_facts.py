# SPDX-License-Identifier: Apache-2.0
"""A row for each thing measured (Patient, Test, Result), laid out with a
variable for each (facts.py)."""

import pandas as pd
import pytest

from conftest import Study
from tally_engine import chooser, quality
from tally_engine.datasets import Problem
from tally_engine.transforms import apply


def tests_of(n=12):
    rows = [(f"P{i}", test, value) for i in range(n) for test, value in (("Height", str(150 + i)), ("Weight (kg)", str(60.5 + i)), ("Smoker", "Yes" if i % 3 else "No"))]
    return pd.DataFrame(rows, columns=["Patient", "Test", "Result"])


def found(s):
    return [f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "a_row_each"]


def test_each_thing_gets_a_variable_of_its_own_kind(files):
    s = Study(files, tests_of())
    f, = found(s)
    assert "12 cases, one for each Patient" in f["detail"] and "(Height, Weight (kg) and Smoker)" in f["detail"]
    assert not [x for x in quality.check(s.meta, files.read_frame(s.meta))["findings"] if x["id"] == "numbers_as_text"]         # which would lose the Yes and the No
    meta = apply(files, s.meta["id"], "restructure", f["fix"]["args"])["new_file"]
    meta = files.read_meta(meta["id"])
    d = files.read_frame(meta)
    assert [(v["name"], v["type"]) for v in meta["variables"]] == [("Patient", "text"), ("Height", "number"), ("Weight_kg", "number"), ("Smoker", "text")]
    assert d.iloc[1].tolist() == ["P1", 151, 61.5, "Yes"] and len(d) == 12


def test_a_laboratory_s_file_with_units_and_a_date(files):
    rows = [(f"S{i}", "2025-03-0" + str(1 + i % 9), a, v, u) for i in range(12) for a, v, u in (("Glucose", 4.5 + i / 10, "mmol/L" if i else "mg/dL"), ("CRP", 5.0 + i, "mg/L"))]
    d = pd.DataFrame(rows, columns=["Sample ID", "Date", "Analyte", "Concentration", "Units"]).drop(index=3)          # one sample with no CRP
    s = Study(files, d)
    done = apply(files, s.meta["id"], "restructure", found(s)[0]["fix"]["args"])
    labels = {v["name"]: v.get("label") for v in files.read_meta(done["new_file"]["id"])["variables"]}
    assert labels["CRP"] == "CRP (mg/L)" and labels["Glucose"] == "Glucose" and "Glucose has more than one unit in Units" in done["say"]
    assert files.read_frame(files.read_meta(done["new_file"]["id"]))["CRP"].isna().sum() == 1


@pytest.mark.parametrize("frame", [
    pd.DataFrame({"subject": [i for i in range(10) for _ in range(3)], "week": [1, 2, 3] * 10, "score": range(30)}),                          # the same thing at three times
    pd.DataFrame({"Question": ["Q1", "Q1", "Q2", "Q2", "Q3", "Q3"], "Answer": ["Yes", "No"] * 3, "Count": [10, 20, 14, 16, 3, 27]}),         # counted up already
    pd.DataFrame({"Patient": [f"P{i}" for i in range(20)], "Test": ["A", "B"] * 10, "Result": range(20)}),                                    # one test each: two groups
    pd.DataFrame({"Patient": ["P1", "P1", "P2", "P2", "P3", "P3"] * 2, "Test": ["A", "B"] * 6, "Result": range(12)}),                         # the same test twice
])
def test_what_is_left_as_it_is(files, frame):
    s = Study(files, frame)
    assert not found(s)
    with pytest.raises(Problem, match="does not have a row for each thing measured"):
        apply(files, s.meta["id"], "restructure", {"to": "things"})


def test_the_guide_offers_it_too(files):
    s = Study(files, tests_of())
    said, = [c for c in chooser.cautions(files, s.meta, "describe", {"vars": ["Result"]}) if c["kind"] == "a_row_each"]
    assert said["fix"] == {"op": "restructure", "to": "things"} and said["fills"] == {"vars": ["Height"]}
