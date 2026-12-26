"""An answer that gives two amounts, each in a unit of its own."""
import pandas as pd
import pytest
from conftest import Study

from tally_engine import amounts, quality, transforms


@pytest.mark.parametrize("answers, first, units", [
    (["1484kJ / 413kcal", "585kJ / 170kcal", "1,200kJ/290kcal"], (1484, 413), ("kJ", "kcal")),
    (["10 miles (16 km)", "5 miles (8 km)", "1 mile (1.6 km)"], (10, 16), ("miles", "km")),
    (["20°C / 68°F", "10°C / 50°F", "-5°C / 23°F"], (20, 68), ("°C", "°F")),
    (["£12 / $15", "£10 / $12.50", "£8 / $10"], (12, 15), ("£", "$")),
])
def test_two_amounts_with_a_unit_each(answers, first, units):
    held, called = amounts.in_two_units(answers)
    assert held[answers[0]] == first and called == units


@pytest.mark.parametrize("answers", [
    ["5 ft, 10 in", "5 ft, 2 in", "6 ft, 1 in"], ["1 hr, 20 mins", "2 hrs, 5 mins", "3 hrs, 1 min"], ["9 st, 4 lb", "10 st, 2 lb", "8 st, 1 lb"],        # one amount in two parts
    ["5/10", "6/10", "7/10"], ["120/80", "130/85", "110/70"], ["5 mg / 10 mg", "6 mg / 12 mg", "7 mg / 14 mg"], ["5 kg / 11 lb", "6 kg / 60 oz", "7 kg / 15 lb"],
])
def test_what_is_not_two_amounts(answers):
    assert amounts.in_two_units(answers) is None


def test_each_unit_gets_a_variable_with_a_plain_name(files):
    st = Study(files, pd.DataFrame({"Food": list("abcdef"), "Energy": [f"{k * 100 + 84}kJ / {k * 24}kcal" for k in range(1, 7)], "Price": [f"£{k} / ${k + 1}" for k in range(1, 7)]}))
    found = next(f for f in quality.check(st.meta, files.read_frame(st.meta))["findings"] if f["title"] == "Two readings in one answer")
    assert [v["note"] for v in found["vars"]] == ["such as “184kJ / 24kcal”, 184 kJ and 24 kcal", "such as “£1 / $2”, £1 and $2"]
    meta = transforms.apply(files, st.meta["id"], found["fix"]["op"], found["fix"]["args"])["meta"]
    assert {v["name"]: v["label"] for v in meta["variables"]} == {"Food": "", "Energy": "", "Energy_kJ": "Energy (kJ)", "Energy_kcal": "Energy (kcal)", "Price": "", "Price_pounds": "Price (£)", "Price_dollars": "Price ($)"}


def test_a_heading_that_names_the_two(files):
    st = Study(files, pd.DataFrame({"HW": [f"{150 + 3 * k}cm/{90 - 7 * k}kg" for k in range(6)], "E": [f"{k * 100 + 84}kJ / {k * k * 24}kcal" for k in range(1, 7)]}), {"HW": {"label": "Height/Weight"}, "E": {"label": "Energy kJ/kcal"}})
    meta = transforms.apply(files, st.meta["id"], "split_pair", {"vars": ["HW", "E"]})["meta"]
    assert [(v["name"], v["label"]) for v in meta["variables"] if v["type"] == "number"] == [("Height", "Height in cm"), ("Weight", "Weight in kg"), ("Energy_kJ", "Energy kJ"), ("Energy_kcal", "Energy kcal")]


def test_one_distance_told_twice_is_one_number_whether_mile_or_miles():
    held, unit = amounts.read(["10 miles (16 km)", "5 miles (8 km)", "3 miles (4.8 km)", "1 mile (1.6 km)"], "Distance")
    assert unit == "km" and list(held.values()) == [16, 8, 4.8, 1.6]


@pytest.mark.parametrize("typed, inches", [("5 ft, 10 in", 70), ("5ft and 2in", 62)])
def test_feet_and_inches_with_a_comma_are_one_height(files, typed, inches):
    st = Study(files, pd.DataFrame({"Height": [typed, "6 ft, 1 in", "5 ft, 4 in", "5 ft, 8 in", "5 ft, 6 in", "6 ft"]}))
    assert amounts.read([typed, "6 ft, 1 in", "5 ft, 4 in"], "Height")[0][typed] == inches
    assert [f["title"] for f in quality.check(st.meta, files.read_frame(st.meta))["findings"]] == ["Amounts typed with their units"]
