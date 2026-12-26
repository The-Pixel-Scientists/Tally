"""Tables that are already counted up: spotted, and laid out to be tested."""

import pandas as pd
import pytest
from scipy import stats

from conftest import Study
from tally_engine import counted, transforms
from tally_engine.datasets import Problem
from tally_engine.quality import check

AB = {"Version": ["A", "B"], "Visitors": [1000, 1000], "Buyers": [120, 156]}
CROSS = {"Satisfaction": ["Very satisfied", "Satisfied", "Neither", "Dissatisfied"], "North": [34, 56, 20, 12], "South": [45, 60, 18, 9]}


def told(frame: dict, **meta):
    df = pd.DataFrame(frame)
    variables = [{"name": c, "label": "", "type": "number" if pd.api.types.is_numeric_dtype(df[c]) else "text", "measure": "nominal", "values": {}} for c in df]
    return next((f for f in check({"id": "x", "name": "x", "variables": variables, "weight": None, "sets": [], **meta}, df)["findings"] if f["id"] == "counted_up"), None)


def test_the_three_layouts_are_told_apart():
    assert told({"Version": ["A", "A", "B", "B"], "Bought": ["Yes", "No"] * 2, "People": [120, 880, 156, 844]})["fix"]["args"] == {"var": "People", "kind": "frequency"}
    assert told(AB)["fix"] == {"label": "Lay it out as Buyers, yes or no", "op": "count_table", "args": {"counts": ["Buyers"], "of": "Visitors"}}
    assert "“A” has 120 of Buyers out of 1,000" in told(AB)["detail"]
    assert told(CROSS)["fix"]["args"] == {"counts": ["North", "South"]}
    assert told({"Region": ["North", "South", "East"], "Tea": [10, 20, 30], "Coffee": [5, 6, 7], "Total": [15, 26, 37]})["fix"]["args"] == {"counts": ["Tea", "Coffee"]}
    assert "fix" not in told({"Email": ["A", "B"], "Sent": [100, 100], "Opened": [60, 50], "Clicked": [20, 30]})


@pytest.mark.parametrize("frame", [
    {"Country": ["Peru", "Chile", "Cuba"], "Population": [30, 19, 11], "Goals": [3, 9, 2]},                 # figures about places
    {"Month": ["Jan 2025", "Feb 2025", "Mar 2025"], "Visitors": [100, 120, 90], "Sales": [9, 12, 10]},     # a series
    {"Study": ["Lee 2001", "Roy 2004"], "N": [100, 120], "Events": [9, 12]},                              # one for the meta-analysis
    {"Name": ["Ann", "Bob", "Cy"], "Score": [10, 20, 30], "Tests": [1, 2, 3]},
    {"Version": ["A", "A", "B"], "Bought": ["Yes", "Yes", "No"], "People": [3, 4, 5]},                     # the same people twice: these are cases
    {"Version": ["A", "B"], "People": [3.5, 4.0]},
])
def test_what_is_not_a_table_of_counts_is_left_alone(frame):
    assert told(frame) is None


def test_with_a_weight_on_nothing_is_said():
    assert told({"Version": ["A", "B"], "People": [30, 40]}, weight="People") is None


def test_an_a_b_result_can_be_tested_from_its_summary(study):
    s = study(pd.DataFrame(AB))
    made = transforms.apply(s.files, s.meta["id"], "count_table", {"counts": ["Buyers"], "of": "Visitors"})
    assert made["say"] == "A new file with a row for each count was made. Each row stands for as many cases as its count, 2,000 in all."
    new = s.files.read_meta(made["new_file"]["id"])
    assert (new["weight"], new["design"]["kind"], new["rows"]) == ("count", "frequency", 4)
    assert next(v for v in new["variables"] if v["name"] == "Buyers")["values"] == {"1": "Yes", "0": "No"}
    frame = s.files.read_frame(new)
    assert frame.to_dict("list") == {"Version": ["A", "A", "B", "B"], "Buyers": [1, 0, 1, 0], "count": [120, 880, 156, 844]}


def test_answers_by_region_give_the_chi_square_of_the_table(study):
    s = study(pd.DataFrame(CROSS))
    made = transforms.apply(s.files, s.meta["id"], "count_table", {"counts": ["North", "South"], "what": "Region"})
    s.meta = s.files.read_meta(made["new_file"]["id"])
    out = s.run("crosstabs", rows=["Satisfaction"], cols=["Region"])
    want = stats.chi2_contingency(pd.DataFrame(CROSS).iloc[:, 1:], correction=False)
    found = [r for b in out.result["blocks"] if b["type"] == "table" for r in b["rows"] if "Pearson" in str(r)]
    assert any(abs(v - want[0]) < 1e-9 for r in found for v in r.values() if isinstance(v, float))


def test_what_cannot_be_laid_out_is_refused_in_words(study):
    s = study(pd.DataFrame({"g": ["a", "b"], "n": [10, 5], "yes": [4, 6], "share": [0.5, 0.25]}))
    go = lambda **o: transforms.apply(s.files, s.meta["id"], "count_table", o)
    with pytest.raises(Problem, match="In row 2, n is less than the count beside it"):
        go(counts=["yes"], of="n")
    with pytest.raises(Problem, match="share has values that are not whole numbers"):
        go(counts=["share"])
    with pytest.raises(Problem, match="chosen both as"):
        go(counts=["n"], of="n")
    assert go(counts=["n"])["say"] == "Each case is counted n times (a frequency weight)."
    assert counted.yes_and_no(["Yes", "no "])


def test_the_guide_says_so_before_a_test_of_four_rows(study):
    from tally_engine.chooser import cautions

    rows = {"Version": ["A", "A", "B", "B"], "Bought": ["Yes", "No"] * 2, "People": [120, 880, 156, 844]}
    s = study(pd.DataFrame(rows))
    picked = {"outcomes": ["Bought"], "groups": ["Version"]}
    (one,) = cautions(s.files, s.meta, "groups", picked)
    assert (one["kind"], one["fix"]) == ("counted_up", {"op": "weight", "var": "People", "kind": "frequency"})
    assert one["fix_label"] == "Count each row People times"
    after = transforms.apply(s.files, s.meta["id"], "weight", {"var": "People", "kind": "frequency"})["meta"]
    assert cautions(s.files, after, "groups", picked) == []


def test_the_same_share_everywhere_is_not_said_to_differ_most(study):
    s = study(pd.DataFrame({"v": ["A", "A", "B", "B"], "bought": ["Yes", "No"] * 2}))
    assert s.run("crosstabs", rows=["bought"], cols=["v"]).plain()[0] == "For bought, every answer has the same share in each group."


def test_a_two_by_two_table_and_a_table_of_frequencies_are_counted_up():
    trial = {"Arm": ["Vaccine", "Placebo"], "Infected": [8, 162], "Not infected": [21712, 21566]}
    assert told(trial)["fix"]["args"] == {"counts": ["Infected", "Not infected"]}
    ages = {"Age band": ["18-24", "25-34", "35-44", "45-54", "55+"], "Frequency": [45, 80, 70, 60, 45], "Percent": [15, 26.7, 23.3, 20, 15], "Cumulative percent": [15, 41.7, 65, 85, 100]}
    assert told(ages)["fix"]["args"] == {"var": "Frequency", "kind": "frequency"}
    assert told({"Name": ["Ann", "Bob"], "Ran": [3, 4], "Swam": [5, 6]}) is None
    assert told({"Town": ["Hull", "York", "Leeds"], "Count": [45, 80, 70], "Percent unemployed": [5, 7, 4]}) is None


def test_a_rare_answer_many_times_as_common_is_said_so(study):
    """8 of 21,720 against 162 of 21,728: seven tenths of a point apart, and twenty times over."""
    s = study(pd.DataFrame({"Arm": ["Vaccine", "Placebo"], "Infected": [8, 162], "Not_infected": [21712, 21566]}))
    s.meta = s.files.read_meta(transforms.apply(s.files, s.meta["id"], "count_table", {"counts": ["Infected", "Not_infected"], "what": "Ill"})["new_file"]["id"])
    out = s.run("crosstabs", rows=["Ill"], cols=["Arm"])
    assert any("“Infected” was rare, but about 20 times as common among “Placebo” (0.75%) as among “Vaccine” (0.037%)." in t for t in out.plain())
    chart = next(b["chart"] for b in out.result["blocks"] if b["type"] == "chart")
    assert chart["series"][0]["name"] == "Infected" and len(chart["series"]) == 1 and chart["categories"] == ["Placebo", "Vaccine"] and chart["decimals"] == 2
    assert s.run("regression_logistic", dependent=["Ill"], factors=["Arm"]).plain()[0].startswith("“Infected” was rare, given by 0.39% of cases. The odds of “Infected” were 95% lower for “Vaccine”")


def test_steps_are_not_the_stages_of_an_illness():
    from tally_engine.counted import got_through

    assert got_through("Step", ["Visited", "Signed up", "Paid"], [900, 300, 40]) and got_through("Sales stage", ["Lead", "Proposal", "Won"], [90, 30, 4])
    assert not got_through("Stage", ["I", "II", "III", "IV"], [40, 30, 20, 5]) and not got_through("Step", ["A", "B", "C"], [40, 60, 5]) and not got_through("Town", ["A", "B", "C"], [40, 30, 5])


@pytest.mark.parametrize("columns, count", [
    ({"Children": [0, 1, 2, 3, 4], "Frequency": [12, 30, 25, 9, 2]}, "Frequency"),
    ({"score": [1, 2, 3, 4], "f": [3, 9, 14, 6]}, "f"),
    ({"origin": [1, 1, 2, 2], "destination": [1, 2, 1, 2], "Freq": [50, 19, 16, 40]}, "Freq"),
    ({"Frequency": [250, 500, 1000, 2000], "Threshold": [15, 10, 20, 15]}, None),
    ({"A": [1, 2, 3, 4], "F": [9, 5, 7, 3]}, None),
    ({"Year": [2001, 2002, 2003, 2004], "Count": [9, 5, 7, 3]}, None),
    ({"row": [1, 1, 2, 2], "col": [1, 2, 1, 2], "count": [0, 3, 1, 4]}, None),
    ({"Children": [0, 1, 1, 2], "Count": [9, 5, 7, 3]}, None),
])
def test_how_often_each_number_came_up_is_counted_up(study, columns, count):
    s = study(pd.DataFrame(columns))
    found = [f for f in check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "counted_up"]
    assert [v["name"] for f in found for v in f["vars"]] == ([count] if count else [])


@pytest.mark.parametrize("columns, counts", [
    ({"Ward": ["Abbey", "Castle", "Mill"], "0-15": [310, 280, 402], "16-24": [120, 330, 90], "25-44": [410, 388, 350], "65+": [200, 150, 260]}, 4),
    ({"Ward": ["Abbey", "Castle"], "Aged 0-15": [310, 280], "Aged 16 to 64": [420, 330], "Aged 65 and over": [210, 388], "Total": [940, 998]}, 3),
    ({"religion": ["None", "Other"], "<$10k": [27, 12], "$10-20k": [34, 27], "$20-30k": [60, 37], ">150k": [8, 9], "Don't know/refused": [96, 76]}, 5),
    ({"Ward": ["Abbey", "Castle"], "0-15": [30, 28], "16-64": [50, 45], "65+": [20, 27]}, 0),                      # shares
    ({"School": ["Abbey", "Castle"], "2019-20": [310, 280], "2020-21": [420, 330], "2021-22": [210, 388]}, 0),       # years
    ({"Ward": ["Abbey", "Castle"], "0-15": [310, 280], "16-64": [420, 330], "65+": [210, 388], "Dwellings": [900, 700]}, 0),
])
def test_how_many_in_each_band_along_the_top_is_counted_up(study, columns, counts):
    s = study(pd.DataFrame(columns))
    found = [f for f in check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "counted_up"]
    assert sum(len(f["vars"]) for f in found) == counts
    if counts:
        assert found[0]["fix"]["op"] == "count_table"


@pytest.mark.parametrize("columns", [
    {"Pupil": [f"P{i}" for i in range(12)], "Q1 /5": [i % 6 for i in range(12)], "Q2 /10": [i % 11 for i in range(12)]},
    {"Name": [f"P{i}" for i in range(12)], "Section 1": [i % 6 for i in range(12)], "Section 2": [i % 11 for i in range(12)]},
    {"Player": [f"P{i}" for i in range(12)], "Goals": [i % 6 for i in range(12)], "Assists": [i % 11 for i in range(12)]},
])
def test_marks_that_add_up_to_a_total_are_no_counts(study, columns):
    table = pd.DataFrame(columns)
    table["Total"] = table.iloc[:, 1] + table.iloc[:, 2]
    s = study(table)
    assert not [f for f in check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "counted_up"]


@pytest.mark.parametrize("out_of, some", [("Shown", "Clicked"), ("Emails sent", "Opened"), ("Views", "Clicks"), ("Approached", "Agreed")])
def test_an_advert_or_an_email_shown_to_so_many(files, out_of, some):
    s = Study(files, pd.DataFrame({"Page": ["Old", "New"], out_of: [1200, 1180], some: [84, 113]}))
    assert [f["id"] for f in check(s.meta, files.read_frame(s.meta))["findings"]] == ["counted_up"]
