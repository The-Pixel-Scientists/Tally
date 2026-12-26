"""Headings that say what was measured and when."""
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, quality, spans, transforms
from tally_engine.datasets import Problem


def kept(headings, measure="scale"):
    return [{"name": f"c{i}", "label": h, "type": "number", "measure": measure} for i, h in enumerate(headings)]


@pytest.mark.parametrize("headings, kind, times, of", [
    (["Reading 1 Jan", "Reading 1 Apr", "Reading 1 Jul"], "date", ["1 Jan", "1 Apr", "1 Jul"], ["Reading"]),
    (["Reading 01/01/2025", "Reading 01/04/2024", "Reading 01/07/2025"], "date", ["01/04/2024", "01/01/2025", "01/07/2025"], ["Reading"]),
    (["Height wk1 (cm)", "Height wk10 (cm)", "Height wk2 (cm)"], "Week", ["wk1", "wk2", "wk10"], ["Height (cm)"]),
    ([f"Q{q}: {of} (kWh)" for of in ("Gas", "Electricity") for q in (1, 2, 3, 4)], "quarter", ["Q1", "Q2", "Q3", "Q4"], ["Gas (kWh)", "Electricity (kWh)"]),
    ([f"{of}_{y}" for y in (2022, 2023, 2024) for of in ("sales", "costs")], "year", ["2022", "2023", "2024"], ["sales", "costs"]),
    (["gdp2019", "gdp2020", "gdp2021"], "year", ["2019", "2020", "2021"], ["gdp"]),
    ([f"{m}-25 {of}" for of in ("miles", "fuel (£)") for m in ("Feb", "Jan", "Mar")], "month", ["Jan-25", "Feb-25", "Mar-25"], ["Miles", "Fuel (£)"]),
    (["Visitors (Feb)", "Visitors (Jan)", "Visitors (Mar)"], "month", ["Jan", "Feb", "Mar"], ["Visitors"]),
    (["Pain score 6 weeks", "Pain score 12 weeks", "Pain score 2 weeks"], "Week", ["2 weeks", "6 weeks", "12 weeks"], ["Pain score"]),
])
def test_what_was_measured_and_when(headings, kind, times, of):
    found = spans.held(kept(headings))
    assert (found["kind"], found["times"], list(found["of"])) == (kind, times, of)


@pytest.mark.parametrize("headings", [
    ["Q1: Age", "Q2: Height", "Q3: Weight", "Q4: Income"],                   # questions
    ["Q1a", "Q1b", "Q2a", "Q2b", "Q3a", "Q3b"],
    ["Score 2023", "Score 2024"],                                            # a before and an after
    ["Sales 2022", "Sales 2023", "Sales 2024", "Costs 2022", "Costs 2023", "Costs 2024", "Costs 2025"],
    ["Sales 2022", "Sales 2023", "Sales 2024", "Age", "Height", "Weight", "Income"],
    ["Item 1", "Item 2", "Item 3"],
    ["q_1904", "q_1915", "q_1923", "q_90"],                                  # questions by number
])
def test_headings_that_are_not_one_measure_over_time(headings):
    assert spans.held(kept(headings)) is None


def test_answers_to_numbered_questions_are_no_quarters():
    assert spans.held(kept([f"Q{q} Satisfaction" for q in (1, 2, 3, 4)], "ordinal")) is None


def test_a_row_for_each_quarter_and_a_column_for_each_measure(files):
    st = Study(files, pd.DataFrame({"Household": ["A", "B"], "Q1: Gas": [10.5, 20], "Q2: Gas": [4, None], "Q3: Gas": [1, 2], "Q1: Electricity": [7, 8], "Q2: Electricity": [6, 9], "Q3: Electricity": [5, 3]}),
               {f"Q{q}: {of}": {"measure": "scale"} for q in (1, 2, 3) for of in ("Gas", "Electricity")})
    said = next(f for f in quality.check(st.meta, files.read_frame(st.meta))["findings"] if f["id"] == "over_time")
    assert said["title"] == "A column for each quarter" and said["detail"].startswith("Gas and Electricity are each in 3 columns, from Q1 to Q3.")
    assert said["level"] == "look" and said["fix"]["label"] == "Make a row for each quarter"
    names = [v["name"] for v in st.meta["variables"]]
    caution = next(c for c in chooser.cautions(files, st.meta, "series", {"series": [names[1]], "time": []}) if c["kind"] == "over_time")
    assert caution["fix"] == {"op": "restructure", "to": "times"}

    made = files.read_meta(transforms.apply(files, st.meta["id"], said["fix"]["op"], said["fix"]["args"])["new_file"]["id"])
    df = files.read_frame(made)
    assert [v["name"] for v in made["variables"]] == ["Household", "Quarter", "Gas", "Electricity"]
    assert made["variables"][1]["values"] == {"1": "Q1", "2": "Q2", "3": "Q3"} and made["variables"][1]["measure"] == "ordinal"
    assert df["Household"].tolist() == ["A"] * 3 + ["B"] * 3 and df["Gas"].fillna(-1).tolist() == [10.5, 4, 1, 20, -1, 2] and df["Electricity"].tolist() == [7, 6, 5, 8, 9, 3]


def test_weeks_are_numbers_and_days_with_their_year_are_dates(files):
    weeks = Study(files, pd.DataFrame({"Plot": ["A", "B"], "Height wk1": [3.0, 4], "Height wk2": [5.0, 7], "Height wk8": [9.0, 12], "Height wk12": [None, None]}, dtype=object).astype({c: float for c in ("Height wk1", "Height wk2", "Height wk8", "Height wk12")}))
    df = files.read_frame(files.read_meta(transforms.apply(files, weeks.meta["id"], "restructure", {"to": "times"})["new_file"]["id"]))
    assert df["Week"].tolist() == [1, 2, 8] * 2 and df["Height"].tolist() == [3, 5, 9, 4, 7, 12]           # week 12 is still to come
    days = Study(files, pd.DataFrame({"Meter": ["A", "B"], "Reading 01/01/2025": [100.0, 200], "Reading 01/04/2025": [150.0, 260], "Reading 01/07/2025": [170.0, 290]}))
    made = files.read_meta(transforms.apply(files, days.meta["id"], "restructure", {"to": "times"})["new_file"]["id"])
    assert [(v["name"], v["type"]) for v in made["variables"]] == [("Meter", "text"), ("Date", "date"), ("Reading", "number")]
    assert [str(d.date()) for d in files.read_frame(made)["Date"]] == ["2025-01-01", "2025-04-01", "2025-07-01"] * 2


def test_a_file_without_such_columns_says_so(files):
    st = Study(files, pd.DataFrame({"a": [1.0, 2], "b": [2.0, 3]}))
    with pytest.raises(Problem, match="three times or more"):
        transforms.apply(files, st.meta["id"], "restructure", {"to": "times"})


def test_a_line_along_the_weeks_is_told_in_words(files):
    st = Study(files, pd.DataFrame({"Week": [1, 2, 4, 8] * 5, "Height": [h + k / 10 for k in range(5) for h in (5.0, 9.0, 15.0, 22.0)]}), {"Week": {"measure": "scale"}, "Height": {"measure": "scale"}})
    out = st.run("chart", {"kind": "line"}, show="Height", along="Week")
    assert "The average of Height rose from 5.20 in week 1 to 22.20 in week 8." in " ".join(out.plain())


def test_columns_with_nothing_in_them_yet(files):
    st = Study(files, pd.DataFrame({"Shop": ["A", "B"], **{f"Sales {y}": [None, None] for y in (2022, 2023, 2024)}}))
    with pytest.raises(Problem, match="nothing in any of those|three times or more"):
        transforms.apply(files, st.meta["id"], "restructure", {"to": "times"})


def test_a_total_of_the_months_is_not_given_to_each_of_them(files):
    sales = pd.DataFrame({"Region": ["North", "South", "East", "West"], "Jan": [10.5, 20, 31, 5], "Feb": [12, 25.5, 30, 6], "Mar": [14, 21, 35, 9]})
    st = Study(files, sales.assign(Total=sales[["Jan", "Feb", "Mar"]].sum(axis=1), Staff=[3, 5, 8, 2]))
    found = next(f for f in quality.check(st.meta, files.read_frame(st.meta))["findings"] if f["id"] == "over_time")
    assert found["fix"]["args"]["id"] == ["Region", "Staff"] and found["detail"].endswith("Total is not in it, as it is those added up.")
    gas = pd.DataFrame({"House": list("abcd"), **{f"Gas Q{q}": [q * 10.5 + k for k in (1, 5, 2, 9)] for q in (1, 2, 3, 4)}})
    st = Study(files, gas.assign(**{"Gas all year": gas.iloc[:, 1:].sum(axis=1)}))
    done = transforms.apply(files, st.meta["id"], "restructure", {"to": "times"})
    assert [v["name"] for v in files.read_meta(done["new_file"]["id"])["variables"]] == ["House", "Quarter", "Gas"] and "is not in it, as it is those added up" in done["say"]


def test_counts_by_month_can_be_a_table_or_a_series(files):
    st = Study(files, pd.DataFrame({"Region": ["North", "South", "East", "West"], "Jan": [33, 42, 20, 71], "Feb": [21, 14, 12, 52], "Mar": [80, 19, 67, 48], "Total": [134, 75, 99, 171]}))
    assert [f["fix"]["op"] for f in quality.check(st.meta, files.read_frame(st.meta))["findings"] if f["fix"]] == ["count_table", "restructure"]


def test_a_file_made_with_several_rows_for_each_remembers_whose_they_are(files):
    meters = pd.DataFrame({"Meter": [f"M{i:02d}" for i in range(16)], "Building": ["Hall", "Gym"] * 8, **{f"Reading {m}": [100.0 * k + 7 * i for i in range(16)] for k, m in enumerate(("Jan", "Feb", "Mar", "Apr"), 1)}})
    wide = Study(files, meters)
    made = files.read_meta(transforms.apply(files, wide.meta["id"], "restructure", {"to": "times"})["new_file"]["id"])
    assert made["source"]["each"] == "Meter"
    (said,) = [c for c in chooser.cautions(files, made, "groups", {"outcome": ["Reading"], "groups": ["Building"]}) if c["kind"] == "several_each"]
    assert "these 64 rows come from only 16" in said["text"] and said["fix"]["by"] == ["Meter", "Building"]
    assert [c["kind"] for c in chooser.cautions(files, made, "groups", {"outcome": ["Reading"], "groups": ["Month"]})] == ["same_people"]
    renamed = meters.rename(columns={f"Reading {m}": m for m in ("Jan", "Feb", "Mar", "Apr")})
    found = next(f for f in quality.check(*(lambda s: (s.meta, files.read_frame(s.meta)))(Study(files, renamed)))["findings"] if f["id"] == "over_time")
    assert found["fix"]["args"]["id"] == ["Meter", "Building"]
