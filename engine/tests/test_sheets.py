"""A workbook with a sheet for each month, opened as one file."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import sheets
from tally_engine.datasets import Problem, read_upload


def month(n, seed):
    r = np.random.default_rng(seed)
    return pd.DataFrame({"Day": pd.date_range("2025-01-06", periods=n), "Shop": r.choice(["Leeds", "York"], n), "Sales": r.normal(400, 60, n).round(2)})


@pytest.fixture()
def book(tmp_path):
    def made(parts: dict[str, pd.DataFrame]) -> str:
        path = str(tmp_path / "shop.xlsx")
        with pd.ExcelWriter(path) as w:
            for name, df in parts.items():
                df.to_excel(w, sheet_name=name, index=False)
        return path
    return made


def offered(path) -> list[dict]:
    with pytest.raises(Problem) as e:
        read_upload(path, path)
    return e.value.extra["choose_table"]["tables"]


def test_a_sheet_for_each_month_opens_as_one_file(book):
    parts = {"Jan": month(8, 1), "Feb": month(5, 2), "Mar": month(7, 3)}
    path = book({"Read me": pd.DataFrame({"About": ["Made by", "Checked by"], "Who": ["Sam", "Ali"]}), **parts})
    first = offered(path)[0]
    assert first["label"] == "3 sheets together" and "“Jan”, “Feb” and “Mar” have the same headings" in first["about"]
    df, known, details = read_upload(path, path, table=first["name"])
    assert list(df.columns) == ["Month", "Day", "Shop", "Sales"] and df["Month"].tolist() == ["Jan"] * 8 + ["Feb"] * 5 + ["Mar"] * 7
    assert df["Sales"].tolist() == [x for p in parts.values() for x in p["Sales"]] and df["Day"].dtype.kind == "M"
    assert "Not among them: “Read me”." in details["notes"][0]
    assert len(read_upload(path, path, table="Feb")[0]) == 5, "one sheet can still be opened by itself"


def test_headings_in_another_order_or_case_and_one_more_column(book):
    may = month(6, 4).rename(columns={"Sales": "SALES "})[["Shop", "SALES ", "Day"]].assign(Promo="Yes")
    path = book({"April": month(4, 1), "May": may})
    assert offered(path)[0]["label"] == "Both sheets together"
    df, _, details = read_upload(path, path, table="*")
    assert list(df.columns) == ["Month", "Day", "Shop", "Sales", "Promo"] and df["Sales"].notna().all() and df["Promo"].isna().sum() == 4
    assert "“Promo” is only on “May”, so it is empty for the rest." in details["notes"]


def test_a_total_of_the_others_would_count_everything_twice(book):
    parts = {"2023": month(8, 1), "2024": month(5, 2)}
    path = book({"All data": pd.concat(parts.values()), **parts})
    first = offered(path)[0]
    assert first["label"] == "2 sheets together"
    df = read_upload(path, path, table="*")[0]
    assert len(df) == 13 and df["Year"].unique().tolist() == [2023, 2024]


def test_sheets_that_differ_are_not_put_together(book):
    path = book({"People": pd.DataFrame({"Name": ["A", "B"], "Age": [3, 4]}), "Visits": pd.DataFrame({"Name": ["A", "B"], "Date": ["x", "y"], "Seen by": ["C", "D"]})})
    assert [t["name"] for t in offered(path)] == ["People", "Visits"]


def test_what_says_which_sheet_has_a_name_of_its_own():
    assert sheets.called(["January", "Feb 25"], []) == "Month" and sheets.called(["January", "Feb"], ["month"]) == "Sheet"
    assert sheets.called(["Leeds", "York"], ["Sheet"]) == "From sheet" and sheets.called(["Week 1", "Week 2"], []) == "Week"
