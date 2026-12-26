"""Tables of pairs: the correlations at the back of a paper, and the miles between towns."""

import pytest

from tally_engine import chooser, datasets, quality
from tally_engine.datasets import Problem
from tally_engine.transforms import apply

APA = ("Variable,M,SD,1,2,3,4\n1. Trust,3.41,0.92,—,,,\n2. Pay,2.80,1.10,.42**,—,,\n3. Workload,3.95,0.77,-.31*,-.12,—,\n4. Staying,3.10,1.01,.61***,.33*,-.20,—\n")
FULL = ",Trust,Pay,Workload\nTrust,1,.42**,-.31*\nPay,.42**,1,-.12\nWorkload,-.31*,-.12,1\n"
MILES = ",Leeds,York,Hull,Sheffield\nLeeds,0,25,60,36\nYork,25,0,38,58\nHull,60,38,0,66\nSheffield,36,58,66,0\n"
NO_LAST = "Measure,Height,Weight,Age\nHeight,1,,\nWeight,0.71,1,\nAge,0.12,0.25,1\nIncome,0.05,0.11,0.38\n"


@pytest.fixture
def opened(files, tmp_path):
    def go(text):
        (tmp_path / "t.csv").write_text(text, encoding="utf-8")
        df, known, details = datasets.read_upload(str(tmp_path / "t.csv"), "t.csv")
        return files.adopt("t", df, known, details, dates=True)
    return go


def found_in(files, meta) -> list[dict]:
    return [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "in_pairs"]


def pairs_of(files, meta, fix) -> dict:
    made = files.read_meta(apply(files, meta["id"], fix["op"], fix["args"])["new_file"]["id"])
    df = files.read_frame(made)
    return dict(zip(df["Pair"], df[made["variables"][-1]["name"]]))


@pytest.mark.parametrize("text, what, pairs", [
    (APA, "correlations", {"Trust and Staying": 0.61, "Trust and Pay": 0.42, "Pay and Staying": 0.33, "Pay and Workload": -0.12, "Workload and Staying": -0.2, "Trust and Workload": -0.31}),
    (FULL, "correlations", {"Trust and Pay": 0.42, "Pay and Workload": -0.12, "Trust and Workload": -0.31}),
    (NO_LAST, "correlations", {"Height and Weight": 0.71, "Age and Income": 0.38, "Weight and Age": 0.25, "Height and Age": 0.12, "Weight and Income": 0.11, "Height and Income": 0.05}),
    (MILES, "distances", {"Hull and Sheffield": 66, "Leeds and Hull": 60, "York and Sheffield": 58, "York and Hull": 38, "Leeds and Sheffield": 36, "Leeds and York": 25}),
])
def test_a_row_for_each_pair_the_highest_first(files, opened, text, what, pairs):
    meta = opened(text)
    finding, = found_in(files, meta)
    assert finding["title"] == f"This is a table of {what}, and not of cases" and "No row is a case" in finding["detail"]
    made = pairs_of(files, meta, finding["fix"])
    assert made == pytest.approx(pairs) and list(made) == list(pairs)
    assert files.read_frame(files.read_meta(meta["id"])).shape[0] == text.count("\n") - 1, "the file it came from is as it was"


@pytest.mark.parametrize("text", [
    "From,Leeds,York,Hull\nLeeds,0,250,60\nYork,125,0,38\nHull,70,38,0\n",                           # so many went there, and fewer came back
    "Name,Ann,Bob,Cat\nAnn,1,0,1\nBob,0,1,1\nCat,1,1,1\n",                                            # who knows whom
    "Name,Ann,Bob,Cat\nAnn,0,0,1\nBob,0,0,1\nCat,1,1,0\n",
    "Region,Men,Women,All\nNorth,12,15,27\nSouth,9,11,20\nEast,14,8,22\n",
    "Pupil,Maths,English,Art\nAnn,0.4,0.5,0.7\nBob,0.2,0.6,0.1\nCat,0.9,0.3,0.4\n",
    "Player,Ann,Bob,Cat\nAnn,,won,lost\nBob,lost,,won\nCat,won,lost,\n",
])
def test_other_tables_are_left_alone(files, opened, text):
    meta = opened(text)
    assert not found_in(files, meta)
    with pytest.raises(Problem, match="no table with the same names"):
        apply(files, meta["id"], "restructure", {"to": "pairs", "id": [meta["variables"][0]["name"]]})


def test_the_guide_says_so_before_any_analysis(files, opened):
    meta = opened(FULL)
    said = chooser.cautions(files, meta, "describe", {"vars": ["Pay"]})
    assert [c["kind"] for c in said] == ["in_pairs"] and said[0]["fix"]["to"] == "pairs" and said[0]["fills"] == {"vars": ["Correlation"]}
    fix = {k: v for k, v in said[0]["fix"].items() if k != "op"}
    made = apply(files, meta["id"], "restructure", fix)["new_file"]["id"]
    caution, = [c for c in chooser.cautions(files, files.read_meta(made), "describe", {"vars": ["Correlation"]}) if c["kind"] == "row_for_each"]
    assert caution["fills"] == {"by": ["Pair"]}, "the pairs are shown side by side, not averaged"
