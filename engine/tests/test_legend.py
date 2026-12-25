# SPDX-License-Identifier: Apache-2.0
"""Headings that say what their numbers stand for (legend.py)."""

import pandas as pd
import pytest

from tally_engine import legend
from tally_engine.datasets import adopt_frame, read_upload


@pytest.mark.parametrize("heading, asked, codes", [
    ("Satisfaction (1=Very poor, 5=Very good)", "Satisfaction", {"1": "Very poor", "5": "Very good"}),
    ("Sex [1: Male, 2: Female]", "Sex", {"1": "Male", "2": "Female"}),
    ("Smoker 0=No 1=Yes", "Smoker", {"0": "No", "1": "Yes"}),
    ("Married? 1. Yes 2. No", "Married?", {"1": "Yes", "2": "No"}),
    ("Gender (M=Male, F=Female)", "Gender", {"M": "Male", "F": "Female"}),
    ("Quality (Very poor = 1, Very good = 5)", "Quality", {"1": "Very poor", "5": "Very good"}),
    ("Agree (1 - Strongly disagree to 5 - Strongly agree)", "Agree", {"1": "Strongly disagree", "5": "Strongly agree"}),
    ("Rate us (on a scale of 1 to 5, where 1 is poor and 5 is excellent)", "Rate us", {"1": "poor", "5": "excellent"}),
    ("Rating 1-5 (1=awful, 5=great)", "Rating", {"1": "awful", "5": "great"}),
    ("Rate us (1-5, 5 = best)", "Rate us", {"5": "best"}),
    ("Was it easy? 1=Not at all, 2=A little, 3=Very; 9=Don't know", "Was it easy?", {"1": "Not at all", "2": "A little", "3": "Very", "9": "Don't know"}),
])
def test_a_legend_in_a_heading(heading, asked, codes):
    assert legend.of_heading(heading)[:2] == (asked, codes)


@pytest.mark.parametrize("heading", ["Ratio 1:2", "Time (24h)", "Score (max = 10)", "x = 3", "GCSE (9-1)", "Weight (kg)", "Sept 2019 (1 to 5)", "Start 09:30", "p=0.05", "Children (under 5)", "H1: 2024"])
def test_a_heading_with_no_legend(heading):
    assert legend.of_heading(heading) is None


def opened(tmp_path, text):
    path = tmp_path / "x.csv"
    path.write_text(text, encoding="utf-8")
    df, known, details = read_upload(str(path), "x.csv")
    df, variables = adopt_frame(df, known)
    return {v["name"]: v for v in variables}, details.get("notes") or []


def test_a_file_with_legends(tmp_path):
    rows = "\n".join(f"{i % 5 + 1},{i % 3 + 1},{i % 11 if i % 7 else 99},{'TC'[i % 2]}" for i in range(44))
    found, notes = opened(tmp_path, f'"Satisfaction (1=Very poor, 5=Very good)","Region 1=North, 2=South, 3=East","Pain (0 = none, 10 = worst, 99 = refused)",Arm (T=Treatment C=Control)\n{rows}\n')
    assert [*found] == ["Satisfaction", "Region", "Pain", "Arm"]
    assert (found["Satisfaction"]["label"], found["Satisfaction"]["measure"]) == ("Satisfaction (1 to 5)", "ordinal")
    assert (found["Region"]["label"], found["Region"]["measure"], found["Region"]["values"]["3"]) == ("Region", "nominal", "East")
    assert (found["Pain"]["label"], found["Pain"]["measure"], found["Pain"]["values"]["99"]) == ("Pain (0 to 10)", "scale", "refused")
    assert found["Arm"]["values"] == {"T": "Treatment", "C": "Control"}
    assert any("4 columns" in n and "Very poor" in n for n in notes)


def test_answers_that_the_legend_does_not_speak_of(tmp_path):
    """Tickets sold, and two columns that would come to the same name."""
    found, notes = opened(tmp_path, '"Tickets (1 adult, 2 child)",Q,"Q (1=No, 2=Yes)"\n' + "\n".join(f"{i * 7},{i},{i % 2 + 1}" for i in range(20)))
    assert "1 adult" in found["Tickets_1_adult_2_child"]["label"] and not found["Tickets_1_adult_2_child"]["values"]
    assert found["Q_1_No_2_Yes"]["label"] == "Q" and found["Q_1_No_2_Yes"]["values"] == {"1": "No", "2": "Yes"}


def test_a_name_with_no_answers():
    df, notes = legend.read(pd.DataFrame({"Sex (1=Male, 2=Female)": [None, None]}, dtype="float64"), {})
    assert notes == [] and [*df.columns] == ["Sex (1=Male, 2=Female)"]


def test_t_and_f_from_a_database_and_an_overdrawn_account(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("Superhost,Balance,Gender\n" + "t,£120.50,t\nf,£68.41 OD,f\nt,\"£1,200.00\",f\nt,£3.20 od,t\n", encoding="utf-8")
    df, known, _ = read_upload(str(path), "a.csv")
    df, variables = adopt_frame(df, known)
    values = {v["name"]: v.get("values") for v in variables}
    assert values["Superhost"] == {"t": "True", "f": "False"} and not values["Gender"]
    assert df["Balance"].tolist() == [120.5, -68.41, 1200, -3.2]


def test_a_few_amounts_that_are_all_different_are_no_ratings():
    from tally_engine.datasets import guess_measure

    guess = lambda values, said="": guess_measure(pd.Series(values, dtype="float64"), "number", 0, said=said)
    assert guess([2218, 885, 1099, 2735, 6937], "Rent") == guess([71, 50, 30, 100], "Freq") == "scale"
    assert guess([4, 5, 3, 1, 2], "Rating") == guess([2019, 2020, 2022, 2025], "Year") == guess([110, 240, 330, 510], "Area code") == guess([20, 40, 60] * 5, "Mark") == "ordinal"
