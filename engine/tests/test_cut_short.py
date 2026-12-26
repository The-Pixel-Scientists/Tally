"""Answers with a word cut short: "v good", "Str. agree", "High St"."""
import pandas as pd
import pytest

from tally_engine import quality
from tally_engine.datasets import best_spelling, read_upload
from tally_engine.ratings import in_order


@pytest.mark.parametrize("steps", [
    ("poor", "ok", "good", "v good"),
    ("Str disagree", "Disagree", "Neutral", "Agree", "Str agree"),
    ("S. Disagree", "Disagree", "Neutral", "Agree", "S. Agree"),
    ("V. Dissat", "Dissat", "Neutral", "Sat", "V Sat"),
    ("v hard", "hard", "easy", "v easy"),
    ("Not at all", "Not really", "Somewhat", "Very much so"),
    ("No", "Yes, to some extent", "Yes, definitely"),
    ("No, not limited at all", "Yes, limited a little", "Yes, limited a lot"),
    ("sad", "happy", "v. happy"),
])
def test_they_are_in_order(steps):
    order = in_order(tuple(reversed(steps)))
    assert order.steps == steps and order.rating


def test_days_and_plain_yes_and_no_are_no_ratings():
    assert not in_order(("Mon", "Tue", "Sat", "Sun")).rating
    assert in_order(("Yes", "No")) is None and in_order(("Yes", "Yes, definitely")) is None


@pytest.mark.parametrize("cases, kept", [
    ({"High St": 5, "High Street": 2, "Mill Rd": 1}, {"High St": "High Street", "High Street": "High Street", "Mill Rd": "Mill Rd"}),
    ({"V good": 5, "Very good": 2, "Good": 3}, {"V good": "Very good", "Very good": "Very good", "Good": "Good"}),
    ({"N": 5, "North": 2, "S": 4, "South": 1}, {"N": "North", "North": "North", "S": "South", "South": "South"}),
    ({"N": 5, "No": 2, "Y": 4, "Yes": 1}, {"N": "No", "No": "No", "Y": "Yes", "Yes": "Yes"}),
    ({"St Mary's": 5, "High Street": 2}, {"St Mary's": "St Mary's", "High Street": "High Street"}),
    ({"Min": 5, "Max": 2}, {"Min": "Min", "Max": "Max"}),
])
def test_they_are_the_whole_word_only_beside_it(cases, kept):
    assert best_spelling(cases) == kept


def test_a_mark_that_was_never_given_is_a_gap():
    df = pd.DataFrame({"Mark": ["12", "15", "late", "9", "EX", "18", "7", "absent", "14", "11", "16", "10"] * 3})
    meta = {"variables": [{"name": "Mark", "type": "text", "measure": "nominal", "label": "", "values": {}, "missing": []}]}
    assert any("numbers" in f["title"].lower() for f in quality.check(meta, df)["findings"])


def test_plant_cover_runs_from_a_trace_up():
    assert in_order(("25", "+", "5", "<1", "10")).steps == ("+", "<1", "5", "10", "25")
    assert in_order(("3", "r", "+", "1", "2")).steps == ("r", "+", "1", "2", "3") and in_order(("+", "x", "1")) is None


def test_money_out_in_brackets_opens_as_a_number(tmp_path):
    path = tmp_path / "budget.csv"
    path.write_text('Line,Left\nStaff,"1,600"\nTravel,"(1,650)"\nIT,900\nRent,0\n', encoding="utf-8")
    df = read_upload(str(path), "budget.csv")[0]
    assert df["Left"].tolist() == [1600.0, -1650.0, 900.0, 0.0]


def test_centiles_are_in_order():
    assert in_order(("25th", "0.4th", "91st", "9th", "75th", "50th")).steps == ("0.4th", "9th", "25th", "50th", "75th", "91st")


def test_a_row_of_units_over_a_sensor_that_failed_now_and_then(tmp_path):
    path = tmp_path / "log.csv"
    path.write_text("Time,Temp,CO2\n,°C,ppm\n" + "".join(f"{i:02}:00,{19 + i / 10},{'ERR' if i == 7 else 400 + i}\n" for i in range(20)), encoding="utf-8")
    df, known, _ = read_upload(str(path), "log.csv")
    assert len(df) == 20 and known["Temp"]["label"] == "Temp (°C)" and known["CO2"]["label"] == "CO2 (ppm)"


def test_p_values_are_numbers_however_few():
    given = ["<0.001", "0.03", "0.2", "0.8", "0.04"]
    assert quality.past_limits(given, "padj")["<0.001"] == (0.0005, True) and quality.past_limits(given, "p-value") and not quality.past_limits(given, "Dose")


def test_a_count_of_a_whole_with_its_percentage():
    from tally_engine import amounts

    table, unit = amounts.read(["42/69 (61%)", "12/20 (60%)", "8/40 (20%)"], "Response rate")
    assert unit == "%" and table["12/20 (60%)"] == 60 and round(table["42/69 (61%)"], 2) == 60.87
    assert amounts._with_its_share(["42/69 (12%)", "12/20 (60%)", "8/40 (20%)"]) is None


def test_plus_and_minus_ve():
    assert in_order(("+ve", "neutral", "-ve")).steps == ("-ve", "neutral", "+ve")
    assert in_order(("Good", "Dead", "Poor", "Fair")).steps == ("Dead", "Poor", "Fair", "Good")


@pytest.mark.parametrize("cells, sep", [
    (["Driver", "Cook", "Admin", "Driver/Cook", "Cook/Admin", "Driver/Admin"], "/"),
    (["White", "Black/Black British", "Asian/Asian British", "White/Asian"], None),
    (["Cost", "Trust", "Access", "Cost; Trust"], ";"), (["Cost", "Time", "Trust; Cost", "Access; Trust; Time"], ";"), (["Cost was high; we left", "Cost was high", "We left early; it rained"], None), (["12/3", "4/5", "3", "4", "5/3", "3/4"], None), (["Yes", "No", "Yes/No", "N/A", "No/Yes"], None)])
def test_two_roles_with_a_stroke_between_them(cells, sep):
    from tally_engine import ticks

    assert ticks.separator_in(cells, [10] * len(cells)) == sep
